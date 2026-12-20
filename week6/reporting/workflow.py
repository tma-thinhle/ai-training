import time
from uuid import uuid4

import psycopg
from fastapi import HTTPException
from openai import OpenAIError

from ..auth import authorize
from ..db import connect
from ..documents.search import retrieve
from ..jira.analysis import dependencies
from ..jira.client import Jira
from ..provider import Provider
from . import draft, store


def generate_report(
    cfg,
    actor,
    request,
    *,
    transport=None,
    search=retrieve,
    provider_factory=Provider,
    clock=time.monotonic,
):
    start = clock()
    deadline = start + 100
    with connect(cfg) as db:
        authorize(db, actor, request.project_id)
    steps = []
    warnings = []
    run = dict(
        request.model_dump(),
        run_id=uuid4(),
        actor=actor,
        steps=steps,
        warnings=warnings,
        mode=cfg.mode,
    )

    def record(name, before, outcome="ok", **extra):
        steps.append(
            dict(
                name=name,
                attempt=1,
                duration_ms=round((clock() - before) * 1000),
                outcome=outcome,
                **extra,
            )
        )

    try:
        provider = provider_factory(cfg, deadline)
        jira = Jira(cfg.jira, request.project_id, deadline, steps, transport)
        linked = []
        gaps = []
        try:
            issues = [i.finding(request.as_of) for i in jira.sprint(request.sprint_id)]
            linked, gaps = dependencies(issues, request.project_id, jira.detail, request.as_of)
        except ConnectionError:
            issues = None
            warnings.append("Jira unavailable")
        finally:
            jira.http.close()
        before = clock()
        try:
            docs = search(cfg, actor, request, issues or [], provider)
            record(
                "documents",
                before,
                sources=list(docs),
                count=len(docs),
                method="cosine",
            )
        except (psycopg.Error, ConnectionError, ValueError, TimeoutError):
            docs = None
            record("documents", before, "failed")
            warnings.append("Document retrieval unavailable")
        if issues is None and docs is None:
            raise ConnectionError
        before = clock()
        evidence = {"jira:" + i["issue_key"]: i for i in (issues or []) + linked}
        evidence.update(docs or {})
        evidence["step:sprint"] = {
            "result": "unavailable" if issues is None else "snapshot",
            "notes": gaps,
        }
        evidence["step:documents"] = {
            "result": "unavailable" if docs is None else "retrieved",
            "count": len(docs or {}),
        }
        baseline = draft.compose(issues, linked, docs, request.as_of, gaps)
        record("analysis", before, count=len(evidence))
        before = clock()
        try:
            narrative = provider.compose(evidence)
            if narrative is None:
                raise ValueError("Model returned no narrative")
            sections = baseline.model_copy(
                update={"risks": narrative.risks, "actions": narrative.actions}
            )
            draft.validate(sections, evidence, baseline)
        except (OpenAIError, ValueError, ConnectionError, TimeoutError):
            record("draft", before, "failed", usage=provider.usage)
            warnings.append("Model output unavailable or invalid. Retry generation.")
            raise ConnectionError from None
        record("draft", before, "ok", usage=provider.usage)
        if clock() > deadline:
            raise TimeoutError
        run.update(
            outcome="partial" if issues is None or docs is None or gaps else "ok",
            duration_ms=round((clock() - start) * 1000),
        )
        warnings.extend(gaps)
        with connect(cfg) as db:
            authorize(db, actor, request.project_id)
            rid = store.save_run(db, run, sections, evidence)
            result = store.read(db, actor, rid)
            db.execute(
                "UPDATE runs SET duration_ms=%s WHERE run_id=%s",
                (round((clock() - start) * 1000), run["run_id"]),
            )
            return result
    except HTTPException:
        raise
    except Exception as exc:  # noqa: BLE001 - persist a sanitized run after rollback
        denied = isinstance(exc, PermissionError)
        run.update(
            outcome="denied" if denied else "failed", duration_ms=round((clock() - start) * 1000)
        )
        with connect(cfg) as db:
            store.save_run(db, run)
        raise HTTPException(
            403 if denied else 503,
            {
                "message": warnings[-1] if warnings else "Generation failed",
                "run_id": str(run["run_id"]),
            },
        ) from None
