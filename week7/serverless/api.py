"""Serve the Week 7 workspace and API from a Lambda-compatible ASGI app."""

import os
from datetime import date
from typing import Annotated
from uuid import UUID, uuid4

from botocore.exceptions import BotoCoreError, ClientError
from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from fastapi.staticfiles import StaticFiles

from week7.api import Login, sign_in_required
from week7.release_fixture import PROJECT, REQUESTER
from week7.reporting.models import Action, Edit, Generate, Reject, Report
from week7.reporting.store import TRANSITIONS
from week7.sessions import ACCESS_SECONDS, REFRESH_SECONDS
from week7.settings import ROOT, settings

from . import accounts
from .ddb import Conflict, database
from .reports import DATA_FORMAT, Reports


def create_app(db, cfg):
    app = FastAPI(title="Weekly reports", openapi_url=None)
    reports = Reports(db, limit=cfg.max_queued or 25, attempts=cfg.job_max_attempts, lease=cfg.job_lease_seconds)
    bearer = HTTPBearer(auto_error=False)
    auth_type = Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]
    secure = cfg.secure_cookies
    cookie = "__Host-week7-refresh" if secure else "week7-local-refresh"

    @app.middleware("http")
    async def interface(request: Request, call_next):
        if request.method in {"POST", "PATCH"} and request.headers.get("content-type", "").split(";", 1)[0].strip().lower() != "application/json":
            return JSONResponse({"detail": "JSON requests required."}, 415)
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.exception_handler(RequestValidationError)
    async def invalid(request, error):
        return JSONResponse({"detail": "Invalid request fields."}, 422)

    @app.exception_handler(ClientError)
    @app.exception_handler(BotoCoreError)
    async def unavailable(request, error):
        return JSONResponse({"detail": "Storage temporarily unavailable."}, 503)

    @app.exception_handler(Conflict)
    async def changed(request, error):
        return JSONResponse({"detail": "A concurrent change occurred. Retry."}, 409)

    def actor(credentials: auth_type):
        user = accounts.access_actor(db, credentials.credentials) if credentials else None
        if user is None:
            raise sign_in_required()
        return user

    User = Annotated[str, Depends(actor)]

    def browser_request(request):
        if request.headers.get("sec-fetch-site") in {"cross-site", "same-site"}:
            raise HTTPException(403, "Use the report workspace to sign in.")

    def issue(response, tokens):
        access, refresh = tokens
        response.set_cookie(cookie, refresh, max_age=REFRESH_SECONDS, secure=secure, httponly=True, samesite="strict")
        return {"access_token": access, "token_type": "Bearer", "expires_in": ACCESS_SECONDS}

    @app.post("/api/auth/login")
    def login(request: Request, response: Response, payload: Login):
        browser_request(request)
        return issue(response, accounts.login(db, payload.username, payload.password))

    @app.post("/api/auth/refresh")
    def refresh(request: Request, response: Response):
        browser_request(request)
        tokens = accounts.refresh(db, request.cookies.get(cookie))
        if tokens is None:
            raise sign_in_required()
        return issue(response, tokens)

    @app.post("/api/auth/logout", status_code=204)
    def logout(request: Request, response: Response, credentials: auth_type):
        browser_request(request)
        accounts.logout(db, request.cookies.get(cookie), credentials.credentials if credentials else None)
        response.delete_cookie(cookie, secure=secure, httponly=True, samesite="strict")

    @app.get("/readyz")
    def ready():
        db.get("QUEUE", "COUNT")
        return {"status": "ready", "release": os.environ.get("WEEK7_IMAGE_REVISION", os.environ.get("WEEK7_RELEASE", "local")),
                "data_format": DATA_FORMAT, "queue_transport": "sqs"}

    @app.get("/api/today")
    def today():
        return {"as_of": date.today().isoformat()}

    @app.get("/api/me")
    def me(user: User):
        return {"actor": user, "projects": accounts.memberships(db, user)}

    @app.get("/api/reports")
    def recent(project_id: str, user: User):
        return reports.recent(user, project_id)

    @app.post("/api/reports", status_code=202)
    def generate(payload: Generate, user: User, response: Response,
                 idempotency_key: Annotated[UUID | None, Header()] = None):
        if payload.demo_scenario:
            raise HTTPException(422, "Demo scenarios are unavailable in account mode.")
        if payload.project_id == PROJECT and user != REQUESTER:
            raise HTTPException(403, "Release check requester required.")
        job = reports.enqueue(user, payload, str(idempotency_key or uuid4()))
        response.headers["Location"] = "/api/jobs/" + job["job_id"]
        return job

    @app.get("/api/jobs")
    def queue(user: User, offset: Annotated[int, Query(ge=0, le=10000)] = 0,
              limit: Annotated[int, Query(ge=1, le=100)] = 25):
        return reports.queue(user, offset, limit)

    @app.get("/api/jobs/{job_id}")
    def job(job_id: UUID, user: User):
        return reports.job_view(reports.job(user, str(job_id)), user)

    @app.post("/api/jobs/{job_id}/retry", status_code=202)
    def retry(job_id: UUID, user: User):
        return reports.retry(user, str(job_id))

    @app.get("/api/jobs/{job_id}/activity")
    def activity(job_id: UUID, user: User):
        current = reports.job(user, str(job_id))
        events = db.query(current["pk"], "EVENT#", limit=250, reverse=True)
        return {"job": reports.job_view(current, user), "events": [
            {key: value for key, value in event.items() if key not in ("pk", "sk", "etag")}
            for event in reversed(events)
        ]}

    @app.get("/api/reports/{rid}")
    def read(rid: UUID, user: User) -> Report:
        return reports.read(user, str(rid))

    @app.get("/api/runs/{rid}")
    def trace(rid: UUID, user: User):
        run = db.get("RUN#" + str(rid))
        if not run:
            raise HTTPException(404, "Unavailable project or record.")
        accounts.authorize(db, user, run["project_id"], True)
        return {key: value for key, value in run.items() if key not in ("pk", "sk", "etag")}

    def mutation(action, model):
        def mutate(rid: UUID, payload: model, user: User) -> Report:
            return reports.change(user, str(rid), action, payload)

        mutate.__name__ = action
        return mutate

    app.patch("/api/reports/{rid}")(mutation("edit", Edit))
    for action in TRANSITIONS:
        app.post("/api/reports/{rid}/" + action)(mutation(action, Reject if action == "reject" else Action))
    app.mount("/", StaticFiles(directory=ROOT / "web", html=True))
    return app


def local_app():
    return create_app(database(), settings())
