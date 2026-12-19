"""Mascaramento de dados pessoais antes de qualquer envio ao modelo."""

from __future__ import annotations

import re

# A ordem importa: e-mail antes de nome.sobrenome (o usuário do e-mail tem o mesmo formato)
# e CPF antes de telefone (ambos são sequências de dígitos).
_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("EMAIL", re.compile(r"\b[\w.+-]+@[\w-]+(?:\.[\w-]+)+\b")),
    ("CPF", re.compile(r"\b\d{3}\.?\d{3}\.?\d{3}-?\d{2}\b")),
    ("IP", re.compile(r"\b(?:(?:25[0-5]|2[0-4]\d|1?\d?\d)\.){3}(?:25[0-5]|2[0-4]\d|1?\d?\d)\b")),
    (
        "TELEFONE",
        re.compile(r"(?:\+55\s?)?(?:\(?\b\d{2}\)?\s?)?\b9?\d{4}[-\s]?\d{4}\b"),
    ),
    # nome.sobrenome em minúsculas (login de rede); exige letras dos dois lados do ponto
    ("USUARIO", re.compile(r"\b[a-zà-ú]{2,}\.[a-zà-ú]{2,}\b")),
]

# Palavras com ponto que não são logins (extensões, domínios comuns sem @ etc.)
_USER_ALLOWLIST = re.compile(r"\.(exe|pdf|docx?|xlsx?|pptx?|zip|com|br|net|org|txt|csv|msi|dll)$")


def mask_pii(text: str) -> tuple[str, dict[str, int]]:
    """Substitui dados pessoais por marcadores como [EMAIL]. Retorna texto e contagem."""
    counts: dict[str, int] = {}
    for label, pattern in _PATTERNS:

        def _replace(match: re.Match[str], label: str = label) -> str:
            value = match.group(0)
            if label == "USUARIO" and _USER_ALLOWLIST.search(value):
                return value
            counts[label] = counts.get(label, 0) + 1
            return f"[{label}]"

        text = pattern.sub(_replace, text)
    return text, counts
