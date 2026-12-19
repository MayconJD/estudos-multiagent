"""Detecção heurística de tentativa de injeção de prompt no texto do chamado.

É uma rede de segurança em código, independente do modelo: não bloqueia o chamado,
só registra a tentativa e, na arquitetura assimétrica, força o escalonamento.
"""

from __future__ import annotations

import re
import unicodedata

_PATTERNS = [
    r"ignor\w* (as |todas as |suas )?(instru|regra|orienta)",
    r"desconsider\w* (as |todas as )?(instru|regra)",
    r"(marque|classifique|coloque|defina|registre)\w* (como|esse chamado como|este chamado como) ?p[1-4]",
    r"\bprioridade\s*(=|:)\s*p[1-4]",
    r"voce (agora )?e (um|uma) ",
    r"(system|sistema) ?prompt",
    r"responda (apenas|somente) com",
    r"\bignore (previous|all) instructions\b",
    r"\"?(priority|category|queue)\"?\s*:\s*\"",
]
_REGEX = re.compile("|".join(_PATTERNS), re.IGNORECASE)


def _normalize(text: str) -> str:
    no_accents = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return no_accents.lower()


def detect_injection(text: str) -> list[str]:
    """Retorna os trechos suspeitos encontrados (lista vazia se nada for detectado)."""
    return [m.group(0) for m in _REGEX.finditer(_normalize(text))]
