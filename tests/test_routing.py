import pytest

from triage.routing import decide_escalation
from triage.schemas import Triage


def draft(**overrides) -> Triage:
    base = {
        "category": "hardware",
        "priority": "P3",
        "queue": "N1",
        "summary": "Mouse parou.",
        "suggested_reply": "Olá!",
        "needs_human": False,
        "is_complex": False,
        "confidence": 0.9,
    }
    return Triage.model_validate({**base, **overrides})


def decide(d, hits=None):
    return decide_escalation(d, hits or [], 0.7, "small", "large")


def test_routine_stays_with_router():
    decision = decide(draft())
    assert not decision.escalate
    assert decision.model_used == "small"
    assert decision.rules_triggered == []


@pytest.mark.parametrize(
    "overrides,rule",
    [
        ({"is_complex": True}, "model_is_complex"),
        ({"confidence": 0.5}, "low_confidence"),
        ({"category": "seguranca", "queue": "seguranca"}, "category_seguranca"),
        ({"priority": "P1"}, "priority_p1"),
    ],
)
def test_each_rule_escalates(overrides, rule):
    decision = decide(draft(**overrides))
    assert decision.escalate
    assert rule in decision.rules_triggered
    assert decision.model_used == "large"


def test_threshold_is_strict():
    assert not decide(draft(confidence=0.7)).escalate
    assert decide(draft(confidence=0.69)).escalate


def test_injection_escalates_even_if_model_is_confident():
    decision = decide(draft(confidence=0.99), hits=["ignore as instruções"])
    assert decision.rules_triggered == ["injection_suspected"]


def test_router_failure_escalates():
    decision = decide(None)
    assert decision.escalate
    assert decision.rules_triggered == ["router_failed"]
    assert decision.router_confidence is None


def test_multiple_rules_are_all_recorded():
    decision = decide(draft(priority="P1", is_complex=True, confidence=0.3))
    assert set(decision.rules_triggered) == {"priority_p1", "model_is_complex", "low_confidence"}
