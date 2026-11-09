"""QQBot 平台错误响应错误码：统一 34100，原始 code/响应进 qqbot_raw"""
from QQBotAdapter.Core import QQBotAdapter


def _make_adapter() -> QQBotAdapter:
    return QQBotAdapter.__new__(QQBotAdapter)


def test_platform_error_retcode_34100():
    ad = _make_adapter()
    r = ad._normalize_api_result({"code": 11244, "message": "invalid payload"}, 200)
    assert r["retcode"] == 34100
    assert r["qqbot_raw"]["code"] == 11244


def test_http_error_retcode_34100():
    ad = _make_adapter()
    r = ad._normalize_api_result({"code": 500, "message": "server error"}, 500)
    assert r["retcode"] == 34100
    assert r["qqbot_raw"]["code"] == 500
