"""Execução de um agente ADK sobre um chamado, com validação e uma nova tentativa."""

from __future__ import annotations

import re
import uuid

from google.adk.agents import LlmAgent
from google.adk.apps import App
from google.adk.models.base_llm import BaseLlm
from google.adk.plugins.base_plugin import BasePlugin
from google.adk.runners import InMemoryRunner
from google.genai import types
from pydantic import ValidationError

from triage.prompts import RETRY_MESSAGE
from triage.schemas import Triage

APP_NAME = "triage"
USER_ID = "pipeline"


def make_agent(name: str, model: BaseLlm, instruction: str) -> LlmAgent:
    """Agente de triagem. A instrução é passada como função para o ADK não tentar
    interpolar as chaves do exemplo de JSON como variáveis de estado."""
    return LlmAgent(
        name=name,
        model=model,
        instruction=lambda _ctx: instruction,
        generate_content_config=types.GenerateContentConfig(temperature=0.0),
    )


class TriageAgent:
    """Um LlmAgent com seu runner. Cada chamado roda numa sessão nova e isolada."""

    def __init__(self, agent: LlmAgent, plugins: list[BasePlugin]) -> None:
        self.agent = agent
        self.runner = InMemoryRunner(app=App(name=APP_NAME, root_agent=agent, plugins=plugins))

    @property
    def name(self) -> str:
        return self.agent.name

    @property
    def model_name(self) -> str:
        model = self.agent.model
        return model if isinstance(model, str) else model.model

    async def _ask(self, session_id: str, text: str, state_delta: dict | None = None) -> str:
        message = types.Content(role="user", parts=[types.Part(text=text)])
        answer = ""
        async for event in self.runner.run_async(
            user_id=USER_ID, session_id=session_id, new_message=message, state_delta=state_delta
        ):
            if event.author == self.agent.name and event.content and event.content.parts:
                answer = "".join(p.text or "" for p in event.content.parts)
        return answer

    async def triage(self, message: str, state: dict) -> tuple[Triage | None, str | None, int]:
        """Retorna (triagem, erro, tentativas). Erros de modelo e de validação viram falha
        registrada, nunca exceção silenciosa."""
        session = await self.runner.session_service.create_session(
            app_name=APP_NAME,
            user_id=USER_ID,
            session_id=uuid.uuid4().hex,
            state={**state, "attempt": 1},
        )
        try:
            raw = await self._ask(session.id, message)
            try:
                return parse_triage(raw), None, 1
            except ValidationError as exc:
                retry = RETRY_MESSAGE.format(error=_short_errors(exc))
                raw = await self._ask(session.id, retry, state_delta={"attempt": 2})
                try:
                    return parse_triage(raw), None, 2
                except ValidationError as exc2:
                    return None, f"validation_failed: {_short_errors(exc2)}", 2
        except Exception as exc:
            return None, f"model_error: {type(exc).__name__}: {str(exc)[:200]}", 1


_FENCE = re.compile(r"^```(?:json)?\s*|\s*```$", re.MULTILINE)


def parse_triage(raw: str) -> Triage:
    """Extrai o objeto JSON da resposta (tolerando cercas de markdown) e valida."""
    text = _FENCE.sub("", raw.strip())
    start, end = text.find("{"), text.rfind("}")
    candidate = text[start : end + 1] if start != -1 and end > start else text
    return Triage.model_validate_json(candidate or "{}")


def _short_errors(exc: ValidationError) -> str:
    return "; ".join(f"{'.'.join(str(p) for p in e['loc']) or 'json'}: {e['msg']}" for e in exc.errors()[:8])
