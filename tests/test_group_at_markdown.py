"""群聊 @成员（mention 段）按官方要求改发 markdown 消息；其余目标与消息类型保持不变（离线桩）。"""

import logging
from types import SimpleNamespace

import pytest

from QQBotAdapter.Core import QQBotAdapter

AT_M1 = '<qqbot-at-user id="M1" />'
AT_M2 = '<qqbot-at-user id="M2" />'


def _make_adapter(captured):
    adapter = QQBotAdapter.__new__(QQBotAdapter)
    adapter.logger = logging.getLogger("qqbot.test.group_at")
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
                "json_body": json_body,
            }
        )
        return {
            "status": "ok",
            "retcode": 0,
            "data": {},
            "message_id": "",
            "message": "",
        }

    async def fake_upload_media(*args, **kwargs):
        return "file_info"

    adapter._request = fake_request
    adapter._upload_media = fake_upload_media
    adapter._register_outbound_message = lambda *args, **kwargs: None
    return adapter


def _group_chain(adapter):
    return QQBotAdapter.Send(adapter, "group", "G1", "default")


# ==================== 群聊 @成员 → markdown ====================


@pytest.mark.asyncio
@pytest.mark.parametrize("seg_type", ["mention", "at"])
async def test_group_mention_text_sent_as_markdown(seg_type):
    captured = []
    adapter = _make_adapter(captured)
    await adapter._send_segments(
        [
            {"type": seg_type, "data": {"user_id": "M1"}},
            {"type": "text", "data": {"text": "你好"}},
        ],
        "group", "G1", account_id="default",
    )
    call = captured[-1]
    assert call["endpoint"] == "/v2/groups/G1/messages"
    assert call["json_body"]["msg_type"] == 2
    assert call["json_body"]["markdown"] == {"content": f"{AT_M1}你好"}
    assert "content" not in call["json_body"]


@pytest.mark.asyncio
async def test_send_chain_at_text_uses_markdown():
    captured = []
    adapter = _make_adapter(captured)
    result = await _group_chain(adapter).At("M1").Text("你好")
    assert result["status"] == "ok"
    body = captured[-1]["json_body"]
    assert body["msg_type"] == 2
    assert body["markdown"] == {"content": f"{AT_M1}你好"}


@pytest.mark.asyncio
async def test_group_mention_keeps_passive_reply_context():
    captured = []
    adapter = _make_adapter(captured)
    adapter._pending_msg_ids = {"group:G1": "MSG1"}

    await _group_chain(adapter).At("M1").Text("收到")
    body = captured[-1]["json_body"]
    assert body["msg_type"] == 2
    assert body["markdown"]["content"] == f"{AT_M1}收到"
    assert body["msg_id"] == "MSG1"
    assert "msg_seq" in body

    await _group_chain(adapter).At("M1").Reply("MSG9").Text("收到")
    body = captured[-1]["json_body"]
    assert body["msg_type"] == 2
    assert body["markdown"]["content"] == f"{AT_M1}收到"
    assert body["msg_id"] == "MSG9"


@pytest.mark.asyncio
async def test_group_multiple_mentions_and_at_all():
    captured = []
    adapter = _make_adapter(captured)
    await _group_chain(adapter).AtAll().At("M1").At("M2").Text("开会啦")
    body = captured[-1]["json_body"]
    assert body["msg_type"] == 2
    assert body["markdown"]["content"] == f"<qqbot-at-everyone />{AT_M1}{AT_M2}开会啦"


@pytest.mark.asyncio
async def test_group_mention_merged_into_raw_markdown():
    captured = []
    adapter = _make_adapter(captured)
    await _group_chain(adapter).At("M1").Markdown("**通知**")
    body = captured[-1]["json_body"]
    assert body["msg_type"] == 2
    assert body["markdown"] == {"content": f"{AT_M1}**通知**"}


@pytest.mark.asyncio
async def test_group_mention_with_keyboard_keeps_markdown_content():
    captured = []
    adapter = _make_adapter(captured)
    rows = [[{"label": "确认", "type": "callback", "data": "ok"}]]
    await _group_chain(adapter).At("M1").Keyboard(rows).Text("请选择")
    body = captured[-1]["json_body"]
    assert body["msg_type"] == 2
    assert body["markdown"]["content"] == f"{AT_M1}请选择"
    assert body["keyboard"] == {
        "content": {"rows": [[{"label": "确认", "type": 2, "data": "ok"}]]}
    }


@pytest.mark.asyncio
async def test_group_mention_with_media_not_inlined(caplog):
    captured = []
    adapter = _make_adapter(captured)
    with caplog.at_level(logging.WARNING, logger="qqbot.test.group_at"):
        await _group_chain(adapter).At("M1").Raw_ob12(
            [
                {"type": "image", "data": {"file": "https://a/b.png"}},
                {"type": "text", "data": {"text": "看图"}},
            ]
        )
    body = captured[-1]["json_body"]
    assert body["msg_type"] == 7
    assert body["media"] == {"file_info": "file_info"}
    assert body["content"] == "看图"
    assert "qqbot-at-user" not in body["content"]
    assert any("@" in rec.message for rec in caplog.records)


@pytest.mark.asyncio
async def test_group_mention_not_injected_into_template_markdown():
    captured = []
    adapter = _make_adapter(captured)
    kv = [{"key": "title", "value": "通知"}]
    await _group_chain(adapter).At("M1").Markdown(template_id=1, kv=kv)
    body = captured[-1]["json_body"]
    assert body["msg_type"] == 2
    assert body["markdown"] == {"kv": kv, "template_id": 1}


# ==================== 不受影响的路径 ====================


@pytest.mark.asyncio
async def test_group_text_without_mention_stays_plain():
    captured = []
    adapter = _make_adapter(captured)
    await _group_chain(adapter).Text("你好")
    body = captured[-1]["json_body"]
    assert body["msg_type"] == 0
    assert body["content"] == "你好"
    assert "markdown" not in body


@pytest.mark.asyncio
async def test_group_at_all_only_stays_plain():
    captured = []
    adapter = _make_adapter(captured)
    await _group_chain(adapter).AtAll().Text("公告")
    body = captured[-1]["json_body"]
    assert body["msg_type"] == 0
    assert body["content"] == "<qqbot-at-everyone />公告"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "target_type,target_id,expected_endpoint,expected_content",
    [
        ("user", "U1", "/v2/users/U1/messages", f"{AT_M1}你好"),
        ("channel", "C1", "/channels/C1/messages", "<@M1>你好"),
    ],
)
async def test_non_group_mention_text_stays_plain(
    target_type, target_id, expected_endpoint, expected_content
):
    captured = []
    adapter = _make_adapter(captured)
    await adapter._send_segments(
        [
            {"type": "mention", "data": {"user_id": "M1"}},
            {"type": "text", "data": {"text": "你好"}},
        ],
        target_type, target_id, account_id="default",
    )
    call = captured[-1]
    assert call["endpoint"] == expected_endpoint
    assert call["json_body"]["msg_type"] == 0
    assert call["json_body"]["content"] == expected_content
    assert "markdown" not in call["json_body"]
