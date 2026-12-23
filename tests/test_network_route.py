"""测试下载线路：线路组合规则、失败换线判定、自动模式选线与镜像探测分类。"""

import httpx
import pytest

from hf_downloader.core.network_route import (
    MIRROR_ENDPOINT,
    OFFICIAL_ENDPOINT,
    Route,
    build_routes,
    call_with_fallback,
    choose_auto_route,
    should_switch_route,
)


def _routes(mode: str, auto_choice: str = "official", custom: str = ""):
    return build_routes(
        mode, auto_choice=auto_choice, custom_endpoint=custom, proxy_mode="manual", proxy_url="http://127.0.0.1:1", xet_mode="enabled"
    )


def test_build_routes_manual_modes_have_no_fallback():
    official, fb = _routes("official")
    assert (official.kind, official.endpoint, official.proxy_mode, official.xet_mode, fb) == (
        "official", OFFICIAL_ENDPOINT, "manual", "enabled", None
    )
    mirror, fb = _routes("mirror")
    # 镜像线路固定直连 + 关闭 Xet，不继承用户的代理 / Xet 设置
    assert (mirror.endpoint, mirror.proxy_mode, mirror.proxy_url, mirror.xet_mode, fb) == (MIRROR_ENDPOINT, "none", "", "disabled", None)
    custom, fb = _routes("custom", custom="https://hub.example.com/")
    assert (custom.kind, custom.endpoint, custom.proxy_mode, fb) == ("custom", "https://hub.example.com", "manual", None)
    # 自定义地址为空时不至于拼出非法地址
    assert _routes("custom")[0].endpoint == OFFICIAL_ENDPOINT


def test_build_routes_auto_uses_probe_choice_with_the_other_as_fallback():
    primary, fallback = _routes("auto", auto_choice="mirror")
    assert (primary.kind, fallback.kind) == ("mirror", "official")
    primary, fallback = _routes("auto", auto_choice="official")
    assert (primary.kind, fallback.kind) == ("official", "mirror")
    assert fallback.xet_mode == "disabled"


def test_route_dict_roundtrip():
    route = _routes("auto")[0]
    assert Route.from_dict(route.to_dict()) == route
    assert Route.from_dict(None) is None


@pytest.mark.parametrize(
    ("code", "kind", "expected"),
    [
        ("NETWORK_TIMEOUT", "official", True),
        ("CDN_UNREACHABLE", "mirror", True),
        ("XET_CHANNEL_ERROR", "official", True),
        ("HTTP_503", "official", True),
        ("REPO_404", "mirror", True),  # 镜像可能只是缺这个仓库
        ("REPO_404", "official", False),
        ("HTTP_401", "official", False),
        ("HTTP_403_GATED", "mirror", False),
        ("DISK_FULL", "official", False),
    ],
)
def test_should_switch_route(code: str, kind: str, expected: bool):
    assert should_switch_route(code, kind) is expected


def test_call_with_fallback_switches_only_on_switchable_errors():
    primary, fallback = _routes("auto", auto_choice="mirror")
    calls: list[str] = []

    def flaky(route: Route) -> str:
        calls.append(route.kind)
        if route.kind == "mirror":
            raise httpx.ConnectTimeout("timed out")
        return "ok"

    def diagnose(exc: BaseException, route: Route) -> str:
        return "NETWORK_TIMEOUT" if isinstance(exc, httpx.TimeoutException) else "HTTP_401"

    assert call_with_fallback(flaky, primary, fallback, diagnose) == ("ok", fallback)
    assert calls == ["mirror", "official"]

    def unauthorized(route: Route) -> str:
        raise PermissionError("401")

    with pytest.raises(PermissionError):
        call_with_fallback(unauthorized, primary, fallback, diagnose)
    # 手动线路没有备用线路，错误原样抛出
    with pytest.raises(httpx.ConnectTimeout):
        call_with_fallback(flaky, primary, None, diagnose)


@pytest.mark.parametrize(
    ("official_ok", "mirror_status", "expected"),
    [
        (True, "direct_ok", "mirror"),
        (False, "direct_ok", "mirror"),
        (True, "redirected_abroad", "official"),
        (True, "cdn_unreachable", "official"),
        (False, "cdn_unreachable", "mirror"),
        (False, "unreachable", "official"),
    ],
)
def test_choose_auto_route(official_ok: bool, mirror_status: str, expected: str):
    assert choose_auto_route(official_ok, mirror_status) == expected


def test_probe_mirror_classifies_routes(monkeypatch):
    from hf_downloader.core import network_route

    class _FakeClient:
        def __init__(self, routes: dict[str, object]):
            self._routes = routes
            self.seen_headers: list[tuple[str, dict[str, str]]] = []

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def get(self, url: str, headers: dict[str, str] | None = None):
            self.seen_headers.append((url, headers or {}))
            val = self._routes[url]
            if isinstance(val, Exception):
                raise val
            return val

        def head(self, url: str, headers: dict[str, str] | None = None):
            self.seen_headers.append((url, headers or {}))
            val = self._routes[url]
            if isinstance(val, Exception):
                raise val
            return val

    api_url = "https://hf-mirror.com/api/models/hf-internal-testing/tiny-random-gpt2"
    weight_url = "https://hf-mirror.com/hf-internal-testing/tiny-random-LlamaForCausalLM/resolve/main/model.safetensors"

    # 1. API 直接 308 弹回官网 -> redirected_abroad（出口不在中国大陆）
    monkeypatch.setattr(
        network_route.httpx,
        "Client",
        lambda **kwargs: _FakeClient({api_url: httpx.Response(308, headers={"location": "https://huggingface.co/api/models/x"})}),
    )
    assert network_route.probe_mirror() == ("redirected_abroad", "")

    # 2. API 200 + 权重 HEAD 302 到 us.aws.cdn.hf.co + Range GET 206 -> direct_ok（并验证透传 Token）
    cdn_url = "https://us.aws.cdn.hf.co/xet-bridge-us/demo/blob"
    client2 = _FakeClient(
        {
            api_url: httpx.Response(200),
            weight_url: httpx.Response(302, headers={"location": cdn_url}),
            cdn_url: httpx.Response(206),
        }
    )
    monkeypatch.setattr(network_route.httpx, "Client", lambda **kwargs: client2)
    assert network_route.probe_mirror(token="hf_test_tok") == ("direct_ok", "us.aws.cdn.hf.co")
    assert any(u == weight_url and h.get("Authorization") == "Bearer hf_test_tok" for u, h in client2.seen_headers)

    # 3. API 200 + 权重 HEAD 302 到 cas-bridge.xethub.hf.co + Range GET 超时 -> cdn_unreachable
    xet_url = "https://cas-bridge.xethub.hf.co/xet-bridge-us/demo/blob"
    monkeypatch.setattr(
        network_route.httpx,
        "Client",
        lambda **kwargs: _FakeClient(
            {
                api_url: httpx.Response(200),
                weight_url: httpx.Response(302, headers={"location": xet_url}),
                xet_url: httpx.ConnectTimeout("timed out"),
            }
        ),
    )
    assert network_route.probe_mirror() == ("cdn_unreachable", "cas-bridge.xethub.hf.co")

    # 4. API 200 + 权重 HEAD 200（无外部跳转）-> direct_ok
    monkeypatch.setattr(
        network_route.httpx,
        "Client",
        lambda **kwargs: _FakeClient({api_url: httpx.Response(200), weight_url: httpx.Response(200)}),
    )
    assert network_route.probe_mirror()[0] == "direct_ok"
