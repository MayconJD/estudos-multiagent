"""Orquestra uma execução: carrega dados, roda a arquitetura e grava artefatos."""

from __future__ import annotations

import json
import subprocess
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from triage.architectures.asymmetric import run_asymmetric
from triage.architectures.common import RunContext
from triage.architectures.symmetric import run_symmetric
from triage.config import ROOT, Settings, get_settings
from triage.cost import load_pricing, price_tier
from triage.metrics import compute_metrics
from triage.schemas import Ticket, TicketResult

DATA_PATH = ROOT / "data" / "tickets.jsonl"
RUNS_DIR = ROOT / "resultados" / "execucoes"

CONFIGS = {
    "symmetric-small": ("symmetric", "small"),
    "symmetric-large": ("symmetric", "large"),
    "asymmetric": ("asymmetric", None),
}


def load_tickets(split: str | None = None, path: Path = DATA_PATH) -> list[Ticket]:
    lines = path.read_text(encoding="utf-8").splitlines()
    tickets = [Ticket.model_validate_json(line) for line in lines if line.strip()]
    return [t for t in tickets if split is None or t.split == split]


def config_label(arch: str, size: str | None) -> str:
    return "asymmetric" if arch == "asymmetric" else f"symmetric-{size}"


def _git_commit() -> str | None:
    try:
        out = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True
        )
        return out.stdout.strip() or None
    except OSError:
        return None


async def run_config(
    arch: str,
    size: str | None,
    split: str,
    *,
    mock: bool = False,
    limit: int | None = None,
    seed: int = 0,
    run_dir: Path | None = None,
    settings: Settings | None = None,
    mock_latency: bool = True,
) -> dict[str, Any]:
    """Roda uma configuração e devolve {meta, metrics, results}. Grava em run_dir se dado."""
    settings = settings or get_settings()
    if not mock and not settings.api_key:
        raise RuntimeError("DEEPSEEK_API_KEY ausente. Use --mock ou configure o .env.")
    tickets = load_tickets(split)[:limit] if limit else load_tickets(split)
    label = config_label(arch, size)
    if run_dir:
        run_dir.mkdir(parents=True, exist_ok=True)

    ctx = RunContext(
        label, settings, mock, {t.id: t for t in tickets}, run_dir, seed=seed, mock_latency=mock_latency
    )
    started_at = datetime.now(UTC)
    t0 = time.perf_counter()
    if arch == "symmetric":
        results = await run_symmetric(tickets, ctx, size or "small", settings.n_symmetric_agents)
    else:
        results = await run_asymmetric(tickets, ctx)
    wall = time.perf_counter() - t0
    finished_at = datetime.now(UTC)

    pricing = load_pricing()
    meta = {
        "config": label,
        "split": split,
        "n_tickets": len(tickets),
        "mock": mock,
        "seed": seed,
        "model_small": "mock-small" if mock else settings.model_small,
        "model_large": "mock-large" if mock else settings.model_large,
        "confidence_threshold": settings.confidence_threshold,
        "max_concurrency": settings.max_concurrency,
        "started_at_utc": started_at.isoformat(timespec="seconds"),
        "finished_at_utc": finished_at.isoformat(timespec="seconds"),
        "price_tier_at_start": price_tier(started_at),
        "pricing_source": pricing["source"],
        "pricing_retrieved_at": pricing["retrieved_at"],
        "pii_masked": dict(ctx.pii.masked),
        "git_commit": _git_commit(),
    }
    metrics = compute_metrics(results, ctx.gold, ctx.traces.records, wall)
    if run_dir:
        (run_dir / "meta.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
        (run_dir / "metrics.json").write_text(json.dumps(metrics, indent=2), encoding="utf-8")
        with (run_dir / "results.jsonl").open("w", encoding="utf-8") as f:
            for r in results:
                f.write(r.model_dump_json() + "\n")
    return {"meta": meta, "metrics": metrics, "results": results}


def new_run_dir(label: str) -> Path:
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    return RUNS_DIR / f"{stamp}_{label}"


def load_results(run_dir: Path) -> list[TicketResult]:
    lines = (run_dir / "results.jsonl").read_text(encoding="utf-8").splitlines()
    return [TicketResult.model_validate_json(line) for line in lines if line.strip()]
