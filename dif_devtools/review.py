"""
Decision Tracking: every figure, label and sentence worked out here, ready to lay out. review.js only draws.

One card per decision, newest first, and each answers the same questions in the same order: when, who made the call, what
was decided, what could have been against what is, and what that's worth (a month, and so far). The person's own reason
sits under it, and the card opens to its evidence, so someone with no part in it can check the figure: what was expected,
the bill before and now and the days read, the bill lines, a year of the block's cost, and the commit that holds the record.
What needs a person (a review date that came, spend that came back, a cost that moved with nothing on record) comes first;
what the bill can't count is folded away at the end. Nothing here holds a local path.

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

from . import config, display
from . import decisions as dec
from .page import (EXAMPLE_WHY, MATERIAL_30D, MONTHS, Fmt, _bills, _lost, _rel, _short, _t, _where, day, flags, no_decision,
                   pick_example, slug)

SCHEMA = 3
SPARK_MONTHS = 12
BILL_LINES = 3
COULD, IS = "Could have been", "What is"
LOST = {dec.NOT_FOUND: "The block is gone from the code, so the bill can't be matched to it.",
        dec.UNREADABLE: "dif can't read this record file. Open it to fix it.",
        dec.DUPLICATE: "Another record file holds this block, so this one isn't counted."}
Parts = List[Dict[str, Any]]


def long_day(value: str) -> str:
    return f"{day(value)}, {value[:4]}"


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
    span = f"{MONTHS[int(first[5:7]) - 1]} {first[:4]} – {MONTHS[int(last[5:7]) - 1]} {last[:4]}"
    aria = f"Cost each month, {span}: high {f.m(max(values))}, latest {f.m(values[-1])}." + (f" Decided {day(mark)}." if at is not None else "")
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


# ---------- a decision ---------------------------------------------------------------------------------------------------

def _on_bill(actual: float, f: Fmt) -> str:
    return "On the bill at no charge" if actual <= 1e-9 else f"{f.m(actual)} a month on the bill"


def status(r: Dict[str, Any]) -> Dict[str, str]:
    """Where the decision stands, in a few quiet words. The tone is attention only: due, worth a look, fine, or quiet."""
    st = r.get("status") or ""
    if _lost(r):
        return {"t": {dec.NOT_FOUND: "Gone from the code", dec.UNREADABLE: "Can't read the record"}.get(st, "Duplicate record"), "tone": "quiet"}
    if r.get("expired"):
        return {"t": "Expired", "tone": "due"}
    if st == dec.NOT_BILLED:
        return {"t": "Not on the bill", "tone": "quiet"}
    if r.get("stopped"):
        return {"t": "Stopped billing", "tone": "quiet"}
    if r.get("actual_monthly") is None:
        return {"t": "Waiting for the bill", "tone": "quiet"}
    if st == "Spend came back":
        return {"t": "Came back", "tone": "attn"}
    if st == "Over the estimate":
        return {"t": "Over the estimate", "tone": "attn"}
    if r.get("kind") == "accepted":
        return {"t": "As chosen", "tone": "good"}
    held = r.get("months_held") or 0
    return {"t": f"Holding {plural(held, 'month')}" if held else "Holding", "tone": "good"}


def _quiet_line(r: Dict[str, Any], f: Fmt) -> Parts:
    """What the bill says when there's nothing to compare: never on it, gone, stopped, not on it yet."""
    st = r.get("status") or ""
    if _lost(r):
        return [_t(LOST.get(st, st + "."))]
    if st == dec.NOT_BILLED:
        return [_t("No bill line for this block in the bills read, so nothing is counted.")]
    if r.get("stopped"):
        when = f"Stopped billing {day(r['stopped'])}" if r["stopped"] != r.get("date") else "Not billing since the decision"
        if "counts only" in st:
            return [_t(f"{when}. Counts only the change it expected: {f.m(r.get('counted_monthly'))} a month.")]
        return [_t(f"{when}, as decided.")] if "as decided" in st else [_t(f"{when}, so there's nothing to count.")]
    return [_t(st + ".")]


def bars(r: Dict[str, Any], f: Fmt) -> Optional[Dict[str, Any]]:
    """Could have been, against what is: two bars on one scale, the option not taken named beside its figure."""
    actual, other, est = r.get("actual_monthly"), r.get("instead_monthly"), bool(r.get("instead_est"))
    if actual is None or other is None or r.get("stopped") or _lost(r) or r.get("status") == dec.NOT_BILLED or dec.same(actual, other):
        return None
    label = _short(r.get("instead")) or "the bill before the decision"
    note = label + (f" · {r['instead_source']}" if est and r.get("instead_source") else "")
    gap = "expired" if r.get("expired") else "saved" if other > actual else "extra"
    return {"rows": [{"k": COULD, "v": round(other, 6), "t": ("~" if est else "") + f.m(other) + " a month", "note": note, "est": est, "side": "could"},
                     {"k": IS, "v": round(actual, 6), "t": f.m(actual) + " a month", "side": "is"}], "gap": gap}


def result(r: Dict[str, Any], f: Fmt, sofar: Optional[Tuple[float, int, str]]) -> Tuple[Parts, str]:
    """What the decision is worth, in one line, and its tone: the figure the card is for."""
    kind, actual, other, expected = r.get("kind"), r.get("actual_monthly"), r.get("instead_monthly"), r.get("expected_monthly")
    if _lost(r) or r.get("status") == dec.NOT_BILLED or actual is None:
        return _quiet_line(r, f), "quiet"
    if r.get("stopped"):
        line = _quiet_line(r, f)
        if sofar:
            line.append(_t(f" {f.m(sofar[0])} so far, over {plural(sofar[1], 'whole month')}.", muted=True))
        return line, "good" if (r.get("counted_monthly") or 0) > 0.004 else "quiet"
    if r.get("expired"):
        return [_t(f"Estimate expired {day(r.get('review'))}. Reconfirm it to count it again.")], "due"
    if r.get("status") == "Spend came back":
        return [_t(f"Came back: {f.m(actual)} a month, against {f.m(expected)} expected.")], "attn"
    if other is None or dec.same(actual, other):
        if actual <= 1e-9:
            return [_t("On the bill at no charge" + (", as chosen." if kind == "accepted" else "."))], "quiet"
        return [_t(f"Same cost as before: {f.m(actual)} a month" + (", as chosen." if kind == "accepted" else "."))], "quiet"
    gap = other - actual
    if kind == "avoided" and gap > 0:
        return [_t("Avoided "), f.maybe(gap, True), _t(" a month.")], "good"
    if kind == "saved" and gap > 0:
        line = [_t(f"Saved {f.m(gap)} a month", cls="b")]
        if sofar:
            line.append(_t(f" · {f.m(sofar[0])} so far, over {plural(sofar[1], 'whole month')}"))
        return line + [_t(".")], "good"
    if kind == "accepted" and gap < 0:
        over = r.get("status") == "Over the estimate"
        return [_t(f"+{f.m(-gap)} a month, on purpose" + (f", over the {f.m(expected)} expected." if over else "."))], "attn" if over else "quiet"
    if gap > 0:
        return [_t(f"{f.m(gap)} a month less than before.")], "quiet"
    return [_t(f"+{f.m(-gap)} a month more than before.")], "attn"


def _who(r: Dict[str, Any]) -> Dict[str, Any]:
    """Who made the call: the author of the commit that holds the record, as git keeps it; before it's committed, the name
    the record was written with."""
    commit = r.get("commit") or {}
    name = commit.get("author") or r.get("who") or "Unknown"
    words = [w for w in name.replace(".", " ").replace("-", " ").split() if w]
    initials = "".join(w[0] for w in words[:2]).upper() or "?"
    return {"name": name, "initials": initials, "signed": bool(commit.get("signed")), "recorded": r.get("who")}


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


def _record(r: Dict[str, Any]) -> Parts:
    """The record file, by its place in the repo, and the commit that holds it."""
    commit = r.get("commit")
    parts = [_t(_record_name(r), cls="loc")]
    if not commit:
        parts.append(_t(" · not committed yet", cls="chk"))
    elif commit.get("changed"):
        parts.append(_t(f" · changed since commit {commit['sha']}, {day(commit['day'])}", cls="chk"))
    else:
        parts.append(_t(f" · commit {commit['sha']}, {day(commit['day'])}" + (", signed" if commit.get("signed") else ""), muted=True))
    return parts


def evidence(r: Dict[str, Any], block: Optional[Dict[str, Any]], window: Dict[str, Any], f: Fmt, sofar: Optional[Tuple[float, int, str]]) -> List[Dict[str, Any]]:
    """Everything the figures stand on, one line each."""
    fields = []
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
    if sofar:
        start = f"{MONTHS[int(sofar[2][5:7]) - 1]} {sofar[2][:4]}"
        fields.append({"k": "So far", "v": [_t(f.m(sofar[0])), _t(f" · the bill before against each of {plural(sofar[1], 'whole month')} since, from {start}", muted=True)]})
    lines = bill_lines(block, f)
    if lines:
        fields.append({"k": "Bill lines", "list": lines, "note": f"the 30 days read, {day(window.get('from'))} – {day(window.get('to'))}" if window.get("from") else ""})
    who = _who(r)
    decided = [_t(f"{who['name']}, {day(r.get('date'))}")]
    after = []
    if who["recorded"] and who["recorded"] != who["name"]:
        after.append(f"recorded as {who['recorded']}")
    if r.get("review"):
        after.append(f"review {day(r.get('review'))}")
    if r.get("reconfirmed"):
        after.append(f"reconfirmed {day(r['reconfirmed'])}")
    if after:
        decided.append(_t(" · " + " · ".join(after), muted=True))
    fields.append({"k": "Decided", "v": decided})
    if r.get("path"):
        fields.append({"k": "Record", "v": _record(r)})
    return fields


def reason(r: Dict[str, Any]) -> Optional[str]:
    """Why a decision needs a look, or None when it doesn't."""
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


def credit(title: str, where: str, r: Dict[str, Any], line: Parts, providers: List[str]) -> Optional[str]:
    """One plain line to paste into a self-review, a brag document or a wins channel: what, where, when, the figure, who."""
    if r.get("kind") not in ("saved", "avoided") or not (r.get("counted_monthly") or 0) > 0.004 or r.get("expired"):
        return None
    commit = r.get("commit") or {}
    ref = ", ".join(x for x in (where, f"commit {commit['sha']}" if commit.get("sha") else "", long_day(r["date"])) if x)
    figure = text(line).rstrip(".")
    estimate = " (an estimate, from a dated list price)" if r.get("kind") == "avoided" else ""
    return f"{title.rstrip('.')} ({ref}). {figure} on {_bills(providers)}{estimate}. Decided by {_who(r)['name']}."


def card(r: Dict[str, Any], f: Fmt, block: Optional[Dict[str, Any]], window: Dict[str, Any], as_of: date, providers: List[str]) -> Dict[str, Any]:
    rid = "d-" + slug(f"{r.get('stack')}-{r.get('block')}")
    where = _where(r.get("file") or "", r.get("line")) or r.get("block") or ""
    sofar = so_far(r, block, as_of)
    line, tone = result(r, f, sofar)
    checks = flags(r, f)
    title = r.get("what") or r.get("block") or ""
    why = reason(r)
    commit = r.get("commit") or {}
    meta = [_t(where, cls="loc")]
    if commit.get("sha") and commit.get("changed"):
        meta.append(_t(f"changed since commit {commit['sha']}", cls="chk"))
    elif commit.get("sha"):
        meta.append(_t(f"commit {commit['sha']}" + (" · signed" if commit.get("signed") else ""), cls="loc"))
    else:
        meta.append(_t("not committed yet", cls="chk"))
    if checks:
        meta.append(_t("Check", cls="chk"))
    actions = []
    if not _lost(r):
        if why and why.startswith(("Review due", "Estimate expired")):
            actions += [{"act": "reconfirm", "label": "Still holds: reconfirm", "primary": True}, {"act": "change", "label": "Change"}]
        else:
            actions.append({"act": "change", "label": "Change", "primary": bool(why)})
        if r.get("key"):
            actions.append({"act": "open", "label": f"Open {where}", "link": True})
    share = credit(title, where, r, line, providers)
    if share:
        actions.append({"act": "copy", "label": "Copy for your review", "link": True})
    uncounted = _lost(r) or r.get("status") == dec.NOT_BILLED or (bool(r.get("stopped")) and (r.get("counted_monthly") or 0) <= 0.004)
    who = _who(r)
    out = {"id": rid, "when": day(r.get("date")), "date": r.get("date"), "who": who, "status": status(r), "title": title,
           "bars": bars(r, f), "result": line, "tone": tone, "quote": r.get("why") or "", "drafted": r.get("why_by") == "dif",
           "flags": checks, "meta": meta, "fields": evidence(r, block, window, f, sofar),
           "spark": spark((block or {}).get("months") or {}, as_of, f, r.get("date")), "actions": actions,
           "expired": bool(r.get("expired")), "compact": bool(uncounted and not why),
           "search": " ".join([title, who["name"], r.get("who") or "", where, r.get("block") or "", r.get("why") or "", r.get("kind") or "",
                               status(r)["t"], r.get("stack") or ""]).lower()}
    if why:
        out["reason"] = why
    if share:
        out["credit"] = share
    return out


# ---------- moves with nothing on record -------------------------------------------------------------------------------

def _place(b: Dict[str, Any], roots: Dict[str, str]) -> str:
    """The block's file within its stack; a file outside the stack is named by itself, so no folder above it shows."""
    rel = _rel(b, roots)
    return os.path.basename(b.get("file") or "") if rel.startswith("../") else rel


def _move_bars(now: float, before: float, f: Fmt) -> Optional[Dict[str, Any]]:
    if max(now, before) <= 0 or dec.same(now, before):
        return None
    return {"rows": [{"k": "30 days before", "v": round(before, 6), "t": f.m(before) + " a month", "side": "could"},
                     {"k": "Last 30 days", "v": round(now, 6), "t": f.m(now) + " a month", "side": "is"}], "gap": "none"}


def move_card(b: Dict[str, Any], roots: Dict[str, str], f: Fmt, as_of: date) -> Tuple[Dict[str, Any], Dict[str, Any], str]:
    now, before = b.get("effective_30d") or 0.0, b.get("prior_30d") or 0.0
    where = _where(_place(b, roots), b.get("line"))
    up = now > before
    out = {"id": "m-" + slug(f"{b.get('stack')}-{b.get('address')}"), "none": True, "reason": "Moved with no decision",
           "title": b.get("name") or b.get("address"),
           "bars": _move_bars(now, before, f), "tone": "due",
           "result": [_t(f"{'Up' if up else 'Down'} {f.m(abs(now - before))} a month, with nothing on record to say why.")],
           "meta": [_t(where, cls="loc"), _t(b.get("address") or "", cls="loc")], "fields": [],
           "spark": spark(b.get("months") or {}, as_of, f),
           "actions": [{"act": "decide", "label": "Decide", "primary": True}, {"act": "why", "label": "Why?", "link": True}]
           + ([{"act": "open", "label": f"Open {where}", "link": True}] if b.get("file") else []),
           "search": " ".join([b.get("name") or "", b.get("address") or "", where, b.get("stack") or "", "no decision"]).lower()}
    return out, {}, ""


def event_card(stack: str, last: str, members: List[Dict[str, Any]], f: Fmt, as_of: date) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    before = sum(b.get("prior_30d") or 0.0 for b in members)
    addresses = [b.get("address") for b in sorted(members, key=lambda b: -(b.get("prior_30d") or 0))]
    out = {"id": "e-" + slug(f"{stack}-{last}"), "none": True, "reason": "Stopped billing with no decision",
           "title": f"{stack} stopped billing", "bars": _move_bars(0.0, before, f), "tone": "due",
           "result": [_t(f"{plural(len(members), 'block')} stopped billing {day(last)}, together. They billed {f.m(before)} in the 30 days before.")],
           "meta": [_t(f"{len(members)} blocks", cls="loc")], "fields": [{"k": "Blocks", "list": addresses}],
           "spark": spark(_sum_months(members), as_of, f), "actions": [{"act": "why", "label": "Why?", "link": True}],
           "search": " ".join([stack, "stopped billing", "no decision"] + [a or "" for a in addresses]).lower()}
    return out, {}


def example_card(records: List[Dict[str, Any]], blocks: List[Dict[str, Any]], priced: Dict[str, Any], roots: Dict[str, str],
                 f: Fmt, as_of: date) -> Optional[Dict[str, Any]]:
    """An option dif priced from the person's own usage, until there's a real Avoided on record."""
    best = pick_example(records, blocks, priced)
    if not best:
        return None
    gap, b, alt = best
    where = _where(_place(b, roots), b.get("line"))
    window = alt.get("window") or {}
    used = f"your real usage, {day(window.get('from'))} – {day(window.get('to'))}" if window.get("from") else "your real usage"
    return {"id": "x-" + slug(f"{b.get('stack')}-{b.get('address')}"), "when": "Not decided", "title": f"{alt['own_label']} instead of {alt['label']}",
            "status": {"t": "Example", "tone": "quiet"}, "tone": "good",
            "bars": {"rows": [{"k": COULD, "v": alt["monthly"], "t": "~" + f.m(alt["monthly"]) + " a month", "note": f"{alt['label']} · {alt.get('source', '')}",
                               "est": True, "side": "could"},
                              {"k": IS, "v": alt["own_monthly"], "t": f.m(alt["own_monthly"]) + " a month", "note": alt["own_label"], "side": "is"}], "gap": "saved"},
            "result": [_t("Would be recorded as Avoided "), f.maybe(gap, True), _t(f" a month, priced from {used}.")],
            "quote": EXAMPLE_WHY, "meta": [_t(where, cls="loc")], "fields": [], "spark": spark(b.get("months") or {}, as_of, f),
            "actions": [{"act": "decide", "label": "Decide", "primary": True}, {"act": "open", "label": f"Open {where}", "link": True}],
            "search": " ".join([alt["own_label"], alt["label"], where, b.get("address") or ""]).lower()}


# ---------- the page -----------------------------------------------------------------------------------------------------

def lede(totals: Dict[str, float], sofar: float, look: int, decided: int, next_review: Optional[str], f: Fmt) -> Parts:
    """The page in one sentence: what the decisions are worth on the bill, then whether anything needs a look."""
    saved, avoided, chosen = totals.get("saved_monthly") or 0.0, totals.get("avoided_monthly") or 0.0, totals.get("accepted_monthly") or 0.0
    clauses: List[Parts] = []
    if saved > 0.004:
        clauses.append([_t(f"save {f.m(saved)} a month on the bill")] + ([_t(f" ({f.m(sofar)} so far)")] if sofar > 0.004 else []))
    if avoided > 0.004:
        clauses.append([_t("avoid "), f.maybe(avoided, True), _t(" a month")])
    if chosen > 0.004:
        clauses.append([_t(f"add {f.m(chosen)} a month on purpose")])
    said: Parts = []
    if clauses:
        said = [_t("Your decisions ")]
        for i, c in enumerate(clauses):
            if i:
                said.append(_t(" and " if len(clauses) == 2 else ", and " if i == len(clauses) - 1 else ", "))
            said += c
        said.append(_t("."))
    elif decided:
        said = [_t(f"{plural(decided, 'decision')} on record; none has changed the bill yet.")]
    else:
        said = [_t("No decisions yet. Press Decide on a block, and it lands here: what could have been, what is, when, and who made the call.")]
    if look:
        said.append(_t(" " + plural(look, 'thing needs', 'things need').replace(" ", "\u00a0", 1) + " a look."))
    elif decided and next_review:
        said.append(_t(f" Nothing needs a look; the next review is {day(next_review)}."))
    return said


def notes(misses: List[float], providers: List[str], as_of: date) -> List[str]:
    """How every figure is reached, short enough to read, exact enough to check."""
    checked = (f"Expected costs have landed within ±{sum(abs(m) for m in misses) / len(misses):.0f}% of the bill on average, {len(misses)} checked."
               if misses else f"Each expected cost is checked against the bill once its decision has {dec.CHECK_DAYS} billed days.")
    return ["Could have been: the bill before the decision, or the option not taken priced at the block's own usage from a dated list price (~, an estimate).",
            "What is: the bill since the decision, at a month's rate. So far: the bill before against each whole month since, for Saved only.",
            "Saved, Avoided and On purpose are never added together, and each change on the bill counts for one decision: the one on its block.",
            "Who: the author of the commit that holds the record. " + checked,
            f"From {_bills(providers)}, through {long_day(as_of.isoformat())}. Computed by code, not a model."]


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

    look, log, quiet, sofar_total = [], [], [], 0.0
    for r in records:
        if r.get("unreadable"):
            continue
        c = card(r, f, by_key.get(r.get("key")), window, as_of, providers)
        sf = so_far(r, by_key.get(r.get("key")), as_of)
        sofar_total += sf[0] if sf else 0.0
        (look if c.get("reason") else quiet if c["compact"] else log).append(c)
    look.sort(key=lambda c: c.get("date") or "")
    log.sort(key=lambda c: c.get("date") or "", reverse=True)
    quiet.sort(key=lambda c: c.get("date") or "", reverse=True)
    threshold = float(cfg.get("materiality_30d", MATERIAL_30D))
    moves, _, _ = no_decision(blocks, records, roots, f, threshold, as_of,
                              move=lambda b, roots_, f_: move_card(b, roots_, f_, as_of),
                              event=lambda stack, last, members, f_: event_card(stack, last, members, f_, as_of))
    look += moves
    if look:
        look[0] = dict(look[0], open=True)   # the first one open: the review starts there
    priced = (config.read_json("prices.json", default={}) or {}).get("blocks") or {}
    shown = example_card(result_["records"], blocks, priced, roots, f, as_of)

    upcoming = sorted(r["review"] for r in records if r.get("review") and not r.get("unreadable") and not _lost(r) and r["review"] > as_of.isoformat())
    decided = len(log) + len(quiet) + sum(1 for c in look if not c.get("none"))
    sections = []
    if look:
        sections.append({"id": "s-look", "title": "Needs a look", "rows": look})
    sections.append({"id": "s-log", "title": "Decisions", "rows": log, "note": "newest first" if len(log) > 1 else None,
                     "empty": None if log else "Nothing here counts on the bill yet." if decided else
                     "No decisions yet. Press Decide on a block, and it lands here."})
    if quiet:
        sections.append({"id": "s-quiet", "title": f"Not counted · {len(quiet)}", "rows": quiet, "fold": True,
                         "note": "the bill has nothing to count for these"})
    if shown:
        sections.append({"id": "g-example", "title": "An option dif priced for you", "rows": [shown], "note": "not recorded"})
    return {"schema": SCHEMA, "as_of": as_of.isoformat(), "currency": source.get("currency", "USD"),
            "head": {"title": "Decision Tracking", "line": f"Bill through {long_day(as_of.isoformat())} · {source.get('currency', 'USD')}",
                     "say": lede(result_["totals"], sofar_total, len(look), decided, upcoming[0] if upcoming else None, f), "pdf": True,
                     "filter": decided + len(moves) > 3},
            "sections": sections, "notes": notes(result_.get("misses") or [], providers, as_of), "nav": [],
            "foot": f"~ estimate. Everything else is from {_bills(providers)}."}
