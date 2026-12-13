"""
Frontier lineup rehearsal (architect, 21 Oct; PR 2, second version). The REAL
frontier planner, spend guards and bot code with recorded replies: 0 model
calls, $0, nothing submitted, every ledger in memory.

A. Full mode: seasonal (4 types) = Opus 5.5 x2 + Flash x2; MiniBench = Opus 5.5
   + Flash x2; no round 2 even when they disagree; never more than 2 Flash;
   Claude <= $1.50 / $0.60 per question.
B. Under $12 of the cycle budget left: seasonal Opus x1; MiniBench Opus x1.
C. Under $5 left: seasonal Opus x1; MiniBench no Claude (today's setup).
D. "Credit balance too low": never retried, no Claude backup tried, no more
   Claude this run; every question still forecast; the next run: today's setup.
E. GPT switched on and failing: its slot goes to the Flash chain, never retried.
F. The Claude day at $14.50: no call takes it over $15; a refused Opus slot
   passes to a backup that fits (Haiku).
G. The Claude ledger can't be read: no Claude (today's setup).
H. GPT switched on, the OpenRouter key under $2 left: no GPT.
I. Timing: Opus calls slower than the planned-forecast wait are cut; the
   question is still forecast with the Flash ones.
J. Every free Flash call answers 503: paid Flash fills both Flash slots,
   although the Opus forecasts are in.
X. Aggregation claude_first (aggregation.py; built OFF, set for the phase only):
   seasonal 4 types = Opus x2 + Flash x2 -> only the 2 Opus combined (Flash saved,
   not combined); MiniBench 1 Claude + Flash x2 -> every forecast, as now.
Y. claude_first with two seasonal agents: seasonal agent + agent2 only; MiniBench
   agent + plain Opus only. A (the live default, "all"): every forecast combined.
LC1-LC5 (architect, 13 Dec). The last cycle (from 18 Dec: budget = the confirmed grant,
   pacing line to 7 Jan 00:00 UTC): on the line full; line + $15 / + $25 the usual
   paced steps; 3 Jan with $10 left the $12 step-down; 5 Jan (last 48 h) full, day cap
   max($25, today's spend + the dollars left).
R. A burst of 40 MiniBench questions on a Claude day at $8: MiniBench stops
   using Claude at $9 (reservations included); a seasonal question in the same
   run still gets both Opus slots; the day stays under $15.

The agent (PR 4; the real agent code, the Anthropic client swapped for
recorded replies with tool results; FRONTIER_AGENT_ENABLED is pinned off for A-J):
K. Full agent path: seasonal and MiniBench = agent + Opus 5.5 + Flash x2;
   pause_turn continued; searches / fetches / URLs in the private log;
   Claude <= $3.60 / $1.60 per question.
L. Agent past its 7-minute cap (1:100 clock): cancelled, charged its worst
   case, the plain Opus fallback answers inside the planned wait; the 4
   seasonal agents' reservations ($9.12) keep MiniBench to today's setup.
L2. Agent and plain Opus both too slow: every question still forecast (Flash).
M. Tool failures (search unavailable, page not reachable): counted, answer kept.
N. One search and one fetch left at a pause: the continuation gets max_uses 1.
N2. Every search and fetch used at a pause: not continued, plain Opus answers.
O. Credit error on the agent: never retried, no fallback, no more Claude.
P. A question already near its cap: the agent is refused; seasonal plain Opus
   (or Haiku) within $1.50; MiniBench with no Claude room: today's setup.
Q. The Claude day at $14.00: no seasonal agent ($3.51 would pass $15; 20 Nov): plain
   Opus; MiniBench no Claude (the day is over its $12 limit: $15 - $3).
T. Free Flash quota at 0 with Claude on: the 2 Flash slots are paid Flash
   (within $0.10 a question). T2: a paid day at $0.98: the $1.00 cap refuses
   them. T3: at $0.48: seasonal and MiniBench paid (MiniBench limit $1.00
   since 3 Nov; was $0.50).
S. Two seasonal agents (FRONTIER_SEASONAL_AGENTS = 2, set for the phase only):
   seasonal = agent + agent2 + Flash x2 (caps 8/3 and 4/2), MiniBench as K;
   question cap $7.10 (20 Nov), Claude day cap $20.
S2. Both seasonal agents past their 7-minute cap: both cancelled at their
   worst case, each one's own Opus fallback answers inside the planned wait.
V. A burst of 60 MiniBench questions from a $0 Claude day (architect, 2 Nov;
   2 per live run, 30 runs, one ledger): the agent until the day reaches $5,
   then plain Opus + Flash x2; every
   MiniBench question keeps a Claude forecast and MiniBench stays under its
   limit; a seasonal question after the burst still gets both agents.
W. A heavy seasonal day (architect, 3 Nov): the Claude day at $11.00 from
   seasonal questions, then 40 MiniBench questions (2 per run, 20 runs): no
   MiniBench agent (the whole day is past $10), plain Opus until MiniBench's explicit
   $12.50 limit (20 Nov; the day cap is $25), then Flash only; every question submitted;
   a seasonal question after the burst still gets both agents.
U1. Pacing paced-1 (cycle spend $15 over the line): seasonal unchanged,
   MiniBench plain Opus + Flash x2. U2. paced-2 ($25 over): seasonal agent +
   plain Opus + Flash x2 (no agent2), MiniBench as U1; the day cap stays $20.
Z. Plain Fable 5.2 (architect, 12 Nov; the live switch is pinned off for the
   other phases): seasonal = agent + agent2 + Fable + Flash x2, MiniBench =
   agent + plain Opus + Fable + Flash x2; Fable requests send no thinking and no
   tool_choice; question caps raised by $0.72. Z2. Fable refuses every request:
   skipped (one request, no retry, no backup), every question still submitted.
   Z3. One MiniBench question on a $11 day: plain Opus + Fable (no agent).
   MiniBench day limit $12.90 with Fable (20 Nov; $13.60 without).

Prints a report; exits 1 if a check fails.

    poetry run python frontier_rehearsal.py
"""
from __future__ import annotations

import asyncio
import os
import sys
from datetime import date, datetime, timedelta, timezone
from typing import Any

from forecasting_tools import BinaryQuestion, DiscreteQuestion, MultipleChoiceQuestion, NumericQuestion

import litellm

import bot_config
import frontier
import main
from frontier import AGENT, AGENT2, FABLE, GPT_SOL, HAIKU, OPUS_5, OPUS_55, ClaudeBudget, FrontierPlanner
from gemini_budget import MemoryStore
from llm_throttle import RequestPacer
from replay import ReplayChainLlm, _RecordedAnswer
from spend import SpendGuard, utc_day

# Mid-cycle on any run day: the cycle started 15 days ago, so the pacing line
# is about half the budget (a cycle only days old would pace the long burst
# phases) and 13+ days are left, so the step-downs apply (15 Nov: none in the
# last 48 hours of a cycle).
RESET = date.today() - timedelta(days=15)
# A cycle that ends at the next UTC midnight: inside its last 48 hours.
RESET_ENDING = date.today() + timedelta(days=1)
BUDGET = 170.0


class CreditError(Exception):
    """What the Anthropic SDK raises when the credits are used up (HTTP 400)."""

    status_code = 400


class _Broken(Exception):
    pass


def _question(post: int, kind: str, minutes: int = 180) -> Any:
    now = datetime.now(timezone.utc)
    common = dict(question_text=f"Rehearsal question {post}?", id_of_post=post,
                  page_url=f"https://www.metaculus.com/questions/{post}", close_time=now + timedelta(minutes=minutes),
                  open_time=now - timedelta(hours=1))
    if kind == "binary":
        return BinaryQuestion(**common)
    if kind == "multiple_choice":
        return MultipleChoiceQuestion(options=["Red", "Green", "Blue"], **common)
    bounds = dict(unit_of_measure="units", open_lower_bound=False, zero_point=None)
    if kind == "discrete":
        return DiscreteQuestion(lower_bound=0.0, upper_bound=10.0, open_upper_bound=False, cdf_size=11, **bounds, **common)
    return NumericQuestion(lower_bound=0.0, upper_bound=1000.0, open_upper_bound=True, cdf_size=201, **bounds, **common)


def _budget(spent: float = 0.0, day: float = 0.0, store: Any = None) -> ClaudeBudget:
    claude = ClaudeBudget(store or MemoryStore({"days": {}}), BUDGET, RESET)
    claude.cycles[claude.cycle.isoformat()] = spent
    if day:
        claude.days[utc_day()] = day
    return claude


def _paced(over: float) -> ClaudeBudget:
    """A cycle that started today (UTC) with its spend `over` dollars above
    the pacing line (at most $170 / 28 today): no step-down."""
    today = datetime.now(timezone.utc).date()
    claude = ClaudeBudget(MemoryStore({"days": {}}), BUDGET, today, today=today)
    claude.cycles[claude.cycle.isoformat()] = claude.pacing()[2] + over
    return claude


class _OnDay(ClaudeBudget):
    """A Claude ledger on a simulated UTC day (noon): pacing reads the same clock as the
    last-48-hours rule (ClaudeBudget._now). Rehearsal only; the live code is unchanged."""

    def pacing(self, now: datetime | None = None) -> Any:
        return super().pacing(now or self._now())


def _last_cycle(day: date, spent: float, today_spent: float = 0.0) -> ClaudeBudget:
    """The last cycle (architect, 13 Dec: from 18 Dec, its own budget, the line to 7 Jan
    00:00 UTC) with the live reset date, on `day` at noon, `spent` dollars this cycle."""
    claude = _OnDay(MemoryStore({"days": {}}), bot_config.CLAUDE_BUDGET_PER_CYCLE,
                    frontier.reset_date(bot_config.CLAUDE_CYCLE_RESET_DATE), today=day)
    claude.cycles[claude.cycle.isoformat()] = spent
    if today_spent:
        claude.days[utc_day()] = today_spent
    return claude


def run_phase(seasonal: list, minibench: list, claude: ClaudeBudget, key_left: float = 5.0,
              fail: dict | None = None, slow: dict | None = None, gpt: bool = False,
              question_log: Any = None, free_used_up: bool = False,
              openrouter_day: float = 0.0, aggregation_mode: str | None = None) -> tuple[list[dict], FrontierPlanner, list[str]]:
    """One live-like run; returns (question records, planner, real model of each recorded call).
    free_used_up: every free Flash model's quota at 0; openrouter_day: paid spend already today."""
    fail, slow, calls = fail or {}, slow or {}, []
    original = _RecordedAnswer._mockable_direct_call_to_model

    async def recorded(self, prompt):  # type: ignore[no-untyped-def]
        real = self.model.removeprefix("replay/")
        calls.append(real)
        if real in slow:
            await asyncio.sleep(slow[real])
        if real in fail:
            raise fail[real]()
        return await original(self, prompt)

    _RecordedAnswer._mockable_direct_call_to_model = recorded
    try:
        spend = SpendGuard(MemoryStore({"days": {utc_day(): openrouter_day} if openrouter_day else {}}))
        planner = frontier._frontier_pool(MemoryStore(), spend, claude, llm_class=ReplayChainLlm)
        if free_used_up:
            for model in bot_config.GEMINI_FORECAST_MODELS:
                planner.ledger.mark_used_up(model)
        planner.claude_llm_class = planner.gpt_llm_class = ReplayChainLlm
        planner.model_prefix = "replay/"
        planner.gpt_enabled = gpt
        planner.pacers = {m: RequestPacer(60000) for m in planner.pacers}
        planner.claude_pacer = planner.gpt_pacer = RequestPacer(60000)
        planner.start_run(key_left, api_key=True)
        parser = planner.parser()
        bot = main.FallBot2026(
            llms={"default": planner.unplanned_forecaster(), "parser": parser, "summarizer": parser, "researcher": "replay"},
            publish_reports_to_metaculus=False, enable_summarize_research=False,
            predictions_per_research_report=3, required_successful_predictions=0,
        )
        bot.planner = planner
        bot.aggregation_mode = aggregation_mode
        bot.question_log = question_log  # None: no files (a test may pass a recorder)
        bot.keep_records = True
        bot.run_mode = "test_questions"
        queued, bot.seasonal_by_post = main.run_queue(seasonal, minibench)
        asyncio.run(bot.forecast_questions(queued, return_exceptions=True))
        return bot.__dict__.get("kept_records", []), planner, calls
    finally:
        _RecordedAnswer._mockable_direct_call_to_model = original


def _info(record: dict, planner: FrontierPlanner) -> dict:
    ok = [f for f in record.get("forecasts", []) if f.get("status") == "ok"]
    models = [str(f.get("forecast_model", "")).removeprefix("replay/") for f in ok]
    post = str(record["question"]["id_of_post"])
    return {
        "post": int(post), "type": record["question"]["question_type"], "seasonal": record.get("seasonal"),
        "forecasts": len(ok), "models": models, "round2": record.get("round2"),
        "claude": sum(m.startswith("anthropic/") for m in models), "gpt": models.count(GPT_SOL),
        "opus": models.count(OPUS_55), "flash": sum("flash" in m for m in models), "agent": models.count(AGENT), "agent2": models.count(AGENT2),
        "fable": models.count(FABLE),
        "agent_runs": [a for f in record.get("forecasts", []) for a in f.get("agent", [])],
        "paid_flash": models.count(bot_config.PAID_FLASH_MODEL), "submitted": record.get("final_forecast") is not None,
        "paid_reason": (record.get("extra_forecasts") or {}).get("paid_flash"),
        "paid_after_claude": bool(record.get("paid_flash_after_claude")),
        "claude_spent": planner.claude.question_spent(post) if planner.claude else 0.0,
        "openrouter_spent": planner.spend.question_spent(post) if planner.spend else 0.0,
        "failed": [f.get("planned_model", "").removeprefix("replay/") for f in record.get("forecasts", []) if f.get("status") == "failed"],
        **_aggregation_info(record),
    }


def _aggregation_info(record: dict) -> dict:
    """Aggregation mode (aggregation.py): what was combined, and whether the
    submitted forecast equals the combine of every forecast / of the Claude ones."""
    import aggregation

    pairs = aggregation.record_models_and_values(record)
    final = record.get("final_forecast")

    def matches(values: list) -> bool:
        try:
            return bool(values) and _close(final, aggregation.combine_saved(record["question"], values))
        except Exception:
            return False

    claude = [v for m, v in pairs if aggregation.is_claude_forecast(m)]
    return {"aggregation": (record.get("aggregation") or {}).get("used"),
            "final_is_all": matches([v for _, v in pairs]), "final_is_claude": matches(claude),
            "final_binary": final if isinstance(final, (int, float)) else None}


def _close(a: Any, b: Any, tol: float = 1e-6) -> bool:
    if isinstance(a, bool) or isinstance(b, bool):
        return a == b
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return abs(a - b) <= tol
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(_close(a[k], b[k], tol) for k in a)
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(_close(x, y, tol) for x, y in zip(a, b))
    return a == b


def _short(model: str) -> str:
    return model.split("/")[-1]


def _rows(infos: list[dict]) -> list[str]:
    lines = ["| Question | Type | Tournament | Forecasts | Models | Claude $ | OpenRouter $ | Submitted |",
             "|---|---|---|---|---|---|---|---|"]
    for i in infos:
        lines.append(f"| {i['post']} | {i['type']} | {'seasonal' if i['seasonal'] else 'MiniBench'} | {i['forecasts']} | "
                     f"{', '.join(_short(m) for m in i['models'])} | ${i['claude_spent']:.3f} | ${i['openrouter_spent']:.3f} | "
                     f"{'yes' if i['submitted'] else 'no'} |")
    return lines


SEASONAL_TYPES = ("binary", "numeric", "multiple_choice", "discrete")


# ---------------------------------------------------------------- the agent (PR 4)
# The REAL agent and Claude call code (frontier.AgentLlm, frontier.ClaudeLlm)
# with the Anthropic SDK client swapped for recorded replies (tool results
# included): 0 calls. FRONTIER_AGENT_ENABLED is pinned off; the planner's switch is
# set for these phases only.

AGENT_URL = "https://example.org/rehearsal-source"


def _ns(**kw: Any) -> Any:
    from types import SimpleNamespace

    return SimpleNamespace(**kw)


def _agent_reply(content: list, stop: str = "end_turn", searches: int = 0, fetches: int = 0, inp: int = 9000, out: int = 2500) -> Any:
    usage = _ns(input_tokens=inp, output_tokens=out, cache_creation_input_tokens=0, cache_read_input_tokens=0,
                server_tool_use=_ns(web_search_requests=searches, web_fetch_requests=fetches))
    return _ns(content=content, stop_reason=stop, usage=usage)


def _search_block() -> list:
    return [_ns(type="server_tool_use", id="s1", name="web_search", input={"query": "rehearsal"}),
            _ns(type="web_search_tool_result", tool_use_id="s1", content=[_ns(type="web_search_result", url=AGENT_URL, title="t")])]


def _fetch_block() -> list:
    return [_ns(type="server_tool_use", id="f1", name="web_fetch", input={"url": AGENT_URL}),
            _ns(type="web_fetch_tool_result", tool_use_id="f1",
                content=_ns(type="web_fetch_result", url=AGENT_URL, content={"type": "document"}))]


def _error_block(tool: str, code: str) -> Any:
    return _ns(type=f"{tool}_tool_result", tool_use_id="e1", content=_ns(type=f"{tool}_tool_result_error", error_code=code))


class RecordedAnthropic:
    """Stands in for anthropic.AsyncAnthropic. Plain requests: the recorded
    reply in the question's answer format. Agent requests (with tools): by
    `script` (full, tool-errors, near-caps, caps-used, credit), `agent_delay` / `plain_delay` seconds first."""

    def __init__(self, script: str, agent_delay: float = 0.0, plain_delay: float = 0.0, fable_refuses: bool = False) -> None:
        self.script, self.agent_delay, self.plain_delay = script, agent_delay, plain_delay
        self.fable_refuses = fable_refuses  # Fable 5.2 requests: stop_reason "refusal", no text
        self.agent_requests: list[dict] = []
        self.plain_requests = 0
        self.fable_requests: list[dict] = []

    def __call__(self, **kwargs: Any) -> Any:
        fake = self

        class Messages:
            async def create(self, **request: Any) -> Any:
                return await fake.create(request)

        class Client:
            messages = Messages()

            async def __aenter__(self):  # type: ignore[no-untyped-def]
                return self

            async def __aexit__(self, *exc):  # type: ignore[no-untyped-def]
                return False

        return Client()

    async def create(self, request: dict) -> Any:
        from replay import current_question, recorded_reply

        question = current_question.get()
        answer = _ns(type="text", text=recorded_reply(question))
        if "tools" not in request:
            self.plain_requests += 1
            if self.plain_delay:
                await asyncio.sleep(self.plain_delay)
            usage = _ns(input_tokens=7000, output_tokens=1500, cache_creation_input_tokens=0, cache_read_input_tokens=0)
            if request.get("model") == FABLE.removeprefix("anthropic/"):
                self.fable_requests.append(request)
                if self.fable_refuses:
                    return _ns(content=[], stop_reason="refusal", usage=usage)
            return _ns(content=[answer], stop_reason="end_turn", usage=usage)
        self.agent_requests.append(request)
        if self.agent_delay:
            await asyncio.sleep(self.agent_delay)
        searches, fetches = request["tools"][0]["max_uses"], request["tools"][1]["max_uses"]
        first = request["messages"][-1]["role"] == "user"
        if self.script == "credit":
            raise CreditError("Your credit balance is too low to access the Anthropic API.")
        if self.script == "full":
            if first:  # pause_turn after a search and a fetch: continued as-is
                return _agent_reply([_ns(type="text", text="Checking. "), *_search_block(), *_fetch_block()], stop="pause_turn", searches=2, fetches=1)
            return _agent_reply([*_search_block(), answer], searches=1)
        if self.script == "tool-errors":
            return _agent_reply([_error_block("web_search", "unavailable"), _error_block("web_fetch", "url_not_accessible"),
                                 _error_block("web_fetch", "unsupported_content_type"), answer], fetches=2)
        if self.script == "near-caps":
            if first:  # one search and one fetch left: the continuation gets max_uses 1 / 1
                return _agent_reply([*_search_block()], stop="pause_turn", searches=searches - 1, fetches=fetches - 1)
            return _agent_reply([*_search_block(), _error_block("web_search", "max_uses_exceeded"), answer], searches=1)
        if self.script == "caps-used":  # paused with every search and fetch used: not continued
            return _agent_reply([*_search_block()], stop="pause_turn", searches=searches, fetches=fetches)
        raise ValueError(self.script)


def run_agent_phase(seasonal: list, minibench: list, claude: ClaudeBudget, fake: RecordedAnthropic,
                    seasonal_agents: int = 1, aggregation_mode: str | None = None,
                    fable: bool = False, opus: bool = False) -> tuple[list[dict], FrontierPlanner, list[str]]:
    import anthropic

    original = anthropic.AsyncAnthropic
    anthropic.AsyncAnthropic = fake  # type: ignore[misc]
    try:
        spend = SpendGuard(MemoryStore({"days": {}}))
        planner = frontier._frontier_pool(MemoryStore(), spend, claude, llm_class=ReplayChainLlm)
        planner.claude_llm_class, planner.agent_llm_class = frontier.ClaudeLlm, frontier.AgentLlm
        planner.agent_enabled = True
        planner.seasonal_agents = seasonal_agents
        planner.fable_enabled = fable
        planner.seasonal_opus_enabled = opus
        planner.pacers = {m: RequestPacer(60000) for m in planner.pacers}
        planner.claude_pacer = planner.gpt_pacer = RequestPacer(60000)
        planner.start_run(5.0, api_key=True)
        parser = planner.parser()
        bot = main.FallBot2026(
            llms={"default": planner.unplanned_forecaster(), "parser": parser, "summarizer": parser, "researcher": "replay"},
            publish_reports_to_metaculus=False, enable_summarize_research=False,
            predictions_per_research_report=3, required_successful_predictions=0,
        )
        bot.planner = planner
        bot.aggregation_mode = aggregation_mode
        bot.question_log = None
        bot.keep_records = True
        bot.run_mode = "test_questions"
        queued, bot.seasonal_by_post = main.run_queue(seasonal, minibench)
        asyncio.run(bot.forecast_questions(queued, return_exceptions=True))
        return bot.__dict__.get("kept_records", []), planner, []
    finally:
        anthropic.AsyncAnthropic = original  # type: ignore[misc]


AGENT_TIMES = ("AGENT_TIMEOUT_SECONDS", "AGENT_FALLBACK_SECONDS", "AGENT_MIN_SECONDS", "PARSE_MARGIN_SECONDS",
               "FALLBACK_MIN_SECONDS", "CLAUDE_TIMEOUT_SECONDS")


def run() -> dict:
    wait = main.PLANNED_WAIT_SECONDS
    main.QUICK_FORECAST_RETRY_WAIT_SECONDS, quick_wait = 0, main.QUICK_FORECAST_RETRY_WAIT_SECONDS
    # Round 1 disagrees on binary questions (Opus 70%, Flash 20%): round 2 would run on today's path.
    _RecordedAnswer.binary_percent = {OPUS_55: 70, OPUS_5: 60, HAIKU: 60, GPT_SOL: 45,
                                      **{m: 20 for m in bot_config.GEMINI_FORECAST_MODELS}}
    out: dict = {}
    times: dict = {}
    try:
        def phase(name: str, base: int, claude: ClaudeBudget, **kw: Any) -> None:
            seasonal = [_question(base + i, kind) for i, kind in enumerate(SEASONAL_TYPES)]
            records, planner, calls = run_phase(seasonal, [_question(base + 9, "binary")], claude, **kw)
            out[name] = {"infos": [_info(r, planner) for r in records], "planner": planner, "calls": calls}

        phase("A", 91000, _budget(), aggregation_mode="all")  # 14 Nov: the live default is claude_first
        # X (8 Nov, built OFF): claude_first for this phase only; Opus 70% x2, Flash 20% x2.
        phase("X", 69000, _budget(), aggregation_mode="claude_first")
        phase("B", 92000, _budget(spent=BUDGET - 10.0))
        phase("C", 93000, _budget(spent=BUDGET - 4.0))
        # Last 48 hours of the cycle (architect, 15 Nov): no step-down, full until a credit error.
        for name, base, spent in (("C48", 64000, BUDGET - 4.0), ("C48u", 63000, BUDGET + 1.0)):
            ending = ClaudeBudget(MemoryStore({"days": {}}), BUDGET, RESET_ENDING)
            ending.cycles[ending.cycle.isoformat()] = spent
            phase(name, base, ending, aggregation_mode="all")
        store = MemoryStore({"days": {}})
        phase("D", 94000, _budget(store=store), fail={m: lambda: CreditError("Your credit balance is too low to access the Anthropic API.")
                                                   for m in frontier.CLAUDE_PRICES})
        out["D_next"] = frontier.claude_mode(ClaudeBudget(store, BUDGET, RESET))

        def d_later_run(answers: bool, minutes_ago: int | None) -> tuple[str, int]:
            """A later run after D (14 Nov): (mode, test calls made); the last error / test `minutes_ago`."""
            claude = ClaudeBudget(store, BUDGET, RESET)
            if claude.credit_off and minutes_ago is not None:
                claude.credit_off["checked"] = (datetime.now(timezone.utc) - timedelta(minutes=minutes_ago)).isoformat()
            planner = frontier._frontier_pool(MemoryStore(), SpendGuard(MemoryStore({"days": {}})), claude)
            tests: list[int] = []
            planner.credit_test = lambda: tests.append(1) or answers
            planner.start_run(5.0, api_key=True)
            claude.save()
            return planner.mode, len(tests)

        # 30 min later; 61 min (test fails); 5 min after that; 60 min after it (test OK); then back on.
        out["D_hourly"] = [d_later_run(True, 30), d_later_run(False, 61), d_later_run(True, 5),
                           d_later_run(True, 60), d_later_run(True, None)]
        phase("E", 95000, _budget(), fail={GPT_SOL: lambda: _Broken("rehearsal: GPT down")}, gpt=True)
        phase("F", 96000, _budget(day=14.50))

        class Unreadable(MemoryStore):
            def load(self):  # type: ignore[no-untyped-def]
                raise OSError("rehearsal: ledger unreadable")

        phase("G", 97000, ClaudeBudget(Unreadable(), BUDGET, RESET))
        phase("H", 98000, _budget(), key_left=1.50, gpt=True)
        phase("T", 79000, _budget(), free_used_up=True)
        phase("T2", 78000, _budget(), free_used_up=True, openrouter_day=0.98)
        phase("T3", 77000, _budget(), free_used_up=True, openrouter_day=0.48)
        # Paid Flash only when Claude can't help (architect, 17 Nov), free Flash at 0:
        # T4 (c) every question closes within 45 min: paid Flash allowed next to Claude.
        records, planner, calls = run_phase([_question(58000 + i, k, minutes=30) for i, k in enumerate(SEASONAL_TYPES)],
                                            [_question(58009, "binary", minutes=30)], _budget(), free_used_up=True)
        out["T4"] = {"infos": [_info(r, planner) for r in records], "planner": planner, "calls": calls}
        # T5 (b) every Claude call fails (not a credit error): after the Claude slots, the quick forecast uses paid Flash.
        phase("T5", 57000, _budget(), free_used_up=True, fail={m: lambda: _Broken("rehearsal: Claude down") for m in frontier.CLAUDE_PRICES})
        # T6 (a) Claude off (ledger unreadable), every free Flash 503: paid Flash as before (today's setup).
        phase("T6", 56000, ClaudeBudget(Unreadable(), BUDGET, RESET), fail={m: lambda: litellm.ServiceUnavailableError(
            message="rehearsal: overloaded", llm_provider="gemini", model="gemini") for m in bot_config.GEMINI_FORECAST_MODELS})
        # T7 (a) (architect, 17 Nov 11:20 UK): Claude off AND every free Flash at 0 -> ONE paid
        # Flash call (the quick forecast) before Nemotron; T8: the paid day used up -> Nemotron + the hold as now.
        phase("T7", 54000, ClaudeBudget(Unreadable(), BUDGET, RESET), free_used_up=True)
        records, planner, calls = run_phase([_question(53999, "binary", minutes=60)], [], ClaudeBudget(Unreadable(), BUDGET, RESET),
                                            free_used_up=True, openrouter_day=1.00)
        out["T8"] = {"infos": [_info(r, planner) for r in records], "planner": planner, "calls": calls,
                     "held": [bool(r.get("nemotron_held")) for r in records],
                     "should_hold": [main.holds_nemotron_only(r["question"]["close_time"] if isinstance(r["question"]["close_time"], datetime)
                                                              else datetime.fromisoformat(str(r["question"]["close_time"])),
                                                              datetime.now(timezone.utc)) for r in records]}
        main.PLANNED_WAIT_SECONDS = 3
        phase("I", 99000, _budget(), slow={OPUS_55: 6.0})
        main.PLANNED_WAIT_SECONDS = wait
        # R: 40 MiniBench questions closing first, one seasonal question closing later.
        burst = [_question(87000 + i, "binary", minutes=60) for i in range(40)]
        records, planner, calls = run_phase([_question(86999, "binary", minutes=600)], burst, _budget(day=8.0))
        out["R"] = {"infos": [_info(r, planner) for r in records], "planner": planner, "calls": calls}
        phase("J", 90000, _budget(), fail={m: lambda: litellm.ServiceUnavailableError(
            message="rehearsal: overloaded", llm_provider="gemini", model="gemini") for m in bot_config.GEMINI_FORECAST_MODELS})

        def agent_phase(name: str, base: int, claude: ClaudeBudget, fake: RecordedAnthropic, prespent: tuple = (),
                        seasonal_agents: int = 1, aggregation_mode: str | None = None, fable: bool = False,
                        opus: bool = False) -> None:
            seasonal = [_question(base + i, kind) for i, kind in enumerate(SEASONAL_TYPES)]
            minibench = [_question(base + 9, "binary")]
            for post, dollars in prespent:
                claude.questions[str(post)] = {"spent": dollars}
            records, planner, _ = run_agent_phase(seasonal, minibench, claude, fake, seasonal_agents, aggregation_mode, fable, opus)
            out[name] = {"infos": [_info(r, planner) for r in records], "planner": planner, "calls": [], "fake": fake,
                         "report": frontier.frontier_report(planner)}

        agent_phase("K", 81000, _budget(), RecordedAnthropic("full"))
        # Z (12 Nov): plain Fable 5.2 as an extra Claude voice (switch set for the phase only);
        # Z2: Fable refuses every request (stop_reason "refusal"): skipped, no retry, no backup.
        agent_phase("Z", 67000, _budget(), RecordedAnthropic("full"), seasonal_agents=2, fable=True)
        # Z4 (architect, 16 Nov): seasonal plain Opus next to the two agents and Fable.
        agent_phase("Z4", 65000, _budget(), RecordedAnthropic("full"), seasonal_agents=2, fable=True, opus=True)

        # C3 (architect, 20 Nov): 3 seasonal questions in one run, their agents still running
        # while all three plan: each gets agent + agent2 + Fable + plain Opus under the $25
        # two-agent day cap (3 x $7.50 = $22.50). C3x: the same with the old $20 cap.
        def c3_phase(name: str, base: int, cap: float) -> None:
            old = frontier.CLAUDE_DAILY_CAP_TWO_AGENTS
            frontier.CLAUDE_DAILY_CAP_TWO_AGENTS = cap
            try:
                seasonal = [_question(base + i, kind) for i, kind in enumerate(SEASONAL_TYPES[:3])]
                records, planner, _ = run_agent_phase(seasonal, [], _budget(), RecordedAnthropic("full", agent_delay=1.0),
                                                      2, None, True, True)
            finally:
                frontier.CLAUDE_DAILY_CAP_TWO_AGENTS = old
            out[name] = {"infos": [_info(r, planner) for r in records], "planner": planner, "calls": [],
                         "fake": None, "report": frontier.frontier_report(planner)}

        c3_phase("C3", 66000, frontier.CLAUDE_DAILY_CAP_TWO_AGENTS)
        c3_phase("C3x", 66100, 20.0)
        agent_phase("Z2", 66000, _budget(), RecordedAnthropic("full", fable_refuses=True), seasonal_agents=2, fable=True)
        # Z3: one MiniBench question on a $11 Claude day (burst rule: no MiniBench agent): Fable follows plain Opus.
        fake = RecordedAnthropic("full")
        records, planner, _ = run_agent_phase([], [_question(65009, "binary")], _budget(day=11.0), fake, 2, None, True)
        out["Z3"] = {"infos": [_info(r, planner) for r in records], "planner": planner, "calls": [], "fake": fake,
                     "report": frontier.frontier_report(planner)}
        # Y (8 Nov, built OFF): claude_first with two seasonal agents.
        agent_phase("Y", 68000, _budget(), RecordedAnthropic("full"), seasonal_agents=2, aggregation_mode="claude_first")
        # The 7-minute cap on a 1:100 clock (4.2 s; planned wait 5.4 s, 1.2 s kept for the fallback).
        for attr in AGENT_TIMES:
            times[attr] = getattr(frontier, attr)
            setattr(frontier, attr, getattr(frontier, attr) / 100)
        main.PLANNED_WAIT_SECONDS = wait / 100
        agent_phase("L", 82000, _budget(), RecordedAnthropic("full", agent_delay=30.0))
        agent_phase("L2", 83000, _budget(), RecordedAnthropic("full", agent_delay=30.0, plain_delay=30.0))
        agent_phase("S2", 91000, _budget(), RecordedAnthropic("full", agent_delay=30.0), seasonal_agents=2)
        for attr, value in times.items():
            setattr(frontier, attr, value)
        main.PLANNED_WAIT_SECONDS = wait
        agent_phase("M", 84000, _budget(), RecordedAnthropic("tool-errors"))
        agent_phase("N", 85000, _budget(), RecordedAnthropic("near-caps"))
        agent_phase("N2", 86000, _budget(), RecordedAnthropic("caps-used"))
        store = MemoryStore({"days": {}})
        agent_phase("O", 87000, _budget(store=store), RecordedAnthropic("credit"))
        out["O_next"] = frontier.claude_mode(ClaudeBudget(store, BUDGET, RESET))
        agent_phase("P", 88000, _budget(), RecordedAnthropic("full"),
                    prespent=tuple((88000 + i, 1.00) for i in range(4)) + ((88009, 0.80),))
        agent_phase("Q", 89000, _budget(day=14.00), RecordedAnthropic("full"))
        agent_phase("S", 90000, _budget(), RecordedAnthropic("full"), seasonal_agents=2)
        agent_phase("U1", 76000, _paced(15.0), RecordedAnthropic("full"), seasonal_agents=2)
        agent_phase("U2", 75000, _paced(25.0), RecordedAnthropic("full"), seasonal_agents=2)
        # LC1-LC5 (architect, 13 Dec): the last cycle, live lineup (two seasonal agents, Fable,
        # seasonal plain Opus). Budget = the confirmed grant; the line runs 18 Dec -> 7 Jan.
        last = bot_config.CLAUDE_LAST_CYCLE_BUDGET
        agent_phase("LC1", 56000, _last_cycle(date(2026, 12, 28), last * 10.5 / 20), RecordedAnthropic("full"), (), 2, None, True, True)
        agent_phase("LC2", 55000, _last_cycle(date(2026, 12, 28), last * 10.5 / 20 + 15.0), RecordedAnthropic("full"), (), 2, None, True, True)
        agent_phase("LC3", 54000, _last_cycle(date(2026, 12, 28), last * 10.5 / 20 + 25.0), RecordedAnthropic("full"), (), 2, None, True, True)
        agent_phase("LC4", 53000, _last_cycle(date(2027, 1, 3), last - 10.0), RecordedAnthropic("full"), (), 2, None, True, True)
        agent_phase("LC5", 52000, _last_cycle(date(2027, 1, 5), last - 10.0, today_spent=20.0), RecordedAnthropic("full"), (), 2, None, True, True)
        # V (2 Nov): 60 MiniBench questions as they come on a burst day (2 per live run,
        # 30 runs, one Claude ledger), then a run with one seasonal question.
        claude, fake, infos_v = _budget(), RecordedAnthropic("full"), []
        for run_no in range(30):
            burst = [_question(74000 + 2 * run_no + i, SEASONAL_TYPES[(2 * run_no + i) % 4], minutes=60) for i in range(2)]
            records, planner, _ = run_agent_phase([], burst, claude, fake, seasonal_agents=2)
            infos_v += [_info(r, planner) for r in records]
        records, planner, _ = run_agent_phase([_question(73999, "binary", minutes=600)], [], claude, fake, seasonal_agents=2)
        infos_v += [_info(r, planner) for r in records]
        out["V"] = {"infos": infos_v, "planner": planner, "calls": [], "fake": fake,
                    "report": frontier.frontier_report(planner)}
        # W (3 Nov): $11 of seasonal Claude spend already today, then 40 MiniBench questions
        # (2 per run, 20 runs, one ledger), then one seasonal question. 20 Nov: MiniBench stops
        # at its explicit $12.50 limit although the day cap is $25 (Flash only after it).
        claude, fake, infos_w = _budget(day=11.0), RecordedAnthropic("full"), []
        for run_no in range(20):
            burst = [_question(72000 + 2 * run_no + i, SEASONAL_TYPES[(2 * run_no + i) % 4], minutes=60) for i in range(2)]
            records, planner, _ = run_agent_phase([], burst, claude, fake, seasonal_agents=2)
            infos_w += [_info(r, planner) for r in records]
        w_before_seasonal = claude.day_spent()
        records, planner, _ = run_agent_phase([_question(71999, "binary", minutes=600)], [], claude, fake, seasonal_agents=2)
        infos_w += [_info(r, planner) for r in records]
        out["W"] = {"infos": infos_w, "planner": planner, "calls": [], "fake": fake, "before_seasonal": w_before_seasonal,
                    "report": frontier.frontier_report(planner)}
        # W48 (architect, 16 Nov): V's burst (60 MiniBench, 2 per run) in the last 48 hours of
        # a cycle: no $5 / $10 agent sub-limits; the MiniBench day limit and the day cap stay.
        claude, fake, infos_w48 = ClaudeBudget(MemoryStore({"days": {}}), BUDGET, RESET_ENDING), RecordedAnthropic("full"), []
        claude.cycles[claude.cycle.isoformat()] = BUDGET - 30.0
        for run_no in range(30):
            burst = [_question(62000 + 2 * run_no + i, SEASONAL_TYPES[(2 * run_no + i) % 4], minutes=60) for i in range(2)]
            records, planner, _ = run_agent_phase([], burst, claude, fake, seasonal_agents=2)
            infos_w48 += [_info(r, planner) for r in records]
        w48_before_seasonal = claude.day_spent()
        records, planner, _ = run_agent_phase([_question(61999, "binary", minutes=600)], [], claude, fake, seasonal_agents=2)
        infos_w48 += [_info(r, planner) for r in records]
        out["W48"] = {"infos": infos_w48, "planner": planner, "calls": [], "fake": fake,
                      "before_seasonal": w48_before_seasonal, "report": frontier.frontier_report(planner)}
        # F48 (architect, 17 Nov): a final-hours day: $8 of Claude spend already today, $17.59 of
        # the cycle left -> day cap max($20, $8 + $17.59) = $25.59, MiniBench limit $25.59 - $5.60 =
        # $19.99. A MiniBench burst of 80 (2 per run, seasonal plain Opus + Fable on), then one
        # seasonal question: MiniBench runs past the normal $12.50, the seasonal keeps its full lineup.
        claude, fake, infos_f48 = ClaudeBudget(MemoryStore({"days": {}}), BUDGET, RESET_ENDING), RecordedAnthropic("full"), []
        claude.cycles[claude.cycle.isoformat()] = BUDGET - 17.59
        claude.days[utc_day()] = 8.0
        for run_no in range(40):
            burst = [_question(60000 + 2 * run_no + i, SEASONAL_TYPES[(2 * run_no + i) % 4], minutes=60) for i in range(2)]
            records, planner, _ = run_agent_phase([], burst, claude, fake, 2, None, True, True)
            infos_f48 += [_info(r, planner) for r in records]
        f48_before_seasonal = claude.day_spent()
        records, planner, _ = run_agent_phase([_question(59999, "binary", minutes=600)], [], claude, fake, 2, None, True, True)
        infos_f48 += [_info(r, planner) for r in records]
        out["F48"] = {"infos": infos_f48, "planner": planner, "calls": [], "fake": fake,
                      "before_seasonal": f48_before_seasonal, "report": frontier.frontier_report(planner)}
        return out
    finally:
        for attr, value in times.items():
            setattr(frontier, attr, value)
        main.PLANNED_WAIT_SECONDS = wait
        main.QUICK_FORECAST_RETRY_WAIT_SECONDS = quick_wait
        _RecordedAnswer.binary_percent = {}


def agent_checks(out: dict, infos: Any) -> list[tuple[str, bool]]:
    def runs(phase: str) -> list[dict]:
        return [a for i in infos(phase) for a in i["agent_runs"]]

    def agent_calls(phase: str) -> list[dict]:
        claude = out[phase]["planner"].claude
        return [c for e in claude.questions.values() for c in e.get("calls", []) if c["model"] == AGENT]

    def reqs(phase: str) -> list[dict]:
        return out[phase]["fake"].agent_requests

    k_s, k_m = infos("K", True), infos("K", False)
    k_runs, k_planner = runs("K"), out["K"]["planner"]
    continued = [r for r in reqs("K") if r["messages"][-1]["role"] == "assistant"]
    o_fake, q_day = out["O"]["fake"], out["Q"]["planner"].claude.day_spent()
    s_reserve = frontier.agent_reserve(True)
    two_reserve = s_reserve + frontier.agent_reserve(True, AGENT2)
    s_planner, s2_day = out["S"]["planner"], out["S2"]["planner"].claude.day_spent()
    s2_calls = [c for e in out["S2"]["planner"].claude.questions.values() for c in e.get("calls", []) if c["model"] in (AGENT, AGENT2)]
    # 20 Nov: the $25 day cap holds int($25 / $6.37) = 3 seasonal questions' two agents at
    # their worst case at once; a 4th gets at most agent1 (agent2 refused by the day cap).
    s2_fit = min(len(SEASONAL_TYPES), int(frontier.CLAUDE_DAILY_CAP_TWO_AGENTS // two_reserve))
    s2_held = [i for i in infos("S2", True) if i["claude_spent"] >= two_reserve - 1e-9]
    return [
        ("K: seasonal, every type = agent + Opus 5.5 + Flash x2 (4 forecasts)",
         len(k_s) == 4 and all(i["forecasts"] == 4 and i["agent"] == 1 and i["opus"] == 1 and i["flash"] == 2 for i in k_s)),
        ("K: MiniBench = agent + Opus 5.5 + Flash x2 (4 forecasts)",
         all(i["forecasts"] == 4 and i["agent"] == 1 and i["opus"] == 1 and i["flash"] == 2 for i in k_m)),
        ("K: pause_turn continued with the paused content, no extra user message (2 requests per agent turn)",
         len(k_runs) == 5 and all(r["requests"] == 2 for r in k_runs) and len(continued) == 5
         and all(len(r["messages"]) == 2 for r in continued)),
        ("K: tools web_search_20260209 / web_fetch_20260209, max_uses 11/3 seasonal (20 Nov) and 3/2 MiniBench, max_content_tokens set",
         {(r["tools"][0]["type"], r["tools"][1]["type"]) for r in reqs("K")} == {("web_search_20260209", "web_fetch_20260209")}
         and {(r["tools"][0]["max_uses"], r["tools"][1]["max_uses"]) for r in reqs("K") if r["messages"][-1]["role"] == "user"} == {(11, 3), (3, 2)}
         and all(r["tools"][1]["max_content_tokens"] == frontier.AGENT_FETCH_MAX_CONTENT_TOKENS for r in reqs("K"))),
        ("K: private log: URLs read, 3 searches, 1 fetch, seconds and cost (incl. $0.01 per search) per agent turn",
         all(r["urls_read"] == [AGENT_URL] and r["searches"] == 3 and r["fetches"] == 1 and r["seconds"] >= 0
             and abs(r["cost"] - (2 * (9000 * 4 + 2500 * 20) / 1e6 + 0.03)) < 1e-9 for r in k_runs)),
        (f"K: Claude caps raised while the agent runs (${frontier.AGENT_SEASONAL_QUESTION_CAP:.2f} / ${frontier.AGENT_MINIBENCH_QUESTION_CAP:.2f}) and kept",
         all(k_planner.claude.caps[str(i["post"])] == (frontier.AGENT_SEASONAL_QUESTION_CAP if i["seasonal"] else frontier.AGENT_MINIBENCH_QUESTION_CAP)
             and i["claude_spent"] <= k_planner.claude.caps[str(i["post"])] + 1e-9 for i in infos("K"))),
        ("K: step summary has the agent numbers (5 calls, 15 searches, 5 fetches) and no URL",
         "| 5 | 5 | 15 | 5 |" in out["K"]["report"] and "example.org" not in out["K"]["report"]),
        ("L: agent past its cap -> cancelled, charged its worst case, the plain Opus fallback answers in the wait",
         all(r["outcome"] == "timed out" for r in runs("L")) and len(runs("L")) == 4
         and all(abs(c["charged"] - s_reserve) < 1e-9 and not c["ok"] for c in agent_calls("L"))
         and all(i["submitted"] and i["opus"] == 2 and i["agent"] == 0 for i in infos("L", True))),
        (f"L: 4 seasonal agents running hold ${4 * s_reserve:.2f} > the $9 MiniBench limit -> MiniBench today's setup (Flash), forecast",
         all(i["submitted"] and i["claude"] == 0 and i["flash"] >= 3 for i in infos("L", False))),
        ("L2: agent and plain Opus both too slow -> every question still forecast (Flash)",
         all(i["submitted"] and i["claude"] == 0 and i["flash"] == 2 for i in infos("L2", True))
         and all(i["submitted"] for i in infos("L2", False))),
        ("M: tool failures counted in the private log, the agent's answer kept",
         all(i["agent"] == 1 and i["submitted"] for i in infos("M"))
         and all(r["tool_errors"] == {"web_search:unavailable": 1, "web_fetch:url_not_accessible": 1, "web_fetch:unsupported_content_type": 1}
                 for r in runs("M"))),
        ("N: one search and one fetch left at a pause -> continued with max_uses 1 / 1; caps never passed",
         all(i["agent"] == 1 for i in infos("N"))
         and all((r["tools"][0]["max_uses"], r["tools"][1]["max_uses"]) == (1, 1) for r in reqs("N") if r["messages"][-1]["role"] == "assistant")
         and all(r["searches"] <= frontier.agent_caps(r["reserve"] > 1).searches
                 and r["fetches"] <= frontier.agent_caps(r["reserve"] > 1).fetches for r in runs("N"))),
        ("N2: every search and fetch used at a pause -> not continued, plain Opus answers",
         all(r["outcome"] == "paused, not continued (tool caps)" and r["requests"] == 1 for r in runs("N2"))
         and all(i["agent"] == 0 and i["opus"] == 2 and i["submitted"] for i in infos("N2"))),
        (f"O: credit error on the agent: never retried, no fallback ({len(o_fake.agent_requests)} agent + {o_fake.plain_requests} plain request(s))",
         len(o_fake.agent_requests) + o_fake.plain_requests <= 2 and all(i["submitted"] for i in infos("O"))
         and not any(c["model"] in (OPUS_5, HAIKU) for e in out["O"]["planner"].claude.questions.values() for c in e.get("calls", []))),
        (f"O: the next run: {out['O_next'][0]} ({out['O_next'][1]})", out["O_next"][0] == "off"),
        ("P: question near its cap -> no agent; seasonal plain Opus / Haiku within $1.50; MiniBench today's setup; all forecast",
         all(i["agent"] == 0 and i["submitted"] for i in infos("P"))
         and all(i["claude"] >= 1 and i["claude_spent"] <= frontier.CLAUDE_SEASONAL_QUESTION_CAP + 1e-9 for i in infos("P", True))
         # MiniBench at $0.80: the agent's $0.87 passes $1.60 and plain Opus's $0.60 cap is already passed.
         and all(i["claude"] == 0 for i in infos("P", False))),
        (f"Q: Claude day at $14.00 -> no seasonal agent ($3.51 would pass $15), plain Opus; MiniBench no Claude (over $9); ${q_day:.2f} <= $15.00",
         all(i["agent"] == 0 and i["opus"] >= 1 and i["submitted"] for i in infos("Q", True))
         and all(i["claude"] == 0 and i["submitted"] for i in infos("Q", False))
         and q_day <= frontier.CLAUDE_DAILY_CAP + 1e-9),
        ("S: two seasonal agents (test switch 2) -> seasonal = agent + agent2 + Flash x2; MiniBench = agent + Opus + Flash x2; caps $7.10 / $1.60; day cap $20",
         all(i["forecasts"] == 4 and i["agent"] == 1 and i["agent2"] == 1 and i["flash"] == 2 and i["submitted"] for i in infos("S", True))
         and all(i["agent"] == 1 and i["opus"] == 1 and i["agent2"] == 0 and i["submitted"] for i in infos("S", False))
         and all(s_planner.claude.caps[str(i["post"])] == (frontier.AGENT2_SEASONAL_QUESTION_CAP if i["seasonal"]
                 else frontier.AGENT_MINIBENCH_QUESTION_CAP) for i in infos("S"))
         and all(i["claude_spent"] <= frontier.AGENT2_SEASONAL_QUESTION_CAP + 1e-9 for i in infos("S"))
         and s_planner.claude.daily_cap == frontier.CLAUDE_DAILY_CAP_TWO_AGENTS
         # First requests (continuations get what is left): agent 11/3, agent2 6/2, MiniBench agent 3/2 (20 Nov).
         and {(11, 3), (6, 2), (3, 2)} <= {tuple(t["max_uses"] for t in r["tools"]) for r in reqs("S")}),
        (f"S2: both agents past their cap -> both cancelled at their worst case, both fallbacks answer inside the wait "
         f"(Opus, or Haiku where the day cap leaves no room for Opus); "
         f"{len(runs('S2'))} running agents ({s2_fit} questions hold both, ${s2_fit * two_reserve:.2f}; the rest refused by "
         f"the $25 day cap) > $9: MiniBench today's setup; ${s2_day:.2f} <= $25.00",
         s2_fit == 3 and 2 * s2_fit <= len(runs("S2")) <= 2 * s2_fit + 1 and all(r["outcome"] == "timed out" for r in runs("S2"))
         and len(s2_calls) == len(runs("S2"))
         and len([c for c in s2_calls if c["model"] == AGENT2]) == s2_fit and not any(c["ok"] for c in s2_calls)
         and len(s2_held) == s2_fit
         and all(i["submitted"] and i["claude"] == 2 and i["agent"] == 0 and i["agent2"] == 0 for i in infos("S2", True))
         and sum(i["opus"] for i in infos("S2", True)) >= 2 * s2_fit
         and all(i["submitted"] and i["claude"] == 0 for i in infos("S2", False))
         and all(i["claude_spent"] <= frontier.AGENT2_SEASONAL_QUESTION_CAP + 1e-9
                 for i in infos("S2", True))
         and s2_day <= frontier.CLAUDE_DAILY_CAP_TWO_AGENTS + 1e-9),
        ("U1: paced-1 (cycle spend line + $15) -> seasonal unchanged (agent + agent2 + Flash x2, $7.10); "
         "MiniBench plain Opus + Flash x2 ($0.60)",
         out["U1"]["planner"].pace == "paced-1" and out["U1"]["planner"].mode == "full"
         and all(i["forecasts"] == 4 and i["agent"] == 1 and i["agent2"] == 1 and i["flash"] == 2 and i["submitted"] for i in infos("U1", True))
         and all(i["forecasts"] == 3 and i["agent"] == 0 and i["opus"] == 1 and i["flash"] == 2 and i["submitted"] for i in infos("U1", False))
         and all(out["U1"]["planner"].claude.caps[str(i["post"])] == (frontier.AGENT2_SEASONAL_QUESTION_CAP if i["seasonal"]
                 else frontier.CLAUDE_MINIBENCH_QUESTION_CAP) for i in infos("U1"))),
        ("U2: paced-2 (line + $25) -> seasonal agent + plain Opus + Flash x2 ($3.60), no agent2; MiniBench plain Opus + Flash x2; day cap $20",
         out["U2"]["planner"].pace == "paced-2" and out["U2"]["planner"].mode == "full"
         and all(i["forecasts"] == 4 and i["agent"] == 1 and i["agent2"] == 0 and i["opus"] == 1 and i["flash"] == 2 and i["submitted"]
                 for i in infos("U2", True))
         and all(i["forecasts"] == 3 and i["agent"] == 0 and i["opus"] == 1 and i["flash"] == 2 and i["submitted"] for i in infos("U2", False))
         and all(out["U2"]["planner"].claude.caps[str(i["post"])] == (frontier.AGENT_SEASONAL_QUESTION_CAP if i["seasonal"]
                 else frontier.CLAUDE_MINIBENCH_QUESTION_CAP) for i in infos("U2"))
         and out["U2"]["planner"].claude.daily_cap == frontier.CLAUDE_DAILY_CAP_TWO_AGENTS),
        ("T: free Flash quota at 0 with Claude on -> no paid Flash (Claude planned, 17 Nov); every question submitted from Claude",
         all(i["submitted"] and i["claude"] >= 1 and i["paid_flash"] == 0 and i["paid_reason"] == frontier.PAID_SKIPPED
             for i in infos("T"))
         and out["T"]["planner"].spend.day_spent() == 0.0),
        ("T2: same, paid day at $0.98 -> the $1.00 day cap refuses paid Flash; Claude still forecasts every question",
         all(i["submitted"] and i["claude"] >= 1 and i["paid_flash"] == 0 for i in infos("T2"))
         and out["T2"]["planner"].spend.day_spent() <= bot_config.PAID_FLASH_DAILY_CAP + 1e-9),
        ("T3: same, paid day at $0.48 -> still no paid Flash while Claude is planned (17 Nov); paid day unchanged",
         all(i["submitted"] and i["paid_flash"] == 0 for i in infos("T3"))
         and abs(out["T3"]["planner"].spend.day_spent() - 0.48) < 1e-9),
        ("T4 (c): free Flash at 0, every question closes within 45 min -> paid Flash allowed next to Claude, within $0.10 a question",
         all(i["submitted"] and i["claude"] >= 1 and i["paid_flash"] >= 1 and i["paid_reason"] == frontier.PAID_WINDOW for i in infos("T4"))
         and all(i["openrouter_spent"] <= bot_config.PAID_FLASH_QUESTION_CAP + 1e-9 for i in infos("T4"))),
        ("T5 (b): free Flash at 0, every Claude call fails -> after the Claude slots the quick forecast uses paid Flash; all submitted",
         all(i["submitted"] and i["claude"] == 0 and i["paid_flash"] >= 1 and i["paid_reason"] == frontier.PAID_SKIPPED
             and i["paid_after_claude"] for i in infos("T5"))
         and all(i["openrouter_spent"] <= bot_config.PAID_FLASH_QUESTION_CAP + 1e-9 for i in infos("T5"))),
        ("T7 (a): Claude off AND every free Flash at 0 -> exactly ONE paid Flash call per question (quick forecast), "
         "no Nemotron, all submitted",
         out["T7"]["planner"].mode == "off" and out["T7"]["calls"].count(bot_config.PAID_FLASH_MODEL.removeprefix("replay/")) == 5
         and not any("nemotron" in c for c in out["T7"]["calls"])
         and all(i["submitted"] and i["models"] == [bot_config.PAID_FLASH_MODEL] for i in infos("T7"))),
        ("T8 (a): same, paid day used up ($1.00) -> no paid call; Nemotron, and the hold exactly as the rule says",
         bot_config.PAID_FLASH_MODEL.removeprefix("replay/") not in out["T8"]["calls"]
         and any("nemotron" in c for c in out["T8"]["calls"])
         and out["T8"]["held"] == out["T8"]["should_hold"]
         and all(i["submitted"] != held for i, held in zip(infos("T8"), out["T8"]["held"]))),
        ("T6 (a): Claude off (ledger unreadable), every free Flash 503 -> paid Flash as before; all submitted",
         out["T6"]["planner"].mode == "off" and all(i["submitted"] and i["paid_flash"] >= 1 and i["paid_reason"] == frontier.PAID_NO_CLAUDE
                                     for i in infos("T6"))),
        ("Agent phases: 0 real calls (every Anthropic request went to the recorded client)",
         all(out[p]["fake"].agent_requests or out[p]["fake"].plain_requests
             for p in ("K", "L", "M", "N", "N2", "O", "P", "Q", "S", "S2", "U1", "U2", "Z", "Z2", "Z3"))),
        *fable_checks(out, infos),
    ]


def fable_checks(out: dict, infos: Any) -> list[tuple[str, bool]]:
    """Plain Fable 5.2 (12 Nov): Z full lineup, Z2 every Fable request refused, Z3 a $11 day."""
    def calls(phase: str, model: str) -> list[dict]:
        claude = out[phase]["planner"].claude
        return [c for e in claude.questions.values() for c in e.get("calls", []) if c["model"] == model]

    def within_caps(phase: str) -> bool:
        claude = out[phase]["planner"].claude
        return all(claude.question_spent(q) <= claude.caps[q] + 1e-9 for q in claude.questions if q in claude.caps)

    z_s, z_m = infos("Z", True), infos("Z", False)
    z2, z3_m = infos("Z2"), infos("Z3", False)
    z4_s, z4_m = infos("Z4", True), infos("Z4", False)
    fable_reqs = out["Z"]["fake"].fable_requests
    return [
        ("Z: seasonal, every type = agent + agent2 + Fable 5.2 + Flash x2 (5 forecasts), submitted",
         len(z_s) == 4 and all(i["agent"] == 1 and i["agent2"] == 1 and i["fable"] == 1 and i["flash"] == 2
                               and i["forecasts"] == 5 and i["submitted"] for i in z_s)),
        ("Z: MiniBench = agent + plain Opus + Fable 5.2 + Flash x2, submitted",
         len(z_m) == 1 and all(i["agent"] == 1 and i["opus"] == 1 and i["fable"] == 1 and i["flash"] == 2
                               and i["submitted"] for i in z_m)),
        ("Z: Fable requests: no thinking, no tool_choice, no tools, effort high, one per question",
         len(fable_reqs) == 5 and all("thinking" not in r and "tool_choice" not in r and "tools" not in r
                                      and r.get("output_config") == {"effort": "high"} for r in fable_reqs)),
        ("Z: every question's Claude spend within its cap (raised by Fable's $0.72)", within_caps("Z")),
        ("Z: MiniBench day limit an explicit $12.50 (architect, 20 Nov; day cap $25)",
         out["Z"]["planner"].claude.minibench_daily_cap == 12.50 and out["Z"]["planner"].claude.daily_cap == 25.0),
        ("Z: claude_first would count Fable (2+ Claude forecasts on every question)",
         all(i["claude"] >= 3 for i in infos("Z"))),
        ("Z2: Fable refuses -> skipped (failed slot), no retry, no backup; every question still submitted",
         len(z2) == 5 and all(i["fable"] == 0 and "anthropic/claude-fable-5-2" in i["failed"] and i["submitted"]
                              and i["agent"] == 1 for i in z2)
         and len(out["Z2"]["fake"].fable_requests) == 5 and len(calls("Z2", FABLE)) == 5
         and all(c.get("stop_reason") == "refusal" for c in calls("Z2", FABLE))),
        ("Z4: seasonal, every type = agent + agent2 + plain Opus + Fable 5.2 + Flash x2 (6 forecasts), submitted (16 Nov)",
         len(z4_s) == 4 and all(i["agent"] == 1 and i["agent2"] == 1 and i["opus"] == 1 and i["fable"] == 1
                                and i["flash"] == 2 and i["forecasts"] == 6 and i["submitted"] for i in z4_s)),
        ("Z4: MiniBench unchanged = agent + plain Opus + Fable 5.2 + Flash x2",
         len(z4_m) == 1 and all(i["agent"] == 1 and i["opus"] == 1 and i["fable"] == 1 and i["flash"] == 2
                                and i["submitted"] for i in z4_m)),
        (f"Z4: seasonal cap ${frontier.AGENT2_SEASONAL_QUESTION_CAP + 0.36 + 0.72:.2f} (+ plain Opus $0.36 + Fable $0.72); "
         "every question's Claude spend within its cap",
         within_caps("Z4") and all(abs(out["Z4"]["planner"].claude.caps[str(i["post"])]
                                       - (frontier.AGENT2_SEASONAL_QUESTION_CAP + 0.36 + 0.72)) < 1e-9 for i in z4_s)),
        ("Z4: day cap $25; MiniBench day limit an explicit $12.50 (architect, 20 Nov)",
         out["Z4"]["planner"].claude.daily_cap == 25.0 and abs(out["Z4"]["planner"].claude.minibench_daily_cap - 12.50) < 1e-9),
        ("C3: 3 seasonal questions at once (agents still running): each = agent + agent2 + Fable + plain Opus "
         "under the $25 day cap (3 x $7.50); all submitted",
         len(infos("C3")) == 3 and out["C3"]["planner"].claude.daily_cap == 25.0
         and all(i["agent"] == 1 and i["agent2"] == 1 and i["fable"] == 1 and i["opus"] == 1 and i["submitted"]
                 for i in infos("C3"))),
        ("C3x: control with the old $20 cap: the 3 at once do NOT all get the full lineup (why $25); all submitted",
         len(infos("C3x")) == 3 and out["C3x"]["planner"].claude.daily_cap == 20.0
         and not all(i["agent"] == 1 and i["agent2"] == 1 and i["fable"] == 1 and i["opus"] == 1 for i in infos("C3x"))
         and all(i["submitted"] for i in infos("C3x"))),
        ("Z4: claude_first combines the 4 Claude forecasts on seasonal (Flash saved, not combined)",
         all(i["claude"] == 4 and i["aggregation"] == "claude" and i["final_is_claude"] for i in z4_s)),
        ("Z3: $11 day: MiniBench = plain Opus + Fable 5.2 + Flash x2 (no agent: Fable follows plain Opus)",
         len(z3_m) == 1 and all(i["agent"] == 0 and i["opus"] == 1 and i["fable"] == 1 and i["submitted"] for i in z3_m)),
    ]


def last_cycle_checks(out: dict, infos: Any) -> list[tuple[str, bool]]:
    """LC1-LC5 (architect, 13 Dec): the last cycle's budget and pacing line (18 Dec -> 7 Jan)."""
    last = bot_config.CLAUDE_LAST_CYCLE_BUDGET

    def planner(phase: str) -> Any:
        return out[phase]["planner"]

    def full_seasonal(phase: str) -> bool:
        return all(i["agent"] == 1 and i["agent2"] == 1 and i["fable"] == 1 and i["submitted"] for i in infos(phase, True))

    lc5 = planner("LC5").claude
    return [
        (f"LC1: 28 Dec noon, ${last * 10.5 / 20:.2f} spent = the line (${last:.0f} x 10.5 of 20 days): budget ${planner('LC1').claude.budget:.2f}, "
         f"pace {planner('LC1').pace}; seasonal agent + agent2 + Fable + plain Opus; MiniBench with the agent",
         planner("LC1").claude.budget == last and planner("LC1").pace == "full" and planner("LC1").mode == "full"
         and abs(planner("LC1").claude.pacing()[2] - last * 10.5 / 20) < 1e-6 and full_seasonal("LC1")
         and all(i["agent"] == 1 and i["submitted"] for i in infos("LC1", False))),
        ("LC2: line + $15 -> paced-1: MiniBench drops the agent, seasonal unchanged",
         planner("LC2").pace == "paced-1" and full_seasonal("LC2")
         and all(i["agent"] == 0 and i["submitted"] for i in infos("LC2", False))),
        ("LC3: line + $25 -> paced-2: seasonal drops agent2 (agent + plain Opus + Fable), MiniBench no agent",
         planner("LC3").pace == "paced-2"
         and all(i["agent"] == 1 and i["agent2"] == 0 and i["submitted"] for i in infos("LC3", True))
         and all(i["agent"] == 0 and i["submitted"] for i in infos("LC3", False))),
        (f"LC4: 3 Jan, $10 left, more than 48 hours before 7 Jan: step-down (mode {planner('LC4').mode}), all submitted",
         not planner("LC4").claude.in_final_hours() and planner("LC4").mode == "low"
         and all(i["agent"] == 0 and i["agent2"] == 0 and i["submitted"] for i in infos("LC4"))),
        (f"LC5: 5 Jan = last 48 hours: full (no step-down with $10 left); day cap ${lc5.daily_cap:.2f} = max($25, $20 + $10); "
         f"day ${lc5.day_spent():.2f} <= cap; the first seasonal question has the full lineup; all submitted",
         lc5.in_final_hours() and planner("LC5").mode == "full" and abs(lc5.daily_cap - 30.0) < 1e-6
         and lc5.day_spent() <= lc5.daily_cap + 1e-9
         and (lambda first: first["agent"] == 1 and first["agent2"] == 1)(infos("LC5", True)[0])
         and all(i["submitted"] for i in infos("LC5"))),
    ]


def report() -> tuple[bool, str]:
    # A-J check the plain lineup: the live agent switch is pinned off here;
    # the agent phases set the planner's switch themselves.
    agent_switch, bot_config.FRONTIER_AGENT_ENABLED = bot_config.FRONTIER_AGENT_ENABLED, False
    # Fable 5.2 (live switch ON since 12 Nov) is pinned off too: phases Z-Z3 set it themselves.
    fable_switch, bot_config.FRONTIER_FABLE_ENABLED = bot_config.FRONTIER_FABLE_ENABLED, False
    # The seasonal plain Opus (live since 16 Nov) too: phase Z4 sets it itself.
    opus_switch, bot_config.FRONTIER_SEASONAL_OPUS_ENABLED = bot_config.FRONTIER_SEASONAL_OPUS_ENABLED, False
    try:
        out = run()
    finally:
        bot_config.FRONTIER_AGENT_ENABLED = agent_switch
        bot_config.FRONTIER_FABLE_ENABLED = fable_switch
        bot_config.FRONTIER_SEASONAL_OPUS_ENABLED = opus_switch

    def infos(phase: str, seasonal: bool | None = None) -> list[dict]:
        return [i for i in out[phase]["infos"] if seasonal is None or bool(i["seasonal"]) == seasonal]

    def mode(phase: str) -> str:
        return out[phase]["planner"].mode

    frontier_phases = ("A", "B", "E", "F", "H", "I", "J")
    a_s, a_m = infos("A", True), infos("A", False)
    d_claude_calls = [m for m in out["D"]["calls"] if m.startswith("anthropic/")]
    f_day = out["F"]["planner"].claude.day_spent()
    r_day = out["R"]["planner"].claude.day_spent()
    r_mini_spent = 8.0 + sum(i["claude_spent"] for i in infos("R", False))
    r_mini_claude = sum(1 for i in infos("R", False) if i["claude"])
    v_mini_spent = sum(i["claude_spent"] for i in infos("V", False))
    v_agent = sum(i["agent"] for i in infos("V", False))
    v_claude = sum(1 for i in infos("V", False) if i["claude"])
    w_claude_budget = out["W"]["planner"].claude
    w_mini = infos("W", False)
    w_mini_spent = sum(i["claude_spent"] for i in w_mini)
    w_agent = sum(i["agent"] for i in w_mini)
    w_opus = sum(1 for i in w_mini if i["claude"])
    w48_budget = out["W48"]["planner"].claude
    w48_mini = infos("W48", False)
    w48_agent_spent = sum(i["claude_spent"] for i in w48_mini if i["agent"])
    w48_agent = sum(i["agent"] for i in w48_mini)
    f48_budget = out["F48"]["planner"].claude
    f48_mini = infos("F48", False)
    w_first_plain = next((n for n, i in enumerate(w_mini) if i["agent"] == 0), len(w_mini))
    checks = [
        ("A: seasonal, every type = Opus 5.5 x2 + Flash x2 (4 forecasts)",
         len(a_s) == 4 and all(i["forecasts"] == 4 and i["opus"] == 2 and i["flash"] == 2 for i in a_s)),
        ("A: MiniBench = Opus 5.5 + Flash x2 (3 forecasts)", all(i["forecasts"] == 3 and i["opus"] == 1 and i["flash"] == 2 for i in a_m)),
        ("A: binary questions with round 1 disagreeing: no round 2 (seasonal and MiniBench)",
         all(not i["round2"] for i in infos("A") if i["type"] == "binary")),
        (f"A: Claude <= ${frontier.CLAUDE_SEASONAL_QUESTION_CAP:.2f} seasonal / ${frontier.CLAUDE_MINIBENCH_QUESTION_CAP:.2f} MiniBench per question",
         all(i["claude_spent"] <= frontier.CLAUDE_SEASONAL_QUESTION_CAP + 1e-9 for i in a_s)
         and all(i["claude_spent"] <= frontier.CLAUDE_MINIBENCH_QUESTION_CAP + 1e-9 for i in a_m)),
        ("Never more than 2 Flash on a question with a Claude forecast (A, B, F, H, I, J)",
         all(i["flash"] <= 2 for p in ("A", "B", "F", "H", "I", "J") for i in infos(p) if i["claude"])),
        ("B ($10 left): seasonal Opus x1 + Flash x2; MiniBench Opus x1 + Flash x2",
         mode("B") == "low" and all(i["opus"] == 1 and i["flash"] == 2 for i in infos("B"))),
        ("C ($4 left): seasonal Opus x1 + Flash x2; MiniBench no Claude (today's setup)",
         mode("C") == "minimal" and all(i["opus"] == 1 and i["flash"] == 2 for i in infos("C", True))
         and all(i["claude"] == 0 and i["flash"] >= 3 for i in infos("C", False))),
        ("C48: last 48 hours, $4 left: full (no step-down): seasonal Opus 5.5 x2 + Flash x2; MiniBench Opus + Flash x2",
         mode("C48") == "full" and all(i["opus"] == 2 and i["flash"] == 2 for i in infos("C48", True))
         and all(i["opus"] == 1 and i["flash"] == 2 for i in infos("C48", False))),
        ("C48u: last 48 hours, cycle budget used up: still full (until a credit error)",
         mode("C48u") == "full" and all(i["opus"] == 2 for i in infos("C48u", True))),
        ("B / C (more than 48 hours left): the floors still apply", mode("B") == "low" and mode("C") == "minimal"),
        (f"D: credit error: {len(d_claude_calls)} Claude call(s), never retried, no Claude backup ({', '.join(_short(m) for m in d_claude_calls)})",
         OPUS_5 not in d_claude_calls and HAIKU not in d_claude_calls and len(d_claude_calls) <= 2),
        ("D: every question still forecast (today's setup)", all(i["submitted"] for i in infos("D"))),
        (f"D: the next run: {out['D_next'][0]} ({out['D_next'][1]})", out["D_next"][0] == "off"),
        ("D: then (14 Nov) off for 1 hour, ONE test call an hour: fails -> stays off, answers -> Claude back on "
         f"({', '.join(f'{m}/{n}' for m, n in out['D_hourly'])})",
         out["D_hourly"] == [("off", 0), ("off", 1), ("off", 0), ("full", 1), ("full", 0)]),
        ("E: GPT on and failing -> its slot answered by Flash, GPT called once per seasonal question",
         all(i["forecasts"] == 5 and i["gpt"] == 0 and i["flash"] == 3 for i in infos("E", True))
         and out["E"]["calls"].count(GPT_SOL) == len(infos("E", True))),
        (f"F: Claude day at $14.50 -> ${f_day:.2f} <= $15.00; every question forecast",
         f_day <= frontier.CLAUDE_DAILY_CAP + 1e-9 and all(i["submitted"] for i in infos("F"))),
        ("F: an Opus slot refused by the day cap passed to a backup that fits (Haiku)", HAIKU in out["F"]["calls"]),
        ("G: ledger unreadable -> no Claude (today's setup)",
         mode("G") == "off" and all(i["claude"] == 0 and i["submitted"] for i in infos("G"))),
        ("H: GPT on, key under $2 -> no GPT; Opus x2 + Flash x2",
         all(i["gpt"] == 0 and i["opus"] == 2 and i["flash"] == 2 for i in infos("H", True)) and GPT_SOL not in out["H"]["calls"]),
        ("I: Opus slower than the planned wait -> cut; every question forecast with Flash",
         all(i["submitted"] and i["opus"] == 0 for i in infos("I"))),
        ("J: every free Flash 503 -> no paid Flash while Claude is planned (17 Nov); submitted from the Opus forecasts",
         all(i["paid_flash"] == 0 and i["opus"] >= 1 and i["submitted"] for i in infos("J"))),
        (f"R: 40-question MiniBench burst from $8: MiniBench Claude stopped by ${out['R']['planner'].claude.minibench_daily_cap:.0f} "
         f"({r_mini_claude} with Claude), day ${r_day:.2f} <= ${frontier.CLAUDE_DAILY_CAP:.0f}",
         r_mini_spent <= out["R"]["planner"].claude.minibench_daily_cap + 1e-9 and r_day <= frontier.CLAUDE_DAILY_CAP + 1e-9
         and 0 < r_mini_claude < 40 and len(infos("R")) == 41 and all(i["submitted"] for i in infos("R"))),
        ("R: the seasonal question after the burst still gets both Opus slots",
         [i["opus"] for i in infos("R", True)] == [2]),
        (f"V: 60-question MiniBench burst: every question gets Claude ({v_claude} of 60; {v_agent} with the agent, then plain Opus from "
         f"${frontier.CLAUDE_MINIBENCH_AGENT_DAY_LIMIT:.2f}), MiniBench Claude ${v_mini_spent:.2f} < ${out['V']['planner'].claude.minibench_daily_cap:.2f}",
         len(infos("V", False)) == 60 and v_claude == 60 and all(i["submitted"] for i in infos("V", False))
         and 0 < v_agent < 60 and v_mini_spent < out["V"]["planner"].claude.minibench_daily_cap),
        (f"V: from ${frontier.CLAUDE_MINIBENCH_AGENT_DAY_LIMIT:.2f}, plain Opus only (no agent) on MiniBench: the last 20 questions have no agent",
         all(i["agent"] == 0 for i in infos("V", False)[-20:])),
        ("V: the seasonal question after the burst still gets both agents",
         [(i["agent"], i["agent2"]) for i in infos("V", True)] == [(1, 1)]),
        (f"W: $11 seasonal day + 40 MiniBench: plain Opus until the $12.50 MiniBench limit ({w_opus} of 40; "
         f"{w_agent} with the agent), then Flash only; all submitted; MiniBench's own Claude ${w_mini_spent:.2f} "
         f"(ledger ${w_claude_budget.minibench_day_spent():.2f})",
         len(w_mini) == 40 and 0 < w_opus < 40 and all(i["submitted"] for i in w_mini)
         and all(i["opus"] == 1 or i["claude"] == 0 for i in w_mini)
         and abs(w_claude_budget.minibench_day_spent() - w_mini_spent) < 1e-6),
        (f"W: the day starts at $11, over the ${frontier.CLAUDE_MINIBENCH_AGENT_WHOLE_DAY_LIMIT:.2f} whole-day agent stop: "
         f"no MiniBench agent ({w_agent} of 40), plain Opus + Flash x2",
         w_agent == 0 and all(i["opus"] <= 1 for i in w_mini)),
        (f"W: whole day before the seasonal question ${out['W']['before_seasonal']:.2f} <= "
         f"${w_claude_budget.minibench_daily_cap:.2f}; after it ${w_claude_budget.day_spent():.2f} <= ${frontier.CLAUDE_DAILY_CAP_TWO_AGENTS:.2f}",
         w_claude_budget.minibench_daily_cap == 12.50 and w_claude_budget.daily_cap == 25.0
         and 12.50 - 0.36 < out["W"]["before_seasonal"] <= w_claude_budget.minibench_daily_cap + 1e-9
         and w_claude_budget.day_spent() <= frontier.CLAUDE_DAILY_CAP_TWO_AGENTS + 1e-9),
        (f"W48: last 48 hours, 60 MiniBench: the agent keeps going past the $5 / $10 sub-limits ({w48_agent} of 60 with "
         f"the agent, ${w48_agent_spent:.2f} on them; V without the rule: {v_agent})",
         w48_budget.in_final_hours() and w48_agent > v_agent
         and w48_agent_spent > frontier.CLAUDE_MINIBENCH_AGENT_WHOLE_DAY_LIMIT and all(i["submitted"] for i in w48_mini)),
        (f"W48: MiniBench stops at its day limit: day before the seasonal question ${out['W48']['before_seasonal']:.2f} <= "
         f"${w48_budget.minibench_daily_cap:.2f}; after it ${w48_budget.day_spent():.2f} <= the day cap "
         f"${w48_budget.daily_cap:.2f} ($30 left: max($20, $0 + $30), 17 Nov)",
         out["W48"]["before_seasonal"] <= w48_budget.minibench_daily_cap + 1e-9
         and w48_budget.daily_cap == 30.0 and w48_budget.day_spent() <= w48_budget.daily_cap + 1e-9),
        (f"F48: final-hours day ($8 spent, $17.59 left): day cap ${f48_budget.daily_cap:.2f}, "
         f"MiniBench limit ${f48_budget.minibench_daily_cap:.2f}",
         f48_budget.in_final_hours() and _close(f48_budget.daily_cap, 25.59) and _close(f48_budget.minibench_daily_cap, 18.09)),
        (f"F48: MiniBench runs past the normal $12.50 and stops at its limit: day before the seasonal question "
         f"${out['F48']['before_seasonal']:.2f} (in ($12.50, ${f48_budget.minibench_daily_cap:.2f}]); "
         f"{sum(1 for i in f48_mini if i['claude'])} of {len(f48_mini)} MiniBench with Claude, all submitted",
         12.50 < out["F48"]["before_seasonal"] <= f48_budget.minibench_daily_cap + 1e-9
         and all(i["submitted"] for i in f48_mini)),
        (f"F48: the seasonal question after the burst keeps agent + agent2 + Fable + plain Opus; "
         f"day after it ${f48_budget.day_spent():.2f} <= ${f48_budget.daily_cap:.2f}",
         [(i["agent"], i["agent2"], i["fable"], i["opus"]) for i in infos("F48", True)] == [(1, 1, 1, 1)]
         and f48_budget.day_spent() <= f48_budget.daily_cap + 1e-9),
        (f"F48: every question's Claude spend within its cap (seasonal ${frontier.AGENT2_SEASONAL_QUESTION_CAP + 0.36 + 0.72:.2f}, "
         f"MiniBench ${frontier.AGENT_MINIBENCH_QUESTION_CAP + 0.72:.2f})",
         all(i["claude_spent"] <= frontier.AGENT2_SEASONAL_QUESTION_CAP + 0.36 + 0.72 + 1e-9 for i in infos("F48", True))
         and all(i["claude_spent"] <= frontier.AGENT_MINIBENCH_QUESTION_CAP + 0.72 + 1e-9 for i in f48_mini)),
        ("W48: the seasonal question after the burst still gets both agents",
         [(i["agent"], i["agent2"]) for i in infos("W48", True)] == [(1, 1)]),
        ("W: the seasonal question after the burst still gets both agents",
         [(i["agent"], i["agent2"]) for i in infos("W", True)] == [(1, 1)]),
        ("A (mode all, test switch): every question combined from every forecast",
         all(i["aggregation"] == "all" and i["final_is_all"] for i in infos("A"))),
        (f"Live default aggregation (architect, 14 Nov): {bot_config.AGGREGATION_MODE}",
         bot_config.AGGREGATION_MODE == "claude_first"),
        ("X (claude_first): seasonal, every type, Opus x2 + Flash x2: submitted = the 2 Opus forecasts combined; "
         "Flash still ran and is saved, not combined",
         len(infos("X", True)) == 4 and all(i["aggregation"] == "claude" and i["final_is_claude"] and i["flash"] == 2
                                              and i["opus"] == 2 and i["submitted"] for i in infos("X", True))),
        ("X: on binary the Flash-free result differs from the all-forecast one (Opus 70%, Flash 20%)",
         all(not i["final_is_all"] and i["final_binary"] is not None and i["final_binary"] > 0.6
             for i in infos("X", True) if i["type"] == "binary")),
        ("X: MiniBench (1 Claude + Flash x2): Claude alone submitted, no Flash mix (architect, 16 Nov)",
         all(i["aggregation"] == "claude" and i["final_is_claude"] and not i["final_is_all"] and i["submitted"]
             for i in infos("X", False))),
        ("B ($10 left, live claude_first): one Opus per question -> Opus alone submitted on every question (16 Nov)",
         all(i["aggregation"] == "claude" and i["final_is_claude"] and i["opus"] == 1 and i["submitted"] for i in infos("B"))),
        ("Y (claude_first, two seasonal agents): seasonal agent + agent2 combined only; MiniBench agent + plain Opus only",
         all(i["aggregation"] == "claude" and i["final_is_claude"] and i["flash"] == 2 and i["submitted"] for i in infos("Y"))
         and all(i["agent"] == 1 and i["agent2"] == 1 for i in infos("Y", True))),
        ("Modes: A, B, E, F, H, I, J frontier; G off", all(mode(p) != "off" for p in frontier_phases) and mode("G") == "off"),
        *agent_checks(out, infos),
    ]
    checks += last_cycle_checks(out, infos)
    ok = all(c for _, c in checks)
    lines = ["## Frontier lineup rehearsal (recorded replies, 0 model calls, $0)", "",
             f"Budget ${BUDGET:.0f} per cycle; caps ${frontier.CLAUDE_DAILY_CAP:.0f}/UTC day, "
             f"${frontier.CLAUDE_SEASONAL_QUESTION_CAP:.2f} seasonal / ${frontier.CLAUDE_MINIBENCH_QUESTION_CAP:.2f} MiniBench "
             f"per question (Claude); at most {frontier.FLASH_FORECASTS} Flash per question.", ""]
    titles = {"A": "A. Full", "B": "B. Under $12 left", "C": "C. Under $5 left", "D": "D. Credit balance too low",
              "E": "E. GPT on and failing", "F": "F. Claude day at $14.50", "G": "G. Claude ledger unreadable",
              "H": "H. GPT on, OpenRouter key under $2", "I": "I. Opus slower than the planned wait",
              "J": "J. Every free Flash 503", "K": "K. Agent: full path", "L": "L. Agent past its 7-minute cap",
              "L2": "L2. Agent and plain Opus too slow", "M": "M. Agent tool failures", "N": "N. Agent near its tool caps",
              "N2": "N2. Agent tool caps used at a pause", "O": "O. Agent credit error", "P": "P. Question near its cap",
              "Q": "Q. Claude day at $14.00", "R": "R. MiniBench burst of 40 from a $8 Claude day",
              "S": "S. Two seasonal agents (test switch)", "T": "T. Free Flash quota at 0: paid Flash planned",
              "T2": "T2. Free Flash at 0, paid day at $0.98", "T3": "T3. Free Flash at 0, paid day at $0.48",
              "T4": "T4. Free Flash at 0, closing within 45 min (paid allowed)",
              "T5": "T5. Free Flash at 0, every Claude call fails (paid after Claude)",
              "T6": "T6. Claude off, every free Flash 503 (paid allowed)",
              "T7": "T7. Claude off, every free Flash at 0 (one paid call)",
              "T8": "T8. Claude off, every free Flash at 0, paid day used up (Nemotron)", "S2": "S2. Two seasonal agents both past their cap",
              "U1": "U1. Pacing: paced-1 (line + $15)", "U2": "U2. Pacing: paced-2 (line + $25)",
              "LC1": "LC1. Last cycle, 28 Dec noon, on the line", "LC2": "LC2. Last cycle, 28 Dec, line + $15",
              "LC3": "LC3. Last cycle, 28 Dec, line + $25", "LC4": "LC4. Last cycle, 3 Jan, $10 left (more than 48 h)",
              "LC5": "LC5. Last cycle, 5 Jan (last 48 h), $10 left, $20 spent today",
              "V": "V. MiniBench burst of 60 from a $0 Claude day",
              "W": "W. $11 seasonal day, then a MiniBench burst of 40 (stops at $12.50)",
              "W48": "W48. MiniBench burst of 60 in the last 48 hours of a cycle",
              "F48": "F48. Final-hours day: $8 spent, $17.59 left (day cap $25.59), MiniBench burst of 80",
              "X": "X. Aggregation claude_first (test switch): Opus x2 + Flash x2",
              "Y": "Y. Aggregation claude_first (test switch): two seasonal agents",
              "Z": "Z. Fable 5.2 extra voice (test switch): two seasonal agents",
              "Z2": "Z2. Fable 5.2 refuses every request",
              "C3": "C3. 3 seasonal questions at once, $25 day cap (20 Nov)", "C3x": "C3x. The same with the old $20 cap (control)",
              "Z4": "Z4. Seasonal plain Opus (test switch): two agents + plain Opus + Fable 5.2", "Z3": "Z3. Fable 5.2, one MiniBench question on a $11 Claude day (burst)"}
    for phase, title in titles.items():
        lines += [f"### {title} (mode {mode(phase)})", "", *_rows(out[phase]["infos"]), ""]
    lines += [f"- {text}: **{'yes' if good else 'NO'}**" for text, good in checks]
    return ok, "\n".join(lines)


if __name__ == "__main__":
    ok, text = report()
    print(text)
    summary = os.getenv("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as f:
            f.write(text + "\n")
    sys.exit(0 if ok else 1)
