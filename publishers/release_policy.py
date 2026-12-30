"""Offline publication policy planner. No database or Telegram access."""

from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from enum import StrEnum
from typing import Iterable
from zoneinfo import ZoneInfo


def _utc(value: datetime) -> datetime:
    if not isinstance(value, datetime) or value.utcoffset() is None:
        raise ValueError("An aware datetime is required.")
    return value.astimezone(UTC)


def _tehran() -> ZoneInfo:
    # Do not silently substitute a fixed UTC offset if timezone data is absent.
    return ZoneInfo("Asia/Tehran")


def tehran_day_bounds(now: datetime) -> tuple[datetime, datetime]:
    """Return the half-open Tehran calendar day as UTC instants."""
    tz = _tehran()
    local_day = _utc(now).astimezone(tz).date()
    return (
        datetime.combine(local_day, time.min, tzinfo=tz).astimezone(UTC),
        datetime.combine(local_day + timedelta(days=1), time.min, tzinfo=tz).astimezone(UTC),
    )


@dataclass(frozen=True)
class ReleaseWindow:
    """Recurring Tehran local-time window in minutes since midnight.

    Start is inclusive, end exclusive. End before start spans midnight.
    A full day is explicitly (0, 1440); equal endpoints are ambiguous.
    """

    start_minute: int
    end_minute: int

    def __post_init__(self):
        if (
            type(self.start_minute) is not int
            or type(self.end_minute) is not int
            or not 0 <= self.start_minute < 1440
            or not 0 <= self.end_minute <= 1440
            or self.start_minute == self.end_minute
        ):
            raise ValueError("Invalid local-time release window.")

    def contains(self, local_minute: int) -> bool:
        if self.start_minute < self.end_minute:
            return self.start_minute <= local_minute < self.end_minute
        return local_minute >= self.start_minute or local_minute < self.end_minute


@dataclass(frozen=True)
class ReleasePolicy:
    """Explicit product inputs with no default opening hours or daily cap."""

    enabled: bool
    daily_cap: int
    min_gap_minutes: int
    windows: tuple[ReleaseWindow, ...]

    def __post_init__(self):
        if type(self.enabled) is not bool:
            raise ValueError("Explicit enabled flag is required.")
        if type(self.daily_cap) is not int or self.daily_cap < 0:
            raise ValueError("Daily cap must be a non-negative integer.")
        if type(self.min_gap_minutes) is not int or not 0 <= self.min_gap_minutes <= 60:
            raise ValueError("Minimum gap must be between 0 and 60 minutes.")
        if not isinstance(self.windows, tuple) or not all(
            isinstance(window, ReleaseWindow) for window in self.windows
        ):
            raise ValueError("Use an explicit tuple of release windows.")


class ReleaseReason(StrEnum):
    READY = "ready"
    REVIEW_REQUIRED = "review_required"
    DISABLED = "disabled"
    EXPIRED = "expired"
    DAILY_CAP = "daily_cap"
    OUTSIDE_WINDOW = "outside_window"
    MINIMUM_GAP = "minimum_gap"


@dataclass(frozen=True)
class ReleaseDecision:
    reason: ReleaseReason
    tehran_day: date
    confirmed_today: int
    # Earliest recheck after the identified time constraint, not a reservation.
    recheck_not_before_utc: datetime | None = None

    @property
    def eligible(self) -> bool:
        return self.reason == ReleaseReason.READY


def plan_release(
    policy: ReleasePolicy,
    *,
    now: datetime,
    expires_on_utc: date,
    confirmed_sends: Iterable[datetime],
    unresolved_publication: bool,
) -> ReleaseDecision:
    """Evaluate one candidate and one destination against an explicit policy.

    Confirmed sends must include every sent journal row for the target
    destination in the current Tehran day and the latest older sent row, if
    any. Unresolved status covers the existing global uncertainty guard.
    Times must be timezone aware. Expiry is inclusive on its UTC calendar
    date, matching cloud editorial freshness. A READY result is advisory,
    never permission to bypass the real publisher or its atomic claim.
    """
    if not isinstance(policy, ReleasePolicy):
        raise ValueError("Explicit release policy is required.")
    if type(unresolved_publication) is not bool:
        raise ValueError("Explicit unresolved status is required.")
    if type(expires_on_utc) is not date:
        raise ValueError("An explicit UTC expiry date is required.")

    now_utc = _utc(now)
    local = now_utc.astimezone(_tehran())
    day_start, day_end = tehran_day_bounds(now_utc)
    last_send = None
    sent_today = 0
    for value in confirmed_sends:
        sent = _utc(value)
        if sent > now_utc:
            raise ValueError("Confirmed publication timestamp is in the future.")
        if day_start <= sent < day_end:
            sent_today += 1
        if last_send is None or sent > last_send:
            last_send = sent

    def decision(reason: ReleaseReason, earliest: datetime | None = None):
        return ReleaseDecision(reason, local.date(), sent_today, earliest)

    if unresolved_publication:
        return decision(ReleaseReason.REVIEW_REQUIRED)
    if not policy.enabled:
        return decision(ReleaseReason.DISABLED)
    if now_utc.date() > expires_on_utc:
        return decision(ReleaseReason.EXPIRED)
    if sent_today >= policy.daily_cap:
        # A zero cap closes all days, so there is no timed recheck.
        return decision(ReleaseReason.DAILY_CAP, day_end if policy.daily_cap else None)
    if not any(window.contains(local.hour * 60 + local.minute) for window in policy.windows):
        return decision(ReleaseReason.OUTSIDE_WINDOW)
    if last_send is not None:
        earliest = last_send + timedelta(minutes=policy.min_gap_minutes)
        if now_utc < earliest:
            return decision(ReleaseReason.MINIMUM_GAP, earliest)
    return decision(ReleaseReason.READY)
