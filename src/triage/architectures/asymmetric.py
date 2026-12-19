"""Arquitetura assimétrica: roteador barato triagem tudo e escala só o necessário."""

from __future__ import annotations

import asyncio
import time

from triage.agent_runner import TriageAgent, make_agent
from triage.architectures.common import RunContext
from triage.injection import detect_injection
from triage.prompts import base_instruction, render_for_specialist, render_ticket, specialist_instruction
from triage.routing import decide_escalation
from triage.schemas import Ticket, TicketResult


async def run_asymmetric(tickets: list[Ticket], ctx: RunContext) -> list[TicketResult]:
    router = TriageAgent(make_agent("router", ctx.model("small"), base_instruction()), ctx.plugins)
    specialist = TriageAgent(
        make_agent("specialist", ctx.model("large"), specialist_instruction()), ctx.plugins
    )

    async def handle(ticket: Ticket) -> TicketResult:
        hits = detect_injection(f"{ticket.title}\n{ticket.description}")
        async with ctx.semaphore:
            started = time.perf_counter()
            draft, error, _ = await router.triage(render_ticket(ticket), ctx.state_for(ticket, "router"))
            decision = decide_escalation(
                draft,
                hits,
                ctx.settings.confidence_threshold,
                router_model=router.model_name,
                specialist_model=specialist.model_name,
            )
            final = draft
            if decision.escalate:
                final, error, _ = await specialist.triage(
                    render_for_specialist(ticket, draft), ctx.state_for(ticket, "specialist")
                )
            latency = time.perf_counter() - started

        ctx.log_routing(
            {
                "ticket_id": ticket.id,
                **decision.model_dump(),
                "injection_hits": hits,
                "router_error": None if draft else error,
            }
        )
        return TicketResult(
            ticket_id=ticket.id,
            architecture=ctx.architecture,
            triage=final,
            failed=final is None,
            error=error if final is None else None,
            injection_detected=bool(hits),
            router_is_complex=draft.is_complex if draft else None,
            routing=decision,
            latency_s=round(latency, 3),
        )

    return list(await asyncio.gather(*(handle(t) for t in tickets)))
