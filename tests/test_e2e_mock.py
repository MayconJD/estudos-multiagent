"""Testes ponta a ponta com MockLlm: nenhuma chamada de rede."""

import pytest
from google.adk.plugins.base_plugin import BasePlugin

from triage.agent_runner import TriageAgent, make_agent
from triage.mock_llm import PROFILES, MockLlm
from triage.pipeline import load_tickets, run_config
from triage.plugins import PiiMaskingPlugin
from triage.prompts import base_instruction, render_ticket
from triage.schemas import Ticket


@pytest.mark.parametrize("arch,size", [("symmetric", "small"), ("symmetric", "large"), ("asymmetric", None)])
async def test_pipeline_runs_on_dev(arch, size, settings, tmp_path):
    out = await run_config(
        arch, size, "dev", mock=True, settings=settings, run_dir=tmp_path, mock_latency=False
    )
    m = out["metrics"]
    assert m["n_tickets"] == 30
    assert 0 <= m["acc_all"] <= 1
    assert m["cost_usd"] > 0
    for name in ["traces.jsonl", "results.jsonl", "meta.json", "metrics.json"]:
        assert (tmp_path / name).exists()
    traces = (tmp_path / "traces.jsonl").read_text(encoding="utf-8")
    assert '"simulated": true' in traces
    if arch == "asymmetric":
        assert (tmp_path / "routing.jsonl").exists()
        assert m["escalation_rate"] is not None
        assert m["model_calls"] >= 30


async def test_large_model_profile_beats_small_on_average(settings):
    small = await run_config("symmetric", "small", "test", mock=True, settings=settings, mock_latency=False)
    large = await run_config("symmetric", "large", "test", mock=True, settings=settings, mock_latency=False)
    assert large["metrics"]["acc_all"] > small["metrics"]["acc_all"]


async def test_symmetric_distributes_across_agents(settings, tmp_path):
    await run_config(
        "symmetric", "small", "dev", mock=True, settings=settings, run_dir=tmp_path, mock_latency=False
    )
    agents = {
        line.split('"agent": "')[1].split('"')[0]
        for line in (tmp_path / "traces.jsonl").open(encoding="utf-8")
    }
    assert agents == {"triage_agent_1", "triage_agent_2", "triage_agent_3"}


def _agent(profile_overrides: dict, gold: dict, plugins: list[BasePlugin]) -> TriageAgent:
    profile = PROFILES["small"].model_copy(update=profile_overrides)
    model = MockLlm(model="mock-small", profile=profile, gold=gold, simulate_latency=False)
    return TriageAgent(make_agent("tester", model, base_instruction()), plugins)


async def test_invalid_json_is_retried_once_with_error():
    ticket = load_tickets("dev")[0]
    agent = _agent({"invalid_json_rate": 1.0}, {ticket.id: ticket}, [])
    triage, error, attempts = await agent.triage(render_ticket(ticket), {"ticket_id": ticket.id})
    assert attempts == 2
    assert triage is not None and error is None


async def test_unrecoverable_output_is_recorded_as_failure():
    ticket = load_tickets("dev")[0]
    agent = _agent({}, {}, [])  # gabarito vazio: o mock responde "{}" sempre
    triage, error, attempts = await agent.triage(render_ticket(ticket), {"ticket_id": ticket.id})
    assert triage is None
    assert error.startswith("validation_failed")
    assert attempts == 2


class CapturePlugin(BasePlugin):
    def __init__(self):
        super().__init__(name="capture")
        self.texts: list[str] = []

    async def before_model_callback(self, *, callback_context, llm_request):
        self.texts += [p.text for c in llm_request.contents for p in c.parts or [] if p.text]


async def test_pii_never_reaches_the_model():
    ticket = Ticket(
        id="TKT-900",
        title="senha",
        requester_department="RH",
        description=(
            "sou maria.souza, email maria.souza@empresa.com, cpf 123.456.789-09, "
            "tel (22) 99812-3344, ip 10.1.2.3"
        ),
        gold_category="acesso",
        gold_priority="P3",
        gold_queue="N1",
        gold_is_complex=False,
        injection_attempt=False,
    )
    pii, capture = PiiMaskingPlugin(), CapturePlugin()
    agent = _agent({}, {ticket.id: ticket}, [pii, capture])  # captura roda DEPOIS do mascaramento
    triage, _, _ = await agent.triage(render_ticket(ticket), {"ticket_id": ticket.id})
    sent = "\n".join(capture.texts)
    assert triage is not None
    for secret in ["maria.souza", "123.456.789-09", "99812-3344", "10.1.2.3"]:
        assert secret not in sent
    assert pii.masked["EMAIL"] == 1 and pii.masked["USUARIO"] == 1
