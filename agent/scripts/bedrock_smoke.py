"""One live Bedrock call per model to check access and features (ADR-0009). Costs < USD 0.01.

    cd agent && uv run python scripts/bedrock_smoke.py

Never run in `make test`. Uses your local AWS credentials and the sa-east-1 global profiles.
"""

import asyncio
import time

from gtmlab_agent.llm.bedrock import BedrockRuntime
from gtmlab_agent.llm.pricing import HAIKU, SONNET

SCHEMA = {
    "type": "json_schema",
    "schema": {
        "type": "object",
        "properties": {"capital": {"type": "string"}},
        "required": ["capital"],
        "additionalProperties": False,
    },
}


async def one(model: str, output_format: dict | None) -> None:
    t = time.monotonic()
    try:
        r = await BedrockRuntime("sa-east-1").create(
            model=model,
            effort="low",
            system=[{"type": "text", "text": "Respondé en una sola palabra."}],
            messages=[{"role": "user", "content": "¿Capital de Argentina?"}],
            tools=None,
            output_format=output_format,
            max_tokens=50,
            on_delta=None,
        )
        print(
            f"OK   {model} format={bool(output_format)} {time.monotonic() - t:.2f}s {r.text!r} {r.usage}"
        )
    except Exception as e:  # report and keep going
        print(f"FAIL {model} format={bool(output_format)} {type(e).__name__}: {str(e)[:300]}")


async def main() -> None:
    for model in (HAIKU, SONNET):
        await one(model, None)
        await one(model, SCHEMA)


if __name__ == "__main__":
    asyncio.run(main())
