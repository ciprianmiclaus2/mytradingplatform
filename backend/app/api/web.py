"""Web page pane support."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Query, Request

from app.schemas.errors import AppError
from app.web.embed import EmbedCheck, EmbedChecker, Origin, check_url

router = APIRouter(prefix="/web", tags=["web"])


@router.get("/embed-check", response_model=EmbedCheck)
def embed_check(
    request: Request,
    url: Annotated[str, Query(max_length=2048, description="The page to show (http or https)")],
    origin: Annotated[str, Query(max_length=256, description="The app's origin, e.g. http://localhost:5173")],
) -> EmbedCheck:
    """Whether the page's headers let the browser show it inside the app (advisory)."""
    try:
        page = check_url(url)
        Origin.parse(origin)
    except ValueError as exc:
        raise AppError(str(exc)) from exc
    checker: EmbedChecker = request.app.state.embed_checker
    return checker.check(page, origin)
