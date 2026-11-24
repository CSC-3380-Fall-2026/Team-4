"""Name academic terms and compare the different labels the app stores for them.

Terms show up as "Fall 2026" (schedules made in the app) and as
"2026 Fall Semester" (Workday imports); term_key reads both.
"""

import re
from datetime import date, datetime
from zoneinfo import ZoneInfo

ZONE: ZoneInfo = ZoneInfo("America/Chicago")
# A month before the first number belongs to the season named next to it.
TERMS: tuple[tuple[int, str], ...] = ((6, "Spring"), (8, "Summer"), (13, "Fall"))
SEASONS: tuple[str, ...] = ("Spring", "Summer", "Fall")
SEASON_PATTERN: re.Pattern[str] = re.compile(r"\b(spring|summer|fall)\b", re.I)
YEAR_PATTERN: re.Pattern[str] = re.compile(r"\b(20\d\d)\b")

TermKey = tuple[int, int]


def campus_today() -> date:
    """Return today's date in Baton Rouge, whatever the server clock's zone.

    Returns:
        The current date in America/Chicago.
    """
    return datetime.now(ZONE).date()


def current_semester(today: date | None = None) -> str:
    """Name the academic term that contains a date.

    Args:
        today: Date to name, or None for today in Baton Rouge.

    Returns:
        A label such as "Fall 2026".
    """
    day = today or campus_today()
    term = next(name for end, name in TERMS if day.month < end)
    return f"{term} {day.year}"


def term_key(label: str | None) -> TermKey | None:
    """Turn a term label into a sortable (year, season) pair.

    Args:
        label: Text such as "Fall 2026" or "2026 Spring Semester".

    Returns:
        (year, 0 for spring, 1 for summer, 2 for fall), or None when the
        label names no season and year.
    """
    season = SEASON_PATTERN.search(label or "")
    year = YEAR_PATTERN.search(label or "")
    if not season or not year:
        return None
    return int(year.group(1)), SEASONS.index(season.group(1).capitalize())


def short_term(label: str) -> str:
    """Abbreviate a term label for a narrow chart axis.

    Args:
        label: Text such as "2025 Fall Semester".

    Returns:
        "FA 25" style text, or the label itself when it names no term.
    """
    key = term_key(label)
    if key is None:
        return label
    year, season = key
    return f"{SEASONS[season][:2].upper()} {year % 100:02d}"


def term_label(label: str) -> str:
    """Write any term label the way the app shows it.

    Args:
        label: Text such as "2026 Spring Semester".

    Returns:
        "Spring 2026" style text, or the label itself when it names no term.
    """
    key = term_key(label)
    if key is None:
        return label
    year, season = key
    return f"{SEASONS[season]} {year}"
