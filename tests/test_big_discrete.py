"""
Big discrete questions and the never-miss safety net (architect, 6 Dec).
46914 (301 outcomes, 302 CDF points) was missed on 4 Dec: a narrow forecast's
flat tails broke the library's 5e-05 step check. Fake questions only, 0 calls.
"""
from __future__ import annotations

import asyncio
import json
import logging

import numpy as np
import pytest
from forecasting_tools import BinaryQuestion, MultipleChoiceQuestion, NumericQuestion, Percentile

import distributions
import main
from distributions import (
    CDF_STEP_TARGET,
    STEP8_PERCENTILES,
    UNIFORM_WEIGHT,
    combine_numeric,
    floor_cdf_steps,
    pchip_distribution,
    step_floor_weight,
)
from forecast_safety import MIN_CDF_STEP, distribution_problems
from replay import BIG_DISCRETE_FIXTURE, big_discrete_question, recorded_reply
from tests.test_distributions import _bot, options


def big() -> NumericQuestion:
    return big_discrete_question()


def narrow() -> list[Percentile]:
    # A tight forecast near 3.0 pp on the 1.75-4.75 range (like the 4 Dec answers).
    values = (2.85, 2.90, 2.95, 3.02, 3.08, 3.15, 3.22, 3.27, 3.32)
    return [Percentile(percentile=h, value=v) for h, v in zip(STEP8_PERCENTILES, values)]


def steps_of(distribution) -> np.ndarray:  # type: ignore[no-untyped-def]
    return np.diff([p.percentile for p in distribution.declared_percentiles])


def test_fixture_is_the_301_outcome_question():
    shape = json.loads(BIG_DISCRETE_FIXTURE.read_text())
    q = big()
    assert shape["id_of_post"] == 46914 and q.cdf_size == 302 and q.question_type == "discrete"
    assert q.open_lower_bound and q.open_upper_bound


def test_narrow_301_outcome_forecast_builds_and_passes_the_platform_rules():
    q = big()
    distribution = pchip_distribution(narrow(), q)
    assert len(distribution.declared_percentiles) == 302
    assert steps_of(distribution).min() >= MIN_CDF_STEP
    assert distribution_problems(distribution, q) == []


def test_without_the_floor_the_narrow_forecast_breaks_the_library_check(monkeypatch):
    # The 4 Dec failure, reproduced: the step floor is what makes it pass.
    monkeypatch.setattr(distributions, "floor_cdf_steps", lambda cdf, question: cdf)
    with pytest.raises(ValueError, match="too close"):
        pchip_distribution(narrow(), big())


def test_the_floor_is_the_smallest_mix_that_passes():
    q = big()
    template = distributions._template(q)
    raw = template._standardize_cdf(np.clip(distributions.pchip_cdf(narrow(), q), 0.0, 1.0))
    weight = step_floor_weight(raw, q)
    assert 0 < weight < 0.02
    floored = np.asarray(floor_cdf_steps(raw, q))
    assert np.diff(floored).min() == pytest.approx(CDF_STEP_TARGET, rel=1e-6)
    # Bound values kept exactly (open bounds: 0.001 / 0.999).
    assert floored[0] == pytest.approx(raw[0]) and floored[-1] == pytest.approx(raw[-1])
    # A little less mix would leave a step under the target.
    ramp = np.linspace(raw[0], raw[-1], len(raw))
    less = (1 - weight * 0.99) * np.asarray(raw) + weight * 0.99 * ramp
    assert np.diff(less).min() < CDF_STEP_TARGET


def test_combined_narrow_forecasts_pass_too():
    q = big()
    final = asyncio.run(_bot()._aggregate_predictions([pchip_distribution(narrow(), q)] * 2, q))
    assert distribution_problems(final, q) == []


def test_201_points_or_fewer_untouched():
    q = NumericQuestion(
        question_text="How many?", id_of_post=1, unit_of_measure="u", lower_bound=0.0, upper_bound=1000.0,
        open_lower_bound=False, open_upper_bound=False, zero_point=None, cdf_size=201,
    )
    flat = [0.0] * 100 + list(np.linspace(0.0, 1.0, 101))
    assert step_floor_weight(flat, q) == 0.0
    assert floor_cdf_steps(flat, q) is flat
    small = big().model_copy(update={"cdf_size": 40})
    short = flat[:40]
    assert floor_cdf_steps(short, small) is short


def test_replay_reply_is_narrow_for_big_discrete_only():
    lines = [line for line in recorded_reply(big()).splitlines() if line.startswith("Percentile")]
    values = [float(line.split(": ")[1]) for line in lines]
    assert max(values) - min(values) < 0.1 * (4.75 - 1.75)


# ---------------------------------------------------------------- safety net


def _fallback_lines(caplog) -> list[str]:  # type: ignore[no-untyped-def]
    return [r.getMessage() for r in caplog.records if "validation fallback" in r.getMessage()]


def test_binary_fallback_mixes_toward_half(monkeypatch, caplog):
    def broken(forecasts):  # type: ignore[no-untyped-def]
        raise ValueError("deliberate")

    monkeypatch.setattr(main, "adjust_binary", broken)
    bot = _bot()
    q = BinaryQuestion(question_text="Will it?", id_of_post=7)
    with caplog.at_level(logging.INFO):
        result = asyncio.run(bot._aggregate_predictions([0.2, 0.2, 0.2], q))
    assert result == pytest.approx(0.95 * 0.2 + 0.05 * 0.5)
    assert _fallback_lines(caplog) == ["Question 7: validation fallback"]
    assert bot._record_for(q)["validation_fallback"] == [0.05]


def test_multiple_choice_fallback_mixes_toward_equal(monkeypatch, caplog):
    def broken(predictions):  # type: ignore[no-untyped-def]
        raise ValueError("deliberate")

    monkeypatch.setattr(main, "median_multiple_choice", broken)
    q = MultipleChoiceQuestion(question_text="Which?", id_of_post=8, options=["O0", "O1"])
    with caplog.at_level(logging.INFO):
        result = asyncio.run(_bot()._aggregate_predictions([options(0.8, 0.2)] * 3, q))
    assert [o.probability for o in result.predicted_options] == pytest.approx([0.95 * 0.8 + 0.025, 0.95 * 0.2 + 0.025])
    assert _fallback_lines(caplog) == ["Question 8: validation fallback"]


def test_numeric_combine_fallback_widens_then_widens_more(monkeypatch, caplog):
    real = combine_numeric
    tried = []

    def picky(distributions_, question, weight=UNIFORM_WEIGHT):  # type: ignore[no-untyped-def]
        tried.append(weight)
        if weight < 0.2:
            raise ValueError("deliberate")
        return real(distributions_, question, weight)

    monkeypatch.setattr(main, "combine_numeric", picky)
    q = big()
    bot = _bot()
    with caplog.at_level(logging.INFO):
        final = asyncio.run(bot._aggregate_predictions([pchip_distribution(narrow(), q)] * 2, q))
    assert tried == pytest.approx([0.05, 0.05 + 0.05 * 0.95, 0.05 + 0.20 * 0.95])
    assert distribution_problems(final, q) == []
    assert bot._record_for(q)["validation_fallback"] == [0.20]
    assert _fallback_lines(caplog) == ["Question 46914: validation fallback"]


def test_numeric_model_answer_fallback(monkeypatch, caplog):
    real = pchip_distribution

    def picky(percentiles, question, widen=0.0):  # type: ignore[no-untyped-def]
        if widen == 0.0:
            raise ValueError("deliberate")
        return real(percentiles, question, widen)

    monkeypatch.setattr(main, "pchip_distribution", picky)
    q = big()
    reply = "\n".join(f"Percentile {h * 100:g}: {p.value}" for h, p in zip(STEP8_PERCENTILES, narrow()))
    with caplog.at_level(logging.INFO):
        distribution = asyncio.run(_bot()._parse_numeric_safely(q, reply, ""))
    assert distribution_problems(distribution, q) == []
    assert _fallback_lines(caplog) == ["Question 46914: validation fallback"]


def test_every_widened_build_failing_raises_the_first_error():
    bot = _bot()
    q = BinaryQuestion(question_text="Will it?", id_of_post=9)

    def build():  # type: ignore[no-untyped-def]
        raise KeyError("first")

    def widen(weight):  # type: ignore[no-untyped-def]
        raise ValueError("later")

    with pytest.raises(KeyError):
        bot._with_validation_fallback(q, build, widen)
    assert "validation_fallback" not in bot._record_for(q)


def test_claude_only_combine_error_still_falls_back_to_all_first(monkeypatch):
    # claude_first: the safety net is for the last combine only; a Claude-only
    # combine failing in any way (here a ValueError) combines every forecast.
    from tests.test_aggregation_mode import AGENT, FLASH, OPUS, _binary, _run
    from tests.test_aggregation_mode import _bot as mode_bot

    real = main.adjust_binary
    calls = []

    def fails_first(values):  # type: ignore[no-untyped-def]
        calls.append(list(values))
        if len(calls) == 1:
            raise ValueError("deliberate")
        return real(values)

    monkeypatch.setattr(main, "adjust_binary", fails_first)
    result, record = _run(mode_bot("claude_first"), _binary(), [(AGENT, 0.7), (FLASH, 0.1), (OPUS, 0.6)])
    assert calls == [[0.7, 0.6], [0.7, 0.1, 0.6]]
    assert result == pytest.approx(real([0.7, 0.1, 0.6]))
    assert record["aggregation"]["used"] == "all (Claude-only combine failed)"
    assert "validation_fallback" not in record
