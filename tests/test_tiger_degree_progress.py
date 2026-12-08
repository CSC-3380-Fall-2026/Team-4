"""Credit hours satisfying the degree, read from "My Academic Progress".

The grids copy the shape Workday returns; the programs and numbers are invented.
"""

from datetime import date

import pytest
from bs4 import BeautifulSoup

from fake_supabase import FakeDatabase
from models.tiger_session import Session
from models.tiger_workday import DegreeProgress, ProgramProgress
from routers import tiger_workday, tiger_workday_browser
from routers.tiger_workday_parsing import degree_progress, parse_workday
from models.tiger_workday import WorkdayTable
from test_tiger_storage import browser

TOTALS = ["Credit Hours Defined", "Credit Hours in Progress", "Credit Hours Satisfying", "Remaining", "Status"]


def totals(defined: str, in_progress: str, satisfying: str) -> dict[str, str]:
    """Build one totals row as Workday shows it.

    Args:
        defined: Credit Hours Defined.
        in_progress: Credit Hours in Progress.
        satisfying: Credit Hours Satisfying.

    Returns:
        The row.
    """
    left = int(defined) - int(satisfying)
    return dict(zip(TOTALS, [defined, in_progress, satisfying, f"Minimum {left} Credit Hour(s)", "Not Satisfied"]))


PROGRESS: list[dict] = [
    {"semester": None, "title": "Overall Academic Progress", "rows": [{"": "", **totals("120", "38", "67")}]},
    {"semester": "Example Studies - BS Requirements", "title": "Program Required Credit Hours", "rows": [totals("120", "34", "67")]},
    {"semester": "Example Studies - BS Requirements", "title": "", "rows": [
        {"Requirement": "Core", "Status": "Satisfied", "Registrations Used": "CSC 1350 - Computer Science I",
         "Academic Period": "Fall Semester 2024 (08/24/2024-12/14/2024)", "Credit Hours": "4", "Grade": "A"},
    ]},
    {"semester": "Sample Minor Requirements", "title": "Program Required Credit Hours", "rows": [totals("18", "4", "3")]},
]


def test_reads_overall_and_programs() -> None:
    """The overall total and each program's are read; course rows are not totals."""
    found = degree_progress([WorkdayTable.model_validate(table) for table in PROGRESS])
    assert found.overall == ProgramProgress(required=120, in_progress=38, satisfying=67, status="Not Satisfied")
    assert [(p.name, p.satisfying, p.required) for p in found.programs] == [
        ("Example Studies - BS", 67, 120),
        ("Sample Minor", 3, 18),
    ]


def test_no_totals_means_none() -> None:
    """A progress page without totals (or a changed page) yields nothing to save."""
    assert degree_progress([]) is None
    assert parse_workday({"courses": [], "record": [], "progress": PROGRESS[2:3]}, date(2026, 1, 1)).progress is None


def test_sync_saves_progress_with_the_sync_time() -> None:
    """The totals go into the same metadata write as the sync time; None keeps the old ones."""
    found = degree_progress([WorkdayTable.model_validate(table) for table in PROGRESS])
    written = tiger_workday.metadata("2026-11-24T00:00:00+00:00", found)
    assert written[tiger_workday_browser.PROGRESS_KEY]["overall"]["satisfying"] == 67
    assert tiger_workday_browser.PROGRESS_KEY not in tiger_workday.metadata("stamp", None)


@pytest.mark.parametrize("stored", [None, "67", {"overall": {"required": -1}}])
def test_bad_saved_progress_is_ignored(stored: object) -> None:
    """Missing or malformed metadata never breaks a page."""
    session = Session("alice", "alice@lsu.edu", "token-alice", None, {tiger_workday_browser.PROGRESS_KEY: stored})
    assert tiger_workday_browser.saved_progress(session) is None


def synced(monkeypatch: pytest.MonkeyPatch) -> None:
    """Make every session look like it synced the totals above.

    Args:
        monkeypatch: Replaces the metadata reader.
    """
    found = degree_progress([WorkdayTable.model_validate(table) for table in PROGRESS])
    monkeypatch.setattr(tiger_workday_browser, "saved_progress", lambda session: found)


def test_dashboard_shows_credits_satisfying(fake_db: FakeDatabase, monkeypatch: pytest.MonkeyPatch) -> None:
    """The tile shows Workday's satisfying hours, not GPA hours."""
    fake_db.rows("profiles").append({"id": "alice", "completed_credit_hours": 45})
    synced(monkeypatch)
    tile = BeautifulSoup(browser("token-alice").get("/dashboard").text, "html.parser").select_one("#degree-progress")
    assert tile.select_one(".stat-number").get_text(strip=True) == "67 / 120"
    assert "56%" in tile.get_text() and "38 in progress" in tile.get_text()


def test_planning_shows_programs(fake_db: FakeDatabase, monkeypatch: pytest.MonkeyPatch) -> None:
    """The degree card lists each program's satisfying hours."""
    synced(monkeypatch)
    card = BeautifulSoup(browser("token-alice").get("/planning").text, "html.parser").select_one("#degree-picture")
    rows = [row.get_text(" ", strip=True) for row in card.select(".picture-rows div")]
    assert rows == ["Example Studies - BS 67 / 120", "Sample Minor 3 / 18"]


def test_planning_hides_card_without_sync(fake_db: FakeDatabase) -> None:
    """No made-up degree appears before a sync read the totals."""
    page = BeautifulSoup(browser("token-alice").get("/planning").text, "html.parser")
    assert page.select_one("#degree-picture") is None
