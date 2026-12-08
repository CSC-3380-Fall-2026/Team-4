"""Serve the dashboard page, built from the student's saved data."""

import logging
from datetime import date, datetime, time, timedelta

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, RedirectResponse

import terms
from grade_scale import GRADE_POINTS
from models.tiger_catalog import CourseResult
from models.tiger_dashboard import (
    ClassRow,
    DashboardData,
    GpaPoint,
    ScheduleSummary,
    UpcomingEvent,
)
from models.tiger_planning import PlanningResult
from models.tiger_profiles import ProfileCourse
from models.tiger_schedules import WEEKDAYS, Classes, Schedule, ScheduleEvent
from models.tiger_session import Session
from routers.tiger_catalog import check_prerequisites
from routers.tiger_free_time import connection_summary
from routers.tiger_planning import read_forecast
from routers.tiger_schedules_store import ZONE, current_semester, list_schedules
from routers import (
    tiger_profiles,
    tiger_workday,
    tiger_workday_browser,
    tiger_workday_parsing,
)
from routers.tiger_profiles import session_profile
from tiger_auth import require_login
from tiger_views import redirect_to, render_page

logger: logging.Logger = logging.getLogger(__name__)
WEEKS: int = 6
LIMIT: int = 6
BAR_LOW: int = 16
BAR_HIGH: int = 100
MAX_BARS: int = 6


def occurrence(event: ScheduleEvent, day: date) -> UpcomingEvent:
    """Place one event on a calendar day.

    Args:
        event: Schedule event with an HH:MM start time.
        day: Calendar date on which it meets.

    Returns:
        The event with a Chicago-time start.
    """
    return UpcomingEvent(
        title=event.title,
        starts_at=datetime.combine(day, time.fromisoformat(event.start), tzinfo=ZONE),
        location=event.location,
    )


def event_dates(event: ScheduleEvent, today: date) -> list[date]:
    """List the dates an event meets over the next few weeks.

    Args:
        event: Schedule event with weekday names.
        today: First date to consider.

    Returns:
        One date per meeting, starting from today.
    """
    dates: list[date] = []
    for name in event.days:
        ahead: int = (WEEKDAYS.index(name) - today.weekday()) % 7
        for week in range(WEEKS):
            dates.append(today + timedelta(days=ahead + 7 * week))
    return dates


def upcoming_events(
    schedules: list[Schedule], now: datetime
) -> list[UpcomingEvent]:
    """Find the next class and event meetings in the given schedules.

    Args:
        schedules: The schedules to read; the dashboard passes only the
            selected one, since others are alternatives, not more classes.
        now: Current time in America/Chicago.

    Returns:
        Up to six future meetings in time order.
    """
    found: list[UpcomingEvent] = []
    for schedule in schedules:
        for event in schedule.events:
            for day in event_dates(event, now.date()):
                found.append(occurrence(event, day))
    future = [item for item in found if item.starts_at >= now]
    return sorted(future, key=lambda item: item.starts_at)[:LIMIT]


def summarize(schedule: Schedule) -> ScheduleSummary:
    """Summarize a schedule's courses and credit hours.

    Args:
        schedule: The schedule to describe.

    Returns:
        Its name, semester, class count and stored credit hours.
    """
    classes = [item for item in schedule.events if isinstance(item, Classes)]
    return ScheduleSummary(
        name=schedule.name,
        semester=terms.term_label(classes[0].semester) if classes else current_semester(),
        credit_hours=sum(item.credit for item in classes),
        course_count=len(classes),
    )


def clock(value: str) -> str:
    """Write a 24-hour HH:MM time the way the dashboard shows it.

    Args:
        value: Time as HH:MM.

    Returns:
        Text such as "8:30 AM".
    """
    moment = time.fromisoformat(value)
    return f"{(moment.hour % 12) or 12}:{moment.minute:02d} {'AM' if moment.hour < 12 else 'PM'}"


def class_rows(schedule: Schedule) -> list[ClassRow]:
    """List the classes on a schedule with when they meet.

    Args:
        schedule: The current term's schedule.

    Returns:
        One row per class, in the order they were added.
    """
    return [
        ClassRow(
            code=f"{item.department} {item.number}",
            title=item.title,
            meets=f"{'/'.join(day[:3] for day in item.days)} · {clock(item.start)}",
            credits=item.credit,
        )
        for item in schedule.events
        if isinstance(item, Classes)
    ]


def term_totals(courses: list[ProfileCourse]) -> dict[terms.TermKey, tuple[float, int]]:
    """Add up grade points and GPA hours for each term with letter grades.

    Args:
        courses: Saved courses with their terms and grades.

    Returns:
        (grade points, hours) by term; terms the app cannot read, such as
        transfer credit, and grades off the LSU scale are left out.
    """
    totals: dict[terms.TermKey, tuple[float, int]] = {}
    for course in courses:
        key = terms.term_key(course.term)
        grade = tiger_workday_parsing.letter_grade(course.grade)
        if key is None or grade not in GRADE_POINTS or not course.credits:
            continue
        points, hours = totals.get(key, (0.0, 0))
        totals[key] = (points + GRADE_POINTS[grade] * course.credits, hours + course.credits)
    return totals


def scale_bars(points: list[GpaPoint]) -> list[GpaPoint]:
    """Give each bar a height, stretched so small GPA changes stay visible.

    Args:
        points: Bars without heights.

    Returns:
        The same bars with heights from BAR_LOW to BAR_HIGH pixels.
    """
    if not points:
        return points
    low = max(0.0, min(point.gpa for point in points) - 0.25)
    span = (max(point.gpa for point in points) - low) or 1.0
    for point in points:
        point.height = round(BAR_LOW + (point.gpa - low) / span * (BAR_HIGH - BAR_LOW))
    return points


def gpa_history(
    courses: list[ProfileCourse], forecast: PlanningResult | None, term: str
) -> list[GpaPoint]:
    """Chart the cumulative GPA after each graded term, then the forecast.

    Args:
        courses: Saved courses with their terms and grades.
        forecast: The Planning forecast, or None.
        term: Name of the term the forecast is for.

    Returns:
        Up to MAX_BARS bars, oldest first; empty without graded terms or
        a forecast.
    """
    points: list[GpaPoint] = []
    earned, hours = 0.0, 0
    for key, (term_points, term_hours) in sorted(term_totals(courses).items()):
        earned += term_points
        hours += term_hours
        label = terms.short_term(f"{terms.SEASONS[key[1]]} {key[0]}")
        points.append(GpaPoint(label=label, gpa=round(earned / hours, 2)))
    if forecast is not None:
        points = points[-(MAX_BARS - 1):]
        points.append(
            GpaPoint(
                label=terms.short_term(term),
                gpa=round(forecast.cumulative_gpa, 2),
                projected=True,
            )
        )
    return scale_bars(points[-MAX_BARS:])


def current_schedule(schedules: list[Schedule], today: date) -> Schedule:
    """Pick the schedule the dashboard shows.

    Args:
        schedules: The student's schedules, oldest first; not empty.
        today: The date that decides which Workday terms are over.

    Returns:
        The Workday schedule of the term under way or coming next, else
        the oldest schedule.
    """
    synced: list[tuple[date, Schedule]] = []
    for schedule in schedules:
        marker = tiger_workday.workday_marker(schedule)
        term = str(marker.get(tiger_workday.TERM_KEY, "")) if marker else ""
        start, end = tiger_workday_parsing.term_dates(term)
        if marker and end >= today:
            synced.append((start, schedule))
    return min(synced, key=lambda pair: pair[0])[1] if synced else schedules[0]


def load_schedules(session: Session) -> list[Schedule]:
    """Read saved schedules, treating a database failure as no schedules.

    Args:
        session: Verified student and their database client.

    Returns:
        The student's schedules, or an empty list when unavailable.
    """
    try:
        return list_schedules(session)
    except Exception:
        logger.exception("Could not load schedules for the dashboard.")
        return []


def dashboard_data(session: Session) -> DashboardData:
    """Collect the student's profile, schedules, forecast and friends for display.

    Args:
        session: Verified student and their database client.

    Returns:
        Real saved values, with honest empty states for anything missing.
    """
    data: DashboardData = DashboardData(forecast=read_forecast(session))
    courses: list[ProfileCourse] = []
    try:
        profile = session_profile(session)
        data.gpa = profile.gpa
        courses = tiger_profiles.readable_courses(profile.courses)
        # Degree progress counts transfer and Pass credit; the profile holds GPA hours.
        data.completed_hours = max(
            profile.completed_credit_hours,
            tiger_workday_parsing.earned_hours(courses),
        )
    except Exception:
        logger.exception("Could not load the profile for the dashboard.")
    schedules: list[Schedule] = load_schedules(session)
    now: datetime = datetime.now(ZONE)
    shown = [current_schedule(schedules, now.date())] if schedules else []
    if shown:
        data.selected = summarize(shown[0])
        data.classes = class_rows(shown[0])
    data.events = upcoming_events(shown, now)
    term = data.selected.semester if data.selected else current_semester()
    data.history = gpa_history(courses, data.forecast, term)
    data.connection = connection_summary(session, shown[0] if shown else None)
    progress = tiger_workday_browser.saved_progress(session)
    data.degree = progress.overall if progress else None
    return data


def check_courses(course_code: str, completed: str) -> CourseResult:
    """Validate course entries and reuse the prerequisite checker.

    Args:
        course_code: Course code the student wants to check.
        completed: Completed courses in COURSE: GRADE format, one per line.

    Returns:
        Satisfied, missing, and unverified prerequisites for the course.

    Raises:
        ValueError: If a course, grade, or input format is invalid.
    """
    if len(course_code) > 100 or len(completed) > 5000:
        raise ValueError("Keep the course list to 5,000 characters or fewer.")
    course_code = " ".join(course_code.upper().split())
    if not course_code:
        raise ValueError("Enter the course you want to check.")
    grades: dict[str, str] = {}
    for line in completed.splitlines():
        if not line.strip():
            continue
        code, separator, grade = line.partition(":")
        code = " ".join(code.upper().split())
        grade = grade.strip().upper()
        if not separator or not code or grade not in GRADE_POINTS:
            raise ValueError(
                "Use one course and valid grade per line, like CSC 3102: B."
            )
        if code in grades:
            raise ValueError(f"Enter {code} only once.")
        grades[code] = grade
    return check_prerequisites(course_code, grades)


router: APIRouter = APIRouter()


@router.get("/", response_class=HTMLResponse)
def home_page(
    request: Request, session: Session = Depends(require_login)
) -> RedirectResponse:
    """Open the dashboard from the site's root address.

    Args:
        request: Browser request for the site's root.
        session: The verified student; signed-out visitors go to login.

    Returns:
        An uncached redirect to the canonical dashboard URL.
    """
    return redirect_to("/dashboard")


@router.get("/dashboard", response_class=HTMLResponse)
def dashboard_page(
    request: Request,
    course_code: str = "",
    completed: str = "",
    session: Session = Depends(require_login),
) -> HTMLResponse:
    """Display selected schedule, GPA forecast, and upcoming event sections.

    Args:
        request: Browser request for the dashboard.
        course_code: Optional course to check for prerequisites.
        completed: Completed courses, one COURSE: GRADE entry per line.
        session: The verified student whose data is shown.

    Returns:
        William's layout populated with actual supplied values or empty states.
    """
    data: DashboardData = dashboard_data(session)
    course_result: CourseResult | None = None
    course_error: str = ""
    if course_code or completed:
        try:
            course_result = check_courses(course_code, completed)
        except ValueError as error:
            course_error = str(error)
    return render_page(
        request,
        "tiger_dashboard.html",
        data=data,
        course_code=course_code,
        completed=completed,
        course_result=course_result,
        course_error=course_error,
        profile=tiger_profiles.nav_profile(session),
        status_code=400 if course_error else 200,
    )
