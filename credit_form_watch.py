"""
Spring 2027 credit applications watch (architect, 25 Dec). Once a day the health
check reads the FutureEval Participation and Credits Form (a public Google Form).
On 25 Dec it says "UPDATE: Credit requests are now closed for the Fall season. We
plan to reopen applications a few weeks before the next season starts."

- that sentence there            -> closed (ok line);
- the form there, sentence gone  -> open: a health warning + ONE GitHub issue
  (emails Tony). Tell the architect and Tony that day; Tony applies himself;
- anything else (not readable, or not the form) -> unknown: a warning, no issue.

Read-only; never logs anything but the state.
"""
from __future__ import annotations

import html
import re
from typing import Callable

import requests

FORM_URL = "https://forms.gle/aQdYMq9Pisrf1v7d8"
FORM_TITLE = "futureeval participation and credits form"
CLOSED = re.compile(r"credit requests are (now )?closed", re.IGNORECASE)
TIMEOUT = 60

CLOSED_STATE, OPEN_STATE, UNKNOWN_STATE = "closed", "open", "unknown"


def form_text(page: str) -> str:
    """The page's visible text: scripts and styles dropped, tags removed, spaces folded."""
    page = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", page)
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", page))).strip()


def form_state(page: str) -> str:
    text = form_text(page)
    if FORM_TITLE not in text.lower():
        return UNKNOWN_STATE
    if CLOSED.search(text):
        return CLOSED_STATE
    return OPEN_STATE if re.search(r"llm credits", text, re.IGNORECASE) else UNKNOWN_STATE


def fetch_form(url: str = FORM_URL) -> str:
    response = requests.get(url, timeout=TIMEOUT, headers={"User-Agent": "Mozilla/5.0 (fall26-bot health check)"})
    response.raise_for_status()
    return response.text


def check(fetch: Callable[[], str] = fetch_form) -> tuple[str, str]:
    """(state, why) and never raises."""
    try:
        page = fetch()
    except Exception as e:
        return UNKNOWN_STATE, f"form not readable ({type(e).__name__})"
    state = form_state(page)
    why = {CLOSED_STATE: "the form still says credit requests are closed",
           OPEN_STATE: "the form no longer says credit requests are closed",
           UNKNOWN_STATE: "the page read is not the participation form as expected"}[state]
    return state, why
