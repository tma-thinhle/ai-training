import logging
from datetime import date
from typing import Annotated
from uuid import UUID, uuid4

import psycopg
from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from .auth import authorize, identity
from .db import connect
from .reporting import store
from .reporting.models import Action, Edit, Generate, Reject, Report
from .reporting.workflow import generate_report
from .settings import ROOT, settings


def create_app(config=None, **workflow):
    app = FastAPI(title="Weekly reports")
    cfg = config or settings()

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
        return JSONResponse({"as_of": date.today().isoformat()}, headers={"Cache-Control": "no-store"})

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
                """SELECT id,sprint_id,as_of,state,revision,updated FROM reports JOIN runs USING(run_id)
            WHERE reports.project_id=%s ORDER BY updated DESC LIMIT 30""",
                (project_id,),
            ).fetchall()

    @app.post("/api/reports")
    def generate(payload: Generate, actor: DemoUser) -> Report:
        payload = payload.model_copy(update={"as_of": date.today()})
        return generate_report(cfg, actor, payload, **workflow)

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
