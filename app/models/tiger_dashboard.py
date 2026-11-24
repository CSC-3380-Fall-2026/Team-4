"""Typed values supplied to the dashboard and schedule templates."""

from pydantic import AwareDatetime, BaseModel, Field

from models.tiger_free_time import ConnectionSummary
from models.tiger_planning import PlanningResult
from models.tiger_workday import ProgramProgress


class ScheduleSummary(BaseModel):
    """A verified student's selected schedule, supplied by the schedule backend."""

    name: str
    semester: str = ""
    credit_hours: int = Field(default=0, ge=0)
    course_count: int = Field(default=0, ge=0)


class UpcomingEvent(BaseModel):
    """An event supplied by the current student's schedule backend."""

    title: str
    starts_at: AwareDatetime
    location: str = ""


class ClassRow(BaseModel):
    """One class on the current term's schedule.

    Attributes:
        code: Course code, such as "CSC 3102".
        title: The class's title as saved on the schedule.
        meets: Meeting days and times, such as "Mon/Wed/Fri 8:30 AM".
        credits: Credit hours.
    """

    code: str
    title: str
    meets: str
    credits: int


class GpaPoint(BaseModel):
    """One bar of the cumulative GPA chart.

    Attributes:
        label: Short term name, such as "FA 25".
        gpa: Cumulative GPA after that term.
        height: Bar height in pixels, scaled across the chart.
        projected: True for the Planning forecast rather than a graded term.
    """

    label: str
    gpa: float
    height: int = 0
    projected: bool = False


class DashboardData(BaseModel):
    """Display data; absent records remain empty instead of becoming sample data."""

    gpa: float | None = None
    completed_hours: int = Field(default=0, ge=0)
    selected: ScheduleSummary | None = None
    forecast: PlanningResult | None = None
    events: list[UpcomingEvent] = Field(default_factory=list)
    classes: list[ClassRow] = Field(default_factory=list)
    history: list[GpaPoint] = Field(default_factory=list)
    connection: ConnectionSummary | None = None
    degree: ProgramProgress | None = None
