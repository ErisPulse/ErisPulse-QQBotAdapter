"""QQBot 5.5.0 同步：suggest_prompt、err_code/重试策略、新群事件、群公告与字段（离线桩）。"""

import logging
import time
from types import SimpleNamespace

import pytest

from QQBotAdapter import Core as core_mod
from QQBotAdapter.Converter import QQBotConverter
from QQBotAdapter.Core import (
    API_RETRY_TIMES,
    QQBotAdapter,
    _AccountRuntime,
)


def _make_adapter(captured, response_data=None):
    adapter = QQBotAdapter.__new__(QQBotAdapter)
    adapter.logger = logging.getLogger("qqbot.test.550")
    adapter._pending_msg_ids = {}
    adapter._message_targets = {}

    adapter._resolve_account = lambda *args, **kwargs: (
        "default",
        SimpleNamespace(appid="app-1", secret="secret"),
    )

    async def fake_request(method, endpoint, params=None, json_body=None,
                           data=None, files=None, account_id=None):
        captured.append(
            {
                "method": method,
                "endpoint": endpoint,
                "params": params,
                "json_body": json_body,
            }
        )
        return {
            "status": "ok",
            "retcode": 0,
            "data": response_data if response_data is not None else {},
            "message_id": "",
            "message": "",
        }

    adapter._request = fake_request
    adapter._register_outbound_message = lambda *args, **kwargs: None
    return adapter


# ==================== suggest_prompt ====================


@pytest.mark.asyncio
async def test_suggest_prompt_text_and_markdown_payload():
    captured = []
    adapter = _make_adapter(captured)
    await adapter._send_segments(
        [{"type": "text", "data": {"text": "你好"}}],
        "user", "U1", account_id="default",
        suggest_prompt=["今天天气", {"text": "讲个笑话"}],
    )
    body = captured[-1]["json_body"]
    assert body["msg_type"] == 0
    assert body["suggest_prompt"] == [{"text": "今天天气"}, {"text": "讲个笑话"}]

    await adapter._send_segments(
        [{"type": "markdown", "data": {"content": "# 标题"}}],
        "user", "U1", account_id="default",
        suggest_prompt=["总结成三点"],
    )
    body = captured[-1]["json_body"]
    assert body["msg_type"] == 2
    assert body["suggest_prompt"] == [{"text": "总结成三点"}]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "target_type,target_id,segments,prompts",
    [
        ("group", "G1", [{"type": "text", "data": {"text": "hi"}}], ["a"]),
        ("user", "U1", [{"type": "text", "data": {"text": "hi"}}], ["a", "b", "c", "d"]),
        ("user", "U1", [{"type": "text", "data": {"text": "hi"}}], ["a", ""]),
        ("user", "U1", [{"type": "text", "data": {"text": "hi"}}], ["这" * 21]),
        ("user", "U1", [{"type": "text", "data": {"text": "hi"}}], []),
        ("user", "U1", [{"type": "image", "data": {"file": "https://a/b.png"}}], ["a"]),
    ],
)
async def test_suggest_prompt_validation(target_type, target_id, segments, prompts):
    captured = []
    adapter = _make_adapter(captured)
    result = await adapter._send_segments(
        segments, target_type, target_id, account_id="default", suggest_prompt=prompts
    )
    assert result["status"] == "failed"
    assert result["retcode"] == 10003
    assert captured == []


@pytest.mark.asyncio
async def test_send_suggest_chain_and_markdown_param():
    captured = []
    adapter = _make_adapter(captured)

    send = QQBotAdapter.Send(adapter, "user", "U1", "default")
    result = await send.Suggest(["建议一"]).Text("你好")
    assert result["status"] == "ok"
    assert captured[-1]["json_body"]["suggest_prompt"] == [{"text": "建议一"}]
    assert send._suggest_prompt is None

    result = await QQBotAdapter.Send(adapter, "user", "U1", "default").Markdown(
        "# 标题", suggest_prompt=["继续"]
    )
    assert result["status"] == "ok"
    body = captured[-1]["json_body"]
    assert body["msg_type"] == 2
    assert body["suggest_prompt"] == [{"text": "继续"}]


@pytest.mark.asyncio
async def test_stream_message_suggest_prompt():
    captured = []
    adapter = _make_adapter(captured)
    adapter._pending_msg_ids = {"user:U1": "M1"}

    await adapter.stream_message(
        "U1", "回答", suggest_prompt=["继续", "换个话题"], account_id="default"
    )
    assert captured[-1]["endpoint"] == "/v2/users/U1/stream_messages"
    assert captured[-1]["json_body"]["suggest_prompt"] == [
        {"text": "继续"}, {"text": "换个话题"},
    ]

    bad = await adapter.stream_message(
        "U1", "回答", suggest_prompt=["a", "b", "c", "d"], account_id="default"
    )
    assert bad["status"] == "failed"
    assert bad["retcode"] == 10003

    await adapter.stream_message("U1", "回答", account_id="default")
    assert "suggest_prompt" not in captured[-1]["json_body"]

    send = QQBotAdapter.Send(adapter, "user", "U1", "default")
    await send.Suggest(["再来一条"]).Stream("流式回答")
    assert captured[-1]["endpoint"] == "/v2/users/U1/stream_messages"
    assert captured[-1]["json_body"]["suggest_prompt"] == [{"text": "再来一条"}]


# ==================== err_code 与重试策略 ====================


def test_err_code_field_detected_as_error():
    ad = QQBotAdapter.__new__(QQBotAdapter)
    r = ad._normalize_api_result(
        {"err_code": 40034005, "message": "回复消息msg_id已过期", "trace_id": "tr"}, 200
    )
    assert r["status"] == "failed"
    assert r["retcode"] == 34100
    assert r["message"] == "回复消息msg_id已过期"
    assert r["qqbot_raw"]["err_code"] == 40034005

    ok = ad._normalize_api_result({"id": "M1", "timestamp": "t"}, 200)
    assert ok["status"] == "ok"
    assert ok["message_id"] == "M1"

    warn = ad._normalize_api_result({"err_code": 304023, "message": "async ok"}, 200)
    assert warn["status"] == "ok"


class _FakeResp:
    def __init__(self, status, payload):
        self.status = status
        self._payload = payload

    async def json(self):
        return self._payload


class _FakeClient:
    def __init__(self, request_responses, token="new-token"):
        self._responses = list(request_responses)
        self.calls = []
        self.post_calls = []
        self.token = token

    async def request(self, method, url, **kwargs):
        self.calls.append({"method": method, "url": url, **kwargs})
        status, payload = self._responses.pop(0)
        return _FakeResp(status, payload)

    async def post(self, url, json=None, headers=None, timeout=None):
        self.post_calls.append({"url": url, "json": json})
        return _FakeResp(200, {"access_token": self.token, "expires_in": 7200})


def _make_http_adapter():
    adapter = QQBotAdapter.__new__(QQBotAdapter)
    adapter.logger = logging.getLogger("qqbot.test.550.http")
    cfg = SimpleNamespace(appid="app-1", secret="secret")
    rt = _AccountRuntime("default", cfg)
    return adapter, rt, cfg


@pytest.fixture
def fast_retry(monkeypatch):
    monkeypatch.setattr(core_mod, "API_RETRY_BASE_DELAY", 0.0)
    monkeypatch.setattr(core_mod, "API_RETRY_JITTER", 0.0)
    monkeypatch.setattr(core_mod, "TOKEN_RETRY_BASE_DELAY", 0.0)


@pytest.mark.asyncio
async def test_http_retries_server_error_with_same_payload(monkeypatch, fast_retry):
    fake = _FakeClient(
        [
            (200, {"err_code": 50015001, "message": "系统繁忙"}),
            (503, {"err_code": 50055001, "message": "消息发送异常"}),
            (200, {"id": "M2", "timestamp": "2026-12-21T00:00:00+08:00"}),
        ]
    )
    monkeypatch.setattr(core_mod, "client", fake)
    adapter, rt, cfg = _make_http_adapter()
    rt.token = "tok-1"
    rt.token_expires = time.time() + 3600
    body = {"msg_type": 0, "content": "hi", "msg_id": "IN1", "msg_seq": 42}

    r = await adapter._http(
        "POST", "https://api.bot.qq.com/v2/users/U1/messages",
        json_body=body, rt=rt, cfg=cfg,
    )

    assert r["status"] == "ok"
    assert r["message_id"] == "M2"
    assert len(fake.calls) == 3
    assert all(call["json"] == body for call in fake.calls)
    assert fake.post_calls == []


@pytest.mark.asyncio
async def test_http_refreshes_token_on_40011027(monkeypatch, fast_retry):
    fake = _FakeClient(
        [
            (401, {"err_code": 40011027, "message": "AccessToken无效或过期"}),
            (200, {"id": "M3", "timestamp": "t"}),
        ],
        token="tok-new",
    )
    monkeypatch.setattr(core_mod, "client", fake)
    adapter, rt, cfg = _make_http_adapter()
    rt.token = "tok-old"
    rt.token_expires = time.time() + 3600

    r = await adapter._http(
        "POST", "https://api.bot.qq.com/v2/users/U1/messages",
        json_body={"content": "x"}, rt=rt, cfg=cfg,
    )

    assert r["status"] == "ok"
    assert len(fake.calls) == 2
    assert fake.calls[0]["headers"]["Authorization"] == "QQBot tok-old"
    assert fake.calls[1]["headers"]["Authorization"] == "QQBot tok-new"
    assert rt.token == "tok-new"
    assert len(fake.post_calls) == 1


@pytest.mark.asyncio
async def test_http_does_not_retry_non_retryable_error(monkeypatch, fast_retry):
    fake = _FakeClient([(200, {"err_code": 40034005, "message": "回复消息msg_id已过期"})])
    monkeypatch.setattr(core_mod, "client", fake)
    adapter, rt, cfg = _make_http_adapter()
    rt.token = "tok-1"
    rt.token_expires = time.time() + 3600

    r = await adapter._http(
        "POST", "https://api.bot.qq.com/v2/users/U1/messages",
        json_body={"content": "x"}, rt=rt, cfg=cfg,
    )

    assert len(fake.calls) == 1
    assert r["status"] == "failed"
    assert r["retcode"] == 34100
    assert r["qqbot_raw"]["err_code"] == 40034005


@pytest.mark.asyncio
async def test_http_retry_budget_exhausted(monkeypatch, fast_retry):
    fake = _FakeClient([(200, {"err_code": 50015001, "message": "busy"})] * (API_RETRY_TIMES + 1))
    monkeypatch.setattr(core_mod, "client", fake)
    adapter, rt, cfg = _make_http_adapter()
    rt.token = "tok-1"
    rt.token_expires = time.time() + 3600

    r = await adapter._http(
        "POST", "https://api.bot.qq.com/v2/users/U1/messages",
        json_body={"content": "x"}, rt=rt, cfg=cfg,
    )

    assert len(fake.calls) == API_RETRY_TIMES + 1
    assert r["status"] == "failed"
    assert r["retcode"] == 34100


# ==================== 新群事件 ====================


def test_group_recv_scope_change_event():
    raw = {
        "id": "EVT1",
        "timestamp": 1796119332,
        "group_openid": "G1",
        "bot_openid": "B1",
        "op_member_openid": "OP1",
        "recv_msg_setting": "all",
        "previous_recv_msg_setting": "only_mention",
    }
    event = QQBotConverter().convert(raw, "GROUP_BOT_RECV_SCOPE_CHANGE")
    assert event["type"] == "notice"
    assert event["detail_type"] == "qqbot_group_recv_scope_change"
    assert event["group_id"] == "G1"
    assert event["operator_id"] == "OP1"
    assert event["qqbot_bot_openid"] == "B1"
    assert event["qqbot_recv_msg_setting"] == "all"
    assert event["qqbot_previous_recv_msg_setting"] == "only_mention"
    assert event["id"] == "EVT1"


def test_group_proactive_msg_and_permission_change_events():
    converter = QQBotConverter()
    proactive = converter.convert(
        {
            "timestamp": 1796119332,
            "group_openid": "G1",
            "bot_openid": "B1",
            "op_member_openid": "OP1",
            "allow_proactive_msg": False,
            "previous_allow_proactive_msg": True,
        },
        "GROUP_BOT_PROACTIVE_MSG_CHANGE",
    )
    assert proactive["detail_type"] == "qqbot_group_proactive_msg_change"
    assert proactive["operator_id"] == "OP1"
    assert proactive["qqbot_allow_proactive_msg"] is False
    assert proactive["qqbot_previous_allow_proactive_msg"] is True

    changes = [{"permission": "recall_others_message", "enabled": True}]
    permission = converter.convert(
        {
            "timestamp": 1796119332,
            "group_openid": "G1",
            "bot_openid": "B1",
            "op_member_openid": "OP1",
            "changes": changes,
        },
        "GROUP_BOT_PERMISSION_CHANGE",
    )
    assert permission["detail_type"] == "qqbot_group_bot_permission_change"
    assert permission["qqbot_bot_openid"] == "B1"
    assert permission["qqbot_changes"] == changes


def test_group_member_role_change_event():
    perms = [{"permission": "remove_member", "group_authorized": True}]
    event = QQBotConverter().convert(
        {
            "timestamp": 1796119332,
            "group_openid": "G1",
            "member_openid": "M1",
            "op_member_openid": "OP1",
            "member_role": "admin",
            "previous_member_role": "member",
            "admin_permissions": perms,
        },
        "GROUP_MEMBER_ROLE_CHANGE",
    )
    assert event["detail_type"] == "qqbot_group_member_role_change"
    assert event["group_id"] == "G1"
    assert event["user_id"] == "M1"
    assert event["operator_id"] == "OP1"
    assert event["role"] == "admin"
    assert event["qqbot_member_role"] == "admin"
    assert event["qqbot_previous_member_role"] == "member"
    assert event["qqbot_admin_permissions"] == perms


def test_offline_group_msg_events_keep_legacy_mapping():
    converter = QQBotConverter()
    reject = converter.convert(
        {"timestamp": 1, "group_openid": "G1", "op_member_openid": "OP1"}, "GROUP_MSG_REJECT"
    )
    receive = converter.convert(
        {"timestamp": 1, "group_openid": "G1", "op_member_openid": "OP1"}, "GROUP_MSG_RECEIVE"
    )
    assert reject["detail_type"] == "group_block"
    assert receive["detail_type"] == "group_allow"


# ==================== 群公告 / 群字段 / 下线接口 ====================


@pytest.mark.asyncio
async def test_group_announces_and_group_info_owner_fields():
    captured = []
    adapter = _make_adapter(
        captured,
        response_data={
            "group_openid": "G1",
            "group_name": "群名",
            "union_group_openid": "UG1",
            "owner_openid": "O1",
            "owner_union_openid": "UO1",
        },
    )

    await adapter.get_group_announces("G1", cursor="c1")
    call = captured[-1]
    assert call["method"] == "GET"
    assert call["endpoint"] == "/v2/groups/G1/announces"
    assert call["params"] == {"cursor": "c1", "limit": "10"}

    await adapter.get_group_announces("G1")
    assert captured[-1]["params"] == {"limit": "10"}

    api = QQBotAdapter.Api(adapter)
    info = await api.get_group_info("G1")
    assert info["data"]["qqbot_owner_openid"] == "O1"
    assert info["data"]["qqbot_owner_union_openid"] == "UO1"


@pytest.mark.asyncio
async def test_group_bot_state_admin_permissions_passthrough():
    captured = []
    state = {"admin_permissions": [{"permission": "at_all_members", "group_authorized": False}]}
    adapter = _make_adapter(captured, response_data=state)
    result = await adapter.get_group_bot_state("G1")
    assert captured[-1]["endpoint"] == "/v2/groups/G1/bot_state"
    assert result["data"]["admin_permissions"] == state["admin_permissions"]


@pytest.mark.asyncio
async def test_create_announce_deprecated_still_calls_platform(caplog):
    captured = []
    adapter = _make_adapter(captured)
    with caplog.at_level(logging.WARNING):
        await adapter.create_announce("GU1", "C1")
    assert captured[-1]["endpoint"] == "/guilds/GU1/announces"
    assert any("已下线" in rec.message for rec in caplog.records)


@pytest.mark.asyncio
async def test_group_message_id_reply_to_user_target():
    captured = []
    adapter = _make_adapter(captured)
    await adapter._send_segments(
        [
            {"type": "reply", "data": {"message_id": "GMSG"}},
            {"type": "text", "data": {"text": "私聊回复"}},
        ],
        "user", "U1", account_id="default",
    )
    assert captured[-1]["endpoint"] == "/v2/users/U1/messages"
    assert captured[-1]["json_body"]["msg_id"] == "GMSG"
