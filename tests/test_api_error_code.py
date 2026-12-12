"""QQBot 平台错误响应错误码：统一 34100，原始 code/响应进 qqbot_raw"""
from QQBotAdapter.Core import QQBotAdapter

# 未知码归一化映射以适配器类属性为单一真相
_NORMALIZATION = QQBotAdapter.ERROR_CODE_NORMALIZATION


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


def test_unknown_code_normalized_per_declared_mapping():
    """未知码按 ERROR_CODE_NORMALIZATION 声明归一化：原始 code/message 保留在 qqbot_raw"""
    assert _NORMALIZATION
    for source, target in _NORMALIZATION.items():
        ad = _make_adapter()
        r = ad._normalize_api_result({"code": source, "message": "unknown error"}, 200)
        assert r["status"] == "failed"
        assert r["retcode"] == target
        assert r["message"] == "unknown error"
        assert r["qqbot_raw"]["code"] == source


def test_warning_codes_304023_304024_treated_as_success():
    """提示码 304023/304024 按成功响应返回，原始 code 保留在 qqbot_raw"""
    ad = _make_adapter()
    for code in (304023, 304024):
        r = ad._normalize_api_result({"code": code, "message": "warn"}, 200)
        assert r["status"] == "ok"
        assert r["retcode"] == 0
        assert r["qqbot_raw"]["code"] == code
