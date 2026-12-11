"""标准文件动作的真实能力与失败透传回归测试（离线桩）。"""

import asyncio
import base64
import hashlib
from types import SimpleNamespace

import pytest

from QQBotAdapter import Core as qq_core
from QQBotAdapter.Core import QQBotAdapter


def _make_adapter():
    a = QQBotAdapter.__new__(QQBotAdapter)
    a._fragment_uploads = {}
    a.logger = SimpleNamespace(
        debug=lambda *args, **kwargs: None,
        info=lambda *args, **kwargs: None,
        warning=lambda *args, **kwargs: None,
        error=lambda *args, **kwargs: None,
    )
    return a


def test_upload_file_group_returns_file_info(monkeypatch):
    a = _make_adapter()
    calls = []

    async def fake_request(method, endpoint, json_body=None, account_id=None, **kwargs):
        calls.append((method, endpoint, json_body))
        return a.make_response(data={"file_info": "FI/abc"})

    a._request = fake_request

    resp = asyncio.run(
        a.call_api(
            "upload_file",
            type="data",
            name="a.png",
            data=b"IMG",
            target_type="group",
            target_id="G1",
        )
    )

    assert resp["status"] == "ok"
    assert resp["data"]["file_id"] == "FI/abc"
    assert calls[0][1] == "/v2/groups/G1/files"
    assert calls[0][2]["file_data"] == base64.b64encode(b"IMG").decode()
    assert calls[0][2]["file_name"] == "a.png"


def test_upload_file_url_uses_platform_url(monkeypatch):
    a = _make_adapter()
    seen = {}

    async def fake_request(method, endpoint, json_body=None, account_id=None, **kwargs):
        seen.update(json_body)
        return a.make_response(data={"file_info": "FI/url"})

    a._request = fake_request

    resp = asyncio.run(
        a.call_api(
            "upload_file",
            type="url",
            name="a.jpg",
            url="https://r.example/a.jpg",
            target_type="user",
            target_id="U1",
        )
    )

    assert resp["status"] == "ok"
    assert resp["data"]["file_id"] == "FI/url"
    assert seen["url"] == "https://r.example/a.jpg"


def test_upload_file_missing_target_returns_10003(monkeypatch):
    a = _make_adapter()

    async def forbidden_request(*args, **kwargs):
        raise AssertionError("缺少目标时不应发起平台请求")

    a._request = forbidden_request

    resp = asyncio.run(a.call_api("upload_file", type="data", name="a.png", data=b"x"))

    assert resp["status"] == "failed"
    assert resp["retcode"] == 10003


def test_upload_file_platform_error_passthrough(monkeypatch):
    a = _make_adapter()

    async def fake_request(method, endpoint, json_body=None, account_id=None, **kwargs):
        return a.make_error(34100, "invalid payload", raw={"code": 11244})

    a._request = fake_request

    resp = asyncio.run(
        a.call_api(
            "upload_file",
            type="data",
            name="a.png",
            data=b"x",
            target_type="group",
            target_id="G1",
        )
    )

    assert resp["status"] == "failed"
    assert resp["retcode"] == 34100
    assert resp["message"] == "invalid payload"
    assert resp["qqbot_raw"]["code"] == 11244


def test_fragmented_upload_prepare_transfer_finish(monkeypatch):
    a = _make_adapter()
    chunked = {}

    async def fake_chunked(data, target_type, target_id, file_type, **kwargs):
        chunked.update(
            {
                "data": data,
                "target_type": target_type,
                "target_id": target_id,
                "file_type": file_type,
                "file_name": kwargs.get("file_name"),
            }
        )
        return a.make_response(data={"file_info": "FI/frag"})

    a._upload_media_chunked = fake_chunked

    prepared = asyncio.run(
        a.call_api(
            "upload_file_fragmented",
            stage="prepare",
            name="a.bin",
            total_size=4,
            target_type="group",
            target_id="G1",
        )
    )
    fid = prepared["data"]["file_id"]

    middle = asyncio.run(
        a.call_api("upload_file_fragmented_transfer", file_id=fid, offset=0, data=b"DA")
    )
    assert middle["status"] == "ok"
    asyncio.run(
        a.call_api("upload_file_fragmented_transfer", file_id=fid, offset=2, data=b"TA")
    )

    finished = asyncio.run(
        a.call_api(
            "upload_file_fragmented_finish",
            file_id=fid,
            sha256=hashlib.sha256(b"DATA").hexdigest(),
        )
    )

    assert finished["status"] == "ok"
    assert finished["data"]["file_id"] == "FI/frag"
    assert chunked["data"] == b"DATA"
    assert chunked["target_type"] == "group"
    assert chunked["target_id"] == "G1"
    assert a._fragment_uploads == {}


def test_fragmented_upload_offset_gap_returns_10003(monkeypatch):
    a = _make_adapter()

    prepared = asyncio.run(
        a.call_api(
            "upload_file_fragmented_prepare",
            name="a.bin",
            total_size=4,
            target_type="group",
            target_id="G1",
        )
    )
    fid = prepared["data"]["file_id"]

    resp = asyncio.run(
        a.call_api("upload_file_fragmented_transfer", file_id=fid, offset=2, data=b"TA")
    )

    assert resp["status"] == "failed"
    assert resp["retcode"] == 10003


def test_upload_media_chunked_runs_prepare_put_finish_merge(monkeypatch):
    a = _make_adapter()
    endpoints = []
    puts = []

    async def fake_request(method, endpoint, json_body=None, account_id=None, **kwargs):
        endpoints.append(endpoint)
        if endpoint.endswith("upload_prepare"):
            return a.make_response(
                data={
                    "upload_id": "u1",
                    "parts": [
                        {"index": 0, "presigned_url": "https://put/0", "block_size": 3},
                        {"index": 1, "presigned_url": "https://put/1", "block_size": 3},
                    ],
                }
            )
        if endpoint.endswith("upload_part_finish"):
            return a.make_response(data={})
        return a.make_response(data={"file_info": "FI/chunked"})

    async def fake_put(url, **kwargs):
        puts.append((url, kwargs.get("data")))

    a._request = fake_request
    monkeypatch.setattr(qq_core.client, "put", fake_put)

    result = asyncio.run(
        a._upload_media_chunked(
            b"abcdef", "user", "U1", 4, file_name="a.bin", return_result=True
        )
    )

    assert result["status"] == "ok"
    assert result["data"]["file_info"] == "FI/chunked"
    assert endpoints[0] == "/v2/users/U1/upload_prepare"
    assert endpoints[-1] == "/v2/users/U1/files"
    assert puts == [("https://put/0", b"abc"), ("https://put/1", b"def")]


def test_get_file_returns_10002(monkeypatch):
    a = _make_adapter()

    async def forbidden_request(*args, **kwargs):
        raise AssertionError("QQ 无下载接口，不应发起平台请求")

    a._request = forbidden_request

    resp = asyncio.run(a.call_api("get_file", file_id="FI/abc", type="data"))

    assert resp["status"] == "failed"
    assert resp["retcode"] == 10002
