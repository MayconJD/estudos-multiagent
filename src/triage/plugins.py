"""Plugins do ADK: mascaramento de dados pessoais e observabilidade por chamada."""

from __future__ import annotations

import json
import logging
import time
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from google.adk.agents.callback_context import CallbackContext
from google.adk.models.llm_request import LlmRequest
from google.adk.models.llm_response import LlmResponse
from google.adk.plugins.base_plugin import BasePlugin

from triage.cost import compute_cost, price_tier, pricing_key
from triage.pii import mask_pii

log = logging.getLogger(__name__)


class PiiMaskingPlugin(BasePlugin):
    """Mascara e-mail, CPF, telefone, IP e logins antes de cada chamada ao modelo."""

    def __init__(self) -> None:
        super().__init__(name="pii_masking")
        self.masked: Counter[str] = Counter()

    async def before_model_callback(
        self, *, callback_context: CallbackContext, llm_request: LlmRequest
    ) -> LlmResponse | None:
        for content in llm_request.contents:
            for part in content.parts or []:
                if part.text:
                    part.text, counts = mask_pii(part.text)
                    self.masked.update(counts)
        return None


class TraceWriter:
    """Acumula registros em memória e grava em JSONL (uma linha por chamada ao modelo)."""

    def __init__(self, path: Path | None) -> None:
        self.path = path
        self.records: list[dict[str, Any]] = []
        if path:
            path.parent.mkdir(parents=True, exist_ok=True)

    def write(self, record: dict[str, Any]) -> None:
        self.records.append(record)
        if self.path:
            with self.path.open("a", encoding="utf-8") as f:
                f.write(json.dumps(record, ensure_ascii=False) + "\n")


class TracingPlugin(BasePlugin):
    """Registra tokens, latência, custo, tentativas e erros de cada chamada ao modelo."""

    def __init__(self, writer: TraceWriter, mock_aliases: dict[str, str] | None = None) -> None:
        super().__init__(name="tracing")
        self.writer = writer
        self.mock_aliases = mock_aliases or {}
        self._pending: dict[tuple[str, str], tuple[float, str]] = {}

    @staticmethod
    def _key(ctx: CallbackContext) -> tuple[str, str]:
        return (ctx.invocation_id, ctx.agent_name)

    def _base(self, ctx: CallbackContext, model: str, started: float) -> dict[str, Any]:
        now = datetime.now(UTC)
        return {
            "timestamp_utc": now.isoformat(timespec="seconds"),
            "price_tier": price_tier(now),
            "architecture": ctx.state.get("architecture"),
            "agent": ctx.agent_name,
            "role": ctx.state.get("role"),
            "model": model,
            "ticket_id": ctx.state.get("ticket_id"),
            "validation_attempt": ctx.state.get("attempt", 1),
            "latency_s": round(time.perf_counter() - started, 3),
        }

    async def before_model_callback(
        self, *, callback_context: CallbackContext, llm_request: LlmRequest
    ) -> LlmResponse | None:
        model = llm_request.model or "desconhecido"
        self._pending[self._key(callback_context)] = (time.perf_counter(), model)
        return None

    async def after_model_callback(
        self, *, callback_context: CallbackContext, llm_response: LlmResponse
    ) -> LlmResponse | None:
        started, model = self._pending.pop(self._key(callback_context), (time.perf_counter(), "?"))
        record = self._base(callback_context, model, started)
        usage = llm_response.usage_metadata
        prompt = (usage.prompt_token_count or 0) if usage else 0
        cached = (usage.cached_content_token_count or 0) if usage else 0
        output = (usage.candidates_token_count or 0) if usage else 0
        meta = llm_response.custom_metadata or {}
        record.update(
            input_tokens=prompt,
            input_tokens_cached=cached,
            input_tokens_uncached=prompt - cached,
            output_tokens=output,
            cost_usd=round(
                compute_cost(
                    pricing_key(model, self.mock_aliases),
                    cached,
                    prompt - cached,
                    output,
                    record["price_tier"],
                ),
                8,
            ),
            network_retries=meta.get("network_retries", 0),
            simulated=bool(meta.get("simulated", False)),
            error=llm_response.error_message,
        )
        self.writer.write(record)
        return None

    async def on_model_error_callback(
        self, *, callback_context: CallbackContext, llm_request: LlmRequest, error: Exception
    ) -> LlmResponse | None:
        started, model = self._pending.pop(
            self._key(callback_context), (time.perf_counter(), llm_request.model or "?")
        )
        record = self._base(callback_context, model, started)
        record.update(
            input_tokens=0,
            input_tokens_cached=0,
            input_tokens_uncached=0,
            output_tokens=0,
            cost_usd=0.0,
            network_retries=None,
            simulated=False,
            error=f"{type(error).__name__}: {str(error)[:300]}",
        )
        self.writer.write(record)
        log.warning("Erro do modelo no chamado %s: %s", record["ticket_id"], record["error"])
        return None
