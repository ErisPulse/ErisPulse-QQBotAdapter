"""协议健壮性：op11 心跳 ACK 超时判定半开、重连退避封顶、分片阈值覆盖（离线桩）。"""

import asyncio
from types import SimpleNamespace

import pytest

from QQBotAdapter import Core as qqbot_core
from QQBotAdapter import WebSocket as ws_module
from QQBotAdapter.Core import QQBotAdapter
from QQBotAdapter.WebSocket import QQBotWebSocket


class _NullLogger:
    def debug(self, *args, **kwargs):
        pass

    def info(self, *args, **kwargs):
        pass

    def warning(self, *args, **kwargs):
        pass

    def error(self, *args, **kwargs):
        pass


class _FakeWS:
    def __init__(self):
        self.closed = False
        self.close_calls = 0
        self.sent = []

    async def send_json(self, payload):
        self.sent.append(payload)

    async def close(self):
        self.close_calls += 1
        self.closed = True


def _make_ws_client():
    adapter = SimpleNamespace(logger=_NullLogger())
    rt = SimpleNamespace(bot_id="b1")
    client = QQBotWebSocket(adapter, "main", rt)
    client.ws = _FakeWS()
    client._connected = True
    client.heartbeat_interval = 10
    return client


@pytest.mark.asyncio
async def test_heartbeat_unacked_closes_half_open(monkeypatch):
    """心跳发出后一个间隔内未收到 op11 ACK：判定半开，关闭连接触发重连。"""
    client = _make_ws_client()
    ws = client.ws
    real_sleep = asyncio.sleep

    async def fake_sleep(seconds):
        await real_sleep(0)

    monkeypatch.setattr(ws_module.asyncio, "sleep", fake_sleep)

    await asyncio.wait_for(client._heartbeat_loop(), timeout=1)

    assert len(ws.sent) == 1
    assert ws.sent[0]["op"] == QQBotWebSocket.OP_HEARTBEAT
    assert ws.close_calls == 1
    assert client._connected is False


@pytest.mark.asyncio
async def test_heartbeat_ack_keeps_connection(monkeypatch):
    """收到 op11 ACK 时连接保持，不误关。"""
    client = _make_ws_client()
    sleeps = []

    async def fake_sleep(seconds):
        sleeps.append(seconds)
        # 模拟 ACK 到达
        await client._handle_message({"op": QQBotWebSocket.OP_HEARTBEAT_ACK})
        if len(sleeps) >= 2:
            client._connected = False

    monkeypatch.setattr(ws_module.asyncio, "sleep", fake_sleep)

    await asyncio.wait_for(client._heartbeat_loop(), timeout=1)

    assert len(client.ws.sent) == 2
    assert client.ws.close_calls == 0


@pytest.mark.asyncio
async def test_op11_clears_ack_pending():
    """op11 处理清除 ACK 挂起标记。"""
    client = _make_ws_client()
    client._heartbeat_ack_pending = True

    await client._handle_message({"op": QQBotWebSocket.OP_HEARTBEAT_ACK})

    assert client._heartbeat_ack_pending is False


@pytest.mark.asyncio
async def test_reconnect_wait_capped(monkeypatch):
    """重连等待指数增长并封顶 RECONNECT_MAX_DELAY。"""
    client = _make_ws_client()
    waits = []

    async def fake_sleep(seconds):
        waits.append(seconds)

    monkeypatch.setattr(ws_module.asyncio, "sleep", fake_sleep)

    for _ in range(8):
        assert await client._wait_reconnect() is True

    assert waits[0] == client.RECONNECT_BASE_DELAY * 2
    assert waits[-1] == client.RECONNECT_MAX_DELAY
    assert waits == sorted(waits)


def _make_adapter():
    a = QQBotAdapter.__new__(QQBotAdapter)
    a._platform = None
    a._accounts_data = {"main": SimpleNamespace(enabled=True, appid="appid", secret="s")}
    a.logger = _NullLogger()
    return a


@pytest.mark.asyncio
async def test_bytes_over_threshold_use_chunked_upload(monkeypatch):
    """超过 CHUNK_THRESHOLD 的字节走分片上传（upload_prepare）。"""
    a = _make_adapter()
    monkeypatch.setattr(qqbot_core, "CHUNK_THRESHOLD", 10)
    paths = []

    async def fake_request(method, path, **kwargs):
        paths.append(path)
        return {"status": "failed", "retcode": 34100, "message": "stop"}

    a._request = fake_request

    await a._upload_media(b"x" * 20, "group", "g1", 1)

    assert paths == ["/v2/groups/g1/upload_prepare"]


@pytest.mark.asyncio
async def test_bytes_under_threshold_single_upload(monkeypatch):
    """不超过 CHUNK_THRESHOLD 的字节单次 file_data 上传。"""
    a = _make_adapter()
    monkeypatch.setattr(qqbot_core, "CHUNK_THRESHOLD", 10)
    calls = []

    async def fake_request(method, path, **kwargs):
        calls.append((path, kwargs.get("json_body")))
        return {"status": "ok", "data": {"file_info": "fi"}}

    a._request = fake_request

    result = await a._upload_media(b"x" * 5, "group", "g1", 1)

    assert result == "fi"
    assert calls[0][0] == "/v2/groups/g1/files"
    assert "file_data" in calls[0][1]


@pytest.mark.asyncio
async def test_url_fallback_over_threshold_use_chunked(monkeypatch):
    """URL 直传被拒回退下载后，超过阈值同样走分片上传。"""
    a = _make_adapter()
    monkeypatch.setattr(qqbot_core, "CHUNK_THRESHOLD", 10)
    paths = []

    async def fake_request(method, path, **kwargs):
        paths.append(path)
        if path.endswith("/files") and "url" in (kwargs.get("json_body") or {}):
            return {"status": "failed", "retcode": 34100, "message": "url rejected"}
        return {"status": "failed", "retcode": 34100, "message": "stop"}

    async def fake_download(url):
        return b"x" * 20

    a._request = fake_request
    a._download_media_bytes = fake_download

    await a._upload_media("https://stub.invalid/a.png", "group", "g1", 1)

    assert paths == ["/v2/groups/g1/files", "/v2/groups/g1/upload_prepare"]

@pytest.mark.asyncio
async def test_heartbeat_starts_only_after_ready():
    """READY 后才启动心跳（提前发送会因网关未鉴权无 ACK 而误判半开）"""
    adapter = SimpleNamespace(logger=_NullLogger(), bot_id="")

    async def _on_account_ready(rt):
        pass

    adapter._on_account_ready = _on_account_ready
    rt = SimpleNamespace(bot_id="", user_name="")
    client = QQBotWebSocket(adapter, "main", rt)
    client.ws = _FakeWS()
    client._connected = True
    client.heartbeat_interval = 10

    await client._handle_message(
        {
            "op": 0,
            "s": 1,
            "t": "READY",
            "d": {"session_id": "sid", "user": {"id": "bot-1", "username": "bot"}},
        }
    )
    assert client.heartbeat_task is not None
    client._connected = False
    client.heartbeat_task.cancel()
    try:
        await client.heartbeat_task
    except asyncio.CancelledError:
        pass


@pytest.mark.asyncio
async def test_heartbeat_starts_after_resumed():
    adapter = SimpleNamespace(logger=_NullLogger(), bot_id="")
    rt = SimpleNamespace(bot_id="b1")
    client = QQBotWebSocket(adapter, "main", rt)
    client.ws = _FakeWS()
    client._connected = True
    client.heartbeat_interval = 10

    await client._handle_message({"op": 0, "s": 2, "t": "RESUMED", "d": ""})
    assert client.heartbeat_task is not None
    client._connected = False
    client.heartbeat_task.cancel()
    try:
        await client.heartbeat_task
    except asyncio.CancelledError:
        pass
