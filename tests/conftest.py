import pytest

from triage.config import Settings


@pytest.fixture
def settings() -> Settings:
    return Settings(
        model_small="mock-small",
        model_large="mock-large",
        api_key="",
        confidence_threshold=0.7,
        max_concurrency=8,
        n_symmetric_agents=3,
    )
