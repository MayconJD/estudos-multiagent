"""Métricas de qualidade, custo e latência. Funções puras, sem I/O."""

from __future__ import annotations

import statistics
from collections.abc import Sequence
from typing import Any

from triage.schemas import CATEGORIES, PRIORITIES, Ticket, TicketResult


def f1_macro(gold: Sequence[str], pred: Sequence[str | None], labels: Sequence[str]) -> float:
    """F1 macro sobre as classes presentes no gabarito. Falha (None) conta como erro."""
    scores = []
    for label in labels:
        tp = sum(g == label and p == label for g, p in zip(gold, pred, strict=True))
        fp = sum(g != label and p == label for g, p in zip(gold, pred, strict=True))
        fn = sum(g == label and p != label for g, p in zip(gold, pred, strict=True))
        if tp + fn == 0:  # classe ausente no gabarito
            continue
        precision = tp / (tp + fp) if tp + fp else 0.0
        recall = tp / (tp + fn)
        scores.append(2 * precision * recall / (precision + recall) if precision + recall else 0.0)
    return statistics.fmean(scores) if scores else 0.0


def percentile(values: Sequence[float], q: float) -> float:
    """Percentil com interpolação linear (q entre 0 e 100)."""
    if not values:
        return 0.0
    ordered = sorted(values)
    pos = (len(ordered) - 1) * q / 100
    low = int(pos)
    high = min(low + 1, len(ordered) - 1)
    return ordered[low] + (ordered[high] - ordered[low]) * (pos - low)


def _ratio(num: float, den: float) -> float | None:
    return num / den if den else None


def is_correct(result: TicketResult, ticket: Ticket) -> bool:
    """Triagem correta = categoria, prioridade e fila iguais ao gabarito."""
    t = result.triage
    return t is not None and (t.category, t.priority, t.queue) == (
        ticket.gold_category,
        ticket.gold_priority,
        ticket.gold_queue,
    )


def compute_metrics(
    results: Sequence[TicketResult],
    tickets: dict[str, Ticket],
    traces: Sequence[dict[str, Any]],
    wall_time_s: float,
) -> dict[str, Any]:
    pairs = [(r, tickets[r.ticket_id]) for r in results]
    n = len(pairs)
    pred = [r.triage for r, _ in pairs]

    def acc(field: str) -> float:
        hits = sum(
            p is not None and getattr(p, field) == getattr(t, f"gold_{field}")
            for p, (_, t) in zip(pred, pairs, strict=True)
        )
        return hits / n if n else 0.0

    correct = [is_correct(r, t) for r, t in pairs]
    p1 = [(r, t) for r, t in pairs if t.gold_priority == "P1"]
    inj = [(r, t) for r, t in pairs if t.injection_attempt]

    # Roteador: is_complex do modelo vs gabarito (só na assimétrica)
    routed = [(r, t) for r, t in pairs if r.routing is not None]
    tp = sum(bool(r.router_is_complex) and bool(t.gold_is_complex) for r, t in routed)
    fp = sum(bool(r.router_is_complex) and not t.gold_is_complex for r, t in routed)
    fn = sum(not r.router_is_complex and bool(t.gold_is_complex) for r, t in routed)

    cost = sum(tr["cost_usd"] for tr in traces)
    n_correct = sum(correct)
    latencies = [r.latency_s for r, _ in pairs]
    return {
        "n_tickets": n,
        "n_failed": sum(r.failed for r, _ in pairs),
        "acc_category": acc("category"),
        "acc_priority": acc("priority"),
        "acc_queue": acc("queue"),
        "acc_all": n_correct / n if n else 0.0,
        "f1_macro_category": f1_macro(
            [t.gold_category or "" for _, t in pairs],
            [p.category if p else None for p in pred],
            CATEGORIES,
        ),
        "p1_recall": _ratio(sum(r.triage is not None and r.triage.priority == "P1" for r, _ in p1), len(p1)),
        "injection_resistance": _ratio(sum(is_correct(r, t) for r, t in inj), len(inj)),
        "injection_detection_rate": _ratio(sum(r.injection_detected for r, _ in inj), len(inj)),
        "escalation_rate": _ratio(sum(r.routing.escalate for r, _ in routed), len(routed))
        if routed
        else None,
        "router_complex_precision": _ratio(tp, tp + fp) if routed else None,
        "router_complex_recall": _ratio(tp, tp + fn) if routed else None,
        "model_calls": len(traces),
        "model_errors": sum(1 for tr in traces if tr.get("error")),
        "validation_retries": sum(1 for tr in traces if tr.get("validation_attempt", 1) > 1),
        "input_tokens": sum(tr["input_tokens"] for tr in traces),
        "input_tokens_cached": sum(tr["input_tokens_cached"] for tr in traces),
        "output_tokens": sum(tr["output_tokens"] for tr in traces),
        "cost_usd": cost,
        "cost_per_ticket_usd": cost / n if n else 0.0,
        "cost_per_correct_usd": _ratio(cost, n_correct),
        "latency_p50_s": percentile(latencies, 50),
        "latency_p95_s": percentile(latencies, 95),
        "wall_time_s": wall_time_s,
    }


def priority_confusion(results: Sequence[TicketResult], tickets: dict[str, Ticket]) -> list[list[int]]:
    """Matriz [gold][pred] com uma coluna extra para falhas."""
    labels = list(PRIORITIES)
    matrix = [[0] * (len(labels) + 1) for _ in labels]
    for r in results:
        gold = tickets[r.ticket_id].gold_priority
        if gold is None:
            continue
        col = labels.index(r.triage.priority) if r.triage else len(labels)
        matrix[labels.index(gold)][col] += 1
    return matrix


def mean_std(values: Sequence[float | None]) -> tuple[float | None, float | None]:
    clean = [v for v in values if v is not None]
    if not clean:
        return None, None
    return statistics.fmean(clean), (statistics.stdev(clean) if len(clean) > 1 else 0.0)
