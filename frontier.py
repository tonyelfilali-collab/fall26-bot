"""
Frontier lineup (architect, 21 Oct; PR 2, built OFF behind
bot_config.FRONTIER_ENABLED). Claude through ANTHROPIC_API_KEY (the Console
credits that come with Tony's Max plan: no card, no auto-reload; when they are
used up, calls fail with "credit balance is too low" and are never charged)
and today's Gemini Flash path. Second version (architect, 21 Oct, from the
Fall leaderboard: Opus 5.5 beats Fable 5.1 and Sonnet 5.5; GPT-5.6 Sol doubled
in price):

- Seasonal: Opus 5.5 (effort high) x2 + Flash x2 (free key first, then paid
  Flash), every question type, no round 2.
- MiniBench: Opus 5.5 x1 + Flash x2, no round 2.
- At most 2 Flash forecasts per question (no extra-forecast top-ups: Flash
  never outvotes Claude); paid Flash only to reach those 2. A question with no
  Claude slot (a step-down, every slot refused by a cap) gets today's setup.
- Backups: Opus 5.5 -> Opus 5 -> Haiku 5.5 (a cap-refused backup passes to the
  next). Claude errors are never retried; a credit error is never retried and
  switches Claude off until the next cycle.
- GPT-5.6 Sol: behind bot_config.FRONTIER_GPT_ENABLED (OFF). When on: one
  seasonal slot; any failure -> the Flash chain; $0.30 per seasonal question
  (GPT + paid Flash); none when the OpenRouter key has under $2 left.
- Budget (ClaudeBudget, fall26-data status/claude_spend.json): one setting,
  CLAUDE_BUDGET_PER_CYCLE, plus the cycle reset date; ledger caps $15 per UTC
  day ($20 with two seasonal agents; MiniBench only under the day cap - one seasonal question's
  reservation, $15.40, $14.70 with Fable 5.2; the MiniBench agent only under $5 of MiniBench's own day spend and $10
  of the whole day's), $1.50 per seasonal question, $0.60 per MiniBench question. Each call
  reserves its worst case (max_tokens of output), so a cap is never passed.
- Step-down (claude_mode, once per run; architect, 12 Nov: in dollars, was 25% /
  10% of the cycle budget): under $12 of the cycle budget left -> seasonal
  Opus x1; under $5 -> seasonal Opus x1, no Claude on MiniBench; a
  credit error, an unreadable ledger or no reset date -> no Claude: today's setup.
  Architect, 15 Nov: in the last 48 hours of the cycle there is no step-down
  (nor the "used up" stop): full until a credit error (FINAL_HOURS). 16 Nov: nor
  the MiniBench agent's $5 / $10 burst-day sub-limits (the $14.70 MiniBench day
  limit and the $20 day cap stay).
- Agent (PR 4, behind bot_config.FRONTIER_AGENT_ENABLED, ON): in full mode one
  Opus slot becomes an agent (Opus 5.5 with Anthropic's web_search + web_fetch
  server tools, same prompt and answer format, the dossier as its start).
  Caps: 8 searches / 3 fetches seasonal, 3 / 2 MiniBench, 3,000 tokens a page,
  7 minutes, then the plain Opus chain with the time left. Question caps
  $3.00 / $1.60 while it runs; an overrun: agent off for the run + an alert.
  Low and minimal modes: plain Opus only (the agent is the dear slot).
- Pacing (architect, 22 Oct; once per run, full mode only): the line is
  CLAUDE_BUDGET_PER_CYCLE x the share of the cycle gone. Cycle spend over
  line + $10 -> "paced-1": MiniBench drops the agent (plain Opus + Flash x2);
  over line + $20 -> "paced-2": also seasonal drops agent2 (agent + plain Opus
  + Flash x2). Back to "full" once spend <= line + $10. The step-downs, the day
  cap and the question caps stay as backstops; seasonal agent1 is never cut
  by pacing.
"""
from __future__ import annotations

import asyncio
import calendar
import contextvars
import logging
import math
import os
import time
from dataclasses import dataclass, field
from datetime import date, datetime, time as day_time, timedelta, timezone
from typing import Any

from forecasting_tools import GeneralLlm
from forecasting_tools.ai_models.ai_utils.response_types import TextTokenCostResponse


class ClaudeResponse(TextTokenCostResponse):
    """A Claude answer, with the API's stop reason (for the ledger)."""

    stop_reason: str | None = None

import bot_config
import ensemble
from bot_helpers import PUBLIC_LOGGER_NAME
from gemini_budget import current_question_key
from llm_throttle import NoAnswer, RequestPacer, ThrottledLlm
from spend import SpendGuard, _alert, http_status, question_seasonal, utc_day

logger = logging.getLogger(PUBLIC_LOGGER_NAME)

OPUS_55 = "anthropic/claude-opus-5-5"
OPUS_5 = "anthropic/claude-opus-5"
HAIKU = "anthropic/claude-haiku-5-5"
# Plain Fable 5.2 (architect, 12 Nov; bot_config.FRONTIER_FABLE_ENABLED): an EXTRA
# Claude voice, same prompt + dossier as plain Opus, effort high, no tools, no backup
# (a failure or a refusal skips it: no retry). Thinking is adaptive and always on
# (the request sends no thinking parameter and no tool_choice).
FABLE = "anthropic/claude-fable-5-2"
GPT_SOL = ensemble.GPT_SOL  # openrouter/openai/gpt-5.6-sol

CLAUDE_BACKUPS: dict[str, list[str]] = {OPUS_55: [OPUS_5, HAIKU]}

# Anthropic first-party prices, dollars per million tokens (input, output),
# from the Claude API reference (cached 6 Oct 2026). Confirmed by the pre-flight.
CLAUDE_PRICES: dict[str, tuple[float, float]] = {
    OPUS_55: (4.00, 20.00),
    OPUS_5: (5.00, 25.00),
    HAIKU: (0.10, 0.50),
    FABLE: (8.00, 40.00),  # Claude Fable 5.2 (released 9 Nov 2026), models overview
}
CLAUDE_EFFORT = "high"
# Output cap per call (thinking included). Each call reserves its worst case:
# CLAUDE_RESERVE_PROMPT_TOKENS in, CLAUDE_MAX_TOKENS out (Opus 5.5 $0.36,
# Opus 5 $0.45, Haiku $0.01, Fable 5.2 $0.72): 2 Opus 5.5 fit the $1.50 seasonal cap
# and 1 the $0.60 MiniBench cap. A question's cap rises by Fable's $0.72 while it runs.
CLAUDE_MAX_TOKENS = 16000
CLAUDE_RESERVE_PROMPT_TOKENS = 10000
# One call at most 6 minutes (the planned-forecast wait is 9): a backup still has time.
CLAUDE_TIMEOUT_SECONDS = 360
GPT_TIMEOUT_SECONDS = 360
CLAUDE_REQUESTS_PER_MINUTE = 50

CLAUDE_SPEND_PATH = "status/claude_spend.json"
# Replay lab Claude spend (architect, 14 Nov: pacing must see it). Written ONLY by
# the lab (its own queue); the live bot reads it and adds its cycle spend to its
# own. A separate file: a lab write to claude_spend.json during a live run would
# make that run's save fail.
CLAUDE_LAB_SPEND_PATH = "status/claude_lab_spend.json"
CLAUDE_DAILY_CAP = 15.00
# MiniBench (or an unknown tournament) may use Claude only while the UTC day's
# WHOLE Claude spend, running reservations included, leaves one seasonal
# question's reservation under the day cap (architect, 3 Nov; was $9):
# $20 - $4.60 (agent + agent2) = $15.40; one agent: $15 - $3.30 (agent + plain Opus) = $11.70.
# With Fable 5.2 in full mode (architect, 12 Nov): $20 - $5.30 = $14.70; one agent: $15 - $4.00 = $11.00.
# Burst days (architect, 2 Nov; 3 Nov): MiniBench questions get plain Opus only
# (no agent) + Flash from $5 of MiniBench's OWN Claude spend today, or once the
# whole day reaches $10, whichever comes first (running MiniBench reservations
# included in both; seasonal ones in neither). Seasonal unchanged.
# Architect, 16 Nov: NOT in the last 48 hours of a cycle (FINAL_HOURS): there
# MiniBench keeps agent + Opus + Fable until the $14.70 MiniBench day limit; the
# $20 day cap stays.
CLAUDE_MINIBENCH_AGENT_DAY_LIMIT = 5.00
# Paid Flash only when Claude can't help (architect, 17 Nov): the reason, one
# word-phrase in the public plan line ("paid Flash: ...").
PAID_SKIPPED = "skipped (Claude planned)"
PAID_NO_CLAUDE = "allowed (no Claude)"
PAID_WINDOW = "allowed (45-min window)"
PAID_CLAUDE_FAILED = "allowed (Claude failed)"
CLAUDE_MINIBENCH_AGENT_WHOLE_DAY_LIMIT = 10.00
CLAUDE_SEASONAL_QUESTION_CAP = 1.50
CLAUDE_MINIBENCH_QUESTION_CAP = 0.60
OPENROUTER_SEASONAL_QUESTION_CAP = 0.30
GPT_MIN_KEY_LEFT = 2.00  # dollars left on the OpenRouter key; under it, no GPT
# Step-downs (architect, 12 Nov; were 25% / 10% of the cycle budget): dollars
# of the cycle budget left. Pacing handles overspend earlier in the cycle.
STEP_DOWN_LOW = 12.00
STEP_DOWN_MINIMAL = 5.00
# Architect, 15 Nov (Tony's rule: never leave Claude credit unused at cycle
# end): the step-downs (and the "used up" stop) apply only while MORE than 48
# hours of the cycle remain. In the last 48 hours Claude stays "full" until the
# credit runs out (a credit error -> the 1-hour safety; never charged). Pacing,
# the day cap and the per-question caps are unchanged.
FINAL_HOURS = timedelta(hours=48)
# Pacing (architect, 22 Oct): dollars of cycle spend over the line.
PACE_STEP_1 = 10.00  # over it: "paced-1" (no MiniBench agent)
PACE_STEP_2 = 20.00  # over it: "paced-2" (also no seasonal agent2)
PACE_FULL, PACED_1, PACED_2 = "full", "paced-1", "paced-2"
FLASH_FORECASTS = 2  # per question, at most, while a Claude slot runs
CYCLES_KEPT = 3

# The Claude slots per mode: (seasonal, MiniBench). GPT (when switched on) is
# added on seasonal.
MODE_SLOTS: dict[str, tuple[tuple[str, ...], tuple[str, ...]]] = {
    "full": ((OPUS_55, OPUS_55), (OPUS_55,)),
    "low": ((OPUS_55,), (OPUS_55,)),
    "minimal": ((OPUS_55,), ()),
}
CREDIT_ERROR_TEXT = "credit balance is too low"
# After a credit error (architect, 14 Nov; was: off for the whole cycle): Claude
# is off for an hour, then ONE tiny Haiku test call per hour (max 5 tokens, about
# $0.00001, not charged); when it answers, Claude is back on. A forecast is never retried.
CREDIT_RECHECK = timedelta(hours=1)
CREDIT_CHECK_MAX_TOKENS = 5

# ---- the agent (PR 4, OFF): Opus 5.5 + web_search / web_fetch (server tools).
AGENT = "anthropic/claude-opus-5-5-agent"  # ledger name; the call is Opus 5.5
# The second seasonal agent (bot_config.FRONTIER_SEASONAL_AGENTS = 2; built OFF): smaller caps.
AGENT2 = "anthropic/claude-opus-5-5-agent2"
AGENTS = (AGENT, AGENT2)
AGENT_SEARCH_TOOL = "web_search_20260209"  # current versions for Opus 5.5 (dynamic filtering)
AGENT_FETCH_TOOL = "web_fetch_20260209"
# Question pages show the community prediction, which we don't use (architect, 21 Oct).
AGENT_BLOCKED_DOMAINS = ("metaculus.com",)
AGENT_SEARCH_PRICE = 0.01  # dollars per search ($10 per 1,000)
# Page text per fetch, in tokens (about 12 kB; PDFs are not cut by it).
AGENT_FETCH_MAX_CONTENT_TOKENS = 3000
AGENT_TIMEOUT_SECONDS = 420  # 7 minutes, then the plain Opus chain
AGENT_FALLBACK_SECONDS = 120  # kept for the plain Opus fallback inside the planned wait
AGENT_MIN_SECONDS = 60  # under this, no agent (the fallback runs at once)
PARSE_MARGIN_SECONDS = 20  # a deadline-aware fallback ends this long before the wait
FALLBACK_MIN_SECONDS = 45  # under this, the fallback is not started
AGENT_MAX_CONTINUATIONS = 3  # pause_turn continuations per agent turn
AGENT_MIN_OUTPUT_TOKENS = 2000  # a continuation needs at least this much output left
# Research depth (architect, 20 Nov; scaled to the projection): agent $3.51 + plain Opus
# + its Opus fallback ($0.72) = $4.23 -> $4.30 (22 Oct: $2.88 + $0.72 = $3.60).
AGENT_SEASONAL_QUESTION_CAP = 4.30
# Two seasonal agents (architect, 21 Oct; 20 Nov): agent $3.51 + agent2 $2.86 + their two
# Opus fallbacks ($0.72) = $7.09 -> $7.10 (was $5.30); the Claude day cap is $20 with them.
AGENT2_SEASONAL_QUESTION_CAP = 7.10
# Architect, 20 Nov (side-effect fix of the research depth): $20 -> $25, so 3 seasonal
# questions' worst case fits at once (3 x $7.50 = $22.50); MiniBench keeps an explicit
# $12.50 day limit (not cap minus reservation), so it can't use the extra $5.
CLAUDE_DAILY_CAP_TWO_AGENTS = 25.00
CLAUDE_MINIBENCH_DAY_LIMIT_TWO_AGENTS = 12.50
AGENT_MINIBENCH_QUESTION_CAP = 1.60


@dataclass(frozen=True)
class AgentCaps:
    searches: int
    fetches: int
    output_tokens: int  # all requests of the turn together (thinking included)
    input_tokens: int  # ASSUMED ceiling, all server-side iterations together


# Worst case = input x $4 + output x $20 per million + searches x $0.01
# (architect, 21 Oct: the server-side loop re-reads its context, so a test
# call read 413k input tokens; the input ceilings are set from that):
# seasonal $1.80 + $0.40 + $0.08 = $2.28 (22 Oct: a real call read 538k input, so
# 600k: $2.40 + $0.40 + $0.08 = $2.88), so agent + plain Opus ($0.36) + the
# agent's Opus fallback ($0.36) = $3.60 (was $3.00 at 450k); MiniBench $0.60 + $0.24 + $0.03 =
# $0.87, + plain Opus ($0.36) + its fallback ($0.36) = $1.59 (cap $1.60;
# architect, 21 Oct: MiniBench gets a plain Opus slot next to the agent).
# Research depth (architect, 20 Nov; scaled to the cycle projection, <= ~$190): seasonal
# searches 8 -> 11, fetches unchanged (not binding: 1.6 of 3 used; PDF fetches are the
# overrun risk); input 600k -> 750k (+3 searches at ~20k each, with margin):
# $3.00 + $0.40 + $0.11 = $3.51. MiniBench unchanged.
AGENT_CAPS = {
    True: AgentCaps(searches=11, fetches=3, output_tokens=20000, input_tokens=750000),
    False: AgentCaps(searches=3, fetches=2, output_tokens=12000, input_tokens=150000),
}
# agent2 (seasonal only): $1.20 + $0.40 + $0.04 = $1.64 (architect, 21 Oct: a test
# call read 215k input, so 300k; the dollar reservation is the guard).
# 20 Nov: searches 4 -> 6, fetches unchanged (0.8 of 2 used); input 300k -> 600k (a real
# call read 556k on 18 Nov, 2 PDF fetches): $2.40 + $0.40 + $0.06 = $2.86.
AGENT2_CAPS = AgentCaps(searches=6, fetches=2, output_tokens=20000, input_tokens=600000)


def agent_caps(seasonal: bool, name: str = AGENT) -> AgentCaps:
    return AGENT2_CAPS if name.removeprefix("replay/") == AGENT2 else AGENT_CAPS[seasonal]
AGENT_SYSTEM = (
    "You are forecasting the question in the user message. The research assistant's report in it is "
    "your starting point. You have web_search (at most {searches} searches) and web_fetch (at most "
    "{fetches} pages) to check the key facts, find newer information and read the resolution source. "
    "If Polymarket, Kalshi or Manifold has a market on the same event, check its current price and weigh it. "
    "Look for a base rate: how often similar events happened in similar time windows. "
    "{floor}"
    "Then write your answer exactly as the user message asks, ending with the final answer in the format "
    "it gives."
)
# Agent 1 only (architect, 25 Oct; seasonal and MiniBench): a research floor.
# Agent2 keeps the plain note, so the per-model Scoreboard compares them on the same questions.
AGENT1_RESEARCH_FLOOR = (
    "Before answering, make at least 3 searches: the latest news on the question, the resolution source "
    "named in the criteria, and a base rate for similar events. "
)


def agent_note(name: str, caps: AgentCaps) -> str:
    """The agent's system note (agent 1 with the research floor)."""
    floor = AGENT1_RESEARCH_FLOOR if name.removeprefix("replay/") == AGENT else ""
    return AGENT_SYSTEM.format(searches=caps.searches, fetches=caps.fetches, floor=floor)


# Set per forecast by main.py: the loop-independent deadline (time.monotonic)
# of the planned wait, and the agent runs of this forecast (private log).
forecast_deadline: contextvars.ContextVar[float | None] = contextvars.ContextVar("forecast_deadline", default=None)
agent_log: contextvars.ContextVar[list | None] = contextvars.ContextVar("agent_log", default=None)


def claude_reserve(model: str) -> float:
    prompt, completion = CLAUDE_PRICES[model.removeprefix("replay/")]
    return (CLAUDE_RESERVE_PROMPT_TOKENS * prompt + CLAUDE_MAX_TOKENS * completion) / 1_000_000


def agent_reserve(seasonal: bool, name: str = AGENT) -> float:
    """The agent's worst case: its token and search caps at Opus 5.5 prices."""
    caps, (prompt, completion) = agent_caps(seasonal, name), CLAUDE_PRICES[OPUS_55]
    return (caps.input_tokens * prompt + caps.output_tokens * completion) / 1_000_000 + caps.searches * AGENT_SEARCH_PRICE


def seasonal_reserve(agents: int, fable: bool = False, opus: bool = False) -> float:
    """One seasonal question's Claude reservation, rounded up to 10 cents:
    agent + agent2 = $4.60; agent + plain Opus = $3.30. With Fable 5.2 (architect,
    12 Nov) + $0.72: $5.24 -> $5.30 (MiniBench $14.70); $3.96 -> $4.00. With the
    seasonal plain Opus (architect, 16 Nov; two agents only) + $0.36: $5.60
    (MiniBench $14.40); $4.88 -> $4.90 without Fable. MiniBench keeps it free.
    Research depth (20 Nov): agent $3.51 + agent2 $2.86 + Fable $0.72 + plain Opus
    $0.36 = $7.45 -> $7.50 (MiniBench $12.50); one agent + Opus + Fable $4.59 -> $4.60
    (MiniBench $10.40)."""
    second = agent_reserve(True, AGENT2) if agents >= 2 else claude_reserve(OPUS_55)
    extra = claude_reserve(FABLE) if fable else 0.0
    if opus and agents >= 2:
        extra += claude_reserve(OPUS_55)
    return math.ceil(round((agent_reserve(True) + second + extra) * 10, 6)) / 10


def agent_seasonal() -> bool:
    """The question in this task is seasonal; unknown -> seasonal (the larger reserve: fail closed)."""
    return question_seasonal.get() is not False


def seconds_left() -> float | None:
    deadline = forecast_deadline.get()
    return None if deadline is None else deadline - time.monotonic()


def claude_cost(model: str, usage: Any) -> float:
    """Dollars for one answered call, from its token usage."""
    prompt, completion = CLAUDE_PRICES[model.removeprefix("replay/")]
    fresh = getattr(usage, "input_tokens", 0) or 0
    written = getattr(usage, "cache_creation_input_tokens", 0) or 0
    read = getattr(usage, "cache_read_input_tokens", 0) or 0
    out = getattr(usage, "output_tokens", 0) or 0
    return ((fresh + 1.25 * written + 0.1 * read) * prompt + out * completion) / 1_000_000


def is_credit_error(error: BaseException | None) -> bool:
    """The Anthropic 'credit balance is too low' error (HTTP 400). Only the
    status and this phrase are looked at; the message is never logged."""
    current, seen = error, 0
    while current is not None and seen < 6:
        if CREDIT_ERROR_TEXT in str(current).lower() and http_status(current) in (400, None):
            return True
        current, seen = current.__cause__ or current.__context__, seen + 1
    return False


# ---------------------------------------------------------------- the billing cycle


def cycle_start(today: date, reset: date | None) -> date | None:
    """The start of the billing cycle `today` is in: the latest day on or
    before today with the reset date's day of month (clamped to short months)."""
    if reset is None:
        return None
    start = _cycle_day(reset, today.year, today.month)
    if start > today:
        year, month = (today.year - 1, 12) if today.month == 1 else (today.year, today.month - 1)
        start = _cycle_day(reset, year, month)
    return start


def _cycle_day(reset: date, year: int, month: int) -> date:
    return date(year, month, min(reset.day, calendar.monthrange(year, month)[1]))


def cycle_end(start: date, reset: date) -> date:
    """The day the next billing cycle starts (the cycle that began on `start`);
    the last cycle ends at the season end instead (architect, 13 Dec)."""
    if start.isoformat() == bot_config.CLAUDE_LAST_CYCLE_START:
        return date.fromisoformat(bot_config.CLAUDE_LAST_CYCLE_END)
    year, month = (start.year + 1, 1) if start.month == 12 else (start.year, start.month + 1)
    return _cycle_day(reset, year, month)


def cycle_budget(start: date | None, default: float) -> float:
    """The cycle's Claude budget: the last cycle's own (architect, 13 Dec), else `default`."""
    if start is not None and start.isoformat() == bot_config.CLAUDE_LAST_CYCLE_START:
        return float(bot_config.CLAUDE_LAST_CYCLE_BUDGET)
    return default


def pace_line(budget: float, start: date, end: date, now: datetime) -> float:
    """The budget x the share of the cycle gone at `now` (UTC midnights)."""
    begin = datetime.combine(start, day_time(), timezone.utc)
    length = (datetime.combine(end, day_time(), timezone.utc) - begin).total_seconds()
    gone = min(max((now - begin).total_seconds(), 0.0), length)
    return budget * gone / length if length > 0 else budget


def pace_mode(spent: float, line: float) -> str:
    """'full', 'paced-1' or 'paced-2' from the cycle spend and the line."""
    gap = spent - line
    if gap > PACE_STEP_2:
        return PACED_2
    if gap > PACE_STEP_1:
        return PACED_1
    return PACE_FULL


def reset_date(text: str | None) -> date | None:
    try:
        return date.fromisoformat(text) if text else None
    except ValueError:
        return None


class ClaudeBudget(SpendGuard):
    """The Claude spend ledger: SpendGuard's days, questions and caps, plus the
    spend per billing cycle and a credit error seen this cycle."""

    # Anthropic bills no request that ended in an API error (5xx, 529 overloaded).
    no_charge_statuses = (*SpendGuard.no_charge_statuses, 500, 502, 503, 504, 529)

    def __init__(self, store: Any, budget: float, reset: date | None, today: date | None = None,
                 lab_store: Any = None) -> None:
        super().__init__(store)
        self.today = today or datetime.now(timezone.utc).date()
        self.reset = reset
        self.cycle = cycle_start(self.today, reset)
        self.budget = cycle_budget(self.cycle, budget)
        self.cycles: dict[str, float] = {k: float(v) for k, v in (self.raw.get("cycles") or {}).items()}
        # The Replay lab's Claude spend per cycle (CLAUDE_LAB_SPEND_PATH; read only). Unreadable -> no Claude.
        self.lab_cycles: dict[str, float] = {}
        self.lab_load_failed = False
        if lab_store is not None:
            try:
                lab = lab_store.load() or {}
                self.lab_cycles = {k: float(v) for k, v in (lab.get("cycles") or {}).items()}
            except Exception:
                self.lab_load_failed = True
                logger.warning("Claude lab spend could not be read")
        self.credit_errors: dict[str, str] = dict(self.raw.get("credit_errors") or {})  # cycle -> day (history)
        # While Claude is off after a credit error: {"since": time, "checked": last test call}.
        self.credit_off: dict[str, str] = dict(self.raw.get("credit_off") or {})
        self.set_daily_cap(CLAUDE_DAILY_CAP, seasonal_reserve(1))
        # The day's Claude spend on MiniBench (or unknown) questions, per UTC day (burst-day rule).
        self.minibench_days: dict[str, float] = {k: float(v) for k, v in (self.raw.get("minibench_days") or {}).items()}
        self.estimates = {m: claude_reserve(m) for m in CLAUDE_PRICES}
        self.agent_stats: dict[tuple, dict] = {}  # (question, agent) -> searches, fetches of the call finishing
        self.agent_off: str | None = None  # set: no agent for the rest of this run
        self.agent_overruns = 0  # agent calls over their reservation this run

    def set_daily_cap(self, dollars: float, seasonal_reserve: float, minibench: float | None = None) -> None:
        """The day cap, and MiniBench's limit: the day cap - one seasonal question's reservation,
        or an explicit limit (two agents, architect 20 Nov: $12.50)."""
        self.daily_cap = dollars
        self.minibench_daily_cap = round(dollars - seasonal_reserve, 2) if minibench is None else round(minibench, 2)

    def final_hours_minibench_limit(self, base: float, seasonal_reserve: float, now: datetime | None = None) -> float:
        """MiniBench's explicit day limit (two agents). In the last 48 hours of a cycle the
        17 Nov rule is unchanged: max(base, today's spend + the dollars left - one seasonal
        reservation), i.e. the raised cap minus the reservation whenever the credit left raises it."""
        if not self.in_final_hours(now):
            return base
        return max(base, round(self.day_spent() + self.dollars_left() - seasonal_reserve, 2))

    def minibench_day_spent(self, day: str | None = None) -> float:
        return self.minibench_days.get(day or utc_day(), 0.0)

    def estimate(self, model: str) -> float:
        name = model.removeprefix("replay/")
        if name in AGENTS:
            return agent_reserve(agent_seasonal(), name)
        return claude_reserve(name) if name in CLAUDE_PRICES else super().estimate(model)

    def note_agent(self, question: str | None, stats: dict, agent: str = AGENT) -> None:
        """The agent call that is about to finish: searches, fetches, pauses,
        tokens, outcome, stop reason, tool error codes (numbers and labels only)."""
        if question is not None:
            self.agent_stats[(question, agent.removeprefix("replay/"))] = stats

    def cycle_spent(self) -> float:
        """This cycle's Claude spend: the live ledger's + the Replay lab's (14 Nov)."""
        if not self.cycle:
            return 0.0
        key = self.cycle.isoformat()
        return self.cycles.get(key, 0.0) + self.lab_cycles.get(key, 0.0)

    def lab_cycle_spent(self) -> float:
        return self.lab_cycles.get(self.cycle.isoformat(), 0.0) if self.cycle else 0.0

    def pacing(self, now: datetime | None = None) -> tuple[str, float, float, float] | None:
        """(mode, cycle spent, line, gap = spent - line); None without a cycle."""
        if self.cycle is None or self.reset is None:
            return None
        spent = self.cycle_spent()
        line = pace_line(self.budget, self.cycle, cycle_end(self.cycle, self.reset), now or datetime.now(timezone.utc))
        return pace_mode(spent, line), spent, line, spent - line

    def fraction_left(self) -> float:
        return (self.budget - self.cycle_spent()) / self.budget if self.budget > 0 else 0.0

    def dollars_left(self) -> float:
        return self.budget - self.cycle_spent()

    def _now(self) -> datetime:
        # Real time, or noon on the given day when the budget was built for another day (tests).
        now = datetime.now(timezone.utc)
        return now if now.date() == self.today else datetime.combine(self.today, day_time(12), timezone.utc)

    def in_final_hours(self, now: datetime | None = None) -> bool:
        """Within the last FINAL_HOURS (48 h) of the billing cycle."""
        if self.cycle is None or self.reset is None:
            return False
        end = datetime.combine(cycle_end(self.cycle, self.reset), day_time(), timezone.utc)
        return timedelta(0) < end - (now or self._now()) <= FINAL_HOURS

    def final_hours_day_cap(self, base: float, now: datetime | None = None) -> float:
        """The UTC day's Claude cap. In the last 48 hours of a cycle (architect,
        17 Nov): max(base, today's Claude spend + the dollars left in the cycle),
        so the expiring credit can be used today; outside them: base, as before.
        Per-question caps, pacing, seasonal-first and the credit-error safety are
        unchanged (the MiniBench limit stays this cap minus one seasonal reservation)."""
        if not self.in_final_hours(now):
            return base
        return max(base, round(self.day_spent() + self.dollars_left(), 2))

    def credit_error_this_cycle(self) -> bool:
        """Claude is off after a credit error (until a test call answers)."""
        return bool(self.credit_off)

    def credit_check_due(self, now: datetime | None = None) -> bool:
        """Off after a credit error, and the last error or test call is an hour old or more."""
        if not self.credit_off:
            return False
        last = _parse_time(self.credit_off.get("checked") or self.credit_off.get("since"))
        return last is None or (now or datetime.now(timezone.utc)) - last >= CREDIT_RECHECK

    def credit_checked(self, answered: bool, now: datetime | None = None) -> None:
        """The hourly test call's result: answered -> Claude back on; else off one more hour."""
        if answered:
            self.credit_off = {}
            logger.info("Claude back on")
        else:
            self.credit_off["checked"] = (now or datetime.now(timezone.utc)).isoformat()
            logger.info("Claude: credit error, test call failed, Claude stays off for 1 hour")

    def finish(self, model: str, succeeded: bool, cost: float | None = None, error: BaseException | None = None,
               timed_out: bool = False, **details: Any) -> None:
        before = self.day_spent()
        super().finish(model, succeeded, cost=cost, error=error, timed_out=timed_out, **details)
        question = current_question_key.get()
        name = model.removeprefix("replay/")
        stats = self.agent_stats.pop((question, name), None) if name in AGENTS else None
        if stats and question in self.questions and self.questions[question].get("calls"):
            self.questions[question]["calls"][-1].update(stats)
        charged = self.day_spent() - before
        if self.cycle is not None:
            key = self.cycle.isoformat()
            self.cycles[key] = self.cycles.get(key, 0.0) + charged
        if question_seasonal.get() is not True:  # MiniBench or unknown (fail closed: counts as MiniBench)
            day = utc_day()
            self.minibench_days[day] = self.minibench_days.get(day, 0.0) + charged
        if not succeeded and is_credit_error(error):
            self.mark_credit_error()

    def mark_credit_error(self, now: datetime | None = None) -> None:
        """No Claude call for the rest of this run (never retried), then off for an
        hour; a test call every hour after that brings Claude back."""
        if self.blocked is None:
            logger.warning("Claude: credit error, Claude off for 1 hour")
        self.blocked = "credit balance too low"
        stamp = (now or datetime.now(timezone.utc)).isoformat()
        if not self.credit_off:
            self.credit_off = {"since": stamp, "checked": stamp}
        if self.cycle is not None:
            self.credit_errors.setdefault(self.cycle.isoformat(), utc_day())

    def snapshot(self) -> dict:
        data = super().snapshot()
        kept = sorted(self.cycles)[-CYCLES_KEPT:]
        data["cycles"] = {k: round(self.cycles[k], 6) for k in kept}
        data["minibench_days"] = {d: round(v, 6) for d, v in sorted(self.minibench_days.items()) if d in data["days"]}
        data["credit_errors"] = {k: v for k, v in self.credit_errors.items() if k in kept or k == (self.cycle and self.cycle.isoformat())}
        data.pop("credit_off", None)
        if self.credit_off:
            data["credit_off"] = dict(self.credit_off)
        return data


def _parse_time(text: str | None) -> datetime | None:
    try:
        parsed = datetime.fromisoformat(str(text))
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def credit_test_call() -> bool:
    """ONE tiny Haiku call (max 5 tokens): True if it answered. Never raises,
    never retried; the error text is never logged."""
    try:
        import anthropic

        client = anthropic.Anthropic(max_retries=0, timeout=30)
        client.messages.create(
            model=HAIKU.removeprefix("anthropic/"), max_tokens=CREDIT_CHECK_MAX_TOKENS,
            messages=[{"role": "user", "content": "Reply OK."}],
        )
        return True
    except Exception:
        return False


def claude_mode(budget: ClaudeBudget | None, api_key: bool = True, now: datetime | None = None) -> tuple[str, str]:
    """(mode, why): 'full', 'low', 'minimal' or 'off' (today's setup)."""
    if budget is None:
        return "off", "frontier lineup off"
    if not api_key:
        return "off", "ANTHROPIC_API_KEY not set"
    if budget.load_failed:
        return "off", "Claude spend ledger could not be read"
    if budget.lab_load_failed:
        return "off", "Claude lab spend could not be read"
    if budget.cycle is None:
        return "off", "billing cycle reset date not set"
    if budget.credit_error_this_cycle():
        return "off", "credit error, a test call every hour"
    left = budget.dollars_left()
    if budget.in_final_hours(now):
        # Last 48 hours of the cycle: no step-down; full until a credit error.
        return "full", f"${left:.2f} of the cycle budget left; last 48 hours of the cycle, full until the credit runs out"
    if left <= 0:
        return "off", "cycle budget used up"
    why = f"${left:.2f} of the cycle budget left"
    if left < STEP_DOWN_MINIMAL:
        return "minimal", why
    if left < STEP_DOWN_LOW:
        return "low", why
    return "full", why


# ---------------------------------------------------------------- one Claude call


def _messages(prompt: Any) -> tuple[str | None, list[dict]]:
    """(system, messages) for the Messages API from a GeneralLlm prompt."""
    if isinstance(prompt, str):
        return None, [{"role": "user", "content": prompt}]
    system, messages = None, []
    for message in prompt:
        role, content = message.get("role"), message.get("content")
        if role == "system":
            system = content if system is None else f"{system}\n\n{content}"
        else:
            messages.append({"role": role, "content": content})
    return system, messages


class _ClaudeCall(GeneralLlm):
    """The model call at the bottom of a Claude ThrottledLlm: one request with
    the official Anthropic SDK (no SDK retries: the chain's backups handle
    failures), adaptive thinking (the models' default), effort high."""

    # True on the agent's fallback chain only: the call gets the planned
    # wait's time left (minus PARSE_MARGIN_SECONDS), not the full 6 minutes.
    deadline_aware = False

    def _request_timeout(self) -> float:
        left = seconds_left() if self.deadline_aware else None
        if left is None:
            return CLAUDE_TIMEOUT_SECONDS
        timeout = min(CLAUDE_TIMEOUT_SECONDS, left - PARSE_MARGIN_SECONDS)
        if timeout < FALLBACK_MIN_SECONDS:
            raise NoAnswer(f"{self.model}: no time left in the planned wait", cost=0.0)
        return timeout

    async def _mockable_direct_call_to_model(self, prompt: Any) -> TextTokenCostResponse:
        import anthropic

        timeout = self._request_timeout()
        system, messages = _messages(prompt)
        request: dict[str, Any] = dict(
            model=self.model.removeprefix("anthropic/"), max_tokens=CLAUDE_MAX_TOKENS,
            output_config={"effort": CLAUDE_EFFORT}, messages=messages,
        )
        if system:
            request["system"] = system
        async with anthropic.AsyncAnthropic(max_retries=0, timeout=timeout) as client:
            response = await client.messages.create(**request)
        text = "".join(block.text for block in response.content if block.type == "text").strip()
        usage = response.usage
        if response.stop_reason == "refusal":
            raise NoAnswer(f"{self.model}: refused", cost=claude_cost(self.model, usage), stop_reason="refusal")
        if response.stop_reason == "max_tokens" or not text:
            raise NoAnswer(f"{self.model}: no answer (stop reason {response.stop_reason})", cost=claude_cost(self.model, usage),
                           stop_reason=response.stop_reason)
        return ClaudeResponse(stop_reason=response.stop_reason,
            data=text, prompt_tokens_used=usage.input_tokens, completion_tokens_used=usage.output_tokens,
            total_tokens_used=usage.input_tokens + usage.output_tokens, model=self.model,
            cost=claude_cost(self.model, usage),
        )


class ClaudeLlm(ThrottledLlm, _ClaudeCall):
    """A Claude slot: pacing, the Claude spend guard and backups (ThrottledLlm)
    around one Anthropic SDK call."""


# ---------------------------------------------------------------- the agent


class AgentTimeout(NoAnswer):
    """The agent ran past its time cap: cancelled, charged its worst case
    (cost None: the reservation), and the plain Opus chain answers."""


def _get(obj: Any, name: str, default: Any = None) -> Any:
    return obj.get(name, default) if isinstance(obj, dict) else getattr(obj, name, default)


@dataclass
class AgentRun:
    """One agent turn (all its requests): counts, URLs and cost. URLs and
    tool error codes go to the private question log only, never stdout."""

    seasonal: bool
    name: str = AGENT
    requests: int = 0
    searches: int = 0
    fetches: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    last_input: int = 0
    token_cost: float = 0.0
    urls_read: list = field(default_factory=list)
    urls_found: list = field(default_factory=list)
    tool_errors: dict = field(default_factory=dict)
    stop: str | None = None
    outcome: str = "running"
    worst_case: bool = False  # charged the reservation (timed out / cut connection)
    seconds: float = 0.0
    texts: list = field(default_factory=list)

    @property
    def caps(self) -> AgentCaps:
        return agent_caps(self.seasonal, self.name)

    @property
    def cost(self) -> float:
        return self.token_cost + self.searches * AGENT_SEARCH_PRICE

    def add(self, response: Any) -> None:
        usage = response.usage
        self.requests += 1
        self.token_cost += claude_cost(OPUS_55, usage)
        tokens_in = sum(_get(usage, k, 0) or 0 for k in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens"))
        self.input_tokens += tokens_in
        self.last_input = tokens_in
        self.output_tokens += _get(usage, "output_tokens", 0) or 0
        searches = fetches = 0
        for block in response.content or []:
            kind = _get(block, "type")
            if kind == "text":
                self.texts.append(_get(block, "text", "") or "")
            elif kind == "web_search_tool_result":
                content = _get(block, "content")
                if isinstance(content, list):
                    searches += 1
                    for hit in content:
                        url = _get(hit, "url")
                        if url and url not in self.urls_found and len(self.urls_found) < 40:
                            self.urls_found.append(url)
                else:
                    self._error("web_search", content)
            elif kind == "web_fetch_tool_result":
                content = _get(block, "content")
                if _get(content, "type") == "web_fetch_result":
                    fetches += 1
                    url = _get(content, "url")
                    if url and url not in self.urls_read:
                        self.urls_read.append(url)
                else:
                    self._error("web_fetch", content)
        # The billed counts come from the API (usage.server_tool_use); the result blocks if it has none.
        server = _get(usage, "server_tool_use")
        self.searches += (_get(server, "web_search_requests", 0) or 0) if server is not None else searches
        self.fetches += (_get(server, "web_fetch_requests", 0) or 0) if server is not None else fetches
        self.stop = _get(response, "stop_reason")

    def _error(self, tool: str, content: Any) -> None:
        key = f"{tool}:{str(_get(content, 'error_code', 'unknown'))[:40]}"
        self.tool_errors[key] = self.tool_errors.get(key, 0) + 1

    def output_left(self) -> int:
        return self.caps.output_tokens - self.output_tokens

    def can_continue(self) -> str | None:
        """Why the next pause_turn continuation may NOT run (None: it may)."""
        caps = self.caps
        if self.requests > AGENT_MAX_CONTINUATIONS:
            return "continuations"
        if self.searches >= caps.searches or self.fetches >= caps.fetches:
            return "tool caps"  # never a max_uses of 0 (a continuation keeps the same tools)
        if self.output_left() < AGENT_MIN_OUTPUT_TOKENS:
            return "output cap"
        prompt, completion = CLAUDE_PRICES[OPUS_55]
        # The next request re-reads at least the last one's context; with the
        # rest of the searches it must still fit the reservation.
        context = self.last_input + self.output_tokens
        nxt = (context * prompt + min(CLAUDE_MAX_TOKENS, self.output_left()) * completion) / 1_000_000
        if self.input_tokens + context > caps.input_tokens \
                or self.cost + nxt + (caps.searches - self.searches) * AGENT_SEARCH_PRICE > agent_reserve(self.seasonal, self.name) + 1e-9:
            return "reservation"
        return None

    def log_entry(self) -> dict:
        """For the private question log (fall26-data): never printed."""
        reserve = agent_reserve(self.seasonal, self.name)
        return {
            "model": self.name, "outcome": self.outcome, "stop_reason": self.stop, "requests": self.requests,
            "searches": self.searches, "fetches": self.fetches, "urls_read": list(self.urls_read),
            "urls_found": list(self.urls_found), "tool_errors": dict(self.tool_errors),
            "input_tokens": self.input_tokens, "output_tokens": self.output_tokens,
            "seconds": round(self.seconds, 1), "cost": round(reserve if self.worst_case else self.cost, 6),
            "usage_cost": round(self.cost, 6), "reserve": round(reserve, 6),
        }


def agent_tools(searches: int, fetches: int) -> list[dict]:
    return [
        {"type": AGENT_SEARCH_TOOL, "name": "web_search", "max_uses": searches,
         "blocked_domains": list(AGENT_BLOCKED_DOMAINS)},
        {"type": AGENT_FETCH_TOOL, "name": "web_fetch", "max_uses": fetches,
         "max_content_tokens": AGENT_FETCH_MAX_CONTENT_TOKENS, "blocked_domains": list(AGENT_BLOCKED_DOMAINS)},
    ]


class _AgentCall(GeneralLlm):
    """The agent at the bottom of its ThrottledLlm: Opus 5.5 (effort high) with
    web_search + web_fetch and the same prompt as a plain Opus slot (question,
    criteria, fine print, dates, the research dossier and the answer format).
    pause_turn: the paused content goes back as-is (same tools, max_uses =
    what is left), at most AGENT_MAX_CONTINUATIONS times. A 7-minute cap (less
    if the planned wait has less left, keeping AGENT_FALLBACK_SECONDS for the
    fallback) cancels it. Any failure: the plain Opus chain (its backup)."""

    def _time_cap(self) -> float:
        left = seconds_left()
        cap = AGENT_TIMEOUT_SECONDS if left is None else min(AGENT_TIMEOUT_SECONDS, left - AGENT_FALLBACK_SECONDS)
        if cap < AGENT_MIN_SECONDS:
            raise NoAnswer(f"{self.model}: not enough time for the agent", cost=0.0)
        return cap

    async def _mockable_direct_call_to_model(self, prompt: Any) -> TextTokenCostResponse:
        run = AgentRun(seasonal=agent_seasonal(), name=self.model.removeprefix("replay/"))
        cap = self._time_cap()
        started = time.monotonic()
        budget = getattr(self, "_spend", None)
        try:
            return await asyncio.wait_for(self._turn(prompt, run, cap), cap)
        except asyncio.TimeoutError:
            run.outcome, run.worst_case = "timed out", True
            raise AgentTimeout(f"{self.model}: over its time cap") from None
        finally:
            run.seconds = time.monotonic() - started
            if run.outcome == "running":
                run.outcome = "failed"
            entries = agent_log.get()
            if entries is not None:
                entries.append(run.log_entry())
            if isinstance(budget, ClaudeBudget):
                budget.note_agent(current_question_key.get(), {
                    "searches": run.searches, "fetches": run.fetches, "pauses": max(0, run.requests - 1),
                    "outcome": run.outcome[:60], "stop_reason": str(run.stop)[:20], "tool_errors": dict(run.tool_errors),
                    "input_tokens": run.input_tokens, "output_tokens": run.output_tokens}, run.name)
                if run.cost > agent_reserve(run.seasonal, run.name) + 1e-9:
                    # Fail closed: an agent over its reservation switches the agent off for this run.
                    logger.warning(f"Question {current_question_key.get()}: agent over its reservation "
                                   f"(${run.cost:.4f}); agent off for this run")
                    budget.agent_off = "over its reservation"
                    budget.agent_overruns += 1

    async def _turn(self, prompt: Any, run: AgentRun, cap: float) -> TextTokenCostResponse:
        import anthropic

        caps = run.caps
        system, messages = _messages(prompt)
        note = agent_note(run.name, caps)
        request: dict[str, Any] = dict(
            model=OPUS_55.removeprefix("anthropic/"), output_config={"effort": CLAUDE_EFFORT},
            system=note if not system else f"{note}\n\n{system}",
        )
        async with anthropic.AsyncAnthropic(max_retries=0, timeout=cap) as client:
            while True:
                try:
                    response = await client.messages.create(
                        **request, messages=messages, max_tokens=min(CLAUDE_MAX_TOKENS, run.output_left()),
                        tools=agent_tools(caps.searches - run.searches, caps.fetches - run.fetches),
                    )
                except Exception as e:
                    if run.requests == 0:
                        raise  # the first request: charged as any Claude call (400-429, 5xx: $0)
                    # A continuation failed: the earlier requests were billed; a
                    # timeout or cut connection: the worst case, as any Claude call.
                    status = http_status(e)
                    no_charge = status is not None and status in ClaudeBudget.no_charge_statuses
                    run.worst_case = not no_charge
                    raise NoAnswer(f"{self.model}: continuation failed ({type(e).__name__})",
                                   cost=run.cost if no_charge else None) from e
                run.add(response)
                if run.stop != "pause_turn":
                    break
                why = run.can_continue()
                if why is not None:
                    run.outcome = f"paused, not continued ({why})"
                    raise NoAnswer(f"{self.model}: {run.outcome}", cost=run.cost)
                # The same turn goes on: the paused content back as-is, no new user message.
                last = messages[-1]
                if last.get("role") == "assistant":
                    messages = [*messages[:-1], {"role": "assistant", "content": [*last["content"], *response.content]}]
                else:
                    messages = [*messages, {"role": "assistant", "content": list(response.content)}]
        text = "".join(run.texts).strip()
        if run.stop == "refusal":
            run.outcome = "refused"
            raise NoAnswer(f"{self.model}: refused", cost=run.cost)
        if run.stop != "end_turn" or not text:
            run.outcome = f"no answer ({run.stop})"
            raise NoAnswer(f"{self.model}: no answer (stop reason {run.stop})", cost=run.cost)
        run.outcome = "answered"
        return ClaudeResponse(
            stop_reason=run.stop, data=text, prompt_tokens_used=run.input_tokens, completion_tokens_used=run.output_tokens,
            total_tokens_used=run.input_tokens + run.output_tokens, model=self.model, cost=run.cost,
        )


class AgentLlm(ThrottledLlm, _AgentCall):
    """The agent slot: pacing and the Claude spend guard (ThrottledLlm) around
    one agent turn; its backup is the plain Opus chain (any failure)."""


# ---------------------------------------------------------------- the planner


@dataclass
class FrontierPlanner(bot_config.GeminiPool):
    """Today's Gemini pool (free Flash, paid-Flash fallback, Nemotron backup)
    with Claude and GPT slots in front, by claude_mode."""

    claude: ClaudeBudget | None = None
    mode: str = "off"
    mode_reason: str = "not started"
    gpt_allowed: bool = False
    gpt_enabled: bool = field(default_factory=lambda: bot_config.FRONTIER_GPT_ENABLED)
    agent_enabled: bool = field(default_factory=lambda: bot_config.FRONTIER_AGENT_ENABLED)
    seasonal_agents: int = field(default_factory=lambda: bot_config.FRONTIER_SEASONAL_AGENTS)
    fable_enabled: bool = field(default_factory=lambda: bot_config.FRONTIER_FABLE_ENABLED)
    seasonal_opus_enabled: bool = field(default_factory=lambda: bot_config.FRONTIER_SEASONAL_OPUS_ENABLED)
    # The hourly test call after a credit error (None: credit_test_call; tests and the rehearsal swap in a fake).
    credit_test: Any = None
    # The class and model-name prefix of the Claude and GPT slots (the
    # rehearsal swaps in recorded replies: ReplayChainLlm, "replay/").
    claude_llm_class: type = ClaudeLlm
    gpt_llm_class: type = ThrottledLlm
    agent_llm_class: type = AgentLlm
    model_prefix: str = ""
    claude_pacer: RequestPacer = field(default_factory=lambda: RequestPacer(CLAUDE_REQUESTS_PER_MINUTE))
    gpt_pacer: RequestPacer = field(default_factory=lambda: RequestPacer(600))
    # Calls already in the ledgers when the run started (frontier_report counts the rest).
    calls_before: dict = field(default_factory=dict)
    pace: str = PACE_FULL  # this run's pacing mode (full Claude mode with the agent only)
    minibench_questions: set = field(default_factory=set)  # this run's MiniBench question keys (burst-day rule)
    # Paid Flash only when Claude can't help (architect, 17 Nov): main.py sets this
    # per question before plan(): True when it closes within the 45-min emergency window.
    paid_window: bool = False

    def start_run(self, key_left: float | None, api_key: bool | None = None) -> str:
        """Once per run, before forecasting: this run's mode and GPT."""
        self.calls_before = {
            (provider, q): len(e.get("calls", []))
            for provider, guard in (("Anthropic", self.claude), ("OpenRouter", self.spend)) if guard is not None
            for q, e in guard.questions.items()
        }
        has_key = bool(os.getenv("ANTHROPIC_API_KEY")) if api_key is None else api_key
        if has_key and self.claude is not None and not self.claude.load_failed and self.claude.credit_check_due():
            self.claude.credit_checked(bool((self.credit_test or credit_test_call)()))  # ONE test call; answered -> back on
        self.mode, self.mode_reason = claude_mode(self.claude, has_key)
        self.gpt_allowed = (
            self.gpt_enabled and self.mode != "off" and self.spend is not None and self.spend.blocked is None
            and key_left is not None and key_left >= GPT_MIN_KEY_LEFT
        )
        why = "switched off" if not self.gpt_enabled else ("frontier off" if self.mode == "off" else "key under $2 left or unknown")
        gpt = "on" if self.gpt_allowed else f"off ({why})"
        line = f"Frontier lineup: {self.mode} ({self.mode_reason}); GPT-5.6 Sol {gpt}"
        self.pace = PACE_FULL
        fable = self.fable_enabled and self.mode == "full"  # its $0.72 joins the seasonal reservation
        opus = self.seasonal_opus_enabled and self.mode == "full"  # 16 Nov: its $0.36 too (two agents)
        if self.agent_enabled:
            line += f"; agent {'on' if self.mode == 'full' else 'off (' + self.mode + ' mode)'}"
            pacing = self.claude.pacing() if self.mode == "full" and self.claude is not None else None
            if pacing is not None:
                self.pace = pacing[0]
                line += f"; pacing {self.pace}"  # the mode name only (public log)
            if self.seasonal_agents >= 2 and self.claude is not None:
                # $25 (20 Nov; was $20); MiniBench an explicit $12.50 (not cap minus reservation).
                # Last 48 hours of a cycle (17 Nov): max($25, today's spend + the cycle's dollars left);
                # MiniBench max($12.50, today's spend + dollars left - one seasonal reservation).
                reserve = seasonal_reserve(2, fable, opus)
                self.claude.set_daily_cap(self.claude.final_hours_day_cap(CLAUDE_DAILY_CAP_TWO_AGENTS), reserve,
                                          self.claude.final_hours_minibench_limit(CLAUDE_MINIBENCH_DAY_LIMIT_TWO_AGENTS, reserve))
                line += "; 2 seasonal agents"
            elif self.claude is not None:
                # $15: MiniBench $10.40 (20 Nov; was $11.00); last 48 hours: max($15, today's spend + dollars left)
                self.claude.set_daily_cap(self.claude.final_hours_day_cap(CLAUDE_DAILY_CAP), seasonal_reserve(1, fable))
            base_cap = CLAUDE_DAILY_CAP_TWO_AGENTS if self.seasonal_agents >= 2 else CLAUDE_DAILY_CAP
            if self.claude is not None and self.claude.daily_cap is not None and self.claude.daily_cap > base_cap + 1e-9:
                line += f"; day cap ${self.claude.daily_cap:.2f} (last 48 hours)"
        if self.fable_enabled:
            line += f"; Fable 5.2 {'on' if self.mode == 'full' else 'off (' + self.mode + ' mode)'}"
        if self.seasonal_opus_enabled and self.agent_enabled and self.seasonal_agents >= 2:
            line += f"; seasonal plain Opus {'on' if self.mode == 'full' else 'off (' + self.mode + ' mode)'}"
        return line

    def _claude_chain(self, model: str, deadline_aware: bool = False) -> ThrottledLlm:
        llm: ThrottledLlm | None = None
        for name in reversed([model, *CLAUDE_BACKUPS.get(model, [])]):
            llm = self.claude_llm_class(
                model=self.model_prefix + name, pacer=self.claude_pacer, backup=llm, spend=self.claude,
                temperature=None, timeout=CLAUDE_TIMEOUT_SECONDS, allowed_tries=1, spend_backups=True,
            )
            if deadline_aware:
                llm.deadline_aware = True  # the agent's fallback: only the planned wait's time left
        assert llm is not None
        return llm

    def _agent_chain(self, name: str = AGENT) -> ThrottledLlm:
        # Any agent failure (time cap, tool or request error, no answer, a cap
        # refusal): its own plain Opus chain, with the time the planned wait has left.
        return self.agent_llm_class(
            model=self.model_prefix + name, pacer=self.claude_pacer, backup=self._claude_chain(OPUS_55, deadline_aware=True),
            spend=self.claude, temperature=None, timeout=AGENT_TIMEOUT_SECONDS, allowed_tries=1,
            spend_backups=True, backup_on_any_error=True,
        )

    def _fable_chain(self) -> ThrottledLlm:
        # No backup and one try: a failure, a refusal or a cap refusal skips Fable.
        return self.claude_llm_class(
            model=self.model_prefix + FABLE, pacer=self.claude_pacer, backup=None, spend=self.claude,
            temperature=None, timeout=CLAUDE_TIMEOUT_SECONDS, allowed_tries=1,
        )

    def _add_seasonal_opus(self, question: str | None) -> bool:
        """Plain Opus 5.5 next to the two seasonal agents (architect, 16 Nov; full
        mode). The question cap rises by its reservation; refused (day or question
        cap): skipped, cap as before."""
        if not (self.seasonal_opus_enabled and self.mode == "full" and self.claude is not None):
            return False
        before = self.claude.caps.get(question)
        if before is None:
            return False
        self.claude.set_cap(question, round(before + claude_reserve(OPUS_55), 2))
        if self._claude_ok(OPUS_55):
            return True
        self.claude.set_cap(question, before)
        return False

    def _add_fable(self, question: str | None, seasonal: bool, claude_models: list[str]) -> bool:
        """Fable 5.2 as an extra Claude voice (full mode only): seasonal next to
        the agents; MiniBench where plain Opus runs (the busy-day rules: Fable
        follows the plain-Opus limits). The question cap rises by Fable's
        reservation; refused (day or question cap): skipped, cap as before."""
        if not (self.fable_enabled and self.mode == "full" and self.claude is not None):
            return False
        if not seasonal and OPUS_55 not in claude_models:
            return False
        before = self.claude.caps.get(question)
        if before is None:
            return False
        self.claude.set_cap(question, round(before + claude_reserve(FABLE), 2))
        if self._claude_ok(FABLE):
            return True
        self.claude.set_cap(question, before)
        return False

    def _agent_on(self) -> bool:
        # Full mode only: in "low" / "minimal" the single Claude slot is plain Opus (the cheaper one).
        return self.agent_enabled and self.mode == "full" and self.claude is not None and self.claude.agent_off is None

    def referee_llm(self) -> ThrottledLlm | None:
        """The referee shadow (shadow.py): Opus 5.5, effort high, through the
        Claude budget (day, MiniBench $14.70, question and cycle caps); one try, no
        backups (a cap refusal = no referee). None while Claude is off or blocked."""
        if self.claude is None or not self._frontier_on():
            return None
        question = current_question_key.get()
        if question not in self.claude.caps:  # plan() sets it; fail closed to the question kind's cap
            self.claude.set_cap(question, CLAUDE_SEASONAL_QUESTION_CAP if question_seasonal.get() is True else CLAUDE_MINIBENCH_QUESTION_CAP)
        return self.claude_llm_class(
            model=self.model_prefix + OPUS_55, pacer=self.claude_pacer, backup=None, spend=self.claude,
            temperature=None, timeout=CLAUDE_TIMEOUT_SECONDS, allowed_tries=1,
        )

    def _gpt_chain(self) -> ThrottledLlm:
        # Any GPT failure: this slot goes to the Flash chain (never the reserve).
        return self.gpt_llm_class(
            model=self.model_prefix + GPT_SOL, pacer=self.gpt_pacer, backup=self.unplanned_forecaster(),
            spend=self.spend, temperature=None, timeout=GPT_TIMEOUT_SECONDS, allowed_tries=1,
            extra_body=bot_config.HIGH_REASONING, backup_on_any_error=True,
        )

    def _minibench_burst(self) -> bool:
        """MiniBench's OWN Claude spend today has reached $5, or the whole day's
        has reached $10 (architect, 3 Nov). Both count running MiniBench
        reservations; running seasonal ones don't take the MiniBench agent away.
        Never in the last 48 hours of a cycle (architect, 16 Nov): there the
        $14.70 MiniBench day limit and the $20 day cap decide."""
        assert self.claude is not None
        if self.claude.in_final_hours():
            return False
        running = sum(v for q, v in self.claude.in_flight.items() if q in self.minibench_questions)
        return (self.claude.minibench_day_spent() + running >= CLAUDE_MINIBENCH_AGENT_DAY_LIMIT - 1e-9
                or self.claude.day_spent() + running >= CLAUDE_MINIBENCH_AGENT_WHOLE_DAY_LIMIT - 1e-9)

    def _claude_ok(self, model: str) -> bool:
        return self.claude is not None and self.claude.refusal(self.model_prefix + model) is None

    def _todays_setup(self) -> None:
        """Paid Flash as today: until a question has 3 real forecasts."""
        if self.spend is not None:
            self.spend.forecast_target = bot_config.PAID_FLASH_TARGET_FORECASTS

    def _frontier_on(self) -> bool:
        return self.mode != "off" and not (self.claude is not None and self.claude.blocked)

    def _note_paid(self, reason: str) -> None:
        """The paid-Flash decision for this question (a word, public log)."""
        if self.paid_flash is not None:
            self.last_plan["paid_flash"] = reason

    def plan(self, seasonal: bool, only_model: str | None = None, binary: bool = True, limit: int | None = None) -> list[ThrottledLlm]:
        if only_model or not self._frontier_on():
            self._todays_setup()
            plan = super().plan(seasonal, only_model=only_model, binary=binary, limit=limit)
            self._note_paid(PAID_NO_CLAUDE)  # (a) Claude off, credit error
            return plan
        question = current_question_key.get()
        assert self.claude is not None
        self.claude.set_cap(question, CLAUDE_SEASONAL_QUESTION_CAP if seasonal else CLAUDE_MINIBENCH_QUESTION_CAP)
        slots = list(MODE_SLOTS[self.mode][0 if seasonal else 1])
        # Pacing: paced-1 and paced-2 drop the MiniBench agent (plain Opus + Flash x2);
        # so does a burst day from $5 of the MiniBench day limit.
        if not seasonal:
            self.minibench_questions.add(question)
        burst = not seasonal and self._minibench_burst()
        agent = self._agent_on() and (seasonal or (self.pace == PACE_FULL and not burst))
        if agent:
            # The agent replaces one Opus slot; the question cap rises while it runs.
            # Its reservation follows the question kind (main.py sets the same value).
            question_seasonal.set(seasonal)
            # paced-2 drops agent2: agent + plain Opus.
            two = seasonal and self.seasonal_agents >= 2 and self.pace != PACED_2
            self.claude.set_cap(question, AGENT2_SEASONAL_QUESTION_CAP if two else
                                AGENT_SEASONAL_QUESTION_CAP if seasonal else AGENT_MINIBENCH_QUESTION_CAP)
            agent = self._claude_ok(AGENT)
            if agent:
                # Agent + plain Opus 5.5 (+ Flash x2 below); two seasonal agents: agent2 replaces plain Opus.
                second = AGENT2 if two and self._claude_ok(AGENT2) else OPUS_55
                if two and second == OPUS_55:
                    self.claude.set_cap(question, AGENT_SEASONAL_QUESTION_CAP)
                slots = [AGENT, second]
                if second == AGENT2 and self._add_seasonal_opus(question):
                    slots.append(OPUS_55)
            else:  # refused (e.g. the day cap): plain Opus slots and caps, as without the agent
                self.claude.set_cap(question, CLAUDE_SEASONAL_QUESTION_CAP if seasonal else CLAUDE_MINIBENCH_QUESTION_CAP)
        # A slot whose model a cap refuses now is left out (its backups may still fit).
        claude_models = [m for m in slots if self._claude_ok(m)]
        if self._add_fable(question, seasonal, claude_models):
            claude_models.append(FABLE)
        gpt = False
        if seasonal and self.gpt_allowed and self.spend is not None:
            self.spend.set_cap(question, OPENROUTER_SEASONAL_QUESTION_CAP)
            gpt = self.spend.refusal(self.model_prefix + GPT_SOL) is None
        if not claude_models and not gpt:
            # No Claude slot for this question: today's setup.
            self._todays_setup()
            self.last_plan = {"frontier": self.mode, "claude": [], "reason": "no Claude slot: today's setup"}
            plan = super().plan(seasonal, binary=binary)
            self.last_plan.update(frontier=self.mode, claude=[])
            self._note_paid(PAID_NO_CLAUDE)  # (a) every Claude slot refused (caps)
            return plan
        # At most 2 Flash, no top-ups. Paid Flash only when Claude can't help
        # (architect, 17 Nov): with a Claude forecast planned the Flash slots are
        # free only (no paid tail, no paid slots), unless the question closes within
        # the 45-min window (c). If every Claude slot then gives nothing readable,
        # main.py's quick forecast may use paid Flash (b).
        skip_paid = bool(claude_models) and not self.paid_window
        self.paid_skip = skip_paid
        try:
            flash = super().plan(seasonal, binary=binary, limit=FLASH_FORECASTS)
            if self.spend is not None:
                self.spend.forecast_target = None
                if gpt:
                    # After the pool set its $0.10: GPT + paid Flash share $0.30 per seasonal question.
                    self.spend.set_cap(question, OPENROUTER_SEASONAL_QUESTION_CAP)
            claude_chains = [self._agent_chain(m) if m in AGENTS else self._fable_chain() if m == FABLE else self._claude_chain(m)
                             for m in claude_models]
            chains = claude_chains + ([self._gpt_chain()] if gpt else []) + flash
        finally:
            self.paid_skip = False
        self.last_plan.update(frontier=self.mode, claude=claude_models, gpt=gpt, flash=len(flash), count=len(chains))
        self._note_paid(PAID_SKIPPED if skip_paid else PAID_WINDOW if claude_models else PAID_NO_CLAUDE)
        if self.agent_enabled:
            self.last_plan["agent"] = AGENT in claude_models
            self.last_plan["pace"] = self.pace
            if burst:
                self.last_plan["burst"] = True
        if self.fable_enabled:
            self.last_plan["fable"] = FABLE in claude_models
        if self.seasonal_opus_enabled and seasonal:
            self.last_plan["seasonal_opus"] = AGENT2 in claude_models and OPUS_55 in claude_models
        return chains

    def round2(self, seasonal: bool, used_models: list[str]) -> list[ThrottledLlm]:
        # Frontier: the planned forecasts only, no round 2 (Flash never outvotes Claude).
        if self._frontier_on():
            return []
        return super().round2(seasonal, used_models)

    def save(self) -> None:
        super().save()
        if self.claude is not None:
            self.claude.save()


def agent_overrun_alert(planner: FrontierPlanner, notify: Any, today: str | None = None) -> bool:
    """After a run: an agent call over its reservation (the agent was switched
    off for the rest of the run) opens an alert issue, once a UTC day."""
    claude = planner.claude
    if claude is None or not claude.agent_overruns:
        return False
    _alert(claude, "agent-overrun", today or utc_day(), notify, "agent call over its reservation",
           f"{claude.agent_overruns} agent call(s) this run cost more than the reservation (${agent_reserve(True):.2f} "
           f"seasonal, ${agent_reserve(False):.2f} MiniBench); the agent was switched off for the rest of the run. "
           "Each call is charged in full. Check the Frontier lineup table of the run.")
    return True


def frontier_report(planner: FrontierPlanner) -> str:
    """Per-model calls, output tokens, seconds and dollars this run (Anthropic
    and OpenRouter apart), and $ per question. Numbers only (public log)."""
    rows: dict[tuple[str, str], dict] = {}
    per_question: dict[tuple[str, str], float] = {}
    for provider, guard in (("Anthropic", planner.claude), ("OpenRouter", planner.spend)):
        if guard is None:
            continue
        for question, entry in guard.questions.items():
            for call in entry.get("calls", [])[planner.calls_before.get((provider, question), 0):]:
                # The paid shadows (gpt_shadow.py, kimi_shadow.py) are counted apart from paid Flash: own rows and $.
                shadow = {"gpt": "GPT shadow", "kimi": "Kimi shadow"}.get(call.get("shadow")) if provider == "OpenRouter" else None
                where = f"OpenRouter ({shadow})" if shadow else provider
                row = rows.setdefault((where, call["model"]), {"calls": 0, "ok": 0, "tokens": [], "seconds": [], "dollars": 0.0, "failed": []})
                row["calls"] += 1
                row["ok"] += bool(call.get("ok"))
                row["dollars"] += call.get("charged", 0.0)
                if call.get("output_tokens"):
                    row["tokens"].append(call["output_tokens"])
                if call.get("seconds") is not None:
                    row["seconds"].append(call["seconds"])
                if not call.get("ok"):
                    row["failed"].append(str(call.get("http_status", "?")))
                per_question[(where, question)] = per_question.get((where, question), 0.0) + call.get("charged", 0.0)
    lines = ["| Provider | Model | Calls | Answered | Output tokens (max) | Seconds (max) | Over 6 min | $ | Failed (HTTP) |",
             "|---|---|---|---|---|---|---|---|---|"]
    for (provider, model), r in sorted(rows.items()):
        tokens = f"{sum(r['tokens']) // max(1, len(r['tokens'])):,} ({max(r['tokens']):,})" if r["tokens"] else "-"
        secs = f"{sum(r['seconds']) / len(r['seconds']):.0f} ({max(r['seconds']):.0f})" if r["seconds"] else "-"
        slow = sum(s > 360 for s in r["seconds"])
        lines.append(f"| {provider} | {model} | {r['calls']} | {r['ok']} | {tokens} | {secs} | {slow or '-'} | ${r['dollars']:.4f} | {', '.join(r['failed']) or '-'} |")
    lines += ["", "| Provider | Question | $ |", "|---|---|---|"]
    lines += [f"| {p} | {q} | ${d:.4f} |" for (p, q), d in sorted(per_question.items())]
    claude_calls = [(question, call) for question, entry in (planner.claude.questions.items() if planner.claude else [])
                    for call in entry.get("calls", [])[planner.calls_before.get(("Anthropic", question), 0):]]
    if claude_calls:
        # Each Claude call (numbers and API labels only).
        lines += ["", "| Question | Claude call | Seconds | Input tokens | Output tokens | $ | Stop reason | HTTP |",
                  "|---|---|---|---|---|---|---|---|"]
        for question, c in claude_calls:
            secs = c.get("seconds")
            lines.append(f"| {question} | {c['model'].removeprefix('anthropic/')} | "
                         f"{'-' if secs is None else f'{secs:.0f}'}{' **over 6 min**' if (secs or 0) > 360 else ''} | "
                         f"{c.get('input_tokens') or '-'} | {c.get('output_tokens') or '-'} | ${c.get('charged', 0.0):.4f} | "
                         f"{c.get('stop_reason') or '-'} | {c.get('http_status') or '-'} |")
    agent = [call for question, entry in (planner.claude.questions.items() if planner.claude else [])
             for call in entry.get("calls", [])[planner.calls_before.get(("Anthropic", question), 0):] if "searches" in call]
    if agent:
        # The agent (numbers only: no URLs, no research).
        secs = [c["seconds"] for c in agent if c.get("seconds") is not None]
        lines += ["", "| Agent calls | Answered | Searches | Fetches | Seconds (max) | $ |", "|---|---|---|---|---|---|",
                  f"| {len(agent)} | {sum(bool(c.get('ok')) for c in agent)} | {sum(c.get('searches') or 0 for c in agent)} | "
                  f"{sum(c.get('fetches') or 0 for c in agent)} | "
                  f"{(f'{sum(secs) / len(secs):.0f} ({max(secs):.0f})') if secs else '-'} | "
                  f"${sum(c.get('charged', 0.0) for c in agent):.4f} |"]
        lines += ["", "| Agent call | Seconds | Input tokens | Output tokens | $ | Searches | Fetches | Pauses | Outcome | Tool errors |",
                  "|---|---|---|---|---|---|---|---|---|---|"]
        for c in agent:
            inputs = c.get("input_tokens") or 0
            errors = ", ".join(f"{k} x{v}" for k, v in (c.get("tool_errors") or {}).items()) or "-"
            lines.append(f"| {c['model'].removeprefix('anthropic/')} | {c.get('seconds', '-')} | "
                         f"{inputs}{' **over 150k**' if inputs > 150_000 else ''} | {c.get('output_tokens') or '-'} | "
                         f"${c.get('charged', 0.0):.4f} | {c.get('searches', 0)} | {c.get('fetches', 0)} | "
                         f"{c.get('pauses', 0)} | {c.get('outcome', '-')} | {errors} |")
    return "\n".join(lines)


def _frontier_pool(store, spend: SpendGuard | None, claude: ClaudeBudget | None, llm_class: type = ThrottledLlm) -> FrontierPlanner:  # type: ignore[no-untyped-def]
    base = bot_config._gemini_pool(store, llm_class=llm_class)
    planner = FrontierPlanner(
        ledger=base.ledger, pacers=base.pacers, nemotron=base.nemotron, llm_class=llm_class, claude=claude,
    )
    if spend is not None:
        bot_config.enable_paid_flash(planner, spend, llm_class=llm_class)
    return planner
