"""
请求上下文留存测试：写入 / 过期 34001 / 成功后清理

桩化 HTTP：monkeypatch 替换 ``adapter._request``，不发起真实网络请求。
"""

import asyncio
import time
from types import SimpleNamespace

from ErisPulse.Core import logger as global_logger

from QQBotAdapter.Core import QQBotAdapter, REGISTRY_MAX, REQUEST_CTX_TTL

JOIN_REQUEST_RAW = {
    "group_openid": "GOPEN1",
    "member_openid": "MOPEN1",
    "join_request_id": "jr-1",
    "apply_source": "1",
    "invited_by": "",
    "verify_info": {"verify_message": "想进群", "method": "0", "review_qa_list": []},
}


def make_adapter():
    """构造不连线的适配器实例（logger 走全局，emit 事件就地收集）"""
    emitted = []

    async def _emit(event):
        emitted.append(event)

    sdk_stub = SimpleNamespace(
        logger=SimpleNamespace(get_child=lambda name, relative=False: global_logger),
        adapter=SimpleNamespace(emit=_emit),
    )
    adapter = QQBotAdapter(sdk_instance=sdk_stub)

    calls = []

    async def fake_request(method, path, **kwargs):
        calls.append((method, path, kwargs))
        return {"status": "ok", "retcode": 0, "data": None, "message_id": "", "message": ""}

    adapter._request = fake_request
    return adapter, emitted, calls


def test_register_request_writes_context():
    adapter, _, _ = make_adapter()
    event = adapter.convert(JOIN_REQUEST_RAW, "GROUP_JOIN_REQUEST")
    assert event["type"] == "request"
    assert event["request_id"] == "jr-1"

    adapter._register_request(event, "default")
    entry = adapter._pending_requests["jr-1"]
    assert entry["group_openid"] == "GOPEN1"
    assert entry["member_openid"] == "MOPEN1"
    assert entry["account_name"] == "default"
    assert 0 <= time.time() - entry["ts"] < 5


def test_dispatch_registers_context():
    """GROUP_JOIN_REQUEST 事件经 _dispatch_event 全链路后进入缓存"""
    adapter, emitted, _ = make_adapter()
    event = asyncio.run(adapter._dispatch_event(JOIN_REQUEST_RAW, "GROUP_JOIN_REQUEST", "default"))
    assert event["request_id"] == "jr-1"
    assert "jr-1" in adapter._pending_requests
    assert emitted[0]["type"] == "request"


def test_expired_context_returns_34001():
    adapter, _, calls = make_adapter()
    adapter._pending_requests["jr-1"] = {
        "group_openid": "GOPEN1",
        "member_openid": "MOPEN1",
        "account_name": "default",
        "ts": time.time() - REQUEST_CTX_TTL - 1,
    }
    result = asyncio.run(adapter._handle_group_join_request("jr-1", True))
    assert result["retcode"] == 34001
    assert result["status"] == "failed"
    # 过期视同未留存：读后即删，且不得发起审批请求
    assert "jr-1" not in adapter._pending_requests
    assert calls == []


def test_success_clears_entry():
    adapter, _, calls = make_adapter()
    event = adapter.convert(JOIN_REQUEST_RAW, "GROUP_JOIN_REQUEST")
    adapter._register_request(event, "default")

    result = asyncio.run(adapter._handle_group_join_request("jr-1", True))
    assert result["status"] == "ok"
    assert "jr-1" not in adapter._pending_requests
    method, path, kwargs = calls[0]
    assert (method, path) == ("POST", "/v2/groups/GOPEN1/approval_join_request/MOPEN1")
    assert kwargs["json_body"]["op"] == "approve"

    # 拒绝路径同样清理
    adapter._register_request(event, "default")
    result = asyncio.run(adapter._handle_group_join_request("jr-1", False))
    assert result["status"] == "ok"
    assert "jr-1" not in adapter._pending_requests


def test_missing_context_returns_34001():
    adapter, _, calls = make_adapter()
    result = asyncio.run(adapter._handle_group_join_request("jr-none", True))
    assert result["retcode"] == 34001
    assert calls == []


def test_registry_cap_512():
    adapter, _, _ = make_adapter()
    for i in range(REGISTRY_MAX + 5):
        adapter._pending_requests[f"k{i}"] = {"ts": time.time()}
    adapter._trim_dict(adapter._pending_requests)
    assert len(adapter._pending_requests) == REGISTRY_MAX
