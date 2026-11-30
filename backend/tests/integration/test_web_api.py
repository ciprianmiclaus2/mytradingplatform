from __future__ import annotations

import httpx
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from tests.fakes import FakeProvider


def _site(request: httpx.Request) -> httpx.Response:
    if request.url.host == "blocked.example":
        return httpx.Response(200, headers={"content-security-policy": "frame-ancestors 'self'"})
    return httpx.Response(200, text="<html>ok</html>")


def test_embed_check(settings: Settings) -> None:
    app = create_app(settings, provider=FakeProvider(), web_transport=httpx.MockTransport(_site))
    with TestClient(app) as api:
        origin = "http://localhost:5173"
        ok = api.get("/api/web/embed-check", params={"url": "https://open.example/chart", "origin": origin})
        assert ok.status_code == 200 and ok.json() == {"url": "https://open.example/chart", "embeddable": True, "reason": None}

        blocked = api.get("/api/web/embed-check", params={"url": "https://blocked.example/", "origin": origin}).json()
        assert blocked["embeddable"] is False and "'self'" in blocked["reason"]

        bad = api.get("/api/web/embed-check", params={"url": "javascript:alert(1)", "origin": origin})
        assert bad.status_code == 400 and bad.json()["error"]["message"].startswith("Not an http(s) address")
        assert api.get("/api/web/embed-check", params={"url": "https://open.example"}).status_code == 422
