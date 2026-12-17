"""Shape of the Bedrock request, checked against a stub client (no network)."""

from types import SimpleNamespace as NS

import pytest

from gtmlab_agent.llm import pricing
from gtmlab_agent.llm.bedrock import BedrockRuntime, build_request


class StubStream:
    def __init__(self, events, final):
        self.events, self.final = events, final

    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        return False

    def __aiter__(self):
        async def gen():
            for e in self.events:
                yield e

        return gen()

    async def get_final_message(self):
        return self.final


class StubClient:
    def __init__(self):
        self.kw = None
        block = NS(model_dump=lambda exclude_none: {"type": "text", "text": "hola"})
        usage = NS(model_dump=lambda exclude_none: {"input_tokens": 5, "output_tokens": 1})
        final = NS(content=[block], stop_reason="end_turn", usage=usage)
        delta = NS(type="text", text="hola")
        self.messages = NS(
            stream=lambda **kw: (setattr(self, "kw", kw), StubStream([delta], final))[1]
        )


async def test_nfr07_effort_and_format_go_in_output_config():
    client = StubClient()
    seen = []
    r = await BedrockRuntime(client=client).create(
        model="global.anthropic.claude-sonnet-5-5",
        effort="medium",
        system=[{"type": "text", "text": "s"}],
        messages=[{"role": "user", "content": "x"}],
        tools=None,
        output_format={"type": "json_schema", "schema": {"type": "object"}},
        max_tokens=10,
        on_delta=seen.append,
    )
    assert client.kw["output_config"] == {
        "effort": "medium",
        "format": {"type": "json_schema", "schema": {"type": "object"}},
    }
    assert "tools" not in client.kw and "temperature" not in client.kw
    assert seen == ["hola"] and r.text == "hola"


FMT = {"type": "json_schema", "schema": {"type": "object"}}


def _req(model, fmt=None):
    return build_request(
        model=model,
        effort="low",
        system=[{"type": "text", "text": "s"}],
        messages=[{"role": "user", "content": "x"}],
        tools=None,
        output_format=fmt,
        max_tokens=10,
    )


@pytest.mark.parametrize("model", [pricing.HAIKU_5_5, pricing.SONNET_5_5, pricing.SONNET_4_6])
def test_request_keeps_effort_on_models_that_support_it(model):
    assert _req(model)["output_config"] == {"effort": "low"}
    assert _req(model, FMT)["output_config"] == {"effort": "low", "format": FMT}


def test_request_drops_effort_for_haiku_4_5():
    assert "output_config" not in _req(pricing.HAIKU_4_5)
    assert _req(pricing.HAIKU_4_5, FMT)["output_config"] == {"format": FMT}


def test_defaults_are_haiku_4_5_and_sonnet_4_6_and_all_priced():
    assert pricing.HAIKU == pricing.HAIKU_4_5 and pricing.SONNET == pricing.SONNET_4_6
    for m in (pricing.HAIKU_5_5, pricing.SONNET_5_5, pricing.HAIKU_4_5, pricing.SONNET_4_6):
        assert pricing.usd(m, {"input_tokens": 1_000_000}) > 0
    both = {"input_tokens": 1_000_000, "output_tokens": 1_000_000}
    assert str(pricing.usd(pricing.HAIKU_4_5, both)) == "6.000000"
    assert str(pricing.usd(pricing.SONNET_4_6, both)) == "18.000000"
