"""Offline advisory FIFO queue planning. No database or publication side effects."""

from dataclasses import dataclass
from datetime import UTC, date, datetime
from enum import StrEnum
from typing import Iterable
import re

from publishers.release_policy import ReleasePolicy, ReleaseReason, plan_release


def _utc(value: datetime) -> datetime:
    if not isinstance(value, datetime) or value.utcoffset() is None:
        raise ValueError("An aware UTC-convertible timestamp is required.")
    return value.astimezone(UTC)


def _identity(value: str) -> str:
    # Opaque, case-sensitive identity keys, not display titles or URLs.
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}", value):
        raise ValueError("An explicit opaque candidate identity is required.")
    return value


@dataclass(frozen=True)
class QueueCandidate:
    candidate_id: str
    queued_at: datetime
    expires_on_utc: date | None
    reviewed_on_utc: date | None
    facts_verified: bool

    def __post_init__(self):
        _identity(self.candidate_id)
        object.__setattr__(self, "queued_at", _utc(self.queued_at))
        if self.expires_on_utc is not None and type(self.expires_on_utc) is not date:
            raise ValueError("Expiry must be a UTC date or explicitly unknown.")
        if self.reviewed_on_utc is not None and type(self.reviewed_on_utc) is not date:
            raise ValueError("Review date must be a UTC date or explicitly unknown.")
        if type(self.facts_verified) is not bool:
            raise ValueError("An explicit facts verification flag is required.")


class QueueStatus(StrEnum):
    READY = "ready"
    DEFERRED = "deferred"
    EXPIRED = "expired"
    HOLD = "hold"
    REVIEW = "review"


@dataclass(frozen=True)
class QueueDecision:
    candidate_id: str
    status: QueueStatus
    reason: str
    queued_at_utc: datetime
    # Number of inputs sharing the exact same ID (including the first).
    observations: int
    # A lower bound for rechecking, not a reservation or guaranteed release.
    recheck_not_before_utc: datetime | None = None


@dataclass(frozen=True)
class QueuePlan:
    tehran_day: date
    confirmed_today: int
    selected_candidate_id: str | None
    decisions: tuple[QueueDecision, ...]


def plan_queue(
    policy: ReleasePolicy,
    *,
    now: datetime,
    candidates: Iterable[QueueCandidate],
    confirmed_sends: Iterable[datetime],
    confirmed_candidate_ids: Iterable[str],
    unresolved_publication: bool,
) -> QueuePlan:
    """Produce at most one advisory ready candidate in a deterministic cycle.

    The caller must supply complete, independently reviewed journal evidence
    for this destination and the global unresolved-attempt flag. Candidate IDs
    and confirmed IDs must share the same exact, stable identity namespace.
    An empty history has meaning only after an authoritative check. This
    function neither claims a job nor establishes permission to publish.
    """
    now_utc = _utc(now)
    today = now_utc.date()
    if isinstance(confirmed_candidate_ids, (str, bytes)):
        raise ValueError("Use an iterable of exact identity keys.")
    confirmed = {_identity(value) for value in confirmed_candidate_ids}
    # Policy constraints are shared by all candidates in the same simulated
    # cycle. Evaluate once, even if the queue is empty, with a nonexpired date.
    policy_decision = plan_release(
        policy, now=now_utc, expires_on_utc=today,
        confirmed_sends=confirmed_sends,
        unresolved_publication=unresolved_publication,
    )

    groups: dict[str, list[QueueCandidate]] = {}
    for candidate in candidates:
        if not isinstance(candidate, QueueCandidate):
            raise ValueError("Expected explicit QueueCandidate records.")
        if candidate.queued_at > now_utc:
            raise ValueError("Queue timestamp cannot be in the future.")
        groups.setdefault(candidate.candidate_id, []).append(candidate)
    ordered = sorted(
        groups.items(),
        key=lambda item: (min(row.queued_at for row in item[1]), item[0]),
    )

    selected = None
    decisions = []
    for candidate_id, group in ordered:
        queued_at = min(row.queued_at for row in group)
        distinct_facts = {
            (row.expires_on_utc, row.reviewed_on_utc, row.facts_verified)
            for row in group
        }
        candidate = group[0]

        def result(status, reason, recheck=None):
            return QueueDecision(candidate_id, status, reason, queued_at, len(group), recheck)

        if candidate_id in confirmed:
            # Even stale or conflicting observations cannot reopen a confirmed ID.
            decision = result(QueueStatus.HOLD, "already_confirmed")
        elif policy_decision.reason == ReleaseReason.REVIEW_REQUIRED:
            # All remaining candidates are blocked by a global uncertain claim.
            decision = result(QueueStatus.REVIEW, "review_required")
        elif len(distinct_facts) != 1:
            decision = result(QueueStatus.HOLD, "conflicting_duplicate")
        elif candidate.expires_on_utc is None:
            decision = result(QueueStatus.HOLD, "unknown_expiry")
        elif candidate.expires_on_utc < today:
            decision = result(QueueStatus.EXPIRED, "expired")
        elif not candidate.facts_verified or candidate.reviewed_on_utc != today:
            # The existing editorial contract requires same-UTC-day review.
            decision = result(QueueStatus.HOLD, "current_verified_review_required")
        elif not policy_decision.eligible:
            decision = result(
                QueueStatus.DEFERRED, policy_decision.reason.value,
                policy_decision.recheck_not_before_utc,
            )
        elif selected is not None:
            decision = result(QueueStatus.DEFERRED, "cycle_limit")
        else:
            selected = candidate_id
            decision = result(QueueStatus.READY, "ready")
        decisions.append(decision)

    return QueuePlan(
        policy_decision.tehran_day, policy_decision.confirmed_today,
        selected, tuple(decisions),
    )
