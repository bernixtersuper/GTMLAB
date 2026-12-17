import argparse
import asyncio
import sys
import tempfile
from decimal import Decimal
from pathlib import Path

from gtmlab_agent.checkpoints import load_checkpoints
from gtmlab_agent.db import make_pool
from gtmlab_agent.evals.runner import run_suite, write_result
from gtmlab_agent.llm.gateway import Gateway
from gtmlab_agent.llm.types import Backend
from gtmlab_agent.migrate import migrate
from gtmlab_agent.settings import Settings

ROOT = Path(__file__).resolve().parents[4]


async def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--suite", required=True)
    ap.add_argument("--budget", type=Decimal, required=True, help="USD; the run stops when reached")
    ap.add_argument("--backend", choices=["bedrock", "fake"], default="bedrock")
    args = ap.parse_args()

    settings = Settings()  # type: ignore[call-arg]
    backend: Backend
    if args.backend == "bedrock":
        from gtmlab_agent.llm.bedrock import BedrockRuntime

        backend = BedrockRuntime(settings.aws_region)
    else:
        from gtmlab_agent.llm.fake import FakeLLM, dev_fake

        backend = FakeLLM(dev_fake)
    pool = make_pool(settings.database_url)
    await pool.open()
    try:
        await migrate(pool)
        await load_checkpoints(pool, ROOT / "config" / "checkpoints.yaml")
        gateway = Gateway(
            pool,
            backend,
            spend_cap_usd=settings.spend_cap_usd,
            meter_since=settings.meter_since,
            max_cap_usd=settings.spend_cap_max_usd,
        )
        print(f"suite={args.suite} backend={args.backend} budget=USD {args.budget}")
        result = await run_suite(
            pool, gateway, args.suite, ROOT / "evals" / args.suite / "cases", args.budget
        )
    finally:
        await pool.close()
    out_dir = ROOT / "evals" / "results"
    if args.backend == "fake":
        out_dir = (
            Path(tempfile.gettempdir()) / "gtmlab-evals"
        )  # harness check only, never committed
    out_dir.mkdir(parents=True, exist_ok=True)
    path = write_result(result, out_dir)
    summary = result.to_json()
    print(f"pass_rate={summary['pass_rate']} gate={summary['gate']} usd={summary['usd']} -> {path}")
    for c in result.cases:
        if not c["pass"]:
            print(f"  FAIL {c['id']}: {'; '.join(c['fails'])}")
    return 0 if summary["passed_gate"] else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
