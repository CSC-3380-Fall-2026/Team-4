"""Shared free time with a friend, and the per-schedule metrics on the Schedule page."""

import logging
from copy import deepcopy
from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException

from models.tiger_free_time import (
    ConnectionSummary,
    ConnectionWindow,
    SharedFreeTimeDay,
    SharedFreeTimePeriod,
    SharedFreeTimeRequest,
    SharedFreeTimeResponse,
)
from models.tiger_schedules import (
    WEEKDAYS,
    Schedule,
    ScheduleMetrics,
    SchedulePageData,
    UserBase,
)
from models.tiger_session import Session
from routers.tiger_friends_store import friend_names
from routers.tiger_schedules_store import current_schedule, friend_users, load_page
from terms import ZONE
from tiger_auth import current_session

LOG: logging.Logger = logging.getLogger(__name__)
# The Friends page starts its search with these same hours and break length.
SEARCH_START: str = "08:00"
SEARCH_END: str = "17:00"
SHORTEST: int = 30
SCHOOL_DAYS: tuple[str, ...] = WEEKDAYS[:5]
Span = tuple[int, int]


def find_user(data: SchedulePageData) -> UserBase:
    """Find the current user in the page data.

    Args:
        data: Page data to search.

    Returns:
        The current user.

    Raises:
        HTTPException: If the user does not exist.
    """
    user = next(
        (item for item in data.users if item.id == data.current_user_id),
        None,
    )
    if user is None:
        raise HTTPException(status_code=404, detail="Current user not found.")
    return user


def _to_minutes(value: str) -> int:
    """Convert an HH:MM string to minutes after midnight.

    Args:
        value: Time as HH:MM.

    Returns:
        Minutes after midnight.
    """
    hours, minutes = map(int, value.split(":"))
    return hours * 60 + minutes


def _to_time(value: int) -> str:
    """Convert minutes after midnight to an HH:MM string.

    Args:
        value: Minutes after midnight.

    Returns:
        Time as HH:MM.
    """
    return f"{value // 60:02}:{value % 60:02}"


def schedule_metrics(schedule: Schedule) -> ScheduleMetrics:
    """Compute total hours and busy days for a schedule.

    Args:
        schedule: Schedule to measure.

    Returns:
        The schedule's metrics.
    """
    busy_days = {
        day
        for event in schedule.events
        for day in event.days
    }

    total_minutes = sum(
        (_to_minutes(event.end) - _to_minutes(event.start)) * len(event.days)
        for event in schedule.events
    )

    return ScheduleMetrics(
        total_hours=(total_minutes + 59) // 60,
        days_busy=", ".join(
            day[:3] for day in WEEKDAYS if day in busy_days
        ) or "—",
    )


def page_data(data: SchedulePageData) -> SchedulePageData:
    """Return a copy of the page data with metrics filled in.

    Args:
        data: Page data to copy.

    Returns:
        Page data including per-schedule metrics.
    """
    result = deepcopy(data)
    current_user = find_user(result)

    result.metrics = {
        schedule.id: schedule_metrics(schedule)
        for schedule in current_user.schedules
    }

    return result


def free_time(
    schedules: list[Schedule],
    start_time: str,
    end_time: str,
    minimum_duration: int,
) -> SharedFreeTimeResponse:
    """Compute weekly free periods that no given schedule is busy in.

    Args:
        schedules: The student's chosen schedule and the friend's chosen one.
        start_time: Start of the search window as HH:MM.
        end_time: End of the search window as HH:MM.
        minimum_duration: Shortest free period in minutes.

    Returns:
        Days with their shared free periods.
    """
    range_start = _to_minutes(start_time)
    range_end = _to_minutes(end_time)

    events = [event for schedule in schedules for event in schedule.events]

    available_days = []

    for day in WEEKDAYS:
        busy_intervals = sorted(
            (
                max(_to_minutes(event.start), range_start),
                min(_to_minutes(event.end), range_end),
            )
            for event in events
            if day in event.days
            and _to_minutes(event.end) > range_start
            and _to_minutes(event.start) < range_end
        )

        merged_intervals: list[tuple[int, int]] = []

        for interval_start, interval_end in busy_intervals:
            if (
                merged_intervals
                and interval_start <= merged_intervals[-1][1]
            ):
                previous_start, previous_end = merged_intervals[-1]
                merged_intervals[-1] = (
                    previous_start,
                    max(previous_end, interval_end),
                )
            else:
                merged_intervals.append((interval_start, interval_end))

        periods: list[SharedFreeTimePeriod] = []
        cursor = range_start

        for interval_start, interval_end in merged_intervals:
            if interval_start - cursor >= minimum_duration:
                periods.append(
                    SharedFreeTimePeriod(
                        start=_to_time(cursor),
                        end=_to_time(interval_start),
                    ),
                )
            cursor = max(cursor, interval_end)

        if range_end - cursor >= minimum_duration:
            periods.append(
                SharedFreeTimePeriod(
                    start=_to_time(cursor),
                    end=_to_time(range_end),
                ),
            )

        if periods:
            available_days.append(
                SharedFreeTimeDay(day=day, periods=periods)
            )

    return SharedFreeTimeResponse(days=available_days)


def friend_spans(mine: list[Schedule], theirs: Schedule) -> dict[str, list[Span]]:
    """Find the weekday periods the student and one friend are both free.

    Args:
        mine: The student's schedule, or nothing when they have none.
        theirs: The friend's shared schedule.

    Returns:
        Free (start, end) minutes by school day, within the search hours.
    """
    found = free_time([*mine, theirs], SEARCH_START, SEARCH_END, SHORTEST)
    return {
        item.day: [(_to_minutes(part.start), _to_minutes(part.end)) for part in item.periods]
        for item in found.days
        if item.day in SCHOOL_DAYS
    }


def day_windows(free: dict[str, list[Span]]) -> list[tuple[int, int, frozenset[str]]]:
    """Split one day into stretches with the same friends free throughout.

    Args:
        free: Each friend's free spans that day, by friend id.

    Returns:
        (start, end, friend ids) per stretch in time order; together they
        cover every minute at least one friend is free, and no other.
    """
    points = sorted({edge for spans in free.values() for span in spans for edge in span})
    windows: list[tuple[int, int, frozenset[str]]] = []
    for left, right in zip(points, points[1:]):
        who = frozenset(
            friend
            for friend, spans in free.items()
            if any(start <= left and right <= end for start, end in spans)
        )
        if not who:
            continue
        if windows and windows[-1][1] == left and windows[-1][2] == who:
            windows[-1] = (windows[-1][0], right, who)
        else:
            windows.append((left, right, who))
    return windows


def days_ahead(day: str, end: int, now: datetime) -> int:
    """Count days until a weekly window next comes round.

    Args:
        day: Weekday name.
        end: Window end in minutes after midnight.
        now: Current time in Baton Rouge.

    Returns:
        0 for later today, up to 7 for one that ended earlier today.
    """
    ahead = (WEEKDAYS.index(day) - now.weekday()) % 7
    if ahead == 0 and end <= now.hour * 60 + now.minute:
        return 7
    return ahead


def best_window(
    by_day: dict[str, dict[str, list[Span]]], names: dict[str, str], now: datetime
) -> ConnectionWindow | None:
    """Pick the time the most friends are free together, soonest first.

    Args:
        by_day: Each friend's free spans, by school day then friend id.
        names: Usernames by friend id.
        now: Current time in Baton Rouge, to prefer the soonest window.

    Returns:
        The window, or None when no friend shares a free period.
    """
    options = [
        (day, start, end, who)
        for day, free in by_day.items()
        for start, end, who in day_windows(free)
        if end - start >= SHORTEST
    ]
    if not options:
        return None
    day, start, end, who = max(
        options,
        key=lambda item: (len(item[3]), -days_ahead(item[0], item[2], now), item[2] - item[1]),
    )
    return ConnectionWindow(
        day=day,
        start=_to_time(start),
        end=_to_time(end),
        minutes=end - start,
        friends=sorted(names.get(friend, "Friend") for friend in who),
    )


def build_connection(session: Session, mine: Schedule | None) -> ConnectionSummary:
    """Compare the student's schedule with every schedule friends shared.

    Each friend's schedule for the current term is used; free time is
    searched on weekdays within the same hours the Friends page starts with.

    Args:
        session: Verified student and their database client.
        mine: The student's current schedule, or None when they have none.

    Returns:
        Shared free minutes and the best window, from Supabase data only.
    """
    friends = [
        (str(friend.id), schedule)
        for friend in friend_users(session)
        if (schedule := current_schedule(friend.schedules)) is not None
    ]
    if not friends:
        return ConnectionSummary()
    by_day: dict[str, dict[str, list[Span]]] = {}
    for friend_id, schedule in friends:
        for day, spans in friend_spans([mine] if mine else [], schedule).items():
            by_day.setdefault(day, {})[friend_id] = spans
    total = sum(
        end - start for free in by_day.values() for start, end, _ in day_windows(free)
    )
    return ConnectionSummary(
        sharing=len(friends),
        free_minutes=total,
        window=best_window(by_day, friend_names(session), datetime.now(ZONE)),
    )


def connection_summary(session: Session, mine: Schedule | None) -> ConnectionSummary | None:
    """Read the student's shared free time, keeping pages up when it fails.

    Args:
        session: Verified student and their database client.
        mine: The student's current schedule, or None when they have none.

    Returns:
        The summary, or None when Supabase could not be read, so the page
        shows that instead of claiming nobody is free.
    """
    try:
        return build_connection(session, mine)
    except Exception:
        LOG.exception("Could not compare schedules with friends.")
        return None


def pick_schedule(schedules: list[Schedule], wanted: UUID | None) -> list[Schedule]:
    """Pick one schedule by id, or the first one when none is asked for.

    Args:
        schedules: The schedules to choose from.
        wanted: Id of the schedule to use, or None for the first.

    Returns:
        A list holding the chosen schedule, or empty when there are none.

    Raises:
        HTTPException: 404 when the wanted id is not among the schedules.
    """
    if wanted is None:
        return schedules[:1]
    chosen = [item for item in schedules if item.id == str(wanted)]
    if not chosen:
        raise HTTPException(status_code=404, detail="Schedule not found.")
    return chosen


router: APIRouter = APIRouter(prefix="/api", tags=["Schedules"])


@router.post("/shared-free-time", response_model=SharedFreeTimeResponse)
def shared_free(
    query: SharedFreeTimeRequest,
    session: Session = Depends(current_session),
) -> SharedFreeTimeResponse:
    """Find free time shared by one of the student's schedules and a friend.

    Args:
        query: Friend id, the student's schedule, the friend's shared
            schedule, time window, and minimum duration.
        session: Verified student and their database client.

    Returns:
        Shared free periods by day.

    Raises:
        HTTPException: 404 when the friend has shared nothing with the
            student, the schedule is not the student's, or the friend's
            schedule is not one they shared with the student.
    """
    data = load_page(session)
    current_user = find_user(data)
    friend = next(
        (
            user
            for user in data.users
            if user.id == query.friend_id and user.id != current_user.id
        ),
        None,
    )
    if friend is None:
        raise HTTPException(status_code=404, detail="Friend not found.")
    mine = pick_schedule(current_user.schedules, query.schedule_id)
    theirs = pick_schedule(friend.schedules, query.friend_schedule_id)
    return free_time(
        [*mine, *theirs],
        query.start_time,
        query.end_time,
        query.minimum_duration,
    )
