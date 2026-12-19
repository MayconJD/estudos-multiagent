"""Contexto compartilhado por uma execução: modelos, plugins, concorrência e logs."""

from __future__ import annotations

import asyncio
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from google.adk.models.base_llm import BaseLlm
from google.adk.plugins.base_plugin import BasePlugin

from triage.config import Settings
from triage.cost import load_pricing
from triage.llm import build_model
from triage.plugins import PiiMaskingPlugin, TraceWriter, TracingPlugin
from triage.schemas import Ticket


@dataclass
class RunContext:
    architecture: str
    settings: Settings
    mock: bool
    gold: dict[str, Ticket]
    run_dir: Path | None
    seed: int = 0
    mock_latency: bool = True
    traces: TraceWriter = field(init=False)
    plugins: list[BasePlugin] = field(init=False)
    semaphore: asyncio.Semaphore = field(init=False)
    routing_log: list[dict[str, Any]] = field(default_factory=list)

    def __post_init__(self) -> None:
        self.traces = TraceWriter(self.run_dir / "traces.jsonl" if self.run_dir else None)
        aliases = load_pricing().get("mock_aliases", {})
        self.pii = PiiMaskingPlugin()
        self.plugins = [self.pii, TracingPlugin(self.traces, mock_aliases=aliases)]
        self.semaphore = asyncio.Semaphore(self.settings.max_concurrency)

    def model(self, size: str) -> BaseLlm:
        return build_model(
            size,
            self.settings,
            mock=self.mock,
            gold=self.gold,
            seed=self.seed,
            mock_latency=self.mock_latency,
        )

    def state_for(self, ticket: Ticket, role: str) -> dict[str, Any]:
        return {"ticket_id": ticket.id, "architecture": self.architecture, "role": role}

    def log_routing(self, record: dict[str, Any]) -> None:
        self.routing_log.append(record)
        if self.run_dir:
            with (self.run_dir / "routing.jsonl").open("a", encoding="utf-8") as f:
                f.write(json.dumps(record, ensure_ascii=False) + "\n")
