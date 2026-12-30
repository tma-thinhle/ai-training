import logging
import os
from dataclasses import replace
from datetime import date
from typing import Annotated
from uuid import UUID, uuid4

import psycopg
from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import sessions
from .auth import DEMO_USERS, authenticate, authorize, identity
from .db import connect
from .reporting import activity, jobs, store
from .reporting.models import Action, Edit, Generate, Reject, Report
from .settings import ROOT, settings
from week7.release_fixture import PROJECT, REQUESTER


class Login(BaseModel):
    username: str = Field(min_length=1, max_length=128)
    password: str = Field(min_length=1, max_length=256)


def sign_in_required():
    return HTTPException(401, "Sign in to use Weekly reports.", headers={"WWW-Authenticate": "Bearer"})


def create_app(config=None):
    cfg = config or replace(settings(), accounts=True)
    accounts = getattr(cfg, "accounts", False)
    app = FastAPI(title="Weekly reports", openapi_url=None if accounts else "/openapi.json")
    bearer = HTTPBearer(auto_error=False)
    secure = getattr(cfg, "secure_cookies", True)
    refresh_cookie = "__Host-week7-refresh" if secure else "week7-local-refresh"

    @app.middleware("http")
    async def fresh_interface(request: Request, call_next):
        if accounts and request.method in {"POST", "PATCH"}:
            media_type = request.headers.get("content-type", "").split(";", 1)[0].strip().lower()
            if media_type != "application/json":
                return JSONResponse({"detail": "JSON requests required."}, 415)
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.exception_handler(RequestValidationError)
    async def invalid(request: Request, exc):
        return JSONResponse({"detail": "Invalid request fields."}, 422)

    @app.exception_handler(psycopg.Error)
    async def unavailable(request: Request, exc):
        ref = str(uuid4())
        logging.getLogger(__name__).error("Database unavailable %s %s", ref, exc.sqlstate)
        return JSONResponse({"detail": "Database unavailable.", "run_id": ref}, 503)

    def current_user(
        credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
        actor: Annotated[str | None, Header(alias="X-Demo-User")] = None,
    ) -> str:
        if accounts:
            if credentials is None:
                raise sign_in_required()
            with connect(cfg) as db:
                user = sessions.current_actor(db, credentials.credentials)
            if user is None:
                raise sign_in_required()
            return user
        if actor not in DEMO_USERS:
            raise HTTPException(403, "Turn on Authorize to use Weekly reports.")
        with connect(cfg) as db:
            return identity(db, actor)

    DemoUser = Annotated[str, Depends(current_user)]
    QueueResponse = jobs.AccountQueuePage if accounts else jobs.QueuePage

    if accounts:
        def browser_request(request):
            if request.headers.get("sec-fetch-site") in {"cross-site", "same-site"}:
                raise HTTPException(403, "Use the report workspace to sign in.")

        def token_response(response, tokens):
            access, refresh = tokens
            response.set_cookie(refresh_cookie, refresh, max_age=sessions.REFRESH_SECONDS,
                                secure=secure, httponly=True, samesite="strict")
            return {"access_token": access, "token_type": "Bearer", "expires_in": sessions.ACCESS_SECONDS}

        @app.post("/api/auth/login")
        def login(request: Request, response: Response, payload: Login):
            browser_request(request)
            with connect(cfg) as db:
                allowed = sessions.allow_login(db, payload.username)
                actor = None
                if allowed:
                    try:
                        actor = authenticate(db, payload.username, payload.password)
                    except HTTPException as exc:
                        if exc.status_code != 401:
                            raise
                if actor:
                    sessions.clear_attempts(db, payload.username)
                    tokens = sessions.start(db, actor)
            if not allowed:
                raise HTTPException(429, "Too many sign-in attempts. Try again later.",
                                    headers={"Retry-After": str(sessions.LOGIN_SECONDS)})
            if actor is None:
                raise HTTPException(401, "Invalid username or password.")
            return token_response(response, tokens)

        @app.post("/api/auth/refresh")
        def refresh(request: Request, response: Response):
            browser_request(request)
            with connect(cfg) as db:
                tokens = sessions.rotate(db, request.cookies.get(refresh_cookie))
            if tokens is None:
                raise sign_in_required()
            return token_response(response, tokens)

        @app.post("/api/auth/logout", status_code=204)
        def logout(request: Request, response: Response,
                   credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]):
            browser_request(request)
            with connect(cfg) as db:
                sessions.logout(db, request.cookies.get(refresh_cookie), credentials.credentials if credentials else None)
            response.delete_cookie(refresh_cookie, secure=secure, httponly=True, samesite="strict")

    @app.get("/api/access-mode")
    def access_mode():
        return {"accounts": accounts}

    @app.get("/readyz", include_in_schema=False)
    def ready():
        try:
            with connect(cfg) as db:
                db.execute("SELECT actor FROM users LIMIT 0")
                db.execute("SELECT attempt, error_code, telemetry_gap FROM report_jobs LIMIT 0")
                if accounts:
                    db.execute("SELECT actor FROM account_passwords LIMIT 0")
                    db.execute("SELECT id FROM auth_sessions LIMIT 0")
        except psycopg.Error:
            return JSONResponse({"status": "unavailable"}, 503)
        return {"status": "ready", "release": os.environ.get("WEEK7_RELEASE", "local")}

    @app.get("/api/today")
    def today():
        return JSONResponse(
            {"as_of": date.today().isoformat()}, headers={"Cache-Control": "no-store"}
        )

    @app.get("/api/me")
    def me(actor: DemoUser):
        with connect(cfg) as db:
            identity(db, actor)
            rows = db.execute(
                "SELECT project_id,role FROM memberships WHERE actor=%s ORDER BY project_id",
                (actor,),
            ).fetchall()
            return {"actor": actor, "projects": rows}

    @app.get("/api/reports")
    def recent(project_id: str, actor: DemoUser):
        with connect(cfg) as db:
            authorize(db, actor, project_id)
            return db.execute(
                """SELECT reports.id,sprint_id,as_of,state,reports.revision,updated,
                    reports.created,reports.creator,complete,
                    COALESCE(NULLIF(v.title,''), reports.project_id || ' weekly status — ' || as_of::text) AS title
                FROM reports JOIN runs USING(run_id)
                JOIN report_versions v ON v.id=reports.id AND v.revision=reports.revision
            WHERE reports.project_id=%s ORDER BY updated DESC LIMIT 30""",
                (project_id,),
            ).fetchall()

    @app.post("/api/reports", status_code=202)
    def generate(
        payload: Generate, actor: DemoUser, response: Response,
        idempotency_key: Annotated[UUID | None, Header()] = None,
    ) -> jobs.Job:
        if accounts and payload.demo_scenario is not None:
            raise HTTPException(422, "Demo scenarios are unavailable in account mode.")
        if accounts and payload.project_id == PROJECT and actor != REQUESTER:
            raise HTTPException(403, "Release check requester required.")
        payload = payload.model_copy(update={"as_of": date.today()})
        with connect(cfg) as db:
            if getattr(cfg, "max_queued", 0):
                job = jobs.enqueue(db, actor, payload, idempotency_key or uuid4(), max_queued=cfg.max_queued)
            else:
                job = jobs.enqueue(db, actor, payload, idempotency_key or uuid4())
        response.headers["Location"] = f"/api/jobs/{job['job_id']}"
        return job

    @app.get("/api/jobs")
    def queue(
        actor: DemoUser, offset: Annotated[int, Query(ge=0)] = 0,
        limit: Annotated[int, Query(ge=1, le=100)] = 25,
    ) -> QueueResponse:
        with connect(cfg) as db:
            if accounts:
                return jobs.recent(db, offset, limit, actor=actor)
            return jobs.recent(db, offset, limit)

    @app.get("/api/jobs/{job_id}")
    def job_status(job_id: UUID, actor: DemoUser) -> jobs.Job:
        with connect(cfg) as db:
            return jobs.read(db, actor, job_id, max_attempts=cfg.job_max_attempts if accounts else 0)

    if accounts:
        @app.post("/api/jobs/{job_id}/retry", status_code=202)
        def retry_job(job_id: UUID, actor: DemoUser) -> jobs.Job:
            with connect(cfg) as db:
                return jobs.retry(db, actor, job_id, max_attempts=cfg.job_max_attempts, max_queued=cfg.max_queued)

    @app.get("/api/jobs/{job_id}/activity")
    def job_activity(job_id: UUID, actor: DemoUser) -> jobs.JobActivity:
        with connect(cfg) as db:
            job = jobs.read(db, actor, job_id, max_attempts=cfg.job_max_attempts if accounts else 0)
            return {"job": job, "events": activity.read(db, job_id)}

    @app.get("/api/reports/{rid}")
    def report(rid: UUID, actor: DemoUser) -> Report:
        with connect(cfg) as db:
            return store.read(db, actor, rid, require_peer=accounts)

    @app.get("/api/runs/{rid}")
    def trace(rid: UUID, actor: DemoUser):
        with connect(cfg) as db:
            run = db.execute("SELECT * FROM runs WHERE run_id=%s", (rid,)).fetchone()
            if not run:
                raise HTTPException(404, "Unavailable project or record.")
            authorize(db, actor, run["project_id"], True)
            return run

    def mutation(action, model):
        def apply(rid: UUID, payload: model, actor: DemoUser) -> Report:
            with connect(cfg) as db:
                return store.change(db, actor, rid, action, payload, require_peer=accounts)

        apply.__name__ = action
        return apply

    app.patch("/api/reports/{rid}")(mutation("edit", Edit))
    for action in store.TRANSITIONS:
        app.post("/api/reports/{rid}/" + action)(
            mutation(action, Reject if action == "reject" else Action)
        )
    app.mount("/", StaticFiles(directory=ROOT / "web", html=True))
    return app


app = create_app()
