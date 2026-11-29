"""Shared free time request and response models with camelCase JSON aliases."""

from uuid import UUID

from pydantic import Field, field_validator, model_validator

from models.tiger_schedules import ScheduleModel, Weekday, check_time


class SharedFreeTimeRequest(ScheduleModel):
    """The friend and the student's schedule to compare, and the search window.

    Attributes:
        friend_id: The friend's user id, never their display label.
        schedule_id: The student's schedule to compare; None means their
            first schedule.
        friend_schedule_id: One of the schedules the friend shared with the
            student; None means the first one they shared.
        start_time: Start of the search window as HH:MM.
        end_time: End of the search window as HH:MM.
        minimum_duration: Shortest free period in minutes.
    """

    friend_id: str = Field(min_length=1, max_length=100)
    schedule_id: UUID | None = None
    friend_schedule_id: UUID | None = None
    start_time: str
    end_time: str
    minimum_duration: int = Field(gt=0, le=1440)

    @field_validator("start_time", "end_time")
    @classmethod
    def validate_time(cls: type["SharedFreeTimeRequest"], value: str) -> str:
        """Require 24-hour HH:MM time format.

        Args:
            value: The submitted value.

        Returns:
            The cleaned value.
        """
        return check_time(value, "Times must use 24-hour HH:MM format.")

    @model_validator(mode="after")
    def require_range(self) -> "SharedFreeTimeRequest":
        """Ensure the time range ends after it starts.

        Returns:
            This model when valid.

        Raises:
            ValueError: If the end time is not after the start time.
        """
        if self.end_time <= self.start_time:
            raise ValueError("End time must be after start time.")
        return self


class SharedFreeTimePeriod(ScheduleModel):
    """A free time range within one day."""

    start: str
    end: str


class SharedFreeTimeDay(ScheduleModel):
    """Free time periods for one weekday."""

    day: Weekday
    periods: list[SharedFreeTimePeriod]


class SharedFreeTimeResponse(ScheduleModel):
    """Shared free time grouped by weekday."""

    days: list[SharedFreeTimeDay]


def twelve_hour(value: str) -> tuple[str, str]:
    """Split a 24-hour HH:MM time into 12-hour clock text and AM or PM.

    Args:
        value: Time as HH:MM.

    Returns:
        Such as ("2:00", "PM").
    """
    hours, minutes = map(int, value.split(":"))
    return f"{(hours % 12) or 12}:{minutes:02d}", "AM" if hours < 12 else "PM"


class ConnectionWindow(ScheduleModel):
    """The best weekly time to meet friends who shared a schedule.

    Attributes:
        day: Weekday of the window.
        start: Start as HH:MM.
        end: End as HH:MM.
        minutes: Length of the window.
        friends: Usernames of the friends free for all of it.
    """

    day: Weekday
    start: str
    end: str
    minutes: int
    friends: list[str]

    @property
    def time_text(self) -> str:
        """Write the window's hours for people, such as "2:00–3:30 PM".

        Returns:
            Start and end on a 12-hour clock, AM/PM written once when shared.
        """
        start, end = twelve_hour(self.start), twelve_hour(self.end)
        if start[1] == end[1]:
            return f"{start[0]}–{end[0]} {end[1]}"
        return f"{start[0]} {start[1]}–{end[0]} {end[1]}"

    @property
    def people_text(self) -> str:
        """Name everyone free in the window, starting with the student.

        Returns:
            Text such as "You, Maya, and Jordan".
        """
        people = ["You", *self.friends]
        if len(people) == 2:
            return " and ".join(people)
        return ", ".join(people[:-1]) + ", and " + people[-1]


class ConnectionSummary(ScheduleModel):
    """Free time the student shares with friends, built from shared schedules.

    Attributes:
        sharing: Friends who shared a schedule with the student.
        free_minutes: Weekday minutes, within the search hours, in which the
            student and at least one of those friends are both free.
        window: The time most of those friends are free together, or None.
    """

    sharing: int = 0
    free_minutes: int = 0
    window: ConnectionWindow | None = None
