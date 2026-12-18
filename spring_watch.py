"""
Spring 2027 watch (architect, 18 Dec): once a day the health check looks for the
Spring 2027 FutureEval tournament in free public places:
- the Metaculus tournament list (/api/projects/tournaments/): a FutureEval/AIB
  tournament named or slugged "spring" + "2027";
- the API by slug (bot_config.SPRING_2027_SLUGS);
- the FutureEval news page (metaculus.com/futureeval/news/): "Spring 2027";
- the forecasting-tools release on PyPI: a release newer than
  bot_config.FORECASTING_TOOLS_SEEN whose code has a SPRING_2027 constant.
It only finds and tells (a health warning + a GitHub issue, which emails Tony);
it never switches the bot. Switching: bot_config.SEASONAL_TOURNAMENT.
"""
from __future__ import annotations

import io
import re
import zipfile
from dataclasses import dataclass, field
from typing import Any, Callable

import requests

import bot_config

API = "https://www.metaculus.com/api"
NEWS_URL = "https://www.metaculus.com/futureeval/news/"
PYPI_URL = "https://pypi.org/pypi/forecasting-tools/json"
SPRING_TEXT = re.compile(r"spring[\s_-]*2027", re.IGNORECASE)
SPRING_CONSTANT = re.compile(r"\b(\w*SPRING_2027\w*)\s*=\s*([^\n#]+)")
TIMEOUT = 60

Fetch = Callable[[str], Any]


@dataclass
class Watch:
    found: list[str] = field(default_factory=list)  # what was found, one line each
    unreadable: list[str] = field(default_factory=list)  # sources that couldn't be read


def _get(url: str) -> requests.Response | None:
    try:
        response = requests.get(url, timeout=TIMEOUT, headers={"User-Agent": "fall26-bot health check"})
    except Exception:
        return None
    return response


def fetch_json(url: str) -> Any:
    """JSON, None on 404, raises on anything else unreadable."""
    response = _get(url)
    if response is None:
        raise RuntimeError("no answer")
    if response.status_code == 404:
        return None
    response.raise_for_status()
    return response.json()


def fetch_text(url: str) -> str:
    response = _get(url)
    if response is None:
        raise RuntimeError("no answer")
    response.raise_for_status()
    return response.text


def fetch_bytes(url: str) -> bytes:
    response = _get(url)
    if response is None:
        raise RuntimeError("no answer")
    response.raise_for_status()
    return response.content


def is_spring_2027(tournament: dict) -> bool:
    words = f"{tournament.get('slug') or ''} {tournament.get('name') or ''}".lower()
    return ("futureeval" in words or "aib" in words) and "spring" in words and "2027" in words


def describe(tournament: dict) -> str:
    return (f"'{tournament.get('name')}' (slug {tournament.get('slug')}, id {tournament.get('id')}, "
            f"starts {tournament.get('start_date')})")


def from_list(tournaments: Any) -> list[str]:
    rows = tournaments if isinstance(tournaments, list) else (tournaments or {}).get("results", [])
    return [f"tournament list: {describe(t)}" for t in rows if isinstance(t, dict) and is_spring_2027(t)]


def from_slugs(fetch: Fetch, slugs: tuple[str, ...]) -> list[str]:
    found = []
    for slug in slugs:
        tournament = fetch(f"{API}/projects/tournaments/{slug}/")
        if isinstance(tournament, dict) and tournament.get("id"):
            found.append(f"API by slug: {describe(tournament)}")
    return found


def from_news(html: str) -> list[str]:
    return ["FutureEval news page mentions Spring 2027"] if SPRING_TEXT.search(html) else []


def _version(text: str) -> tuple[int, ...]:
    return tuple(int(part) for part in re.findall(r"\d+", text)[:3])


def from_pypi(info: dict, fetch_file: Callable[[str], bytes], seen: str) -> list[str]:
    """A forecasting-tools release newer than `seen` with a SPRING_2027 constant."""
    latest = str((info.get("info") or {}).get("version") or "")
    if not latest or _version(latest) <= _version(seen):
        return []
    files = (info.get("releases") or {}).get(latest) or info.get("urls") or []
    wheel = next((f["url"] for f in files if str(f.get("filename", "")).endswith(".whl")), None)
    if wheel is None:
        return []
    with zipfile.ZipFile(io.BytesIO(fetch_file(wheel))) as archive:
        for name in archive.namelist():
            if name.endswith(".py"):
                match = SPRING_CONSTANT.search(archive.read(name).decode("utf-8", "replace"))
                if match:
                    return [f"forecasting-tools {latest}: {match.group(1)} = {match.group(2).strip()}"]
    return []


def watch(fetch: Fetch = fetch_json, text: Callable[[str], str] = fetch_text,
          file: Callable[[str], bytes] = fetch_bytes) -> Watch:
    """Every source on its own: one that can't be read is listed, never raised."""
    result = Watch()
    sources: list[tuple[str, Callable[[], list[str]]]] = [
        ("tournament list", lambda: from_list(fetch(f"{API}/projects/tournaments/"))),
        ("API by slug", lambda: from_slugs(fetch, bot_config.SPRING_2027_SLUGS)),
        ("news page", lambda: from_news(text(NEWS_URL))),
        ("PyPI", lambda: from_pypi(fetch(PYPI_URL) or {}, file, bot_config.FORECASTING_TOOLS_SEEN)),
    ]
    for name, look in sources:
        try:
            result.found += look()
        except Exception as e:
            result.unreadable.append(f"{name} ({type(e).__name__})")
    return result


def switched() -> bool:
    """The seasonal target is no longer Fall: the watch has done its job."""
    return bot_config.SEASONAL_TOURNAMENT != bot_config.FALL_2026_SLUG
