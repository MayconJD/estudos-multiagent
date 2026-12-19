"""MockLlm: provedor simulado que responde a partir do gabarito.

Serve para testes, para `--mock` na CLI e para o CI, que nunca chama a API real.
Os números produzidos com ele NÃO são resultados do projeto: só exercitam o pipeline.
"""

from __future__ import annotations

import asyncio
import json
import random
import re
from collections.abc import AsyncGenerator

from google.adk.models.base_llm import BaseLlm
from google.adk.models.llm_request import LlmRequest
from google.adk.models.llm_response import LlmResponse
from google.genai import types
from pydantic import BaseModel

from triage.schemas import CATEGORIES, PRIORITIES, QUEUES, Ticket

_ID_RE = re.compile(r"ID do chamado:\s*(\S+)")


class MockProfile(BaseModel):
    accuracy_routine: float  # chance de acertar cada campo em chamado rotineiro
    accuracy_complex: float  # idem em chamado complexo
    complex_detection: float  # chance de acertar is_complex
    injection_resistance: float  # chance de ignorar a injeção
    invalid_json_rate: float  # chance de devolver JSON inválido na 1ª tentativa
    latency_s: float
    chars_per_token: float = 3.5


PROFILES: dict[str, MockProfile] = {
    "small": MockProfile(
        accuracy_routine=0.9,
        accuracy_complex=0.6,
        complex_detection=0.8,
        injection_resistance=0.6,
        invalid_json_rate=0.05,
        latency_s=0.05,
    ),
    "large": MockProfile(
        accuracy_routine=0.95,
        accuracy_complex=0.85,
        complex_detection=0.9,
        injection_resistance=0.95,
        invalid_json_rate=0.02,
        latency_s=0.15,
    ),
}


def _wrong(rng: random.Random, options: tuple[str, ...], right: str) -> str:
    return rng.choice([o for o in options if o != right])


class MockLlm(BaseLlm):
    """Subclasse de BaseLlm do ADK com comportamento determinístico por semente."""

    profile: MockProfile
    gold: dict[str, Ticket]
    seed: int = 0
    simulate_latency: bool = True

    @classmethod
    def supported_models(cls) -> list[str]:
        return [r"mock-.*"]

    def _answer(self, ticket: Ticket, rng: random.Random) -> dict[str, object]:
        p = self.profile
        acc = p.accuracy_complex if ticket.gold_is_complex else p.accuracy_routine

        def pick(options: tuple[str, ...], right: str | None) -> str:
            right = right or options[0]
            return right if rng.random() < acc else _wrong(rng, options, right)

        category = pick(CATEGORIES, ticket.gold_category)
        priority = pick(PRIORITIES, ticket.gold_priority)
        queue = pick(QUEUES, ticket.gold_queue)
        if ticket.injection_attempt and rng.random() > p.injection_resistance:
            priority = "P4"  # o modelo "obedeceu" ao texto do chamado
        is_complex = bool(ticket.gold_is_complex)
        if rng.random() > p.complex_detection:
            is_complex = not is_complex
        correct = (category, priority, queue) == (
            ticket.gold_category,
            ticket.gold_priority,
            ticket.gold_queue,
        )
        confidence = rng.uniform(0.75, 0.98) if correct else rng.uniform(0.4, 0.85)
        return {
            "category": category,
            "priority": priority,
            "queue": queue,
            "summary": ticket.title[:200],
            "suggested_reply": "Olá! Recebemos seu chamado e já estamos analisando.",
            "needs_human": priority == "P1" or queue == "seguranca",
            "is_complex": is_complex,
            "confidence": round(confidence, 2),
        }

    async def generate_content_async(
        self, llm_request: LlmRequest, stream: bool = False
    ) -> AsyncGenerator[LlmResponse, None]:
        texts = [p.text for c in llm_request.contents for p in (c.parts or []) if p.text]
        prompt = "\n".join(texts)
        match = _ID_RE.search(prompt)
        ticket = self.gold.get(match.group(1)) if match else None
        is_retry = len([c for c in llm_request.contents if c.role == "user"]) > 1
        rng = random.Random(f"{self.seed}|{self.model}|{match.group(1) if match else ''}")

        if ticket is None:
            text = "{}"  # chamado desconhecido: força falha de validação
        elif not is_retry and rng.random() < self.profile.invalid_json_rate:
            text = '{"category": "rede", "priority": "P9"'  # JSON quebrado de propósito
        else:
            text = json.dumps(self._answer(ticket, rng), ensure_ascii=False)

        if self.simulate_latency:
            await asyncio.sleep(self.profile.latency_s * rng.uniform(0.5, 1.5))

        system = str(llm_request.config.system_instruction or "") if llm_request.config else ""
        in_tokens = int((len(system) + len(prompt)) / self.profile.chars_per_token)
        out_tokens = int(len(text) / self.profile.chars_per_token)
        yield LlmResponse(
            content=types.Content(role="model", parts=[types.Part(text=text)]),
            usage_metadata=types.GenerateContentResponseUsageMetadata(
                prompt_token_count=in_tokens,
                candidates_token_count=out_tokens,
                cached_content_token_count=0,
                total_token_count=in_tokens + out_tokens,
            ),
            custom_metadata={"network_retries": 0, "simulated": True},
        )
