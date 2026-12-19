import pytest

from triage.metrics import compute_metrics, f1_macro, percentile, priority_confusion
from triage.schemas import RoutingDecision, Ticket, TicketResult, Triage


def ticket(tid, cat="rede", pri="P3", queue="N1", cx=False, inj=False):
    return Ticket(
        id=tid,
        title="t",
        description="d",
        requester_department="X",
        gold_category=cat,
        gold_priority=pri,
        gold_queue=queue,
        gold_is_complex=cx,
        injection_attempt=inj,
    )


def result(tid, cat="rede", pri="P3", queue="N1", failed=False, routing=None, router_cx=None):
    triage = (
        None
        if failed
        else Triage(
            category=cat,
            priority=pri,
            queue=queue,
            summary="s",
            suggested_reply="r",
            needs_human=False,
            is_complex=False,
            confidence=0.9,
        )
    )
    return TicketResult(
        ticket_id=tid,
        architecture="a",
        triage=triage,
        failed=failed,
        routing=routing,
        router_is_complex=router_cx,
        latency_s=1.0,
    )


def test_f1_macro_perfect_and_partial():
    assert f1_macro(["a", "b"], ["a", "b"], ["a", "b"]) == 1.0
    # a: P=1 R=0.5 F1=0.667 ; b: P=0.5 R=1 F1=0.667
    assert f1_macro(["a", "a", "b"], ["a", "b", "b"], ["a", "b"]) == pytest.approx(2 / 3)


def test_percentile():
    assert percentile([1, 2, 3, 4], 50) == 2.5
    assert percentile([10], 95) == 10
    assert percentile([], 50) == 0.0


def test_metrics_counts_failures_as_wrong_and_cost_per_correct():
    tickets = {t.id: t for t in [ticket("1", pri="P1", queue="N2"), ticket("2"), ticket("3")]}
    results = [result("1", pri="P1", queue="N2"), result("2", pri="P4"), result("3", failed=True)]
    traces = [{"cost_usd": 0.01, "input_tokens": 100, "input_tokens_cached": 0, "output_tokens": 10}] * 3
    m = compute_metrics(results, tickets, traces, wall_time_s=2.0)
    assert m["acc_all"] == pytest.approx(1 / 3)
    assert m["n_failed"] == 1
    assert m["p1_recall"] == 1.0
    assert m["cost_usd"] == pytest.approx(0.03)
    assert m["cost_per_correct_usd"] == pytest.approx(0.03)
    assert m["escalation_rate"] is None  # simétrica: sem roteamento


def test_router_precision_recall_and_escalation():
    tickets = {t.id: t for t in [ticket("1", cx=True), ticket("2", cx=True), ticket("3")]}
    esc = RoutingDecision(
        escalate=True, rules_triggered=["x"], reason="r", router_confidence=0.5, model_used="L"
    )
    keep = RoutingDecision(
        escalate=False, rules_triggered=[], reason="r", router_confidence=0.9, model_used="S"
    )
    results = [
        result("1", routing=esc, router_cx=True),  # TP
        result("2", routing=keep, router_cx=False),  # FN
        result("3", routing=esc, router_cx=True),  # FP
    ]
    m = compute_metrics(results, tickets, [], wall_time_s=1.0)
    assert m["router_complex_precision"] == 0.5
    assert m["router_complex_recall"] == 0.5
    assert m["escalation_rate"] == pytest.approx(2 / 3)
    assert m["cost_per_correct_usd"] == 0.0


def test_priority_confusion_has_failure_column():
    tickets = {"1": ticket("1", pri="P1"), "2": ticket("2", pri="P1")}
    matrix = priority_confusion([result("1", pri="P2"), result("2", failed=True)], tickets)
    assert matrix[0][1] == 1  # P1 previsto como P2
    assert matrix[0][4] == 1  # falha
