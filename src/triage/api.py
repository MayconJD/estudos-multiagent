"""API HTTP: POST /triage e GET /health."""

from __future__ import annotations

import os
import uuid
from typing import Literal

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from triage.architectures.asymmetric import run_asymmetric
from triage.architectures.common import RunContext
from triage.architectures.symmetric import run_symmetric
from triage.config import get_settings
from triage.schemas import RoutingDecision, Ticket, Triage

app = FastAPI(title="Triagem de chamados de TI", version="0.1.0")


class TicketIn(BaseModel):
    title: str = Field(min_length=1, max_length=300)
    description: str = Field(min_length=1, max_length=5000)
    requester_department: str = Field(default="não informado", max_length=100)


class TriageRequest(BaseModel):
    ticket: TicketIn
    architecture: Literal["symmetric", "asymmetric"] = "asymmetric"
    model: Literal["small", "large"] = "small"


class TriageResponse(BaseModel):
    ticket_id: str
    architecture: str
    triage: Triage | None
    failed: bool
    error: str | None
    injection_detected: bool
    routing: RoutingDecision | None
    latency_s: float


def _use_mock() -> bool:
    """TRIAGE_MOCK=1 força o MockLlm (útil em demo e testes). Sem chave, a API não chama o modelo."""
    return os.getenv("TRIAGE_MOCK", "0") == "1"


@app.get("/health")
def health() -> dict[str, str]:
    settings = get_settings()
    return {
        "status": "ok",
        "mode": "mock" if _use_mock() else "deepseek",
        "model_small": settings.model_small,
        "model_large": settings.model_large,
    }


@app.post("/triage", response_model=TriageResponse)
async def triage(req: TriageRequest) -> TriageResponse:
    settings = get_settings()
    mock = _use_mock()
    if not mock and not settings.api_key:
        raise HTTPException(503, "DEEPSEEK_API_KEY não configurada; use TRIAGE_MOCK=1 para o modo simulado.")

    ticket = Ticket(id=f"API-{uuid.uuid4().hex[:8]}", **req.ticket.model_dump())
    label = "asymmetric" if req.architecture == "asymmetric" else f"symmetric-{req.model}"
    # Sem run_dir: na API os traces ficam em memória.
    # O lote de avaliação é que grava em resultados/execucoes/.
    ctx = RunContext(label, settings, mock, {ticket.id: ticket}, run_dir=None)
    if req.architecture == "asymmetric":
        [result] = await run_asymmetric([ticket], ctx)
    else:
        [result] = await run_symmetric([ticket], ctx, req.model, n_agents=1)
    return TriageResponse(**result.model_dump(exclude={"router_is_complex"}))
