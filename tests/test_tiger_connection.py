"""Terms, the current schedule, and time with friends.

Every student and schedule here is invented.
"""

from datetime import date, datetime
from zoneinfo import ZoneInfo

import pytest
from bs4 import BeautifulSoup

import terms
from fake_supabase import FakeDatabase
from models.tiger_free_time import ConnectionWindow
from models.tiger_profiles import ProfileCourse
from models.tiger_schedules import Classes, Schedule, ScheduleEvent
from routers.tiger_dashboard import gpa_history
from routers.tiger_free_time import best_window, day_windows
from routers.tiger_schedules_store import current_schedule, next_schedule, to_row
from test_tiger_storage import add_schedule, browser

ZONE = ZoneInfo("America/Chicago")
FALL_DAY = date(2026, 10, 1)
WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"]


def course(code: str, semester: str) -> Classes:
    """Build a class for a term.

    Args:
        code: Course code, such as "CSC 3380".
        semester: Term label as stored.

    Returns:
        The class, meeting Monday mornings.
    """
    department, number = code.split()
    return Classes(
        title=code, days=["Monday"], start="10:00", end="11:00", department=department,
        number=int(number), grade=0.0, semester=semester, category="Core", credit=3,
    )


def plan(name: str, *events: ScheduleEvent) -> Schedule:
    """Build a schedule.

    Args:
        name: Schedule name.
        events: Its events.

    Returns:
        The schedule.
    """
    return Schedule(name=name, color="blue", events=list(events))


def share_schedule(db: FakeDatabase, owner: str, friend: str, events: list) -> None:
    """Have an accepted friend share one schedule with a student.

    Args:
        db: Fake database.
        owner: The friend who shares.
        friend: The student shared with.
        events: Events on the shared schedule.
    """
    schedule = plan(f"{owner} plan", *events)
    db.rows("schedules").append(
        {**to_row(schedule), "id": schedule.id, "user_id": owner, "created_at": next(db.clock)}
    )
    db.rows("friendships").append(
        {"id": f"{owner}-{friend}", "requester_id": owner, "addressee_id": friend, "status": "accepted"}
    )
    db.rows("schedule_shares").append(
        {"id": f"{schedule.id}-{friend}", "schedule_id": schedule.id, "owner_id": owner, "friend_id": friend}
    )
    db.rows("profiles").append({"id": owner, "username": owner.capitalize()})


def busy(title: str, start: str, end: str) -> ScheduleEvent:
    """Build an event every weekday.

    Args:
        title: Event title.
        start: Start as HH:MM.
        end: End as HH:MM.

    Returns:
        The event.
    """
    return ScheduleEvent(title=title, days=WEEKDAYS, start=start, end=end)


# ---------- terms ----------


@pytest.mark.parametrize(
    ("label", "key"),
    [
        ("Fall 2026", (2026, 2)),
        ("2027 Spring Semester", (2027, 0)),
        ("2026 Summer Term", (2026, 1)),
        ("Transfer Credit", None),
        ("", None),
    ],
)
def test_term_key_reads_both_label_styles(label: str, key: tuple | None) -> None:
    """App labels and Workday labels sort the same way."""
    assert terms.term_key(label) == key


def test_term_labels() -> None:
    """Workday names are shown and abbreviated like the app's own."""
    assert terms.term_label("2027 Spring Semester") == "Spring 2027"
    assert terms.short_term("2025 Fall Semester") == "FA 25"
    assert terms.short_term("Transfer Credit") == "Transfer Credit"


# ---------- which schedule is this term's ----------


def test_current_schedule_prefers_this_term() -> None:
    """A spring schedule made first does not hide this fall's schedule."""
    spring = plan("Spring", course("CSC 4330", "2027 Spring Semester"))
    fall = plan("Fall", course("CSC 3380", "2026 Fall Semester"))
    assert current_schedule([spring, fall], FALL_DAY) is fall
    assert next_schedule([spring, fall], FALL_DAY) is spring


def test_current_schedule_fallbacks() -> None:
    """Without this term's schedule, an untermed one, then the next term's, is used."""
    past = plan("Old", course("CSC 1350", "Spring 2024"))
    week = plan("My week", ScheduleEvent(title="Work", days=["Friday"], start="09:00", end="12:00"))
    spring = plan("Spring", course("CSC 4330", "Spring 2027"))
    assert current_schedule([past, week, spring], FALL_DAY) is week
    assert current_schedule([past, spring], FALL_DAY) is spring
    assert current_schedule([past], FALL_DAY) is past
    assert current_schedule([], FALL_DAY) is None
    assert next_schedule([past, week], FALL_DAY) is None


# ---------- time with friends ----------


def test_day_windows_split_by_who_is_free() -> None:
    """Stretches change where a friend's free time starts or stops."""
    free = {"maya": [(600, 720)], "jo": [(660, 780)]}
    assert day_windows(free) == [
        (600, 660, frozenset({"maya"})),
        (660, 720, frozenset({"maya", "jo"})),
        (720, 780, frozenset({"jo"})),
    ]


def test_best_window_prefers_more_friends() -> None:
    """Two friends for an hour beats one friend all afternoon."""
    by_day = {
        "Monday": {"maya": [(780, 1020)]},
        "Wednesday": {"maya": [(600, 720)], "jo": [(660, 780)]},
    }
    now = datetime(2026, 11, 23, 8, 0, tzinfo=ZONE)  # a Monday morning
    window = best_window(by_day, {"maya": "Maya", "jo": "Jo"}, now)
    assert (window.day, window.start, window.end, window.friends) == (
        "Wednesday", "11:00", "12:00", ["Jo", "Maya"],
    )


def test_window_text() -> None:
    """Windows read naturally on the cards."""
    window = ConnectionWindow(day="Tuesday", start="14:00", end="15:30", minutes=90, friends=["Jo", "Maya"])
    assert window.time_text == "2:00–3:30 PM"
    assert window.people_text == "You, Jo, and Maya"
    morning = window.model_copy(update={"start": "11:30", "end": "12:30", "friends": ["Jo"]})
    assert morning.time_text == "11:30 AM–12:30 PM"
    assert morning.people_text == "You and Jo"


def test_dashboard_without_friends_shows_no_sample_data(fake_db: FakeDatabase) -> None:
    """Nothing invented appears when the student has no friends sharing."""
    page = browser("token-carol").get("/dashboard").text
    for sample in ("Maya", "Jordan", "6.5 hrs", "CS 201", "OCT 22", "3.42", "lorem"):
        assert sample not in page
    soup = BeautifulSoup(page, "html.parser")
    assert soup.select_one("#shared-free-time .stat-number").get_text(strip=True) == "—"
    assert "shares a schedule" in soup.select_one("#connection-window").get_text()


def test_dashboard_and_schedule_use_shared_schedules(fake_db: FakeDatabase) -> None:
    """The free-time tile and both window cards come from friends' shared schedules."""
    add_schedule(fake_db, "alice", "Mine", [busy("Class", "08:00", "12:00")])
    share_schedule(fake_db, "maya", "alice", [busy("Lab", "08:00", "13:00")])
    soup = BeautifulSoup(browser("token-alice").get("/dashboard").text, "html.parser")
    # Both free 13:00-17:00 on five weekdays: 20 hours.
    assert soup.select_one("#shared-free-time .stat-number").get_text(strip=True) == "20 hrs"
    card = soup.select_one("#connection-window").get_text(" ", strip=True)
    assert "You and Maya are free" in card and "1:00–5:00 PM" in card

    schedule = BeautifulSoup(browser("token-alice").get("/schedule").text, "html.parser")
    side = schedule.select_one("#connection-window").get_text(" ", strip=True)
    assert "A WINDOW FOR CONNECTION" in side and "all free for 240 minutes" in side
    assert schedule.select_one(".view-switch") is None


def test_dashboard_classes_and_history(fake_db: FakeDatabase) -> None:
    """Class rows come from this term's schedule and bars from saved grades."""
    add_schedule(fake_db, "alice", "Fall", [course("CSC 3380", terms.current_semester())])
    fake_db.rows("profiles").append({
        "id": "alice",
        "courses": [
            {"course_code": "CSC 1350", "course_name": "CS I", "credits": 4, "term": "2024 Fall Semester", "grade": "A"},
            {"course_code": "CSC 1351", "course_name": "CS II", "credits": 4, "term": "2025 Spring Semester", "grade": "C"},
        ],
    })
    soup = BeautifulSoup(browser("token-alice").get("/dashboard").text, "html.parser")
    row = soup.select_one("#dashboard-classes tbody tr").get_text(" ", strip=True)
    assert "CSC 3380" in row and "Mon · 10:00 AM" in row
    bars = [bar.get_text(" ", strip=True) for bar in soup.select("#gpa-history .growth-bar")]
    assert bars == ["4.00 FA 24", "3.00 SP 25"]


def test_gpa_history_adds_forecast_last() -> None:
    """The Planning forecast is the last, highlighted bar."""
    from models.tiger_planning import PlanningResult

    courses = [ProfileCourse(course_code="CSC 1350", course_name="CS I", credits=3, term="Fall 2025", grade="B")]
    forecast = PlanningResult(semester_gpa=4.0, cumulative_gpa=3.5, planned_credits=3)
    points = gpa_history(courses, forecast, "Spring 2026")
    assert [(p.label, p.gpa, p.projected) for p in points] == [("FA 25", 3.0, False), ("SP 26", 3.5, True)]
    assert points[0].height < points[1].height


# ---------- staying current ----------


def test_schedule_write_refreshes_dashboard(fake_db: FakeDatabase) -> None:
    """After the student edits a schedule, the dashboard shows the new overlap."""
    share_schedule(fake_db, "maya", "alice", [busy("Lab", "08:00", "13:00")])
    tab = browser("token-alice")
    made = tab.post("/api/schedules", json={"name": "Mine", "color": "blue"})
    assert made.status_code in (200, 201), made.text
    schedule_id = made.json()["id"]
    before = BeautifulSoup(tab.get("/dashboard").text, "html.parser")
    assert "Maya" in before.select_one("#connection-window").get_text()
    added = tab.post(
        f"/api/schedules/{schedule_id}/events",
        json={"title": "Work", "days": WEEKDAYS, "start": "13:00", "end": "17:00"},
    )
    assert added.status_code in (200, 201), added.text
    soup = BeautifulSoup(tab.get("/dashboard").text, "html.parser")
    assert "No overlap yet" in soup.select_one("#connection-window").get_text()
