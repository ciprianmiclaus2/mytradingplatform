"""Does a web page allow being embedded (shown in an iframe) by the app?

Browsers refuse to show a page inside another site's frame when the page sends
``Content-Security-Policy: frame-ancestors ...`` that does not list the
embedding origin, or ``X-Frame-Options: DENY`` / ``SAMEORIGIN``. A blocked
frame just shows a blank or "refused to connect" box, and the embedding page
cannot detect that, so the backend fetches the page's headers and applies the
same rules. The page itself is still loaded directly by the user's browser.

The result is advisory: ``embeddable`` is ``None`` when the site could not be
checked, and the pane then simply tries to show it.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from urllib.parse import urlsplit

import httpx
from pydantic import BaseModel

logger = logging.getLogger(__name__)

CHECK_TIMEOUT_SECONDS = 8.0
MAX_REDIRECTS = 5
MAX_LISTED = 3  # allowed embedders named in a reason
# A browser-like request: some sites answer non-browser clients differently.
_HEADERS = {
    "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,*/*;q=0.8",
}
_DEFAULT_PORTS = {"http": 80, "https": 443}


class EmbedCheck(BaseModel):
    url: str
    """The page that was checked, after redirects."""
    embeddable: bool | None
    """False: the site blocks embedding. None: it could not be checked."""
    reason: str | None = None


@dataclass(frozen=True)
class Origin:
    scheme: str
    host: str
    port: int

    @classmethod
    def parse(cls, value: str) -> Origin:
        parts = urlsplit(value)
        scheme = parts.scheme.lower()
        if scheme not in _DEFAULT_PORTS or not parts.hostname:
            raise ValueError(f"Not an http(s) address: {value!r}")
        return cls(scheme, parts.hostname.lower(), parts.port or _DEFAULT_PORTS[scheme])


def check_url(url: str) -> str:
    """Validate a page address: http or https with a host. Returns it trimmed."""
    value = url.strip()
    Origin.parse(value)
    return value


# -- the browser's rules -----------------------------------------------------------------------------


def _source_matches(source: str, app: Origin, page: Origin) -> bool:
    """CSP source-expression matching for frame-ancestors (CSP Level 3, simplified to origins)."""
    src = source.strip()
    low = src.lower()
    if low == "*":
        return app.scheme in _DEFAULT_PORTS
    if low == "'self'":
        return app == page
    if low.startswith("'"):  # 'none' and keywords that do not apply to frame-ancestors
        return False
    if re.fullmatch(r"[a-z][a-z0-9+.\-]*:", low):  # scheme source, e.g. https:
        scheme = low[:-1]
        return app.scheme == scheme or (scheme == "http" and app.scheme == "https")

    match = re.fullmatch(r"(?:([a-z][a-z0-9+.\-]*)://)?(\*|\*\.[^/:]+|[^/:*]+)(?::(\*|\d+))?(?:/.*)?", low)
    if not match:
        return False
    scheme, host, port = match.groups()
    if scheme:
        if not (app.scheme == scheme or (scheme == "http" and app.scheme == "https")):
            return False
    elif not (app.scheme == page.scheme or (page.scheme == "http" and app.scheme == "https")):
        return False
    if host == "*":
        pass
    elif host.startswith("*."):
        if not app.host.endswith(host[1:]):
            return False
    elif app.host != host:
        return False
    if port == "*":
        return True
    if port is None:
        return app.port == _DEFAULT_PORTS.get(scheme or app.scheme)
    return app.port == int(port)


def frame_ancestors(csp_headers: list[str]) -> list[list[str]] | None:
    """The source lists of every frame-ancestors directive, or None if there are none."""
    found: list[list[str]] = []
    for header in csp_headers:
        for directive in header.split(";"):
            tokens = directive.split()
            if tokens and tokens[0].lower() == "frame-ancestors":
                found.append(tokens[1:])
    return found or None


def evaluate(headers: httpx.Headers, app: Origin, page: Origin) -> tuple[bool, str | None]:
    """Would a browser at ``app`` show this response in a frame? Returns (allowed, reason if not)."""
    policies = frame_ancestors(headers.get_list("content-security-policy"))
    if policies is not None:
        # Every policy must allow the embedding; X-Frame-Options is then ignored by browsers.
        for sources in policies:
            if not any(_source_matches(s, app, page) for s in sources):
                listed = " ".join(sources[:MAX_LISTED]) or "'none'"
                if len(sources) > MAX_LISTED:
                    listed += f" and {len(sources) - MAX_LISTED} more"
                return False, f"The site only allows being embedded by: {listed}"
        return True, None

    options = {v.strip().upper() for value in headers.get_list("x-frame-options") for v in value.split(",") if v.strip()}
    if "DENY" in options:
        return False, "The site does not allow being shown inside other pages (X-Frame-Options: DENY)"
    if "SAMEORIGIN" in options and app != page:
        return False, "The site only allows being shown inside its own pages (X-Frame-Options: SAMEORIGIN)"
    return True, None  # no header, or ALLOW-FROM (obsolete; ignored by current browsers)


# -- fetching ---------------------------------------------------------------------------------------------


class EmbedChecker:
    def __init__(self, *, timeout: float = CHECK_TIMEOUT_SECONDS, transport: httpx.BaseTransport | None = None) -> None:
        self.timeout = timeout
        self.transport = transport

    def check(self, url: str, app_origin: str) -> EmbedCheck:
        app = Origin.parse(app_origin)
        try:
            with httpx.Client(
                follow_redirects=True,
                max_redirects=MAX_REDIRECTS,
                timeout=self.timeout,
                headers=_HEADERS,
                transport=self.transport,
            ) as client, client.stream("GET", url) as response:
                headers, final_url, status = response.headers, str(response.url), response.status_code
        except httpx.TooManyRedirects:
            return EmbedCheck(url=url, embeddable=None, reason="The site redirected too many times")
        except httpx.HTTPError as exc:
            logger.info("embed check failed", extra={"url": url, "error": type(exc).__name__})
            return EmbedCheck(url=url, embeddable=None, reason=f"Could not reach the site ({type(exc).__name__})")

        allowed, reason = evaluate(headers, app, Origin.parse(final_url))
        if not allowed:
            return EmbedCheck(url=final_url, embeddable=False, reason=reason)
        if status >= 400:
            return EmbedCheck(url=final_url, embeddable=None,
                              reason=f"The site answered the check with HTTP {status}; it may still display")
        return EmbedCheck(url=final_url, embeddable=True)
