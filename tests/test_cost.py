from datetime import UTC, datetime

import pytest

from triage.cost import compute_cost, load_pricing, price_tier, pricing_key

PRICING = {
    "peak_hours_utc": [[1, 4], [6, 10]],
    "models": {
        "m": {
            "peak": {"input_cache_hit": 0.1, "input_cache_miss": 1.0, "output": 2.0},
            "off_peak": {"input_cache_hit": 0.05, "input_cache_miss": 0.5, "output": 1.0},
        }
    },
}


def test_compute_cost_per_million():
    # 1M de entrada sem cache + 1M com cache + 1M de saída no pico
    assert compute_cost("m", 1_000_000, 1_000_000, 1_000_000, "peak", PRICING) == pytest.approx(3.1)


def test_off_peak_is_half():
    peak = compute_cost("m", 1000, 5000, 300, "peak", PRICING)
    off = compute_cost("m", 1000, 5000, 300, "off_peak", PRICING)
    assert off == pytest.approx(peak / 2)


@pytest.mark.parametrize(
    "when,tier",
    [
        (datetime(2026, 12, 16, 2, 30, tzinfo=UTC), "peak"),  # quarta 02:30
        (datetime(2026, 12, 16, 4, 0, tzinfo=UTC), "off_peak"),  # fim exclusivo
        (datetime(2026, 12, 16, 9, 59, tzinfo=UTC), "peak"),
        (datetime(2026, 12, 16, 15, 0, tzinfo=UTC), "off_peak"),
        (datetime(2026, 12, 19, 7, 0, tzinfo=UTC), "off_peak"),  # sábado
    ],
)
def test_price_tier(when, tier):
    assert price_tier(when, PRICING) == tier


def test_unknown_model_raises():
    with pytest.raises(KeyError):
        compute_cost("inexistente", 1, 1, 1, "peak", PRICING)


def test_pricing_key_normalizes_provider_and_mock():
    assert pricing_key("deepseek/deepseek-flash") == "deepseek-flash"
    assert pricing_key("mock-large", {"mock-large": "deepseek-v4-pro"}) == "deepseek-v4-pro"


def test_real_pricing_file_has_configured_models():
    pricing = load_pricing()
    for alias in pricing["mock_aliases"].values():
        assert set(pricing["models"][alias]) == {"peak", "off_peak"}
