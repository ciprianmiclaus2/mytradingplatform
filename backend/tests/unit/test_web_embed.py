from __future__ import annotations

import httpx
import pytest

from app.web.embed import EmbedChecker, Origin, check_url, evaluate

APP = Origin.parse("http://localhost:5173")
PAGE = Origin.parse("https://example.com/page")


def allowed(**headers: str | list[str]) -> bool:
    items = [(k.replace("_", "-"), v) for k, vs in headers.items() for v in ([vs] if isinstance(vs, str) else vs)]
    return evaluate(httpx.Headers(items), APP, PAGE)[0]


def test_origins_and_urls() -> None:
    assert Origin.parse("https://Example.com/x") == Origin("https", "example.com", 443)
    assert Origin.parse("http://localhost:5173") == Origin("http", "localhost", 5173)
    assert check_url("  https://example.com/a?b=1 ") == "https://example.com/a?b=1"
    for bad in ("example.com", "ftp://example.com", "javascript:alert(1)", "https://", ""):
        with pytest.raises(ValueError):
            check_url(bad)


def test_no_headers_allows_embedding() -> None:
    assert allowed()


@pytest.mark.parametrize(("value", "ok"), [("DENY", False), ("deny", False), ("SAMEORIGIN", False),
                                           ("ALLOW-FROM https://x.com", True), ("SAMEORIGIN, DENY", False)])
def test_x_frame_options(value: str, ok: bool) -> None:
    assert allowed(x_frame_options=value) is ok


def test_sameorigin_allows_the_same_origin() -> None:
    same = Origin.parse("https://example.com")
    assert evaluate(httpx.Headers({"x-frame-options": "SAMEORIGIN"}), same, PAGE)[0]


@pytest.mark.parametrize(("policy", "ok"), [
    ("frame-ancestors 'none'", False),
    ("frame-ancestors", False),
    ("frame-ancestors 'self'", False),
    ("frame-ancestors *", True),
    ("default-src 'self'; frame-ancestors 'self' https://*.yahoo.com", False),
    ("frame-ancestors http:", True),
    ("frame-ancestors https:", False),
    ("frame-ancestors http://localhost:5173", True),
    ("frame-ancestors http://localhost:*", True),
    ("frame-ancestors localhost:5173", False),  # no scheme: must match the page's scheme (https)
    ("frame-ancestors http://localhost", False),  # default port 80 only
    ("frame-ancestors http://*.localhost:5173", False),
    ("default-src 'self'; script-src 'none'", True),  # no frame-ancestors: no restriction
])
def test_csp_frame_ancestors(policy: str, ok: bool) -> None:
    assert allowed(content_security_policy=policy) is ok


def test_csp_wins_over_x_frame_options_and_every_policy_must_allow() -> None:
    assert allowed(content_security_policy="frame-ancestors *", x_frame_options="DENY")
    assert not allowed(content_security_policy=["frame-ancestors *", "frame-ancestors 'none'"])


def test_csp_without_scheme_matches_page_scheme() -> None:
    http_page = Origin.parse("http://intranet.local")
    assert evaluate(httpx.Headers({"content-security-policy": "frame-ancestors localhost:5173"}), APP, http_page)[0]


def _checker(handler) -> EmbedChecker:  # type: ignore[no-untyped-def]
    return EmbedChecker(transport=httpx.MockTransport(handler))


def test_check_follows_redirects_and_reports_reason() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/old":
            return httpx.Response(301, headers={"location": "https://example.com/new"})
        return httpx.Response(200, headers={"x-frame-options": "DENY"}, text="<html/>")

    result = _checker(handler).check("https://example.com/old", "http://localhost:5173")
    assert result.url == "https://example.com/new" and result.embeddable is False
    assert "X-Frame-Options: DENY" in (result.reason or "")


def test_check_allows_and_handles_failures() -> None:
    ok = _checker(lambda r: httpx.Response(200, text="<html/>")).check("https://example.com", "http://localhost:5173")
    assert ok.embeddable is True and ok.reason is None

    def down(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused", request=request)

    unreachable = _checker(down).check("https://example.com", "http://localhost:5173")
    assert unreachable.embeddable is None and "Could not reach the site" in (unreachable.reason or "")

    forbidden = _checker(lambda r: httpx.Response(403)).check("https://example.com", "http://localhost:5173")
    assert forbidden.embeddable is None and "HTTP 403" in (forbidden.reason or "")

    loop = _checker(lambda r: httpx.Response(302, headers={"location": str(r.url)}))
    assert loop.check("https://example.com", "http://localhost:5173").reason == "The site redirected too many times"


def test_long_allow_lists_are_shortened_in_the_reason() -> None:
    policy = "frame-ancestors 'self' https://a.com https://b.com https://c.com https://d.com"
    reason = evaluate(httpx.Headers({"content-security-policy": policy}), APP, PAGE)[1]
    assert reason == "The site only allows being embedded by: 'self' https://a.com https://b.com and 2 more"
