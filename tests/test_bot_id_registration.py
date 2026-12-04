"""
运行期 bot_id 注册回归测试（issue #2）

覆盖：
- ``_fetch_self_info`` 获取 /users/@me 后写入框架 ``_bot_id_registry`` 并持久化
- WebSocket READY → ``_on_account_ready`` 同样完成注册
- 多账户各注册各的 bot_id，第二账户不会被首账户抢占
- 旧框架（无 ``update_bot_id``）退化为账户快照 ``rt.config.bot_id``

桩化 HTTP 与配置存储：不发起真实网络请求，也不写真实 config/config.toml。
"""

import asyncio
import copy
from types import SimpleNamespace

import pytest
from ErisPulse.Core import logger as global_logger
import ErisPulse.Core.Bases.adapter as adapter_module

from QQBotAdapter.Core import QQBotAdapter


requires_update_bot_id = pytest.mark.skipif(
    not hasattr(QQBotAdapter, "update_bot_id"),
    reason="ErisPulse < 2.12.0 无 update_bot_id",
)


class _FakeConfigManager:
    """内存配置存储（替代框架 ConfigManager，避免污染真实配置）"""

    def __init__(self, data):
        self.data = copy.deepcopy(data)
        self.set_calls = []

    def _lookup(self, key):
        cur = self.data
        for part in key.split("."):
            if not isinstance(cur, dict) or part not in cur:
                return None
            cur = cur[part]
        return cur

    def getConfig(self, key, *args, **kwargs):
        return self._lookup(key)

    def setConfig(self, key, value, *args, **kwargs):
        self.set_calls.append((key, value))
        parts = key.split(".")
        cur = self.data
        for part in parts[:-1]:
            nxt = cur.get(part)
            if not isinstance(nxt, dict):
                nxt = {}
                cur[part] = nxt
            cur = nxt
        cur[parts[-1]] = value
        return True

    def setConfigTemplate(self, *args, **kwargs):
        return True


def make_adapter(monkeypatch, accounts=("acc1",)):
    """构造不连线的适配器；配置读写走内存假实现"""
    config = _FakeConfigManager(
        {
            "QQBot_Adapter": {
                "accounts": {
                    name: {
                        "appid": f"app-{name}",
                        "secret": f"sec-{name}",
                        "enabled": True,
                        "bot_id": "",
                    }
                    for name in accounts
                }
            }
        }
    )
    monkeypatch.setattr(adapter_module.config_mgr, "getConfig", config.getConfig)
    monkeypatch.setattr(adapter_module.config_mgr, "setConfig", config.setConfig)
    monkeypatch.setattr(
        adapter_module.config_mgr, "setConfigTemplate", config.setConfigTemplate
    )

    emitted = []

    async def _emit(event):
        emitted.append(event)

    sdk_stub = SimpleNamespace(
        logger=SimpleNamespace(get_child=lambda name, relative=False: global_logger),
        adapter=SimpleNamespace(emit=_emit),
    )
    adapter = QQBotAdapter(sdk_instance=sdk_stub)
    return adapter, config


@requires_update_bot_id
def test_fetch_self_info_registers_bot_id(monkeypatch):
    """a) /users/@me 成功后 registry / 解析 / 配置持久化全部到位"""
    adapter, config = make_adapter(monkeypatch)
    rt = adapter._get_runtime("acc1", adapter._accounts_data["acc1"])

    async def fake_request(method, path, **kwargs):
        assert (method, path) == ("GET", "/users/@me")
        return {
            "status": "ok",
            "retcode": 0,
            "data": {"id": "BOT123", "username": "qqbot"},
        }

    monkeypatch.setattr(adapter, "_request", fake_request)

    asyncio.run(adapter._fetch_self_info(rt))

    assert adapter._bot_id_registry["BOT123"] == "acc1"
    assert adapter._resolve_account("BOT123")[0] == "acc1"
    assert (
        "QQBot_Adapter.accounts.acc1.bot_id",
        "BOT123",
    ) in config.set_calls
    assert rt.config.bot_id == "BOT123"


@requires_update_bot_id
def test_on_account_ready_registers_bot_id(monkeypatch):
    """b) WS READY → _on_account_ready 同样注册并持久化"""
    adapter, config = make_adapter(monkeypatch)
    rt = adapter._get_runtime("acc1", adapter._accounts_data["acc1"])
    rt.bot_id = "BOT999"
    rt.user_name = "qqbot"

    asyncio.run(adapter._on_account_ready(rt))

    assert adapter._bot_id_registry["BOT999"] == "acc1"
    assert adapter._resolve_account("BOT999")[0] == "acc1"
    assert (
        "QQBot_Adapter.accounts.acc1.bot_id",
        "BOT999",
    ) in config.set_calls
    assert rt.config.bot_id == "BOT999"


@requires_update_bot_id
def test_multiple_accounts_register_distinct_bot_ids(monkeypatch):
    """d) 多账户各注册各的 bot_id，acc2 不得回退到 acc1"""
    adapter, config = make_adapter(monkeypatch, accounts=("acc1", "acc2"))
    rt1 = adapter._get_runtime("acc1", adapter._accounts_data["acc1"])
    rt2 = adapter._get_runtime("acc2", adapter._accounts_data["acc2"])

    async def fake_request(method, path, account_id=None, **kwargs):
        assert (method, path) == ("GET", "/users/@me")
        bot_ids = {"acc1": "BOT1", "acc2": "BOT2"}
        return {
            "status": "ok",
            "retcode": 0,
            "data": {"id": bot_ids[account_id], "username": account_id},
        }

    monkeypatch.setattr(adapter, "_request", fake_request)

    asyncio.run(adapter._fetch_self_info(rt1))
    asyncio.run(adapter._fetch_self_info(rt2))

    assert adapter._bot_id_registry == {"BOT1": "acc1", "BOT2": "acc2"}
    assert adapter._resolve_account("BOT1")[0] == "acc1"
    assert adapter._resolve_account("BOT2")[0] == "acc2"
    assert config.set_calls == [
        ("QQBot_Adapter.accounts.acc1.bot_id", "BOT1"),
        ("QQBot_Adapter.accounts.acc2.bot_id", "BOT2"),
    ]


def test_register_bot_id_without_framework_method(monkeypatch):
    """c) 旧框架无 update_bot_id：不报错，退化为账户快照"""
    adapter, config = make_adapter(monkeypatch)
    rt = adapter._get_runtime("acc1", adapter._accounts_data["acc1"])
    rt.bot_id = "BOT777"

    monkeypatch.setattr(adapter, "update_bot_id", None, raising=False)

    adapter._register_bot_id(rt)

    assert rt.config.bot_id == "BOT777"
    assert config.set_calls == []


def test_register_bot_id_swallows_framework_error(monkeypatch):
    """update_bot_id 抛错不阻断连接流程，快照兜底仍然生效"""
    adapter, _ = make_adapter(monkeypatch)
    rt = adapter._get_runtime("acc1", adapter._accounts_data["acc1"])
    rt.bot_id = "BOT555"

    def boom(account_name, bot_id):
        raise RuntimeError("framework blew up")

    monkeypatch.setattr(adapter, "update_bot_id", boom)

    adapter._register_bot_id(rt)

    assert rt.config.bot_id == "BOT555"
