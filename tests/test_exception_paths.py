"""异常路径：连接失败/Hello 超时/坏帧/坏时间戳的留痕与软降级（离线桩）。"""

import asyncio
import logging
from types import SimpleNamespace

import pytest

from ErisPulse.Core.Bases.websocket import WSMessage
from QQBotAdapter import WebSocket as ws_module
from QQBotAdapter.Converter import QQBotConverter
from QQBotAdapter.WebSocket import QQBotWebSocket


def _make_client(logger_name="qqbot.test.ws"):
    adapter = SimpleNamespace(logger=logging.getLogger(logger_name))
    rt = SimpleNamespace(bot_id="b1")
    client = QQBotWebSocket(adapter, "main", rt)
    return client


@pytest.mark.asyncio
async def test_connect_failure_logs_error_and_returns_false(monkeypatch, caplog):
    """断线：网关连接抛异常时记 error 留痕并返回 False（由主循环退避重连）。"""
    client = _make_client()

    async def broken_connect(url):
        raise ConnectionError("stub reset")

    monkeypatch.setattr(ws_module.client, "ws_connect", broken_connect)
    with caplog.at_level(logging.DEBUG):
        ok = await client._connect("wss://stub.invalid/")

    assert ok is False
    assert any(r.levelno == logging.ERROR and "连接失败" in r.message for r in caplog.records)
    assert any("main" in r.message for r in caplog.records)


@pytest.mark.asyncio
async def test_hello_timeout_logs_error_and_closes(monkeypatch, caplog):
    """超时：Hello 等待超时记 error、关闭连接并返回 False。"""
    client = _make_client()
    client.HELLO_TIMEOUT = 0.01
    closed = []

    class _HangWS:
        closed = False

        async def receive(self):
            await asyncio.sleep(3600)

        async def close(self):
            closed.append(True)

    async def fake_connect(url):
        return _HangWS()

    monkeypatch.setattr(ws_module.client, "ws_connect", fake_connect)
    with caplog.at_level(logging.DEBUG):
        ok = await client._connect("wss://stub.invalid/")

    assert ok is False
    assert closed == [True]
    assert any(r.levelno == logging.ERROR and "Hello 超时" in r.message for r in caplog.records)


@pytest.mark.asyncio
async def test_non_json_frame_skipped_with_warning(caplog):
    """坏响应：非 JSON 帧记 warning 后跳过，监听不崩溃并正常退出。"""
    client = _make_client()
    client._connected = True
    frames = [
        SimpleNamespace(type=WSMessage.TEXT, data="not-json{{{"),
        SimpleNamespace(type=WSMessage.CLOSE, data=None),
    ]

    class _SeqWS:
        closed = False

        async def receive(self):
            return frames.pop(0)

    client.ws = _SeqWS()
    with caplog.at_level(logging.DEBUG):
        await client._listen()

    assert client._connected is False
    assert any(r.levelno == logging.WARNING and "非 JSON" in r.message for r in caplog.records)
    assert not any("not-json" in r.message for r in caplog.records)


@pytest.mark.asyncio
async def test_listen_disconnect_logs_error(caplog):
    """断线：监听中连接异常记 error 留痕，连接标记复位。"""
    client = _make_client()
    client._connected = True

    class _BrokenWS:
        closed = False

        async def receive(self):
            raise ConnectionResetError("stub peer reset")

    client.ws = _BrokenWS()
    with caplog.at_level(logging.DEBUG):
        await client._listen()

    assert client._connected is False
    assert any(r.levelno == logging.ERROR and "监听异常" in r.message for r in caplog.records)


def test_converter_bad_timestamp_degrades_to_zero(caplog):
    """坏响应：无法解析的时间戳软降级为 0 并 debug 留痕。"""
    conv = QQBotConverter()
    conv._logger = logging.getLogger("qqbot.test.conv")
    with caplog.at_level(logging.DEBUG):
        assert conv._parse_timestamp("not-a-timestamp") == 0
    assert any("回落 0" in r.message for r in caplog.records)


def test_converter_logger_failure_falls_back_to_stdlib(caplog):
    """注入日志器自身抛异常时回退标准 logging 留痕，不中断调用。"""
    conv = QQBotConverter()

    class _BrokenLogger:
        def debug(self, msg):
            raise RuntimeError("stub logger broken")

    conv._logger = _BrokenLogger()
    with caplog.at_level(logging.DEBUG):
        conv._debug("探针消息")
    assert any("日志器故障" in r.message for r in caplog.records)