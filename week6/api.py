import logging
from datetime import date
from typing import Annotated
from uuid import UUID, uuid4

import psycopg
from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from .auth import authorize, identity
from .db import connect
from .reporting import activity, jobs, store
from .reporting.models import Action, Edit, Generate, Reject, Report
from .settings import ROOT, settings


def create_app(config=None):
    app = FastAPI(title="Weekly reports")
    cfg = config or settings()

    @app.middleware("http")
    async def fresh_interface(request: Request, call_next):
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

    def demo_user(actor: Annotated[str | None, Header(alias="X-Demo-User")] = None) -> str:
        if actor is None:
            raise HTTPException(403, "Turn on Authorize to use Weekly reports.")
        with connect(cfg) as db:
            return identity(db, actor)

    DemoUser = Annotated[str, Depends(demo_user)]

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
        payload = payload.model_copy(update={"as_of": date.today()})
        with connect(cfg) as db:
            job = jobs.enqueue(db, actor, payload, idempotency_key or uuid4())
        response.headers["Location"] = f"/api/jobs/{job['job_id']}"
        return job

    @app.get("/api/jobs")
    def queue(
        actor: DemoUser, offset: Annotated[int, Query(ge=0)] = 0,
        limit: Annotated[int, Query(ge=1, le=100)] = 25,
    ) -> jobs.QueuePage:
        with connect(cfg) as db:
            return jobs.recent(db, offset, limit)

    @app.get("/api/jobs/{job_id}")
    def job_status(job_id: UUID, actor: DemoUser) -> jobs.Job:
        with connect(cfg) as db:
            return jobs.read(db, actor, job_id)

    @app.get("/api/jobs/{job_id}/activity")
    def job_activity(job_id: UUID, actor: DemoUser) -> jobs.JobActivity:
        with connect(cfg) as db:
            job = jobs.read(db, actor, job_id)
            return {"job": job, "events": activity.read(db, job_id)}

    @app.get("/api/reports/{rid}")
    def report(rid: UUID, actor: DemoUser) -> Report:
        with connect(cfg) as db:
            return store.read(db, actor, rid)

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
                return store.change(db, actor, rid, action, payload)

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
