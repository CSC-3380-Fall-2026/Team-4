"""Grades, courses, and the current class schedule read from LSU Workday."""

from pydantic import BaseModel, Field

from models.tiger_profiles import ProfileCourse
from models.tiger_schedules import Weekday


class WorkdayTable(BaseModel):
    """One grid as the page script returns it.

    Attributes:
        semester: The nearest section heading above the grid, if any.
        title: The grid's own title, such as "My Enrolled Courses".
        rows: One mapping of column header to visible cell text per row.
    """

    semester: str | None = None
    title: str = ""
    rows: list[dict[str, str]] = Field(default_factory=list)


class WorkdayPages(BaseModel):
    """The grids read from the three Workday pages the scraper visits.

    Attributes:
        courses: Grids from "View My Courses".
        record: Grids from "My Academic Record".
        progress: Grids from "My Academic Progress".
    """

    courses: list[WorkdayTable] = Field(default_factory=list)
    record: list[WorkdayTable] = Field(default_factory=list)
    progress: list[WorkdayTable] = Field(default_factory=list)


class WorkdaySection(BaseModel):
    """One registered section of a current-term course, such as a lab.

    Attributes:
        course_code: Course code, such as "CSC 3102".
        course_name: Course title.
        credits: Credit hours of the course.
        section: Section name as Workday shows it.
        format: Instructional format, such as "Lecture" or "Lab".
        status: Registration status as Workday shows it.
        dropped: True when the section was dropped or withdrawn.
        days: Meeting days; empty when the section has no set time.
        start: Start time as 24-hour HH:MM, or None when not set.
        end: End time as 24-hour HH:MM, or None when not set.
        location: Building and room, empty when not set.
    """

    course_code: str
    course_name: str
    credits: int = 0
    section: str = ""
    format: str = ""
    status: str = ""
    dropped: bool = False
    days: list[Weekday] = Field(default_factory=list)
    start: str | None = None
    end: str | None = None
    location: str = ""


class ProgramProgress(BaseModel):
    """Credit hours toward one program, as "My Academic Progress" totals them.

    Attributes:
        name: Program name, such as "Computer Science - BS"; empty for the
            overall total.
        required: Credit Hours Defined, the hours the program needs.
        in_progress: Credit Hours in Progress, from registered classes.
        satisfying: Credit Hours Satisfying, completed hours that count,
            including transfer and exam credit.
        status: Workday's status, such as "Not Satisfied".
    """

    name: str = ""
    required: int = Field(default=0, ge=0)
    in_progress: int = Field(default=0, ge=0)
    satisfying: int = Field(default=0, ge=0)
    status: str = ""


class DegreeProgress(BaseModel):
    """Overall and per-program credit hours from "My Academic Progress".

    Attributes:
        overall: The "Overall Academic Progress" totals, or None when the
            page had no such grid.
        programs: One entry per major or minor, in page order.
    """

    overall: ProgramProgress | None = None
    programs: list[ProgramProgress] = Field(default_factory=list)


class WorkdayTerm(BaseModel):
    """One registered term that is not over yet.

    Attributes:
        name: Term name, such as "Fall Semester 2026".
        sections: The term's sections, dropped ones flagged.
    """

    name: str
    sections: list[WorkdaySection] = Field(default_factory=list)


class WorkdayData(BaseModel):
    """Everything one Workday sync yields.

    Attributes:
        gpa: Cumulative institutional GPA, or None before any graded hours.
        completed_credit_hours: Institutional GPA hours, including F grades.
        courses: Past courses with term and grade set, oldest term first;
            in-progress ones left out.
        terms: This term and any later registered one, earliest first.
        progress: Credit hours satisfying the degree and each program, or
            None when the progress page showed no totals.
    """

    gpa: float | None = Field(default=None, ge=0, le=4.3)
    completed_credit_hours: int = Field(default=0, ge=0)
    courses: list[ProfileCourse] = Field(default_factory=list)
    terms: list[WorkdayTerm] = Field(default_factory=list)
    progress: DegreeProgress | None = None


class WorkdayStatus(BaseModel):
    """Whether Workday sync can run here and when it last ran.

    Attributes:
        available: True only when the app runs locally with Playwright.
        connected: True once the student has synced at least once.
        last_sync: UTC time of the last sync, or None.
    """

    available: bool
    connected: bool
    last_sync: str | None = None


class WorkdaySync(BaseModel):
    """What one sync saved.

    Attributes:
        gpa: Cumulative GPA now saved on the profile.
        completed_credit_hours: GPA hours now saved on the profile.
        courses_added: Courses added to the profile.
        classes_added: Classes added to the term's schedule.
        schedule: Names of the terms' schedules, comma separated; empty
            without a registered term.
        schedule_created: True when this sync created one of them, also
            when the student had deleted it.
        progress: Degree credit hours read by this sync, or None.
        last_sync: UTC time of this sync.
    """

    gpa: float | None
    completed_credit_hours: int
    courses_added: int
    classes_added: int
    schedule: str
    schedule_created: bool
    progress: DegreeProgress | None = None
    last_sync: str
