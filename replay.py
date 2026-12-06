"""
Replay mode for Test Bot (the Tier B merge gate): the real pipeline end to end
on the bot-testing-area (fetch, read answers, combine, platform checks,
submit), with 0 model calls and 0 AskNews calls.

- Every model call returns a recorded reply, built from the question's own
  shape in exactly the format the prompts ask for (fixtures, not real
  reasoning, since the repo is public).
- The numeric reply lists its percentiles in REVERSE order (a real model
  mistake), so the "put reversed percentiles right" fix is exercised: break
  that fix and replay goes red.
- Research is frozen: a fixed text, no searches.
- A question with more than 201 CDF points (a big discrete question, like
  46914, missed on 4 Dec) gets a NARROW reply, so its flat tails test the
  CDF step floor (distributions.floor_cdf_steps). The replay lineup also
  forecasts that 301-outcome question from tests/fixtures (dry run, never
  submitted): see BIG_DISCRETE_FIXTURE.
"""
from __future__ import annotations

import contextvars
import json
from pathlib import Path
from typing import Any

import litellm
from forecasting_tools import (
    BinaryQuestion,
    DateQuestion,
    GeneralLlm,
    MultipleChoiceQuestion,
    NumericQuestion,
)
from forecasting_tools.ai_models.ai_utils.response_types import TextTokenCostResponse

from llm_throttle import ThrottledLlm

REPLAY_MODEL = "replay/recorded"
REPLAY_RESEARCH = "Replay research (frozen): no searches were made."
STEP8_HEIGHTS = ("2.5", "5", "10", "25", "50", "75", "90", "95", "97.5")
_POSITIONS = (0.05, 0.08, 0.12, 0.25, 0.40, 0.55, 0.70, 0.78, 0.85)
# Big discrete questions: a tight forecast near the middle (46914: 2.95-3.19 pp of 1.75-4.75).
_NARROW_POSITIONS = (0.400, 0.410, 0.418, 0.426, 0.433, 0.440, 0.448, 0.456, 0.480)
BIG_DISCRETE_CDF_SIZE = 201
BIG_DISCRETE_FIXTURE = Path(__file__).parent / "tests" / "fixtures" / "big_discrete_46914.json"

# The question being forecast in the current asyncio task (set by main.py).
current_question: contextvars.ContextVar[Any] = contextvars.ContextVar("replay_question", default=None)


def recorded_reply(question: Any) -> str:
    """A reply in the prompt's own answer format for this question."""
    if isinstance(question, BinaryQuestion):
        return "Replayed reasoning.\nProbability: 37%"
    if isinstance(question, MultipleChoiceQuestion):
        options = list(question.options)
        first = 40 if len(options) > 1 else 100
        rest = (100 - first) / max(len(options) - 1, 1)
        lines = [f"{options[0]}: {first}%"] + [f"{o}: {rest:.4f}%" for o in options[1:]]
        return "Replayed reasoning.\n" + "\n".join(lines)
    if isinstance(question, NumericQuestion) and not isinstance(question, DateQuestion):
        lower = question.nominal_lower_bound if question.nominal_lower_bound is not None else question.lower_bound
        upper = question.nominal_upper_bound if question.nominal_upper_bound is not None else question.upper_bound
        positions = _NARROW_POSITIONS if (question.cdf_size or 0) > BIG_DISCRETE_CDF_SIZE else _POSITIONS
        values = [lower + (upper - lower) * p for p in positions]
        if question.zero_point is not None and lower > question.zero_point:
            values = [lower * (upper / lower) ** p for p in positions]
        pairs = list(zip(STEP8_HEIGHTS, values))
        if question.question_type == "numeric":
            # Reversed on purpose: highest value first.
            pairs = list(zip(STEP8_HEIGHTS, reversed(values)))
        return "Replayed reasoning.\n" + "\n".join(f"Percentile {h}: {v:.6f}" for h, v in pairs)
    raise ValueError(f"No recorded reply for {type(question).__name__}")


def big_discrete_question() -> Any:
    """The 301-outcome discrete question 46914 (4 Dec), from its saved shape."""
    from real_regression import build_question

    return build_question(json.loads(BIG_DISCRETE_FIXTURE.read_text()))


class ReplayLlm(GeneralLlm):
    """Answers from recorded replies; never calls a model."""

    calls = 0  # recorded replies served in this run

    def __init__(self) -> None:
        super().__init__(model=REPLAY_MODEL, temperature=None)

    async def invoke(self, prompt: Any, system_prompt: str | None = None) -> str:
        question = current_question.get()
        if question is None:
            raise RuntimeError("replay: no current question")
        ReplayLlm.calls += 1
        return recorded_reply(question)


# ---------------------------------------------------------------- credits rehearsal


class _RecordedAnswer(GeneralLlm):
    """The model call at the bottom of a ThrottledLlm: a recorded reply, or a
    deliberate outage for the model named in `failing_model`."""

    failing_model: str | None = None  # e.g. "openrouter/anthropic/claude-opus-5.5"
    timeout_all = False  # credits 4d "runaway" rehearsal: every model times out
    unknown_cost = False  # credits 4d "unknown-cost" rehearsal: paid replies come back with no cost
    binary_percent: dict[str, float] = {}  # real model -> its recorded binary answer

    async def _mockable_direct_call_to_model(self, prompt: Any) -> TextTokenCostResponse:
        real_model = self.model.removeprefix("replay/")
        if _RecordedAnswer.timeout_all:
            raise litellm.Timeout(message="replay: deliberate timeout", model=self.model, llm_provider="replay")
        if real_model == _RecordedAnswer.failing_model:
            raise litellm.ServiceUnavailableError(
                message="replay: deliberate outage", llm_provider="replay", model=self.model
            )
        question = current_question.get()
        if question is None:
            raise RuntimeError("replay: no current question")
        ReplayLlm.calls += 1
        text = recorded_reply(question)
        percent = _RecordedAnswer.binary_percent.get(real_model)
        if isinstance(question, BinaryQuestion) and percent is not None:
            text = f"Replayed reasoning.\nProbability: {percent:g}%"
        return TextTokenCostResponse(
            data=text, prompt_tokens_used=0, completion_tokens_used=0,
            total_tokens_used=0, model=self.model, cost=_recorded_cost(real_model),
        )


def _recorded_cost(real_model: str) -> float:
    """A paid slot's recorded cost (half the spend estimate: real costs come in
    under it); 0 for free models, or when the rehearsal says cost unknown."""
    if _RecordedAnswer.unknown_cost:
        return 0.0
    if real_model.startswith("anthropic/"):
        from frontier import claude_reserve

        return 0.5 * claude_reserve(real_model)  # half the worst case
    if not real_model.startswith("openrouter/"):
        return 0.0
    from spend import estimate_cost

    return 0.5 * estimate_cost(real_model)


class ReplayChainLlm(ThrottledLlm, _RecordedAnswer):
    """A credits-lineup slot in replay: the real ThrottledLlm backup logic, with
    the model call swapped for a recorded reply (model name 'replay/<real>')."""
