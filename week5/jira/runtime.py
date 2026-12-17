"""Model-call limits and accounting, separate from the agent conversation."""

from dataclasses import dataclass
import json
from types import SimpleNamespace

from week5.infra import costs
from week5.infra.tokens import count_tokens
from .models import AgentDecision
from .tools import ARGUMENTS, RequestContext

MAX_REQUESTS = 8
MAX_INPUT_TOKENS = 100000
MAX_OUTPUT_TOKENS = 8192

class AgentFailure(RuntimeError):
    pass


class BudgetExceeded(RuntimeError):
    pass


class SDKUnavailable(RuntimeError):
    pass


@dataclass
class CallBudget:
    max_requests: int = 0
    max_input_tokens: int = 0
    max_output_tokens: int = 0
    requests: int = 0
    charged_input_tokens: int = 0
    charged_output_tokens: int = 0
    stopped: bool = False

    def validate(self):
        for value, ceiling in ((self.max_requests, MAX_REQUESTS), (self.max_input_tokens, MAX_INPUT_TOKENS),
                               (self.max_output_tokens, MAX_OUTPUT_TOKENS)):
            if type(value) is not int or not 0 < value <= ceiling:
                raise ValueError("Explicit positive provider limits are required.")

    def reserve(self, input_tokens: int, output_tokens: int):
        self.validate()
        if (self.stopped or self.requests >= self.max_requests
                or self.charged_input_tokens + input_tokens > self.max_input_tokens
                or self.charged_output_tokens + output_tokens > self.max_output_tokens):
            raise BudgetExceeded("Provider budget exhausted.")
        self.requests += 1

    def settle(self, estimate: int, allowance: int, usage):
        incoming, outgoing = getattr(usage, "input_tokens", None), getattr(usage, "output_tokens", None)
        known = type(incoming) is int and incoming >= 0 and type(outgoing) is int and outgoing >= 0
        self.charged_input_tokens += max(estimate, incoming if known else 0)
        self.charged_output_tokens += outgoing if known else allowance
        self.stopped = (not known or self.charged_input_tokens > self.max_input_tokens
                        or self.charged_output_tokens > self.max_output_tokens)


class MeteredCalls:
    """Testable per-model-turn boundary; the SDK wrapper delegates here."""

    def __init__(self, delegate, *, model: str, log: costs.CostLog, budget: CallBudget,
                 service: RequestContext, reference_id: str):
        self.delegate, self.model, self.log = delegate, model, log
        self.budget, self.service, self.reference_id = budget, service, reference_id

    async def get_response(self, **kwargs):
        if self.service.failure is not None:
            raise self.service.failure
        self.service.authorize()
        # Include tool/output schemas and history. This is a reservation estimate,
        # not an exact tokenizer for the provider's complete protocol framing.
        schema = {name: args.model_json_schema() for name, args in ARGUMENTS.items()}
        text = json.dumps({"instructions": kwargs.get("system_instructions"), "input": kwargs.get("input"),
                           "tools": schema, "output": AgentDecision.model_json_schema()}, default=str)
        estimate = count_tokens(text) + 256
        allowance = kwargs["model_settings"].max_tokens
        self.budget.reserve(estimate, allowance)
        usage = None
        try:
            with costs.track(self.log, operation="jira_agent", model=self.model,
                             reference_id=self.reference_id, project_id=self.service.project_id) as billing:
                if self.service.on_activity is not None:
                    self.service.on_activity({"type": "progress", "stage": "model",
                                              "turn": self.budget.requests})
                response = await self.delegate.get_response(**kwargs)
                usage = getattr(response, "usage", None)
                # SDK-normalized cache counts can invent zero when absent. Keep
                # cache details unknown rather than claiming raw billing fields.
                billing.capture(SimpleNamespace(usage=usage, id=getattr(response, "response_id", None)), "answer")
                billing.cached_input_tokens = None
                billing.service_tier = "default"  # explicitly requested by the adapter
                if usage is None or getattr(usage, "requests", None) != 1:
                    raise AgentFailure("Provider did not return one request's usage.")
                return response
        finally:
            self.budget.settle(estimate, allowance, usage)


def tracked_model(*, model_client, model, log, budget, context, reference_id):
    """Adapt SDK model calls to our accounting without obscuring the agent loop."""
    try:
        import agents as sdk
        from agents.models.openai_responses import OpenAIResponsesModel
    except ImportError:
        raise SDKUnavailable("Install the pinned openai-agents dependency.") from None

    meter = MeteredCalls(OpenAIResponsesModel(model=model, openai_client=model_client),
        model=model, log=log, budget=budget, service=context, reference_id=reference_id)

    class TrackedModel(sdk.Model):
        async def get_response(self, *args, **kwargs):
            if args:
                raise AgentFailure("Unexpected SDK invocation shape.")
            return await meter.get_response(**kwargs)

        async def stream_response(self, *args, **kwargs):
            raise AgentFailure("Streaming is disabled.")
            yield

    return TrackedModel()
