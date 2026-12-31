"""Reserve estimated model costs in PostgreSQL before sending a provider request."""

from dataclasses import replace
from uuid import uuid4

from week7.db import connect


class BudgetBlocked(ValueError):
    pass


def cost(input_tokens, output_tokens, input_rate, output_rate):
    total = input_tokens * input_rate + output_tokens * output_rate
    return (total + 999_999) // 1_000_000


class ModelBudget:
    def __init__(self, cfg):
        if (
            not 0 <= cfg.evaluation_microusd < cfg.daily_microusd
            or min(cfg.input_price, cfg.output_price, cfg.embedding_price) <= 0
            or cfg.spend_category not in {"reviewer", "evaluation"}
        ):
            raise BudgetBlocked("Model spending controls are not configured.")
        self.cfg = replace(cfg, dsn=cfg.budget_dsn) if cfg.budget_dsn else cfg

    def reserve(self, input_tokens, output_tokens, input_rate, output_rate, *, keep_requests=0, keep_output=0):
        cfg = self.cfg
        reservation = uuid4()
        with connect(cfg) as db:
            db.execute("SELECT pg_advisory_xact_lock(7007,2)")
            if cfg.model_job is not None:
                used = db.execute(
                    """SELECT count(*) AS calls,COALESCE(sum(input_tokens),0) AS inputs,
                    COALESCE(sum(output_tokens),0) AS outputs FROM model_reservations WHERE job_id=%s""",
                    (cfg.model_job,),
                ).fetchone()
                if used["calls"] + keep_requests >= cfg.requests or used["inputs"] + input_tokens > cfg.inputs:
                    raise BudgetBlocked("This report reached its model request or input limit.")
                if output_tokens:
                    output_tokens = min(output_tokens, cfg.outputs - used["outputs"] - keep_output)
                    if output_tokens < 1:
                        raise BudgetBlocked("This report reached its model output limit.")
            amount = cost(input_tokens, output_tokens, input_rate, output_rate)
            daily = db.execute(
                """SELECT COALESCE(sum(cost_microusd),0) AS overall,
                COALESCE(sum(cost_microusd) FILTER (WHERE category=%s),0) AS category
                FROM model_reservations WHERE day=CURRENT_DATE""",
                (cfg.spend_category,),
            ).fetchone()
            limit = cfg.evaluation_microusd if cfg.spend_category == "evaluation" else cfg.daily_microusd - cfg.evaluation_microusd
            if daily["overall"] + amount > cfg.daily_microusd or daily["category"] + amount > limit:
                raise BudgetBlocked(f"The daily {cfg.spend_category} model spending limit was reached.")
            db.execute(
                """INSERT INTO model_reservations(id,job_id,category,input_tokens,output_tokens,cost_microusd)
                VALUES(%s,%s,%s,%s,%s,%s)""",
                (reservation, cfg.model_job, cfg.spend_category, input_tokens, output_tokens, amount),
            )
        return reservation, output_tokens

    def settle(self, reservation, input_tokens, output_tokens, input_rate, output_rate):
        amount = cost(input_tokens, output_tokens, input_rate, output_rate)
        with connect(self.cfg) as db:
            db.execute("SELECT pg_advisory_xact_lock(7007,2)")
            db.execute(
                """UPDATE model_reservations SET input_tokens=GREATEST(input_tokens,%s),output_tokens=%s,
                cost_microusd=%s,settled=true WHERE id=%s AND NOT settled""",
                (input_tokens, output_tokens, amount, reservation),
            )
        return amount
