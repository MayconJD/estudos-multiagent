import pytest

from triage.pii import mask_pii


@pytest.mark.parametrize(
    "text,label",
    [
        ("meu email é carla.mendes@empresa-ficticia.com.br", "EMAIL"),
        ("CPF 123.456.789-09 caso precise", "CPF"),
        ("CPF 12345678909", "CPF"),
        ("me liga no (22) 99812-3344", "TELEFONE"),
        ("ramal externo 3555-0199", "TELEFONE"),
        ("+55 21 98877-6655", "TELEFONE"),
        ("meu pc é o 10.0.2.33", "IP"),
        ("usuario joao.pereira travado", "USUARIO"),
    ],
)
def test_masks_each_kind(text, label):
    masked, counts = mask_pii(text)
    assert f"[{label}]" in masked
    assert counts[label] == 1


def test_email_not_double_masked_as_user():
    masked, counts = mask_pii("enviar para ana.lima@empresa.com")
    assert masked == "enviar para [EMAIL]"
    assert "USUARIO" not in counts


def test_original_values_do_not_survive():
    text = "joao.silva (joao.silva@x.com, 123.456.789-00, (22) 99999-0000, 192.168.0.10)"
    masked, _ = mask_pii(text)
    for secret in ["joao.silva", "123.456.789-00", "99999-0000", "192.168.0.10"]:
        assert secret not in masked


@pytest.mark.parametrize(
    "text", ["abrir relatorio.pdf", "instalar setup.exe", "acesse portal.com", "ordem 45512", "erro 500"]
)
def test_no_false_positives_on_common_text(text):
    masked, counts = mask_pii(text)
    assert masked == text
    assert counts == {}
