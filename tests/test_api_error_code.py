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


def test_unknown_code_49001_normalized_to_34100():
    """未知码 49001 有意归一化为 34100：原始 code/message 保留在 qqbot_raw，不做本地语义映射"""
    ad = _make_adapter()
    r = ad._normalize_api_result({"code": 49001, "message": "unknown error"}, 200)
    assert r["status"] == "failed"
    assert r["retcode"] == 34100
    assert r["message"] == "unknown error"
    assert r["qqbot_raw"]["code"] == 49001


def test_warning_codes_304023_304024_treated_as_success():
    """提示码 304023/304024 按成功响应返回，原始 code 保留在 qqbot_raw"""
    ad = _make_adapter()
    for code in (304023, 304024):
        r = ad._normalize_api_result({"code": code, "message": "warn"}, 200)
        assert r["status"] == "ok"
        assert r["retcode"] == 0
        assert r["qqbot_raw"]["code"] == code
