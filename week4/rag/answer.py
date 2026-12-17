"""Bounded answer requests and structural citation validation, not fact checking."""

from dataclasses import dataclass, field
import json
from typing import Literal

from openai import OpenAI, OpenAIError
from pydantic import BaseModel, ConfigDict, Field

from week4.infra import costs
from week4.rag.prompt import GroundedPrompt, PromptSource

AnswerStatus = Literal["answered", "unanswerable", "conflict"]


class ClaimPayload(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    text: str = Field(min_length=1, max_length=2000)
    source_ids: list[str] = Field(min_length=1, max_length=20)


class AnswerPayload(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    status: AnswerStatus
    claims: list[ClaimPayload] = Field(max_length=20)


@dataclass(frozen=True)
class CitedClaim:
    text: str
    citations: tuple[PromptSource, ...]


@dataclass(frozen=True)
class GroundedAnswer:
    status: AnswerStatus
    claims: tuple[CitedClaim, ...]


@dataclass(frozen=True)
class GenerationUsage:
    input_tokens: int | None = None
    output_tokens: int | None = None


@dataclass(frozen=True)
class GenerationResult:
    answer: GroundedAnswer
    usage: GenerationUsage
    requests: int
    model: str | None = None
    response_id: str | None = None
    raw_response: str | None = field(default=None, repr=False)


class AnswerValidationError(ValueError):
    """Reject malformed answers without echoing their contents in an error."""


class GenerationFailure(RuntimeError):
    """Failed attempted request; retain review evidence in memory, never auto-retry."""

    def __init__(self, reason: str, *, usage: GenerationUsage | None = None,
                 raw_response: str | None = None, response_id: str | None = None):
        super().__init__(f"Answer generation failed ({reason}).")
        self.reason = reason
        self.usage = usage if usage is not None else GenerationUsage()
        self.raw_response = raw_response
        self.response_id = response_id


def _unique_object(pairs: list[tuple]) -> dict:
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON field.")
        result[key] = value
    return result


def parse_answer(raw_response: str, prepared: GroundedPrompt) -> GroundedAnswer:
    """Resolve only labels supplied to this request; no semantic support score.

    A correctly shaped but false claim can pass. Citation support and appropriate
    abstention/conflict decisions still need evaluation against the actual text.
    """
    try:
        payload = AnswerPayload.model_validate(json.loads(raw_response, object_pairs_hook=_unique_object))
    except (ValueError, TypeError):
        raise AnswerValidationError("Answer does not match the required JSON structure.") from None
    if (payload.status == "unanswerable" and payload.claims
            or payload.status == "answered" and not payload.claims
            or payload.status == "conflict" and len(payload.claims) < 2):
        raise AnswerValidationError("Answer status and claim count disagree.")
    sources = {source.source_id: source for source in prepared.sources}
    if len(sources) != len(prepared.sources):
        raise AnswerValidationError("Prepared source labels are ambiguous.")
    claims = []
    for claim in payload.claims:
        if not claim.text.strip():
            raise AnswerValidationError("Claim text must contain a factual statement.")
        if len(set(claim.source_ids)) != len(claim.source_ids):
            raise AnswerValidationError("A claim cannot repeat the same citation label.")
        if any(source_id not in sources for source_id in claim.source_ids):
            raise AnswerValidationError("A claim cites an unknown source label.")
        claims.append(CitedClaim(claim.text, tuple(sources[source_id] for source_id in claim.source_ids)))
    return GroundedAnswer(payload.status, tuple(claims))


def generate_answer(prepared: GroundedPrompt, *, client: OpenAI | None = None,
                    model: str | None = None, max_output_tokens: int = 0,
                    cost_log: costs.CostLog | None = None,
                    reference_id: str | None = None, project_id: str | None = None) -> GenerationResult:
    """Make at most one explicitly enabled request, with no client/config creation.

    The caller supplies its configured structured-output model and spending scope.
    Output allowance defaults to zero. Content token estimates are not the model's
    full input budget; server truncation is disabled so oversized requests fail.
    Failure evidence/usage is in memory only until an evaluator/operator saves it.
    """
    if type(max_output_tokens) is not int or not 0 <= max_output_tokens <= 4096:
        raise ValueError("Output token allowance must be an integer from 0 to 4096.")
    if not prepared.sources:
        return GenerationResult(GroundedAnswer("unanswerable", ()), GenerationUsage(0, 0), 0)
    if max_output_tokens == 0:
        raise PermissionError("Answer generation requires an enabled output-token allowance.")
    if client is None or not isinstance(model, str) or not model.strip():
        raise ValueError("Supply a client and configured structured-output model.")
    with costs.track(cost_log, operation="answer", model=model,
                     reference_id=reference_id, project_id=project_id) as billing:
        try:
            response = client.with_options(max_retries=0, timeout=30.0).responses.create(
                model=model, input=prepared.to_messages(), max_output_tokens=max_output_tokens,
                store=False, truncation="disabled",
                text={"format": {"type": "json_schema", "name": "grounded_answer", "strict": True,
                                 "schema": AnswerPayload.model_json_schema()}},
            )
        except OpenAIError as error:
            billing.capture_error(error)
            raise GenerationFailure("provider_error") from None

        billing.capture(response, "answer")
        raw = getattr(response, "output_text", None)
        raw = raw if isinstance(raw, str) else None
        response_id = getattr(response, "id", None)
        usage_record = getattr(response, "usage", None)
        values = [getattr(usage_record, name, None) for name in ("input_tokens", "output_tokens")]
        usage = GenerationUsage(*(value if type(value) is int and value >= 0 else None for value in values))

        def fail(reason: str) -> None:
            raise GenerationFailure(reason, usage=usage, raw_response=raw, response_id=response_id) from None

        if any(value is not None and (type(value) is not int or value < 0) for value in values):
            fail("invalid_usage")
        if getattr(response, "status", None) != "completed":
            fail("incomplete_response")
        output = getattr(response, "output", None)
        if not isinstance(output, list) or not output:
            fail("invalid_response")
        for item in output:
            if getattr(item, "type", None) == "reasoning":
                continue
            if (getattr(item, "type", None) != "message" or getattr(item, "role", None) != "assistant"
                    or getattr(item, "status", None) != "completed"):
                fail("invalid_response")
            content = getattr(item, "content", None)
            if not isinstance(content, list) or not content:
                fail("invalid_response")
            for part in content:
                if getattr(part, "type", None) == "refusal":
                    refusal = getattr(part, "refusal", None)
                    if isinstance(refusal, str):
                        raw = refusal
                    fail("refused")
                if getattr(part, "type", None) != "output_text":
                    fail("invalid_response")
        if not raw:
            fail("invalid_response")
        try:
            answer = parse_answer(raw, prepared)
        except AnswerValidationError:
            fail("invalid_answer")
        return GenerationResult(answer, usage, 1, getattr(response, "model", None), response_id, raw)
