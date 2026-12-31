"""Invented model replies only; structural success does not establish factual support."""

from dataclasses import replace
import json
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import UUID

import httpx
from openai import OpenAI, OpenAIError
import pytest

from week4.rag import answer, prompt
from week4.ingestion.documents import PROJECT_ROOT, hash_text, load_documents
from week4.rag.search import RetrievalResult, SearchHit

RAW = json.dumps({"status": "answered", "claims": [
    {"text": "ALPHA's planned release date is 2026-12-03.", "source_ids": ["S1"]}]})


def prepared(*, empty=False, second=False):
    document = load_documents(PROJECT_ROOT / "data/week4/course_documents.json")[0]
    hit = SearchHit(document.doc_id, document.project_id, document.title, document.source,
                    1, UUID(int=1), 0, 0, len(document.body), document.content_hash,
                    document.body, 0.12)
    hits = [] if empty else [hit]
    if second:
        text = "Planned release: 2026-12-10."
        hits.append(replace(hit, doc_id="CONFLICT-01", chunk_id=UUID(int=2), text=text,
                            text_hash=hash_text(text), end_char=len(text)))
    return prompt.build_prompt(RetrievalResult("What is ALPHA's planned release date?", "ALPHA", tuple(hits), 8))


def response_body(raw=RAW):
    return {"id": "resp_fake", "object": "response", "created_at": 0, "status": "completed",
            "model": "configured-test-model", "parallel_tool_calls": False, "tools": [],
            "tool_choice": "auto", "output": [{"type": "message", "id": "msg_fake",
                "role": "assistant", "status": "completed", "content": [
                    {"type": "output_text", "text": raw, "annotations": []}]}],
            "usage": {"input_tokens": 600, "output_tokens": 40, "total_tokens": 640,
                      "input_tokens_details": {"cached_tokens": 0},
                      "output_tokens_details": {"reasoning_tokens": 0}}}


def fake_response(raw=RAW):
    return SimpleNamespace(id="resp_fake", status="completed", model="configured-test-model", output_text=raw,
                           output=[SimpleNamespace(type="message", role="assistant", status="completed",
                                                   content=[SimpleNamespace(type="output_text")])],
                           usage=SimpleNamespace(input_tokens=600, output_tokens=40))


@pytest.fixture
def provider():
    client = Mock()
    create = client.with_options.return_value.responses.create
    create.return_value = fake_response()
    return client, create


def generate(provider, context=None, **options):
    client, _ = provider
    return answer.generate_answer(prepared() if context is None else context, **{
        "client": client, "model": "configured-test-model", "max_output_tokens": 128, **options})


def test_actual_sdk_request_and_response_parsing_use_only_an_offline_http_transport():
    requests = []

    def handle(request):
        requests.append(request)
        body = json.loads(request.content)
        assert body["model"] == "configured-test-model"
        assert body["max_output_tokens"] == 128 and body["store"] is False
        assert body["truncation"] == "disabled"
        assert [message["role"] for message in body["input"]] == ["system", "user"]
        schema = body["text"]["format"]
        assert schema["type"] == "json_schema" and schema["strict"] is True
        assert schema["schema"]["additionalProperties"] is False
        return httpx.Response(200, json=response_body())

    context = prepared()
    with OpenAI(api_key="dummy-not-a-credential", http_client=httpx.Client(
            transport=httpx.MockTransport(handle))) as client:
        result = answer.generate_answer(context, client=client, model="configured-test-model", max_output_tokens=128)
    assert len(requests) == 1
    assert result.answer.status == "answered"
    citation = result.answer.claims[0].citations[0]
    assert citation.source_id == "S1" and citation.hit.doc_id == "REQ-01"
    assert citation.hit.text == context.sources[0].hit.text
    assert "Planned release: 2026-12-03." in citation.hit.text
    assert result.usage == answer.GenerationUsage(600, 40)
    assert result.requests == 1 and result.raw_response == RAW and result.response_id == "resp_fake"


def test_citations_resolve_to_saved_passages_without_rereading_documents():
    context = prepared()
    result = answer.parse_answer(RAW, context)
    claim = result.claims[0]
    assert claim.citations == context.sources
    assert claim.citations[0].hit.document_version == 1
    assert (claim.citations[0].hit.start_char, claim.citations[0].hit.end_char) == (0, 493)


@pytest.mark.parametrize("payload", [
    {}, {"status": "answered", "claims": []},
    {"status": "unanswerable", "claims": [{"text": "Guess", "source_ids": ["S1"]}]},
    {"status": "conflict", "claims": [{"text": "Only one claim", "source_ids": ["S1"]}]},
    {"status": "other", "claims": []},
    {"status": "answered", "claims": [{"text": "Fact", "source_ids": []}]},
    {"status": "answered", "claims": [{"text": "Fact", "source_ids": ["S999"]}]},
    {"status": "answered", "claims": [{"text": "Fact", "source_ids": ["S1", "S1"]}]},
    {"status": "answered", "claims": [{"text": "   ", "source_ids": ["S1"]}]},
    {"status": "answered", "claims": [{"text": 123, "source_ids": ["S1"]}]},
    {"status": "answered", "claims": [{"text": "Fact", "source_ids": "S1"}]},
    {"status": "answered", "claims": [{"text": "Fact", "source_ids": [1]}]},
    {"status": "answered", "claims": [{"text": "Fact", "source_ids": ["S1"], "quote": "invented"}]},
    {"status": "unanswerable", "claims": [], "explanation": "Uncited extra text"},
])
def test_invalid_structure_status_or_citation_label_is_rejected(payload):
    with pytest.raises(answer.AnswerValidationError):
        answer.parse_answer(json.dumps(payload), prepared())


@pytest.mark.parametrize("raw", ["not JSON", "```json\n{}\n```", "[]", "null",
                                  '{"status":"answered","status":"unanswerable","claims":[]}'])
def test_malformed_wrapped_or_ambiguous_json_is_not_repaired_silently(raw):
    with pytest.raises(answer.AnswerValidationError):
        answer.parse_answer(raw, prepared())


def test_unsupported_claim_with_valid_source_label_passes_structure_check_showing_its_limit():
    raw = json.dumps({"status": "answered", "claims": [
        {"text": "ALPHA's approved budget is one billion dollars.", "source_ids": ["S1"]}]})
    result = answer.parse_answer(raw, prepared())
    assert result.status == "answered"
    assert "one billion dollars" not in result.claims[0].citations[0].hit.text
    # A manual support review must fail this claim-source pair. No AI judge is used.


def test_two_conflicting_claims_keep_both_sources_without_selecting_a_winner():
    raw = json.dumps({"status": "conflict", "claims": [
        {"text": "REQ-01 states 2026-12-03.", "source_ids": ["S1"]},
        {"text": "CONFLICT-01 states 2026-12-10.", "source_ids": ["S2"]}]})
    result = answer.parse_answer(raw, prepared(second=True))
    assert result.status == "conflict"
    assert [claim.citations[0].hit.doc_id for claim in result.claims] == ["REQ-01", "CONFLICT-01"]


def test_empty_context_abstains_without_client_model_or_enabled_budget(provider):
    client, create = provider
    result = answer.generate_answer(prepared(empty=True), client=client)
    assert result.answer == answer.GroundedAnswer("unanswerable", ())
    assert result.requests == 0 and result.usage == answer.GenerationUsage(0, 0)
    client.with_options.assert_not_called()
    create.assert_not_called()


def test_nonempty_but_insufficient_context_can_return_unanswerable(provider):
    provider[1].return_value.output_text = '{"status":"unanswerable","claims":[]}'
    result = generate(provider)
    assert result.answer.status == "unanswerable" and result.answer.claims == ()
    assert result.requests == 1


def test_default_zero_allowance_blocks_a_nonempty_request(provider):
    client, create = provider
    with pytest.raises(PermissionError):
        answer.generate_answer(prepared(), client=client, model="configured-test-model")
    client.with_options.assert_not_called()


@pytest.mark.parametrize("options", [{"max_output_tokens": -1}, {"max_output_tokens": True},
                                     {"max_output_tokens": 4097}, {"model": ""}, {"client": None}])
def test_invalid_generation_options_fail_before_provider(provider, options):
    with pytest.raises(ValueError):
        generate(provider, **options)
    provider[0].with_options.assert_not_called()


def test_no_automatic_retry_and_safe_failure_message(provider):
    client, create = provider
    create.side_effect = OpenAIError("fake private provider detail")
    with pytest.raises(answer.GenerationFailure) as caught:
        generate(provider)
    assert caught.value.reason == "provider_error"
    assert caught.value.usage == answer.GenerationUsage()
    assert "private" not in str(caught.value)
    client.with_options.assert_called_once_with(max_retries=0, timeout=30.0)
    create.assert_called_once()


@pytest.mark.parametrize("status", ["incomplete", "failed", "cancelled"])
def test_incomplete_or_failed_response_is_not_successful_abstention(provider, status):
    provider[1].return_value.status = status
    with pytest.raises(answer.GenerationFailure) as caught:
        generate(provider)
    assert caught.value.reason == "incomplete_response"
    assert caught.value.usage == answer.GenerationUsage(600, 40)
    assert caught.value.raw_response == RAW


def test_refusal_remains_a_separate_failure_with_usage(provider):
    provider[1].return_value.output[0].content = [SimpleNamespace(type="refusal", refusal="Cannot comply")]
    provider[1].return_value.output_text = ""
    with pytest.raises(answer.GenerationFailure) as caught:
        generate(provider)
    assert caught.value.reason == "refused" and caught.value.usage.output_tokens == 40
    assert caught.value.raw_response == "Cannot comply"


def test_invalid_answer_retains_raw_reply_and_known_usage_without_retry(provider):
    provider[1].return_value.output_text = '{"status":"answered","claims":[]}'
    with pytest.raises(answer.GenerationFailure) as caught:
        generate(provider)
    assert caught.value.reason == "invalid_answer"
    assert caught.value.raw_response == '{"status":"answered","claims":[]}'
    assert caught.value.response_id == "resp_fake"
    assert caught.value.usage.input_tokens == 600
    provider[1].assert_called_once()


def test_missing_usage_is_unknown_not_zero(provider):
    provider[1].return_value.usage = None
    result = generate(provider)
    assert result.usage == answer.GenerationUsage()


def test_invalid_usage_fails_but_preserves_the_valid_counter(provider):
    provider[1].return_value.usage.input_tokens = -1
    with pytest.raises(answer.GenerationFailure) as caught:
        generate(provider)
    assert caught.value.reason == "invalid_usage"
    assert caught.value.usage == answer.GenerationUsage(None, 40)


def test_unexpected_tool_output_is_rejected(provider):
    provider[1].return_value.output.append(SimpleNamespace(type="function_call"))
    with pytest.raises(answer.GenerationFailure) as caught:
        generate(provider)
    assert caught.value.reason == "invalid_response"
