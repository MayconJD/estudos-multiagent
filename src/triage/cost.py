"""Cálculo de custo a partir de config/pricing.yaml, com tarifa por horário."""

from __future__ import annotations

from datetime import UTC, datetime
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

from triage.config import ROOT

PRICING_PATH = ROOT / "config" / "pricing.yaml"


@lru_cache
def load_pricing(path: Path = PRICING_PATH) -> dict[str, Any]:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def price_tier(when: datetime, pricing: dict[str, Any] | None = None) -> str:
    """Retorna 'peak' ou 'off_peak' para um instante (convertido para UTC)."""
    pricing = pricing or load_pricing()
    utc = when.astimezone(UTC)
    if utc.weekday() >= 5:  # sábado e domingo são sempre off-peak
        return "off_peak"
    for start, end in pricing["peak_hours_utc"]:
        if start <= utc.hour < end:
            return "peak"
    return "off_peak"


def pricing_key(model: str, mock_aliases: dict[str, str] | None = None) -> str:
    """Normaliza o nome do modelo: 'deepseek/deepseek-flash' -> 'deepseek-flash'.

    Modelos mock usam o preço do modelo real que simulam, para que custos simulados
    tenham ordem de grandeza realista (mas são marcados como simulados nos traces).
    """
    name = model.split("/", 1)[-1]
    if mock_aliases and name in mock_aliases:
        name = mock_aliases[name].split("/", 1)[-1]
    return name


def compute_cost(
    model: str,
    cached_input_tokens: int,
    uncached_input_tokens: int,
    output_tokens: int,
    tier: str,
    pricing: dict[str, Any] | None = None,
) -> float:
    """Custo em US$ de uma chamada. Modelo sem preço cadastrado gera erro explícito."""
    pricing = pricing or load_pricing()
    try:
        p = pricing["models"][model][tier]
    except KeyError as exc:
        raise KeyError(f"Sem preço para o modelo '{model}' na tarifa '{tier}'") from exc
    return (
        cached_input_tokens * p["input_cache_hit"]
        + uncached_input_tokens * p["input_cache_miss"]
        + output_tokens * p["output"]
    ) / 1_000_000
