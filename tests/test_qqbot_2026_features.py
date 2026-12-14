"""QQBot 2026 文档增量：事件字段、卡片/引用接收、图文卡片、用户信息与素材/分享接口（离线桩）。"""

import logging
from types import SimpleNamespace

import pytest

from QQBotAdapter.Converter import QQBotConverter
from QQBotAdapter.Core import QQBotAdapter


def _group_raw(**overrides):
    raw = {
        "id": "MSG1",
        "author": {
            "member_openid": "U1",
            "member_nickname": "群昵称",
            "username": "账号昵称",
            "avatar": "https://avatar",
            "member_role": "admin",
            "union_openid": "UNION_U1",
        },
        "group_openid": "G1",
        "union_group_openid": "UNION_G1",
        "content": "hello",
        "message_type": 0,
        "timestamp": "2026-01-01T00:00:00+08:00",
    }
    raw.update(overrides)
    return raw


def test_group_message_new_fields():
    event = QQBotConverter().convert(_group_raw(), "GROUP_AT_MESSAGE_CREATE")
    assert event["user_id"] == "U1"
    assert event["user_nickname"] == "群昵称"
    assert event["user_avatar"] == "https://avatar"
    assert event["role"] == "admin"
    assert event["qqbot_member_nickname"] == "群昵称"
    assert event["qqbot_member_role"] == "admin"
    assert event["qqbot_union_openid"] == "UNION_U1"
    assert event["qqbot_union_group_openid"] == "UNION_G1"


def test_c2c_message_new_fields():
    raw = {
        "id": "M1",
        "author": {
            "user_openid": "U1",
            "username": "昵称",
            "avatar": "https://a",
            "union_openid": "UNION_U1",
        },
        "content": "hi",
        "message_type": 0,
        "timestamp": "2026-01-01T00:00:00+08:00",
    }
    event = QQBotConverter().convert(raw, "C2C_MESSAGE_CREATE")
    assert event["user_nickname"] == "昵称"
    assert event["user_avatar"] == "https://a"
    assert event["qqbot_union_openid"] == "UNION_U1"


def test_ark_and_quote_segments():
    converter = QQBotConverter()
    ark_event = converter.convert(
        _group_raw(
            message_type=3,
            ark_data={
                "prompt": "[QQ小程序]",
                "ark_type": "picture",
                "ark_name": "图片",
                "fields": {"title": "t"},
            },
        ),
        "GROUP_AT_MESSAGE_CREATE",
    )
    ark = [s for s in ark_event["message"] if s["type"] == "qqbot_ark"]
    assert ark and ark[0]["data"]["ark_type"] == "picture"

    quote_event = converter.convert(
        _group_raw(message_type=103, msg_elements=[{"content": "引用正文"}]),
        "GROUP_AT_MESSAGE_CREATE",
    )
    quote = [s for s in quote_event["message"] if s["type"] == "qqbot_quote"]
    assert quote and quote[0]["data"]["elements"][0]["content"] == "引用正文"


def _make_adapter(captured):
    adapter = QQBotAdapter.__new__(QQBotAdapter)
    adapter.logger = logging.getLogger("qqbot.test.2026")
    adapter._pending_msg_ids = {}

    adapter._resolve_account = lambda *args, **kwargs: (
        "default",
        SimpleNamespace(appid="app-1"),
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
            "data": {"username": "u", "avatar": "https://a", "union_openid": "uo",
                     "allow_proactive_msg": True},
            "message_id": "",
            "message": "",
        }

    adapter._request = fake_request
    adapter._register_outbound_message = lambda *args, **kwargs: None
    return adapter


@pytest.mark.asyncio
async def test_wakeup_and_markdown_force_verify():
    captured = []
    adapter = _make_adapter(captured)
    await adapter._send_segments(
        [{"type": "text", "data": {"text": "hello"}}],
        "user", "U1", account_id="default", is_wakeup=True,
    )
    body = captured[-1]["json_body"]
    assert body["is_wakeup"] is True
    assert "msg_id" not in body

    await adapter._send_segments(
        [{"type": "markdown", "data": {"content": "# t", "force_verify_image_resource": True}}],
        "group", "G1", account_id="default",
    )
    body = captured[-1]["json_body"]
    assert body["markdown"]["force_verify_image_resource"] is True


@pytest.mark.asyncio
async def test_card_send_payload_and_validation():
    captured = []
    adapter = _make_adapter(captured)
    await adapter._send_segments(
        [
            {
                "type": "qqbot_card",
                "data": {
                    "title": "标题",
                    "description": "描述",
                    "url": "https://example.com/a",
                    "pic_url": "https://example.com/b.png",
                },
            }
        ],
        "group", "G1", account_id="default",
    )
    body = captured[-1]["json_body"]
    assert body["msg_type"] == 8
    assert body["card"]["type"] == "tuwen"
    assert body["card"]["content"]["title"] == "标题"

    bad = await adapter._send_segments(
        [{"type": "qqbot_card", "data": {"title": "", "description": "d",
                                          "url": "https://a", "pic_url": "https://b"}}],
        "group", "G1", account_id="default",
    )
    assert bad["status"] == "failed"
    assert bad["retcode"] == 10003


@pytest.mark.asyncio
async def test_user_info_and_extension_endpoints():
    captured = []
    adapter = _make_adapter(captured)
    api = QQBotAdapter.Api(adapter)

    info = await api.get_user_info("U1")
    assert captured[-1]["endpoint"] == "/v2/users/U1/info"
    assert info["data"]["user_name"] == "u"
    assert info["data"]["qqbot_union_openid"] == "uo"
    assert info["data"]["qqbot_allow_proactive_msg"] is True

    await api.generate_url_link("cb")
    assert captured[-1]["endpoint"] == "/v2/generate_url_link"
    assert captured[-1]["json_body"] == {"callback_data": "cb"}

    await api.media_prepare("a.png", 10, "image/png", "m", "s")
    assert captured[-1]["endpoint"] == "/v2/media-images/prepare"

    await api.media_delete("img1")
    assert captured[-1]["method"] == "DELETE"
    assert captured[-1]["endpoint"] == "/v2/media-images/img1/delete"
