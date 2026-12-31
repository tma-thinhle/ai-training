import time
from uuid import uuid4

import psycopg
from fastapi import HTTPException
from openai import OpenAIError

from ..auth import authorize
from ..db import connect
from ..documents.agent import Retrieval, retrieve
from ..jira.analysis import dependencies
from ..jira.client import Jira
from ..provider import Provider, ProviderCredentialsRejected
from . import draft, store
from week7.model_budget import BudgetBlocked


def generate_report(
    cfg,
    actor,
    request,
    *,
    transport=None,
    search=retrieve,
    search_batch=None,
    provider_factory=Provider,
    clock=time.monotonic,
    report_id=None,
    before_save=None,
    on_saved=None,
    activity=None,
    persistence=None,
):
    start = clock()
    deadline = start + 100
    if persistence is None:
        with connect(cfg) as db:
            authorize(db, actor, request.project_id)
    else:
        persistence.authorize(actor, request.project_id)
    steps = []
    warnings = []
    run = dict(
        request.model_dump(),
        run_id=uuid4(),
        report_id=report_id,
        actor=actor,
        steps=steps,
        warnings=warnings,
        mode="demo" if request.demo_scenario else cfg.mode,
    )
    if activity is not None:
        activity.run_id = run["run_id"]

    def emit(stage, outcome, **details):
        if activity is not None:
            activity.emit(stage, outcome, **details)

    def jira_step(step):
        keys = ("attempt", "duration_ms", "count", "error_code", "http_status", "retry_in_ms")
        emit("jira_" + step["name"], step["outcome"], **{key: step[key] for key in keys if key in step})

    def document_batch(batch, step):
        emit("document_batch", step["outcome"], batch=batch, duration_ms=step["duration_ms"],
             queries=step["queries"], count=len({ref for item in step["results"] for ref in item["refs"]}),
             **({"error_code": step["error_code"]} if "error_code" in step else {}))

    def record(name, before, outcome="ok", **extra):
        duration_ms = round((clock() - before) * 1000)
        steps.append(dict(name=name, attempt=1, duration_ms=duration_ms, outcome=outcome, **extra))
        keys = ("count", "error_code", "agent_turns")
        metrics = {key: extra[key] for key in keys if key in extra}
        if "usage" in extra:
            metrics.update({key: value for key, value in extra["usage"].items() if key in {
                "requests", "estimated_input", "actual_input", "actual_output", "estimated_cost_microusd",
            }})
        emit(name, outcome, duration_ms=duration_ms, **metrics)

    failure_code = "generation_failed"
    try:
        jira = Jira(cfg.jira, request.project_id, deadline, steps, transport,
                    on_step=jira_step if activity is not None else None)
        emit("jira", "running")
        try:
            try:
                sprint = jira.sprint(request.sprint_id)
            except ConnectionError:
                failure_code = steps[-1]["error_code"]
                warnings.append("Could not read the Jira sprint. Try generation again.")
                raise
            issues = [i.finding(request.as_of) for i in sprint]
            linked, gaps = dependencies(issues, request.project_id, jira.detail, request.as_of)
        finally:
            jira.http.close()
        provider = provider_factory(cfg, deadline)
        before = clock()
        retrieval = None
        documents_failed = False
        emit("documents", "running")
        try:
            args = (cfg, actor, request, issues + linked, provider)
            if search is retrieve:
                result = retrieve(*args, search_batch=search_batch,
                                  on_batch=document_batch if activity is not None else None)
            else:
                result = search(*args)
            details = {}
            if isinstance(result, Retrieval):
                retrieval = result
                documents_failed = retrieval.failed
                docs = retrieval.documents if retrieval.documents or not documents_failed else None
                details = {"agent_turns": retrieval.turns, "batches": retrieval.batches}
                if retrieval.error is not None:
                    details["error"] = retrieval.error
                if documents_failed:
                    details["error_code"] = next(
                        (batch["error_code"] for batch in retrieval.batches if "error_code" in batch),
                        "retrieval_unavailable",
                    )
                if retrieval.rejected_refs:
                    details["rejected_refs"] = retrieval.rejected_refs
            else:
                docs = result
            record(
                "documents",
                before,
                ("partial" if docs else "failed") if documents_failed else "ok",
                sources=list(docs or {}),
                count=len(docs or {}),
                method="multi-query" if retrieval is not None else "cosine",
                **details,
            )
        except (BudgetBlocked, ProviderCredentialsRejected):
            raise
        except (psycopg.Error, ConnectionError, ValueError, TimeoutError) as error:
            docs = None
            documents_failed = True
            code = "retrieval_timeout" if isinstance(error, (TimeoutError, psycopg.errors.QueryCanceled)) else "retrieval_unavailable"
            record("documents", before, "failed", error_code=code)
        if documents_failed:
            warnings.append("Document search incomplete. Verified passages are included." if docs else "Document retrieval unavailable")
        before = clock()
        evidence = {"jira:" + i["issue_key"]: i for i in issues + linked}
        evidence.update(docs or {})
        evidence["step:sprint"] = {
            "result": "snapshot",
            "notes": gaps,
            "count": len(issues),
        }
        evidence["step:documents"] = {
            "result": "unavailable" if docs is None else "partial" if documents_failed else "retrieved",
            "count": len(docs or {}),
        }
        if retrieval is not None:
            evidence["step:documents"]["sources_by_issue"] = retrieval.sources_by_issue
        baseline = draft.compose(issues, linked, docs, request.as_of, gaps, retrieval=retrieval)
        record("analysis", before, count=len(evidence))
        before = clock()
        emit("draft", "running")
        try:
            narrative = provider.compose(evidence)
            if narrative is None:
                raise ValueError("Model returned no narrative")
            sections = baseline.model_copy(
                update={"risks": narrative.risks, "actions": narrative.actions}
            )
            draft.validate(sections, evidence, baseline)
        except (OpenAIError, ValueError, ConnectionError, TimeoutError) as error:
            if isinstance(error, (BudgetBlocked, ProviderCredentialsRejected)):
                failure_code = "model_budget_blocked" if isinstance(error, BudgetBlocked) else "model_credentials_rejected"
                warnings.append(str(error))
            else:
                failure_code = "draft_unavailable"
                warnings.append("Model output unavailable or invalid. Retry generation.")
            record("draft", before, "failed", usage=provider.usage, error=type(error).__name__, error_code=failure_code)
            raise ConnectionError from None
        record("draft", before, "ok", usage=provider.usage)
        if clock() > deadline:
            failure_code = "deadline_exceeded"
            raise TimeoutError
        run.update(
            outcome="partial" if documents_failed or docs is None or gaps else "ok",
            duration_ms=round((clock() - start) * 1000),
        )
        warnings.extend(gaps)
        if persistence is not None:
            return persistence.complete(run, sections, evidence)
        with connect(cfg) as db:
            authorize(db, actor, request.project_id)
            if before_save is not None:
                before_save(db)
            rid = store.save_run(db, run, sections, evidence)
            result = store.read(db, actor, rid, require_peer=cfg.accounts)
            db.execute(
                "UPDATE runs SET duration_ms=%s WHERE run_id=%s",
                (round((clock() - start) * 1000), run["run_id"]),
            )
            if on_saved is not None:
                on_saved(db, run["run_id"], rid, run["outcome"])
            return result
    except HTTPException:
        raise
    except Exception as exc:  # noqa: BLE001 - persist a sanitized run after rollback
        denied = isinstance(exc, PermissionError)
        if isinstance(exc, (BudgetBlocked, ProviderCredentialsRejected)):
            failure_code = "model_budget_blocked" if isinstance(exc, BudgetBlocked) else "model_credentials_rejected"
            warnings.append(str(exc))
        run.update(
            outcome="denied" if denied else "failed", duration_ms=round((clock() - start) * 1000)
        )
        if persistence is None:
            with connect(cfg) as db:
                store.save_run(db, run)
        else:
            run["failure_type"] = type(exc).__name__
            persistence.failed_run = run
        raise HTTPException(
            403 if denied else 503,
            {
                "message": warnings[-1] if warnings else "Generation failed",
                "run_id": str(run["run_id"]),
                "code": "access_denied" if denied else failure_code,
            },
        ) from None
