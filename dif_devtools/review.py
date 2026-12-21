"""
Decision Tracking: every figure, label and sentence worked out here, ready to lay out. review.js only draws.

The page follows a decision's flow. To decide comes first: what moved with nothing on record, a saving that came back, a
cost over its estimate, a record to confirm. Each has one button, Decide or Change, and the biggest change comes first.
Then what's decided, newest first. What the bill can't count and how it's counted are folded away at the end.

A card's face holds only what its one action needs: what was decided, one picture, what that's worth a month, and when and
where. The picture is what could have been against what is when there's something to set against it, else a year of the
block's cost, and nothing at no charge. Nothing is said twice. Everything else is one click in: why, who made the call and
where the record is kept, where each figure comes from, the bill lines, and the year when the bars are the face, so someone with no
part in it can check them. Nothing here holds a local path.

It's its own page, beside `page` (page.py), which Your Cloud Spend, Report Builder and Core read and which doesn't change
here. Cards keep the rows' ids, so the editor finds each card's block in the same `targets`.

Saved, Avoided and On purpose are each their own figure and never add up to a total. An estimate is written with a `~`.
"""
import calendar
import math
import os
from collections import defaultdict
from datetime import date, timedelta
from typing import Any, Dict, List, Optional, Tuple

from . import display
from . import decisions as dec
from .page import MATERIAL_30D, MONTHS, Fmt, _bills, _lost, _rel, _t, _where, day, flags, held, no_decision, slug

SCHEMA = 5
SPARK_MONTHS = 12
BILL_LINES = 3
COULD, IS = "Could have been", "What is"
LOST = {dec.NOT_FOUND: "Gone from the code", dec.UNREADABLE: "Can't read the record"}
DRAFTED = "dif drafted this reason. Confirm or rewrite it."
Parts = List[Dict[str, Any]]


def long_day(value: str) -> str:
    return f"{day(value)}, {value[:4]}"


def span(start: Optional[str], end: Optional[str]) -> str:
    """Two days as a range: Nov 8–21 within a month, Oct 23 – Nov 21 across two."""
    if not start or not end:
        return ""
    if start[:7] == end[:7]:
        return f"{day(start)}–{int(end[8:10])}"
    return f"{day(start)} – {day(end)}"


def plural(n: int, word: str, many: Optional[str] = None) -> str:
    return f"{n} {word if n == 1 else many or word + 's'}"


def text(parts: Parts) -> str:
    return "".join(p["t"] for p in parts)


# ---------- a year of cost, and what a decision has saved so far -------------------------------------------------------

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
    when = f"{MONTHS[int(first[5:7]) - 1]} {first[:4]} – {MONTHS[int(last[5:7]) - 1]} {last[:4]}"
    aria = f"Cost each month, {when}: high {f.m(max(values))}, latest {f.m(values[-1])}." + (f" Decided {day(mark)}." if at is not None else "")
    return {"v": values, "mark": at, "part": as_of.day < calendar.monthrange(as_of.year, as_of.month)[1], "aria": aria}


def _sum_months(members: List[Dict[str, Any]]) -> Dict[str, float]:
    out: Dict[str, float] = defaultdict(float)
    for b in members:
        for k, v in (b.get("months") or {}).items():
            out[k] += v or 0.0
    return dict(out)


def full_months(decided: date, as_of: date) -> List[str]:
    """The whole calendar months after the decision's own month, through the last month the bill has complete."""
    last = as_of if as_of.day == calendar.monthrange(as_of.year, as_of.month)[1] else as_of.replace(day=1) - timedelta(days=1)
    y, m = (decided.year + 1, 1) if decided.month == 12 else (decided.year, decided.month + 1)
    keys = []
    while (y, m) <= (last.year, last.month):
        keys.append(f"{y:04d}-{m:02d}")
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return keys


def so_far(r: Dict[str, Any], block: Optional[Dict[str, Any]], as_of: date) -> Optional[Tuple[float, int, str]]:
    """What a Saved decision has saved on the bill: in each whole month since its own, the bill before against that month's
    bill, added up (a month that came back takes away). A block that stopped billing counts only the change it expected,
    as the monthly figure does. None until a whole month has been billed, and for any other kind: Avoided is an estimate."""
    other, counted = r.get("instead_monthly"), r.get("counted_monthly")
    if r.get("kind") != "saved" or not block or other is None or counted is None or counted <= 0.004 or not r.get("date"):
        return None
    keys = full_months(date.fromisoformat(r["date"]), as_of)
    if not keys:
        return None
    months = block.get("months") or {}
    cap = other - max(r.get("expected_monthly") or 0.0, 0.0) if r.get("stopped") else None
    total = sum(min(other - (months.get(k) or 0.0), cap) if cap is not None else other - (months.get(k) or 0.0) for k in keys)
    return round(total, 2), len(keys), keys[0]


def _faced(year: Optional[Dict[str, Any]], face: bool) -> Optional[Dict[str, Any]]:
    """One picture on each face: the two bars when there's something to set against what is, else a year of the block's
    cost. At no charge there's none (spark gives nothing), and a card the bill can't count keeps its year inside."""
    return dict(year, face=True) if year and face else year


def _foot(when: str, category: Optional[str], where: str, open_: bool) -> Dict[str, Any]:
    """When and where a card stands: the day decided, the FOCUS category (Compute, Networking...), the file and line."""
    return dict({"when": when, "where": where, "open": open_}, **({"service": category} if category else {}))


# ---------- a decision ---------------------------------------------------------------------------------------------------

def _quiet_line(r: Dict[str, Any], f: Fmt) -> Parts:
    """What the bill says when there's nothing to compare, in a few words: gone, never on it, stopped, not on it yet."""
    st = r.get("status") or ""
    if _lost(r):
        return [_t(LOST.get(st, "Duplicate record"))]
    if st == dec.NOT_BILLED:
        return [_t("Not on the bill")]
    if r.get("stopped"):
        when = f"Stopped billing {day(r['stopped'])}" if r["stopped"] != r.get("date") else "Not billing since the decision"
        if "counts only" in st:
            return [_t(f"{when}: {f.m(r.get('counted_monthly'))} a month counted")]
        return [_t(f"{when}, as decided")] if "as decided" in st else [_t(when)]
    return [_t(st)]


def bars(r: Dict[str, Any], f: Fmt) -> Optional[Dict[str, Any]]:
    """Could have been, against what is: two bars on one scale. A negative figure (a credit) is said in words, not drawn."""
    actual, other, est = r.get("actual_monthly"), r.get("instead_monthly"), bool(r.get("instead_est"))
    if actual is None or other is None or r.get("stopped") or _lost(r) or r.get("status") == dec.NOT_BILLED or dec.same(actual, other):
        return None
    if actual < 0 or other < 0:
        return None
    return {"rows": [{"k": COULD, "v": round(other, 6), "t": ("~" if est else "") + f.m(other), "est": est, "side": "could"},
                     {"k": IS, "v": round(actual, 6), "t": f.m(actual), "side": "is"}], "gap": "saved" if other > actual else "extra"}


def result(r: Dict[str, Any], f: Fmt) -> Tuple[Parts, str]:
    """What the decision is worth, in a few words, and its tone: the figure the card is for."""
    kind, actual, other, expected = r.get("kind"), r.get("actual_monthly"), r.get("instead_monthly"), r.get("expected_monthly")
    if _lost(r) or r.get("status") == dec.NOT_BILLED or actual is None:
        return _quiet_line(r, f), "quiet"
    if r.get("stopped"):
        return _quiet_line(r, f), "good" if (r.get("counted_monthly") or 0) > 0.004 else "quiet"
    if r.get("status") == "Spend came back":
        return [_t(f"Came back: {f.m(actual)} a month, {f.m(expected)} expected")], "attn"
    chosen = kind == "accepted"
    if other is None or dec.same(actual, other):
        if actual <= 1e-9:
            return [_t("No charge, as chosen" if chosen else "No charge")], "quiet"
        return [_t(f"{f.m(actual)} a month, " + ("as chosen" if chosen else "same as before"))], "quiet"
    gap = other - actual
    if kind == "avoided" and gap > 0:
        return [_t("Avoided "), f.maybe(gap, True), _t(" a month")], "good"
    if kind == "saved" and gap > 0:
        return [_t(f"Saved {f.m(gap)} a month", cls="b")], "good"
    if chosen and gap < 0:
        if r.get("status") == "Over the estimate":
            return [_t(f"+{f.m(-gap)} a month, over the {f.m(expected)} expected")], "attn"
        return [_t(f"+{f.m(-gap)} a month, on purpose")], "quiet"
    if gap > 0:
        return [_t(f"{f.m(gap)} a month less")], "quiet"
    return [_t(f"+{f.m(-gap)} a month")], "attn"


def _who(r: Dict[str, Any]) -> Dict[str, Any]:
    """Who made the call: the author of the commit that holds the record, as git keeps it; before it's committed, the name
    the record was written with."""
    commit = r.get("commit") or {}
    return {"name": commit.get("author") or r.get("who") or "Unknown", "recorded": r.get("who")}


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


def _record_name(r: Dict[str, Any]) -> str:
    try:
        return os.path.relpath(r.get("path") or "", r.get("root") or "").replace(os.sep, "/")
    except ValueError:
        return os.path.basename(r.get("path") or "")


def _who_kept(r: Dict[str, Any]) -> Parts:
    """Who made the call and where it's kept: the commit's author, the record file by its place in the repo, and the commit
    that holds it. The day it was decided is in the foot, so it isn't said again here."""
    who = _who(r)
    parts = [_t(who["name"])]
    if who["recorded"] and who["recorded"] != who["name"]:
        parts.append(_t(f" (recorded as {who['recorded']})", muted=True))
    if not r.get("path"):
        return parts
    parts += [_t(" · "), _t(_record_name(r), cls="loc")]
    commit = r.get("commit")
    if not commit:
        parts.append(_t(" · not committed yet", cls="chk"))
    elif commit.get("changed"):
        parts.append(_t(f" · changed since commit {commit['sha']}", cls="chk"))
    else:
        parts.append(_t(f" · commit {commit['sha']}" + (", signed" if commit.get("signed") else ""), muted=True))
    return parts


def _could_from(r: Dict[str, Any]) -> Parts:
    """Where the Could have been bar comes from, in the order decisions.instead_now picks it: the option not taken at today's
    usage and a dated list price, the option as recorded, or the bill before the decision."""
    what = r.get("instead") or "the option not taken"
    if r.get("instead_ratio") is not None and r.get("actual_monthly") is not None:
        return [_t(f"Could have been: {what} at today's usage"), _t(f", {r['instead_source']}" if r.get("instead_source") else "", muted=True)]
    if r.get("rejected_monthly") is not None:
        source = str(r.get("instead_source") or "")
        if source.startswith("Bill"):
            return [_t(f"Could have been: {what}"), _t(", the bill before the decision", muted=True)]
        return [_t(f"Could have been: {what}"), _t(f", {source}" if source else ", as recorded", muted=True)]
    return [_t("Could have been: the bill before the decision")]


def _is_from(r: Dict[str, Any]) -> Parts:
    rate = ", at a month's rate" if (r.get("now_days") or 0) < 30 else ""
    return [_t("What is: the bill"), _t(f", {span(r['now_from'], r.get('now_to'))}{rate}", muted=True)]


def figures(r: Dict[str, Any], f: Fmt, has_bars: bool, sofar: Optional[Tuple[float, int, str]]) -> List[Parts]:
    """Where the face's figures come from, one line each, without saying them again: the basis of each bar, or of the one
    figure on a card with nothing to compare. Then only figures the face doesn't hold: Expected when the card is under To
    decide because of it, the bill before for a block that's gone or stopped billing, and So far. Nothing at no charge."""
    rows: List[Parts] = []
    actual, base, expected = r.get("actual_monthly"), r.get("baseline_monthly"), r.get("expected_monthly")
    if has_bars:
        rows += [_could_from(r), _is_from(r)]
    elif r.get("stopped") or _lost(r) or r.get("status") == dec.NOT_BILLED:
        if base is not None and base > 0.004:
            rows.append([_t(f"Before: {f.m(base)} a month"), _t(", the bill before the decision", muted=True)])
        if r.get("stopped") and "counts only" in (r.get("status") or "") and expected is not None:
            rows.append([_t(f"Expected: {f.m(expected)} a month"), _t(", at the decision", muted=True)])
    elif actual is not None and actual > 1e-9 and r.get("now_from"):
        rows.append(_is_from(r))
    if r.get("status") in ("Spend came back", "Over the estimate") and expected is not None:
        rows.append([_t(f"Expected: {f.m(expected)} a month"), _t(", at the decision", muted=True)])
    if sofar:
        start = f"{MONTHS[int(sofar[2][5:7]) - 1]} {sofar[2][:4]}"
        rows.append([_t(f"So far: {f.m(sofar[0])}"), _t(f" · {plural(sofar[1], 'whole month')} since, from {start}", muted=True)])
    return rows


def evidence(r: Dict[str, Any], block: Optional[Dict[str, Any]], window: Dict[str, Any], f: Fmt, sofar: Optional[Tuple[float, int, str]],
             has_bars: bool = False) -> List[Dict[str, Any]]:
    """What the face stands on, each said once: why, who made the call and where it's kept, where the figures come from, the bill lines."""
    fields = []
    if r.get("why"):
        fields.append({"k": "Why", "v": [_t(r["why"])]})
    fields.append({"k": "Who", "v": _who_kept(r)})
    rows = figures(r, f, has_bars, sofar)
    if rows:
        fields.append({"k": "Figures", "rows": rows})
    lines = bill_lines(block, f)
    if lines:
        fields.append({"k": "Bill lines", "list": lines, "note": span(window.get("from"), window.get("to"))})
    return fields


def _notes(r: Dict[str, Any], f: Fmt) -> Parts:
    """A record a person should confirm, in a few words: a kind that points the other way, or a reason dif drafted."""
    out = []
    for line in flags(r, f):
        if line.startswith("Drafted by dif"):
            out.append(DRAFTED)
        elif "By direction this reads as " in line:
            out.append("Reads as " + line.split("By direction this reads as ", 1)[1])
    return [_t(" ".join(out))] if out else []


def reason(r: Dict[str, Any], f: Fmt) -> Optional[str]:
    """Why a decision is under To decide, or None when it isn't."""
    if _lost(r):
        return None
    if r.get("status") == "Spend came back":
        return "Spend came back"
    if r.get("status") == "Over the estimate":
        return "Over the estimate"
    if _notes(r, f):
        return "To confirm"
    return None


def stake(r: Dict[str, Any]) -> float:
    """How far a month a decision under To decide is off what it expected: the order To decide reads in."""
    if r.get("status") not in ("Spend came back", "Over the estimate"):
        return 0.0
    return max(0.0, (r.get("actual_monthly") or 0.0) - (r.get("expected_monthly") or 0.0))


def credit(title: str, where: str, r: Dict[str, Any], line: Parts, sofar: Optional[Tuple[float, int, str]], f: Fmt,
           providers: List[str]) -> Optional[str]:
    """One plain line to paste into a self-review, a brag document or a wins channel: what, where, when, the figure, who."""
    if r.get("kind") not in ("saved", "avoided") or not (r.get("counted_monthly") or 0) > 0.004:
        return None
    commit = r.get("commit") or {}
    ref = ", ".join(x for x in (where, f"commit {commit['sha']}" if commit.get("sha") else "", long_day(r["date"])) if x)
    figure = text(line) + (f" · {f.m(sofar[0])} so far, over {plural(sofar[1], 'whole month')}" if sofar else "")
    estimate = " (an estimate, from a dated list price)" if r.get("kind") == "avoided" else ""
    return f"{title.rstrip('.')} ({ref}). {figure} on {_bills(providers)}{estimate}. Decided by {_who(r)['name']}."


def card(r: Dict[str, Any], f: Fmt, block: Optional[Dict[str, Any]], window: Dict[str, Any], as_of: date, providers: List[str]) -> Dict[str, Any]:
    rid = "d-" + slug(f"{r.get('stack')}-{r.get('block')}")
    where = _where(r.get("file") or "", r.get("line")) or r.get("block") or ""
    sofar = so_far(r, block, as_of)
    line, tone = result(r, f)
    title = r.get("what") or r.get("block") or ""
    why = reason(r, f)
    lost = _lost(r)
    share = None if why else credit(title, where, r, line, sofar, f, providers)
    inside = [] if why or lost else [{"act": "change", "label": "Change"}]
    if share:
        inside.append({"act": "copy", "label": "Copy for review"})
    uncounted = lost or r.get("status") == dec.NOT_BILLED or (bool(r.get("stopped")) and (r.get("counted_monthly") or 0) <= 0.004)
    who = _who(r)
    service = r.get("service") or (block or {}).get("service") or ""
    category = (block or {}).get("service_category") or ""
    compact = bool(uncounted and not why)
    two = bars(r, f)
    out = {"id": rid, "date": r.get("date"), "title": title, "bars": two, "result": line, "tone": tone,
           "foot": _foot(day(r.get("date")), category, where, bool(r.get("key")) and not lost),
           "inside": inside, "fields": evidence(r, block, window, f, sofar, has_bars=two is not None),
           "spark": _faced(spark((block or {}).get("months") or {}, as_of, f, r.get("date")), two is None and not compact), "compact": compact,
           "search": " ".join([title, who["name"], r.get("who") or "", where, r.get("block") or "", r.get("why") or "", r.get("kind") or "",
                               text(line), r.get("stack") or "", service, category, why or ""]).lower()}
    if why:
        out.update(reason=why, action={"act": "change", "label": "Change"}, stake=stake(r))
        note = _notes(r, f)
        if note:
            out["note"] = note
    if share:
        out["credit"] = share
    return out


# ---------- moves with nothing on record -------------------------------------------------------------------------------

def _place(b: Dict[str, Any], roots: Dict[str, str]) -> str:
    """The block's file within its stack; a file outside the stack is named by itself, so no folder above it shows."""
    rel = _rel(b, roots)
    return os.path.basename(b.get("file") or "") if rel.startswith("../") else rel


def _move_bars(now: float, before: float, f: Fmt, labels: Tuple[str, str] = ("30 days before", "Last 30 days")) -> Optional[Dict[str, Any]]:
    if max(now, before) <= 0 or min(now, before) < 0 or dec.same(now, before):
        return None
    return {"rows": [{"k": labels[0], "v": round(before, 6), "t": f.m(before), "side": "could"},
                     {"k": labels[1], "v": round(now, 6), "t": f.m(now), "side": "is"}], "gap": "none"}


def move_card(b: Dict[str, Any], m: Dict[str, Any], roots: Dict[str, str], f: Fmt, as_of: date) -> Tuple[Dict[str, Any], Dict[str, Any], str]:
    """A move with no decision (moves.py): a month at the typical day before it began, against a month at last week's. A
    move by fees alone, or from older facts, is the last 30 days against the 30 before."""
    now, before, since = m["now"], m["before"], m.get("since")
    where = _where(_place(b, roots), b.get("line"))
    labels = (f"Before {day(since)}", "Now") if since else ("30 days before", "Last 30 days")
    two = _move_bars(now, before, f, labels)
    out = {"id": "m-" + slug(f"{b.get('stack')}-{b.get('address')}"), "none": True, "reason": "Moved with no decision", "stake": abs(now - before),
           "title": b.get("name") or b.get("address"), "bars": two, "tone": "due",
           "result": [_t(f"{'Up' if now > before else 'Down'} {f.m(abs(now - before))} a month")],
           "foot": _foot(day(since) if since else "", b.get("service_category"), where, bool(b.get("file"))), "fields": [],
           "spark": _faced(spark(b.get("months") or {}, as_of, f), two is None),
           "action": {"act": "decide", "label": "Decide"}, "inside": [{"act": "why", "label": "Why?"}],
           "search": " ".join([b.get("name") or "", b.get("address") or "", where, b.get("stack") or "", b.get("service") or "",
                               b.get("service_category") or "", "moved no decision"]).lower()}
    return out, {}, ""


def event_card(stack: str, last: str, members: List[Dict[str, Any]], f: Fmt, as_of: date) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    before = sum(b.get("prior_30d") or 0.0 for b in members)
    addresses = [b.get("address") for b in sorted(members, key=lambda b: -(b.get("prior_30d") or 0))]
    two = _move_bars(0.0, before, f)
    out = {"id": "e-" + slug(f"{stack}-{last}"), "none": True, "reason": "Stopped billing with no decision", "stake": before,
           "title": f"{stack} stopped billing", "bars": two, "tone": "due",
           "result": [_t(f"{plural(len(members), 'block')} on {day(last)} · {f.m(before)} the 30 days before")],
           "foot": {"when": "", "where": plural(len(members), "block"), "open": False}, "fields": [{"k": "Blocks", "list": addresses}],
           "spark": _faced(spark(_sum_months(members), as_of, f), two is None), "action": {"act": "why", "label": "Why?"}, "inside": [],
           "search": " ".join([stack, "stopped billing", "no decision"] + [a or "" for a in addresses] + [b.get("service") or "" for b in members]).lower()}
    return out, {}


# ---------- the page -----------------------------------------------------------------------------------------------------

def lede(totals: Dict[str, float], look: int, decided: int, f: Fmt) -> Parts:
    """The page in one sentence: what's to decide, how many are decided, then what they're worth ("a month" said once)."""
    saved, avoided, chosen = totals.get("saved_monthly") or 0.0, totals.get("avoided_monthly") or 0.0, totals.get("accepted_monthly") or 0.0
    said: Parts = [_t(f"{look} to decide. ")] if look else []
    clauses = [(fig, label) for fig, label, value in ((_t(f.m(saved)), "saved", saved), (f.maybe(avoided, True), "avoided", avoided),
                                                        (_t(f.m(chosen)), "on purpose", chosen)) if value > 0.004]
    if clauses:
        said.append(_t(f"{decided} decided: "))
        for i, (fig, label) in enumerate(clauses):
            said += [_t(", ")] if i else []
            said += [fig, _t((" a month " if i == 0 else " ") + label)]
        said.append(_t("."))
    elif decided:
        said.append(_t(f"{decided} decided. None has changed the bill yet."))
    else:
        said.append(_t("No decisions yet." if look else "No decisions yet. Press Decide on a block in your code."))
    return said


def notes(misses: List[float]) -> List[str]:
    """How every figure is reached, short enough to read, exact enough to check."""
    checked = (f"Expected costs have landed within ±{sum(abs(m) for m in misses) / len(misses):.0f}% of the bill on average, {len(misses)} checked."
               if misses else f"Each expected cost is checked against the bill once its decision has {dec.CHECK_DAYS} billed days.")
    return ["Could have been: the bill before the decision, or the option not taken at the block's own usage and a dated list price (~ marks an estimate).",
            "What is: the bill since the decision, at a month's rate. So far: the bill before against each whole month since, for Saved only.",
            "Saved, Avoided and On purpose are never added together. Each change on the bill counts for one decision, the one on its block.",
            "Who: the author of the commit that holds the record. " + checked]


def build(result_: Dict[str, Any], blocks_doc: Dict[str, Any], document: Dict[str, Any], cfg: Dict[str, Any], as_of: date) -> Dict[str, Any]:
    """The page, from today's check."""
    source = document.get("source") or {}
    providers = source.get("providers") or ["AWS"]
    f = Fmt(source.get("currency", "USD"))
    blocks = blocks_doc.get("blocks") or []
    window = blocks_doc.get("window") or {}
    by_key = {b.get("key"): b for b in blocks if b.get("key")}
    roots = {s.get("name"): os.path.abspath(s["root"]) for s in cfg.get("stacks", []) if s.get("root")}
    records = [r for r in result_["records"] if r.get("kind") in dec.KINDS or r.get("unreadable")]

    look, log, quiet = [], [], []
    for r in records:
        if r.get("unreadable"):
            continue
        c = card(r, f, by_key.get(r.get("key")), window, as_of, providers)
        (look if c.get("reason") else quiet if c["compact"] else log).append(c)
    threshold = float(cfg.get("materiality_30d", MATERIAL_30D))
    moves, _, _ = no_decision(blocks, records, roots, f, threshold, as_of,
                              move=lambda b, m, roots_, f_: move_card(b, m, roots_, f_, as_of),
                              event=lambda stack, last, members, f_: event_card(stack, last, members, f_, as_of),
                              days_held=held(blocks_doc))
    look += moves
    look.sort(key=lambda c: (-(c.get("stake") or 0.0), c.get("date") or ""))
    log.sort(key=lambda c: c.get("date") or "", reverse=True)
    quiet.sort(key=lambda c: c.get("date") or "", reverse=True)

    decided = len(log) + len(quiet) + sum(1 for c in look if not c.get("none"))
    sections = []
    if look:
        sections.append({"id": "s-look", "title": "To decide", "rows": look})
    sections.append({"id": "s-log", "title": "Decided", "rows": log,
                     "empty": None if log else "Nothing here counts on the bill yet." if decided else "No decisions yet. Press Decide on a block, and it lands here."})
    if quiet:
        sections.append({"id": "s-quiet", "title": f"Not counted · {len(quiet)}", "rows": quiet, "fold": True})
    sections.append({"id": "s-how", "title": "How it's counted", "fold": True, "notes": notes(result_.get("misses") or [])})
    bills = _bills(providers)
    return {"schema": SCHEMA, "as_of": as_of.isoformat(), "currency": source.get("currency", "USD"),
            "head": {"title": "Decision Tracking", "say": lede(result_["totals"], len(look), decided, f), "pdf": True,
                     "filter": decided + len(moves) > 3},
            "sections": sections, "nav": [],
            "foot": f"~ estimate · {bills[4:] if bills.startswith('the ') else bills} · computed by code, not a model"}
