"""Concurrent model budget reservations shared across Lambda invocations."""

from datetime import UTC, datetime
from uuid import uuid4

from week7.model_budget import BudgetBlocked, cost

from .ddb import Conflict


class DynamoBudget:
    def __init__(self, db, cfg):
        if (not 0 <= cfg.evaluation_microusd < cfg.daily_microusd
                or min(cfg.input_price, cfg.output_price, cfg.embedding_price) <= 0
                or cfg.spend_category not in {"reviewer", "evaluation"}):
            raise BudgetBlocked("Model spending controls are not configured.")
        self.db, self.cfg = db, cfg

    def reserve(self, inputs, outputs, input_rate, output_rate, *, keep_requests=0, keep_output=0):
        cfg, db = self.cfg, self.db
        day = "BUDGET#" + datetime.now(UTC).date().isoformat()
        job = f"JOB#{cfg.model_job}" if cfg.model_job else None
        reserved = str(uuid4())
        for _ in range(8):
            counter = db.get(job, "BUDGET") if job else None
            usage = counter or {"calls": 0, "inputs": 0, "outputs": 0}
            output = outputs
            if job:
                if usage["calls"] + keep_requests >= cfg.requests or usage["inputs"] + inputs > cfg.inputs:
                    raise BudgetBlocked("This report reached its model request or input limit.")
                if output:
                    output = min(output, cfg.outputs - usage["outputs"] - keep_output)
                    if output < 1:
                        raise BudgetBlocked("This report reached its model output limit.")
            amount = cost(inputs, output, input_rate, output_rate)
            old = db.get(day)
            daily = old or {"reviewer": 0, "evaluation": 0}
            category = cfg.spend_category
            limit = cfg.evaluation_microusd if category == "evaluation" else cfg.daily_microusd - cfg.evaluation_microusd
            if daily["reviewer"] + daily["evaluation"] + amount > cfg.daily_microusd or daily[category] + amount > limit:
                raise BudgetBlocked("The daily model spending limit was reached.")
            changes = [
                db.put(day, "META", {**daily, category: daily[category] + amount}, old),
                db.put(day, reserved, {"job": job, "category": category, "amount": amount,
                                      "inputs": inputs, "outputs": output, "settled": False}),
            ]
            if job:
                changes.append(db.put(job, "BUDGET", {"calls": usage["calls"] + 1, "inputs": usage["inputs"] + inputs,
                                                      "outputs": usage["outputs"] + output}, counter))
            try:
                db.transact(*changes)
                return (day, reserved), output
            except Conflict:
                continue
        raise BudgetBlocked("The model spending ledger is busy.")

    def settle(self, reservation, inputs, outputs, input_rate, output_rate):
        day, key = reservation
        db = self.db
        amount = cost(inputs, outputs, input_rate, output_rate)
        for _ in range(8):
            entry = db.get(day, key)
            if entry["settled"]:
                return entry["amount"]
            daily = db.get(day)
            cat, job = entry["category"], entry["job"]
            changes = [db.put(day, "META", {**daily, cat: daily[cat] + amount - entry["amount"]}, daily),
                       db.put(day, key, {**entry, "settled": True, "amount": amount}, entry)]
            if job:
                usage = db.get(job, "BUDGET")
                changes.append(db.put(job, "BUDGET", {
                    **usage, "inputs": usage["inputs"] + max(0, inputs - entry["inputs"]),
                    "outputs": usage["outputs"] + outputs - entry["outputs"],
                }, usage))
            try:
                db.transact(*changes)
                return amount
            except Conflict:
                continue
        # A failed settlement leaves the initial reservation charged.
        return entry["amount"]
