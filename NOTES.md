# NOTES

## What's live (switches and settings; updated 16 Nov 2026)

Every on/off switch and key setting, its current value, what it does, and the PR. Change one = a PR
(the tier rules in CLAUDE.md apply). Emergency stop: repo variable `BOT_ENABLED` = `false`.

| Switch / setting | Where | Now | What it does | PR |
|---|---|---|---|---|
| `BOT_ENABLED` | repo variable | `true` | Master switch: real-question workflows exit at once unless `true` | #15 |
| Spend rules (16 Nov) | CLAUDE.md | Claude via `ANTHROPIC_API_KEY` (Console credits, no card, no auto-reload): $200 per cycle, cycles 18th 00:00 UTC -> 18th; $25/UTC day with two agents (20 Nov; was $20); per question $1.50 seasonal / $0.60 MiniBench (agent: $7.10 seasonal with two agents (20 Nov research depth; was $5.30) / $1.60 MiniBench; + $0.72 with plain Fable); MiniBench day limit an explicit $12.50 with two agents (20 Nov; was $20 minus one seasonal reservation, $14.40); step-downs low < $12 / minimal < $5 only while > 48 h of the cycle remain; last 48 h: full until a credit error (1 h off, then one Haiku test call per hour), and the day cap = max($25, today's Claude spend + the cycle's dollars left), MiniBench max($12.50, that - one seasonal reservation) (17 Nov; lineup line shows "day cap $X (last 48 hours)" when raised). OpenRouter: paid Flash and the Kimi shadow within their caps; new key since 15 Nov 23:31:40 UTC ($10 of credit); stop everything above the ledger or above $3.50/UTC day | #199, #200, #208, #210 |
| `FRONTIER_ENABLED` | `bot_config.py` (#140; switch PR 3, 21 Oct) | **ON** | `frontier.py`: seasonal = agent + agent2 + plain Fable 5.2 + Flash x2 (+ plain Opus 5.5 once #212 merges); MiniBench = agent (MiniBench rules) + plain Opus + Fable + Flash x2; GPT-5.6 Sol off; budget, caps, pacing and step-downs as in the Spend rules row | #140, #146, #155, #199, #210 |
| `AGGREGATION_MODE` / `CLAUDE_FIRST_MIN` | `bot_config.py` / `aggregation.py` | **`claude_first`** (14 Nov, #203) / **1** (16 Nov, #211) | With 1+ Claude forecasts only the Claude forecasts are combined (one is submitted alone); Flash only with no Claude forecast. Monitor: at 25+ agent-era resolved, alert if worse than "all" by > 0.05/question (`status/claude_first.json`) | #203, #211 |
| Stretch monitor | `stretch_monitor.py` (Scoreboard) | ON (monitor only) | Agent-era resolved binary: stretch k = 1.2 / 1.5 vs submitted, logged shadows, leave-one-out; `status/stretch_monitor.json`; health warns "report due" at 30 | #214 |
| Monday standings | `standings.py` (health, Mondays) | ON | Rank / score / prize per tournament, plus the top-50 line (#50's score and prize, our gap and its weekly change) | #213 |
| `FRONTIER_AGENT_ENABLED` | `bot_config.py` (#146; switch-on PR) | ON | One Opus slot becomes an agent (Opus 5.5 + Anthropic web_search / web_fetch, metaculus.com blocked; question caps $3.00 seasonal / $1.60 MiniBench while it runs; MiniBench = agent + plain Opus + Flash x2); merges after PR 3 is live; switch-on waits for the architect's "go" | #146 |
| `FRONTIER_FABLE_ENABLED` | `bot_config.py` (architect, 12 Nov) | **ON** | Plain Fable 5.2 (`claude-fable-5-2`, $8 / $40 per M, effort high, no tools, no thinking parameter, no tool_choice) as an EXTRA Claude voice in full mode: seasonal = agent + agent2 + Fable + Flash x2, MiniBench = agent + plain Opus + Fable + Flash x2 (only where plain Opus runs: the busy-day rules). Question caps + $0.72 (its reservation: 10k in, 16k out); $20 day cap and pacing unchanged; MiniBench day limit $14.70 (12 Nov; was $15.40: $20 - agent + agent2 + Fable $5.24 -> $5.30). No backup, one try: a failure, refusal (`stop_reason` "refusal") or cap refusal skips it. Not in low / minimal mode. Counts as a Claude forecast for claude_first; scored per model in the Scoreboard. Test Bot `frontier_path=both` = 4 seasonal types + 1 MiniBench binary | 12 Nov |
| `FRONTIER_SEASONAL_OPUS_ENABLED` | `bot_config.py` (architect, 16 Nov) | **ON** | Plain Opus 5.5 next to the two seasonal agents in full mode: seasonal = agent + agent2 + Fable 5.2 + plain Opus + Flash x2 (plain Opus was the best replay model, +0.110/q). Seasonal question cap + $0.36 (its reservation): $5.30 + $0.36 + Fable $0.72 = $6.38; the seasonal room under the $20 day cap + $0.36: MiniBench day limit $14.40 (was $14.70). Refused (day / question cap): skipped. Not with one agent (already agent + plain Opus), not in paced-2, low or minimal mode. MiniBench unchanged | 16 Nov |
| `FRONTIER_SEASONAL_AGENTS` | `bot_config.py` (item C, #155) | **2** (ON) | 2: seasonal = agent + agent2 (6 searches / 2 fetches, 600k input, $2.86 reserve since 20 Nov; was 4 / 2, 300k, $1.64) + Flash x2, each agent with its own plain Opus fallback; seasonal cap $4.70, Claude day cap $20 (MiniBench limit $9). Test Bot lineup `frontier-agents2`. Switch-on: the architect (about Sat 24 Oct) | item C |
| `ACTIVE_LINEUP` | `bot_config.py` | `gemini-free` | Free Google AI Studio key: 4 Flash forecasters, Flash-Lite for research/parsing | #8, #9 |
| Credits lineup | `bot_config.py` (`credits`) | OFF all season: no credits (Metaculus, 5 Oct) | Opus 5.5 / GPT-5.6 Sol / Gemini 3.6 Flash tiers; Flash slot tries the free key first; switch-on checklist PLAN.md 6b | #23, #74, #79 |
| Gemini daily limits | `bot_config.GEMINI_DAILY_LIMITS` | Flash 20, Flash-Lite 400 (3.1-preview shares 3.1) | Per-model quota ledger; every attempt counts | #60, #69 |
| Reserve | `GEMINI_FREE_RESERVE` | 20% | Held back for a question's first forecast, emergencies, research | #9 |
| `EXTRA_FORECASTS_ENABLED` | `bot_config.py` | ON | Up to 5 (binary) / 6 (numeric, MC) forecasts when non-reserve quota is spare; 25 questions/day expected while MiniBench is active | #85, #89 |
| `PAID_FLASH_FALLBACK` | `bot_config.py` | **ON** (Tony, 30 Sep; key limit $8, $15 since 21 Oct, $25 since 22 Oct; new key, $10, since 15 Nov 23:31 UTC) | gemini-free: a Flash chain that can't answer ends with one paid OpenRouter Gemini 3.6 Flash call, only until the question has 3 real forecasts (extra slots free only); caps $0.10/question, $1.00/UTC day (MiniBench too since 3 Nov; was only under $0.50); fail closed; **17 Nov (architect): only when Claude can't help**: (a) no Claude forecast planned (Claude off, credit error, caps refused), (b) every Claude slot finished with nothing readable (main.py's quick forecast after them), (c) closing within the 45-min window; otherwise the Flash slots are free only (still scored). (a) with every free Flash at 0 still reaches ONE paid call (the quick forecast) before Nemotron; a paid-cap refusal -> Nemotron + the hold as before (17 Nov, 11:20 UK). Public plan line: "paid Flash: skipped (Claude planned)" / "allowed (...)" | #104, #108, #120, #122 |
| Backup chain | `BACKUP_FORECASTS`, `BACKUP_FORECAST_MODEL` | 2 x Nemotron Ultra `:free` | No Flash answer and (closing within 45 min or all Flash out of quota): Nemotron x2 first, Flash-Lite only if Nemotron gives nothing | #67 |
| Emergency window | `main.EMERGENCY_WINDOW` | 45 min | When the backup chain may use the Flash-Lite reserve | #59, #67 |
| Nemotron-only hold | `main.holds_nemotron_only`, `NEMOTRON_HOLD_UNTIL` | 00:30 UTC | Only Nemotron answered (any type) and the question closes after the next 00:30 UTC: not submitted, a later run retries; the 45-min window still submits whatever we have (architect, 16 Nov) | #216 |
| `STRETCH_K` | `forecast_safety.py` | 1.0 (off) | Log-odds stretch of the binary median (shadows 1.2 / 1.5 are logged) | #16, #44 |
| `MARKET_MODE` | `bot_config.py` | `off` | Market matching (code kept; manual Market matches workflow) | #26, #30 |
| `REFEREE_ENABLED` | `shadow.py` | **`True`** (22 Oct) | Referee shadow: Opus 5.5 via the Claude budget on disagreeing binary questions, never submitted (built off in #148, after #146; switch-on is its own one-line PR once the agent is live) | #27, #148 |
| `FOLLOWUP_ENABLED` | `followup.py` | ON | Round 1 disagrees: 2 follow-up queries, "Follow-up findings" section, round 2 uses it | #86 |
| `WIKIPEDIA_ENABLED` | `wikipedia.py` | ON | Up to 3 entity summaries as "Background (Wikipedia)" (<= 800 tokens) | #87 |
| Official data line | `hard_data.py` (no switch) | ON | FRED / CoinGecko line in the dossier; exact match feeds the unit check; stand-in warning | #62, #68 |
| Typical change line | `window_baseline.typical_change_line` (no switch) | ON | Right after the official data line: "Typical change over <horizon>: 10-90% range of past moves = <low> to <high> (<n> past periods)": the window baseline's method (past windows, +/-25% level filter, ratio for prices/coins), end value, horizon = latest data date to resolution; none under 30 periods (architect, 16 Nov) | #217 |
| `YAHOO_ENABLED` | `hard_data.py` | ON, but Yahoo answers 429 | Stocks/indices/commodities/FX via Yahoo; blocked, skipped gracefully (stocks not covered) | #87 |
| Shadow forecaster | `SHADOW_FORECAST_MODEL` | Nemotron Ultra `:free` | After each live forecast; never submitted; scored | #61 |
| `GPT_SHADOW_ENABLED` | `bot_config.py` (gpt_shadow.py) | OFF (28 Oct, architect; ON 22-28 Oct; built OFF in #170) | End of run: OpenRouter `openai/gpt-6.1-sol` + native web search (3 searches asked) on the question's dossier, every live question and type; private `<log>_shadows.json` only, never submitted; $0.25/question, $1.50/UTC day, MiniBench only under $1.00, seasonal first, none under $2 key left | this PR |
| `KIMI_SHADOW_ENABLED` | `bot_config.py` (kimi_shadow.py) | **OFF** (17 Nov, architect: 47 resolved, -0.109/q vs claude_first, numeric -0.320, -0.071 vs submitted; code and Scoreboard rows kept). Was ON from 28 Oct (architect pre-approval: Test Bot 40732320965 search 4/4, $0.022-0.025 a call; built OFF in #178) | End of run: OpenRouter `moonshotai/kimi-k3` pinned to `KIMI_SHADOW_PROVIDER` (`relace/fp4`, no fallbacks) + the web search server tool on Exa (max_uses 3, 5 results, metaculus.com excluded) on the question's dossier; private shadows file only, never submitted; the GPT shadow's caps. Standing rule (architect, 31 Oct, pre-approved): if `relace/fp4` fails on every call for 24 hours, re-pin to Relace's current endpoint (or, if Relace is gone, the cheapest OpenRouter provider of `moonshotai/kimi-k3` that supports search), record the change date in the shadows file, replay Test Bot, merge, then tell the architect. One failure alone (e.g. 46287, 31 Oct 00:03 UTC, NotFoundError) is not a reason. No-search answers (architect, 1 Nov): a reply that cited 0 domains = "no search"; the Scoreboard scores Kimi on all answers, on searched answers only (`kimi-shadow (searched)`), and counts the no-search ones; the daily report shows "Kimi: N calls, M without search, K failed" (last 24 hours; a warning only when every call failed) | this PR |
| Zero-cost shadows | `shadow.py`, `window_baseline.py` | ON | Stretch, mean, geo-mean, trimmed-mean, MC mean, numeric mean-cdf/uniform, window baseline (replaced the random walk, 1 Oct), window-blend (50/50 live + window, 21 Oct) | #27, #44, #63, #110 |
| Consistency shadow | `consistency.py` (no switch) | ON | Sibling ladders; isotonic "consistent" shadow; never submitted | #78 |
| Replay lab | `lab.py`, workflow Replay lab | ON (daily, last 3 h Pacific) | E1-E4 on frozen dossiers after resolution; Nemotron <= 300/day; since PR L (21 Oct): own queue (`replay-lab`, never delays a live run), no Gemini, ends by minute 8 | #92, PR L |
| Spend guards | `spend.py` | ON (credits only) | Per-question cap 2x tier cost, daily cap 2x target, key backstop, never re-buy, fail closed | #81 |
| Health check start | `health_dispatch.py` | ON | First tournament run after 06:00 UTC starts health.yml | #84 |
| MiniBench discovery | `minibench.py` | ON | Slug + remembered rounds + 20-id scan every run; newest running round | #41, #90 |
| Run timing | `run_timing.py` | ON | One run queue, research soonest-closing first; research 4 min; forecasting stages 12 min (planned forecasts waited for until minute 9); no new question after 30 min; shadows at the run's end only before minute 45 (end by 47); log saved at submission, shadows in `<log>_shadows.json` | #96, #98, #99 |


Findings from Task 1 (checked 2026-09-27).

## forecasting-tools version

- Now **0.3.1** (latest on PyPI). The lock file had 0.2.92.
- 0.2.92 still pointed at Summer 2026. 0.3.1 is the first line with Fall 2026 built in.
- Blocker we worked around: `metaculus-bot-review` 0.1.1 (optional review tool) requires
  forecasting-tools `<0.3`. Upstream hit the same wall and stayed on 0.2.92.
  We removed it from `pyproject.toml`; the review workflow now runs it in its own
  isolated install with `pipx run`, so both keep working.

## Tournament constants (in `MetaculusClient`, 0.3.1)

| Constant | Value | Fall 2026? |
|---|---|---|
| `CURRENT_AI_COMPETITION_ID` | `FE_FALL_2026_ID` = 33121 (`fall-futureeval-2026`) | Yes |
| `CURRENT_MINIBENCH_ID` | `"minibench"` (a generic slug, not a season-specific one) | Depends on what Metaculus points that slug at; confirm in an Actions run (the Metaculus API blocks requests from outside without a token) |
| `CURRENT_METACULUS_CUP_ID` | `METACULUS_CUP_FALL_2026_ID` = 33108 | Yes |

- Our `main.py` still uses the SDK constant and Summer URLs. Task 2 hard-codes
  `fall-futureeval-2026` instead.
- bot-testing-area is id 32977 (used by `--mode test_questions` via the slug `bot-testing-area`).
- 0.3.1 ships an official `FallTemplateBot2026` ("identical to SummerTemplateBot2026") with one
  useful change: for `asknews/news-summaries` it sends only the question text as the search query,
  not the long assistant prompt. Worth copying in Task 3.

## Secret names the code reads

Our code (`main.py` → `bot_helpers.check_environment`):
- `METACULUS_TOKEN` (required; the run stops without it)
- `OPENROUTER_API_KEY`, `OPENAI_API_KEY`, `ANTHROPIC_API_KEY` (only checks that one exists)

The library (forecasting-tools 0.3.1):
- `METACULUS_TOKEN`: Metaculus API, and the `metaculus/` LLM proxy
- `OPENROUTER_API_KEY`: any `openrouter/...` model
- `ASKNEWS_CLIENT_ID` + `ASKNEWS_SECRET` (preferred), **or** `ASKNEWS_API_KEY`: AskNews research
- `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `PERPLEXITY_API_KEY`, `EXA_API_KEY`: other providers
  (we will not use these; ZERO SPEND)

Before Task 3 the workflows passed: `METACULUS_TOKEN, PERPLEXITY_API_KEY, EXA_API_KEY, OPENAI_API_KEY,
OPENROUTER_API_KEY, ANTHROPIC_API_KEY, ASKNEWS_CLIENT_ID, ASKNEWS_SECRET`. They do **not** pass
`ASKNEWS_API_KEY`.

**Secrets in the repo (27 Sep 2026): `METACULUS_TOKEN`, `OPENROUTER_API_KEY`, `ASKNEWS_API_KEY`.**
AskNews uses **one API key** (`ASKNEWS_API_KEY`), not a client ID + secret. The library accepts
either. PLAN.md section 2 still lists `ASKNEWS_CLIENT_ID`/`ASKNEWS_SECRET`; the architect should
update it. Since Task 3 the workflows pass only these three secrets.

**Danger:** if no `llms=` are configured, the library picks defaults by which keys exist. With
`OPENROUTER_API_KEY` set, it picks `openrouter/openai/gpt-4o` (paid) for forecasting, and
`gpt-4o-mini` (paid) for parsing and summaries. With a $0 key these calls fail. With the credit key
they spend. Task 3 must set every model explicitly.

## How several predictions are combined

Each question gets `research_reports_per_question × predictions_per_research_report`
predictions (currently 1 × 5 = 5), then:

- **Binary:** median of the probabilities. We also clamp each prediction to 1%–99% before that.
- **Multiple choice:** mean (average) probability per option. All predictions must list the
  same options.
- **Numeric / discrete / date:** each prediction becomes a CDF on the same x-axis; the
  **median at each point** of the CDF is taken.

**Stretch monitor (16 Nov 2026, `stretch_monitor.py`; monitor only, no live change).** Every Scoreboard
run scores agent-era resolved binary questions: the submitted p stretched in log-odds by k = 1.2 / 1.5
(then the 2-98% clip) vs submitted, the logged "stretch-1.2" / "stretch-1.5" shadows (stretch of the
every-forecast median), and a leave-one-out best k (1.0 / 1.2 / 1.5). Numbers in fall26-data
`status/stretch_monitor.json` and the private Scoreboard report; the daily health check shows the count
and warns "report due" at 30 questions (Claude Code reports to the architect).

**Aggregation mode (8 Nov 2026, `aggregation.py`; ON since 14 Nov: `bot_config.AGGREGATION_MODE = "claude_first"`).**
`"claude_first"` combines only the Claude Opus forecasts (agent1, agent2, plain Opus 5.5,
Opus fallbacks, Fable 5.2; not Haiku) when 1+ was read (architect, 16 Nov; was 2+): exactly one
Claude forecast is submitted alone (no Flash mix); 0 Claude forecasts: everything (Flash).
Flash still runs, is saved and scored; the free shadow variants still use every forecast; a
Claude-only combine that fails falls back to everything. The private question log notes the
choice (`aggregation`: mode, used, Claude forecasts, forecasts). Test Bot input
`aggregation_mode` sets it for one run. Switch-on only by the pre-registered rule (architect,
8 Nov): 25+ agent-era resolved questions, claude_first beats submitted by more than +0.10 log
score per question (all types), and is not worse than -0.05 on binary. The Scoreboard checks
it on every run (`status/claude_first.json` + its private report); the daily health check
shows counts and yes/no only, and warns when all three hold (then the one-line PR is
pre-approved; merge after a green live run, tell the architect).
**Switched on 14 Nov** by the architect (Tier C, pre-approved), ahead of the 25-question rule: live 13 agent-era
questions (+0.111/q all types, binary -0.030) and the replay on 67 (claude_first +0.069/q, Flash -0.052/q;
`lab/claude_measure.md`). The rule check stays in the Scoreboard as a monitor: at 25+ agent-era questions, if
claude_first is worse than "all" by more than 0.05/q on all types, tell the architect at once. Since the switch
"submitted" is claude_first, so the Scoreboard also scores "all" (every live forecast combined) on each question
(architect, 14 Nov; Tier A): `status/claude_first.json` `monitor` {questions, gain_vs_all, alert}; the private
report has an "All" column; the daily health line says "monitor ok" or warns "monitor ALERT ... tell the architect
at once" (counts and yes/no only).

## OpenRouter model IDs and "high reasoning"

With LiteLLM, prefix each with `openrouter/`. Prices are per million tokens (input / output).

| Model | OpenRouter ID | Price |
|---|---|---|
| Claude Opus 5.5 | `anthropic/claude-opus-5.5` | $4 / $20 |
| Claude Fable 5.1 | `anthropic/claude-fable-5.1` | $10 / $50 |
| GPT-5.6 Sol | `openai/gpt-5.6-sol` | $2 / $10 |
| Gemini 3.6 Flash | `google/gemini-3.6-flash` | $0.75 / $3.75 |

All four support OpenRouter's `reasoning` parameter. To ask for high reasoning, use
OpenRouter's unified form:

```python
GeneralLlm(
    model="openrouter/anthropic/claude-opus-5.5",
    temperature=None,  # leave unset for reasoning models
    extra_body={"reasoning": {"effort": "high"}},
)
```

Tested locally against a dummy server (no real call, $0): `extra_body={"reasoning": {...}}`
and `reasoning={"effort": "high"}` both send `"reasoning": {"effort": "high"}`.
`reasoning_effort="high"` sends the OpenAI-style top-level `reasoning_effort` instead.
We use the `extra_body` form because it is OpenRouter's documented one and works the same
for all four.

LiteLLM (1.80.10) has prices for all four, so cost tracking works
(`ForecastReport.price_estimate`, per question).

Free models that support structured output (candidates for the `:free` forecaster):
`nvidia/nemotron-3-super-120b-a12b:free`, `qwen/qwen3.8-27b:free`.

## Model settings (Task 3)

All model choices are in `bot_config.py`:
- **Free lineup (active):** `openrouter/nvidia/nemotron-3-ultra-550b-a55b:free` (since 28 Oct; the
  `nemotron-3-super-120b-a12b:free` variant was removed from OpenRouter, HTTP 404) as forecaster and
  parser. 1 forecast per question, 1 parse, no research summary, to stay inside free rate limits.
  The code refuses to use a non-`:free` model in this lineup, and refuses to run any mode except
  `test_questions` with it.
- **Credit lineup (prepared, off):** Claude Opus 5.5 with high reasoning, timeout 600 s, 3 tries,
  5 forecasts per question; Gemini 3.6 Flash as parser and summarizer.
  Switch with `USE_CREDIT_KEY_LINEUP = True`, only once the credit key is in.
- **Research:** AskNews news summaries. Only the question text is sent as the search query
  (as in Metaculus's `FallTemplateBot2026`).
- A test run forecasts the first open question of each type (binary, numeric, discrete,
  multiple choice) in the bot-testing-area, not all of them.
- The Actions run summary shows a cost-per-question table (id, type, status, cost only).

## Plan B: free Gemini key (27 Sep 2026)

Secret `GEMINI_API_KEY`: Google AI Studio free tier, no billing.

**What the key can use** (Credit check run on the Plan B branch,
https://github.com/tonyelfilali-collab/fall26-bot/actions/runs/36331438194):
- It lists 30+ Gemini models, including `gemini-3.6-flash`, and also the newer `gemini-3.7-flash`,
  `gemini-3.8-flash`, `gemini-3.5-flash`, `gemini-3.1-pro-preview` and `gemini-2.5-pro`.
- One test call to `gemini-3.6-flash` with thinking level "high" worked: HTTP 200, 146 thinking
  tokens for a one-word answer, so high reasoning is supported and on.
- **Rate limits (AI Studio rate-limit page, 27 Sep 2026):** Gemini 3.6 Flash free tier = **5
  requests/minute, 250K tokens/minute, 20 requests/day**. Limits are per project (not per key),
  and the day resets at midnight Pacific (07:00 UTC in summer time). Limits are listed per
  model, so other Gemini models have their own separate quotas.
- The **first** `GEMINI_API_KEY` belonged to a project on a **paid tier** (1K/minute, 10K/day,
  847 requests already used that day by something else, so billing was on). It was replaced
  with a key from a new project on the free tier before the bot went live. About 42 of our test
  calls went to the old project (list-price equivalent about $0.67).
- **Daily budget:** 20/day, keep 20% in reserve = 16 calls; about 8 questions/day means 2 calls
  per question = **1 forecast + 1 parse**. `bot_config` computes this
  (`GEMINI_FREE_FORECASTS_PER_QUESTION` = 1). The pace is 4/minute and each call gets 2 tries.

**The `gemini-free` lineup** (`bot_config.py` `GeminiPool`, active; architect's option A):
- **Forecasting pool:** Gemini 3.6, 3.7, 3.8 and 3.5 Flash (`gemini/...`, called directly with
  `GEMINI_API_KEY`), all with `reasoning_effort="high"` (LiteLLM sends `thinkingLevel: "high"`;
  setting it via `extra_body` gets overwritten with "low").
- **Parser only:** Gemini 3.5 Flash-Lite, then 3.1 Flash-Lite. These never forecast. (The
  architect chose 2.5 Flash / Flash-Lite, but Google answers 404 "no longer available to new
  users" for both on this new project: Credit check run
  https://github.com/tonyelfilali-collab/fall26-bot/actions/runs/36336713455.)
- **Daily budget per model (AI Studio page, 28 Sep):** Flash 20 requests/day each, 5/minute
  (paced at 4); **Flash-Lite 500/day each, 15/minute** (the ledger plans with 400/day, paced at
  12); `gemini-3.1-flash-lite-preview` has no row of its own and shares 3.1-flash-lite's quota
  (`GEMINI_QUOTA_BUCKETS`). 20% of each is held in reserve (16 of 20, 320 of 400 usable).
  **Every attempt is counted, failed ones too** (28 Sep: Google counted ~20 failed 503 attempts
  per Flash model against the 20/day, then answered 429). A model is also used up when Google
  answers 429 RESOURCE_EXHAUSTED. A model that fails twice in a run is skipped for the rest of
  the run; a question may try each model at most 4 times a day; a question that failed is retried
  in the next run, then every 30 minutes, and in every run in its last 45 minutes (retry backoff,
  `fall26-data/status/retry_state.json`). Calls in progress hold a slot so parallel forecasts can't overbook. Counts are kept per model for the Google day (midnight Pacific = 07:00 UTC
  until 1 Nov, then 08:00 UTC) in `quota/gemini_free.json` in the private `fall26-data` repo
  (`DATA_REPO_TOKEN`), so they carry over between runs (`gemini_budget.py`). Runs never overlap
  (shared concurrency group), so the counts stay correct. A "daily quota exceeded" answer marks
  the model as used up for the day.
- **Per question:** up to 3 forecasts from 3 different models that still have usable budget
  (the models with most budget left go first). When the pool's usable budget is below 25%,
  MiniBench questions get 1 forecast; seasonal questions still get up to 3. If no model has usable
  budget, the question gets 1 forecast from the reserve. Final answer: the library's median
  (binary), mean (multiple choice) or median CDF (numeric). Seasonal questions are forecast
  before MiniBench in each run.
- **No retries on the same model:** a call that finds no budget, an overloaded model (503), a
  quota error or a timeout moves on to another model in the pool not already used for that
  question. The parser gets 2 tries through its chain. Calls are paced at 4/minute per model.
- **Deadline:** a forecast still running 5 minutes before the question closes is cut off (at
  least 30 s is always allowed); finished forecasts are submitted. The question fails only if
  none finished, or if no quota is left.
- **Free-only guard:** `is_free_model` allows OpenRouter `:free` models and `gemini/` models (the
  AI Studio key can't be charged) and rejects everything else, including every paid OpenRouter
  model, backups included.
- **Cost table:** says "Billed: $0 (free tier)", with the list-price equivalent shown separately.
- **Research failure:** if the news search fails, the question is forecast without news rather
  than skipped. On 27 Sep 2026 AskNews started answering **HTTP 402 (Payment Required)** after the
  day's test runs: the free AskNews allowance looks used up.
- **At least 1:** the library normally fails a question with fewer than half the expected
  forecasts; for the Gemini pool this is set to 0 (`required_successful_predictions`), so 1
  successful forecast is enough.
- **Tests:** `tests/test_gemini_budget.py` (19 tests, local dummy Gemini server, no real calls),
  run by the **Unit tests** workflow on every pull request.
- **Test Bot options:** "one binary" (a single binary question) and "only model" (forecast with
  one named Gemini model), to test without using up the free quota.

## Free research check (27 Sep 2026)

**Grounding with Google Search is not available on the free `GEMINI_API_KEY`.** Grounded test calls
(`"tools": [{"google_search": {}}]`) got **HTTP 429 RESOURCE_EXHAUSTED** on `gemini-3.1-flash-lite`,
`gemini-3.5-flash-lite` and `gemini-3.5-flash`. The same models answer normal calls, and their daily
quota wasn't used up, so the free tier allows no grounded requests. Credit check runs:
https://github.com/tonyelfilali-collab/fall26-bot/actions/runs/36339235331,
https://github.com/tonyelfilali-collab/fall26-bot/actions/runs/36339296741,
https://github.com/tonyelfilali-collab/fall26-bot/actions/runs/36339321531.
So there is no free search source while AskNews answers 402; the bot forecasts without news.
(Credit check now has a "grounding" option to re-test this later.)

## Never miss (PLAN.md Step 3, adapted to Plan B)

- **Deadline rule** (`deadlines.py`): the planned forecasts must finish 15 minutes before the
  question closes. Forecasts still running then are dropped and the finished ones are combined
  (median). Inside the last 15 minutes, a forecast gets all the time left minus 2 minutes.
- **Quick forecast:** if no planned forecast finished (errors, overload, time), one quick forecast
  is made with whichever Gemini forecasting model has quota (most left first, reserve allowed),
  ending 2 minutes before the close. Because the free tier is often briefly overloaded, it gets
  up to 3 passes through the models, 30 s apart, while time allows. The question only fails if
  all of those fail.
- **Per-question JSON** (`question_log.py`): after submission, one file per question in
  `fall26-data` at `questions/<mode>/<date>/<post id>_<HHMMSS>.json`: question snapshot, research
  text + time, each forecast (planned or quick, the models that answered, raw output, parsed
  value, seconds, error), final forecast, list-price cost. A save failure never blocks a forecast;
  it logs a warning and a GitHub annotation (`question-log-failed`; `quota-ledger-failed` for the
  ledger). **Since 21 Oct (PR A):** a question log or shadow file whose save failed is kept in memory
  and retried at the end of the run (`QuestionLogWriter.retry_failed`: 3 tries, 1 minute apart);
  the `question-log-failed` annotation comes only if it still fails. Nothing is ever uploaded as an
  Actions artifact (public repo). The ledgers (spend, Gemini) are not in this pass.
- **healthchecks.io:** the tournament workflow pings `HEALTHCHECK_URL` at the end of every run
  (with `/fail` if the run failed). No ping when `BOT_ENABLED` is off.
- **Daily health check** (`health.yml` + `health_check.py`) at 07:00 UK time. Two UTC triggers
  (06:00 for BST, 07:00 for GMT); the script runs only for the right one. **Red** if an open
  seasonal/MiniBench question closes within 60 min without our forecast, if there has been no
  successful tournament run for 3 hours, or if a check can't run. **Warning** if any Gemini model
  (forecasters and parsers) has under 20% of its daily quota left (architect, 27 Sep: warning
  only), if AskNews returns 402 (plus, since 28 Oct, the count of questions with an AskNews 402 in the last 24 h of live-run logs), or if any tournament run in the last 24 h had a JSON log or
  ledger save failure. Since 1 Oct also **red** if any workflow's state (Actions API) isn't "active"
  (named; "deleted" = file removed, not counted) and a **warning** if main's last commit is older than
  21 days (standing rule: a notes PR at least every 21 days). Manual option
  "simulate miss". On pull requests that change the health check it runs with a simulated miss,
  so that run is **expected to be red**.
  **Claude (since 21 Oct, `claude_health.py`):** **red** on a credit error this cycle (ledger
  `credit_errors`) or a Claude ledger (`status/claude_spend.json`) that can't be read; **warning** if a
  live run in the last 24 h printed a "Frontier lineup:" mode other than `full` (mode and why, read from
  the tournament run logs), the agent was switched off by an overrun (ledger alert `agent-overrun` or
  the run-log warning), over 20% of live Claude calls failed (counts per HTTP status), or question logs
  of the last 24 h had forecasts but none from Claude. The report ends with the Claude numbers ($ per
  seasonal / MiniBench question, agent searches / fetches per call, agent calls over $1, ledger days
  total vs the sum of call charges); the weekly Scoreboard has the same over the ledger's 7 days.
  The ledger's calls have no time: "last 24 h" there = questions last charged UTC today or yesterday.
  Test Bot keys (`-test-`) are left out (the totals line counts them: the days include them).
  **Since 22 Oct** the report also lists the Claude ledger $ per UTC day (last 7 days, ledger `days`, every
  key) and the cycle total, to compare with the Anthropic Console; and **on Mondays (UTC)** our standing in
  Fall (33121) and the current MiniBench round (`standings.py`: rank, score, 95% range or "n/a", change
  since the last stored Monday; public leaderboard `leaderboards/project/<id>/`, our bot Quillfeather-Vex,
  user id 309271). Each Monday's values are kept in fall26-data `status/standings.json` (keyed by UTC date).
  Never red: if nothing can be read the report says "standings: unavailable" (with the reason: leaderboard
  not readable / not on the leaderboard yet). **Since 28 Oct** (architect) also: the prize the leaderboard
  shows us (entry `prize`, "n/a" if absent), a field line with the scores at rank 1, 10, 50 and the last
  paid rank (lowest rank with `prize` > 0), and the number of resolved questions (posts count with
  `statuses=resolved`, else the most questions any entry was scored on, `contribution_count`).
- 07:00 UK is 23:00 Pacific, the end of Google's quota day, so the quota warning will be common.
- Test Bot has a "fail planned forecasts" option to prove the quick forecast.
- **Test Bot never uses the live Gemini quota:** by default it runs the `free` lineup (OpenRouter
  `:free` models, testing area only). Its `lineup` option can pick `gemini-free` on purpose.
  Credit check makes no Gemini test call unless models are named.

## Backup chain: Flash-Lite + Nemotron (Build 3, 29 Sep 2026)

When no Gemini Flash forecaster answered (`main.py` `_backup_forecasts`, `bot_config.GeminiPool`),
in two cases: the question **closes within 45 min**, or **every Flash model is out of quota** for
the current quota day (429, or ledger at 0; `GeminiPool.flash_exhausted`; the day follows
`gemini_budget.quota_day`, Pacific midnight; a 503 is not exhaustion):
- **Nemotron first** (`BACKUP_FORECAST_MODEL`, the `:free` shadow model): 2 forecasts at the same
  time (`BACKUP_FORECASTS`), median of what answers, then the normal checks.
- **Only if Nemotron gives no answer:** up to 2 Flash-Lite forecasts. In the window they may use
  the reserve; earlier only quota ABOVE the reserve, and answers are parsed above it too.
- Question log `emergency`: `window: nemotron`, `window: nemotron failed -> flash-lite`,
  `flash-exhausted: nemotron`, `flash-exhausted: nemotron failed -> flash-lite`, or
  `...: nemotron failed, no flash-lite`.
- Nemotron: 240 s limit, 1 try each, not in the Gemini ledger (OpenRouter free requests). Its
  failure never blocks Flash-Lite.
- Test Bot `lineup=replay-gemini` (+ `exhaust_flash`): the real pool logic with recorded replies,
  0 model calls, ledger in memory only; the job summary shows the chain used and whether the
  Flash-Lite reserve was touched.
## Official data line in the dossier (Build 2c partial, 29 Sep 2026)

For a numeric/discrete question matched to FRED or CoinGecko (`hard_data.match_question`, 2a), ONE
line goes first in the dossier (`main._with_official_data`, `hard_data.official_line`): series name
and id, latest value and date, past-year min/max, 30-day change. The dossier is cut to keep the
total within ~6,000 tokens (`research.with_official_line`).
- **Exact** (the latest value feeds the unit check, #34, instead of the dossier's own CURRENT
  VALUE): no stand-in reason below.
- **Stand-in** (line shown with `WARNING: stand-in: ...`, unit check NOT fed): the question asks
  for an intraday value / maximum / minimum / average; or it names another data site (Yahoo
  Finance, Bloomberg, Coinbase...) and not FRED / the series id / the official publisher; or a
  coin question doesn't name CoinGecko; or the latest value is outside the question's range
  (units may differ); or (28 Oct, architect) a FRED spot series (`FRED_SPOT_SERIES`: WTI
  DCOILWTICO, Brent DCOILBRENTEU) on a question about futures (futures, front-month, settlement,
  NYMEX/CME/CBOT/ICE Futures, CL/BZ tickers) that doesn't name FRED or the series id: "spot price,
  not the futures price the question asks about" (post 45912: Brent spot ran $10-20 above futures).
  Gold, silver, copper, natural gas are Yahoo futures (=F); wheat has no series.
- The window baseline (replaced the 2b random walk, 1 Oct) is never in the dossier: it stays a shadow until scored.
- Research waits at most 45 s for the fetch; a failure or no match = no line.
- Question log: `official_data` (line, exact), `official_current_value` (exact only).

## Credits readiness (29 Sep 2026; credits lineup still OFF)

- **4a pre-flight** (`preflight.py`, Credits pre-flight workflow): every `ensemble.py` model id vs
  OpenRouter's public list (exists, reasoning, prices); free models must be $0.
- **4b cost table** (`cost_table.py`, same workflow): real prices x prompt tokens measured from
  question logs + ASSUMED 8k output per forecast. `ensemble.COST_TABLE`; tier cost = its most
  expensive column (full $0.64, standard $0.39, lean $0.26 on 28 Sep, after Fable 5.1 was removed:
  full round 2 = one more Opus 5.5, GPT-5.6 Sol and Gemini 3.6 Flash; Fable only in the pre-flight price list).
- **4c free first:** the Flash 3.6 slot tries the AI Studio key first (`CREDITS_FREE_FIRST`),
  OpenRouter only when it can't answer; planner/dossier/parser/summarizer on the free Flash-Lite pool.
- **4d spend guards** (`spend.py`), all fail closed: each paid call's real OpenRouter cost (LiteLLM
  passes OpenRouter's `usage.cost` through) goes to `fall26-data/status/spend.json` (per UTC day, per
  question). A success with no cost (LiteLLM reports 0) is charged the estimate and counted "cost
  unknown" (alert issue, once a day). A failed call is charged the estimate unless rejected before
  generating (HTTP 400/401/402/403/404/429). A paid call with no question context is refused.
  Per-question cap = 2x tier cost (each running call reserves an estimate: real prices, 7.5k prompt,
  ASSUMED 8k output); at the cap no new paid forecast starts. A timeout means that model is not tried
  again on the question. Each credits run, before forecasting (`guard_tier`): Lean if the ledger is
  missing/unreadable (that run; an unreadable ledger is never overwritten), if today's spend reached 2x
  the target daily spend (rest of the UTC day), if the key's own usage since the day's first run
  exceeds the ledger's day total by more than max(20%, $0.50) (rest of the day), or if the key's usage
  can't be read (that run); each with an alert issue (title carries the date; not reopened while open).
  Unknown credit -> Lean. Paid models: 2 tries of the chain, 5 s apart; a reached cap is never retried.
  Finished forecasts are kept 3 days (`status/finished_forecasts.json`) and reused on a retry run.
  Rehearsals: Test Bot `replay-credits` + `rehearsal` = runaway / retry-run / unknown-cost /
  missing-ledger / key-mismatch.

## Related-question consistency shadow (29 Sep 2026)

Zero cost, never submitted (`consistency.py`). After each submitted binary forecast, the question
goes into an index of our open binary forecasts (`fall26-data/status/binary_forecasts.json`, live
tournament runs only). Siblings = same tournament, titles identical except ONE number or ONE date.
Direction from the words before it: above/exceed/at least... -> a higher threshold never gets a
higher probability; below/under/at most... -> never lower; by/before/until a date -> a later
deadline never lower; otherwise no direction (logged only). The isotonic (pool adjacent violators)
adjustment of our submitted forecasts is saved as shadow `consistent` (scored by the Scoreboard);
the group and violation count go to the question log (`consistency`), counts only in the public log.
The value is computed when the question is submitted (siblings submitted later don't update it).

## More forecasts when quota is spare (Build 4, 29 Sep 2026)

`bot_config.EXTRA_FORECASTS_ENABLED` (default ON). A seasonal question (or MiniBench when the budget
isn't low) gets 3 forecasts by default, up to 5 (binary round 1) or 6 (numeric / multiple choice)
when the usable, non-reserve Flash quota left AFTER this question is at least 4 x the questions still
expected today = max(7-day average of live questions per day, 4) x the share of the Pacific quota
day left, + 2. The 7-day average comes from the question-log paths in fall26-data
(`question_log.questions_per_day`, each live run). Distinct models first, then repeats (most usable
quota first); extras never use the reserve. Question log `extra_forecasts` = {enabled, count, reason};
the public log shows count and reason (quota counts only).
While a MiniBench round is active (a question open now, or seen open in the last 24 h, kept as
`last_open_seen` in `status/minibench.json`), the expected count uses 25 a day (Build 4b).

## Disagreement follow-up search (Build 5, 29 Sep 2026)

`followup.FOLLOWUP_ENABLED` (default ON). After round 1, if the forecasts disagree (binary: spread
over 15 points; numeric/discrete: medians differ by over 25% of the range; multiple choice: the top
option differs) and the question doesn't close within 25 min: the parser model (Flash-Lite) reads each
model's two-line reason and writes up to 2 queries; AskNews while a call is left under the
3-per-question cap (from `research_detail.asknews_calls`), otherwise free news. A "Follow-up findings"
section (at most 1,500 tokens) is added and the dossier trimmed so the whole stays within ~6k tokens.
Round 2 uses it: binary round 2 as before; numeric / multiple choice get a round 2 (Gemini pool,
`round2`: up to 2 more models, usable quota only) only after a follow-up search. Question log
`followup` = {enabled, triggered, trigger, queries, counts}. Replay: frozen section, no search.

## Wikipedia background and Yahoo Finance data (Build 6, 29 Sep 2026)

- **6a Wikipedia** (`wikipedia.py`, switch `WIKIPEDIA_ENABLED`, default ON): the research planner
  also names up to 3 entities (English Wikipedia titles); their REST summaries (free, no key; our
  User-Agent) are added at the end of the dossier as "## Background (Wikipedia, retrieved <date>)",
  at most ~800 tokens in all; the dossier is cut so the whole stays within ~6k. A failed or
  disambiguation page is skipped. Question log `research_detail.wikipedia` = page titles.
- **6b Yahoo Finance** (`hard_data.py`, switch `YAHOO_ENABLED`, default ON): after the FRED and
  CoinGecko rules, indices by name (Nikkei 225, FTSE 100, DAX, Hang Seng, Russell 2000, Euro Stoxx 50,
  CAC 40) and, with a price/level word, commodities (gold, silver, copper, natural gas futures), FX
  (EUR/USD, USD/JPY, GBP/USD, USD/CNY), big stocks by name, or a ticker written "(NYSE: KO)". Data:
  Yahoo's public chart endpoint (the one the yfinance package reads; called directly with `requests`,
  so no pandas/yfinance dependency), ~1 year of daily closes. Same dossier line as FRED/CoinGecko;
  stand-in warning rules apply, plus "futures price vs spot price". A block (e.g. HTTP 429) is saved
  as an error: no line. The Credit check workflow also checks Yahoo (gold) and Wikipedia.

## Run timing (29 Sep 2026)

Architect, Tier B: a burst of questions must never push a run past the workflow's 60-minute limit
(`run_timing.py`, used by `main.py`). All times are event-loop seconds from the process start.
- **One run queue:** seasonal and MiniBench questions go into one `forecast_questions` call (the old
  batches, where MiniBench closing within 30 min went first and each batch waited for the one before,
  are gone). Each question keeps its own seasonal/MiniBench flag (`seasonal_by_post`), so seasonal
  keeps its quota priority in planning.
- **Research order:** one question researches at a time (`ResearchQueue`, replacing the template's
  semaphore); the turn always goes to the soonest-closing question that hasn't researched yet.
  Forecasting runs side by side, as before.
- **Research: 4 min per question.** Planned research stops at the deadline in whichever step it's
  in (plan, search, dossier, gap-fill, Wikipedia) and the dossier is built from what was gathered
  (the articles if the dossier wasn't written). Question log `research_time_limit` = that step. The
  official-data wait counts in the 4 minutes. Any other research is cut 15 s after the limit
  (`research_time_limit: cut`, forecast without research).
- **Forecasting stages: 12 min per question**, from the end of its research: planned forecasts,
  the quick forecast, the follow-up search and round 2. Planned forecasts are waited for only until
  minute 9 (what finished is used), so if none finished the quick forecast has minutes 9-12 (skipped with under 60 s left; question log
  `round2_skipped`, `followup.skipped`). The existing close-time limits still apply when shorter.
  The last-minute backup chain (Nemotron / Flash-Lite) keeps its own limits. Non-Gemini lineups:
  each forecast at most 12 min.
- **Start cutoff: 30 min** (was 40 in #96). A question whose research turn comes after 30 min into
  the run is not started (public log "not started, the run is past 30 min"); it waits for the next
  run, gets no question log and no retry backoff. The run goes red only if it closes within 25 min.
- **Logs:** each question's log is saved right after its forecast is submitted (or fails), so a job
  killed later still leaves it.
- **Shadows at the end of the run:** the Nemotron shadow forecasts run all together after every
  question is done, only if the run is before minute 45, each within min(240 s, time until minute
  47). Otherwise none run (public log "shadows skipped: time"). Each result goes in its own file
  next to the log, `<log>_shadows.json` (`log`, `shadow_model`, `shadow` = free-shadow and
  live+free-shadow); the Scoreboard merges it into the log (`scoreboard.merge_shadow_files`).
- **Rehearsal** (`timing_rehearsal.py`, Test Bot `timing-rehearsal`; unit test): the real bot code on
  a virtual clock, 0 model calls. A: burst of 5 at every limit (slow research, one hung forecast per
  question): 36.0 min, closing order. B: overload of 12, 11.5-min forecasts: 8 start (last at 28),
  the 4 latest-closing wait, 47.0 min. C: late run (questions arrive at minute 25.5; one starts at
  29.5): 45.4 min, shadows skipped. In each, a job killed at any minute 1-60 leaves every submitted
  question's log saved. (Numbers before the minute-9 rule; now A 33.0, B 44.5 with 8.5-min forecasts,
  C = worst case: one question starts at 29.5, every planned forecast hangs, the quick forecast
  answers at minute 11.9: 45.4 min.) D: every planned forecast hangs, one run per type: the quick
  forecast submits at minute 11.5 of 12, every type. Two such questions in ONE run: the second gets
  no forecast (the cut calls use up each Flash model's 2 failures for the run, #60) and is retried
  by the next run. Worst case: a question starting just before minute 30 ends by 46; with
  shadows the run ends by 47.
- A model call cut by these limits counts as a failed attempt (quota ledger, #60): 2 in a run and
  that model is skipped for the rest of the run.

## Empirical window baseline (1 Oct 2026, shadow only)

`window_baseline.py`, called after submission (`main._attach_hard_data`), replaces the random walk (2b,
end value only) for numeric questions matched to official data. Shadow `window` in the question log,
scored by the Scoreboard, never submitted. Old logs keep their `random-walk` shadow (still scored).
- Data: the series' full daily history (FRED: every observation, fetched only here and not saved in the
  log; CoinGecko's public API: the last 365 days only). Fetch limit 60 s; a failure is only logged.
- Windows: one per past start day, the question's length (open date to resolve date). Windows starting
  within +/-25% of today's value if there are at least 30, else all windows; fewer than 30 in all: none.
- Statistic from the wording (same words as the stand-in rule): END, MAXIMUM or MINIMUM over the
  window; an average gets no baseline. Scaled to today: ratio x today for prices, coins and the VIX;
  change + today for rates and percentages (a ratio near zero would explode).
- 9 percentiles -> PCHIP + 5% uniform -> platform checks, like a model forecast.
- Detail in the private log (`hard_data.window_baseline`: statistic, days, windows, similar or all,
  percentiles, warning). Public log: statistic, days, window count, and for an intraday max/min the
  stand-in warning (daily closes: the true maximum is a little higher).
- 45868 (VIX intraday high, 86 days, real FRED history 1990-2026): 4,997 similar windows; median 21.4,
  10%: 17.1, 90%: 33.1, P(>40) 5.5% (live: 28.7 / 19.9 / above 40 / 19.3%; random walk: 16.4 / 7.1 / 36.9 / 7.6%).
  Raw check: 5.5% of the 4,991 windows starting with the VIX at 12-20 closed above 40 within 86 days.
- **Window blend (21 Oct, shadow `window-blend`):** where a `window` shadow exists (numeric and discrete),
  0.5 x the live CDF + 0.5 x the window CDF, point by point on the question's grid (`shadow.window_blend`,
  called in `main._window_blend_shadow` right after the final forecast, before the log is saved). The window
  CDF is put on the live grid (question's own x-axis, interpolated if its points differ); the result must
  pass `distribution_problems` or it is dropped. 0 model calls; no baseline = no blend; a failure is only
  logged (public log: status only). Scored by the Scoreboard as its own shadow row, like `window`.

## Paid-Flash fallback (30 Sep 2026, ON)

`bot_config.PAID_FLASH_FALLBACK` (default False = no spend). When ON, every Flash forecasting chain of the
live gemini-free pool (planned slots, round 2, quick forecast) keeps its free Google Flash models first and
ends with ONE paid attempt on OpenRouter `google/gemini-3.6-flash` (high reasoning, 300 s). It is reached
when the whole free chain can't answer: 503, 429, timeout, or no free quota (the #74 "free first" shape).
Flash-Lite (parser, research, emergency) never gets it. Spend guards (#81, `spend.py`), all fail closed:
- per-question cap $0.15 (`PAID_FLASH_QUESTION_CAP`; each running call reserves the estimate, ~$0.036:
  at most 4 paid calls at once per question), daily cap $1.00 per UTC day (`PAID_FLASH_DAILY_CAP`,
  checked on every call, running calls included), a refused call raises `SpendCapReached` (no guess);
- cost unknown -> charged the estimate (+ alert); failed after it may have been billed -> the estimate;
- each run, before forecasting (`spend.paid_fallback_guard`): ledger `status/spend.json` unreadable or
  MISSING -> no paid call this run; key usage unreadable -> none this run; key spent more than our
  ledger (max(20%, $0.50)) -> none for the rest of the UTC day; each with an alert issue.
- The lineup is marked billed (`free_only` False) only when ON. The OpenRouter key limit is the ceiling.
- **OpenRouter key changed** (architect, 15 Nov): `OPENROUTER_API_KEY` is a new key on Tony's other
  account ($10 of credit, $10 limit) since 15 Nov 23:31:40 UTC (the old key ended at $10.8337 used of
  $25). Spend check from that point: `key_day_start` for 16 Nov = $0.00 (the new key's usage at the
  day's first run) and `key_changes` in `status/spend.json` records the change. Caps unchanged.
- Rehearsal: `paid_flash_rehearsal.py` (Test Bot `paid-flash-rehearsal`; unit test).
- **Rules of 2 Oct (architect):** paid Flash only fills a question up to 3 real forecasts in total
  (`PAID_FLASH_TARGET_FORECASTS`: forecasts finished this run + paid calls running; refusal "enough
  forecasts"); the paid slot is only on a question's first 3 planned chains (spare-quota slots are free
  only); per-question cap $0.10 (was $0.09 on 2 Oct, raised the same day); MiniBench may use paid Flash only while the UTC day's paid spend is under
  $1.00 since 3 Nov, was $0.50 (`PAID_FLASH_MINIBENCH_DAILY_CAP`; unknown tournament = MiniBench), seasonal up to $1.00. The guard
  reserves a measured $0.03 per call (`PAID_FLASH_ESTIMATE`; 1 Oct: 7 calls $0.0227-0.0289, median 6,426
  output tokens), so 3 x $0.03 fit the $0.10 cap and a 4th ($0.12) can't start. High reasoning kept. A free answer that arrives while paid
  calls are already running can still make a 4th forecast (bounded by the cap).
- **Failed-call details (7 Oct):** every failed call records its HTTP status code (a number) and the
  provider's error type as short labels (`spend.error_details`: e.g. "code=402; provider=Google AI
  Studio; provider status=RESOURCE_EXHAUSTED"; never message text) in the spend ledger entry
  (`http_status`, `provider_error`) and in the private question log's forecast entry. Why: on 6 Oct
  22 paid calls were refused (charged $0) with a generic error; LiteLLM's OpenRouter mapping means
  they were 402 or 403, and now the code will show which. The daily report counts failed paid calls
  by status code.
- ON since the switch PR (Tony, 30 Sep): the lineup allows exactly ONE paid model (`Lineup.allowed_paid` =
  `PAID_FLASH_MODEL`); any other paid model fails `get_lineup`'s guard. Each run also reads the key's
  remaining limit: under $2 (`spend.KEY_LOW_DOLLARS`) -> an alert issue (once a UTC day) so Tony can raise
  the limit or let the bot fall back to free models. OpenRouter's docs don't say whether a key that
  reached its limit still serves its `:free` models (Nemotron backup and shadow use the same key).
- **Before switching ON:** create `fall26-data/status/spend.json` as `{}` (missing = blocked by design);
  CLAUDE.md's zero-spend rules ("never call a paid model") must be changed by Tony/the architect.
- OpenRouter docs (https://openrouter.ai/docs/api-reference/limits, 30 Sep): the `:free` daily limit
  (50 or 1,000 requests) "is selected by all-time credits purchased, independently of is_free_tier":
  spending the $10 does not lower it. But "If your account has a negative credit balance, you may see
  402 errors, including for free models."

## Replay lab (29 Sep 2026)

Test-only, never submits (`lab.py`, workflow "Replay lab", started once a Pacific day by the
tournament run in the day's last 3 hours, `health_dispatch.py`; `synthetic` input = end-to-end on a
synthetic resolved question). Live question logs now keep each dossier part with its time:
`dossier_sections` = base, followup, wikipedia, official_data. For resolved questions the lab runs
E1 3 vs 5 forecasts (free when live had 5+), E2 without follow-up, E3 without Wikipedia (3 Gemini
forecasts each), E4 + Nemotron; scores (binary log score, MC log score, numeric log density per unit
of range) and reports paired differences vs live with a bootstrap 90% CI per type
(`lab/results.json`; section in the weekly Scoreboard). Quota: Nemotron <= 300 lab calls/UTC day
(`lab/nemotron_calls.json`); Gemini only in the last 3 h of the Pacific day, only non-reserve quota
beyond 2 x expected questions left, never while MiniBench is open or was in the last 6 h; single-model
chains without the reserve; a 6-minute time budget per run. **Since 21 Oct (PR L):** the real lab
runs in its own queue (`replay-lab`), never the live `forecast-bot` one, so it never delays or
cancels a live run; so it has no Gemini key and never touches the Gemini ledger (E1/E3 stay pending
unless live had 5+ forecasts; in 10 days Gemini lab quota was free once). It ends by minute 8: 6.5
min of Python, the last 45 s kept for saving; every call (data-repo file, Metaculus lookup, Nemotron
with a 120 s timeout) starts only if it can finish in time; it loads only the latest submitted log
of resolved questions still missing E4 (before: every log, which took most of the run). Job timeout
9 min (backstop). Leak guard: a model released after the
question opened (OpenRouter `created` date) or of unknown date is never used.

## Frontier lineup (21 Oct 2026, PR 2, built OFF)

`frontier.py`; switch `bot_config.FRONTIER_ENABLED` (OFF). Test Bot lineups: `frontier` (real models,
bot-testing-area only; `frontier_path` = seasonal or minibench), `frontier-rehearsal` (0 calls),
`claude-preflight` (one tiny call per Claude id + rate limits from the response headers).
- **Slots** (architect, 21 Oct, second version). Seasonal (all 4 types): `claude-opus-5-5` x2 + Gemini
  3.6 Flash x2 (free key first, paid Flash only to reach 2), no round 2. MiniBench: `claude-opus-5-5`
  + Flash x2, no round 2. With a Claude slot running: at most 2 Flash, no extra-forecast top-ups
  (Flash can never outvote Claude). GPT-5.6 Sol only behind `FRONTIER_GPT_ENABLED` (OFF). Sonnet is
  not used. Plain Fable 5.2 since 12 Nov (`FRONTIER_FABLE_ENABLED`, see the switch table): an extra
  voice in full mode, no backup.
- **Backups.** Opus 5.5 -> Opus 5 -> Haiku 5.5 (on overload, 5xx, 429, timeout, 404, refusal, no
  answer, or a cap refusal); GPT (if on): any failure -> the Flash chain. One try each, never a retry.
- **Claude call.** Official `anthropic` SDK (`frontier._ClaudeCall`), no SDK retries, effort `high`
  (`output_config`), adaptive thinking (the models' default), no temperature, max 16,000 output tokens,
  6-minute timeout. Server-side refusal `fallbacks` NOT used (the backups above are the architect's).
- **Budget** (`status/claude_spend.json` in fall26-data; must exist, else no Claude): per UTC day,
  per question and per billing cycle (`CLAUDE_BUDGET_PER_CYCLE` 200 (15 Nov; was 170), from `CLAUDE_CYCLE_RESET_DATE`
  2026-11-18: cycles run from the 18th 00:00 UTC to the next 18th (architect, 16 Nov, from Tony's
  Console). Two credits overlap: the old one, $39.58 left on 16 Nov, expires 18 Nov 00:00 UTC; a new
  $200, granted 15 Nov, expires 18 Dec 00:00 UTC (the 16th was only the grant date). Auto-reload
  stays OFF. First cycle 18 Oct - 17 Nov; then 18 Nov - 17 Dec, and so on).
  Each call reserves its worst case (10k in, 16k out: Opus 5.5 $0.36, Opus 5 $0.45, Haiku 5.5 $0.009), so
  $15/day, $1.50 seasonal and $0.60 MiniBench are never passed. MiniBench (or an unknown tournament)
  uses Claude only while the day's Claude spend, running reservations included, is under $9, so at
  least $6 a day is left for seasonal (architect, 21 Oct). Charged: the real cost from token
  usage; $0 for HTTP 400-429 and 5xx/529; the worst case for a timeout or a cut connection.
- **Step-downs** (once per run; architect, 12 Nov, in dollars: were 25% / 10%, which ignored the
  time left): under $12 of the cycle budget left -> seasonal Opus x1 (MiniBench Opus x1);
  under $5 -> seasonal Opus x1, MiniBench no Claude. Only while MORE than 48 hours of the cycle remain
  (architect, 15 Nov; Tony's rule: never leave Claude credit unused): in the last 48 hours no step-down and
  no "used up" stop, full until a credit error (`frontier.FINAL_HOURS`). 16 Nov (architect): in the last 48 hours the
  MiniBench agent's burst-day sub-limits ($5 of MiniBench's own day spend / $10 of the whole day's)
  are lifted too: MiniBench keeps agent + Opus + Fable until the MiniBench day limit ($14.40 since 16 Nov); the $20
  day cap stays. A credit error ("credit balance is too
  low", never retried; 14 Nov: Claude off for 1 hour, then ONE claude-haiku-5-5 test call, max_tokens 5, per
  hour, at the start of a run; it answers -> Claude back on; ledger `credit_off` {since, checked} while off,
  `credit_errors` keeps the history; health red while off), an unreadable/missing ledger, no reset date or no key
  -> no Claude and no GPT (today's setup). No Claude slot can run -> today's setup.
- **Pacing** (architect, 22 Oct; once per run, full mode with the agent): line = $200 x the share
  of the cycle gone (from one 18th to the next, UTC midnights). Cycle spend over line + $10 -> `paced-1`:
  MiniBench drops the agent (plain Opus + Flash x2, $0.60 cap); over line + $20 -> `paced-2`: also
  seasonal drops agent2 (agent + plain Opus + Flash x2, $3.60 cap). Back to `full` at or under
  line + $10. Step-downs, the $20 day cap and the question caps stay as backstops; seasonal agent1
  is never cut by pacing. Public log: `; pacing <mode>` only. Daily health: mode, cycle spent,
  line, gap, and the average Claude $ per live question by type (24 h).
- **Agent 1 research floor** (architect, 25 Oct): agent 1's note (seasonal and MiniBench) adds
  "Before answering, make at least 3 searches: the latest news on the question, the resolution source
  named in the criteria, and a base rate for similar events." Agent2 keeps the plain note (the
  Scoreboard compares them on the same questions). Caps 8 / 3 searches unchanged.
- **OpenRouter** (GPT only if switched on). GPT + paid Flash share $0.30 per seasonal question (MiniBench Flash $0.10 as now);
  the paid-Flash $1.00/UTC day cap covers GPT too; no GPT when the key has under $2 left (a third
  Flash instead).
- **Private log.** Each forecast entry has `forecast_model` (with `parsed`), so each model can be
  scored alone and the median; spend ledgers keep per call: model, $, output tokens, seconds.
- **Agent** (PR 4 #146, ON: `FRONTIER_AGENT_ENABLED`; Test Bot lineup `frontier-agent` = `frontier`
  with the agent on for that test, bot-testing-area only). `frontier.AgentLlm`: `claude-opus-5-5`, effort
  `high`, the same prompt as the plain Opus slot (question, criteria, fine print, dates, research
  dossier, answer format; the parser is unchanged) plus a short system note, with server tools
  `web_search_20260209` and `web_fetch_20260209`, both with `blocked_domains` ["metaculus.com"] (question pages
  show the community prediction, not used) (`max_content_tokens` 3,000 per page; PDFs are not cut
  by it). Caps: seasonal 11 searches / 3 fetches (20 Nov research depth; was 8 / 3), 20k output tokens; MiniBench 3 / 2, 12k (`max_uses`;
  each `pause_turn` continuation sends the paused content back as-is with what is left, at most 3
  continuations, never with a tool used up or past the reservation). Slots (full mode only): seasonal
  agent + Opus 5.5 + Flash x2, MiniBench agent + Flash x2; low / minimal modes: plain Opus (cheaper).
  Worst case (reserved; architect, 21 Oct, after a test call read 413k input tokens): seasonal $2.28
  (450k input ASSUMED + 20k output + 8 searches x $0.01), MiniBench $0.87 (150k + 12k + 3), so agent +
  plain Opus + the agent's Opus fallback fit $3.00 (22 Oct, a real call read 538k: seasonal agent 600k input, $2.88; one-agent cap $3.60, two-agent cap $5.30; 20 Nov research depth: 750k input, $3.51, one-agent cap $4.30, two-agent cap $7.10), MiniBench agent + plain Opus + fallback fit $1.60 (architect, 21 Oct: MiniBench gets a plain Opus slot too). Reservations of running
  agents count in the $9 MiniBench day limit (4 seasonal agents at once hold $9.12: MiniBench then uses
  today's setup until they finish). Cost charged: tokens at Opus 5.5 prices + $0.01 per search
  (`usage.server_tool_use`); a timeout or cut connection: the worst case. Input tokens inside one
  request can't be capped by the client: an agent ever over its reservation is charged in full and
  switches the agent off for the run, and opens an alert issue (once a UTC day; Claude Code's daily
  report lists agent calls over $1). Time: 7 min (or the planned wait left minus 120 s), then
  cancelled -> the plain Opus chain with only the wait's time left (minus 20 s; under 45 s it is
  not started); the other slots carry the question either way. Private question log: per forecast
  `agent` = URLs read (fetched) and found (search hits, max 40), searches, fetches, tool error codes,
  seconds, cost, reserve. Claude ledger calls: searches, fetches. Step summary: agent calls, searches,
  fetches, seconds, $ (numbers only). Public logs: nothing new (model + error class name only).

## GPT shadow (22 Oct 2026; OFF since 28 Oct)

`gpt_shadow.py`; switch `bot_config.GPT_SHADOW_ENABLED` (ON 22-28 Oct, OFF since 28 Oct: the architect read the leaderboard, metac-agent-gpt-6-1-sol scores 11); Test Bot input `gpt_shadow` (`--gpt-shadow`,
test_questions mode, lineups free / gemini-free / frontier; that test joins the live `forecast-bot` queue
because it writes the spend ledger).
- **What.** A shadow: saved in the private `<log>_shadows.json` only, NEVER submitted. At the end of the
  run (beside the free shadow and the referee, `main._finish_run`; none at or after minute 45, each call
  at most min(240 s, time left until minute 47)), one call per live question, seasonal and MiniBench,
  all 4 types (binary, numeric, discrete, multiple choice): the main forecasters' prompt for the type on
  the question's own dossier (same answer reading: read directly, else the free Flash-Lite parser above
  the reserve, as live; since 28 Oct, after 46278; the raw reply is saved in the shadows file as `reply`,
  last 20,000 characters, never in a public log), plus OpenRouter's
  native web search. Model `openrouter/openai/gpt-6.1-sol` ($2 / $10 per million tokens), reasoning
  effort medium, max 10,000 output tokens. One try, no retries, no backups.
- **Search limit.** Sent: `plugins: [{"id": "web", "engine": "native", "max_results": 5}]`, top-level
  `max_tool_calls: 3`, `web_search_options.search_context_size: "low"`, and a system note "at most 3
  searches. Do not use metaculus.com.". OpenRouter documents NO hard cap on native OpenAI searches
  (22 Oct: the server tool's `max_uses` goes to Anthropic only; `max_results` is ignored by native
  search; `exclude_domains` is ignored for OpenAI, so metaculus.com can't be blocked). The reported
  count (`usage.server_tool_use.web_search_requests`) is saved per call. The first real Test Bot
  (39791878519, 22 Oct) got no `server_tool_use` (searches None) but the cost included the search fees;
  then `searches_estimated` = round((cost - token cost) / $0.01) goes in the shadows file (private).
- **Ledger kept safe (22 Oct).** In that test, `gpt_shadow_days` was lost one minute later: the next
  live run (main, older code) loaded `spend.json` and saved it back with only the fields it knew. Now
  every SpendGuard saves fields it doesn't know back unchanged, and each GPT shadow call carries its
  `day`, so the GPT shadow day total is max(`gpt_shadow_days`, sum of that day's GPT shadow calls in
  `questions`): a writer that drops the field can't reset the caps.
- **Money** (OpenRouter, the SAME ledger `status/spend.json`, so key usage = `key_day_start` + `days`
  still holds; GPT shadow $ also in `gpt_shadow_days` and per question `gpt_shadow`, never in `spent`;
  the paid-Flash day caps count `days` minus `gpt_shadow_days`). Reservation per call $0.25 = 60k input
  (dossier + search text, ASSUMED) x $2/M + 10k output x $10/M + 3 searches x $0.01. Caps: $0.25 per
  question, $1.50 per UTC day; reserved in run order seasonal first; MiniBench (or unknown) only while
  the day's GPT shadow spend + running reservations + this call stays at or under $1.00. None when the
  key's limit left (read at the run's start, minus this run's spend and reservations) would go under $2,
  or is unknown; none when the ledger can't be read or the paid-Flash guard is blocked. Charged:
  OpenRouter's reported cost; the reservation when unknown, for a timeout or a failure after it may
  have been billed; $0 for HTTP 400-404/429. A 402 switches it off for the run; a call over its
  reservation is charged in full, switches it off for the run and opens an alert issue (once a day).
- **Private log** (`<log>_shadows.json` -> `gpt_shadow`): model, status (`saved`, `no answer`, `timed out`,
  `failed (Error)`, `skipped: switched off` / `day cap` / `question cap` / `MiniBench under seasonal
  priority` / `key under $2` / `key unknown` / `spend ledger unreadable` / `spend guard blocked` / `time`),
  seconds, cost, reserve, searches (or `searches_estimated`), input / output tokens, reading, and the
  cited DOMAINS (`domains` sorted unique, `domains_count`, `metaculus_cited`: metaculus.com or a
  subdomain; from `choices[0].message.annotations[].url_citation.url`, which LiteLLM passes through on
  its Message; never URLs or text); the forecast as shadow variant `gpt-shadow`. Off: the `skipped:
  switched off` entry rides along only in files saved anyway.
- **Public log:** `Question N: GPT shadow <status>, $cost[, domains N, metaculus cited: yes/no]`, and one
  summary line (counts, $, searches). Frontier report: GPT shadow calls on their own rows ("OpenRouter
  (GPT shadow)"). Scoreboard, twice: variant `gpt-shadow` (all questions) and `gpt-shadow (no
  metaculus)` (only where `metaculus_cited` is known false), per type and per model (never in the subsets).
- **Daily OpenRouter stop rule:** $3.50 (architect, 22 Oct; was $2.00): paid Flash $1.00 + GPT shadow
  $1.50 per UTC day fit under it; the separate caps stay.

## Kimi shadow (28 Oct 2026, ON)

`kimi_shadow.py`; switch `bot_config.KIMI_SHADOW_ENABLED` (ON since 28 Oct); Test Bot input `kimi_shadow` (`--kimi-shadow`,
free / gemini-free / frontier lineups, test mode only; joins the live queue). Architect 28 Oct, option (a): the
GPT shadow's plumbing (`gpt_shadow.ShadowSpec`: one spec per paid shadow, the GPT shadow's behaviour unchanged).
- **Model and provider:** OpenRouter `moonshotai/kimi-k3`, pinned to ONE endpoint for the whole test:
  `provider: {"order": ["relace/fp4"], "allow_fallbacks": false}` (Relace, fp4, the cheapest endpoint with tool
  support on 28 Oct: $0.1577/M in, $9.7439/M out). The provider is recorded in the shadows entry and each ledger call.
- **Search:** OpenRouter's server tool `{"type": "openrouter:web_search", "parameters": {"engine": "exa",
  "max_uses": 3, "max_results": 5, "max_total_results": 15, "max_characters": 2000, "excluded_domains":
  ["metaculus.com"]}}` + top-level `max_tool_calls: 3` (Exa $0.007 per search). The model decides whether to
  search, so the system note asks for 2 to 3 searches (latest news, the resolution source; first Test Bot
  40730415966 said "use the research given below first" and Kimi made 0 searches on 4 of 4), at most 3, and
  "Do not use metaculus.com."; searches from `usage.server_tool_use.web_search_requests`; cited
  domains, count and metaculus yes/no as for the GPT shadow.
- **Money:** its own share of the spend ledger (`kimi_shadow_days`; calls `"shadow": "kimi"`; question entries
  `kimi_shadow`); the GPT shadow's caps ($0.25/question, $1.50/UTC day, MiniBench only under $1.00, seasonal
  first, none under $2 key left; the key check counts both shadows' running reservations). Reservation $0.06
  per call (architect, 3 Nov; 76 real calls: max $0.036); until 3 Nov it was the worst case, $0.245:
  400k input tokens (the prompt may be billed once per search step) x $0.17/M + 16k output x $9.75/M + 3 x $0.007.
  Over its reservation: charged in full, off for the run, alert `kimi-shadow-overrun` (once a day).
- **Shadows file:** `kimi_shadow` entry (model, provider, status, seconds, cost, searches, tokens, reading,
  domains), variant `kimi-shadow`. Public log: `Question N: Kimi shadow <status>, $cost[, domains N, metaculus
  cited: yes/no]` and one summary line. Scoreboard: variants `kimi-shadow` and `kimi-shadow (no metaculus)`, model
  rows "moonshotai/kimi-k3 (Kimi shadow[, no metaculus])". Frontier report: own rows "OpenRouter (Kimi shadow)".
- **Gate (architect pre-approval):** ONE real Test Bot with `kimi_shadow` on; switch on if search worked on at least
  3 of 4, every call <= $0.25, and the submitted forecasts are identical on/off.

## Free news fallback (27 Sep 2026)

`free_news.py`, used by `FallBot2026._asknews_with_free_fallback`:
- **AskNews first.** If it fails (e.g. 402) or finds fewer than 3 articles, add free, keyless
  sources: **Google News RSS search** and the **GDELT DOC API**.
- The query is keywords from the question title (stopwords dropped; acronyms like EU and numbers
  like 50 kept; at most 6 words). GDELT gets only words of 3+ letters (its rule), at most 4. If
  fewer than 3 articles are found, Google News is searched again with the first 3 keywords.
- Kept: articles from the last 60 days, duplicates removed, newest first, at most 10. Each has a
  date, source, headline and (if any) a snippet of at most 80 words; the whole text is at most
  2,000 words. Google News RSS gives no real snippet (the description repeats the headline);
  GDELT gives none.
- GDELT allows 1 request per 5 seconds: calls are spaced 6 s apart, with one retry on 429. A
  failing source just contributes nothing.
- **Public log:** only `Question N: articles found: X (AskNews a, free news f)`, never article text.
- Tests: `tests/test_free_news.py` (no network).

## Silent tests / shadow mode (PLAN.md Step 10)

`shadow.py` + `shadow_score.py` (tests: `tests/test_shadow.py`):
- Shadow forecasts for **binary** questions are saved in the question's JSON log (`shadow`) and
  **never submitted** (tested: the live answer is unchanged).
- **Free variants (on):** `stretch-1.2` (the PLAN's stretch setting, off live, so Step 11 gets
  data) and `mean` (mean instead of median); both go through the same final steps. No model calls.
- **Referee (ON since 22 Oct, `shadow.REFEREE_ENABLED`; D1, 21 Oct):** binary only, only when 2+ forecasts
  finished and their spread (max - min) is over 15 percentage points. Never changes the submitted
  forecast: when the question's log is saved, its finished forecasts and submitted value are queued;
  the referee runs at the END of the run beside the shadow forecaster (`main._finish_run`), each
  call in its own task with that question's `current_question_key` / `question_seasonal` set again
  (MiniBench or unknown: the $9 rule). None started at or after minute 45; each call at most
  min(240 s, time left until minute 47). `FrontierPlanner.referee_llm()`:
  `claude-opus-5-5`, effort high, through the Claude budget (day $15, MiniBench under $9, question and
  cycle caps; in the Claude ledger and `frontier_report` like any Claude call); one try, NO backups (a
  cap refusal = no referee). Claude mode off, no Claude budget, blocked or a credit error -> no referee
  call. Over its limit: cancelled and charged its worst case (as any Claude timeout), no value.
  It sees each forecaster's number plus a two-line reason and answers "Probability: ZZ%". Shadow
  `referee` = mean of its answer and the submitted forecast, kept between the lowest and highest
  finished forecast; saved in `<log>_shadows.json` (`shadow.referee` + `referee` = model, status,
  seconds, cost, reason), never in the question's log; the Scoreboard merges it in. Public log: `Question N: referee <status>, $cost` only.
  Every binary question (switch on) gets that record, even with no call: `referee.reason` = `ran` (a call was made:
  saved / no answer / timed out / failed), `skipped: forecasts agree`, `skipped: fewer than 2`, `skipped: time`
  (minute 45+) or `skipped: Claude off/cap` (Claude off/blocked, or `refused (cap)` before any request); a skip
  is `{"status": "skipped", "reason": ...}` (22 Oct).
- **Scoring:** see Scoreboard below. PLAN.md: the referee goes live only after ≥80 resolved
  binary questions and only if it beats the median.

## Scoreboard

`scoreboard.py` + workflow **Scoreboard** (Mondays 06:30 UTC + manual; tests
`tests/test_scoreboard.py`; replaces the earlier "Shadow scores" workflow):
- Reads every tournament question log in fall26-data (the latest submitted log per question),
  looks up resolutions with the bot's token, and scores the live forecast: binary ln(p) /
  ln(1−p); multiple choice ln(p of the option that happened); numeric/discrete ln(mass our CDF put
  in the grid bucket the answer fell in, tails for below/above the range). Raw log scores (higher
  = better), not Metaculus peer scores.
- Shadow variants (binary) on the same questions, with the mean difference from live.
- Counts and means overall and per type; saved to `fall26-data/scoreboard/<date>.md` and the job page.
- Calibration report (`calibration.py`, tests `tests/test_calibration_report.py`): Scoreboard workflow,
  manual input `calibration: true`. Same data and log scores; seasonal / MiniBench per type: binary
  Yes-rate vs mean, stretch k 1.0-2.0 (logit(p') = k·logit(p), then 2-98% clip) with leave-one-out;
  numeric/discrete inside/below/above our 10-90% and 25-75%; multiple choice p on the outcome;
  MiniBench Yes-rate by wording and threshold vs current value. Saved ONLY to
  `fall26-data/reports/calibration_<date>.md` (job log: path and count).
- Per model (tests `tests/test_scoreboard_per_model.py`): each forecast entry's `forecast_model`
  (else its first answered model; `replay/` dropped) scored alone, every type, with the mean diff
  vs live; groups agent (`anthropic/claude-opus-5-5-agent`), claude (Opus 5.5 / Opus 5 / Haiku 5.5),
  flash (any Gemini Flash, Flash-Lite too), other. Binary subset medians `claude-only` (agent +
  Claude), `flash-only`, `no-agent` through the live final steps (`forecast_safety.adjust_binary`),
  scored like shadows. Every table split before / since `scoreboard.FRONTIER_SWITCH_ON` (ISO UTC
  string; None = everything before), also in the calibration report. Saved ONLY in the fall26-data
  files (Scoreboard markdown, calibration report), never on the job page.

## Market prices (PLAN.md Step 9), LOG-ONLY

`markets.py` (tests: `tests/test_markets.py`). **`bot_config.MARKET_MODE = "off"` since 28 Sep**
(architect: 0 of 20 candidates matched; saves Flash-Lite quota). The code stays; with "log-only":
- For each **binary** question, **after** its forecast is submitted: keywords from the title →
  Polymarket (gamma public-search), Kalshi (v1 search + v2 market for rules and 24 h volume),
  Manifold (search-markets), all keyless. Up to 2 candidates per source, 5 in all.
- Checks: **liquid** (volume ≥ 10,000 Polymarket / 1,000 Kalshi / 1,000 Manifold) and **fresh**
  (price updated within 24 h: Polymarket updatedAt, Manifold lastUpdatedTime, Kalshi 24 h volume).
- **Judge:** the parser model (Flash-Lite live, never the forecasting quota; 1 call per question)
  answers same event / same resolution source / same deadline for each. **Accepted only if all
  three are yes and it's fresh and liquid.**
- Saved as `market_candidates` in the question's JSON log. **Never blended**: the forecast is
  identical with it on or off (tested). A failure is only logged.
- Not done: multiple-choice mapping (every option must map to a market), and blending (Step 9's
  50/50 log-odds blend), both waiting for the architect.
- Manual workflow **Market matches** (`markets.py --limit N`) judges a sample of open main-site
  binary questions with the free OpenRouter model and saves a table (run summary + fall26-data).

**Second free test provider: DROPPED (28 Sep 2026).** Cerebras needs a card; Groq's 8K tokens-per-minute cap blocks one 8k-token prompt; Mistral's own docs say API keys don't work until billing (a card) is active, so it breaks zero spend. Tier C tests stay on the free OpenRouter models, batched after 00:00 UTC. Check "no card" claims on the provider's own docs only.

## Test bench (PLAN.md Step 5)

**DROPPED (28 Sep 2026):** Metaculus shows the community prediction on the website (account artvandelay) but deliberately leaves it out of the API, so the bench has no reference to score against. Code kept, unused; don't try to work around it.

`bench.py` + manual workflow **Test bench** (`evaluate.yml`), never publishes. Tests: `tests/test_bench.py`.
- Picks open main-site questions with a visible community prediction and ≥30 forecasters: quick
  = 30 (18 binary, 3 numeric, 3 discrete, 6 multiple choice), full = 60. The list is saved in
  `fall26-data/bench/<size>/questions.json` and reused.
- Research is gathered once per question (AskNews + free news, no model calls) and frozen in
  `bench/<size>/research/`, so every config sees identical research.
- Each config runs the bot's own forecasting code with research frozen; each result is cached in
  `bench/<size>/results/<label>/`, so a stopped run (e.g. at the OpenRouter free limit) resumes.
- Score: KL(community ‖ ours), lower is better: binary directly; multiple choice over options;
  numeric/discrete over the CDF's buckets (plus below/above the range). Report: mean KL per type;
  for A vs B the paired mean difference (B − A) with a bootstrap 90% CI (2,000 resamples,
  fixed seed), plus cost. Saved in `bench/<size>/reports/` and the run summary.
- Configs: `free` or `credits`; **`gemini-free` is refused** (never the live Gemini quota). The
  noise level = the same config twice under two labels.
- **Community predictions are read with `METACULUS_READ_TOKEN`** (Tony's personal account,
  read-only, added 28 Sep): the bot account can't see them. It's passed **only** to
  `evaluate.yml`, which no longer gets `METACULUS_TOKEN`. The bot forecasts a copy of each
  question with the community prediction removed (`bench.blind`), and `main.py` refuses to start
  if `METACULUS_READ_TOKEN` is set, so the live bot can never use it.
- Sizes: mini = 10 (fits the OpenRouter free limit), quick = 30, full = 60. An empty question
  list is never saved.
- Its own concurrency group, so it never holds up the live bot.

## Reading answers without a model call (item 4a)

`answer_parsing.py` (tests: `tests/test_answer_parsing.py`): the prompts ask for a fixed last-lines
format, so the bot first reads it directly: "Probability: ZZ%" (last one wins), one
"Option: p" line per option (all options, percent or decimal, sum ≈ 1), and all nine
"Percentile P: value" lines (a value may be followed only by the question's unit; "1.2 million"
etc. go to the parser model for unit handling). Only if that fails is the parser model called,
as before. This saves a parser call per forecast: up to 3 per question on the scarce free Gemini
parser quota, and half of each free-model Test Bot run (OpenRouter ~50/day).

## Smart ensemble (PLAN.md Step 6), credits-ready

`ensemble.py` + `bot_config.CreditsPlanner` (tests: `tests/test_ensemble.py`):
- **Round-2 rule (binary):** round 2 runs only if round 1's spread is over 15 points or its
  median is below 10% / above 90%. The final answer is the median of all forecasts, then the
  Step 4 steps. Numeric and multiple choice: everyone at once.
- **gemini-free (live):** round 1 = up to 3 different Gemini models (as before); round 2 = up to
  2 more from models not used in round 1, usable budget only (never the reserve).
- **credits (OFF, `ACTIVE_LINEUP` = "gemini-free"):** the PLAN.md section 3 lineup. Round 1
  Opus 5.5, GPT-5.6 Sol, Gemini 3.6 Flash; round 2 Fable 5.1, Opus 5.5, Gemini 3.6 Flash; numeric
  and MC all 6. Backups: Fable 5.1 → Opus 5.5 → Opus 5; Opus 5.5 → Opus 5; GPT-5.6 Sol → GPT-5.5;
  Gemini 3.6 Flash → Gemini 3.1 Pro (preview). High reasoning, 600 s, 3 tries. Parser, summarizer
  and research planner: Gemini 3.6 Flash.
- **Spending tiers (credits):** target = (remaining − 15% of limit) / expected remaining questions
  (days to 6 Jan 2027 × 12/day, to retune). Full if ≥ $1.75, Standard if ≥ $0.80, else Lean.
  MiniBench one tier below. Chosen once per run from `/api/v1/key`; the last tier is kept in
  `fall26-data/status/spending_tier.json`; a change opens a GitHub issue (GitHub emails Tony).
- Not done: the fast path's own model set (the quick forecast uses Opus 5.5 → Opus 5 on credits).
- **OpenRouter free limit:** the free tier allows about **50 requests a day** across all `:free`
  models (resets 00:00 UTC). A Step 6 Test Bot run on 27 Sep hit it (RateLimitError), so the
  testing-only `free` lineup now researches with AskNews + free news (no model calls), leaving 2
  free calls per test question (forecast + parse). Step 7's planner/dossier passed its own Test
  Bot run (PR #22).

## Research (PLAN.md Step 7)

`research.py` (tests: `tests/test_research.py`), researcher `planned-research` in `bot_config`:
1. **Planner:** the lineup's parser model (on the free key: Gemini 3.5 → 3.1 Flash-Lite → 3.1
   Flash-Lite preview; never the forecasting quota) writes up to 3 search queries and the key
   facts that decide the question (JSON).
2. **Search:** one AskNews call per query (strategy "default", 8 articles), **at most 3 AskNews
   calls per question**, spaced for the free tier's 1 call per 10 s. One call is kept back for the
   gap-fill (the 3rd query is used only if the first two found fewer than 3 articles). If AskNews
   fails (e.g. 402) or finds fewer than 3 articles, Google News RSS + GDELT search the same
   queries (up to 10 articles, deduplicated, newest first).
3. **Dossier:** the parser model writes Current status (with dates) / What must happen to resolve /
   Base rates / Key uncertainties, citing dates, no probabilities. Lines mentioning markets,
   betting odds or crowd forecasts are removed. Capped at ~6,000 tokens (4,500 words).
4. **Gap-fill:** if the dossier's last line names a missing fact, one extra search (AskNews if a
   call is left, else free news) is appended.
- If the planner or dossier writer fails, the articles themselves are the research.
- Not done: the model web search via OpenRouter (Step 2 not reached; grounding isn't free), and
  the "round-1 models disagree by >15 points" gap-fill trigger (needs Step 6's rounds).
- Log: `articles found: N (AskNews a in c call(s), free news f); q queries; dossier ...; words`.
  The question JSON log keeps the queries and counts (`research_detail`) and the dossier text.

## Numeric and multiple choice (PLAN.md Step 8)

`distributions.py`, tests with worked examples in `tests/test_distributions.py`:
- **Numeric/discrete:** the prompt asks for percentiles 2.5, 5, 10, 25, 50, 75, 90, 95, 97.5.
  Each model's CDF is built with **PCHIP** (monotone, no overshoot; own numpy implementation,
  no scipy) through those points, in the question's own x-axis, so log-scaled questions work.
  Closed bounds pin the CDF to 0/1; open bounds extend the tails in line. The library's
  standardising then makes it platform-valid.
- **Combining:** pointwise median of the models' declared CDFs, then
  `final(x) = 0.95 × median + 0.05 × location(x)` (uniform over the range, in the question's
  x-axis), then at least 2% beyond each OPEN bound, taken from the inside proportionally
  (`distributions.open_tail_floor`, architect 19 Dec, tail floor study LOO +0.0204/q), then the
  Step 4 checks. Metaculus' own standardising (0.99·F + 0.01·location for
  closed bounds, slightly different for open ones) is applied once more when submitting.
  Combining on the declared CDFs (not re-standardised copies) avoids stacking that 1% blur
  several times.
- **Big discrete (over 201 CDF points, 6 Dec):** the library checks a 5e-05 step but its
  standardising only guarantees 0.01 / (points - 1); `floor_cdf_steps` mixes in the smallest
  uniform share that passes (46914 missed on 4 Dec). **Safety net (every type):** a forecast that
  can't be built or validated is rebuilt with 5%, then 20% uniform and submitted; the public log
  says "validation fallback" only.
- **Multiple choice:** median per option → renormalise → every option at least 1% → the extra
  comes from the other options in proportion (`floor_probabilities`). Note: the library itself
  clamps options to 1% and renormalises whenever an option list is built, which leaves them just
  under 1% (0.99%); we floor on plain numbers first to avoid that.

## Safety checks (PLAN.md Step 4)

`forecast_safety.py` (pure functions, `tests/test_forecast_safety.py`), used in `main.py`:
- **Binary, fixed order:** median → stretch in log-odds by `STRETCH_K` (**1.0 = off**, architect
  27 Sep: not safe with 1-3 Gemini forecasts until measured; a setting we can turn on) → market
  blend (placeholder, Step 9) → extreme check (below 5% / above 95% only if at least 80% of the
  forecasts that ran are below 10% / above 90%; otherwise pulled back to 10% / 90%) → clip
  **2%–98%**. This replaces the interim 3%–97% clip.
- **Multiple choice:** every option at least 1%, summing to 1 (the library's mean per option; the
  median per option is Step 8).
- **Numeric/discrete:** the combined CDF must follow the platform rules (201 points, or the
  discrete count; increasing by at least 5e-05; steps at most 0.2, bigger for discrete; closed
  bound = 0/1, open bound = at least 0.001 in / at most 0.999). Reversed percentiles are put right.
  If every parsed value is outside the question's range (e.g. a x1000 unit error), the answer is
  re-parsed once with a units warning; if still wrong, that forecast is dropped.
- **Unit check vs the current value (28 Sep):** for numeric/discrete questions the Step 7 dossier
  ends with `CURRENT VALUE: <number> | UNIT: <unit> | DATE: <date>` (or `unknown`), parsed into
  `research_detail.current_value`. If a model's median is more than 10× or less than 0.1× that
  value (positive values only; skipped if the value is missing or ≤ 0), the parser is re-asked
  once with a units warning naming the current value. If still off, that model is **dropped** when
  combining, unless **every** model is flagged: then all are kept (the current value is probably
  wrong) and a warning is logged. Never a made-up forecast (architect, 28 Sep: no wide
  distribution around the current value). Tests: `tests/test_unit_check.py` (x1000 and x11 examples). Not done yet: the
  "median more than 10x or under 0.1x the current value from research" check, because the
  research has no structured current value yet (planner facts, Step 7).
- **Current-value check (28 Oct, architect; `research.check_current_value`):** when the question text,
  background, resolution criteria or fine print states a dated current value (a number next to a value
  word such as settled / closed / was / stood / latest, with a past date beside it; thresholds like
  "above $100 on Oct 15", undated values and bare years are ignored; "683 cents ($6.83)" also tries the
  bracketed figure) and the dossier's CURRENT VALUE differs by more than 20% (the larger over 1.2x the
  smaller), one line is added at the end of the dossier: "Note: the question says <value> (<date>); our
  research says <value> (<date>). Check which is more recent." The unit check then uses the more recent
  of the two when both are dated, else neither (same day: neither). Agreeing values: unchanged. Skipped
  (no line, unit check unchanged) when exactly one of the two is a percentage ("%" / "percent", the
  research side from its UNIT) or their signs differ: probably different quantities. The
  private question log keeps both values and which was used (`research_detail.current_value_check`).
  On 203 earlier question logs (read 28 Oct) it would have fired 2 times (45899 wheat, 45933).
  Tests: `tests/test_current_value_check.py`.
- **Every prompt** includes today's date and the question's close and resolve dates.
- **Before submitting,** the bot re-fetches the question and submits only if it's still open and
  unresolved. The library's own publishing is off; the bot submits itself. If the re-check itself
  fails, it submits anyway rather than risk skipping.
- **Never a pure guess** (architect, 27 Sep; PLAN.md rule 6): no 50% / equal-odds / flat
  fallback forecasts on real questions. An invalid forecast is dropped; if at least one real
  forecast is left, the median is submitted. If none, nothing is submitted and the question is
  retried by the next run (it isn't marked as forecast) until it closes. A tournament run with
  such a question is only red if the question closes within 25 minutes (a later run might not
  get to it); otherwise it leaves a `question-retry` warning. The daily health check goes red
  for any question that closed in the last 24 h without our forecast.

## Three checks (PLAN.md Step 1)

1. **When are forecasts submitted?** Each question's forecast is submitted as soon as that
   question is finished, not at the end of the run. `ForecastBot._run_individual_question`
   calls `report.publish_report_to_metaculus(...)` right after aggregating that question.
   Questions run in parallel (`asyncio.gather`). One catch: in tournament mode `main.py` runs the
   seasonal tournament first and MiniBench after it, so MiniBench questions wait for all seasonal
   questions to finish.
2. **Fall MiniBench slug/id and how long questions stay open** (Tournament info run, 27 Sep 2026,
   https://github.com/tonyelfilali-collab/fall26-bot/actions/runs/36330636832):
   - `minibench` resolves to **id 33125**, name "MiniBench", start 21 Sep 2026, close 9 Oct 2026:
     the current round (a bit under 3 weeks). Our code uses the slug `minibench`. If Metaculus
     moves that slug to each new round, we follow automatically; if it doesn't, we would keep
     pointing at 33125. Re-run **Tournament info** after 9 Oct to see which.
   - It had **0 open questions**, so how long MiniBench questions stay open is **not known yet**.
     Re-run Tournament info while MiniBench questions are open.
   - Seasonal: `fall-futureeval-2026` = id 33121, "Fall 2026 FutureEval Bot Tournament", start
     28 Sep 2026, project close 5 Mar 2027 (PLAN.md says the season ends 6 Jan 2027; the project
     close date is later). It already had 1 open question: 45516 (discrete), open 6 Sep 06:00 UTC,
     closing 28 Sep 05:59 UTC. The bot is off (`BOT_ENABLED` unset, free lineup), so it won't
     forecast it.
3. **AskNews calls per question:** `asknews/news-summaries` makes **2** calls per research report
   (`search_news` with strategy "latest news", then "news knowledge"), and there is 1 research
   report per question, so **2 calls per question**. Source: `AskNewsSearcher.get_formatted_news_async`
   in forecasting-tools 0.3.1. It waits between the two calls, because the free tier allows 1 call
   per 10 s. No retries, so 2 is the maximum (limit: 3).

## Workflows and what triggers them (Task 4)

All run on `ubuntu-24.04` (pinned; `ubuntu-latest` moves to Ubuntu 26 on 19 Oct 2026) with
`actions/checkout@v7` and `actions/setup-python@v7` (Node 24).

| Workflow | File | Triggers | Can spend / forecast real questions? |
|---|---|---|---|
| Forecast on new AI tournament questions | `run_bot_on_tournament.yaml` | schedule `7,27,47 * * * *` and `17,37,57 * * * *`; manual | Yes, but only if `BOT_ENABLED` is `true`; otherwise logs "BOT_ENABLED is not true, exiting" and stops before checkout |
| Forecast on Metaculus Cup | `run_bot_on_metaculus_cup.yaml` | manual only | Same `BOT_ENABLED` gate |
| Test Bot | `test_bot.yaml` | manual only (option: break on purpose) | bot-testing-area only; free lineup costs $0 |
| Review recent forecasts | `review_bot.yaml` | schedule Mondays 06:00 UTC; manual | Never spends or forecasts (read-only). The schedule also needs `REVIEW_BOT_ENABLED` and `BOT_ENABLED` both `true` |
| Credit check | `credit_check.yaml` | manual only | No: reads the key's limit/usage, runs no model |
| Tournament info | `tournament_info.yaml` | manual only | No: read-only Metaculus API |
| Scoreboard | `scoreboard.yml` | schedule Mondays 06:30 UTC (Scoreboard); daily 06:45 UTC (`report_schedule.py`: Scoreboard + calibration on Sat 7 Nov, Tue 10 Nov, and once when 15+ agent-era questions have resolved, marked in fall26-data `status/report_schedule.json`); manual (option: calibration) | No: read-only Metaculus API; writes reports to fall26-data |
| Keepalive | `keepalive.yaml` | schedule daily 05:00 UTC; manual | No: calls GitHub's "enable workflow" API for every workflow (no commit; since 1 Oct main requires the "Validate workflows" check, so a direct push is rejected) |
| Queue watchdog | `queue_watchdog.yaml` | workflow_dispatch every 10 min (cron-job.org); schedule `4,14,24,34,44,54 * * * *` as a backup; manual | No: cancels (force-cancels if GitHub refuses, #218; GitHub reads retried 3 times on 5xx/429/no answer, 4 Dec) only NEVER-started runs of `run_bot_on_tournament.yaml` ("queued"/"waiting" over 10 min, no runner, no step; never "pending" behind another run, never a started run; standing rule, architect 30 Oct); alert issue once a UTC day when it cancels anything; own queue `queue-watchdog` |
| Workflow lint | `workflow_lint.yml` | every pull request | No: YAML parse + actionlint (with shellcheck); job "Validate workflows" is a required check on main (ruleset "main: workflows must validate") |

Extra safety in code: while `bot_config.USE_CREDIT_KEY_LINEUP` is `False`, `main.py` refuses to run
any mode except `test_questions`, and the free lineup rejects any non-`:free` model.

The three forecasting workflows share one concurrency group (`forecast-bot`) and have a
60-minute timeout. GitHub keeps at most one run waiting in a group: if a second run queues up
behind it, the older waiting run is cancelled (the running one never is).

## Logs (Task 4)

- Our code logs only question id, status and cost (`fall26` logger).
- Every library log line at WARNING or above is shown as `[message hidden: public repo]` with the
  logger name, plus the error types if there was an exception. Library INFO/DEBUG lines are dropped.
- Errors show types and file:line (e.g. `RuntimeError at main.py:171`), never messages, because
  library error messages can quote model output.
- Trade-off: when something breaks, the public log says where but not why. Full details will go
  to the private `fall26-data` repo (PLAN.md Step 3).
- A run fails (red) if any question failed (`sys.exit(1)`), after writing the cost table.

## Credit check result (27 Sep 2026)

https://github.com/tonyelfilali-collab/fall26-bot/actions/runs/36330634993
The current `OPENROUTER_API_KEY`: limit **no limit**, used **$0**, remaining **no limit**, free-tier
key **true**. "No limit" means the key itself has no spending cap. Zero spend currently relies
on the account having no credit, plus the free-only lineup guard. When the Metaculus credit key
is in, run Credit check again: its limit should show the donated amount.

## Other things found

- The fork has no workflows registered and no secrets yet. Forked repos keep Actions workflows
  off until someone enables them on the Actions tab.
- Local development uses Python 3.11 (same as Actions). The old aiohttp in the lock file breaks
  on Python 3.14.

## Claude measurement (architect, 14 Nov)

`claude_measure.py`, started by hand: Replay lab with `claude_measure` = true (its own job, 120 minutes,
`ANTHROPIC_API_KEY`). Plain Fable 5.2 and plain Opus 5.5 (effort high, no tools, no web) forecast every resolved
tournament question that has a frozen dossier, using the bot's own prompt for the type, newest question first. Each
is scored with the Scoreboard's log scores next to submitted, Flash (the live combine of the log's Flash forecasts) and
claude_first (the live Claude forecasts when there were 2+, else the live ones plus both replays).
- **Money:** lab cap $14 at real cost. Before each call, the worst case (Fable $0.72, Opus $0.36) is reserved, and
  the cycle (live ledger, read fresh, + lab spend) must keep $9 left. No call after 16 Nov 00:00 UTC. A credit error
  stops it.
- **Ledger:** the live ledger is only read. Since 14 Nov (architect) the lab's Claude spend also goes to
  `status/claude_lab_spend.json` ({days, cycles}; written by the lab only), and the live bot adds that file's cycle
  spend to its own (`ClaudeBudget.cycle_spent`): step-downs and pacing see it. A file the bot can't read -> no Claude
  (fail closed); the health check shows the lab line and goes red if it can't read it. It's a separate file because
  a lab write to `claude_spend.json` during a live run would make that run's ledger save fail.
- **Resume and output:** a rerun resumes and never repeats an answered replay. The table (binary / numeric + discrete
  / multiple choice, counts) goes to `lab/claude_measure.md` (private); the public log shows counts and dollars only.
