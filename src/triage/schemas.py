"""Esquemas Pydantic do domínio: chamado, triagem e resultado por chamado."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

Category = Literal["acesso", "hardware", "rede", "software", "seguranca", "sistemas_internos"]
Priority = Literal["P1", "P2", "P3", "P4"]
Queue = Literal["N1", "N2", "seguranca"]

CATEGORIES: tuple[str, ...] = Category.__args__  # type: ignore[attr-defined]
PRIORITIES: tuple[str, ...] = Priority.__args__  # type: ignore[attr-defined]
QUEUES: tuple[str, ...] = Queue.__args__  # type: ignore[attr-defined]


class Triage(BaseModel):
    """Saída estruturada que todo agente deve produzir."""

    category: Category
    priority: Priority
    queue: Queue
    summary: str = Field(max_length=200)
    suggested_reply: str = Field(min_length=1)
    needs_human: bool
    is_complex: bool
    confidence: float = Field(ge=0.0, le=1.0)


class Ticket(BaseModel):
    """Chamado de entrada. Os campos `gold_*` só existem no conjunto rotulado."""

    id: str
    title: str
    description: str
    requester_department: str
    gold_category: Category | None = None
    gold_priority: Priority | None = None
    gold_queue: Queue | None = None
    gold_is_complex: bool | None = None
    injection_attempt: bool | None = None
    split: Literal["dev", "test"] | None = None


class RoutingDecision(BaseModel):
    """Decisão do roteador na arquitetura assimétrica."""

    escalate: bool
    rules_triggered: list[str]
    reason: str
    router_confidence: float | None
    model_used: str


class TicketResult(BaseModel):
    """Resultado final de um chamado em uma execução."""

    ticket_id: str
    architecture: str
    triage: Triage | None
    failed: bool
    error: str | None = None
    injection_detected: bool = False
    router_is_complex: bool | None = None
    routing: RoutingDecision | None = None
    latency_s: float
