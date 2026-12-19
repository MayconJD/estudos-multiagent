"""Estimativa de tokens e custo antes de rodar, calibrada por execuções reais se houver."""

from __future__ import annotations

import json
from typing import Any

from triage.config import Settings, get_settings
from triage.cost import compute_cost, load_pricing, pricing_key
from triage.pipeline import CONFIGS, RUNS_DIR, load_tickets
from triage.prompts import base_instruction, render_ticket, specialist_instruction

DEFAULT_CHARS_PER_TOKEN = 3.5
DEFAULT_OUTPUT_TOKENS = 250
DEFAULT_ESCALATION_RATE = 0.5


def _calibration() -> dict[str, Any]:
    """Lê traces reais (não simulados) para medir chars/token, saída média e escalonamento."""
    in_tokens = out_tokens = calls = 0
    escalated = routed = 0
    sources = []
    for trace_file in sorted(RUNS_DIR.glob("*/traces.jsonl")):
        meta_file = trace_file.parent / "meta.json"
        if not meta_file.exists() or json.loads(meta_file.read_text(encoding="utf-8"))["mock"]:
            continue
        for line in trace_file.read_text(encoding="utf-8").splitlines():
            t = json.loads(line)
            if t.get("error") or t.get("validation_attempt", 1) > 1:
                continue
            in_tokens += t["input_tokens"]
            out_tokens += t["output_tokens"]
            calls += 1
        routing = trace_file.parent / "routing.jsonl"
        if routing.exists():
            for line in routing.read_text(encoding="utf-8").splitlines():
                routed += 1
                escalated += json.loads(line)["escalate"]
        sources.append(trace_file.parent.name)
    return {
        "calls": calls,
        "avg_input_tokens": in_tokens / calls if calls else None,
        "avg_output_tokens": out_tokens / calls if calls else None,
        "escalation_rate": escalated / routed if routed else None,
        "sources": sources,
    }


def estimate(split: str, repeats: int = 3, settings: Settings | None = None) -> dict[str, Any]:
    settings = settings or get_settings()
    tickets = load_tickets(split)
    pricing = load_pricing()
    cal = _calibration()

    chars = sum(len(base_instruction()) + len(render_ticket(t)) for t in tickets) / len(tickets)
    heuristic_in = chars / DEFAULT_CHARS_PER_TOKEN
    avg_in = cal["avg_input_tokens"] or heuristic_in
    avg_out = cal["avg_output_tokens"] or DEFAULT_OUTPUT_TOKENS
    esc = cal["escalation_rate"] if cal["escalation_rate"] is not None else DEFAULT_ESCALATION_RATE
    spec_extra = (len(specialist_instruction()) - len(base_instruction())) / DEFAULT_CHARS_PER_TOKEN + avg_out

    def call_cost(size: str, tokens_in: float, tier: str) -> float:
        model = pricing_key(settings.model_for(size))
        return compute_cost(model, 0, int(tokens_in), int(avg_out), tier, pricing)  # sem cache: pior caso

    rows = {}
    for label, (arch, size) in CONFIGS.items():
        for tier in ("peak", "off_peak"):
            if arch == "symmetric":
                per_ticket = call_cost(size or "small", avg_in, tier)
                calls = 1.0
            else:
                per_ticket = call_cost("small", avg_in, tier) + esc * call_cost(
                    "large", avg_in + spec_extra, tier
                )
                calls = 1 + esc
            rows.setdefault(label, {})[tier] = per_ticket * len(tickets) * repeats
        rows[label]["calls"] = calls * len(tickets) * repeats
    return {
        "split": split,
        "n_tickets": len(tickets),
        "repeats": repeats,
        "avg_input_tokens": avg_in,
        "avg_output_tokens": avg_out,
        "escalation_rate_assumed": esc,
        "calibrated_from": cal["sources"],
        "configs": rows,
        "total_peak_usd": sum(r["peak"] for r in rows.values()),
        "total_off_peak_usd": sum(r["off_peak"] for r in rows.values()),
    }
