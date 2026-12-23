"""下载线路：官方源 / 中国大陆镜像 / 自定义地址，以及「自动」模式的连通性探测与失败自动换线。

为什么需要它：hf-mirror.com 只镜像接口与小文件，大权重文件会 302 跳转到 Hugging Face 自己的 CDN
（``*.cdn.hf.co`` / ``cas-bridge.xethub.hf.co``）。中国大陆直连这些 CDN 时好时坏，海外网络访问镜像又会被
308 弹回官网。所以「哪条线路能用」只能实测，并且下载途中某条线路卡住时要能换到另一条继续。

线路规则（只在这里定义一次，界面与下载子进程都从这里取）：
- 官方源：huggingface.co，使用用户的代理设置与 Xet 设置。
- 中国大陆镜像：hf-mirror.com，固定直连、固定关闭 Xet（镜像不提供 Xet 读令牌）。
- 自定义地址：用户填的端点，使用代理与 Xet 设置。
- 自动：按探测结果在「官方源 / 中国大陆镜像」里选主线路，另一条作为备用线路，失败时自动切换。
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass
import time
from typing import Any, Callable, TypeVar
from urllib.parse import urlparse

import httpx

OFFICIAL_ENDPOINT = "https://huggingface.co"
MIRROR_ENDPOINT = "https://hf-mirror.com"
ROUTE_MODES = ("auto", "official", "mirror", "custom")

# 主线路出现这些错误时值得换线重试（网络类、CDN 不通、镜像缺文件/弹回官网、服务端临时错误）
_SWITCHABLE_CODES = {
    "NETWORK_TIMEOUT",
    "CDN_UNREACHABLE",
    "PROXY_ERROR",
    "SSL_CERT_ERROR",
    "XET_CHANNEL_ERROR",
    "HTTP_500",
    "HTTP_502",
    "HTTP_503",
    "HTTP_504",
}

_PROBE_REPO = "hf-internal-testing/tiny-random-gpt2"
_PROBE_WEIGHT = "hf-internal-testing/tiny-random-LlamaForCausalLM/resolve/main/model.safetensors"

T = TypeVar("T")


@dataclass(frozen=True)
class Route:
    """一条可直接用于联网的线路（端点 + 代理 + Xet 开关）。"""

    kind: str  # "official" | "mirror" | "custom"
    endpoint: str
    proxy_mode: str  # "system" | "none" | "manual"
    proxy_url: str
    xet_mode: str  # "auto" | "enabled" | "disabled"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> "Route | None":
        if not data:
            return None
        return cls(
            kind=str(data.get("kind") or "official"),
            endpoint=str(data.get("endpoint") or OFFICIAL_ENDPOINT),
            proxy_mode=str(data.get("proxy_mode") or "system"),
            proxy_url=str(data.get("proxy_url") or ""),
            xet_mode=str(data.get("xet_mode") or "auto"),
        )


def official_route(proxy_mode: str, proxy_url: str, xet_mode: str) -> Route:
    return Route("official", OFFICIAL_ENDPOINT, proxy_mode, proxy_url, xet_mode)


def mirror_route() -> Route:
    return Route("mirror", MIRROR_ENDPOINT, "none", "", "disabled")


def build_routes(
    route_mode: str,
    *,
    auto_choice: str,
    custom_endpoint: str,
    proxy_mode: str,
    proxy_url: str,
    xet_mode: str,
) -> tuple[Route, Route | None]:
    """按用户选择返回 (主线路, 备用线路)。只有「自动」模式有备用线路，手动选择的线路说一不二。"""
    official = official_route(proxy_mode, proxy_url, xet_mode)
    if route_mode == "official":
        return official, None
    if route_mode == "mirror":
        return mirror_route(), None
    if route_mode == "custom":
        endpoint = custom_endpoint.strip().rstrip("/") or OFFICIAL_ENDPOINT
        return Route("custom", endpoint, proxy_mode, proxy_url, xet_mode), None
    if auto_choice == "mirror":
        return mirror_route(), official
    return official, mirror_route()


def should_switch_route(advice_code: str, primary_kind: str) -> bool:
    """主线路的某个失败是否值得换到备用线路重试。镜像上的 404 可能只是镜像缺文件，也换线再试一次。"""
    if advice_code in _SWITCHABLE_CODES:
        return True
    return primary_kind == "mirror" and advice_code in {"REPO_404", "MIRROR_REDIRECT"}


def call_with_fallback(
    fn: Callable[[Route], T],
    primary: Route,
    fallback: Route | None,
    diagnose: Callable[[BaseException, Route], str],
) -> tuple[T, Route]:
    """先用主线路调用 ``fn``；遇到可换线的错误且有备用线路时，用备用线路再调用一次。

    ``diagnose`` 把异常映射成错误代码（由调用方注入 error_advisor，避免本模块反向依赖）。
    返回 (结果, 实际成功的线路)。
    """
    try:
        return fn(primary), primary
    except Exception as exc:
        if fallback is None or not should_switch_route(diagnose(exc, primary), primary.kind):
            raise
    return fn(fallback), fallback


# ---------------------------------------------------------------------------- 自动模式探测


@dataclass(frozen=True)
class RouteProbeResult:
    """一次线路探测的结果；文案由界面按当前语言生成。"""

    choice: str  # 自动模式应选的主线路："official" | "mirror"
    official_ok: bool
    official_ms: int | None
    # "direct_ok" 镜像与权重 CDN 都能直连 | "redirected_abroad" 出口不在中国大陆，镜像把请求弹回官网
    # "cdn_unreachable" 镜像能连但权重 CDN 直连不通 | "unreachable" 镜像本身连不上
    mirror_status: str
    cdn_host: str = ""


def _proxy_client_kwargs(proxy_mode: str, proxy_url: str) -> dict[str, Any]:
    if proxy_mode == "none":
        return {"trust_env": False}
    if proxy_mode == "manual" and proxy_url.strip():
        return {"trust_env": False, "proxy": proxy_url.strip()}
    return {"trust_env": True}


def probe_official(proxy_mode: str, proxy_url: str, timeout: float = 6.0) -> tuple[bool, int | None]:
    """用用户的代理设置访问官方 API，返回 (是否可达, 耗时毫秒)。"""
    started = time.perf_counter()
    try:
        with httpx.Client(
            follow_redirects=True,
            timeout=httpx.Timeout(timeout=timeout, connect=min(timeout, 5.0)),
            **_proxy_client_kwargs(proxy_mode, proxy_url),
        ) as client:
            resp = client.get(f"{OFFICIAL_ENDPOINT}/api/models/{_PROBE_REPO}")
    except Exception:
        return False, None
    return resp.status_code < 400, int((time.perf_counter() - started) * 1000)


def probe_mirror(timeout: float = 6.0, token: str = "") -> tuple[str, str]:
    """直连检测中国大陆镜像：入口是否可用、是否被弹回官网、权重文件跳转到的 CDN 能否直连。

    返回 (状态, 权重 CDN 主机名)。
    """
    mirror_host = urlparse(MIRROR_ENDPOINT).hostname or "hf-mirror.com"
    try:
        with httpx.Client(
            trust_env=False,
            follow_redirects=False,
            timeout=httpx.Timeout(timeout=timeout, connect=min(timeout, 4.0)),
        ) as client:
            resp = client.get(f"{MIRROR_ENDPOINT}/api/models/{_PROBE_REPO}")
            if resp.is_redirect and "huggingface.co" in resp.headers.get("location", "").lower():
                return "redirected_abroad", ""
            if resp.status_code >= 400:
                return "unreachable", ""

            headers = {"User-Agent": "hf_hub/probe"}
            if token.strip():
                headers["Authorization"] = f"Bearer {token.strip()}"
            w_resp = client.head(f"{MIRROR_ENDPOINT}/{_PROBE_WEIGHT}", headers=headers)
            location = w_resp.headers.get("location", "")
            if not (w_resp.is_redirect and location):
                return "direct_ok", ""
            cdn_host = (urlparse(location).hostname or "").lower()
            if "huggingface.co" in cdn_host:
                return "redirected_abroad", ""
            if not cdn_host or cdn_host == mirror_host:
                return "direct_ok", ""
            try:
                c_resp = client.get(location, headers={"Range": "bytes=0-0"})
            except Exception:
                return "cdn_unreachable", cdn_host
            return ("cdn_unreachable" if c_resp.status_code >= 400 else "direct_ok"), cdn_host
    except Exception:
        return "unreachable", ""


def choose_auto_route(official_ok: bool, mirror_status: str) -> str:
    """镜像与权重 CDN 都能直连时优先镜像（不耗代理流量）；否则官方源能通就用官方源。"""
    if mirror_status == "direct_ok":
        return "mirror"
    if official_ok:
        return "official"
    # 两边都不理想：镜像至少入口能连时仍优先镜像，小文件和接口还能用
    return "mirror" if mirror_status == "cdn_unreachable" else "official"


def probe_routes(proxy_mode: str, proxy_url: str, token: str = "", timeout: float = 6.0) -> RouteProbeResult:
    """并行探测两条线路（总耗时约等于单次超时），给出自动模式的选择。"""
    with ThreadPoolExecutor(max_workers=2) as pool:
        off_future = pool.submit(probe_official, proxy_mode, proxy_url, timeout)
        mir_future = pool.submit(probe_mirror, timeout, token)
        official_ok, official_ms = off_future.result()
        mirror_status, cdn_host = mir_future.result()
    return RouteProbeResult(
        choice=choose_auto_route(official_ok, mirror_status),
        official_ok=official_ok,
        official_ms=official_ms,
        mirror_status=mirror_status,
        cdn_host=cdn_host,
    )
