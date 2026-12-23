import time
from types import SimpleNamespace

import pytest

from week6.provider import Provider
from week6.reporting.models import Narrative
from week6.settings import Settings


def test_provider_contract():
    def embed(**kwargs):
        assert kwargs["model"] == "text-embedding-3-small"
        assert kwargs["input"] == ["contract", "deployment", "rollback"]
        return SimpleNamespace(
            data=[SimpleNamespace(embedding=[float(index)] * 1536, index=index) for index in (2, 0, 1)],
            usage=SimpleNamespace(prompt_tokens=3),
        )

    def compose(**kwargs):
        assert kwargs["response_format"] is Narrative
        assert kwargs["max_completion_tokens"] == 500
        message = SimpleNamespace(parsed=Narrative(actions=[], risks=[]))
        return SimpleNamespace(
            choices=[SimpleNamespace(message=message)],
            usage=SimpleNamespace(prompt_tokens=18, completion_tokens=5),
        )

    client = SimpleNamespace(
        embeddings=SimpleNamespace(create=embed),
        chat=SimpleNamespace(completions=SimpleNamespace(parse=compose)),
    )
    cfg = Settings(
        "",
        mode="live",
        enabled=True,
        key="fake",
        model="test",
        requests=2,
        inputs=5000,
        outputs=500,
    )
    provider = Provider(cfg, time.monotonic() + 10, client, list)
    assert provider.embed(["contract", "deployment", "rollback"]) == [
        [float(index)] * 1536 for index in range(3)
    ]
    assert provider.compose({}).actions == []
    assert provider.usage["actual_input"] == 21 and provider.usage["actual_output"] == 5
    with pytest.raises(ValueError):
        provider.embed(["again"])
    with pytest.raises(ValueError):
        Provider(cfg, time.monotonic() + 10, client, list).embed(["x" * 5000])
    with pytest.raises(ValueError):
        Provider(Settings(""), time.monotonic() + 10, client, list)


def test_luna_draft_disables_reasoning():
    def complete(**kwargs):
        assert kwargs["reasoning_effort"] == "none"
        return SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(parsed=Narrative(actions=[], risks=[])))],
            usage=SimpleNamespace(prompt_tokens=1, completion_tokens=1),
        )

    client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(parse=complete)))
    cfg = Settings("", enabled=True, key="fake", model="gpt-6-luna", requests=7, inputs=30000, outputs=4000)
    provider = Provider(cfg, time.monotonic() + 10, client, list)
    assert provider.compose({}).actions == []
