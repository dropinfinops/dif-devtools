"""
Decision Tracking, the review page: every figure, label and sentence worked out here, ready to lay out. review.js only draws.

The page is a review. What needs a person comes first: a review date that came, spend that came back or ran over, a move
with no decision. Then every decision, one line each: where it stands in a word or two, one sentence from the bill, a year of
its cost with the decision marked, and its figure. A row opens to its evidence, so someone with no part in it can check
the figure: what was expected, what the bill said before and says now and from which days, the bill lines, who decided, and
the commit that holds the record. Last, how every figure is counted.

It's its own page, beside `page` (page.py), which Report Builder and Core read and which doesn't change here. Rows keep the
same ids, so the editor finds each row's block in the same `targets`. Nothing here holds a local path.

Saved, Avoided and On purpose are each their own figure and never add up to a total. An estimate is written with a `~`.
"""
import calendar
import math
import os
from collections import defaultdict
from datetime import date
from typing import Any, Dict, List, Optional, Tuple

from . import config, display
from . import decisions as dec
from .page import (EXAMPLE_WHY, MATERIAL_30D, MONTHS, Fmt, _bills, _fork, _lost, _rel, _short, _t, _where, day, flags,
                   no_decision, pick_example, slug)

SCHEMA = 2
SPARK_MONTHS = 12
BILL_LINES = 3
LOST = {dec.NOT_FOUND: "The block is gone from the code, so the bill can't be matched to it.",
        dec.UNREADABLE: "dif can't read this record file. Open it to fix it.",
        dec.DUPLICATE: "Another record file holds this block, so this one isn't counted."}
A_MONTH = [_t("a month", muted=True)]
Parts = List[Dict[str, Any]]


def long_day(value: str) -> str:
    return f"{day(value)}, {value[:4]}"


def plural(n: int, word: str, many: Optional[str] = None) -> str:
    return f"{n} {word if n == 1 else many or word + 's'}"


# ---------- a year of cost, word-sized ---------------------------------------------------------------------------------

def _month_keys(as_of: date) -> List[str]:
    keys, y, m = [], as_of.year, as_of.month
    for _ in range(SPARK_MONTHS):
        keys.append(f"{y:04d}-{m:02d}")
        y, m = (y - 1, 12) if m == 1 else (y, m - 1)
    return keys[::-1]


def spark(months: Dict[str, float], as_of: date, f: Fmt, mark: Optional[str] = None) -> Optional[Dict[str, Any]]:
    """The block's cost in each of the last twelve months, the decision marked where it falls. The newest month is drawn
    dashed while it's still filling. None when the bills hold nothing for the block."""
    if not months or not any(abs(v or 0) > 1e-9 for v in months.values()):
        return None
    keys = _month_keys(as_of)
    values = [round(months.get(k) or 0.0, 4) for k in keys]
    at = None
    if mark and mark[:7] in keys:
        y, m, d = int(mark[:4]), int(mark[5:7]), int(mark[8:10])
        at = round(keys.index(mark[:7]) + (d - 1) / calendar.monthrange(y, m)[1], 3)
    first, last = keys[0], keys[-1]
    span = f"{MONTHS[int(first[5:7]) - 1]} {first[:4]} – {MONTHS[int(last[5:7]) - 1]} {last[:4]}"
    aria = f"Cost each month, {span}: high {f.m(max(values))}, latest {f.m(values[-1])}." + (f" Decided {day(mark)}." if at is not None else "")
    return {"v": values, "mark": at, "part": as_of.day < calendar.monthrange(as_of.year, as_of.month)[1], "aria": aria}


def _sum_months(members: List[Dict[str, Any]]) -> Dict[str, float]:
    out: Dict[str, float] = defaultdict(float)
    for b in members:
        for k, v in (b.get("months") or {}).items():
            out[k] += v or 0.0
    return dict(out)


# ---------- a decision ---------------------------------------------------------------------------------------------------

def _impact(r: Dict[str, Any], f: Fmt) -> Tuple[Parts, Parts, Optional[float]]:
    """The figure at the right of a row, the words under it, and the gap (other side less now) when there is one. A block
    that stopped billing, or never billed, shows what it counts, not the whole gap."""
    kind, actual, other, est = r.get("kind"), r.get("actual_monthly"), r.get("instead_monthly"), bool(r.get("instead_est"))
    if _lost(r) or r.get("status") == dec.NOT_BILLED:
        return [_t("Not counted", muted=True)], [], None
    if actual is None:
        return [_t("Next bill", muted=True)], [], None
    if r.get("stopped"):
        counted = r.get("counted_monthly") or 0.0
        if counted > 0.004:
            return [_t(f.m(counted)), _t(" saved", word=True)], A_MONTH, None
        return [_t("Nothing to count", muted=True)], [], None
    if other is None:
        return [_t(f.m(actual))], A_MONTH, None
    if dec.same(actual, other):
        return [_t("Same")], [_t(f.m(actual) + " a month", muted=True)], 0.0
    gap = other - actual
    if gap > 0 and kind in ("saved", "avoided"):
        return [f.maybe(gap, kind == "avoided"), _t(f" {kind}", word=True)], A_MONTH, gap
    if gap < 0 and kind == "accepted":
        return [_t(f"+{f.m(-gap)}"), _t(" on purpose", word=True)], A_MONTH, gap
    if gap > 0:
        return [_t(f.m(gap)), _t(" less", word=True)], A_MONTH, gap
    return [_t(f"+{f.m(-gap)}"), _t(" more", word=True)], A_MONTH, gap


def verdict(r: Dict[str, Any]) -> Dict[str, str]:
    """Where the decision stands, in a word or two. The tone is attention only: due, worth a look, fine, or quiet."""
    status = r.get("status") or ""
    if _lost(r):
        return {"t": {dec.NOT_FOUND: "Gone from the code", dec.UNREADABLE: "Can't read the record"}.get(status, "Duplicate record"), "tone": "quiet"}
    if r.get("expired"):
        return {"t": "Expired", "tone": "due"}
    if status == dec.NOT_BILLED:
        return {"t": "Not on the bill", "tone": "quiet"}
    if r.get("stopped"):
        return {"t": "Stopped billing", "tone": "quiet"}
    if r.get("actual_monthly") is None:
        return {"t": "Waiting for the bill", "tone": "quiet"}
    if status == "Spend came back":
        return {"t": "Came back", "tone": "attn"}
    if status == "Over the estimate":
        return {"t": "Over the estimate", "tone": "attn"}
    if r.get("kind") == "accepted":
        return {"t": "As chosen", "tone": "good"}
    return {"t": "Holding", "tone": "good"}


def _on_bill(actual: float, f: Fmt) -> str:
    return "On the bill at no charge" if actual <= 1e-9 else f"{f.m(actual)} a month on the bill"


def say(r: Dict[str, Any], f: Fmt) -> Parts:
    """The row's one sentence: what the bill says about the decision, in the decision's own terms."""
    status, kind = r.get("status") or "", r.get("kind")
    actual, other, est, expected = r.get("actual_monthly"), r.get("instead_monthly"), bool(r.get("instead_est")), r.get("expected_monthly")
    if _lost(r):
        return [_t(LOST.get(status, status + "."))]
    if status == dec.NOT_BILLED:
        return [_t("No bill line for this block in the bills read, so nothing is counted.")]
    if r.get("stopped"):
        when = f"Stopped billing {day(r['stopped'])}" if r["stopped"] != r.get("date") else "Not billing since the decision"
        if "counts only" in status:
            return [_t(f"{when}. Counts only the change it expected, {f.m(r.get('counted_monthly'))} a month.")]
        return [_t(f"{when}, as decided.")] if "as decided" in status else [_t(f"{when}, so there's nothing to count.")]
    if actual is None:
        return [_t(status + ".")]
    if r.get("expired"):
        return [_t(f"The review was {day(r.get('review'))}. Reconfirm it to count the estimate again.")]
    if kind == "saved":
        if status == "Spend came back":
            return [_t(f"Back up to {f.m(actual)} a month, against {f.m(expected)} expected.")]
        held = r.get("months_held") or 0
        was = f", was {f.m(other)}" if other is not None else ""
        return [_t(f"{_on_bill(actual, f)}{was}." + (f" Holding {plural(held, 'month')}." if held else ""))]
    if kind == "avoided":
        if other is None:
            return [_t(f"{_on_bill(actual, f)}.")]
        return [_t(f"{_on_bill(actual, f)}. {_short(r.get('instead')) or 'The option not taken'} would be "), f.maybe(other, est), _t(".")]
    if status == "Over the estimate":
        return [_t(f"{f.m(actual)} a month, over the {f.m(expected)} expected.")]
    was = f", was {f.m(other)}" if other is not None and not dec.same(actual, other) else ""
    return [_t(f"{_on_bill(actual, f)}, as chosen{was}.")]


def _quantity(value: Optional[float]) -> str:
    value = value or 0.0
    if abs(value) >= 100:
        return f"{value:,.0f}"
    return f"{value:,.2f}".rstrip("0").rstrip(".") if abs(value) >= 1 else f"{value:.4g}"


def _rate(value: float, f: Fmt) -> str:
    """A unit price to four significant digits, since a cent's rounding would hide most of them."""
    if value >= 1:
        return f.exact(value)
    places = min(10, max(2, 3 - math.floor(math.log10(value))))
    return f.sym + display.fixed(value, places).rstrip("0").rstrip(".")


def bill_lines(block: Optional[Dict[str, Any]], f: Fmt) -> List[str]:
    """The block's largest bill lines in the window read: what was billed, how much of it, at what rate. A line with usage
    and no cost (a free tier, say) is still on the bill, so it's listed as no charge."""
    lines = [x for x in (block or {}).get("lines") or [] if abs(x.get("effective_cost") or 0) > 1e-9 or (x.get("quantity") or 0) > 0]
    out = []
    for x in sorted(lines, key=lambda x: (-abs(x.get("effective_cost") or 0), -(x.get("quantity") or 0)))[:BILL_LINES]:
        cost = x.get("effective_cost") or 0.0
        what = f"{x.get('usage_type')} · {_quantity(x.get('quantity'))} {x.get('unit') or ''}"
        if abs(cost) < 1e-9:
            out.append(" ".join(f"{what} · no charge".split()))
            continue
        rate = f" × {_rate(x['rate'], f)}" if (x.get("rate") or 0) > 0 and not x.get("monthly") else ""
        out.append(" ".join(f"{what}{rate} = {f.exact(cost)}".split()))
    return out


def _record(r: Dict[str, Any]) -> Parts:
    """The record file, by its place in the repo, and the commit that holds it."""
    try:
        name = os.path.relpath(r.get("path") or "", r.get("root") or "").replace(os.sep, "/")
    except ValueError:
        name = os.path.basename(r.get("path") or "")
    commit = r.get("commit")
    parts = [_t(name, cls="loc")]
    if not commit:
        parts.append(_t(" · not committed yet", cls="chk"))
    elif commit.get("changed"):
        parts.append(_t(f" · changed since commit {commit['sha']}, {day(commit['day'])}", cls="chk"))
    else:
        parts.append(_t(f" · commit {commit['sha']}, {day(commit['day'])}", muted=True))
    return parts


def evidence(r: Dict[str, Any], block: Optional[Dict[str, Any]], window: Dict[str, Any], f: Fmt) -> List[Dict[str, Any]]:
    """Everything the figure stands on, one line each."""
    fields = [{"k": "Why", "v": [_t(r.get("why") or "")]}]
    actual, other, est, base = r.get("actual_monthly"), r.get("instead_monthly"), bool(r.get("instead_est")), r.get("baseline_monthly")
    if r.get("instead"):
        value = other if other is not None else r.get("rejected_monthly")
        parts = [_t(f"{r['instead']} · ")] + ([f.maybe(value, est)] if value is not None else [])
        if est and r.get("instead_source"):
            parts.append(_t(" " + r["instead_source"], muted=True))
        fields.append({"k": "Instead of", "v": parts})
    if r.get("expected_monthly") is not None:
        fields.append({"k": "Expected", "v": [_t(f"{f.m(r['expected_monthly'])} a month"), _t(f" · when decided, {day(r.get('date'))}", muted=True)]})
    if base is not None and r.get("kind") in ("saved", "accepted"):
        fields.append({"k": "Before", "v": [_t(f"{f.m(base)} a month"), _t(f" · the bill before the decision, as recorded {day(r.get('date'))}", muted=True)]})
    if actual is not None and r.get("now_from"):
        days = r.get("now_days") or 0
        since = (date.fromisoformat(r["now_to"]) - date.fromisoformat(r["date"])).days if r.get("now_to") and r.get("date") else None
        which = f"the {plural(days, 'day')} since the decision" if since == days else f"the newest {plural(days, 'day')}"
        how = f"{day(r['now_from'])} – {day(r['now_to'])}" + (f", {which}, at a month's rate" if days < 30 else "")
        fields.append({"k": "Now", "v": [_t(f"{f.m(actual)} a month"), _t(f" · from the bill {how}", muted=True)]})
    lines = bill_lines(block, f)
    if lines:
        fields.append({"k": "Bill lines", "list": lines, "note": f"the 30 days read, {day(window.get('from'))} – {day(window.get('to'))}" if window.get("from") else ""})
    decided = [_t(f"{r.get('who') or 'Unknown'}, {day(r.get('date'))}")]
    after = [f"review {day(r.get('review'))}"] if r.get("review") else []
    if r.get("reconfirmed"):
        after.append(f"reconfirmed {day(r['reconfirmed'])}")
    if after:
        decided.append(_t(" · " + " · ".join(after), muted=True))
    fields.append({"k": "Decided", "v": decided})
    if r.get("path"):
        fields.append({"k": "Record", "v": _record(r)})
    return fields


def reason(r: Dict[str, Any]) -> Optional[str]:
    """Why a decision is waiting for a person, or None when it isn't."""
    if _lost(r):
        return None
    if r.get("expired"):
        return f"Estimate expired {day(r.get('review'))}"
    if r.get("due"):
        return f"Review due {day(r.get('review'))}"
    if r.get("status") == "Spend came back":
        return "Spend came back"
    if r.get("status") == "Over the estimate":
        return "Over the estimate"
    return None


def decided_row(r: Dict[str, Any], f: Fmt, block: Optional[Dict[str, Any]], window: Dict[str, Any], as_of: date) -> Tuple[Dict[str, Any], Optional[float]]:
    rid = "d-" + slug(f"{r.get('stack')}-{r.get('block')}")
    where = _where(r.get("file") or "", r.get("line")) or r.get("block") or ""
    meta = [_t(where, cls="loc"), _t(f"{r.get('who') or 'Unknown'}, {day(r.get('date'))}")]
    checks = flags(r, f)
    if checks:
        meta.append(_t("Check", cls="chk"))
    impact, compare, gap = _impact(r, f)
    actual, other, est = r.get("actual_monthly"), r.get("instead_monthly"), bool(r.get("instead_est"))
    label = "Before decision" if r.get("kind") == "saved" or not r.get("instead") else _short(r["instead"])
    # A block that stopped billing counts less than its whole gap, so its bars would claim more than the figure does.
    fork = None
    if gap is not None and actual is not None and other is not None and not r.get("stopped"):
        fork = _fork(r["kind"], actual, other, label, est, bool(r.get("expired")), f)
    why = reason(r)
    actions = []
    if not _lost(r):
        if why and why.startswith(("Review due", "Estimate expired")):
            actions += [{"act": "reconfirm", "label": "Still holds: reconfirm", "primary": True}, {"act": "change", "label": "Change"}]
        else:
            actions.append({"act": "change", "label": "Change", "primary": bool(why)})
        if r.get("key"):
            actions.append({"act": "open", "label": f"Open {where}", "link": True})
    quiet = actual is None or _lost(r) or r.get("status") == dec.NOT_BILLED
    uncounted = _lost(r) or r.get("status") == dec.NOT_BILLED or (bool(r.get("stopped")) and (r.get("counted_monthly") or 0) <= 0.004)
    row = {"id": rid, "title": r.get("what") or r.get("block") or "", "meta": meta, "verdict": verdict(r), "say": say(r, f),
           "spark": spark((block or {}).get("months") or {}, as_of, f, r.get("date")), "impact": impact, "compare": compare,
           "fork": fork, "flags": checks, "fields": evidence(r, block, window, f), "actions": actions,
           "expired": bool(r.get("expired")), "quiet": quiet}
    if why:
        row["reason"] = why
        if why.startswith("Estimate expired"):
            row["verdict"] = None   # the line above says it
    elif uncounted:
        row.update(compact=True, impact=[], compare=[])
    return row, gap


# ---------- moves with no decision -------------------------------------------------------------------------------------

def _place(b: Dict[str, Any], roots: Dict[str, str]) -> str:
    """The block's file within its stack; a file outside the stack is named by itself, so no folder above it shows."""
    rel = _rel(b, roots)
    return os.path.basename(b.get("file") or "") if rel.startswith("../") else rel


def move_row(b: Dict[str, Any], roots: Dict[str, str], f: Fmt, as_of: date) -> Tuple[Dict[str, Any], Dict[str, Any], str]:
    now, before = b.get("effective_30d") or 0.0, b.get("prior_30d") or 0.0
    where = _where(_place(b, roots), b.get("line"))
    rid = "m-" + slug(f"{b.get('stack')}-{b.get('address')}")
    row = {"id": rid, "none": True, "reason": "No decision · last 30 days", "title": b.get("name") or b.get("address"),
           "say": [_t(f"{f.m(now)} a month, was {f.m(before)} in the 30 days before. Nothing on record says why.")],
           "meta": [_t(where, cls="loc")], "spark": spark(b.get("months") or {}, as_of, f),
           "impact": [_t(f.signed(now - before))], "compare": A_MONTH,
           "fork": _fork("none", now, before, "Previous 30 days", False, False, f, none=True),
           "fields": [{"k": "Block", "list": [b.get("address")]}],
           "actions": [{"act": "decide", "label": "Decide", "primary": True}, {"act": "why", "label": "Why?", "link": True}]
           + ([{"act": "open", "label": f"Open {where}", "link": True}] if b.get("file") else [])}
    return row, {}, ""


def event_row(stack: str, last: str, members: List[Dict[str, Any]], f: Fmt, as_of: date) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    before = sum(b.get("prior_30d") or 0.0 for b in members)
    addresses = [b.get("address") for b in sorted(members, key=lambda b: -(b.get("prior_30d") or 0))]
    row = {"id": "e-" + slug(f"{stack}-{last}"), "none": True, "reason": "Stopped billing · no decision", "title": f"{stack} stopped billing",
           "say": [_t(f"{plural(len(members), 'block')} stopped billing {day(last)}, together. They billed {f.m(before)} in the 30 days before.")],
           "meta": [_t(f"{len(members)} blocks", cls="loc"), _t(f"last billed {day(last)}")], "spark": spark(_sum_months(members), as_of, f),
           "impact": [_t(f.signed(-before))], "compare": A_MONTH,
           "fork": _fork("none", 0.0, before, "Previous 30 days", False, False, f, none=True),
           "fields": [{"k": "Blocks", "list": addresses}], "actions": [{"act": "why", "label": "Why?", "link": True}]}
    return row, {}


# ---------- the page -----------------------------------------------------------------------------------------------------

def example_row(records: List[Dict[str, Any]], blocks: List[Dict[str, Any]], priced: Dict[str, Any], roots: Dict[str, str],
                f: Fmt, as_of: date) -> Optional[Tuple[Dict[str, Any], str]]:
    """A worked fork from the person's own usage, until there's a real Avoided on record."""
    best = pick_example(records, blocks, priced)
    if not best:
        return None
    gap, b, alt = best
    where = _where(_place(b, roots), b.get("line"))
    row = {"id": "x-" + slug(f"{b.get('stack')}-{b.get('address')}"), "open": True, "title": f"{alt['own_label']} instead of {alt['label']}",
           "verdict": {"t": "Example", "tone": "quiet"},
           "say": [_t(f"{f.m(alt['own_monthly'])} a month on {alt['own_label']}. {alt['label']} would be "), f.maybe(alt["monthly"], True), _t(".")],
           "meta": [_t(where, cls="loc")], "spark": spark(b.get("months") or {}, as_of, f),
           "impact": [f.maybe(gap, True), _t(" avoided", word=True)], "compare": A_MONTH,
           "fork": _fork("avoided", alt["own_monthly"], alt["monthly"], alt["label"], True, False, f),
           "fields": [{"k": "Why", "v": [_t(EXAMPLE_WHY)]},
                      {"k": "Instead of", "v": [_t(f"{alt['label']} · "), f.maybe(alt["monthly"], True), _t(" " + alt.get("source", ""), muted=True)]}],
           "actions": [{"act": "decide", "label": "Decide", "primary": True}, {"act": "open", "label": f"Open {where}", "link": True}]}
    window = alt.get("window") or {}
    note = f"your real usage, {day(window.get('from'))} – {day(window.get('to'))}, not recorded" if window.get("from") else "your real usage, not recorded"
    return row, note


def estimates_row(misses: List[float]) -> Dict[str, Any]:
    if not misses:
        return {"id": "estimates", "title": "Estimates", "impact": [_t("Not checked yet", muted=True)], "quiet": True,
                "say": [_t(f"Each decision's expected cost is checked against the bill once it has {dec.CHECK_DAYS} billed days.")]}
    typical = sum(abs(m) for m in misses) / len(misses)
    return {"id": "estimates", "title": "Estimates", "impact": [_t(f"±{typical:.0f}%")], "compare": [_t(f"typical miss, {len(misses)} checked", muted=True)],
            "dots": [round(m, 1) for m in misses], "say": [_t("Each decision's expected cost against the bill once it landed, one dot per decision.")]}


def lede(review: List[Dict[str, Any]], decided: List[Dict[str, Any]], next_review: Optional[str]) -> Parts:
    """The page in one sentence, what needs a person first, so the gist is in the first words."""
    if review:
        by: Dict[str, int] = defaultdict(int)
        for row in review:
            why = row.get("reason") or ""
            by["due" if why.startswith(("Review due", "Estimate expired")) else "none" if row.get("none") else "back"] += 1
        said = [plural(by["due"], "review") + " due" if by["due"] else "", f"{by['back']} came back or ran over" if by["back"] else "",
                f"{by['none']} moved with no decision" if by["none"] else ""]
        lead = [_t(f"{len(review)} to review", cls="lead"), _t(": " + ", ".join(s for s in said if s) + ".")]
    else:
        lead = [_t("Nothing to review.", cls="lead")]
    rows = decided + [r for r in review if not r.get("none")]
    if not rows:
        return lead + [_t(" No decisions yet. Press Decide on a block, and it lands here with what it changed.")]
    holding = sum(1 for r in rows if (r.get("verdict") or {}).get("t") in ("Holding", "As chosen"))
    waiting = sum(1 for r in rows if (r.get("verdict") or {}).get("t") == "Waiting for the bill")
    uncounted = sum(1 for r in rows if r.get("compact"))
    said = [f"{holding} {'is' if holding == 1 else 'are'} holding" if holding else "", f"{waiting} waiting for the bill" if waiting else "",
            f"{uncounted} not counted" if uncounted else ""]
    said = [x for x in said if x]
    if holding == len(rows):
        state = f" All {len(rows)} decisions are holding." if len(rows) > 1 else " The decision on record is holding."
    else:
        state = (f" Of {plural(len(rows), 'decision')}, " + ", ".join(said) + ".") if said else f" {plural(len(rows), 'decision')} on record."
    return lead + [_t(state)] + ([_t(f" Next review {day(next_review)}.")] if not review and next_review else [])


def method(records: List[Dict[str, Any]], providers: List[str], as_of: date) -> List[str]:
    """How every figure on the page is reached, short enough to read, exact enough to check."""
    notes = ["Saved: the bill since the decision against the bill before it, as a month's cost.",
             "Avoided (~): the option not taken, priced at the block's own usage from a dated list price. An estimate, counted until its review date.",
             "On purpose: a rise someone chose, counted while it's on the bill.",
             "The three are never added together. Each change on the bill counts for one decision: the one on its block.",
             "A block that stopped billing counts only the change its decision expected. A block the bills never held counts nothing."]
    notes.append(f"From {_bills(providers)}, through {long_day(as_of.isoformat())}. Computed by code, not a model.")
    return notes


def build(result: Dict[str, Any], blocks_doc: Dict[str, Any], document: Dict[str, Any], cfg: Dict[str, Any], as_of: date) -> Dict[str, Any]:
    """The review page, from today's check."""
    source = document.get("source") or {}
    f = Fmt(source.get("currency", "USD"))
    blocks = blocks_doc.get("blocks") or []
    window = blocks_doc.get("window") or {}
    by_key = {b.get("key"): b for b in blocks if b.get("key")}
    roots = {s.get("name"): os.path.abspath(s["root"]) for s in cfg.get("stacks", []) if s.get("root")}
    records = [r for r in result["records"] if r.get("kind") in dec.KINDS or r.get("unreadable")]

    waiting, decided, quiet = [], [], []
    for r in records:
        if r.get("unreadable"):
            continue
        row, gap = decided_row(r, f, by_key.get(r.get("key")), window, as_of)
        if row.get("reason"):
            waiting.append((r.get("review") or "", row))
        elif row.get("compact"):
            quiet.append(row)
        else:
            decided.append((1 if row["quiet"] else 0, -abs(gap or 0), row))
    decided_rows = [row for _, _, row in sorted(decided, key=lambda x: (x[0], x[1]))]

    threshold = float(cfg.get("materiality_30d", MATERIAL_30D))
    moves, _, _ = no_decision(blocks, records, roots, f, threshold, as_of,
                              move=lambda b, roots_, f_: move_row(b, roots_, f_, as_of),
                              event=lambda stack, last, members, f_: event_row(stack, last, members, f_, as_of))
    review_rows = [row for _, row in sorted(waiting, key=lambda x: x[0])] + moves
    if review_rows:
        review_rows[0] = dict(review_rows[0], open=True)   # the first one open: the review starts there
    priced = (config.read_json("prices.json", default={}) or {}).get("blocks") or {}
    shown = example_row(result["records"], blocks, priced, roots, f, as_of)

    upcoming = sorted(r["review"] for r in records if r.get("review") and not r.get("unreadable") and not _lost(r) and r["review"] > as_of.isoformat())
    next_review = upcoming[0] if upcoming else None
    totals = result["totals"]
    on_purpose = totals.get("accepted_monthly") or 0.0
    n = len(review_rows)
    strip = [{"key": "saved", "label": "Saved", "text": f.m(totals.get("saved_monthly")), "basis": "a month · on the bill", "href": "s-dec"},
             {"key": "avoided", "label": "Avoided", "text": "~" + f.m(totals.get("avoided_monthly")), "est": True, "basis": "a month · estimate", "href": "s-dec"},
             {"key": "accepted", "label": "On purpose", "text": ("+" if on_purpose > 0.004 else "") + f.m(on_purpose), "basis": "a month · chosen", "href": "s-dec"},
             {"key": "review", "label": "To review", "text": str(n), "dot": bool(n), "href": "s-review",
              "basis": "waiting for you" if n else (f"next review {day(next_review)}" if next_review else "all clear")}]
    sections = [{"id": "s-review", "title": "To review", "rows": review_rows,
                 "note": "a review date came, the bill moved, or nothing is on record" if review_rows else None,
                 "empty": None if review_rows else "Nothing to review." + (f" The next review is {day(next_review)}." if next_review else "")}]
    sections.append({"id": "s-dec", "title": "Decided", "rows": decided_rows,
                     "empty": None if decided_rows else "Nothing here counts on the bill yet." if quiet or any(not r.get("none") for r in review_rows)
                     else "Nothing decided yet. Press Decide on a block, and the decision lands here with what it changed."})
    if quiet:
        sections.append({"id": "s-quiet", "title": "Not counted", "note": "the bill has nothing to count for these · open one to see why", "rows": quiet})
    if shown:
        row, note = shown
        sections.append({"id": "g-example", "title": "What a fork looks like", "note": note, "rows": [row]})
    sections.append({"id": "s-method", "title": "How it's counted", "notes": method(records, source.get("providers") or ["AWS"], as_of),
                     "rows": [estimates_row(result.get("misses") or [])]})
    names = {"s-review": "To review", "s-dec": "Decided", "s-quiet": "Not counted", "g-example": "Example", "s-method": "How it's counted"}
    return {"schema": SCHEMA, "as_of": as_of.isoformat(), "currency": source.get("currency", "USD"),
            "head": {"title": "Decision Tracking", "line": f"Bill through {long_day(as_of.isoformat())} · {source.get('currency', 'USD')} · a month's cost",
                     "say": lede(review_rows, decided_rows + quiet, next_review), "pdf": True},
            "strip": strip, "sections": sections, "nav": [["s-answer", "Summary"]] + [[s["id"], names[s["id"]]] for s in sections],
            "foot": f"~ estimate. Everything else is from {_bills(source.get('providers') or ['AWS'])}."}
