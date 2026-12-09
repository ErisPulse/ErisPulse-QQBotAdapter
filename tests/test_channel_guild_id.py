"""频道消息事件 guild_id 字段：独立 guild_id 与 group_id 别名并存

纯转换层测试：不实例化适配器、不发起网络请求。
"""

from QQBotAdapter.Converter import QQBotConverter


def _channel_raw(raw_type: str) -> dict:
    return {
        "id": "MSG1",
        "channel_id": "CH1",
        "guild_id": "GUILD1",
        "author": {"id": "U1", "username": "Alice"},
        "content": "hello",
        "timestamp": "2026-01-01T00:00:00+08:00",
    }


def test_at_message_create_has_independent_guild_id():
    converter = QQBotConverter()
    event = converter.convert(_channel_raw("AT_MESSAGE_CREATE"), "AT_MESSAGE_CREATE")
    assert event["type"] == "message"
    assert event["detail_type"] == "channel"
    assert event["channel_id"] == "CH1"
    assert event["guild_id"] == "GUILD1"
    # group_id 别名保留（既有下游契约）
    assert event["group_id"] == "GUILD1"


def test_message_create_has_independent_guild_id():
    converter = QQBotConverter()
    event = converter.convert(_channel_raw("MESSAGE_CREATE"), "MESSAGE_CREATE")
    assert event["detail_type"] == "channel"
    assert event["guild_id"] == "GUILD1"
    assert event["group_id"] == "GUILD1"


def test_channel_guild_id_defaults_empty_when_raw_missing():
    converter = QQBotConverter()
    raw = _channel_raw("AT_MESSAGE_CREATE")
    del raw["guild_id"]
    event = converter.convert(raw, "AT_MESSAGE_CREATE")
    assert event["guild_id"] == ""
    assert event["group_id"] == ""


def test_group_message_group_id_semantics_unchanged():
    """群消息 group_id 仍为 group_openid，不引入 guild_id"""
    converter = QQBotConverter()
    raw = {
        "id": "MSG2",
        "group_openid": "GOPEN1",
        "author": {"member_openid": "MOPEN1"},
        "content": "hi",
        "timestamp": "2026-01-01T00:00:00+08:00",
    }
    event = converter.convert(raw, "GROUP_AT_MESSAGE_CREATE")
    assert event["detail_type"] == "group"
    assert event["group_id"] == "GOPEN1"
    assert "guild_id" not in event