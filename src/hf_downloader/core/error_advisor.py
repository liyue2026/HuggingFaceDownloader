"""网络与 Hugging Face 异常诊断器：把底层异常翻译成当前界面语言的通俗建议，并脱敏 Token。

分类原则（踩过坑）：错误信息里出现 ``xethub`` 不代表是 Xet 引擎的问题——关闭 Xet 后，镜像站仍会把大文件
302 跳转到 ``cas-bridge.xethub.hf.co`` 这类 CDN，直连不通时报的是普通网络超时。所以：
- 只有真正启用了 Xet（``xet_active``）或异常类型就是 ``XetDownloadError`` 时才归为 Xet 问题；
- 网络类异常的地址落在 HF 文件 CDN 上时，归为「文件 CDN 连不上」，建议换线路而不是去关 Xet。
"""

from __future__ import annotations

import errno
import re

import httpx
from huggingface_hub.errors import (
    GatedRepoError,
    HfHubHTTPError,
    RepositoryNotFoundError,
    RevisionNotFoundError,
    XetDownloadError,
)
from huggingface_hub.utils._http import parse_ratelimit_headers

from .i18n import t
from .models import ErrorAdvice

_TOKEN_RE = re.compile(r"hf_[A-Za-z0-9]{8,}")
_BEARER_RE = re.compile(r"(Bearer\s+)[A-Za-z0-9._\-]+", re.IGNORECASE)
_CDN_HOST_RE = re.compile(r"[a-z0-9.-]*(?:cdn\.hf\.co|xethub\.hf\.co|cdn-lfs[a-z0-9-]*\.hf\.co)", re.IGNORECASE)
_NETWORK_KEYWORDS = (
    "timed out",
    "timeout",
    "connection",
    "ssl",
    "certificate",
    "eof",
    "reset by peer",
    "client has been closed",
    "network",
)


def sanitize_secret_text(text: str) -> str:
    """脱敏日志或异常中的 Hugging Face Token 与 Authorization 头。"""
    if not text:
        return ""
    masked = _TOKEN_RE.sub("hf_***", text)
    return _BEARER_RE.sub(r"\1***", masked)


def _extract_http_status(exc: BaseException) -> tuple[int | None, httpx.Response | None]:
    if isinstance(exc, HfHubHTTPError):
        resp = getattr(exc, "response", None)
        if resp is not None:
            return getattr(resp, "status_code", None), resp
    if isinstance(exc, httpx.HTTPStatusError):
        return exc.response.status_code, exc.response
    return None, None


def _advice(code: str, key: str, raw_detail: str, retryable: bool, **fmt: object) -> ErrorAdvice:
    title_key = f"err.{key}.title"
    hint_key = f"err.{key}.hint"
    return ErrorAdvice(
        code=code,
        short_title=t(title_key, **fmt),
        friendly_hint=t(hint_key, **fmt),
        raw_detail=raw_detail,
        retryable=retryable,
        title_key=title_key,
        hint_key=hint_key,
        fmt_kwargs=tuple(fmt.items()),
    )


def _failed_request_host(exc: BaseException) -> str:
    request = getattr(exc, "request", None) if isinstance(exc, httpx.RequestError) else None
    try:
        return (request.url.host or "") if request is not None else ""
    except Exception:
        return ""


def diagnose_exception(
    exc: BaseException,
    endpoint: str = "",
    has_token: bool = False,
    xet_active: bool = True,
) -> ErrorAdvice:
    """将底层异常翻译为面向用户的排障建议与重试策略判断。

    ``xet_active``：当前下载是否真的在用 Xet 引擎（关闭 Xet 时传 False，避免误报 Xet 问题）。
    """
    raw_detail = sanitize_secret_text(f"{type(exc).__name__}: {exc}")
    status_code, resp = _extract_http_status(exc)
    lower_msg = raw_detail.lower()

    if isinstance(exc, GatedRepoError) or status_code == 403:
        return _advice("HTTP_403_GATED", "gated", raw_detail, False)
    if status_code == 401 or "401 unauthorized" in lower_msg:
        return _advice("HTTP_401", "auth_bad_token" if has_token else "auth_required", raw_detail, False)
    if isinstance(exc, RevisionNotFoundError):
        return _advice("REVISION_NOT_FOUND", "revision", raw_detail, False)
    if isinstance(exc, RepositoryNotFoundError) or status_code == 404:
        return _advice("REPO_404", "not_found", raw_detail, False)
    if status_code == 429 or "429 too many requests" in lower_msg:
        return _rate_limit_advice(resp, raw_detail)
    if isinstance(exc, OSError) and (getattr(exc, "errno", None) == errno.ENOSPC or getattr(exc, "winerror", None) == 112):
        return _advice("DISK_FULL", "disk_full", raw_detail, False)
    if isinstance(exc, httpx.ProxyError) or "proxy" in lower_msg or "socks" in lower_msg:
        return _advice("PROXY_ERROR", "proxy", raw_detail, True)
    if isinstance(exc, XetDownloadError):
        return _advice("XET_CHANNEL_ERROR", "xet", raw_detail, True)

    is_network = isinstance(exc, (httpx.TimeoutException, httpx.NetworkError, httpx.RemoteProtocolError)) or any(
        k in lower_msg for k in _NETWORK_KEYWORDS
    )
    cdn_match = _CDN_HOST_RE.search(_failed_request_host(exc)) or _CDN_HOST_RE.search(lower_msg)
    if is_network and cdn_match:
        return _advice("CDN_UNREACHABLE", "cdn", raw_detail, True, host=cdn_match.group(0))
    if xet_active and ("xet" in lower_msg or "cas-server" in lower_msg or "request middleware error" in lower_msg):
        return _advice("XET_CHANNEL_ERROR", "xet", raw_detail, True)
    if is_network:
        on_mirror = "hf-mirror" in endpoint.lower()
        if "certificate" in lower_msg or "ssl" in lower_msg:
            return _advice("SSL_CERT_ERROR", "ssl_mirror" if on_mirror else "ssl", raw_detail, True)
        return _advice("NETWORK_TIMEOUT", "network_mirror" if on_mirror else "network", raw_detail, True)
    if status_code is not None and 500 <= status_code < 600:
        return _advice(f"HTTP_{status_code}", "server", raw_detail, True, status=status_code)
    return _advice("UNKNOWN_ERROR", "unknown", raw_detail, True)


def _rate_limit_advice(resp: httpx.Response | None, raw_detail: str) -> ErrorAdvice:
    reset_seconds: int | None = None
    if resp is not None:
        try:
            rl = parse_ratelimit_headers(resp.headers)
            if rl and rl.reset_in_seconds > 0:
                reset_seconds = int(rl.reset_in_seconds)
        except Exception:
            pass
    hint_key = "err.rate_limit.hint_wait" if reset_seconds else "err.rate_limit.hint"
    fmt_items: tuple[tuple[str, int], ...] = (("seconds", reset_seconds),) if reset_seconds else ()
    hint = t(hint_key, **dict(fmt_items))
    return ErrorAdvice(
        code="HTTP_429_RATELIMIT",
        short_title=t("err.rate_limit.title"),
        friendly_hint=hint,
        raw_detail=raw_detail,
        retryable=True,
        retry_after_seconds=reset_seconds,
        title_key="err.rate_limit.title",
        hint_key=hint_key,
        fmt_kwargs=fmt_items,
    )
