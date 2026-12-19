"""Construção dos modelos: DeepSeek via LiteLLM (real) ou MockLlm (testes e --mock)."""

from __future__ import annotations

import asyncio
import random
from collections.abc import AsyncGenerator
from typing import Any

import litellm
from google.adk.models.base_llm import BaseLlm
from google.adk.models.lite_llm import LiteLlm
from google.adk.models.llm_request import LlmRequest
from google.adk.models.llm_response import LlmResponse

from triage.config import Settings
from triage.mock_llm import PROFILES, MockLlm
from triage.schemas import Ticket

RETRYABLE_STATUS = {408, 409, 429}


def is_retryable(exc: BaseException) -> bool:
    """429, 5xx, timeouts e falhas de conexão merecem nova tentativa; o resto não."""
    if isinstance(exc, (asyncio.TimeoutError, TimeoutError, litellm.APIConnectionError)):
        return True
    status = getattr(exc, "status_code", None)
    return isinstance(status, int) and (status in RETRYABLE_STATUS or status >= 500)


class ResilientLiteLlm(LiteLlm):
    """LiteLlm com timeout por chamada e retry com backoff exponencial + jitter.

    O número de novas tentativas vai em `custom_metadata["network_retries"]` para o
    plugin de observabilidade registrar.
    """

    timeout_s: float = 60.0
    max_retries: int = 3
    base_delay_s: float = 1.0

    def __init__(
        self,
        model: str,
        *,
        timeout_s: float = 60.0,
        max_retries: int = 3,
        base_delay_s: float = 1.0,
        **kwargs: Any,
    ) -> None:
        super().__init__(model=model, **kwargs)
        self.timeout_s = timeout_s
        self.max_retries = max_retries
        self.base_delay_s = base_delay_s

    async def _collect(self, llm_request: LlmRequest) -> list[LlmResponse]:
        return [r async for r in super().generate_content_async(llm_request, stream=False)]

    async def generate_content_async(
        self, llm_request: LlmRequest, stream: bool = False
    ) -> AsyncGenerator[LlmResponse, None]:
        retries = 0
        while True:
            try:
                responses = await asyncio.wait_for(self._collect(llm_request), self.timeout_s)
                break
            except Exception as exc:
                if retries >= self.max_retries or not is_retryable(exc):
                    raise
                delay = self.base_delay_s * 2**retries + random.uniform(0, 0.5)
                retries += 1
                await asyncio.sleep(delay)
        for response in responses:
            response.custom_metadata = {**(response.custom_metadata or {}), "network_retries": retries}
            yield response


def build_model(
    size: str,
    settings: Settings,
    *,
    mock: bool = False,
    gold: dict[str, Ticket] | None = None,
    seed: int = 0,
    mock_latency: bool = True,
) -> BaseLlm:
    """Cria o modelo 'small' ou 'large'. No modo mock não há rede nem custo real."""
    if mock:
        return MockLlm(
            model=f"mock-{size}",
            profile=PROFILES[size],
            gold=gold or {},
            seed=seed,
            simulate_latency=mock_latency,
        )
    return ResilientLiteLlm(
        model=settings.model_for(size),
        timeout_s=settings.request_timeout_s,
        max_retries=settings.max_retries,
        # Parâmetros repassados ao LiteLLM / API DeepSeek:
        response_format={"type": "json_object"},
        thinking={"type": "disabled"},  # temperatura 0 só vale sem modo de raciocínio
        max_tokens=800,
        num_retries=0,  # o retry é nosso, para ficar visível nos traces
    )
