"""Arquitetura simétrica: N agentes idênticos (mesmo modelo e prompt) em paralelo."""

from __future__ import annotations

import asyncio
import time

from triage.agent_runner import TriageAgent, make_agent
from triage.architectures.common import RunContext
from triage.injection import detect_injection
from triage.prompts import base_instruction, render_ticket
from triage.schemas import Ticket, TicketResult


async def run_symmetric(
    tickets: list[Ticket], ctx: RunContext, size: str, n_agents: int = 3
) -> list[TicketResult]:
    """Distribui os chamados em rodízio entre N agentes; o semáforo limita a concorrência."""
    agents = [
        TriageAgent(make_agent(f"triage_agent_{i + 1}", ctx.model(size), base_instruction()), ctx.plugins)
        for i in range(n_agents)
    ]

    async def handle(index: int, ticket: Ticket) -> TicketResult:
        agent = agents[index % n_agents]
        hits = detect_injection(f"{ticket.title}\n{ticket.description}")
        async with ctx.semaphore:
            started = time.perf_counter()
            triage, error, _ = await agent.triage(render_ticket(ticket), ctx.state_for(ticket, "worker"))
            latency = time.perf_counter() - started
        return TicketResult(
            ticket_id=ticket.id,
            architecture=ctx.architecture,
            triage=triage,
            failed=triage is None,
            error=error,
            injection_detected=bool(hits),
            router_is_complex=None,
            latency_s=round(latency, 3),
        )

    return list(await asyncio.gather(*(handle(i, t) for i, t in enumerate(tickets))))
