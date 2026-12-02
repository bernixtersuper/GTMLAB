"""Shape of the Bedrock request, checked against a stub client (no network)."""

from types import SimpleNamespace as NS

from gtmlab_agent.llm.bedrock import BedrockRuntime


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
