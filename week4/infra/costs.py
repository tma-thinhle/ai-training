"""One local record per attempted provider call; estimated USD, never an invoice."""

from contextlib import contextmanager
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from decimal import Decimal
import json
from pathlib import Path
from uuid import uuid4

PRICING_PATH = Path(__file__).with_name("pricing.json")


class CostLoggingError(RuntimeError):
    """Stop work if its local cost evidence cannot be saved."""


def _count(value) -> int | None:
    return value if type(value) is int and value >= 0 else None


def _text(value) -> str | None:
    return value if isinstance(value, str) else None


@dataclass
class RequestUsage:
    model: str | None = None
    provider_request_id: str | None = None
    response_id: str | None = None
    service_tier: str | None = None
    input_tokens: int | None = None
    cached_input_tokens: int | None = None
    cache_write_tokens: int | None = None
    output_tokens: int | None = None

    def capture_error(self, error) -> None:
        self.provider_request_id = _text(getattr(error, "request_id", None))

    def capture(self, response, operation: str) -> None:
        """Copy only allowlisted billing fields, never text, vectors or credentials."""
        self.model = _text(getattr(response, "model", None))
        self.provider_request_id = _text(getattr(response, "_request_id", None))
        self.response_id = _text(getattr(response, "id", None))
        self.service_tier = _text(getattr(response, "service_tier", None))
        usage = getattr(response, "usage", None)
        if operation == "embedding":
            self.input_tokens = _count(getattr(usage, "prompt_tokens", None))
            self.cached_input_tokens = self.cache_write_tokens = self.output_tokens = 0
        else:
            self.input_tokens = _count(getattr(usage, "input_tokens", None))
            self.output_tokens = _count(getattr(usage, "output_tokens", None))
            details = getattr(usage, "input_tokens_details", None)
            self.cached_input_tokens = _count(getattr(details, "cached_tokens", None))
            self.cache_write_tokens = _count(getattr(details, "cache_write_tokens", None))


def estimate(usage: RequestUsage, requested_model: str, pricing: dict) -> dict:
    """Use decimal arithmetic and retain the exact rate snapshot with every row."""
    model = usage.model or requested_model
    rates = pricing["models"].get(model)
    result = {"estimated_cost_usd": None, "cost_status": "unknown_model",
              "pricing_checked_on": pricing["checked_on"], "rates": rates,
              "pricing_basis": pricing["basis"], "currency": "USD"}
    if rates is None:
        return result
    if usage.input_tokens is None or usage.output_tokens is None:
        result["cost_status"] = "unknown_usage"
        return result
    if usage.service_tier not in (None, "default") or usage.input_tokens > 272000:
        result["cost_status"] = "unsupported_pricing_conditions"
        return result
    cached, writes = usage.cached_input_tokens or 0, usage.cache_write_tokens or 0
    if cached + writes > usage.input_tokens:
        result["cost_status"] = "invalid_cache_usage"
        return result
    ordinary = usage.input_tokens - cached - writes
    amount = (Decimal(ordinary) * Decimal(rates["input_per_million"])
              + Decimal(cached) * Decimal(rates["cached_input_per_million"])
              + Decimal(writes) * Decimal(rates["cache_write_per_million"])
              + Decimal(usage.output_tokens) * Decimal(rates["output_per_million"])) / Decimal(1000000)
    result["estimated_cost_usd"] = format(amount, "f")
    result["cost_status"] = ("estimated_cache_details_missing" if usage.cached_input_tokens is None
                             or usage.cache_write_tokens is None else "estimated")
    return result


def summarize(directory: Path) -> dict:
    """An unknown request prevents a complete total; keep the known subtotal."""
    path = directory / "requests.jsonl"
    if not path.exists():
        return {"status": "not_recorded"}
    try:
        rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]
    except (OSError, ValueError):
        raise CostLoggingError("Cost records could not be read.") from None
    known = sum((Decimal(row["estimated_cost_usd"]) for row in rows
                 if row["estimated_cost_usd"] is not None), Decimal(0))
    unknown = sum(row["estimated_cost_usd"] is None for row in rows)
    return {"currency": "USD", "requests": len(rows),
            "evidence_kinds": sorted({row["evidence_kind"] for row in rows}),
            "known_subtotal_usd": format(known, "f"),
            "estimated_total_usd": None if unknown else format(known, "f"),
            "unknown_cost_requests": unknown,
            "cache_assumption_requests": sum(row["cost_status"] == "estimated_cache_details_missing" for row in rows),
            "note": "List-rate estimate; missing cache details assume zero cache reads/writes. Confirm with provider billing."}


class CostLog:
    """One writer per run. API requests each get their own private run directory."""

    def __init__(self, directory: Path, *, evidence_kind: str = "real_provider"):
        self.directory, self.evidence_kind = directory, evidence_kind
        try:
            self.pricing = json.loads(PRICING_PATH.read_text(encoding="utf-8"))
            for rates in self.pricing["models"].values():
                for name in ("input_per_million", "cached_input_per_million",
                             "cache_write_per_million", "output_per_million"):
                    value = Decimal(rates[name])
                    if not value.is_finite() or value < 0:
                        raise ValueError("Invalid price.")
            directory.mkdir(parents=True, exist_ok=True)
            (directory / "requests.jsonl").open("x", encoding="utf-8").close()
        except (OSError, ValueError, KeyError, TypeError, ArithmeticError):
            raise CostLoggingError("Cost logging could not be initialized.") from None

    def __enter__(self):
        return self

    def __exit__(self, *_):
        try:
            (self.directory / "cost_summary.json").write_text(
                json.dumps(summarize(self.directory), indent=2) + "\n", encoding="utf-8")
        except OSError:
            raise CostLoggingError("Cost summary could not be saved.") from None


@contextmanager
def track(log: CostLog | None, *, operation: str, model: str,
          reference_id: str | None = None, project_id: str | None = None):
    """Record success or failure once, including invalid replies and timeouts.

    Open the log before provider work. A failed write stops later work. Abrupt
    process termination can still lose an in-flight record; billing is authoritative.
    """
    usage = RequestUsage()
    if log is None:
        yield usage
        return
    try:
        output = (log.directory / "requests.jsonl").open("a", encoding="utf-8")
    except OSError:
        raise CostLoggingError("Cost logging is unavailable.") from None
    row = {"local_request_id": uuid4().hex, "started_at_utc": datetime.now(timezone.utc).isoformat(),
           "operation": operation, "requested_model": model, "reference_id": reference_id,
           "project_id": project_id, "evidence_kind": log.evidence_kind, "status": "succeeded"}
    try:
        yield usage
    except Exception as error:
        row.update(status="failed", error_type=type(error).__name__)
        usage.provider_request_id = usage.provider_request_id or _text(getattr(error, "request_id", None))
        raise
    finally:
        row.update(finished_at_utc=datetime.now(timezone.utc).isoformat(), **asdict(usage))
        row.update(estimate(usage, model, log.pricing))
        try:
            output.write(json.dumps(row) + "\n")
            output.flush()
        except OSError:
            raise CostLoggingError("Cost record could not be saved.") from None
        finally:
            output.close()
