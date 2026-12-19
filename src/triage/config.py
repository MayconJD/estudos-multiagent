"""Configuração lida do ambiente. A chave da API nunca é exposta em repr/logs."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / ".env")


@dataclass(frozen=True)
class Settings:
    model_small: str
    model_large: str
    api_key: str = field(repr=False)
    confidence_threshold: float = 0.7
    max_concurrency: int = 4
    request_timeout_s: float = 60.0
    max_retries: int = 3
    n_symmetric_agents: int = 3

    def model_for(self, size: str) -> str:
        return self.model_small if size == "small" else self.model_large


def get_settings() -> Settings:
    """Lê as variáveis de ambiente. Sem modelos definidos, usa nomes do modo mock."""
    return Settings(
        model_small=os.getenv("MODEL_SMALL", "") or "mock-small",
        model_large=os.getenv("MODEL_LARGE", "") or "mock-large",
        api_key=os.getenv("DEEPSEEK_API_KEY", ""),
        confidence_threshold=float(os.getenv("ESCALATION_CONFIDENCE_THRESHOLD", "0.7")),
        max_concurrency=int(os.getenv("MAX_CONCURRENCY", "4")),
        request_timeout_s=float(os.getenv("REQUEST_TIMEOUT_S", "60")),
        max_retries=int(os.getenv("MAX_RETRIES", "3")),
        n_symmetric_agents=int(os.getenv("N_SYMMETRIC_AGENTS", "3")),
    )
