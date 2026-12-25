"""
All model choices for FallBot2026, in one place.

Three lineups:
- "free": OpenRouter ':free' models, for the bot-testing-area only
  (OPENROUTER_API_KEY is a $0 key until Metaculus sends the credit key).
- "gemini-free" (active now, PLAN.md "Plan B"): Gemini 3.6 Flash on the free
  Google AI Studio key (GEMINI_API_KEY, no billing), paced to stay inside the
  free rate limits. Allowed on real questions once BOT_ENABLED is true.
- "credits" (prepared, OFF until the architect says so): the full PLAN.md
  section 3 lineup for the Metaculus credit key, with spending tiers
  (ensemble.py, CreditsPlanner).

To switch lineups, change ACTIVE_LINEUP.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Callable, Literal
from zoneinfo import ZoneInfo

from forecasting_tools import GeneralLlm

import ensemble
from gemini_budget import QuotaLedger, current_question_key, make_store
from spend import FINISHED_PATH, QUESTION_CAP_FACTOR, SPEND_PATH, FinishedForecasts, SpendGuard
from llm_throttle import RequestPacer, ThrottledLlm
from replay import REPLAY_MODEL, ReplayChainLlm, ReplayLlm, _RecordedAnswer

_PACIFIC = ZoneInfo("America/Los_Angeles")  # the Google quota day

ACTIVE_LINEUP: Literal["free", "gemini-free", "credits", "replay", "replay-credits", "replay-gemini"] = "gemini-free"

# PLAN.md Step 7 (research.py): planner -> AskNews (at most 3 calls per
# question, ASKNEWS_API_KEY) or free news -> dossier -> gap-fill. The planner
# and dossier writer are the lineup's parser model.
RESEARCHER = "planned-research"

# How OpenRouter is asked for high reasoning effort (see NOTES.md).
HIGH_REASONING = {"reasoning": {"effort": "high"}}

# Free test model. Picked because it is a large free model on OpenRouter
# that supports structured output. Nemotron 3 Super's ":free" variant was
# removed from OpenRouter (404, 28 Oct); Ultra is the same family, still free.
FREE_MODEL = "openrouter/nvidia/nemotron-3-ultra-550b-a55b:free"

# PLAN.md Step 9 (markets.py): "log-only" = find and judge matching Polymarket
# / Kalshi / Manifold markets for binary questions and SAVE them (question JSON
# log), without blending them into forecasts. "off" = skip. OFF since 28 Sep
# (architect): 0 of 20 candidates matched, and it saves Flash-Lite quota. The
# code stays; the manual "Market matches" workflow still works.
MARKET_MODE: Literal["off", "log-only"] = "off"

# Google AI Studio directly (LiteLLM "gemini/" prefix, reads GEMINI_API_KEY).
# Free tier (AI Studio rate-limit page, 28 Sep 2026), per model, per project:
# Flash 5 requests/minute and 20/day; Flash-Lite 15/minute and 500/day. The
# day resets at midnight Pacific.
# Forecasting pool: each question gets forecasts from different versions.
GEMINI_FORECAST_MODELS = (
    "gemini/gemini-3.6-flash",
    "gemini/gemini-3.7-flash",
    "gemini/gemini-3.8-flash",
    "gemini/gemini-3.5-flash",
)
# Parser only, never a forecaster. The architect asked for Gemini 2.5 Flash /
# Flash-Lite, but Google closed both to new projects ("no longer available to
# new users", 27 Sep 2026), so the lighter 3.x Flash-Lite models parse instead.
# Step 7 also runs the research planner and dossier writer on these (2 calls
# per question), so a third model adds capacity; if it shares a quota with
# another, Google's 429 simply marks it used up.
GEMINI_PARSER_MODELS = (
    "gemini/gemini-3.5-flash-lite",
    "gemini/gemini-3.1-flash-lite",
    "gemini/gemini-3.1-flash-lite-preview",
)
# Build 1b (architect's pick, 28 Sep): a free OpenRouter model that forecasts
# every live question as a SHADOW only (never submitted; question log and
# scoreboard), to judge it as a backup for when Gemini is overloaded.
SHADOW_FORECAST_MODEL = "openrouter/nvidia/nemotron-3-ultra-550b-a55b:free"
assert SHADOW_FORECAST_MODEL.endswith(":free")
# Build 3 (architect, 29 Sep): the same model is also a live BACKUP
# forecaster when no Flash model answered (main.py: _backup_forecasts). Its
# hard time limit, and its pace (OpenRouter free models: 20 requests/minute).
BACKUP_FORECAST_MODEL = SHADOW_FORECAST_MODEL
BACKUP_FORECAST_TIMEOUT_SECONDS = 240
# Nemotron makes this many backup forecasts at the same time (median).
BACKUP_FORECASTS = 2
BACKUP_REQUESTS_PER_MINUTE = 10
# Flash forecasters: 20 a day each (Google counts over-limit attempts too).
GEMINI_FREE_REQUESTS_PER_DAY = 20
# Flash-Lite: 500 a day each on the AI Studio page; we plan with 400 (margin).
GEMINI_FLASH_LITE_REQUESTS_PER_DAY = 400
# Models without their own row on the AI Studio page share another model's
# quota: model -> the model whose daily count (and pace) it shares.
GEMINI_QUOTA_BUCKETS = {"gemini/gemini-3.1-flash-lite-preview": "gemini/gemini-3.1-flash-lite"}
# Daily limits per quota bucket.
GEMINI_DAILY_LIMITS = {
    **{m: GEMINI_FREE_REQUESTS_PER_DAY for m in GEMINI_FORECAST_MODELS},
    **{
        m: GEMINI_FLASH_LITE_REQUESTS_PER_DAY
        for m in GEMINI_PARSER_MODELS
        if m not in GEMINI_QUOTA_BUCKETS
    },
}
# Each bucket's calls are paced under its per-minute limit (Flash 5, Flash-Lite 15).
GEMINI_FREE_REQUESTS_PER_MINUTE = 4
GEMINI_FLASH_LITE_REQUESTS_PER_MINUTE = 12
# 20% of each model's day is held back for questions that would otherwise
# get no forecast at all.
GEMINI_FREE_RESERVE = 0.2
GEMINI_MAX_FORECASTS_PER_QUESTION = 3
# Build 4 (architect, 29 Sep): more forecasts when quota is spare. Switch
# (default ON), logged per question ("extra_forecasts"). Up to 5 (binary
# round 1) or 6 (numeric / multiple choice) when the usable (non-reserve)
# Flash quota left AFTER this question is at least 4 x the questions still
# expected today: max(7-day average per day, 4) x the share of the Pacific
# quota day left, + 2. Distinct models first, then repeats; never the reserve.
EXTRA_FORECASTS_ENABLED = True

# Paid-Flash fallback for the live gemini-free lineup (architect, 30 Sep;
# OFF = no spend). When a free Flash chain can't answer (503, 429, timeout,
# or no free quota), the slot tries OpenRouter's paid Gemini 3.6 Flash once,
# under the spend guards: per-question cap, daily cap, cost unknown ->
# charged the estimate, fail closed. The OpenRouter key limit is the ceiling.
PAID_FLASH_FALLBACK = True  # ON: Tony, 30 Sep (key limit $8; $15 since 21 Oct; $25 since 22 Oct)
PAID_FLASH_MODEL = ensemble.FLASH_36
PAID_FLASH_QUESTION_CAP = 0.10  # dollars (architect, 2 Oct: 0.09, then 0.10 so a dearer call keeps the 3rd forecast)
PAID_FLASH_DAILY_CAP = 1.00  # dollars, per UTC day (seasonal questions)
PAID_FLASH_MINIBENCH_DAILY_CAP = 1.00  # MiniBench: paid only while the day's paid spend is under this (architect, 3 Nov: was $0.50)
# Paid Flash only fills a question up to this many real forecasts (finished +
# paid running); extra (spare-quota) slots beyond it are free Flash only.
PAID_FLASH_TARGET_FORECASTS = 3
# Reserved per paid call (and charged when the cost is unknown): measured on
# 1 Oct, 7 calls $0.0227-0.0289 (median 6,426 output tokens), so 3 x $0.03 fits
# the $0.10 cap (a 4th, $0.12, can't start). The assumed-8k-token estimate would be $0.036.
PAID_FLASH_ESTIMATE = 0.03
EXTRA_FORECASTS_MAX_BINARY = 5
EXTRA_FORECASTS_MAX_OTHER = 6
EXTRA_FORECASTS_QUOTA_FACTOR = 4
EXTRA_FORECASTS_MIN_PER_DAY = 4
EXTRA_FORECASTS_MARGIN = 2
# While a MiniBench round is active (a question open now or seen open in the
# last 24 h), expect this many questions a day instead (architect, 29 Sep).
EXTRA_FORECASTS_MINIBENCH_PER_DAY = 25
# Binary round 2 (Step 6): at most this many extra forecasts; only 1 once
# less than half of today's forecast quota (all forecasting models) is left.
GEMINI_ROUND2_MAX = 2
GEMINI_ROUND2_MAX_LOW = 1
GEMINI_ROUND2_LOW_FRACTION = 0.5
# Budget counts as "low" below this share of the pool's usable daily total;
# then MiniBench questions get 1 forecast (seasonal ones still up to 3).
GEMINI_LOW_BUDGET_FRACTION = 0.25
# The day's counts live in the private fall26-data repo.
GEMINI_LEDGER_PATH = "quota/gemini_free.json"

# Frontier lineup (architect, 21 Oct; frontier.py): Claude via ANTHROPIC_API_KEY
# (Console credits, no card) + today's Flash path (GPT-5.6 Sol behind its own
# switch, OFF). ON since PR 3 (21 Oct, after #140 and a green live run).
FRONTIER_ENABLED = True
# Architect, 15 Nov: $200 per cycle (was $170; $190 planned on 14 Nov). Tony's rule:
# never leave Claude credit unused at cycle end. Running out = credit error,
# handled by the 1-hour safety (no retry, never charged).
CLAUDE_BUDGET_PER_CYCLE = 200.0  # dollars of Console credits per billing cycle (the one budget setting)
# Architect, 18 Dec: Tony keeps the plan with $200 for 18 Dec - 18 Jan, paced to 18 Jan as
# before (the last-cycle PR #274 was closed): credit after Fall's 6 Jan end goes to Spring 2027 + MiniBench.
# A day the monthly credits reset (any month, "YYYY-MM-DD"; None = no Claude).
# Architect, 16 Nov (Tony's Console): cycles run from the 18th 00:00 UTC to the
# next 18th. Two credits overlap: $39.58 left of the old one, expiring 18 Nov
# 00:00 UTC; a new $200 granted 15 Nov, expiring 18 Dec 00:00 UTC (the 16th was
# only a grant date). Auto-reload stays OFF.
CLAUDE_CYCLE_RESET_DATE: str | None = "2026-11-18"
# GPT-5.6 Sol in the frontier lineup (architect, 21 Oct: OFF; doubled in price,
# GPT bots score badly on the Fall leaderboard).
FRONTIER_GPT_ENABLED = False
# The agent forecaster in the frontier lineup (architect, 21 Oct; PR 4 #146,
# switched on after its Test Bots 39664210635 + 39665680234): Opus 5.5 +
# Anthropic's web_search / web_fetch replaces one Opus slot.
FRONTIER_AGENT_ENABLED = True
# Seasonal agents per question (architect, 21 Oct; #155, switched on after the
# agent's first clean real question): 2 = agent + agent2 (smaller caps) + Flash
# x2, seasonal cap $4.70, Claude day cap $20. 1 = agent + plain Opus.
FRONTIER_SEASONAL_AGENTS = 2
# Plain Fable 5.2 (claude-fable-5-2, effort high, no tools; architect, 12 Nov, Tier C
# pre-approved after its gates): an EXTRA Claude voice in full mode. Seasonal =
# agent + agent2 + Fable + Flash x2; MiniBench = agent + plain Opus + Fable + Flash x2
# (Fable follows the plain-Opus limits on busy days). Question caps rise by its $0.72
# reservation; the $20 day cap and pacing unchanged. A failure or refusal: skipped.
FRONTIER_FABLE_ENABLED = True
# Seasonal plain Opus (architect, 16 Nov, Tier C pre-approved): with two seasonal
# agents in full mode, seasonal = agent + agent2 + Fable + plain Opus 5.5 + Flash x2
# (plain Opus was the best replay model, +0.110/q, ~$0.05/q). The seasonal
# question cap rises by its $0.36 reservation; so does the seasonal room kept
# under the $20 day cap (MiniBench day limit $14.70 -> $14.40). Refused: skipped.
FRONTIER_SEASONAL_OPUS_ENABLED = True

# GPT shadow (architect, 22 Oct; gpt_shadow.py; built OFF): at the end of the
# run, one OpenRouter GPT-6.1 Sol call per live question (OpenRouter native web
# search, 3 searches) on the question's research dossier. Saved in the private
# '<log>_shadows.json' only, NEVER submitted. The only place this paid model is
# allowed (it is not in any lineup; is_free_model stays False for it). Its
# OpenRouter spend goes in the same ledger (status/spend.json) with its own caps.
# Test Bot: --gpt-shadow switches it on for that run only.
GPT_SHADOW_ENABLED = False  # OFF (architect, 28 Oct; was ON 22-28 Oct)
GPT_SHADOW_MODEL = "openrouter/openai/gpt-6.1-sol"
GPT_SHADOW_QUESTION_CAP = 0.25  # dollars per question
GPT_SHADOW_DAILY_CAP = 1.50  # dollars per UTC day (GPT shadow spend only)
GPT_SHADOW_MINIBENCH_DAILY_CAP = 1.00  # MiniBench: only while the day's GPT shadow spend stays under this
GPT_SHADOW_MIN_KEY_LEFT = 2.00  # dollars left on the OpenRouter key; under it, no GPT shadow

# Kimi shadow (architect, 28 Oct, option (a); kimi_shadow.py; built OFF): the
# GPT shadow's plumbing and caps with OpenRouter moonshotai/kimi-k3 pinned to
# ONE provider endpoint (the cheapest with tool support) and OpenRouter's web
# search server tool on Exa (at most 3 searches). Private shadows file only,
# NEVER submitted; not in any lineup (is_free_model stays False for it).
# Test Bot: --kimi-shadow switches it on for that run only.
KIMI_SHADOW_ENABLED = False  # OFF since 17 Nov (architect: 47 resolved, -0.109/q vs claude_first, numeric -0.320); was ON 28 Oct-17 Nov. Code and Scoreboard rows kept
KIMI_SHADOW_MODEL = "openrouter/moonshotai/kimi-k3"
KIMI_SHADOW_PROVIDER = "relace/fp4"  # Relace, fp4; $0.1577/M in, $9.7439/M out (OpenRouter, 28 Oct); no fallbacks
KIMI_SHADOW_QUESTION_CAP = 0.25  # dollars per question
KIMI_SHADOW_DAILY_CAP = 1.50  # dollars per UTC day (Kimi shadow spend only)
KIMI_SHADOW_MINIBENCH_DAILY_CAP = 1.00  # MiniBench: only while the day's Kimi shadow spend stays under this
KIMI_SHADOW_MIN_KEY_LEFT = 2.00  # dollars left on the OpenRouter key; under it, no Kimi shadow

# Aggregation mode (aggregation.py; architect, 8 Nov; Tier C, built OFF):
# "all" = combine every finished forecast (live, as before);
# "claude_first" = combine only the Claude Opus forecasts when 2+ were read
# (else all). Switched ON 14 Nov by the architect (Tier C, pre-approved), ahead of
# the 25-question rule: live 13 agent-era questions (+0.111/q) and the replay on 67
# (claude_first +0.069/q, Flash -0.052/q). The rule stays in the Scoreboard as a monitor.
# Test Bot: --aggregation-mode sets it for that run only.
AGGREGATION_MODE = "claude_first"

# Seasonal tournament: the ONE setting (architect, 18 Dec). The live run, the health
# check and Tournament info forecast/check every tournament in seasonal_tournaments():
# the current season, then the previous one (it stays on until its last question
# closes; with no open question it costs one list call per run).
# Switched to Spring 2027 on 25 Dec (architect: GO; found 23 Dec, starts 25 Jan 2027,
# one practice question open). Fall stays on until its last question closes; then
# PREVIOUS_SEASONAL_TOURNAMENT = None.
FALL_2026_SLUG = "fall-futureeval-2026"  # id 33121
SPRING_2027_SLUG = "spring-futureeval-2027"  # id 33232
SEASONAL_TOURNAMENT: int | str = SPRING_2027_SLUG
PREVIOUS_SEASONAL_TOURNAMENT: int | str | None = FALL_2026_SLUG
# Spring 2027 watch (daily health check; spring_watch.py). It only finds and tells;
# it never switches the bot. The slugs it looks up, and the newest forecasting-tools
# release on PyPI on 18 Dec (a newer one is read for a SPRING_2027 constant).
SPRING_2027_SLUGS = ("spring-futureeval-2027", "futureeval-spring-2027", "spring-aib-2027")
FORECASTING_TOOLS_SEEN = "0.3.7"


def seasonal_tournaments() -> tuple[int | str, ...]:
    """The seasonal tournaments the live run forecasts: the current season first."""
    previous = PREVIOUS_SEASONAL_TOURNAMENT
    if previous is None or previous == SEASONAL_TOURNAMENT:
        return (SEASONAL_TOURNAMENT,)
    return (SEASONAL_TOURNAMENT, previous)



def is_free_model(model: str) -> bool:
    """
    True for models that cannot be charged: OpenRouter ':free' models, and
    Gemini through the Google AI Studio key (free tier, no billing on it).
    Every other model, including every paid OpenRouter model, is False.
    """
    if model == REPLAY_MODEL or model.startswith("replay/"):
        return True  # recorded replies, no model at all
    if model.startswith("openrouter/"):
        return model.endswith(":free")
    return model.startswith("gemini/")


@dataclass(frozen=True)
class Lineup:
    name: str
    llms: dict[str, str | GeneralLlm]
    research_reports_per_question: int
    predictions_per_research_report: int
    # structure_output parses each forecast this many times and checks the
    # answers agree. Each sample is one extra parser call.
    parser_validation_samples: int
    # The research summary only goes into the comment posted with the forecast.
    summarize_research: bool
    # Every LLM must pass is_free_model.
    free_only: bool
    # Only allowed in test_questions mode (the bot-testing-area).
    test_only: bool
    # Plans each question's forecasters (rounds, budget): GeminiPool for
    # gemini-free, CreditsPlanner for credits. None = the library's default.
    planner: GeminiPool | CreditsPlanner | None = None
    # The only paid model(s) a free lineup may call (gemini-free with the
    # paid-Flash fallback ON: PAID_FLASH_MODEL). Every other paid model is refused.
    allowed_paid: tuple[str, ...] = ()

    def llm_model_names(self) -> list[str]:
        """Model names of the LLMs and their backups (AskNews is not an LLM)."""
        names = []
        for llm in self.llms.values():
            while isinstance(llm, GeneralLlm):
                names.append(llm.model)
                llm = getattr(llm, "_backup", None)
        return names


def _free_lineup(model: str = FREE_MODEL) -> Lineup:
    # Free models have tight rate limits, so keep calls per question low:
    # 1 forecast + 1 parse, no research summary.
    free_llm = GeneralLlm(
        model=model,
        temperature=0.3,
        timeout=180,
        allowed_tries=3,
    )
    return Lineup(
        name="free",
        llms={
            "default": free_llm,
            "parser": free_llm,
            "summarizer": free_llm,
            # AskNews + free news, no model calls: the OpenRouter free tier
            # allows ~50 requests a day, which Test Bot runs share.
            "researcher": "asknews/news-summaries",
        },
        research_reports_per_question=1,
        predictions_per_research_report=1,
        parser_validation_samples=1,
        summarize_research=False,
        free_only=True,
        test_only=True,
    )


@dataclass
class GeminiPool:
    """
    Plans which free Gemini models forecast each question, within the day's
    budget (see gemini_budget.QuotaLedger).
    """

    ledger: QuotaLedger
    pacers: dict[str, RequestPacer]
    # Builds the Nemotron backup forecaster (None = no Nemotron backup).
    nemotron: Callable[[], GeneralLlm] | None = None
    # The LLM class of every Gemini slot (replay-gemini swaps in recorded replies).
    llm_class: type = ThrottledLlm
    # Build 4: distinct questions per day over the last 7 days (main.py sets it
    # each run; None = unknown, the minimum is used), and the switch.
    questions_per_day: float | None = None
    minibench_active: bool = False
    extra_forecasts: bool = EXTRA_FORECASTS_ENABLED
    # Why the last plan() chose its number of forecasts (for the question log).
    last_plan: dict = field(default_factory=dict)
    # Paid-Flash fallback (PAID_FLASH_FALLBACK): builds the paid slot put at the
    # end of every Flash forecasting chain, and its spend guard. None = off.
    paid_flash: Callable[[], ThrottledLlm] | None = None
    spend: SpendGuard | None = None
    # Architect, 17 Nov: True while a frontier plan builds Flash chains for a
    # question with a Claude forecast planned: no paid tail, no paid slots.
    paid_skip: bool = False

    def _paid_tail(self) -> ThrottledLlm | None:
        if self.paid_skip:
            return None
        return self.paid_flash() if self.paid_flash is not None else None

    def _forecaster(self, model: str, **kwargs) -> ThrottledLlm:
        return self.llm_class(
            model=model,
            pacer=self.pacers[model],
            ledger=self.ledger,
            temperature=None,
            timeout=300,
            # No retries on the same model: a failed call moves on to the next
            # model, so retries don't eat the day's quota.
            allowed_tries=1,
            # LiteLLM turns this into Gemini's thinkingLevel "high". (Setting
            # thinkingConfig through extra_body is overwritten with "low".)
            reasoning_effort="high",
            **kwargs,
        )

    def _chain(self, models: list[str], allow_reserve: bool, paid: bool = True) -> ThrottledLlm:
        """models[0] (booked) with the rest behind it as backups (and the paid
        Flash slot last, when the fallback is on and `paid`)."""
        llm: ThrottledLlm | None = self._paid_tail() if paid else None
        for position, model in reversed(list(enumerate(models))):
            llm = self._forecaster(
                model, backup=llm, booked=position == 0, allow_reserve=allow_reserve
            )
        assert llm is not None
        return llm

    def is_budget_low(self) -> bool:
        usable_left = sum(
            max(0, self.ledger.usable_left(m)) for m in GEMINI_FORECAST_MODELS
        )
        usable_total = sum(GEMINI_DAILY_LIMITS[m] for m in GEMINI_FORECAST_MODELS) * (
            1 - GEMINI_FREE_RESERVE
        )
        return usable_left < GEMINI_LOW_BUDGET_FRACTION * usable_total

    def save(self) -> None:
        self.ledger.save()
        if self.spend is not None:
            self.spend.save()

    def forecast_quota_left_fraction(self) -> float:
        """Today's forecast quota left (all forecasting models, reserve included)."""
        left = sum(max(0, self.ledger.total_left(m)) for m in GEMINI_FORECAST_MODELS)
        return left / sum(GEMINI_DAILY_LIMITS[m] for m in GEMINI_FORECAST_MODELS)

    def round2(self, seasonal: bool, used_models: list[str]) -> list[ThrottledLlm]:
        """
        Binary round 2 (only called when round 1 disagrees or is extreme): up
        to 2 more forecasts (1 when less than half of today's forecast quota
        is left) from models not used in round 1, from usable budget only
        (never the reserve).
        """
        most = (
            GEMINI_ROUND2_MAX_LOW
            if self.forecast_quota_left_fraction() < GEMINI_ROUND2_LOW_FRACTION
            else GEMINI_ROUND2_MAX
        )
        spare = [
            m
            for m in sorted(
                GEMINI_FORECAST_MODELS,
                key=lambda m: (-self.ledger.usable_left(m), GEMINI_FORECAST_MODELS.index(m)),
            )
            if m not in used_models and self.ledger.usable_left(m) > 0
        ][:most]
        for model in spare:
            self.ledger.book(model)
        return [self._chain([model], allow_reserve=False) for model in spare]

    def plan(self, seasonal: bool, only_model: str | None = None, binary: bool = True, limit: int | None = None) -> list[ThrottledLlm]:
        """
        One forecaster chain per forecast for a question: up to 3 different
        models with usable budget (MiniBench: 1 when the budget is low). If no
        model has usable budget, 1 forecast from the reserve. Empty if the
        day's quota is gone. limit (frontier seasonal, the Flash part): this
        many slots while quota allows, no spare-quota extras.
        """
        if self.spend is not None:
            # Paid-Flash fallback: this question's hard cap.
            self.spend.set_cap(current_question_key.get(), PAID_FLASH_QUESTION_CAP)
        models = (only_model,) if only_model else GEMINI_FORECAST_MODELS
        ranked = sorted(
            models,
            key=lambda m: (-self.ledger.usable_left(m), GEMINI_FORECAST_MODELS.index(m)),
        )
        most = (
            GEMINI_MAX_FORECASTS_PER_QUESTION
            if seasonal or not self.is_budget_low()
            else 1
        )
        base = most
        if limit is not None:
            # Frontier: exactly this many Flash slots; past the first 3, repeats
            # from usable quota only (never the reserve), as with extra forecasts.
            most, base = limit, min(most, limit)
        self.last_plan = {"enabled": self.extra_forecasts, "count": most, "reason": "default"}
        if most == GEMINI_MAX_FORECASTS_PER_QUESTION and not only_model and limit is None:
            most = self._spare_quota_count(binary, most)
        chosen = [m for m in ranked if self.ledger.usable_left(m) > 0][:most]
        if not chosen:
            chosen = [m for m in ranked if self.ledger.total_left(m) > 0][:1]
        for model in chosen:
            self.ledger.book(model)
        spare = [m for m in ranked if m not in chosen]
        chains = [
            # The first forecast may use the reserve, so every question gets one.
            # Paid Flash only on the first 3 slots (extra slots: free only).
            self._chain([model, *spare], allow_reserve=index == 0, paid=index < PAID_FLASH_TARGET_FORECASTS)
            for index, model in enumerate(chosen)
        ]
        # Build 4: past the distinct models, repeats (most usable quota first),
        # usable quota only, never the reserve.
        while most > base and len(chains) < most:
            repeat = max(ranked, key=lambda m: (self.ledger.usable_left(m), -GEMINI_FORECAST_MODELS.index(m)))
            if self.ledger.usable_left(repeat) <= 0:
                break
            self.ledger.book(repeat)
            chains.append(self._chain([repeat, *[m for m in ranked if m != repeat]], allow_reserve=False,
                                      paid=len(chains) < PAID_FLASH_TARGET_FORECASTS))
        if limit is not None and self.paid_flash is not None and not self.paid_skip and len(chains) < limit:
            # Frontier (Claude on): free Flash quota used up, so the rest of the
            # Flash slots are paid Flash straight away, within its caps ($0.10 a
            # question, $1.00 a day, MiniBench too since 3 Nov); a refusal ends the slot.
            paid = limit - len(chains)
            chains += [self.paid_flash() for _ in range(paid)]
            self.last_plan["paid_flash_planned"] = paid
        self.last_plan["count"] = len(chains)
        return chains

    def expected_questions_left_today(self, now: datetime | None = None) -> float:
        """max(7-day average per day, 4) x the share of the Pacific quota day
        left, + 2; 25 a day instead while a MiniBench round is active."""
        now = (now or datetime.now(timezone.utc)).astimezone(_PACIFIC)
        midnight = (now + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
        share_left = (midnight - now).total_seconds() / 86400
        per_day = max(self.questions_per_day or 0.0, EXTRA_FORECASTS_MIN_PER_DAY)
        if self.minibench_active:
            per_day = max(per_day, EXTRA_FORECASTS_MINIBENCH_PER_DAY)
        return per_day * share_left + EXTRA_FORECASTS_MARGIN

    def _spare_quota_count(self, binary: bool, default: int) -> int:
        """Build 4: up to 5 (binary) / 6 forecasts when the usable Flash quota
        left after this question covers 4x the questions still expected today."""
        if not self.extra_forecasts:
            self.last_plan["reason"] = "extra forecasts switched off"
            return default
        cap = EXTRA_FORECASTS_MAX_BINARY if binary else EXTRA_FORECASTS_MAX_OTHER
        usable = sum(max(0, self.ledger.usable_left(m)) for m in GEMINI_FORECAST_MODELS)
        expected = self.expected_questions_left_today()
        need = EXTRA_FORECASTS_QUOTA_FACTOR * expected
        for count in range(cap, default, -1):
            if usable - count >= need:
                self.last_plan.update(
                    count=count,
                    reason=f"spare quota: {usable} usable, {usable - count} left after >= 4 x {expected:.1f} expected",
                )
                return count
        self.last_plan["reason"] = f"no spare quota: {usable} usable < 4 x {expected:.1f} expected + extras"
        return default

    def any_quota_left(self) -> bool:
        return any(self.ledger.total_left(m) > 0 for m in GEMINI_FORECAST_MODELS)

    def flash_exhausted(self) -> bool:
        """
        Every Flash forecasting model is out of quota for the current quota
        day (gemini_budget.quota_day: midnight Pacific, so 07:00 UTC in summer
        time and 08:00 UTC in winter time): Google answered 429, or the
        ledger is at 0. A 503 (overloaded) is not exhaustion: it only counts
        one attempt, and the normal retry schedule goes on.
        """
        return not self.any_quota_left()

    def backup_forecaster(self) -> GeneralLlm | None:
        """The Nemotron backup forecaster (a free OpenRouter model), if set."""
        return self.nemotron() if self.nemotron is not None else None

    def quick_forecaster(self) -> ThrottledLlm:
        """
        For the one quick forecast when no planned forecast finished: every
        forecasting model, most quota left first, reserve allowed.
        """
        ranked = sorted(
            GEMINI_FORECAST_MODELS,
            key=lambda m: (-self.ledger.total_left(m), GEMINI_FORECAST_MODELS.index(m)),
        )
        llm: ThrottledLlm | None = self._paid_tail()
        for model in reversed(ranked):
            llm = self._forecaster(model, backup=llm, allow_reserve=True)
        assert llm is not None
        return llm

    def unplanned_forecaster(self) -> ThrottledLlm:
        llm: ThrottledLlm | None = self._paid_tail()
        for model in reversed(GEMINI_FORECAST_MODELS):
            llm = self._forecaster(model, backup=llm)
        assert llm is not None
        return llm

    def emergency_forecasters(self, allow_reserve: bool = True) -> list[ThrottledLlm]:
        """
        Backup chain only (main.py: no Flash forecast): up to 2 forecasts
        from the Flash-Lite models, each starting on a different one with the
        others as backups. Closing within 45 min: reserve allowed. Earlier
        (every Flash model out of quota): allow_reserve=False, so only
        Flash-Lite quota above the reserve is used and research and parsing
        for later questions are never starved.
        """
        left = self.ledger.total_left if allow_reserve else self.ledger.usable_left
        ready = [m for m in GEMINI_PARSER_MODELS if left(m) > 0]
        chains = []
        for first in ready[:2]:
            order = [first, *[m for m in GEMINI_PARSER_MODELS if m != first]]
            llm: ThrottledLlm | None = None
            for model in reversed(order):
                llm = self._forecaster(model, backup=llm, allow_reserve=allow_reserve)
            assert llm is not None
            chains.append(llm)
        return chains

    def parser(self, allow_reserve: bool = True) -> ThrottledLlm:
        """The Flash-Lite parser chain. allow_reserve=False: for reading a
        backup forecast made before the 45-min window (above the reserve only)."""
        llm: ThrottledLlm | None = None
        for model in reversed(GEMINI_PARSER_MODELS):
            llm = self.llm_class(
                model=model,
                pacer=self.pacers[model],
                ledger=self.ledger,
                backup=llm,
                allow_reserve=allow_reserve,
                temperature=None,
                timeout=180,
                # structure_output already retries a bad parse up to 3 times.
                allowed_tries=1,
            )
        assert llm is not None
        return llm


def gemini_pacers() -> dict[str, RequestPacer]:
    """One pacer per quota bucket; a model sharing a bucket shares its pacer."""
    pacers = {m: RequestPacer(GEMINI_FREE_REQUESTS_PER_MINUTE) for m in GEMINI_FORECAST_MODELS}
    pacers.update(
        {m: RequestPacer(GEMINI_FLASH_LITE_REQUESTS_PER_MINUTE) for m in GEMINI_PARSER_MODELS if m not in GEMINI_QUOTA_BUCKETS}
    )
    for model, bucket in GEMINI_QUOTA_BUCKETS.items():
        pacers[model] = pacers[bucket]
    return pacers


def _nemotron_factory(llm_class: type = ThrottledLlm) -> Callable[[], GeneralLlm]:
    """The Nemotron backup forecaster: a free OpenRouter model, not in the
    Gemini ledger, one try (a failure never blocks the Flash-Lite forecasts)."""
    pacer = RequestPacer(BACKUP_REQUESTS_PER_MINUTE)

    def make() -> GeneralLlm:
        return llm_class(
            model=BACKUP_FORECAST_MODEL,
            pacer=pacer,
            ledger=None,
            temperature=None,
            timeout=BACKUP_FORECAST_TIMEOUT_SECONDS,
            allowed_tries=1,
        )

    return make


def _gemini_pool(store, llm_class: type = ThrottledLlm) -> GeminiPool:  # type: ignore[no-untyped-def]
    return GeminiPool(
        ledger=QuotaLedger(
            store,
            daily_limits=dict(GEMINI_DAILY_LIMITS),
            reserve_fraction=GEMINI_FREE_RESERVE,
            buckets=GEMINI_QUOTA_BUCKETS,
        ),
        pacers=gemini_pacers(),
        nemotron=_nemotron_factory(llm_class),
        llm_class=llm_class,
    )


def enable_paid_flash(pool: GeminiPool, spend: SpendGuard, llm_class: type = ThrottledLlm, model: str = PAID_FLASH_MODEL) -> None:
    """Paid-Flash fallback: every Flash forecasting chain of `pool` ends with
    one paid OpenRouter Gemini 3.6 Flash attempt (high reasoning), charged to
    `spend` with the per-question and daily caps."""
    spend.daily_cap = PAID_FLASH_DAILY_CAP
    spend.minibench_daily_cap = PAID_FLASH_MINIBENCH_DAILY_CAP
    spend.forecast_target = PAID_FLASH_TARGET_FORECASTS
    spend.estimates[model.removeprefix("replay/")] = PAID_FLASH_ESTIMATE
    pacer = RequestPacer(600)
    pool.spend = spend
    pool.paid_flash = lambda: llm_class(
        model=model, pacer=pacer, spend=spend, temperature=None, timeout=300,
        allowed_tries=1, extra_body=HIGH_REASONING,
    )


def _frontier_lineup(name: str = "frontier", test_only: bool = True) -> Lineup:
    """gemini-free with the frontier planner in front (frontier.py). 'frontier'
    (Test Bot, bot-testing-area only) runs it while FRONTIER_ENABLED is off."""
    import frontier

    claude = frontier.ClaudeBudget(
        make_store(frontier.CLAUDE_SPEND_PATH), CLAUDE_BUDGET_PER_CYCLE, frontier.reset_date(CLAUDE_CYCLE_RESET_DATE),
        lab_store=make_store(frontier.CLAUDE_LAB_SPEND_PATH),  # the Replay lab's Claude spend counts too (14 Nov)
    )
    pool = frontier._frontier_pool(
        make_store(GEMINI_LEDGER_PATH), SpendGuard(make_store(SPEND_PATH)) if PAID_FLASH_FALLBACK else None, claude
    )
    parser = pool.parser()
    paid = (PAID_FLASH_MODEL,) if PAID_FLASH_FALLBACK else ()
    return Lineup(
        name=name,
        llms={"default": pool.unplanned_forecaster(), "parser": parser, "summarizer": parser, "researcher": RESEARCHER},
        research_reports_per_question=1,
        predictions_per_research_report=GEMINI_MAX_FORECASTS_PER_QUESTION,
        parser_validation_samples=1,
        summarize_research=False,
        free_only=False,
        # GPT-5.6 Sol is allowed only while its own switch is on.
        allowed_paid=(*paid, *((frontier.GPT_SOL,) if FRONTIER_GPT_ENABLED else ()), *frontier.CLAUDE_PRICES),
        test_only=test_only,
        planner=pool,
    )


def _gemini_free_lineup() -> Lineup:
    if FRONTIER_ENABLED:
        return _frontier_lineup(name="gemini-free", test_only=False)
    pool = _gemini_pool(make_store(GEMINI_LEDGER_PATH))
    if PAID_FLASH_FALLBACK:
        enable_paid_flash(pool, SpendGuard(make_store(SPEND_PATH)))
    parser = pool.parser()
    return Lineup(
        name="gemini-free",
        llms={
            # Forecasts normally use the chains from pool.plan(); this is
            # only a fallback: the whole pool, never the reserve.
            "default": pool.unplanned_forecaster(),
            "parser": parser,
            "summarizer": parser,
            "researcher": RESEARCHER,
        },
        research_reports_per_question=1,
        predictions_per_research_report=GEMINI_MAX_FORECASTS_PER_QUESTION,
        parser_validation_samples=1,
        summarize_research=False,
        free_only=not PAID_FLASH_FALLBACK,
        allowed_paid=(PAID_FLASH_MODEL,) if PAID_FLASH_FALLBACK else (),
        test_only=False,
        planner=pool,
    )


@dataclass
class CreditsPlanner:
    """
    The PLAN.md section 3 lineup on the Metaculus credit key (OFF until the
    architect says so). The spending tier (ensemble.py) is chosen once per
    run; MiniBench runs one tier below. Every forecaster: high reasoning,
    600 s timeout, 2 tries (4d; a timeout goes straight to the backup, never
    the same paid model again on that question), then its backups
    (ensemble.BACKUPS). Spend guards (4d, spend.py): per-question cap = 2x the
    tier's cost; finished forecasts are reused on a retry run.
    Free first (4c): a slot in FREE_FIRST tries the free AI Studio key first
    (its daily ledger) and goes to OpenRouter only when that can't answer
    (429, 503, timeout, or no free quota left).
    """

    seasonal_tier: str = "standard"
    pacer: RequestPacer = field(default_factory=lambda: RequestPacer(600))
    # The free Gemini pool (AI Studio key, daily ledger). None = OpenRouter only.
    gemini: GeminiPool | None = None
    # Spend guards (4d): the spend ledger and the finished-forecast store.
    spend: SpendGuard | None = None
    finished: FinishedForecasts | None = None
    # Per-question cap = cap_factor x the tier's cost (a rehearsal may lower it).
    cap_factor: float = QUESTION_CAP_FACTOR

    def _tier(self, seasonal: bool) -> ensemble.Tier:
        return ensemble.TIERS[self.tier_name(seasonal)]

    def tier_name(self, seasonal: bool) -> str:
        """This run's tier; MiniBench one below the seasonal tournament."""
        return self.seasonal_tier if seasonal else ensemble.tier_below(self.seasonal_tier)

    def _paid(self, name: str, backup: ThrottledLlm | None) -> ThrottledLlm:
        return ThrottledLlm(
            model=name,
            pacer=self.pacer,
            backup=backup,
            spend=self.spend,
            temperature=None,
            timeout=600,
            allowed_tries=PAID_ALLOWED_TRIES,
            extra_body=HIGH_REASONING,
        )

    def _chain(self, model: str) -> ThrottledLlm:
        llm: ThrottledLlm | None = None
        for name in reversed([model, *ensemble.BACKUPS.get(model, [])]):
            llm = self._paid(name, llm)
        free = CREDITS_FREE_FIRST.get(model)
        if free is not None and self.gemini is not None:
            # The free AI Studio key first; the paid chain behind it.
            llm = self.gemini._forecaster(free, backup=llm, allow_reserve=True)
        assert llm is not None
        return llm

    def plan(self, seasonal: bool, only_model: str | None = None, binary: bool = True) -> list[ThrottledLlm]:
        tier = self._tier(seasonal)
        if self.spend is not None:
            # 4d: this question's hard cap, 2x the tier's cost per question.
            self.spend.set_cap(current_question_key.get(), self.cap_factor * tier.rough_cost)
        models = tier.binary_round1 if binary else tier.all_forecasters
        return [self._chain(m) for m in ([only_model] if only_model else models)]

    def round2(self, seasonal: bool, used_models: list[str]) -> list[ThrottledLlm]:
        return [self._chain(m) for m in self._tier(seasonal).binary_round2]

    def quick_forecaster(self) -> ThrottledLlm:
        return self._chain(ensemble.OPUS_55)

    def any_quota_left(self) -> bool:
        return True

    def save(self) -> None:
        if self.gemini is not None:
            self.gemini.save()
        if self.spend is not None:
            self.spend.save()
        if self.finished is not None:
            self.finished.save()


# Credits 4d: paid models get 2 tries of their whole chain (a timeout already
# goes to the backup without retrying the same model).
PAID_ALLOWED_TRIES = 2

# Credits 4c: slots that try the free AI Studio key first (OpenRouter id -> Gemini id).
CREDITS_FREE_FIRST = {ensemble.FLASH_36: "gemini/gemini-3.6-flash"}


def _credits_gemini_pool(store, llm_class: type = ThrottledLlm) -> GeminiPool:  # type: ignore[no-untyped-def]
    """The free Gemini pool the credits lineup uses first (same ledger and
    limits as gemini-free)."""
    return _gemini_pool(store, llm_class=llm_class)


def _credits_lineup() -> Lineup:
    # Free first (4c): planner, dossier, parser and summarizer run on the free
    # Flash-Lite pool, never OpenRouter.
    pool = _credits_gemini_pool(make_store(GEMINI_LEDGER_PATH))
    helper = pool.parser()
    planner = CreditsPlanner(
        gemini=pool,
        spend=SpendGuard(make_store(SPEND_PATH)),
        finished=FinishedForecasts(make_store(FINISHED_PATH)),
    )
    return Lineup(
        name="credits",
        llms={
            "default": planner.quick_forecaster(),
            "parser": helper,
            "summarizer": helper,
            "researcher": RESEARCHER,
        },
        research_reports_per_question=1,
        predictions_per_research_report=len(ensemble.TIERS["full"].all_forecasters),
        parser_validation_samples=2,
        summarize_research=True,
        free_only=False,
        test_only=False,
        planner=planner,
    )


def _replay_lineup() -> Lineup:
    """Test Bot's replay mode: recorded replies, frozen research, 0 model calls."""
    replay = ReplayLlm()
    return Lineup(
        name="replay",
        llms={"default": replay, "parser": replay, "summarizer": replay, "researcher": "replay"},
        research_reports_per_question=1,
        predictions_per_research_report=1,
        parser_validation_samples=1,
        summarize_research=False,
        free_only=True,
        test_only=True,
    )


# Credits rehearsal: each slot's recorded binary answer (percent), chosen so
# round 1 disagrees (37 / 62 / 30) and round 2 runs.
REHEARSAL_BINARY_PERCENT = {
    ensemble.OPUS_55: 37, ensemble.GPT_SOL: 62, ensemble.FLASH_36: 30,
    ensemble.OPUS_5: 40, ensemble.GPT_55: 55, ensemble.GEMINI_31_PRO: 33,
    CREDITS_FREE_FIRST[ensemble.FLASH_36]: 30,  # the same slot on the free key
}
# Rehearsal credit (dollars, remaining = limit) for the tier choice: $700
# (minus the 15% reserve) over ~100 days x 12 questions is about $0.50 a
# question -> standard (the 4b costs: standard $0.39, full $0.64).
REHEARSAL_CREDIT = 700.0


@dataclass
class ReplayCreditsPlanner(CreditsPlanner):
    """The credits planner (tiers, rounds, backups) with every slot a replay."""

    def _paid(self, name: str, backup: ThrottledLlm | None) -> ThrottledLlm:
        return ReplayChainLlm(
            model=f"replay/{name}", pacer=self.pacer, backup=backup, spend=self.spend,
            temperature=None, allowed_tries=PAID_ALLOWED_TRIES,
        )


def _replay_credits_lineup() -> Lineup:
    """Test Bot's credits rehearsal: the credits lineup logic, 0 model calls.
    The free Gemini pool is recorded replies too, with its ledger in memory."""
    from gemini_budget import MemoryStore

    _RecordedAnswer.binary_percent = REHEARSAL_BINARY_PERCENT
    pool = _credits_gemini_pool(MemoryStore(), llm_class=ReplayChainLlm)
    # Recorded replies need no pacing (the real Gemini pace is 4-12 a minute).
    pool.pacers = {m: RequestPacer(6000) for m in pool.pacers}
    planner = ReplayCreditsPlanner(
        gemini=pool, spend=SpendGuard(MemoryStore({})), finished=FinishedForecasts(MemoryStore())
    )
    parser = pool.parser()
    return Lineup(
        name="replay-credits",
        llms={"default": planner.quick_forecaster(), "parser": parser, "summarizer": parser, "researcher": "replay"},
        research_reports_per_question=1,
        predictions_per_research_report=len(ensemble.TIERS["full"].all_forecasters),
        parser_validation_samples=1,
        summarize_research=False,
        free_only=True,
        test_only=True,
        planner=planner,
    )


def _replay_gemini_lineup() -> Lineup:
    """
    Test Bot's gemini-free rehearsal: the real GeminiPool logic (plan, quick
    forecast, backup chain, ledger) with every Gemini and Nemotron slot a
    recorded reply: 0 model calls. The ledger lives in memory only (never
    saved to fall26-data). main.py --exhaust-flash marks every Flash model
    used up and puts Flash-Lite at its reserve first.
    """
    from gemini_budget import MemoryStore

    # Round 1 disagrees on binary questions (30 / 60 / 45 / 50), so the
    # follow-up search (build 5, frozen in replay) and round 2 are rehearsed.
    _RecordedAnswer.binary_percent = {
        "gemini/gemini-3.6-flash": 30, "gemini/gemini-3.7-flash": 60,
        "gemini/gemini-3.8-flash": 45, "gemini/gemini-3.5-flash": 50,
    }
    pool = _gemini_pool(MemoryStore(), llm_class=ReplayChainLlm)
    replay = ReplayLlm()
    return Lineup(
        name="replay-gemini",
        llms={
            "default": pool.unplanned_forecaster(),
            "parser": pool.parser(),
            "summarizer": replay,
            "researcher": "replay",
        },
        research_reports_per_question=1,
        predictions_per_research_report=GEMINI_MAX_FORECASTS_PER_QUESTION,
        parser_validation_samples=1,
        summarize_research=False,
        free_only=True,
        test_only=True,
        planner=pool,
    )


_LINEUPS = {
    "free": _free_lineup,
    "replay-gemini": _replay_gemini_lineup,
    "gemini-free": _gemini_free_lineup,
    "frontier": _frontier_lineup,
    "credits": _credits_lineup,
    "replay": _replay_lineup,
    "replay-credits": _replay_credits_lineup,
}


def get_lineup(name: str | None = None, free_model: str | None = None) -> Lineup:
    """The active lineup, or `name` if given (Test Bot passes "free").
    free_model: test-only, another OpenRouter ':free' model for the free lineup."""
    if free_model:
        if name != "free" or not free_model.endswith(":free") or not is_free_model(free_model):
            raise ValueError(f"free_model must be an OpenRouter ':free' model, with the free lineup: {free_model}")
        lineup = _free_lineup(free_model)
    else:
        lineup = _LINEUPS[name or ACTIVE_LINEUP]()
    if lineup.free_only or lineup.allowed_paid:
        paid = [name for name in lineup.llm_model_names() if not is_free_model(name) and name not in lineup.allowed_paid]
        if paid:
            raise ValueError(f"Lineup contains models that can be charged: {paid}")
    return lineup
