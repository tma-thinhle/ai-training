"""Serve only named HTML pages. Account and RAG APIs stay in week4.api."""

from pathlib import Path

from fastapi import APIRouter
from fastapi.responses import FileResponse, RedirectResponse

WEB_ROOT = Path(__file__).resolve().parent
STATIC_ROOT = WEB_ROOT / "static"
router = APIRouter(include_in_schema=False)


def page(name: str) -> FileResponse:
    return FileResponse(WEB_ROOT / "pages" / name, headers={
        "Cache-Control": "no-store",
        "X-Content-Type-Options": "nosniff",
        "Content-Security-Policy": "default-src 'self'; object-src 'none'; base-uri 'none'; "
                                   "frame-ancestors 'none'; form-action 'self'",
    })


@router.get("/")
def home():
    return RedirectResponse("/login")


@router.get("/login")
def login_page():
    return page("login.html")


@router.get("/signup")
def signup_page():
    return page("signup.html")


@router.get("/ask")
def ask_page():
    return page("ask.html")
