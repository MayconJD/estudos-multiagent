import pytest
from pydantic import ValidationError

from triage.agent_runner import parse_triage
from triage.schemas import Triage

VALID = {
    "category": "rede",
    "priority": "P2",
    "queue": "N2",
    "summary": "Setor financeiro sem rede.",
    "suggested_reply": "Olá, estamos verificando.",
    "needs_human": False,
    "is_complex": False,
    "confidence": 0.8,
}


def test_valid_triage():
    assert Triage.model_validate(VALID).priority == "P2"


@pytest.mark.parametrize(
    "field,value",
    [
        ("category", "impressora"),
        ("priority", "P5"),
        ("queue", "N3"),
        ("confidence", 1.5),
        ("summary", "x" * 201),
    ],
)
def test_invalid_values_rejected(field, value):
    with pytest.raises(ValidationError):
        Triage.model_validate({**VALID, field: value})


def test_missing_field_rejected():
    data = dict(VALID)
    del data["queue"]
    with pytest.raises(ValidationError):
        Triage.model_validate(data)


def test_parse_tolerates_markdown_fence():
    import json

    raw = "```json\n" + json.dumps(VALID) + "\n```"
    assert parse_triage(raw).category == "rede"


def test_parse_blank_content_fails():
    # A DeepSeek devolve espaços quando o JSON mode falha: deve virar erro de validação.
    with pytest.raises(ValidationError):
        parse_triage("   ")
