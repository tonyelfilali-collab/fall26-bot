"""The last Claude cycle (architect, 13 Dec): from 18 Dec its own budget (the confirmed
grant) and a pacing line that ends at the season end, 7 Jan 00:00 UTC (end of 6 Jan);
the last-48-hours rule on 5-6 Jan. Day cap, per-question caps and step-downs unchanged."""
from __future__ import annotations

from datetime import date, datetime, timezone

import pytest

import bot_config
import claude_health
import frontier
from frontier import ClaudeBudget
from gemini_budget import MemoryStore
from spend import utc_day

RESET = date(2026, 11, 18)  # the live reset date
LAST = bot_config.CLAUDE_LAST_CYCLE_BUDGET


def _budget(today: date, spent: float = 0.0, day: float = 0.0) -> ClaudeBudget:
    claude = ClaudeBudget(MemoryStore({"days": {}}), bot_config.CLAUDE_BUDGET_PER_CYCLE, RESET, today=today)
    claude.cycles[claude.cycle.isoformat()] = spent
    if day:
        claude.days[utc_day()] = day  # the ledger's day key is the real UTC day
    return claude


def _at(year: int, month: int, day: int, hour: int = 0, minute: int = 0) -> datetime:
    return datetime(year, month, day, hour, minute, tzinfo=timezone.utc)


def test_settings():
    assert bot_config.CLAUDE_CYCLE_RESET_DATE == "2026-11-18"
    assert bot_config.CLAUDE_LAST_CYCLE_START == "2026-12-18"
    assert bot_config.CLAUDE_LAST_CYCLE_END == "2027-01-07"
    assert LAST == 100.0  # architect, 13 Dec: the confirmed grant


def test_cycle_end_and_budget():
    assert frontier.cycle_end(date(2026, 12, 18), RESET) == date(2027, 1, 7)
    assert frontier.cycle_end(date(2026, 11, 18), RESET) == date(2026, 12, 18)  # this cycle: unchanged
    assert frontier.cycle_budget(date(2026, 12, 18), 200.0) == LAST
    assert frontier.cycle_budget(date(2026, 11, 18), 200.0) == 200.0
    assert frontier.cycle_budget(None, 200.0) == 200.0


def test_budget_switches_on_18_dec():
    assert _budget(date(2026, 12, 17)).budget == 200.0
    assert _budget(date(2026, 12, 18)).budget == LAST
    assert _budget(date(2027, 1, 6)).budget == LAST
    claude = _budget(date(2026, 12, 20), spent=30.0)
    assert claude.dollars_left() == pytest.approx(LAST - 30.0)
    assert claude.daily_cap == frontier.CLAUDE_DAILY_CAP  # the day cap is not touched by the budget


@pytest.mark.parametrize("now, share", [(_at(2026, 12, 18), 0.0), (_at(2026, 12, 28), 0.5),
                                        (_at(2027, 1, 2), 0.75), (_at(2027, 1, 7), 1.0), (_at(2027, 1, 12), 1.0)])
def test_pacing_line_runs_to_the_season_end(now, share):
    claude = _budget(now.date(), spent=0.0)
    mode, spent, line, gap = claude.pacing(now=now)
    assert line == pytest.approx(LAST * share)  # 20 days: $5 a day for $100


def test_pacing_steps_unchanged():
    # 28 Dec: line $50; $61 spent = +$11 over -> paced-1; $71 -> paced-2.
    now = _at(2026, 12, 28)
    assert _budget(now.date(), spent=59.0).pacing(now=now)[0] == frontier.PACE_FULL
    assert _budget(now.date(), spent=61.0).pacing(now=now)[0] == frontier.PACED_1
    assert _budget(now.date(), spent=71.0).pacing(now=now)[0] == frontier.PACED_2


@pytest.mark.parametrize("now, final", [(_at(2027, 1, 4, 23, 59), False), (_at(2027, 1, 5), True),
                                        (_at(2027, 1, 6, 23, 59), True), (_at(2027, 1, 7, 0, 1), False),
                                        (_at(2027, 1, 16), False), (_at(2026, 12, 20), False)])
def test_last_48_hours_are_5_and_6_jan(now, final):
    assert _budget(now.date()).in_final_hours(now) is final


def test_final_hours_day_cap_uses_the_last_cycle_budget():
    claude = _budget(date(2027, 1, 5), spent=LAST - 30.0, day=3.0)
    now = _at(2027, 1, 5, 12)
    assert claude.final_hours_day_cap(25.0, now) == pytest.approx(33.0)  # max($25, $3 + $30 left)
    assert frontier.claude_mode(claude, now=now)[0] == "full"


def test_step_downs_before_the_last_48_hours():
    now = _at(2027, 1, 3, 12)
    assert frontier.claude_mode(_budget(now.date(), spent=LAST - 10.0), now=now)[0] == "low"  # under $12 left
    assert frontier.claude_mode(_budget(now.date(), spent=LAST - 3.0), now=now)[0] == "minimal"  # under $5 left


def test_health_cycle_total_and_pacing_use_the_last_cycle():
    ledger = {"days": {"2026-12-28": 4.0}, "cycles": {"2026-12-18": 52.0}}
    lines = claude_health.claude_days_lines(
        ledger, date(2026, 12, 28), date(2026, 12, 18), frontier.cycle_budget(date(2026, 12, 18), 200.0),
        reset=RESET, now=_at(2026, 12, 28))
    assert any(l.startswith("Cycle total (since 2026-12-18): $52.0000 of $100.00") for l in lines)
    assert "Pacing: full; cycle spent $52.00; line $50.00; gap $+2.00" in lines
