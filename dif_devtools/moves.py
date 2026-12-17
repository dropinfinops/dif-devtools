"""
What moved with nothing on record, found the same way on every block and every cloud: a week's typical day against the four
whole weeks before it.

Cost moves for many reasons (traffic, a deploy, a price), and the bill can't say which. So a move only raises a block for a
person to look at, with the chat beside it. It never says what to do, and a decision is what clears it.

The test reads the block's daily cost, oldest first. A day with no bill line is a day at zero, and charges billed once a month
stay out, as the engine leaves them out of its daily readings:

- normal is the four weeks before the last week: their middle day, and how far a day usually strays from it;
- a move is a last week whose middle day sits three strays or more from normal, by a fifth or more, and by the materiality
  setting or more over a month. One odd day can't shift a middle value, so a spike never raises a block.

A move stays raised while the last week is still that far from the normal before it began, so it waits for a decision instead
of fading as the new level becomes the norm. It goes when the cost goes back, or once the four weeks before it are older than
the days the facts hold (60 hold one up to four weeks). Of the moves the days show in full, the oldest that still holds counts,
so a card says the whole change since the cost was last steady. A cost up for a few days that came back reads as nothing; one
up for weeks that came back reads as a fall from those weeks. Fees billed once a month change by whole fees, so a change in
them, this 30 days against the 30 before, counts as it is.

Before a block's bill began (`bill_from`, from the engine's `window.bills_from`), a day isn't a day at zero but a day nobody can
see, so nothing reads it: a bill younger than 35 days raises no move, and a fee is new only once the 30 days before are billed.

Replayed day by day on real bills before it was built, against the 30-vs-30 rule it replaces: it found more of the real
changes, as soon, with far fewer cards raised for nothing. Replay a change to it the same way before it ships.
"""
from datetime import date, timedelta
from statistics import median
from typing import Any, Dict, List, Optional

WEEK = 7  # the last week: its middle day is the cost now
NORMAL = 28  # the four whole weeks before it: what normal looks like, weekdays and weekends alike
NEEDED = WEEK + NORMAL
STRAYS = 3.0  # how far from normal, in normal's own strays
SHARE = 0.20  # and by a fifth or more
LEAST_STRAY_SHARE = 0.10  # a flat cost strays by nothing, so a stray is never taken as less than a tenth of normal
LEAST_STRAY = 0.0005  # or than a twentieth of a cent a day
SAME_FEE = 0.005  # fees within half a cent of each other are the same fee
OLD_FACTS_DAYS = 14  # facts from engines before 0.9.0 don't say how many days they hold: they held 14


def daily(days: Dict[str, float], as_of: date, held: int) -> List[float]:
    """The cost each day, oldest first, ending on `as_of`; a day with no bill line is a day at zero."""
    return [float(days.get((as_of - timedelta(days=held - 1 - i)).isoformat()) or 0.0) for i in range(held)]


def _normal(days: List[float]) -> tuple:
    """The middle day and how far a day usually strays from it (the median distance, scaled as a standard deviation)."""
    mid = median(days)
    stray = 1.4826 * median(abs(v - mid) for v in days)
    return mid, max(stray, LEAST_STRAY_SHARE * abs(mid), LEAST_STRAY)


def _away(now: float, mid: float, stray: float, floor: float) -> bool:
    gap = abs(now - mid)
    return gap / stray >= STRAYS and gap >= SHARE * abs(mid) and gap * 30 >= floor - 1e-12


def left(x: List[float], t: int, floor: float) -> bool:
    """Whether the week ending on day `t` left the four weeks before it. Needs `t` >= NEEDED - 1."""
    mid, stray = _normal(x[t - NEEDED + 1:t - WEEK + 1])
    return _away(median(x[t - WEEK + 1:t + 1]), mid, stray, floor)


def _start(x: List[float], t: int, mid: float, now: float) -> int:
    """The day the move began: going back from the day it was seen, the first of the days past halfway to the new level."""
    half = (mid + now) / 2
    start = t
    for d in range(t, t - WEEK, -1):
        if (x[d] > half) if now > mid else (x[d] < half):
            start = d
        elif d < t:
            break
    return start


def daily_move(x: List[float], floor: float, known: int = 0) -> Optional[Dict[str, Any]]:
    """The oldest move the days show in full that still holds: the day it began, normal before it and the cost now, a day
    each. None when nothing moved, or every move went back. Days before `known` are before the bill began, so no test reads
    them: they aren't days at zero, they're days nobody can see."""
    n = len(x)
    first = known + NEEDED
    if n <= first:
        return None
    now = median(x[n - WEEK:])
    was = left(x, first - 1, floor)
    for t in range(first, n):
        is_ = left(x, t, floor)
        if is_ and not was:
            mid, stray = _normal(x[t - NEEDED + 1:t - WEEK + 1])
            if _away(now, mid, stray, floor):
                return {"start": _start(x, t, mid, median(x[t - WEEK + 1:t + 1])), "seen": t, "before": mid, "now": now}
        was = is_
    return None


def move(block: Dict[str, Any], as_of: date, held: int, floor: float) -> Optional[Dict[str, Any]]:
    """What moved on a block, a month each, when it moved by the floor or more: `before`, `now` and `since` (the day it began,
    or None when only a monthly fee changed). `held` is how many days of daily cost the facts hold.

    Facts too short for the test (from an engine before 0.9.0) fall back to the rule it replaced, the last 30 days against the
    30 before, so a move is never hidden by an older engine."""
    if held <= NEEDED:
        before, now = block.get("prior_30d") or 0.0, block.get("effective_30d") or 0.0
        return {"before": before, "now": now, "since": None} if abs(now - before) >= floor - 1e-12 else None
    fees_now = block.get("monthly_30d") or 0.0
    fees_before = block.get("monthly_prior_30d", fees_now) or 0.0
    began = date.fromisoformat(block["bill_from"]) if block.get("bill_from") else None
    known = max(0, (began - (as_of - timedelta(days=held - 1))).days) if began else 0
    x = daily(block.get("days") or {}, as_of, held)
    found = daily_move(x, floor, known)
    if found:
        before, now = found["before"] * 30, found["now"] * 30
        since: Optional[str] = (as_of - timedelta(days=held - 1 - found["start"])).isoformat()
    elif abs(fees_now - fees_before) >= SAME_FEE and not (began and began > as_of - timedelta(days=59)):
        before = now = median(x[-NORMAL:]) * 30
        since = None
    else:
        return None
    before, now = round(before + fees_before, 6), round(now + fees_now, 6)
    return {"before": before, "now": now, "since": since} if abs(now - before) >= floor - 1e-12 else None
