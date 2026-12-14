"""bot_id 账户解析回归：_fetch_self_info 必须写入更新注册表（离线桩）。"""

import logging
from types import SimpleNamespace

import pytest

from QQBotAdapter.Core import QQBotAdapter


def _make_adapter():
    a = QQBotAdapter.__new__(QQBotAdapter)
    a.bot_id = ""
    a._bot_name = ""
    a.logger = logging.getLogger("qqbot.test.bot_id")
    a._bot_id_registry = {}
    a._accounts_data = {"default": SimpleNamespace(bot_id="", enabled=True)}
    a._runtimes = {}
    return a


@pytest.mark.asyncio
async def test_fetch_self_info_registers_bot_id_for_account_resolution():
    a = _make_adapter()
    rt = SimpleNamespace(
        name="default",
        config=SimpleNamespace(bot_id=""),
        bot_id="",
        user_name="",
    )

    async def fake_request(method, path, **kwargs):
        return {"status": "ok", "data": {"id": "bot-123", "username": "机器人"}}

    a._request = fake_request
    await a._fetch_self_info(rt)

    assert a._accounts_data["default"].bot_id == "bot-123"
    if hasattr(a, "update_bot_id"):
        assert a._bot_id_registry["bot-123"] == "default"
    name, _cfg = a._resolve_account("bot-123")
    assert name == "default"
