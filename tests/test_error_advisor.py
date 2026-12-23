"""测试网络/权限异常诊断建议、CDN 与 Xet 误判修复以及敏感信息脱敏。"""

import httpx

from hf_downloader.core.error_advisor import diagnose_exception, sanitize_secret_text
from hf_downloader.core.i18n import set_language, t


def test_sanitize_secret_text_masks_tokens():
    raw = "Authorization: Bearer hf_AbCdEfGhIjKlMnOpQrStUvWxYz failed on hf_1234567890"
    cleaned = sanitize_secret_text(raw)
    assert "hf_AbCdEfGhIjKlMnOpQrStUvWxYz" not in cleaned
    assert "hf_1234567890" not in cleaned
    assert "hf_***" in cleaned


def test_diagnose_http_errors_and_proxy():
    req = httpx.Request("GET", "https://huggingface.co/api/models/test/repo")

    resp_401 = httpx.Response(401, request=req)
    adv_401 = diagnose_exception(httpx.HTTPStatusError("401", request=req, response=resp_401), has_token=False)
    assert adv_401.code == "HTTP_401"
    assert adv_401.retryable is False

    resp_403 = httpx.Response(403, request=req)
    adv_403 = diagnose_exception(httpx.HTTPStatusError("403", request=req, response=resp_403), has_token=True)
    assert adv_403.code == "HTTP_403_GATED"
    assert adv_403.retryable is False

    resp_429 = httpx.Response(429, headers={"ratelimit": '"api";r=0;t=42'}, request=req)
    adv_429 = diagnose_exception(httpx.HTTPStatusError("429", request=req, response=resp_429))
    assert adv_429.code == "HTTP_429_RATELIMIT"
    assert adv_429.friendly_hint == t("err.rate_limit.hint_wait", seconds=42)
    assert adv_429.retry_after_seconds == 42
    assert adv_429.retryable is True

    adv_proxy = diagnose_exception(httpx.ProxyError("proxy refused"))
    assert adv_proxy.code == "PROXY_ERROR"
    assert adv_proxy.retryable is True


def test_cdn_timeout_is_not_reported_as_xet_problem_when_xet_is_off():
    """回归：用中国大陆镜像（Xet 已关）时，大文件 302 到 cas-bridge.xethub.hf.co 直连超时，
    旧版只因消息里有 "xet" 就报「Xet 加速引擎异常」。现在应报 CDN 不通，并给出换线建议。"""
    cdn_req = httpx.Request("GET", "https://cas-bridge.xethub.hf.co/xet-bridge-us/abc")
    exc = httpx.ConnectTimeout("timed out", request=cdn_req)
    advice = diagnose_exception(exc, endpoint="https://hf-mirror.com", xet_active=False)
    assert advice.code == "CDN_UNREACHABLE"
    assert "cas-bridge.xethub.hf.co" in advice.friendly_hint
    assert advice.retryable is True

    # 消息里提到 xet，但没在用 Xet：不得归为 Xet 通道故障
    other = diagnose_exception(RuntimeError("xet hash mismatch in metadata"), xet_active=False)
    assert other.code != "XET_CHANNEL_ERROR"
    # 真的在用 Xet 时仍能识别 Xet 通道故障
    assert diagnose_exception(RuntimeError("request middleware error"), xet_active=True).code == "XET_CHANNEL_ERROR"


def test_mirror_network_error_gets_mirror_specific_hint():
    exc = httpx.ConnectError("connection refused", request=httpx.Request("GET", "https://hf-mirror.com/api/models/a/b"))
    advice = diagnose_exception(exc, endpoint="https://hf-mirror.com")
    assert advice.code == "NETWORK_TIMEOUT"
    assert advice.friendly_hint == t("err.network_mirror.hint")


def test_advice_follows_interface_language():
    set_language("zh_CN")
    try:
        advice = diagnose_exception(httpx.ProxyError("proxy refused"))
        assert advice.short_title == t("err.proxy.title")
        assert any("\u4e00" <= ch <= "\u9fff" for ch in advice.short_title)
    finally:
        set_language("en")
