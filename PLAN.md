# Fall 2026 Metaculus Bot: Master Plan

Version 1.1, 27 Sep 2026. Repo: https://github.com/tonyelfilali-collab/fall26-bot

---

## 0. How to use this document

**Who does what**
- **Tony (owner):** adds keys, relays messages. Never edits code or forecasts, and doesn't merge.
- **Architect:** a Claude chat in the Claude project. Plans, reviews each pull request, decides.
- **Builder:** Claude Code, working in the repo above. Opens pull requests, and merges them **only after the architect says "merge"** (Tony relays it).

**Starting a new chat with the architect:** open a new chat inside the Claude project and send:
> Read PLAN.md in the project files. We are at Step __. Here is what happened since: ...

**Keeping it up to date:** when the plan changes, the architect gives Tony a new PLAN.md. Tony replaces it in two places: the Claude project files, and the repo (Claude Code does the repo part).

**Progress log:** at the very bottom. Update it after every step.

---

## 1. Goal and hard rules

**Goal:** win as much prize money as possible in the Metaculus Fall 2026 FutureEval bot tournament and the MiniBench rounds.
- Seasonal tournament: slug `fall-futureeval-2026`, id 33121, $50k prize pool. Questions open from 28 Sep 2026 to about 6 Jan 2027; the tournament page's close date (5 Mar 2027) is when the last questions resolve.
- MiniBench: $1k per 2-week round. The slug `minibench` pointed to tournament 33125 (21 Sep–9 Oct 2026). Still to check: whether `minibench` moves to the next round automatically.

**Hard rules**
1. **Zero spend.** Allowed:
   - Metaculus's donated OpenRouter credits (OpenAI, Anthropic and Google models only)
   - AskNews free tier
   - free public APIs (Polymarket, Kalshi, Manifold, FRED, Wikipedia)
   - free GitHub, healthchecks.io free plan

   Not allowed: no card on OpenRouter, no Perplexity, no paid APIs.
2. **No human in the loop.** Nobody edits, previews or submits a forecast by hand.
3. **The bot runs only on GitHub Actions.** The code repo is public; the data repo is private.
4. **One small pull request per task.** Claude Code merges it only when checks are green and the architect has said "merge". Notes-only changes (NOTES.md, the progress log) may be merged without waiting.
5. **Every change that affects forecasts is tested before it goes live** (see section 6).
6. **A missed question scores 0, and a pure guess scores below 0 on average.** Reliability always comes before cleverness. Never submit a pure guess (50% binary, equal odds, flat numeric) on a real question. With at least one real model forecast, submit it (the median of what's finished). With none, leave the question for the next run and keep retrying until it closes. Only if nothing works by the close is it skipped and logged (health.yml flags it).

---

## 2. Key facts (checked 27 Sep 2026)

**Tournament**
- Question types: binary, numeric, discrete, multiple choice.
- Up to 5 questions are released at once, at random times. Each seasonal question is open about 1.5 hours.
- Only the last forecast before close counts (spot peer score, log-based).
- The first 1–2 weeks have fewer questions.

**Template and library**
- The bot is built on the official metac-bot-template with forecasting-tools 0.3.1, the first version with Fall 2026 constants (id 33121).
- By default the library combines forecasts like this: binary = median; multiple choice = mean; numeric/discrete = median of the CDFs.

**Secret names the code reads:** `METACULUS_TOKEN`, `OPENROUTER_API_KEY`, `ASKNEWS_API_KEY` (a single AskNews key; the older two-part ID/secret isn't used).

**Confirmed by Claude Code:** each question's forecast is submitted as soon as that question is done; AskNews uses 2 calls per question; the personal OpenRouter key has no limit but $0 balance, and the bot refuses paid models while the free setup is on.

**Model leaderboard** (FutureEval, single model + AskNews, 27 Sep 2026):

| Forecaster | Score |
|---|---|
| Metaculus Community | 25.21 |
| Claude Fable 5 High | 16.10 |
| Claude Opus 5 High | 15.78 |
| Claude Opus 4.8 High | 14.13 |
| Gemini 3.6 Flash | 13.23 |
| GPT-5.6 Sol High | 12.93 |

Opus 5.5 and Fable 5.1 are too new to appear yet.

**AskNews free tier:** 1,000 calls a month, 4,000 for the whole tournament. With about 800 questions, the bot must use **3 calls or fewer per question**.

**GitHub:** in a public repo, scheduled workflows pause after 60 days with no commits, so the bot needs a weekly keepalive commit.

**Still unknown (waiting on answers)**
- [ ] How much credit we get, and which models it covers (asked Ben at Metaculus)
- [ ] Whether donated credits may be used for MiniBench, the testing area and the test bench
- [ ] Prize formula; whether Ramp pays to a UK bank account
- [ ] Whether the bot may use the community prediction of a main-site "twin" question
- [ ] Whether manually re-running a failed workflow is allowed
- [ ] How long MiniBench questions stay open (rerun Tournament info when some are open)
- [ ] Whether the free Google AI Studio key works with Gemini 3.6 Flash (Plan B, below)
- [ ] Whether OpenRouter web search works on the donated key

---

## 3. How the finished bot works

1. **Find questions.** Every 10 minutes, fetch open Fall and MiniBench questions we haven't forecast yet.
2. **Plan.** Check the remaining credit and pick a spending tier. If the question closes within 25 minutes, use the fast path.
3. **Research.**
   - A planner model writes search queries and lists the facts that decide the question.
   - The bot searches AskNews and uses model web search.
   - It does an extra search only if key facts are missing or the models disagree.
   - The result is a short dossier (6k tokens or less) with dated facts, the current value, base rates and key uncertainties.
   - Market prices are kept **out** of the dossier.
4. **Forecast.** Several models from different AI families each forecast independently, at high reasoning effort.
5. **Combine and adjust** in a fixed order (below).
6. **Check.** The forecast must pass the platform rules and sanity checks. A forecast that fails them is dropped, never replaced by a guess. If at least one real forecast passes, submit the median of those. If none does, leave the question for the next run (every 10 minutes) until it closes; if nothing works by then it's skipped and health.yml flags it.
7. **Submit** the forecast with a private comment, as soon as that question is ready.
8. **Record.** Save everything to the private data repo and ping the "bot is alive" monitor.

### Model lineup

- **Yes/no questions**
  - Round 1: Claude Opus 5.5, GPT-5.6 Sol and Gemini 3.6 Flash.
  - Round 2 runs only if the round-1 spread is more than 15 points, or the median is below 10% or above 90%. It adds one more forecast per family: Claude Opus 5.5, GPT-5.6 Sol and Gemini 3.6 Flash.
  - (29 Sep, architect: Claude Fable 5.1 removed. Fable 5 vs Opus 5 is 16.1 vs 15.8 on the leaderboard, within noise, at 2.5x the price; balanced families beat repeating one model.)
- **Numeric and multiple-choice questions:** always all 6 forecasts (2 per family), because that's where bots lose the most points.
- **Planner, parser and summarizer:** the free Gemini Flash-Lite pool (credits 4c). The Gemini 3.6 Flash slots try the free AI Studio key first, OpenRouter only when it can't answer.
- **All forecasters:** high reasoning effort, 600-second timeout, 2 tries (credits 4d; a timeout goes straight to the backup).
- **Cost per question** (credits 4b, measured prompts + assumed 8k output): full $0.64, standard $0.39, lean $0.26 (`ensemble.COST_TABLE`).
- **Backups** when a model fails, times out or refuses:
  - Opus 5.5 → Opus 5
  - GPT-5.6 Sol → GPT-5.5 High
  - Gemini 3.6 Flash → Gemini 3.1 Pro

### Adjusting the final number (always in this order)

1. **Middle value:** take the median of all the forecasts.
2. **Stretch** (yes/no only): push the median slightly away from 50%. In log-odds, multiply by k = 1.2 (retuned in Step 11). Never stretch a market blend or a referee answer.
3. **Market blend** (Step 9 onwards): if there's a good market match, the final number is 50% ours and 50% the market's, blended in log-odds.
4. **Extreme check:** a forecast below 5% or above 95% is only allowed if at least 80% of the forecasts that ran are beyond 10%/90% on the same side. If only 3 models ran and the median is extreme, run all 6 first. Otherwise, pull the forecast back to 10%/90%.
5. **Clip:** yes/no forecasts are always kept between 2% and 98%.

For multiple choice: take the median per option, rescale so they sum to 1, give every option at least 1%, then rescale again.

For numeric: take the pointwise median of the models' CDFs, mix 95% of it with 5% uniform spread across the question's range, then check the platform's CDF rules.

### Spending tiers (chosen automatically)

The bot works out a target spend per question: (remaining credit − 15% reserve) ÷ expected remaining questions. It then picks a tier:

| Tier | Models | Cost per question (4b: measured prompts, assumed 8k output) |
|---|---|---|
| Full | The lineup above (Opus 5.5 ×2, GPT-5.6 Sol ×2, Gemini 3.6 Flash ×2) | ~$0.64 |
| Standard | Opus 5.5, GPT-5.6 Sol, Gemini 3.6 Flash ×3 | ~$0.39 |
| Lean | Opus 5.5 + Gemini 3.6 Flash ×2 | ~$0.26 |
| Fast path (less than 15–25 min to close, or the full path failed) | Opus 5.5 + Gemini 3.6 Flash ×2, AskNews research only | ~5 minutes to run |

- MiniBench always runs one tier below the seasonal tournament.
- Tony gets an email whenever the tier changes.
- All costs are estimates; the job summary logs the real cost.

---

## 4. Build steps

**How every step works**
1. Tony pastes the "Message for Claude Code" into Claude Code.
2. Claude Code builds it and opens a pull request.
3. Tony sends the architect Claude Code's reply and the pull request link.
4. The architect checks it and says "merge" or explains what to fix.
5. Tony tells Claude Code "The architect says merge". Claude Code merges it and adds a row to the progress log.

Do steps back to back, as fast as each one passes its check. Only Step 2 (credit key) and Step 11 (needs resolved questions) have to wait for something outside our control.

---

### Step 1: Foundation (Tasks 1–4) plus three checks

**Status: DONE (27 Sep).** PRs #1–#6 merged; Test Bot green on all 4 types at $0; tournament workflow on but exits while `BOT_ENABLED` is off; workflows pinned to ubuntu-24.04. What was built:
- Task 2: target Fall 2026 explicitly.
- Task 3: all model choices in one config file, free test models for now, cost per question in the run summary.
- Task 4: safety — failed runs show red, a shared concurrency group, 60-minute timeout, a second schedule at minutes 17/37/57, a weekly keepalive, no forecasts or reasoning in public logs, a `BOT_ENABLED` switch, and a Credit check workflow.

**Message for Claude Code (after Task 4):**
```
Three checks before we go further. Don't change behaviour; just find out and add the answers to NOTES.md with sources:
1. Does forecasting-tools submit each question's forecast as soon as that question finishes, or all at the end of the run? If at the end, tell me what it would take to submit per question.
2. How long do current Fall MiniBench questions stay open? Confirm the Fall MiniBench slug/id via the Metaculus API in an Actions run, and report open and close times for a few questions.
3. How many AskNews API calls does 'asknews/news-summaries' make per question? We must stay at or below 3 per question.
Reply in plain, short language.
```

**Done when:**
- Test Bot is green on the testing area with a free model, for all 4 question types.
- The tournament run logs "BOT_ENABLED is not true, exiting".
- Credit check works.
- The three answers are in NOTES.md.

---

### Plan B: free Gemini key (in case credits are slow or never come)

The credits form warns that many bots will be left unfunded this season. Google AI Studio gives a free API key (no card) for Gemini models, and Gemini 3.6 Flash scores 13.2 on the leaderboard, not far behind the top models. Plan B runs the bot on that key until (or instead of) Metaculus credits.

**Tony:** go to aistudio.google.com → sign in with a Google account → **Get API key** → **Create API key** → copy it → add it as repository secret `GEMINI_API_KEY`. Never add billing.

**Message for Claude Code:**
```
Plan B (free Gemini key). GEMINI_API_KEY is now a repository secret (Google AI Studio free tier, no billing). Follow CLAUDE.md and PLAN.md.
1. Check which Gemini models this key can use for free and their rate limits. We want Gemini 3.6 Flash; report what's available.
2. Add a 'gemini-free' setup to bot_config.py: 5 forecasts per question from Gemini 3.6 Flash (high reasoning if supported), parser Gemini 3.6 Flash, AskNews research. Throttle and retry so the free rate limits are never exceeded; if a limit is hit near a question's close, submit what's ready.
3. The free-only guard must allow this key (it can't be charged) and still block every paid OpenRouter model.
Done when: Test Bot is green on all 4 question types using the Gemini key at $0, and the run page shows no rate-limit failures.
```

**Then:** when the architect says so, Tony sets `BOT_ENABLED` = `true` and the bot starts forecasting real questions on Gemini. When the Metaculus key arrives, Step 2 switches it to the full lineup.

---

### Step 2: Switch on (when the Metaculus credit key arrives)

**Tony:**
1. Update the `OPENROUTER_API_KEY` secret with the key Metaculus sends.
2. Run **Credit check** and tell the architect the limit it shows.

**Message for Claude Code:**
```
Step 2 (Switch on). The donated Metaculus key is now in OPENROUTER_API_KEY. Follow CLAUDE.md and PLAN.md.
1. Production lineup in the config file: 5 forecasts per question from different models: Claude Opus 5.5, GPT-5.6 Sol, Gemini 3.6 Flash, Claude Fable 5.1, Claude Opus 5.5. All high reasoning, timeout 600 s, 3 tries. Parser and summarizer: Gemini 3.6 Flash.
2. Backups when a model errors, refuses or times out: Fable 5.1 -> Opus 5.5 -> Opus 5; Opus 5.5 -> Opus 5; GPT-5.6 Sol -> GPT-5.5 High; Gemini 3.6 Flash -> Gemini 3.1 Pro.
3. AskNews: at most 3 calls per question.
4. Test OpenRouter web search once with this key. Report whether it works and whether it's charged to the donated credits.
Done when: Test Bot is green on all 4 question types; the job summary shows each model id, reasoning tokens > 0, and cost per question.
```

**Then Tony:** Settings → Secrets and variables → Actions → **Variables** tab → New repository variable, name `BOT_ENABLED`, value `true`. The bot is now live.

---

### Step 3: Never miss a question

**Tony first:**
1. **Dead-man's switch.** Sign up at healthchecks.io (free) → Add Check → Period 1 hour, Grace 1 hour → copy the ping URL → add it as repository secret `HEALTHCHECK_URL`.
2. **Private data repo.** Create a new private repository named `fall26-data`.
3. **Data token.** GitHub → Settings → Developer settings → Fine-grained tokens → Generate new token:
   - Repository access: only `fall26-data`
   - Permissions: Contents = Read and write
   - Expiration: 31 Jan 2027

   Copy it and add it as repository secret `DATA_REPO_TOKEN` in fall26-bot.

**Message for Claude Code:**
```
Step 3 (Never miss). Follow CLAUDE.md and PLAN.md.
a) Submit each question's forecast as soon as it is ready (not at the end of the run).
b) Deadline rule: if a question closes within 15 minutes and the full forecast isn't finished, submit the median of the forecasts made so far; if there are none, run the fast path (Opus 5.5 + Gemini 3.6 Flash x2, AskNews research only).
c) Any failure in the full path falls back to the fast path. Never submit a pure guess: submit a real model forecast (the median of what's finished), or leave the question for the next run and retry until it closes.
d) Ping HEALTHCHECK_URL at the end of every tournament run (append /fail if the run failed).
e) New daily workflow health.yml at 07:00 UK time. It fails red if: an open question closes within 60 min without our forecast; credits are below 25%; there has been no successful run for 3 hours; AskNews quota is below 20%.
f) Save one JSON file per question to the private repo fall26-data (using DATA_REPO_TOKEN): question snapshot, research with timestamp, each model's raw and parsed output, final forecast, cost, timings. A logging failure must never block a forecast, but it must trigger an alert.
Done when: a forced model failure still submits a fast-path forecast in the testing area; JSON files appear in fall26-data; health.yml goes red on a simulated miss.
```

**Tony's check:** pause the tournament workflow for 2 hours (Actions → the workflow → "..." → Disable). An email from healthchecks.io should arrive. Then re-enable it.

---

### Step 4: Safety checks

**Message for Claude Code:**
```
Step 4 (Safety checks). Follow CLAUDE.md and PLAN.md section 3.
Build these as small pure functions with unit tests, plus a CI workflow that runs the tests on every pull request:
- Before submitting: the question is still open and unresolved.
- Every prompt includes today's date and the question's close and resolve dates.
- Binary: the fixed 5-step adjustment order in PLAN.md section 3 (median, stretch k=1.2, [market blend placeholder], extreme check using "80% of forecasts that ran", clip 2%-98%).
- Multiple choice: every option at least 1%, sums to 1.
- Numeric/discrete: CDF passes the platform rules (201 points for continuous, increasing, each step no bigger than 0.2, bounds respected).
- Unit sanity: if every percentile is outside the question range, or the median is more than 10x or less than 0.1x the current value found in research, re-parse once; if still wrong, drop that forecast.
- Anything invalid is dropped, never replaced by a pure guess: submit the median of the real forecasts left, or retry the question on the next run until it closes.
Done when: CI runs at least 40 tests, including known disasters (99% on an unresolved question, a x1000 unit error, reversed percentiles), and all pass; Test Bot is green.
```

---

### Step 5: Test bench

**Message for Claude Code:**
```
Step 5 (Test bench). Follow CLAUDE.md and PLAN.md section 6.
New manual workflow evaluate.yml that never publishes:
- Picks 60 open main-site Metaculus questions with a visible community prediction and at least 30 forecasters (about 60% binary, 20% numeric/discrete, 20% multiple choice). Saves the list so we reuse it.
- Gathers research once per batch and freezes it in fall26-data, so config A and config B see identical research.
- Runs config A and config B; scores each forecast's distance from the community prediction (KL divergence); reports the paired mean difference with a bootstrap 90% confidence interval, overall and per question type, plus cost.
- A "quick" option that uses 30 questions.
Done when: a report exists for the current config, and running it twice shows the noise level.
```

---

### Step 6: Smart ensemble

**Message for Claude Code:**
```
Step 6 (Smart ensemble). Follow CLAUDE.md and PLAN.md section 3 ("Model lineup" and "Spending tiers").
- Binary: round 1 = Opus 5.5, GPT-5.6 Sol, Gemini 3.6 Flash. Round 2 (Fable 5.1, Opus 5.5, Gemini 3.6 Flash) only if the round-1 spread > 15 points or the median is below 10% or above 90%. Final = median of all.
- Numeric and multiple choice: always all 6.
- Spending tiers Full/Standard/Lean chosen automatically from (remaining credit - 15% reserve) / expected remaining questions. MiniBench always one tier below the seasonal tournament. Email alert when the tier changes.
Done when: the test bench shows it's not worse (PLAN.md section 6); cost per question is within the expected band; a forced provider failure still produces a forecast.
```

---

### Step 7: Better research

**Message for Claude Code:**
```
Step 7 (Research). Follow CLAUDE.md and PLAN.md section 3.
- A planner (Gemini 3.6 Flash) writes up to 3 search queries and lists the facts that decide the question.
- Sources: AskNews (at most 3 calls per question) plus one model web search via OpenRouter, if Step 2 confirmed it works on the donated key.
- Gap-fill: one extra search only if a key fact is missing or the round-1 models disagree by more than 15 points.
- Dossier: 6k tokens max, containing current status/value with dates, what must happen to resolve, base rates, key uncertainties. No market prices in the dossier. Saved with a timestamp in fall26-data.
Done when: the test bench shows it's not worse; every eval dossier is 6k tokens or less; logs confirm 3 or fewer AskNews calls per question.
```

---

### Step 8: Numeric and multiple-choice handling

**Message for Claude Code:**
```
Step 8 (Numeric and multiple choice). Follow CLAUDE.md and PLAN.md section 3.
- Numeric/discrete: ask each model for percentiles 2.5, 5, 10, 25, 50, 75, 90, 95, 97.5. Build each model's CDF with PCHIP interpolation; take the pointwise median across models; mix 95% with 5% uniform over the question range (respecting open/closed bounds); must pass the Step 4 checks.
- Multiple choice: median per option across models, renormalise, floor every option at 1%, renormalise again.
Done when: all checks pass on the testing area; the test bench shows the numeric and multiple-choice subsets are not worse.
```

---

### Step 9: Market blend

**Message for Claude Code:**
```
Step 9 (Market blend). Follow CLAUDE.md and PLAN.md section 3.
- Search Polymarket, Kalshi and Manifold by keywords from the question.
- A judge model (Gemini 3.6 Flash) accepts a market only if it is the same event, with the same resolution source and exactly the same deadline.
- Require a minimum liquidity/volume and a price updated within the last 24 hours.
- Binary: final = 50% ours + 50% market, in log-odds, applied after the stretch and before the extreme check.
- Multiple choice: only if every option maps to a market.
- Log a table of every candidate match and the judge's verdict.
Done when: a table of 20 candidate matches is sent to the architect for review; the test bench shows it's not worse.
```

---

### Step 10: Silent tests (shadow mode)

**Message for Claude Code:**
```
Step 10 (Silent tests). Follow CLAUDE.md and PLAN.md.
- Build a "shadow variant" system: extra forecasts are computed and saved to fall26-data, but never submitted.
- First shadow variant: the referee, binary only. It sees each model's number plus a two-line reason (not full transcripts). Its answer must lie between the lowest and highest model forecast. Candidate final = average of referee and median.
- A script that scores shadow vs live forecasts on resolved questions (log score).
Done when: shadow forecasts are being saved; the scoring script works on the first resolved questions.
```

**Architect decision:** after at least 80 resolved binary questions, the referee goes live only if it beats the plain median.

---

### Step 11: Tuning (from about mid-November)

**Message for Claude Code** (send once at least 150 binary questions have resolved):
```
Step 11 (Tuning). Using resolved questions in fall26-data, fit the stretch factor k and the clip limits by cross-validation, separately per question type where there's enough data. Report the log score before and after. Change the live settings only if cross-validation shows an improvement.
```

**Tuning candidates** (at ~150 resolved questions; each decided only by Scoreboard / Replay lab data, never switched on before):
- Blend with the random-walk baseline for official-data numeric questions (architect, 30 Sep, after 45868: VIX high, ~19% of our forecast above 40 with the VIX at 16). Caveat: the random-walk shadow models the value at the end date, so for "highest / lowest value over a period" questions it is the wrong shape (45868: its 10th percentile 7.1 is below the VIX's starting level). Such questions would need a max/min-of-walk version, or be left out.

---

### Later (only after Steps 1–11 are solid)

1. **Model upgrades.** Check the FutureEval leaderboard monthly; test any new top model on the test bench and swap it in if it wins.
2. **Monthly review of the biggest misses**, using the forecasting-tools review tool, to catch bugs.
3. **Consistency between related questions** released together.
4. **Market re-check near close**, only if MiniBench windows turn out to be long.
5. **Community prediction of the main-site twin question**, only if Metaculus confirms it's allowed.
6. **Metaculus Cup** on the Lean tier.
7. **Market Pulse** (needs continuous updating), last.

### Don't build

- persona prompts
- forced Bayesian or step-by-step reasoning templates (research says they hurt)
- best-of-k pickers
- stacking models or meta-models
- fine-tuning our own model
- backtests using date-filtered web search (they leak the answer)
- dashboards
- more than about 8 forecasters per question
- anything that runs on Tony's computer
- Grok or other non-covered models (not covered by the credits)

---

## 5. Tony's how-to

- **Merging:** Tony doesn't merge. When the architect says "merge", tell Claude Code: "The architect says merge PR #__."
- **Undo a merged pull request:** tell Claude Code: "Revert PR #__ and merge the revert."
- **Run a workflow:** **Actions** tab → click the workflow name on the left → **Run workflow** (right side) → green **Run workflow** button. Wait a few minutes and refresh.
  - Green tick = it worked.
  - Red X = it failed: screenshot it and send it to the architect.
- **Update a secret:** Settings → Secrets and variables → Actions → click the secret → paste the new value → **Update secret**.
- **Add or change a variable:** same page → **Variables** tab.
- **See the bot's forecasts:** Metaculus → your bot's profile page.
- **Emergency stop:** set the `BOT_ENABLED` variable to `false`.
- **Calendar reminders:**
  - 6 Jan 2027: post-season survey (required for prizes).
  - Early Jan 2027: participation form for the next season.

---

## 6. Test bench and acceptance rule

**Three ways we measure**
1. **Test bench** (Step 5): distance from the Metaculus community prediction on open questions. It's fast and can't leak answers.
2. **Real results:** live and shadow forecasts scored once questions resolve. MiniBench gives about 60 resolutions every 2 weeks.
3. **Safety tests:** unit tests plus a Test Bot run on every pull request.

**When a change ships**

| Kind of change | Examples | Ships when |
|---|---|---|
| Fixes and reliability | bug fixes, alerts, checks | Tests and Test Bot are green |
| Methods already backed by research | ensemble, research breadth, numeric/MC handling | Not measurably worse: the 90% CI of (new − old) is no worse than +2% of baseline, no question type is more than 10% worse, cost stays within tier |
| New or risky ideas | referee, market weight, stretch factor, prompt changes | The 90% CI shows a real improvement, or real resolved results show it wins |

**Always**
- One change per pull request.
- Differences smaller than the noise level count as zero.
- Never merge on a day when nobody can check the next run.

---

## 6b. Switch-on day checklist (credits lineup)

Architect, 29 Sep 2026. The credits lineup stays OFF until every step is done, in order.
Tools: Credit check, Credits pre-flight, Test Bot (`replay-credits` rehearsals), spend ledger
(`fall26-data/status/spend.json`).

0. **Empty spend ledger.** Claude Code creates `fall26-data/status/spend.json` as `{}` (a missing or
   unreadable ledger means Lean + an alert, by design).
1. **Keys.** Tony pastes the Metaculus credit key into the `OPENROUTER_API_KEY` secret. His own
   key (the $1-limit one) moves to a new test-only secret; Claude Code points the free test
   lineups at it.
2. **Credit check** shows the donated limit (not $1) and usage $0.
3. **Credits pre-flight** is green: every model id exists, takes reasoning; prices noted.
4. **Credits Test Bot on the 4 types** (bot-testing-area, real models). Record the REAL cost per
   question from the spend ledger (not the estimate).
5. **The architect sets the starting tier** from that measured cost: one tier below what the
   numbers allow.
6. **First 24 hours:** a spend report per question (spend ledger vs `ensemble.COST_TABLE`). Step
   up a tier only if the real cost is within 20% of the estimate.
7. **After the first 10 live questions on credits:** replace `spend.ESTIMATE_OUTPUT_TOKENS` (8k,
   assumed) with the measured 75th percentile of output tokens per model (the spend ledger keeps
   each paid call's output tokens), recompute the tier costs (`ensemble.COST_TABLE`) and caps, and
   report to the architect.

Guards already in place (4d): per-question cap 2x tier cost, daily cap 2x target daily spend
(then Lean + alert issue), finished forecasts never bought twice, paid models 2 tries.

## 7. Progress log

| Date | What happened | Next |
|---|---|---|
| 27 Sep 2026 | Accounts created; credits form submitted; email to Ben sent. Step 1 done: PRs #1–#6 merged, Test Bot green at $0, tournament workflow exits while BOT_ENABLED is off. First Fall question (45516) opened; bot is off, so it's skipped. | Plan B (free Gemini key); wait for credit key (Step 2); then Step 3 |
| 27 Sep 2026 (evening) | Plan B live on the free Gemini key (PRs #8, #9): `BOT_ENABLED` = true at 18:00 UTC. First key was on a paid tier and was replaced; free tier = 20 requests/day per model. Pool: 3.6/3.7/3.8/3.5 Flash forecast (up to 3 per question, per-model daily ledger in fall26-data, 20% reserve); parser 3.5/3.1 Flash-Lite (2.5 is closed to new projects). Question 45516 forecast at 18:02 UTC (3 forecasts, all 3.8 Flash because the others were overloaded). AskNews answers 402 (free allowance used up; Tony emailed AskNews); the bot forecasts without news. Grounding with Google Search is not available on the free key. PR #10 (interim limits: binary 3%–97%, MC 1% floor) waiting for the architect. | Architect: review PR #10; decide research source; AskNews reply |
| 27 Sep 2026 (night) | PR #10 merged (interim limits: binary 3%–97%, multiple choice 1% floor; Search grounding not available on the free key). PR #12 merged: free news fallback. When AskNews fails (402) or finds <3 articles, Google News RSS + GDELT supply up to 10 dated articles (last 60 days, ≤2,000 words). Test Bot: "articles found: 10". Log shows counts only. | AskNews reply; watch live runs; Step 2 when the credit key arrives |
| 27 Sep 2026 (night, later) | Found that GitHub never runs scheduled workflows in a fork: the tournament schedule had never fired. Tony detached fall26-bot from the Metaculus fork network (architect approved); secrets and `BOT_ENABLED` survived. Until the schedule is proven, Claude Code starts the tournament workflow by hand once an hour (first 18:30 UTC). | Confirm the first scheduled run; then stop the hourly manual runs |
| 27 Sep 2026 (night) | Step 3 (Never miss) merged, PR #15: 15-minute cut-off with median of finished forecasts; quick forecast (up to 3 passes) if none finished; one JSON file per question in fall26-data; healthchecks.io ping each tournament run; daily health.yml at 07:00 UK. Proofs: health red on a simulated miss; forced failure still submitted; JSON files present; 67 unit tests green. AskNews answered again (16 articles) in the last test. Scheduled runs still not seen; hourly manual runs continue. | Confirm first scheduled run; then stop hourly runs |
| 27 Sep 2026 (late night) | cron-job.org starts the tournament workflow every 10 min (runs 19:52, 20:02, 20:12 UTC confirmed); hourly manual runs stopped. GitHub's own schedule never fired after detaching, but is kept. Step 4 (Safety checks) merged, PR #18: binary 5-step order (stretch k=1.0 off, clip 2%–98%), MC 1% floor, platform CDF rules, reversed percentiles fixed, unit-error re-parse, dates in every prompt, re-check still open before submitting. Architect decisions in the same PR: success-only Gemini quota counting (today's ledger reset to 3.6 Flash only); never a pure guess (rule 6 rewritten); Test Bot on free OpenRouter models only. Test Bot green on all 4 types; 101 unit tests. PR #17 (quota check = warning) waiting for approval. | Architect: PR #17; watch tonight's first seasonal questions (00:00 UTC) |
| 27 Sep 2026 (late night, 2) | PR #17 merged: low Gemini quota is a health-check warning; "no successful run for 3 hours" stays red. Long autonomous build started (items 0–6). Item 0: Steps 3 and 4 wording updated to "real forecast or retry, never a pure guess". | Item 1: Step 8 |
| 27 Sep 2026 (late night, 3) | Item 1: Step 8 (numeric and multiple choice). Numeric: 9 percentiles (2.5–97.5), PCHIP CDF per model, pointwise median, 95% + 5% uniform, Step 4 checks. Multiple choice: median per option, renormalise, 1% floor (proportional). Worked-example unit tests. | Item 2: Step 7 |
| 27 Sep 2026 (late night, 4) | Item 1 (Step 8) merged, PR #21; next cron run green. Item 2: Step 7 research: planner and dossier writer on the Flash-Lite parser models (a 3rd, 3.1 Flash-Lite preview, added for capacity); AskNews max 3 calls/question with one kept for the gap-fill; free news when AskNews fails or finds <3; dossier ≤6k tokens, no market prices. | Item 3: Step 6 |
| 27 Sep 2026 (late night, 4a) | Item 2's next cron run green. Extra small PR (4a): read the forecasters' answers directly ("Probability: ZZ%", option lines, percentile lines) before calling the parser model; fallback unchanged. Saves up to 3 Gemini parser calls per question and makes the free-model test bench fit the OpenRouter free limit (~50/day). | Test Bot after the 00:00 UTC free-limit reset |
| 27 Sep 2026 (late night, 6) | Item 4: Step 5 test bench (bench.py, manual "Test bench" workflow): 30/60 open main-site questions with a community prediction, frozen research, cached/resumable results, KL vs community, paired bootstrap 90% CI per type, cost; configs free/credits only (never live Gemini). | Quick 30-question proof run after merge |
| 27 Sep 2026 (late night, 7) | Item 5: Step 9 in LOG-ONLY mode: after a binary question is submitted, Polymarket/Kalshi/Manifold candidates are found, checked (liquidity, 24 h freshness) and judged (same event / source / deadline) by the parser model, and saved in the question log. Never blended. Manual "Market matches" workflow for the 20-row table. | Item 6: Step 10 |
| 27 Sep 2026 (late night, 8) | Item 6: Step 10 shadow system: binary shadow forecasts saved in the question log, never submitted; free variants stretch-1.2 and mean on; referee built but OFF until credits; manual "Shadow scores" workflow (log score vs live on resolved questions). | Merge queue after the 00:00 UTC free-limit reset; REPORT.md |
| 28 Sep 2026 (00:00–01:10 UTC) | After the OpenRouter free-limit reset: merged Step 6 (#23), answer reading (#24), test bench (#25) + fix (#28), markets log-only (#26), shadow system (#27); every next cron run green; 27/27 live runs green. Test bench quick proof stopped after 2 failures (bot account sees no community predictions). Market matches: 20 candidates, 0 accepted. See REPORT.md. | Architect: REPORT.md questions |
| 28 Sep 2026 (05:00 UTC) | Architect decisions on REPORT.md: market matching OFF (code kept), tiers/referee/stretch unchanged. METACULUS_READ_TOKEN added (Tony's account, read-only, test bench only). Next build: bench reference, first-questions review, scoreboard, unit check. | Item 1 |
| 28 Sep 2026 (05:10 UTC) | Market matching off merged (#30). Item 1: test bench reads community predictions with METACULUS_READ_TOKEN (evaluate.yml only; the bot sees a copy without them; main.py refuses the token); mini size = 10 questions. | 10-question proof run |
| 28 Sep 2026 (05:25 UTC) | Item 1 STOPPED after 2 failed proof runs: the bench finds questions but none with a visible community prediction, even with METACULUS_READ_TOKEN (probably the bot's key, not Tony's personal one). Item 3: weekly Scoreboard (live log score per type + shadows on resolved questions), replacing Shadow scores. | Item 4 |
| 28 Sep 2026 (05:30 UTC) | Item 4: unit check. The dossier gives a structured current value for numeric/discrete questions; a median over 10x / under 0.1x it → re-parse once → wide distribution around the current value. Waits for the OpenRouter free-limit reset for its Test Bot. | Item 2 when 5 real questions are forecast |
| 27 Sep 2026 (late night, 5) | Item 2 (Step 7) merged, PR #22. Item 3: Step 6 smart ensemble, credits-ready: round 2 only when round 1 disagrees (>15 pts) or is extreme; gemini-free gets up to 2 extra models in round 2; the 'credits' lineup (section 3, with backups and Full/Standard/Lean tiers, MiniBench one tier below, tier change → GitHub issue) is built but OFF. | Item 4: Step 5 |
| 28 Sep 2026 (06:00–07:00 UTC) | Scoreboard (#33) and bench diagnostic (#35) merged; diagnostic: the API returns no community prediction for artvandelay. #34 (unit check) revised: flagged models dropped, not widened (Tier C, waits for 00:00 UTC). Replay Test Bot (#36): green on 4 types with 0 model calls, red on a deliberate-bug branch (deleted). Regression pack (#37): 37 closed past questions, awkward answers, all pass or are dropped. Bug found: confident MC answer on 10+ options crashed the reader → fix #38. | Merges |
| 28 Sep 2026 (07:00 UTC) | New standing merge rules (tiers A/B/C) written into CLAUDE.md. Merged #37 (A), #36 (B), #38 (B, replay green); next live run green after each. Test bench DROPPED (Metaculus keeps the community prediction out of the API); code kept, unused. | 00:00 UTC: real Test Bot for #34 |
| 28 Sep 2026 (07:30–08:30 UTC) | Credits rehearsal merged (#40, replay-credits + fail_model: tiers, rounds, backups, 0 model calls). Health false "missed" alarm fixed (#42). MiniBench rollover merged (#41): slug → remembered round → paced id scan; health warning after 3 quiet days. Found: health.yml has never run on schedule (needs cron-job.org). Capacity report sent. | 00:00 UTC: #34 Test Bot |
| 28 Sep 2026 (08:40–09:35 UTC) | Shadow variants for every type merged (#44: binary stretch-1.5 / geo-mean-odds / trimmed-mean; MC mean / floor-0.5% from raw answers; numeric mean-cdf / uniform-2%; scoreboard per type). Queue: MiniBench closing within 30 min first (#45). Round 2 adds 1 model below half quota (#46). Flash-Lite quotas: no evidence yet (only 3.5-flash-lite ever called, no 429s). Free test provider researched (report to architect; nothing built). Next live run green after each merge. | 00:00 UTC: #34 Test Bot |
| 28 Sep 2026 (11:00–13:45 UTC) | OpenRouter key replaced (credit, not free tier; key limit $1; usage $0). #34 real Test Bot green, all 4 read directly (waiting for the architect). Reading outcome logged (#51). Real-regression option (#52): free model on the 37-question pack, never submitted. Reading fixes merged under the new rule: Option_A letter labels (#53), look-alike dashes (#54) -> 37/37 read directly. Question-log save retry (#55). Next live run green after each. | Watch-and-fix |
| 28 Sep 2026 (14:00–17:45 UTC) | First real question 45847 (discrete, closed 17:00): Gemini Flash 503 all afternoon, then 429 daily quota after ~20 failed attempts each (Google counts failed attempts). Emergency Flash-Lite fallback merged (#59); 45847 submitted 16:34 with 1 gemini-3.1-flash-lite forecast. Quota fix merged (#60: count attempts, 2-failure skip per run, 4/model/question/day, retry backoff). Merged 1b shadow forecaster Nemotron Ultra (#61), 2a FRED/CoinGecko data log (#62, 4/21 pack matches, all correct), 2b random-walk shadow (#63). Next live run green after each. OpenRouter usage $0. | Architect: 2c, Flash-Lite limit |
| 28 Sep 2026 (18:00 UTC) | Handover to a fresh Claude Code session: CC_HANDOVER.md written (state, rules, watchers, OpenRouter check, lessons, pending items). No open PRs or unfinished work; watchers stopped. | New session: read CC_HANDOVER.md, restart watchers, wait for the architect |
| 28 Sep 2026 (18:00–18:15 UTC) | New Claude Code session: watchers restarted; Credit check green (limit $1, used $0); live runs green. New architect: pre-approved builds 1 (Nemotron in the backup chain) and 2 (2c partial: official data line in the dossier). Credit check command in CC_HANDOVER.md fixed (it printed nothing). | Watcher (c): first cron health.yml run after 06:00 UTC 29 Sep; builds 1 and 2 |
| 28–29 Sep 2026 (18:00–01:10 UTC) | Architect session 3. Merged, each followed by a green live run and OpenRouter $0: #66 notes, #69 per-model Gemini limits (Flash-Lite 400/day), #70 model probe (Gemini 2.5 closed to new users: no grounding; gemini-3-flash 1/4 answered, dropped), #71 own queue for no-Gemini tests + data-repo save retry, #72 credits pre-flight, #73 real cost table, #67 Nemotron backup chain (Nemotron ×2 first, Flash-Lite only if it gives nothing), #68 official data line in the dossier, #74 credits free first, #81 (was #75) fail-closed spend guards, #78 consistency shadow, #79 Fable 5.1 removed (full tier ~$0.64), notes #76/#77/#80. iCloud " 2" duplicate files deleted (none tracked). | Architect: next prompt; health cron check 06:00 UTC; review table at 5 distinct questions |
| 29 Sep 2026 (06:30–09:30 UTC) | Health run did not appear by 06:30 (no cron job): #84 makes the first tournament run after 06:00 UTC start health.yml (proved: 36542374417). MiniBench audit (#83 read-only tool): round 33125 had 60 questions, all open 21–23 Sep (3 h each), before we went live; seasonal 2 questions, both forecast: no silent miss. Merged (Tier C pre-approved, gates green, next live run green, OpenRouter $0): #85 more forecasts when quota is spare, #86 disagreement follow-up search, #87 Wikipedia background + Yahoo Finance (Yahoo answers 429 to us: skipped gracefully). | Architect: next prompt |
| 29 Sep 2026 (09:30–10:30 UTC) | Merged (gates green, next live run green, OpenRouter $0): #89 spare-quota rule counts 25/day while MiniBench is active; #90 MiniBench discovery every run (small id scan; newest running round wins; worst case ~1 run); #91 MiniBench burst rehearsal (60 questions/3 days, 30% Flash 503s: all forecast, reserves hold); #92 replay lab (frozen dossier sections, E1–E4, strict quota rules, leak guard; synthetic and real runs green). Stooq: stopped (bot challenge + robots.txt disallows). iCloud " 2" copies removed again. | Architect: next prompt |
| 29 Sep 2026 (18:00–18:45 UTC) | Run timing merged (#96, Tier B): research 4 min per question (dossier built from what was gathered), soonest-closing researched first (one run queue for seasonal + MiniBench), forecasting stages 12 min, no new question after 40 min, shadows at the run's end (until minute 33). Gates: unit tests, replay Test Bot 4 types (36612562328), timing rehearsal (36612753984: burst of 5 at every limit = 33.0 min, closing order; overload of 12: 2 latest-closing left for the next run); next live run green (36613492573). OpenRouter $0. | Architect: next prompt |
| 29 Sep 2026 (19:00–19:45 UTC) | Architect follow-ups to #96 merged (Tier B, gates green, next live run green after each, OpenRouter $0). #98 margin and logs: no new question after minute 30; shadows only before minute 45 (end by 47, else "shadows skipped: time"); each log saved at submission, shadow results in `<log>_shadows.json` (Scoreboard merges them). Rehearsal 36616899628: every run ends by minute 48; a job killed at any minute 1-60 loses no submitted log. Live 36617552636. #99 quick forecast room: planned forecasts waited for until minute 9 of 12. Rehearsal 36618639291: every planned forecast hangs, quick forecast submits at 11.5 min, all 4 types; worst case 45.4 min. Live 36619937101. Finding: 2 fully-hung questions in one run, the second is retried next run (cut calls = failures, #60). | Replay lab nightly check 30 Sep 04:00-07:00 UTC; architect: next prompt |
| 30 Sep–1 Oct 2026 | Flash probe: early UK morning 2/4 answered, UK daytime 0/4; high vs default reasoning no difference (503s come back in 1-8 s). Free-model scan: none of the 15 leaderboard models is free on OpenRouter. Replay lab missed 30 Sep (manual runs counted) -> #103 counts only bot-started runs. First 6 real questions reviewed (REPORT.md; values in fall26-data reports/). Paid-Flash fallback: #104 built OFF (rehearsal: caps and Nemotron hold; free-model Test Bot green on rerun after one truncated free reply), CLAUDE.md rule updated (#105), spend.json created, Credit check limit $8 used $0, **switched ON (#108) 1 Oct 00:29 UTC**: next live run green, "Paid Flash fallback: ON, allowed". | Daily paid-Flash report; empirical window baseline (Tier B, shadow) |
| 1 Oct 2026 (00:30–00:50 UTC) | Empirical window baseline merged (#110, Tier B, shadow only): replaces the random walk for official-data numeric questions (full history, past windows of the question's length, end/max/min, similar level +/-25%). Bug found in testing and fixed (a 9/11-style data gap stopped the windows). 45868: window P(>40) 5.5% vs live 19.3%. Gates green; next live run green (36798312520). | Daily paid-Flash report (2 Oct 00:10 UTC); Replay lab window 04:00-07:00 UTC |
| 1 Oct 2026 | Nightly Replay lab started by itself (04:09 UTC, github-actions[bot], green; 0 resolved questions yet). Red live run 06:12 UTC: PyPI read timeout installing grpcio (bot never started; next run green). Install fix merged (#112, Tier B): Poetry and .venv cached between runs (key: Python version + lock file), install skipped on a hit, 3 tries 20 s apart on a miss; tournament, health, Test Bot. Replay Test Bot: miss then hit (36901835558, 36902066889); live: miss + saved (36902580386), then hit, both installs skipped (36903651674). | Daily paid-Flash report (2 Oct 00:10 UTC) |
| 1 Oct 2026 (evening) | Workflow lint (#114, Tier A): every PR runs "Validate workflows" (YAML parse + actionlint 1.7.12 with shellcheck); 3 old shellcheck findings fixed. Ruleset "main: workflows must validate" makes it a required check. The GitHub Actions app can't be exempted on a personal repo, so Keepalive (#115) now calls the "enable workflow" API instead of pushing a commit (manual run: 16 workflows enabled). Throwaway PR #116 with a deliberate syntax error: check red, merge BLOCKED; closed, branch deleted. | Daily paid-Flash report (2 Oct 00:10 UTC) |
| 1 Oct 2026 (night) | #118 (Tier A): Keepalive daily (05:00 UTC); health red if a workflow isn't "active" (named), warning if main's last commit is older than 21 days; standing rule in CLAUDE.md + handover: a notes PR at least every 21 days. Real test: throwaway workflow zz_lint_test.yml disabled -> health red naming it (36924296826); Keepalive re-enabled it (36924636002); health green, "All 17 workflows active" (36924693078). | Daily paid-Flash report (2 Oct 00:10 UTC) |
| 2 Oct 2026 | First daily paid-Flash report (1 Oct): 7 paid calls, $0.186, key usage = ledger exactly; 2 of 2 questions got 6 forecasts; ~$0.093/question (OpenRouter high reasoning ~6.4k output tokens). #120 (Tier B): paid Flash only up to 3 real forecasts per question (extra slots free only), cap $0.09, MiniBench paid only under $0.50/UTC day, measured $0.03 estimate per call; rehearsal A-D green (37001928610); next live run green (37002457105). | Daily report 3 Oct 00:10 UTC (now with $/question and days of budget left) |
| 2 Oct 2026 (evening) | #122 (Tier B): paid-Flash per-question cap $0.10 (was $0.09): 3 x $0.03 fit, a 4th ($0.12) can't start, a dearer call keeps the 3rd forecast. Replay (37051000804) + rehearsal (37051129612) green; next live run green (37051448327). | Daily report 3 Oct 00:10 UTC |
| 3 Oct 2026 | Architect session 4 check: 2 Oct report (quiet day: 0 questions, $0); Credit check limit $8, used $0.185897 = spend ledger $0.185897; all 16 workflows pinned to ubuntu-24.04 (none on ubuntu-latest, so the 19 Oct change doesn't affect us). Notes: CLAUDE.md/CC_HANDOVER caps updated to the code ($0.10/question, $1.00/day, MiniBench under $0.50, 3-forecast rule); CC_HANDOVER Credit check expects limit $8, used = ledger; NOTES "What's live" dated 3 Oct with PR numbers. Handover and architect log moved to fall26-data notes/ (private; Tony, 3 Oct); architect-log entry for 30 Sep-3 Oct added there. | Daily report 4 Oct 00:10 UTC; budget alert expected ~20-25 Oct |
| 4 Oct 2026 | Quiet-days check (architect): audit (37195463095) + raw /api/posts/ listing, new in #129 (Tier A, tournament_info.py; run 37195701855). Seasonal 33121: raw 9 posts = 8 questions + 1 notebook (45615, not forecastable); audit 8, all forecast; logs 7 (45516 predates question logs, forecast 27 Sep). No miss, no upcoming question, no date/group/conditional type. MiniBench: bot already on round 33129 (5-23 Oct, 0 posts yet); no newer round. | MiniBench round starts 5 Oct |
| 5 Oct 2026 | MiniBench round 33129 burst: 21 of 22 questions forecast by 07:46 UTC (last one still open), 0 missed. 02:53-06:12 UTC the day's free Flash quota was used up, so MiniBench questions got 1 slot each (11 questions, 1 forecast: 5 paid Flash, 6 free Flash); recovered at the 07:00 UTC quota reset. Architect: the "at least 3 slots" fix is NOT approved (with no credits, one paid forecast on every MiniBench question is the better use of the $0.50/day cap); behaviour kept. Metaculus replied: no credits this season (prizes still open); credits lineup stays OFF all season, no code cleanup. | Daily report 6 Oct 00:10 UTC with the MiniBench section |
| 7 Oct 2026 | Failed-call details (Tier B, no behaviour change): failed calls record the HTTP status code and the provider's error type (short labels, no message text) in the spend ledger and the private question log. Trigger: 6 Oct, 22 paid calls refused 14:13-15:23 UTC (charged $0; must have been 402 or 403 per LiteLLM's mapping); 45941 submitted on its 4th run. 6 Oct report: 11 questions, 0 missed, $0.29; key $7.05 left = ledger. | Next live run; daily report counts failures by status |
| 7 Oct 2026 (midday) | Health "no successful run for 11.6 h" (6 Oct) and "190.5 h" (7 Oct) were false alarms: GitHub's status=success run list answered with old runs while live runs succeeded every 10 min. Fix (Tier A, health only): the check also reads the plain list of the last 30 runs and uses the newest success from either. | Rerun health after merge |
| 7 Oct 2026 (12:40 UTC) | End of Claude Code session 2: CC_HANDOVER.md rewritten (state at #133, daily routine and watchers, helper scripts in ~/code/fall26-tools, private notes in fall26-data notes/, lessons, open items incl. the unreceived "Option B"). No open PRs. Next: 7 Oct daily report after 00:10 UTC 8 Oct. | New session: read CC_HANDOVER.md, restart watchers, run the daily report |
| 8–14 Oct 2026 | Daily reports 7–13 Oct: 0 missed every day (audit 38549769628: seasonal 36/36, MiniBench 60/60 forecast); paid Flash $0.00–$0.24/day, no failed paid calls; key usage = ledger (14 Oct: $1.86 of $8). 7 Oct 16:59: four data-repo saves failed (HTTPError) in one run, so 45948's question log is lost (forecast submitted; spend ledger complete). Slow Flash: 45955 (10 Oct, 456 s, answered), 45966 (14 Oct, cut at 540 s; 4 forecasts submitted). **AskNews answers 402 on every call since 12 Oct 09:03 UTC** (free news used instead; MiniBench 45950 had 0 articles, Wikipedia only); health warns daily. CC_HANDOVER: the spend ledger keeps 7 days, so compare key usage with `key_day_start[today]` + `days[today]`. | Architect: AskNews 402 (account usage check) |
| 14–21 Oct 2026 | Daily reports 14–19 Oct: 0 missed every day (audit 39464901784; 19 Oct MiniBench burst 36/36); paid Flash $0.01–$0.35/day; key $2.70 of $8 used (20 Oct) = ledger, never above it day by day. 15 Oct: 46095's 2 paid calls broke mid-reply (HTTP 200, ClientPayloadError). Slow Flash 46173 (20 Oct, 527 s, answered). AskNews still 402. Replay lab 14–15 min, timed out 20 Oct (shares the live queue; 17 Oct a waiting live run cancelled): fix suggested, not built. CC_HANDOVER updated for a new session. | New session: read CC_HANDOVER.md; architect: AskNews, Replay lab |
| 21 Oct 2026 | PR L (Tier A, Replay lab only): the lab ends by minute 8 (time check before every call; Nemotron timeout 120 s) and runs in its own queue, so it never delays or cancels a live run; hence no Gemini in the lab. Cause of the 14-15 min runs: it downloaded every question log (394 files) before forecasting, so the 6-min budget was gone and 49 of 56 Nemotron tries were cut. Now it loads only the latest submitted log of resolved questions still missing E4. | Next night's lab run time (~04:03 UTC) |
| 21 Oct 2026 | PR L merged (#137); branch lab runs ended in 5 min 49 s (job), next live run green. PR A (Tier B): question-log and shadow saves that fail are retried at the end of the run (3 tries, 1 min apart); the health annotation only if still failing (after 7 Oct, 45948's log lost). No Actions artifacts. | Next live run |
| 21 Oct 2026 | PR A merged (#138); next live run green on it. PR 1 (Tier A, notes): spend rules for the architect's frontier plan: Claude via ANTHROPIC_API_KEY (Console credits, no card) within the PR 2 caps; OpenRouter paid GPT-5.6 Sol (seasonal only) + Gemini 3.6 Flash; OpenRouter daily stop rule $2.00; spend check = key usage at the start of the day + today's spend. Option B and the 45875 options cancelled. | PR 2 (built OFF) |
| 21 Oct 2026 | PR 1 merged (#139, notes). Tournament info `standing` option (#141, Tier A, read-only): our bot's username, and its rank, score and 95% range on the seasonal and MiniBench leaderboards. | Architect report |
| 21 Oct 2026 | Numeric blend shadow (Tier B, never submitted): `window-blend` = 50/50 pointwise blend of the live CDF and the window-baseline CDF on the question grid, numeric and discrete, only where a window baseline exists; platform checks reused; 0 model calls; failures only logged. Scored by the Scoreboard as its own shadow row. Unit tests incl. a local replay run (0 calls) that saves it on numeric and discrete. | Replay Test Bot on all 4 types, then merge |
| 21 Oct 2026 | Calibration report (Tier A, read-only, manual): Scoreboard workflow input `calibration: true` runs `calibration.py` on all resolved questions (latest submitted log, Scoreboard log scores): binary Yes-rate vs mean forecast, stretch k 1.0/1.2/1.5/1.73/2.0 with leave-one-out, numeric/discrete 10-90% and 25-75% coverage, multiple choice, MiniBench Yes-rate by wording and threshold vs current value. Saved only to fall26-data `reports/`. | Architect: run it and read the report |
| 21 Oct 2026 | Scoreboard per model (D2, Tier A, scoring only): each model alone (forecast_model; agent, Claude, Flash groups), binary subset medians claude-only / flash-only / no-agent through the live final steps (adjust_binary) with mean diff vs live; every table split before / since `FRONTIER_SWITCH_ON` (None until known), calibration report too. Saved only to fall26-data, not on the job page. | Set FRONTIER_SWITCH_ON at switch-on |
| 21 Oct 2026 | PR 1 merged (#139, notes). PR 2 (Tier C, built OFF behind FRONTIER_ENABLED=False): frontier lineup (frontier.py): Claude via the official anthropic SDK + GPT-5.6 Sol + Flash; ClaudeBudget (cycle budget 170, caps $12/day, $1.50/$0.60 per question, step-downs, credit error); rehearsal (14 checks, 0 calls); Claude pre-flight; Test Bot options. Waits for the architect. | Rehearsal + pre-flight + real Test Bot after 00:00 UTC; architect reads the branch |
| 21 Oct 2026 | PR 2 second version (architect): seasonal Opus 5.5 x2 + Flash x2; MiniBench Opus 5.5 + Flash x2; at most 2 Flash with Claude on (no top-ups); backups Opus 5.5 -> Opus 5 -> Haiku 5.5; Fable/Sonnet removed; GPT behind FRONTIER_GPT_ENABLED (OFF); cycle 18 Oct - 17 Nov (reset 2026-11-18), budget 170. Rehearsal 18 checks (new J: every free Flash 503 -> 2 paid Flash). | Real Test Bot after 00:00 UTC; architect review |
| 21 Oct 2026 | PR 2 rebased onto main (#141-#145). Cap fix (architect): Claude day cap $15; MiniBench (or unknown tournament, fail closed) uses Claude only while the day's Claude spend incl. running reservations is under $9 (>= $6 left for seasonal). Unit test + rehearsal R: a 40-question MiniBench burst can't take a later seasonal question's Opus slots. | Real Test Bot after 00:00 UTC |
| 21 Oct 2026 | PR 2 merged (#140, Tier C, architect's pre-approved conditions all yes: Test Bots 39648732861 + 39651237196; Claude $0.308 for 5 questions, slowest call 19 s); next live run green (39652095114). Notes: CLAUDE.md spend rules (GPT off, $15 / $9 caps), NOTES What's live (frontier, agent, referee rows). | PR 3 switch-on after a green live run |
| 21 Oct 2026 | PR 3 (#150, Tier C, architect pre-approved after #140 + a green live run): FRONTIER_ENABLED = True. Live: seasonal Opus 5.5 x2 + Flash x2, MiniBench Opus 5.5 + Flash x2; Claude $15/day, MiniBench under $9. GPT-5.6 Sol no longer in the live lineup's allowed paid models while FRONTIER_GPT_ENABLED is off. | Report after each of the first 3 real questions |
| 21 Oct 2026 | PR 4 (Tier C, built OFF behind FRONTIER_AGENT_ENABLED=False; base frontier-lineup): agent forecaster = Opus 5.5 + Anthropic web_search / web_fetch (20260209), same prompt and answer format, the dossier as its start; full mode replaces one Opus slot (seasonal agent + Opus + Flash x2, MiniBench agent + Flash x2); caps 8/5 and 4/3, 7 min then the plain Opus chain with the wait's time left; question caps $2.00/$1.00 while it runs (worst case $1.28/$0.64); private log URLs, searches, fetches, seconds, cost. Test Bot lineup frontier-agent. Rehearsal K-Q (0 calls). | Architect review; real Test Bot (frontier-agent, 4 types + 1 MiniBench binary) after 00:00 UTC |
| 21 Oct 2026 | PR 4 Test Bot 39653809688: one agent call read 413k input tokens ($1.86, over its $1.28 reservation; agent switched off, caps held). Fix (architect): 3,000 tokens a page; seasonal 8 searches / 3 fetches, 450k input ceiling ($2.28), question cap $3.00; MiniBench 3 / 2, 150k ($0.87), cap $1.25; overrun -> agent off + alert issue once a day. | One seasonal + one MiniBench Test Bot |
| 21 Oct 2026 | Test Bot spend keys (architect, option A; Tier B): in test_questions mode the per-question key is "<post id>-test-<run id>", so each Test Bot starts its questions with no spend or attempts from earlier tests (the PR 4 retest had refused Claude on 46224 and MiniBench 43327). Day totals and the cycle budget still count every call; live keys unchanged. The spend ledger is never edited. |
| 21 Oct 2026 | PR 4 merged (#146, agent OFF; architect's pre-approved list all yes: Test Bots 39664210635 seasonal 4/4 agent, numeric 6 searches / 1 fetch / 111,791 input / $0.59 / 66 s; 39665680234 MiniBench 1 search; no overrun, no tool errors). Switch-on (FRONTIER_AGENT_ENABLED = True) as its own PR after the next green live run. |
| 21 Oct 2026 | D1 (Tier B, built OFF: REFEREE_ENABLED=False; base frontier-agent, merges after #146): referee shadow = Claude Opus 5.5 (effort high) through the Claude budget, one try, no backups; binary only, 2+ finished forecasts over 15 points apart; after submission, 240 s limit, not after minute 40; Claude off / credit error -> no call. Shadow `referee` = mean(referee, submitted) kept within the forecasts' range, private log only. | Switch-on PR (one line) after the architect says so |
| 21 Oct 2026 | D1 change (architect): the referee runs at the END of the run beside the shadow forecaster, after the question's log is saved (finished forecasts + submitted value queued at the save; the question's contextvars set again per call, so MiniBench keeps the $9 rule); none at or after minute 45, each call min(240 s, until minute 47); saved in `<log>_shadows.json`, never in the question log. Minute-40 rule removed. | Lead rebases onto frontier-agent; switch-on PR after the architect says so |
| 21 Oct 2026 | B (Tier C, architect pre-approved conditions): MiniBench in full mode with the agent = agent + plain Opus 5.5 + Flash x2 (was agent + Flash x2); MiniBench question cap while the agent runs $1.25 -> $1.60 (agent $0.87 + Opus $0.36 + fallback $0.36). $9 MiniBench day limit unchanged; low = one plain Opus, minimal = no Claude, as before. Rehearsal K / N2 / P updated. |
| 21 Oct 2026 | Claude health and daily numbers (Tier A, no forecast-path code): health red on a Claude credit error this cycle or an unreadable Claude ledger; warnings for live runs not in mode full (from the run logs), an agent overrun, over 20% of Claude calls failed (per HTTP status), no Claude forecast while questions were forecast. Health report and Scoreboard end with Claude $ per seasonal / MiniBench question, agent searches / fetches per call, agent calls over $1, ledger days total vs sum of calls. Test Bot keys left out. | Next health run (07:00 UK) |
| 21 Oct 2026 | B merged (#154, Tier C pre-approved: Test Bots 39672745574 MiniBench agent + Opus + Flash x2, 39673138294 seasonal; next live run green 39675439691). C (Tier C, built OFF: FRONTIER_SEASONAL_AGENTS = 1): with 2, seasonal = agent + agent2 + Flash x2 (agent2 4/2, 3,000-token pages, 200k input, $1.28), own Opus fallback each, seasonal cap $4.30, Claude day cap $20 (MiniBench $9); step-downs unchanged. Test Bot lineup frontier-agents2 (test only). Rehearsal S / S2 (both agents time out: both fallbacks inside the wait). |
| 21 Oct 2026 | C numbers (architect, 22:30 UK): agent2 input ceiling 200k -> 300k (reserve $1.64; output 20k), seasonal cap with 2 agents $4.30 -> $4.70 ($2.28 + $1.64 + $0.72 = $4.64); day cap $20. Pass condition from now: no dollar overrun (input tokens reported only). Test Bot 39676124236 (2 agents, 8/8 answered, $2.74; agent2 read 215k on the numeric). |
| 21 Oct 2026 | Paid-Flash gap (architect, Tier B): with Claude on (frontier Flash part), when free Flash quota can't fill the 2 Flash slots, the rest are planned straight to paid OpenRouter gemini-3.6-flash, same caps ($0.10 a question, $1.00 a UTC day, MiniBench only under $0.50, fail closed). Found in Test Bots 39673138294 / 39676124236 (no Flash once the free quota was used up). Rehearsal T / T2 / T3. |
| 21 Oct 2026 | OpenRouter key limit $8 -> $15 (Tony, with $10 added). Credit check 39681912561: limit 15, remaining $11.75, used $3.25 = spend ledger (key_day_start + today). CLAUDE.md, CC_HANDOVER (expected limit 15), NOTES updated. Caps unchanged ($1.00 paid Flash a day; $2.00/day stop rule). |
| 22 Oct 2026 | Referee switch-on (Tony's pre-approval): REFEREE_ENABLED = True, after the 2-agent switch-on's green live run (or at 09:00 UK if no real question by then). Shadow only: runs at the end of the run, after the question's log is saved; result in <log>_shadows.json; never submitted. |
| 22 Oct 2026 | Switch-on (Tony's pre-approval, after the agent's first clean real question): FRONTIER_SEASONAL_AGENTS = 2 (seasonal = agent + agent2 + Flash x2; cap $4.70; Claude day cap $20). Fix: one agent puts the day cap back to $15. |
| 22 Oct 2026 | Tournament info (Tier A, read-only): extra_tournaments (facts, prize pool, leaderboard size, post count by kind; for Market Pulse) and check_comment (yes/no only: our private comment exists and its Final Prediction = our submitted forecast, binary). |
| 22 Oct 2026 | Daily report (Tier A): Claude ledger $ per UTC day (last 7 days) + cycle total, to compare with the Anthropic Console; on Mondays our Fall / MiniBench rank, score, 95% range and change since last Monday (`standings.py`, stored in fall26-data `status/standings.json`; never red). |
| 22 Oct 2026 | Agent prompt (Tier C, architect 22 Oct, pre-approved on conditions): both agents get two research lines (prediction-market price from Polymarket / Kalshi / Manifold; base rate of similar events in similar windows). Gate: unit tests + one real Test Bot (frontier-agents2, 4 seasonal types): 4/4 forecast, no overrun, <= 7 min, no tool errors. Test Bot 39764308737: 4/4 submitted, 8/8 agent calls answered, no overrun, no tool errors, longest 74 s; $2.77. Merged. |
| 22 Oct 2026 | Referee record (Tier B): every binary question's private `<log>_shadows.json` now says what the referee did (`referee.reason`: ran / skipped: forecasts agree / fewer than 2 / time / Claude off/cap). When it runs and what it does unchanged; public log unchanged. |
| 22 Oct 2026 | OpenRouter key limit $15 -> $25 (Tony). Credit check 39776533155: limit 25, used $3.424051 = spend ledger (key_day_start $3.253085 + today $0.170966). GPT shadow switch-on condition (architect): key limit $25 confirmed (caps $0.25/question, $1.50/day). Credit check also asks /api/v1/credits (account balance; numbers only). |
| 22 Oct 2026 | Comment proof (Tier B, architect 22 Oct; comments are required for prizes): comment_post.CommentRecordingClient posts the private comment and records its HTTP status and id in the private question log ("comment"); a failed post never raises and leaves a comment-failed annotation (daily health warning). Test Bot runs read it back (by id, then post + author 309271) and log yes/no + statuses. |
| 22 Oct 2026 | Daily health (Tier A): OpenRouter ACCOUNT balance (GET /api/v1/credits with our key: readable, $10.65 on 22 Oct); under $4 a warning + an alert issue (title carries the date: once a UTC day). Note: the repo has Issues switched off, so alert issues can't open until they're switched on. |
| 22 Oct 2026 | Agent reservation (Tier C, architect pre-approved number change, after real question 46194 read 538k input): seasonal agent input 450k -> 600k (reserve $2.88); one-agent seasonal cap $3.00 -> $3.60; two-agent seasonal cap $4.70 -> $5.30. Agent2, MiniBench, day cap $20 and the overrun rule unchanged. Unit tests + rehearsal green. |
| 22 Oct 2026 | GPT shadow (Tier C, built OFF; architect approved the design): `gpt_shadow.py`, `bot_config.GPT_SHADOW_ENABLED = False`, Test Bot input `gpt_shadow` (`--gpt-shadow`). End-of-run shadow on every live question and type: OpenRouter `openai/gpt-6.1-sol` + native web search (3 asked: `max_tool_calls` 3 + note; OpenRouter has no hard cap for OpenAI native search) on the question's dossier; private `<log>_shadows.json` only, never submitted. Same spend ledger (own `gpt_shadow_days`); $0.25 reserved per call; caps $0.25/question, $1.50/UTC day, MiniBench only under $1.00, seasonal first, none under $2 key left. Scoreboard + frontier report count it apart. Switch-on waits for a free-lineup Test Bot and the architect's "merge" / "go" (and the $2.00 OpenRouter day stop rule). | Test Bot free + gpt_shadow just after 00:00 UTC; architect |
| 22 Oct 2026 | GPT shadow switch-on (architect pre-approval): GPT_SHADOW_ENABLED = True. Conditions met in Test Bot 39800096426: search worked (1-3 searches estimated, 0-4 cited domains, metaculus.com never cited), every call <= $0.25 (max $0.104), submitted forecasts identical on/off (unit test). #170 merged OFF first; live 39802584514 green. |
| 22 Oct 2026 | Budget pacing (Tier C, architect pre-approval): line = $170 x share of the cycle gone; over line + $10 -> paced-1 (MiniBench no agent), over + $20 -> paced-2 (also no seasonal agent2); back to full at or under + $10. Step-downs, day cap and question caps unchanged. Daily health: pacing line + average Claude $ by question type. Unit tests + rehearsal U1/U2 green. |
| 25 Oct 2026 | Agent 1 research floor (Tier C, architect pre-approval): agent 1 only (seasonal and MiniBench) gets "Before answering, make at least 3 searches: the latest news on the question, the resolution source named in the criteria, and a base rate for similar events." Agent2, the search caps (8/3) and pacing unchanged. |
| 28 Oct 2026 | GPT shadow OFF (architect; leaderboard: metac-agent-gpt-6-1-sol 11 vs metac-agent-claude-opus-5-5 49). `GPT_SHADOW_ENABLED = False`; the code, caps and Test Bot switch stay. Kimi K3 to be checked as a replacement shadow. |
| 28 Oct 2026 | Monday standings (Tier A, architect): + prize shown, scores at rank 1/10/50 and the last paid rank, resolved questions; an unavailable line says why. Fall and the current MiniBench round (33132). |
| 28 Oct 2026 | FRED spot vs futures (Tier C, architect pre-approval): WTI/Brent FRED spot series on a futures question -> stand-in warning "spot price, not the futures price the question asks about", no unit check, no "what the question asks about" label; series titles say "spot price, daily". From the numeric review (45912). |
| 28 Oct 2026 | Current-value check (Tier C, architect pre-approval): question-stated dated value vs the dossier CURRENT VALUE; over 20% apart -> one "Note:" dossier line, unit check uses the more recent (else neither). Gates: unit tests (wheat-style case) + ONE real Test Bot (4 seasonal types). |
| 28 Oct 2026 | Free Test Bot model -> nemotron-3-ultra-550b-a55b:free (Tier A, standing architect instruction "if the free 404 recurs"): the Super :free variant is gone from OpenRouter (Kimi Test Bot 40730415966: 404 on all 4). Test Bot only; live runs unchanged. |
| 28 Oct 2026 | Kimi shadow built OFF (Tier C, architect option (a)): `moonshotai/kimi-k3` pinned to `relace/fp4`, Exa search server tool (max_uses 3, metaculus.com excluded), the GPT shadow's caps and plumbing (`ShadowSpec`). Gate: one real Test Bot; pre-approved switch-on if search worked on >= 3 of 4, every call <= $0.25, submitted forecasts identical. |
| 28 Oct 2026 | Kimi shadow ON (architect pre-approval): Test Bot 40730415966 made 0 searches (note said "use the research first"); after the note asked for 2-3 searches, Test Bot 40732320965: search on 4/4 (domains 10/2/10/7, ~2 Exa searches each from the cost; usage has no server_tool_use count), $0.022-0.025 a call, metaculus never cited, submissions unchanged (unit test; the shadow runs after submission). `KIMI_SHADOW_ENABLED = True`. |
| 28 Oct 2026 | Paid shadows' answer reading (Tier B, architect pre-approval): Kimi's MC reply on 46278 couldn't be read directly (no answer). GPT/Kimi shadows now use the free Flash-Lite parser fallback like live forecasts (above the reserve only; the free shadow forecaster still never calls it), and each paid shadow's raw reply is saved in the private shadows file (`reply`). Gates: unit tests + replay Test Bot 4 types. |
| 28 Oct 2026 | Daily report: AskNews 402s counted again (Tier A, architect): per question from the last 24 h live-run logs (`AskNews failed (HTTP 402)`), other AskNews failures, questions with AskNews articles; a warning (never red) when any. AskNews itself unchanged (tried first). |
| 29 Oct 2026 | Scoreboard/calibration: `FRONTIER_SWITCH_ON` set to #150's merge (21 Oct 18:41:31 UTC) (Tier A); it had stayed None, so every forecast counted as "before". No Claude-made forecast had resolved yet (29 Oct), so no table changed. |
| 29 Oct 2026 | Resolution check (read-only, architect): raw /api/posts/ (Tournament info audit 40861732299): Fall 33121 3 resolved / 86 closed; MiniBench 33132 0 resolved / 60 closed. The Scoreboard scores 2 of the 3 Fall (45516 was forecast before question logs began, 28 Sep); it matches. Few resolutions because Metaculus hasn't reached them: Fall 5 past their scheduled resolution (4 a few days late), 83 later; MiniBench 33132 scheduled 29 Oct-7 Nov. |
| 29 Oct 2026 | Report schedule (Tier A, architect): `report_schedule.py` + a daily Scoreboard trigger: Scoreboard + calibration on Sat 7 Nov, Tue 10 Nov, and once at 15+ agent-era resolved (raw listing status, the Scoreboard's latest-submitted rule). |
| 30 Oct 2026 | Queue stall: live run 41029354779 sat "queued" with no runner 08:52-10:42 UTC (GitHub status all green); the 12 runs behind it were replaced. Tony cancelled it; the 10:42 run (41042681471) started and was green. Tournament info audit 41043470137: 0 questions closed without our forecast (Fall 94/94, MiniBench 60/60); 46285 (opened 09:00, closes 12:00) forecast at 10:43. Queue watchdog (Tier A, `queue_watchdog.py`): cancels never-started runs stuck over 10 min, own queue, alert issue once a day; health red if no live run STARTED in 45 min. |
| 31 Oct 2026 | Kimi shadow: one NotFoundError on `relace/fp4` (46287, 00:03 UTC, $0; OpenRouter briefly listed Relace as `relace/mxfp4`); 46288 (03:03) saved again on `relace/fp4`. Standing rule (architect, pre-approved): re-pin only after 24 hours of every call failing. |
| 1 Nov 2026 | Kimi no-search flag (Tier A, Scoreboard + daily report only; architect): 0 domains cited = no search (46283, 46291 so far); Scoreboard scores Kimi all / searched only / counts no-search; daily report "Kimi: N calls, M without search, K failed". No change to the shadow. |
| 2 Nov 2026 | False health warning "MiniBench has had no open questions for 3 days" (06:06 run, round 33135 open since 00:52) fixed (Tier A, architect): the library sends open_time_lt as a date, so a round opened today was left out; health no longer sets it (the statuses already skip unopened questions). |
| 2 Nov 2026 | Ranking diagnosis (architect): resolved review (#188, Tier A, private output): 13 scored Fall questions, sum -39.9 = leaderboard; all forecast 6-20 Oct, Flash only (pre-switch-on); Metaculus = our log on all 13 (no upside-down binary, MC order, bounds); 4 of the 5 worst: current value missing from the research. |
| 2 Nov 2026 | MiniBench burst days (#190, Tier C, architect pre-approved at $5): from $5 of the UTC day's Claude spend, MiniBench plain Opus + Flash (no agent); $9 as before; seasonal unchanged; only MiniBench's own running reservations count toward the $5. Rehearsal V (60 MiniBench questions, 2 per run): 60/60 keep Claude, $8.19 < $9; at $6 it was 58/60. |
| 3 Nov 2026 | Kimi shadow reservation $0.245 -> $0.06 per call (Tier B, architect pre-approved): 76 real calls max $0.036, mean $0.022; run 41659662863 skipped 1 MiniBench Kimi call on "day cap" while 4 seasonal calls held $0.245 each. Caps unchanged ($0.25/question, $1.50/day, MiniBench under $1.00); a call over $0.06 is charged in full, off for the run, alert. |
| 3 Nov 2026 | MiniBench limits (#192, Tier C, architect pre-approved, measured alternative): plain Opus while the whole Claude day is under $15.40 ($20 - $4.60 for two seasonal agents; $11.70 with one), was $9; agent until $5 of MiniBench's OWN spend (new ledger field minibench_days) or $10 of the whole day; paid Flash MiniBench $0.50 -> $1.00. Rehearsal W ($11 seasonal day + 40 MiniBench): 40/40 plain Opus, seasonal both agents; V 60/60. The first spec ($17, own $5 only) failed W: 27/40, one seasonal agent. |
| 8 Nov 2026 | Scoreboard job limit 30 -> 60 minutes (Tier A, architect, workflow only): the 7 Nov scheduled report (run 42377632066) was cancelled at 30 min, scoring alone took 25 min, so calibration + resolved review never ran; both re-run by hand on 8 Nov. |
| 8 Nov 2026 | Aggregation mode built OFF (Tier C, architect): `AGGREGATION_MODE = "all"` (live) / `"claude_first"` (2+ Claude Opus forecasts -> only those combined, same combine + checks; else all; Flash still runs and is scored). Pre-registered switch-on rule checked by the Scoreboard on each run (status/claude_first.json; daily health line, counts and yes/no only): 25+ agent-era resolved questions, claude_first > submitted by more than +0.10 per question (all types), binary not worse than -0.05. Today: 9 questions, not met. |
| 12 Nov 2026 | Claude step-downs in dollars (Tier C, architect, permanent, pre-approved): "low" under $12 of the cycle budget left, "minimal" under $5 (were 25% / 10%, which ignored the time left: low mode from 11 Nov with $41 left and 6 days to the reset). Pacing, the $20 day cap, the question caps and fail-closed on a credit error unchanged. Unit tests + rehearsal B/C updated. |
| 12 Nov 2026 | Plain Fable 5.2 (Tier C, architect, pre-approved on its gates): `claude-fable-5-2` ($8 / $40 per M, effort high, no tools; no thinking parameter, no tool_choice; a refusal = a failed slot, no retry, no backup) as an EXTRA Claude voice in full mode (`FRONTIER_FABLE_ENABLED`): seasonal = agent + agent2 + Fable + Flash x2, MiniBench = agent + plain Opus + Fable + Flash x2 (Fable only where plain Opus runs). Question caps + $0.72; $20 day cap, MiniBench limit and pacing unchanged. Counts as Claude for claude_first; per-model Scoreboard row by name. Test Bot `frontier_path=both`. Unit tests (14 new) + rehearsal Z/Z2/Z3. |
| 12 Nov 2026 | MiniBench day limit $15.40 -> $14.70 (Tier C, number only, architect pre-approved): one seasonal question's reservation now includes Fable 5.2 (agent $2.88 + agent2 $1.64 + Fable $0.72 = $5.24 -> $5.30), so a seasonal question always keeps room for both agents + Fable under the $20 day cap. Full mode only (low / minimal: no Fable, $15.40). One agent: $11.00. Tests + rehearsal Z. |
| 14 Nov 2026 | Credit-error safety (Tier C, architect pre-approved): a credit error no longer switches Claude off for the whole cycle. Claude is off for 1 hour, then ONE claude-haiku-5-5 test call (max_tokens 5, not charged, about $0.00001) per hour at the start of a run; it answers -> Claude back on. Forecasts never retried. Public log: "credit error" / "Claude back on" only. Ledger `credit_off` while off; health red while off, a warning after. Unit tests (new test_credit_recheck.py) + rehearsal D checks. |
| 14 Nov 2026 | Claude measurement on the expiring credit (architect, 14 Nov; lab only, never submits, Replay lab queue): `claude_measure.py`, Replay lab input `claude_measure`. Plain Fable 5.2 + plain Opus 5.5 (effort high, no tools) on every resolved question's frozen dossier with the bot's own prompt, newest first; scored next to submitted, Flash and claude_first (replays fill in where live had under 2 Claude forecasts). Lab cap $14; no call that would leave the cycle under $9 (live ledger read fresh, lab spend added); none after 16 Nov 00:00 UTC; a credit error stops it. Results private: fall26-data lab/claude_measure.json + .md. |
| 14 Nov 2026 | Claude measurement: exit at once after saving (Tier A). The first run (43635043683) saved its results and table at 20:11 UTC, then never exited (a library thread left running); it was cancelled. |
| 14 Nov 2026 | Aggregation mode `claude_first` ON (Tier C, architect pre-approved, ahead of the 25-question rule): live 13 agent-era questions +0.111/q, replay on 67 claude_first +0.069/q, Flash -0.052/q. One line in bot_config; tests + rehearsal (phase A pinned to "all"; new check: live default claude_first). Rule check stays as a monitor (worse than "all" by > 0.05/q at 25+ -> tell the architect). |
| 14 Nov 2026 | Replay lab Claude spend counts in pacing (Tier A, architect 14 Nov): the lab writes `status/claude_lab_spend.json` (days, cycles; lab only, never the live ledger, whose save would fail on a concurrent write); the live `ClaudeBudget.cycle_spent` adds its cycle spend, so step-downs and pacing see it; unreadable -> no Claude (fail closed); health shows the lab line, red if unreadable. Seeded with the 14 Nov measurement ($11.49). |
| 14 Nov 2026 | claude_first monitor vs "all" (Tier A, architect 14 Nov): the Scoreboard scores "all" (every live forecast combined) on each agent-era question, since submitted = claude_first now; `monitor` in status/claude_first.json; alert at 25+ questions when claude_first is worse than "all" by more than 0.05/q (health warns: tell the architect at once). Public line: counts and yes/no only. |
| 15 Nov 2026 | Claude budget $200 for the current cycle (was $170; architect pre-approved 15 Nov, number only): the Console shows ~$40 left in the old credit, which resets on the 16th; the bot had ~$10 left under $170 (low mode). Running out = credit error -> the 1-hour safety. #199 ($190, reset on the 16th) still waits for Tony's word. | Merge, next live run shows full |
| 16 Nov 2026 | Claude cycle (Tier C, architect 14-16 Nov; merged on the architect's word: new credit confirmed): cycles run 18th 00:00 UTC -> 18th (Tony's Console: old credit $39.58 left, expires 18 Nov 00:00 UTC; new $200 granted 15 Nov, expires 18 Dec 00:00 UTC; the 16th was only the grant date; auto-reload OFF). $200 per cycle. Last 48 hours of a cycle (Tony's rule: never leave Claude credit unused): no $12 / $5 step-down and no "used up" stop (approved), full until a credit error (1-hour safety); pacing, day cap and per-question caps unchanged. We are in it now (16 Nov 00:00 - 18 Nov 00:00). Tests (`test_final_hours.py`) + rehearsal C48 / C48u (rehearsal cycle now mid-month). | Next live run shows full |
| 16 Nov 2026 | OpenRouter key changed (Tier A, notes; architect 15 Nov): new key on Tony's other account ($10) in `OPENROUTER_API_KEY` since 15 Nov 23:31:40 UTC. Credit check 43781826156: key used $0.0242 = ledger 16 Nov start $0.00 + day $0.0242. Ledger note `key_changes` added to status/spend.json. Caps unchanged; notes: key limit $10. | Spend check from the new key |
| 16 Nov 2026 | MiniBench agent sub-limits lifted in the last 48 hours of a cycle (Tier C, architect pre-approved 16 Nov): no $5 MiniBench-own / $10 whole-day burst stop there (`_minibench_burst` returns False when `in_final_hours`); MiniBench keeps agent + Opus + Fable until the $14.70 MiniBench day limit; the $20 day cap, pacing and seasonal unchanged. Tests (burst-day file) + rehearsal W48 (60 MiniBench in the last 48 h: agent on 54 vs 19 without the rule; MiniBench stops at its day limit; seasonal still both agents). AskNews 402: no change (architect). | Next live run |
| 16 Nov 2026 | claude_first: one Claude forecast is submitted alone (Tier C, architect pre-approved 16 Nov; `CLAUDE_FIRST_MIN` 2 -> 1); Flash only with 0 Claude forecasts. Replay: plain Opus alone +0.110/q vs submitted, Flash -0.052/q. Tests + rehearsal (X MiniBench, B low mode: Opus alone). The Scoreboard's claude_first simulation uses the same rule. | Next live run |
| 16 Nov 2026 | Monday report vs the top-50 line (Tier A, architect 16 Nov): standings.py adds "vs the top-50 line": the #50 entry's score and prize, our rank / score / prize, our gap to it, and the gap's change since last Monday (`top50_gap`, `top50` in status/standings.json). | Next Monday 23 Nov |
| 16 Nov 2026 | Stretch monitor (Tier A, architect 16 Nov; monitor only, no live change): `stretch_monitor.py`, run by the Scoreboard: agent-era resolved binary, submitted p stretched k = 1.2 / 1.5 vs submitted, the logged stretch shadows, and leave-one-out best k (calibration.leave_one_out); saved to fall26-data status/stretch_monitor.json + the private report; the daily health check shows the count and warns "report due" at 30. | Report at 30 |
| 16 Nov 2026 | Nemotron-only hold (Tier C, architect pre-approved 16 Nov; numeric review suggestion 1): when only the Nemotron backup answered (any type) and the question closes after the next 00:30 UTC, nothing is submitted and a later run retries; inside the 45-min window every run still submits whatever we have (never miss). Exhaust-flash rehearsal counts the hold as expected. | Check the next live run |
| 16 Nov 2026 | Typical change dossier line (Tier C, architect pre-approved 16 Nov; numeric review suggestion 2): for a question matched to a data series (FRED / CoinGecko / Yahoo), one line after the official data line, "Typical change over <horizon>: 10-90% range of past moves = <low> to <high> (<n> past periods)", from the window baseline's method over the latest data date -> resolution; saved in the log (`official_data.typical_change`). | Check the next live run |
| 16 Nov 2026 | Queue watchdog force-cancel (Tier A, architect 16 Nov): the run queued 14:22 was found stuck at 14:34/14:40/14:50/15:00 but GitHub refused every plain cancel (HTTPError); now a refused cancel is followed by force-cancel, and the log shows the HTTP codes. | Next stuck run |
| 16 Nov 2026 | Handover (Tier A, architect 16 Nov): CC_HANDOVER.md rewritten for a fresh session (what's live, money, scheduled items incl. #212 Test Bot 00:04 UTC 17 Nov and the 18 Nov cycle switch, timers, quirks); NOTES "What's live" updated (spend rules, frontier lineup, claude_first, stretch monitor, Monday standings, watchdog force-cancel). | #212 at 00:04 UTC 17 Nov |
| 16 Nov 2026 | Queue watchdog 409 = warning while the queue moves (Tier A, architect 16 Nov evening): when GitHub refuses both the cancel and the force-cancel with HTTP 409 AND a live run created after the stuck one has started and finished AND a live run started in the last 30 min, the watchdog logs a WARNING (annotation) instead of going red; the once-a-day alert issue is kept. Red stays for any other code, no newer finished run, or no live start in 30 min. Ghost runs 17:22 and 18:52 UTC 16 Nov made it red every 10 min while every later live run was green. | Next stuck run |
| 16 Nov 2026 | Seasonal plain Opus (Tier C, architect pre-approved 16 Nov; `FRONTIER_SEASONAL_OPUS_ENABLED`): full mode, two agents: seasonal = agent + agent2 + Fable + plain Opus + Flash x2. Seasonal question cap + $0.36; seasonal room under the $20 day cap + $0.36 (MiniBench day limit $14.70 -> $14.40). Tests (`test_seasonal_opus.py`) + rehearsal Z4 + one real Test Bot (4 seasonal types). | Next live run |
| 17 Nov 2026 | #212 seasonal plain Opus merged (Tier C, architect pre-approved): branch rebased on main twice (16 Nov 16:20, 17 Nov 00:05; both PLAN rows kept; 1101 tests, rehearsal 79/79, CI green on 8cfa805). Real Test Bot 43985543782 (00:11 UTC, head 8cfa805, frontier-agents2, seasonal): 4/4 types got agent + agent2 + plain Opus + Fable (+ Flash x2), 24/24 answers read, 4/4 submitted, Claude $0.32-$1.17 per question (cap $6.38). Merged b16e177 00:22:41 UTC; first live run 43988417619 green, lineup "seasonal plain Opus on". | Watch Claude day spend (MiniBench limit $14.40) |
| 17 Nov 2026 | Final-hours day cap (Tier C, architect pre-approved 17 Nov on tests + rehearsal): in the last 48 hours of a cycle the Claude day cap = max($20, today's Claude spend + the cycle's dollars left) (`ClaudeBudget.final_hours_day_cap`, set once per run in `start_run`); MiniBench limit = that cap minus one seasonal reservation ($5.60). Outside the last 48 hours: $20 as before. Per-question caps, pacing, seasonal-first, credit-error safety unchanged. The lineup line adds "day cap $X (last 48 hours)" when raised. Tests: 5 new in test_final_hours.py ($8 + $17.59 -> $25.59 / $19.99; $3 left -> $20; not final -> $20; over budget -> $20; the refusal uses it). Rehearsal F48 (final-hours day, 80 MiniBench then one seasonal: MiniBench to $19.69 past $14.40, seasonal agent + agent2 + Fable + plain Opus); W48 check now uses its raised $30 cap. | Next live run; day spend at 23:50 UTC |
| 17 Nov 2026 | Kimi shadow OFF (architect, pre-approved 17 Nov): `KIMI_SHADOW_ENABLED = False`. Evidence: 47 resolved questions, Kimi -0.109/q vs claude_first (binary +0.020, numeric -0.320, discrete -0.077, MC -0.156), -0.071 vs submitted. Code, Test Bot switch and Scoreboard rows kept (past answers still scored). | Next live run: no Kimi call |
| 17 Nov 2026 | Paid Flash only when Claude can't help (Tier C, architect pre-approved 17 Nov): with a Claude forecast planned the frontier Flash slots are free only (no paid tail, no paid slots: `GeminiPool.paid_skip` while `FrontierPlanner.plan` builds them), unless the question closes within the 45-min window (c, `paid_window` set by main.py). (a) no Claude slot (Claude off, credit error, caps refused): paid as before. (b) every planned slot finished with nothing readable: main.py's quick forecast (after the Claude wait, inside the 12-min stage limit) may use paid Flash even with every free Flash at 0. Public plan line: "paid Flash: skipped (Claude planned)" / "allowed (no Claude)" / "allowed (45-min window)"; "paid Flash: allowed (Claude failed)" when (b) fires. Never-miss, Nemotron hold and paid caps unchanged. Tests: test_paid_flash_gate.py (8), test_paid_flash_gap.py updated; rehearsal J/T/T3 updated, new T4 (c) / T5 (b) / T6 (a): 86/86. Known, unchanged: with Claude unavailable AND every free Flash at 0 there is no Flash chain to carry paid Flash, so the Nemotron backup answers (as before). | Next live run; paid-Flash calls next 24 h (~0) |
| 17 Nov 2026 | Paid Flash rule (a) reaches paid Flash before Nemotron (Tier C, architect pre-approved 17 Nov 11:20 UK): no Claude slot (Claude off, credit error, caps refused) AND every free Flash at 0 -> main.py's quick forecast makes ONE paid Flash call (one pass when every free Flash is at 0; also for (b)) before the backup chain; refused by the paid caps -> Nemotron + the hold as before. Public line "paid Flash: allowed (no Claude), quick forecast". Tests: 2 new in test_paid_flash_gate.py (one paid call per question, no Nemotron; paid day used up -> Nemotron, hold as the rule says); rehearsal T7 / T8: 88/88. Closes the gap noted in the #224 row. | Next live run; 18 Nov 10:53 report |
| 20 Nov 2026 | Peer compare (Tier A, architect item 2, 20 Nov): `peer_compare.py` + Scoreboard input `peer_compare` (read-only): Fall leaderboard contributions per question for us, 2 bots above / below us and the reference bots (metac-claude-opus-5-5-high+asknews, metac-agent-claude-opus-5-5), mean by type and era (21 Oct 18:41 UTC), saved to fall26-data reviews/ only; public log counts and field names only. 3 tests. | Run it, report to the architect |
| 20 Nov 2026 | Research depth on seasonal (Tier C, architect pre-approved 20 Nov, scaled to the cycle projection): agent1 searches 8 -> 11, agent2 4 -> 6, fetch caps unchanged (3 / 2: not binding, and PDF fetches drove the 18 Nov agent2 overrun); input ceilings 600k -> 750k ($3.51) and 300k -> 600k ($2.86); question caps $3.60 -> $4.30 (one agent), $5.30 -> $7.10 (two); seasonal reservation $7.50 -> MiniBench day limit $12.50 (was $14.40). MiniBench unchanged. Projection: ~$1.81/seasonal q, cycle ~$186 at 3 q/day + a $22 MiniBench round. Side effect: $20 day cap now holds 2 (not 3) seasonal questions' worst case at once. Tests updated (33 number checks), rehearsal 88/88 (W starts at $10.20; S2: 3 of 4 hold both agents). | Real seasonal Test Bot, then merge |
| 21 Nov 2026 | Two-agent Claude day cap $20 -> $25 + explicit $12.50 MiniBench limit (Tier C, architect pre-approved 20 Nov 23:50 UK; caps only, no Test Bot): 3 seasonal questions' worst case fits at once (3 x $7.50); MiniBench can't use the extra $5; last 48 h: day cap max($25, spend + left), MiniBench max($12.50, spend + left - $7.50) (same effect as the 17 Nov rule). Pacing, $200 cycle, per-question caps unchanged. Tests: 3 new + number updates; rehearsal 90/90 (new C3: 3 seasonal at once with agents running -> all get agent + agent2 + Fable + plain Opus; C3x control with $20 -> not all; W: MiniBench burst stops at $12.50). Numeric: no change; re-check at ~10 Claude-era numeric + discrete resolved (count in the Monday report). | Next live run |
| 28 Nov 2026 | MiniBench quiet warning less noisy (Tier A, architect 28 Nov): health warns only if the round's end date has passed with no new round found ("MiniBench round N ended <date> and no new round was found"), or after 10+ days with no open MiniBench question (was 3 days; the second week of a round usually has none; round 33169: 59 questions, ends 4 Dec). End date read from the tournament (`minibench_round_end`, never raises; unknown -> 10-day rule only). Still yellow, never red. 6 new tests in test_minibench.py. | Monday 30 Nov health: standings vs live board (architect: rank 83, score 436 on 28 Nov) |
| 28 Nov 2026 | MiniBench warning quiet while the round runs (Tier A, architect 28 Nov, follow-up to #235): 10-day rule dropped (it fired at once: last question open 18 Nov). Health now warns only when the current round's end date passed more than 48 hours ago and no new round has been found (a running new round comes from current_minibench; a found-but-not-started one is `next_id` in status/minibench.json, `minibench_next_round`). Unreadable end date: ok line, no warning. Removed `minibench_recently_open` (one Metaculus search less per health run). Tests: running round, 16 quiet days -> no warning; end + 49 h, no new round -> warning; new round found (running or upcoming) -> no warning; + 47 h, unreadable date, readers never raise. | Monday 30 Nov: standings vs the architect's 28 Nov numbers |
| 4 Dec 2026 | Queue watchdog retries GitHub reads (Tier A, owner 4 Dec): from 00:10 UTC 4 of 6 watchdog runs went red with "could not run (HTTPError)" during a GitHub "Incident with Actions" (live forecast runs all green; the same reads by hand all returned 200). A read that gets a 5xx, 429 or no answer is now tried 3 times (waits 5 s, 15 s); if it still fails, the log names the HTTP code and the call (was the error type only). 4xx other than 429 is not retried. The 25 Nov ghost run 45649347950 (cancel and force-cancel both 409) is still there; the watchdog keeps it a warning while the queue moves. |
| 6 Dec 2026 | Fall diagnosis (Tier A, architect 6 Dec, read-only): `fall_diagnosis.py`, Scoreboard option "diagnosis". One row per resolved Fall question: era (21 Oct 18:41 UTC cut), resolved since 28 Nov or not, lineup used, Metaculus peer score, and the log score of the submitted forecast vs agent1, agent2, plain Opus, Fable and the claude_first median (live combine of the Claude forecasts). Totals by era, each member vs submitted (mean/q by type, wins), 10 biggest losses. Private: fall26-data reviews/diagnosis_*.md/.json; the job log shows counts and the path only. |
| 6 Dec 2026 | Big discrete CDF step floor + never-miss safety net (Tier B, architect approved 6 Dec): seasonal 46914 (discrete, 301 outcomes = 302 CDF points, open 10:00-13:00 UTC 4 Dec) was missed: every model answered, but forecasting_tools 0.3.1 checks a 5e-05 minimum CDF step while its own standardising only guarantees 0.01 / (points - 1) = 3.3e-05 at 302 points, so narrow forecasts' flat tails raised a ValidationError. Above 201 points the CDF now gets the smallest uniform mix that passes (a straight ramp between its first and last values, so bound values stay; 46914 narrow case: about 0.5%); 201 points or fewer unchanged. Safety net, every type: if building or validating a forecast raises, it is built again with 5%, then 20% uniform (binary toward 0.5, MC toward equal shares, numeric toward the uniform CDF) and submitted; public log "validation fallback" only, the share in the private log. claude_first keeps its own fallback first (Claude-only combine fails -> every forecast; the net is on the last combine). Replay Test Bot also forecasts a 301-outcome narrow discrete question (46914 shape, tests/fixtures, dry run, never submitted) and goes red if it needs the net. |
| 6 Dec 2026 | Health "Cycle total" shows the real cycle figure (Tier A, architect 6 Dec): it summed only the days still kept in status/claude_spend.json `days` ($68.94 on 6 Dec) while the cycle was $130.69. It now shows the ledger's cycle field + the Replay lab's cycle spend, the same figure pacing uses (split shown when the lab spent anything); the kept days' sum only when the cycle field is missing, labelled. The ledger = sum of calls check is unchanged. |
| 6 Dec 2026 | Numeric/discrete width study (Tier A, architect 6 Dec, pre-registered, read-only): `width_study.py`, Scoreboard option "width_study". Resolved Claude-era numeric + discrete (Fall + MiniBench) rebuilt from the logged member forecasts: A claude_first (median + 5% uniform), B all, C spread k 1.25/1.5/2.0, D uniform 10%/15%; leave-one-out log score; switch only if a candidate beats A by > 0.03/q AND improves >= 55% of questions. Private: fall26-data reviews/width_study_*. |
| 6 Dec 2026 | Monday numeric/discrete coverage + stretch decided (Tier A, architect 6 Dec): `numeric_coverage.py`; every Scoreboard run saves the 10-90% coverage of Claude-era resolved numeric + discrete questions (Fall + MiniBench, submitted forecast; target ~80%) to fall26-data status/numeric_coverage.json; the Monday health check shows one line under "Our standing (Mondays)" (counts and shares only, never red). Stretch monitor: reported 6 Dec, stretch stays OFF (final), so the daily "report due" warning becomes an ok line. |
| 13 Dec 2026 | Agents-only study (Tier A, architect 13 Dec, pre-registered, read-only): `agents_only_study.py`, Scoreboard option "agents_only". Part 1: Fall questions resolved since 6 Dec with submitted / agent1 / agent2 / Fable / plain Opus / claude_first / agents-only log scores, totals by era. Part 2: agents-only median (agent1 + agent2, live combine; Fable + Opus only when no agent answered) vs claude_first on every Claude-era resolved question (Fall + MiniBench). Rule: build only if > +0.03/q AND better on >= 52% (ties not better), n >= 60, on questions with an agent AND on all Claude-era questions. Private: fall26-data reviews/agents_only_*. |
| 13 Dec 2026 | Open-bound count (Tier A, architect 13 Dec, read-only): every Scoreboard run also saves to fall26-data status/numeric_coverage.json `open_bound`: Claude-era resolved numeric/discrete questions with an open bound, and the ones that resolved past it with our submitted mass beyond it and the log score. Private; the Monday health line is unchanged. |
| 18 Dec 2026 | Spring 2027 day-1 readiness (Tier B, architect 18 Dec): one seasonal setting, `bot_config.SEASONAL_TOURNAMENT` (+ `PREVIOUS_SEASONAL_TOURNAMENT`, on until its last question closes; `seasonal_tournaments()`), used by the live run, the health open/missed checks, the Monday standings and Tournament info. Today unchanged: Fall only. Daily Spring watch in the health check (`spring_watch.py`: Metaculus tournament list, API by slug, FutureEval news page, a newer forecasting-tools release on PyPI): found -> a warning + one GitHub issue; it never switches the bot. 6 Jan: health reminds Tony of the Fall post-season survey. Budget: #274 closed; $200 paced to 18 Jan stays. |
| 19 Dec 2026 | Open-bound tail floor study (Tier A, architect 19 Dec, pre-registered, read-only): `tail_floor_study.py`, Scoreboard option "tail_floor". Claude-era resolved numeric/discrete with an open bound: the submitted CDF with a 1% / 2% / 3% minimum beyond each open bound (taken from the inside proportionally) vs current, by leave-one-out log score. Rule (mean only): build the best floor if the LOO gain > +0.02/q, else no change. Private: fall26-data reviews/tail_floor_*. |
| 19 Dec 2026 | Open-bound tail floor 2% (Tier C, architect 19 Dec, pre-registered + PRE-APPROVED on tests + rehearsal + replay Test Bot): the tail floor study (Scoreboard 50474933702, n=124) gave 2% best on all (-3.874 vs current -3.911) and a LOO gain of +0.0204/q (rule > +0.02). `distributions.open_tail_floor` in `combine_numeric`: at least 2% beyond each open bound, taken from the inside proportionally, before the step floor. Every numeric/discrete forecast (claude_first too). |
| 22 Dec 2026 | Watchdog noise (Tier A, architect 22 Dec): `queue_watchdog.py` leaves a never-started live run created more than 7 days ago alone: one log line, no cancel attempt, no issue, no warning, never red (the two November ghost runs GitHub won't cancel opened an issue every night). Newer stuck runs: unchanged. Tail floor #289: KEEP (architect). |
| 25 Dec 2026 | Spring 2027 switch (Tier B, architect 25 Dec: GO): Spring found 23 Dec by the daily watch (spring-futureeval-2027, id 33232, $50k, starts 25 Jan 2027; one practice question open). `bot_config.SEASONAL_TOURNAMENT` = Spring, `PREVIOUS_SEASONAL_TOURNAMENT` = Fall (stays on until its last question closes). MiniBench unchanged. Budget unchanged ($200 cycle to 18 Jan). |
| 25 Dec 2026 | Spring credit applications watch (Tier A, architect 25 Dec): `credit_form_watch.py` + health check "credit form": reads the FutureEval Participation and Credits Form daily; "credit requests are closed" there = ok; the form without it = a warning + ONE issue "Spring 2027 credit applications open" (tell the architect and Tony that day); not readable = a warning, no issue. Never red. |
