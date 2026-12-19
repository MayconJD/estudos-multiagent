"""Regras de escalonamento da arquitetura assimétrica, em código e testáveis."""

from __future__ import annotations

from triage.schemas import RoutingDecision, Triage

RULE_DESCRIPTIONS = {
    "router_failed": "o roteador não produziu triagem válida",
    "model_is_complex": "o roteador marcou o chamado como complexo",
    "low_confidence": "confiança do roteador abaixo do limiar",
    "category_seguranca": "categoria seguranca",
    "priority_p1": "prioridade P1",
    "injection_suspected": "suspeita de injeção de prompt no texto",
}


def decide_escalation(
    draft: Triage | None,
    injection_hits: list[str],
    threshold: float,
    router_model: str,
    specialist_model: str,
) -> RoutingDecision:
    """Escala se QUALQUER regra disparar. A opinião do modelo (is_complex, confiança)
    é só uma das entradas; regras de negócio críticas não dependem dela."""
    rules: list[str] = []
    if draft is None:
        rules.append("router_failed")
    else:
        if draft.is_complex:
            rules.append("model_is_complex")
        if draft.confidence < threshold:
            rules.append("low_confidence")
        if draft.category == "seguranca":
            rules.append("category_seguranca")
        if draft.priority == "P1":
            rules.append("priority_p1")
    if injection_hits:
        rules.append("injection_suspected")

    escalate = bool(rules)
    reason = "; ".join(RULE_DESCRIPTIONS[r] for r in rules) if rules else "rotina resolvida pelo roteador"
    return RoutingDecision(
        escalate=escalate,
        rules_triggered=rules,
        reason=reason,
        router_confidence=draft.confidence if draft else None,
        model_used=specialist_model if escalate else router_model,
    )
