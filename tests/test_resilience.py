import asyncio

import litellm
import pytest

from triage.llm import ResilientLiteLlm, is_retryable


class FakeStatusError(Exception):
    def __init__(self, status):
        super().__init__(f"status {status}")
        self.status_code = status


@pytest.mark.parametrize(
    "status,expected", [(429, True), (500, True), (503, True), (400, False), (401, False)]
)
def test_is_retryable_by_status(status, expected):
    assert is_retryable(FakeStatusError(status)) is expected


def test_timeout_is_retryable():
    assert is_retryable(TimeoutError())


def _model(**kw):
    return ResilientLiteLlm(model="deepseek/fake", base_delay_s=0.0, **kw)


async def test_retries_then_succeeds(monkeypatch):
    calls = {"n": 0}

    async def flaky(self, req):
        calls["n"] += 1
        if calls["n"] < 3:
            raise FakeStatusError(429)
        return [litellm_response()]

    monkeypatch.setattr(ResilientLiteLlm, "_collect", flaky)
    out = [r async for r in _model(max_retries=3).generate_content_async(None)]
    assert calls["n"] == 3
    assert out[0].custom_metadata["network_retries"] == 2


async def test_gives_up_after_max_retries(monkeypatch):
    async def always_fail(self, req):
        raise FakeStatusError(503)

    monkeypatch.setattr(ResilientLiteLlm, "_collect", always_fail)
    with pytest.raises(FakeStatusError):
        [r async for r in _model(max_retries=2).generate_content_async(None)]


async def test_non_retryable_fails_fast(monkeypatch):
    calls = {"n": 0}

    async def bad_request(self, req):
        calls["n"] += 1
        raise FakeStatusError(400)

    monkeypatch.setattr(ResilientLiteLlm, "_collect", bad_request)
    with pytest.raises(FakeStatusError):
        [r async for r in _model(max_retries=3).generate_content_async(None)]
    assert calls["n"] == 1


async def test_timeout_per_call(monkeypatch):
    async def slow(self, req):
        await asyncio.sleep(1)
        return []

    monkeypatch.setattr(ResilientLiteLlm, "_collect", slow)
    with pytest.raises(asyncio.TimeoutError):
        [r async for r in _model(max_retries=0, timeout_s=0.05).generate_content_async(None)]


def test_extra_fields_are_not_sent_to_litellm():
    model = _model(timeout_s=5, max_retries=1, response_format={"type": "json_object"})
    assert "timeout_s" not in model._additional_args
    assert model._additional_args["response_format"] == {"type": "json_object"}
    assert litellm is not None


def litellm_response():
    from google.adk.models.llm_response import LlmResponse

    return LlmResponse()
