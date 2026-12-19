"""Avaliação completa: cada configuração roda N vezes e as métricas viram média ± desvio."""

from __future__ import annotations

import json
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from triage.config import ROOT
from triage.metrics import mean_std
from triage.pipeline import CONFIGS, new_run_dir, run_config

RESULTS_DIR = ROOT / "resultados"


def eval_path(split: str, mock: bool) -> Path:
    return RESULTS_DIR / f"eval_{split}{'_mock' if mock else ''}.json"


async def run_eval(
    split: str,
    repeats: int,
    *,
    mock: bool = False,
    limit: int | None = None,
    configs: list[str] | None = None,
    on_progress: Callable[[str], None] = print,
) -> dict[str, Any]:
    summary: dict[str, Any] = {
        "split": split,
        "repeats": repeats,
        "mock": mock,
        "created_at_utc": datetime.now(UTC).isoformat(timespec="seconds"),
        "configs": {},
    }
    for label in configs or list(CONFIGS):
        arch, size = CONFIGS[label]
        runs = []
        for i in range(repeats):
            run_dir = new_run_dir(f"{label}_{split}_r{i + 1}{'_mock' if mock else ''}")
            out = await run_config(arch, size, split, mock=mock, limit=limit, seed=i, run_dir=run_dir)
            m = out["metrics"]
            on_progress(
                f"{label} r{i + 1}: acerto={m['acc_all']:.3f} custo=US${m['cost_usd']:.4f} "
                f"falhas={m['n_failed']} -> {run_dir.name}"
            )
            runs.append({"run_dir": run_dir.relative_to(ROOT).as_posix(), "meta": out["meta"], "metrics": m})
        keys = runs[0]["metrics"].keys()
        aggregate = {}
        for k in keys:
            mean, std = mean_std([r["metrics"][k] for r in runs])
            aggregate[k] = {"mean": mean, "std": std}
        summary["configs"][label] = {"runs": runs, "aggregate": aggregate}

    RESULTS_DIR.mkdir(exist_ok=True)
    eval_path(split, mock).write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    return summary
