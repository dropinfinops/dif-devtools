"""
The decisions page, worked out in code: every figure, label and sentence, ready to lay out. The script only draws.

`page` is the part that travels. The same rows will go into Report Builder and Core, so it holds no local path. What the
editor needs to act on a row (`targets`) and the line above each block (`lens`) sit beside it, for this machine only.

A decision is a fork: what the bill says now, against the option not taken. Saved, Avoided and On purpose are each their
own figure and never add up to a total. An estimate is written with a `~` wherever it appears.
"""
import os
import re
from collections import defaultdict
from datetime import date
from typing import Any, Dict, List, Optional, Tuple

from . import decisions as dec
from . import config, display, moves as found_moves, prices

SCHEMA = 1
MATERIAL_30D = 0.05  # a move smaller than this over 30 days isn't shown; config.json's materiality_30d changes it
STOPPED_DAYS = 3  # blocks whose last bill line is at least this old, on the same day, in one stack, stopped together
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
KIND_NAMES = {"saved": "Saved", "avoided": "Avoided", "accepted": "Accepted"}
DRAFTED = "Drafted by dif from the chat, not your words. Confirm or rewrite."
EXAMPLE_WHY = "Illustrative: nobody recorded this. Real usage from the bill, priced at a dated list price."
Parts = List[Dict[str, Any]]


def day(value: Optional[str]) -> str:
    return f"{MONTHS[int(value[5:7]) - 1]} {int(value[8:10])}" if value and len(value) >= 10 else ""


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:90]


class Fmt:
    """Money as the display script writes it, so a figure reads the same in a sentence and on a chart."""

    def __init__(self, currency: str):
        self.sym = display.symbol(currency)

    def m(self, value: Optional[float]) -> str:
        return display.money(value, self.sym)

    def exact(self, value: Optional[float]) -> str:
        return display.money(value, self.sym, exact=True)

    def signed(self, value: float) -> str:
        return display.signed(value, self.sym)

    def maybe(self, value: Optional[float], est: bool) -> Dict[str, Any]:
        """A figure, marked as an estimate when it is one."""
        return {"t": ("~" if est else "") + self.m(value), "est": est}


def _t(text: str, **flags: Any) -> Dict[str, Any]:
    return dict({"t": text}, **flags)


def _where(file: str, line: Optional[int]) -> str:
    return f"{file}:{line}" if file and line else file


def _rel(block: Dict[str, Any], roots: Dict[str, str]) -> str:
    """The block's file relative to its stack, with forward slashes on every system. On Windows a stack on another drive
    has no relative path, so it's the file's name."""
    root = roots.get(block.get("stack") or "")
    file = block.get("file") or ""
    if file and root:
        try:
            return os.path.relpath(file, root).replace(os.sep, "/")
        except ValueError:
            pass
    return os.path.basename(file)


# ---------- a decision ---------------------------------------------------------------------------------------------------

def _lost(r: Dict[str, Any]) -> bool:
    status = r.get("status") or ""
    return status in (dec.NOT_FOUND, dec.UNREADABLE) or status.endswith("not counted")


def _short(label: Optional[str]) -> Optional[str]:
    return label.split(", the setting it replaced")[0] if label else label


def flags(r: Dict[str, Any], f: Fmt) -> List[str]:
    """What a reader should check: a kind that points the other way, and a reason written by DIF rather than the person.

    The kind is judged on the two figures fixed when it was decided, so a day's noise on the bill can't flip it, and a
    difference under a cent says nothing."""
    out = []
    kind, base, expected, rejected = r.get("kind"), r.get("baseline_monthly"), r.get("expected_monthly"), r.get("rejected_monthly")
    if kind in ("saved", "accepted") and base is not None and expected is not None and not dec.same(expected, base):
        reads = "saved" if expected < base else "accepted"
        if reads != kind:
            out.append(f"Expected cost goes from {f.exact(base)} to {f.exact(expected)}. "
                       f"By direction this reads as {KIND_NAMES[reads]}, not {KIND_NAMES[kind]}.")
    if kind == "avoided" and rejected is not None and expected is not None and rejected < expected and not dec.same(rejected, expected):
        out.append(f"The option not taken costs less ({f.exact(rejected)}) than the one chosen ({f.exact(expected)}). "
                   "By direction this reads as Accepted, not Avoided.")
    if r.get("why_by") == "dif":
        out.append(DRAFTED)
    return out


def _fork(kind: str, current: float, other: float, label: str, est: bool, f: Fmt, none: bool = False) -> Optional[Dict[str, Any]]:
    """Two bars on one scale: now, and the option not taken. The gap between them is the point of the page."""
    if max(current, other) <= 0 or dec.same(current, other):
        return None
    gap = other - current
    if gap > 0:
        if none:
            hatch, grey, text = "coral", True, f"{f.m(gap)} less, no decision"
        elif kind == "avoided":
            hatch, grey, text = "coral", False, f"~{f.m(gap)} never billed"
        else:
            hatch, grey, text = "coral", False, f"{f.m(gap)} less"
    else:
        if none:
            hatch, grey, text = "none", False, f"+{f.m(-gap)}, no decision"
        elif kind == "accepted":
            hatch, grey, text = "extra", True, f"+{f.m(-gap)} on purpose"
        else:
            hatch, grey, text = "extra", True, f"+{f.m(-gap)} more"
    other_text = ("~" if est else "") + f.m(other)
    return {"current": round(current, 6), "other": round(other, 6), "current_text": f.m(current), "other_text": other_text,
            "other_label": label, "est": est, "hatch": hatch, "grey": grey, "gap_text": text,
            "aria": f"Current {f.m(current)}. {label} {other_text}. {text}."}


def _impact(r: Dict[str, Any], f: Fmt) -> Tuple[Parts, Parts, Optional[float]]:
    """The figure at the right of a row, the comparison under it, and the gap (other side less now) when there is one."""
    kind, actual, other, est = r.get("kind"), r.get("actual_monthly"), r.get("instead_monthly"), bool(r.get("instead_est"))
    if _lost(r):
        return [_t("Not counted", muted=True)], [_t(r.get("status") or "")], None
    if actual is None:
        return [_t("Next bill", muted=True)], [], None
    if r.get("status") == dec.NOT_BILLED:
        return [_t("Not counted", muted=True)], [_t("Not on the bill")], None
    if r.get("stopped"):
        # It counts less than its whole gap, so the figure is what it counts and no fork is drawn.
        counted = r.get("counted_monthly") or 0.0
        if counted > 0.004:
            return [_t(f.m(counted)), _t(" saved", word=True)], [_t("stopped billing, counts the change it expected")], None
        return [_t("Nothing to count", muted=True)], [_t("stopped billing")], None
    if other is None:
        return [_t(f.m(actual)), _t(" a month", word=True)], [], None
    if dec.same(actual, other):
        return [_t("Same")], [_t(f.m(actual))], 0.0
    gap = other - actual
    if kind == "saved":
        compare = [_t(f"{f.m(actual)}, was {f.m(other)}")]
    else:
        compare = [_t(f"{f.m(actual)} vs "), f.maybe(other, est)]
    if gap > 0 and kind in ("saved", "avoided"):
        return [f.maybe(gap, kind == "avoided"), _t(f" {kind}", word=True)], compare, gap
    if gap < 0 and kind == "accepted":
        return [_t(f"+{f.m(-gap)}"), _t(" on purpose", word=True)], compare, gap
    if gap > 0:
        return [_t(f.m(gap)), _t(" less", word=True)], compare, gap
    return [_t(f"+{f.m(-gap)}"), _t(" more", word=True)], compare, gap


def lens_for(r: Dict[str, Any], f: Fmt) -> str:
    """The line above a decided block in the editor."""
    kind = KIND_NAMES.get(r.get("kind") or "", "Decision")
    if _lost(r):
        return f"{kind}: {r.get('status')}"
    if r.get("status") == dec.NOT_BILLED:
        return f"{kind}, not on the bill"
    if r.get("stopped"):
        counted = r.get("counted_monthly") or 0.0
        return f"{kind}, stopped billing" + (f", counts {f.m(counted)}/mo" if counted > 0.004 else "")
    actual, other = r.get("actual_monthly"), r.get("instead_monthly")
    if actual is None:
        return f"{kind}, not on the bill yet"
    if other is None or dec.same(actual, other):
        return f"{kind}, same cost" if other is not None else f"{kind}, {f.m(actual)}/mo"
    gap = other - actual
    label = _short(r.get("instead"))
    if r["kind"] == "avoided" and gap > 0:
        return f"Avoided ~{f.m(gap)}/mo" + (f" vs {label}" if label else "")
    if r["kind"] == "saved" and gap > 0:
        return f"Saved {f.m(gap)}/mo"
    if r["kind"] == "accepted" and gap < 0:
        return f"Accepted +{f.m(-gap)}/mo on purpose" + (f" vs {label}" if label else "")
    return f"{kind}, {f.signed(-gap)}/mo against the option not taken"


def decided_row(r: Dict[str, Any], f: Fmt) -> Tuple[Dict[str, Any], Dict[str, Any], Optional[float]]:
    rid = "d-" + slug(f"{r.get('stack')}-{r.get('block')}")
    where = _where(r.get("file") or "", r.get("line")) or r.get("block") or ""
    meta = [_t(where, cls="loc")]
    checks = flags(r, f)
    if checks:
        meta.append(_t("Check", cls="chk"))
    impact, compare, gap = _impact(r, f)
    actual, other, est = r.get("actual_monthly"), r.get("instead_monthly"), bool(r.get("instead_est"))
    label = "Before decision" if r.get("kind") == "saved" or not r.get("instead") else _short(r["instead"])
    fork = _fork(r["kind"], actual, other, label, est, f) if gap is not None and actual is not None and other is not None else None
    fields = [{"k": "Why", "v": [_t(r.get("why") or "")]}]
    if r.get("instead"):
        value = other if other is not None else r.get("rejected_monthly")
        parts = [_t(f"{r['instead']} · ")] + ([f.maybe(value, est)] if value is not None else [])
        if est and r.get("instead_source"):
            parts.append(_t(" " + r["instead_source"], muted=True))
        fields.append({"k": "Instead of", "v": parts})
    decided = [_t(f"{r.get('who') or 'Unknown'}, {day(r.get('date'))}")]
    fields.append({"k": "Decided", "v": decided})
    actions = []
    if not _lost(r):
        actions.append({"act": "change", "label": "Change"})
    if r.get("key") and not _lost(r):
        actions.append({"act": "open", "label": f"Open {where}", "link": True})
    row = {"id": rid, "title": r.get("what") or r.get("block") or "", "meta": meta, "impact": impact, "compare": compare, "fork": fork,
           "flags": checks, "fields": fields, "actions": actions, "quiet": actual is None or _lost(r)}
    target = {"kind": "decision", "key": r.get("key"), "path": r.get("path"), "address": r.get("address"), "stack": r.get("stack")}
    return row, target, gap


# ---------- moves with no decision -------------------------------------------------------------------------------------

def _covered(records: List[Dict[str, Any]]) -> Tuple[set, set]:
    live = [r for r in records if not r.get("unreadable")]
    return {(r.get("stack"), r.get("block")) for r in live} | {(r.get("stack"), r.get("address")) for r in live}, {r.get("key") for r in live if r.get("key")}


def unrecorded(blocks: List[Dict[str, Any]], records: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Blocks on the bill in either 30-day window, with nothing on record."""
    addresses, keys = _covered(records)
    return [b for b in blocks if b.get("status") != "no_charge" and (b.get("stack"), b.get("address")) not in addresses
            and b.get("key") not in keys and max(abs(b.get("effective_30d") or 0), abs(b.get("prior_30d") or 0)) >= 0.005]


def held(blocks_doc: Dict[str, Any]) -> int:
    """How many days of daily cost the facts hold, as the engine says (it didn't before 0.9.0, when it held 14)."""
    return int((blocks_doc.get("window") or {}).get("daily_days") or found_moves.OLD_FACTS_DAYS)


def before_label(m: Dict[str, Any]) -> str:
    """What the cost before a move is: the four weeks before the day it began, or, by fees or from older facts, 30 days."""
    return f"Before {day(m['since'])}" if m.get("since") else "Previous 30 days"


def move_note(days_held: int) -> str:
    return "last week vs the 4 weeks before it moved" if days_held > found_moves.NEEDED else "last 30 days vs the 30 before"


def _move_fork(now: float, before: float, label: str, f: Fmt) -> Optional[Dict[str, Any]]:
    return _fork("none", now, before, label, False, f, none=True)


def move_row(b: Dict[str, Any], m: Dict[str, Any], roots: Dict[str, str], f: Fmt) -> Tuple[Dict[str, Any], Dict[str, Any], str]:
    now, before = m["now"], m["before"]
    where = _where(_rel(b, roots), b.get("line"))
    rid = "m-" + slug(f"{b.get('stack')}-{b.get('address')}")
    row = {"id": rid, "none": True, "title": b.get("name") or b.get("address"), "meta": [_t(where, cls="loc")],
           "impact": [_t(f.signed(now - before))], "compare": [_t(f"{f.m(now)}, was {f.m(before)}")],
           "fork": _move_fork(now, before, before_label(m), f),
           "fields": [{"k": "Block", "list": [b.get("address")]}],
           "actions": [{"act": "decide", "label": "Decide", "primary": True}, {"act": "why", "label": "Why?", "link": True}]
           + ([{"act": "open", "label": f"Open {where}", "link": True}] if b.get("file") else [])}
    target = {"kind": "move", "key": b.get("key"), "address": b.get("address"), "stack": b.get("stack")}
    return row, target, f"Moved {f.signed(now - before)}/mo, no decision"


def event_row(stack: str, last: str, members: List[Dict[str, Any]], f: Fmt) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    """Blocks in one stack that stopped billing on the same day: one event, so one row. They bill nothing now, against what
    they billed in the 30 days before."""
    before = sum(b.get("prior_30d") or 0.0 for b in members)
    addresses = [b.get("address") for b in sorted(members, key=lambda b: -(b.get("prior_30d") or 0))]
    rid = "e-" + slug(f"{stack}-{last}")
    row = {"id": rid, "none": True, "title": f"{stack} stopped billing", "meta": [_t(f"{len(members)} blocks", cls="loc"), _t(f"last billed {day(last)}")],
           "impact": [_t(f.signed(-before))], "compare": [_t(f"{f.m(0)}, was {f.m(before)}")], "fork": _move_fork(0.0, before, "Previous 30 days", f),
           "fields": [{"k": "Blocks", "list": addresses}], "actions": [{"act": "why", "label": "Why?", "link": True}]}
    target = {"kind": "event", "stack": stack, "last_day": last, "addresses": addresses, "keys": [b.get("key") for b in members]}
    return row, target


def no_decision(blocks: List[Dict[str, Any]], records: List[Dict[str, Any]], roots: Dict[str, str], f: Fmt, threshold: float,
                as_of: date, move: Any = None, event: Any = None,
                days_held: int = found_moves.OLD_FACTS_DAYS) -> Tuple[List[Dict[str, Any]], Dict[str, Any], Dict[str, str]]:
    """What moved with nothing on record. Blocks that stopped billing on the same day in one stack are grouped first, so a
    stack taken down reads as the one event it was; then each other block counts if `moves` finds it moved by the threshold
    or more: a week's typical day against the four weeks before it, held until the cost goes back (moves.py)."""
    found = unrecorded(blocks, records)
    groups: Dict[Tuple[str, str], List[Dict[str, Any]]] = defaultdict(list)
    for b in found:
        last = b.get("last_day")
        if last and (as_of - date.fromisoformat(last)).days >= STOPPED_DAYS:
            groups[(b.get("stack") or "", last)].append(b)
    rows, targets, lens, done = [], {}, {}, set()
    for (stack, last), members in groups.items():
        before = sum(b.get("prior_30d") or 0.0 for b in members)
        if len(members) < 2 or before < threshold - 1e-12:
            continue
        row, target = (event or event_row)(stack, last, members, f)
        rows.append((before, row))
        targets[row["id"]] = target
        for b in members:
            done.add(b.get("key"))
            lens[b.get("key")] = f"Stopped billing {day(last)}, no decision"
    for b in found:
        m = None if b.get("key") in done else found_moves.move(b, as_of, days_held, threshold)
        if not m:
            continue
        row, target, line = (move or move_row)(b, m, roots, f)
        rows.append((abs(m["now"] - m["before"]), row))
        targets[row["id"]] = target
        lens[b.get("key")] = line
    return [row for _, row in sorted(rows, key=lambda x: -x[0])], targets, lens


# ---------- the example fork, until there's a real one -----------------------------------------------------------------

def pick_example(records: List[Dict[str, Any]], blocks: List[Dict[str, Any]], priced: Dict[str, Any]) -> Optional[Tuple[float, Dict[str, Any], Dict[str, Any]]]:
    """The block whose other option costs most more, from its real usage. Only while nothing on record is Avoided."""
    if any(r.get("kind") == "avoided" and not r.get("unreadable") for r in records):
        return None
    by_id = {prices.block_id(b): b for b in blocks}
    best = None
    for bid, alt in priced.items():
        b = by_id.get(bid)
        gap = (alt.get("monthly") or 0) - (alt.get("own_monthly") or 0)
        if not b or not b.get("file") or gap <= 0 or dec.same(alt["monthly"], alt["own_monthly"]):
            continue
        if best is None or gap > best[0]:
            best = (gap, b, alt)
    return best


def example(records: List[Dict[str, Any]], blocks: List[Dict[str, Any]], priced: Dict[str, Any], roots: Dict[str, str],
            f: Fmt) -> Optional[Tuple[Dict[str, Any], Dict[str, Any], str]]:
    """The block whose other option costs most more, from its real usage. Shown only while nothing on record is Avoided."""
    best = pick_example(records, blocks, priced)
    if not best:
        return None
    gap, b, alt = best
    where = _where(_rel(b, roots), b.get("line"))
    rid = "x-" + slug(f"{b.get('stack')}-{b.get('address')}")
    row = {"id": rid, "open": True, "title": f"{alt['own_label']} instead of {alt['label']}", "meta": [_t(where, cls="loc")],
           "impact": [f.maybe(gap, True), _t(" avoided", word=True)], "compare": [_t(f"{f.m(alt['own_monthly'])} vs "), f.maybe(alt["monthly"], True)],
           "fork": _fork("avoided", alt["own_monthly"], alt["monthly"], alt["label"], True, f),
           "fields": [{"k": "Why", "v": [_t(EXAMPLE_WHY)]},
                      {"k": "Instead of", "v": [_t(f"{alt['label']} · "), f.maybe(alt["monthly"], True), _t(" " + alt.get("source", ""), muted=True)]}],
           "actions": [{"act": "decide", "label": "Decide", "primary": True}, {"act": "open", "label": f"Open {where}", "link": True}]}
    window = alt.get("window") or {}
    note = f"your real usage, {day(window.get('from'))} – {day(window.get('to'))}, not recorded" if window.get("from") else "your real usage, not recorded"
    return row, {"kind": "example", "key": b.get("key"), "address": b.get("address"), "stack": b.get("stack")}, note


# ---------- the page -----------------------------------------------------------------------------------------------------

def estimates_row(misses: List[float]) -> Dict[str, Any]:
    if not misses:
        return {"id": "estimates", "title": "Estimates", "impact": [_t("Not checked yet", muted=True)], "quiet": True,
                "say": f"Checked once a decision has {dec.CHECK_DAYS} billed days."}
    typical = sum(abs(m) for m in misses) / len(misses)
    return {"id": "estimates", "title": "Estimates", "impact": [_t(f"±{typical:.0f}%")], "compare": [_t(f"typical miss, {len(misses)} checked")],
            "dots": [round(m, 1) for m in misses], "say": "Expected cost against the bill, once each decision lands."}


def _bills(providers: List[str]) -> str:
    names = list(providers or ["cloud"])
    return f"the {names[0]} bill" if len(names) == 1 else "the " + ", ".join(names[:-1]) + f" and {names[-1]} bills"


def build(result: Dict[str, Any], blocks_doc: Dict[str, Any], document: Dict[str, Any], cfg: Dict[str, Any], as_of: date) -> Dict[str, Any]:
    """Everything the page, the panel's status line, the status bar and the editor's lines say, from today's check."""
    source = document.get("source") or {}
    f = Fmt(source.get("currency", "USD"))
    blocks = blocks_doc.get("blocks") or []
    roots = {s.get("name"): os.path.abspath(s["root"]) for s in cfg.get("stacks", []) if s.get("root")}
    records = [r for r in result["records"] if r.get("kind") in dec.KINDS or r.get("unreadable")]
    lens: Dict[str, str] = {}
    targets: Dict[str, Any] = {}

    decided = []
    for r in records:
        if r.get("unreadable"):
            continue
        row, target, gap = decided_row(r, f)
        decided.append((-abs(gap or 0), row))
        targets[row["id"]] = target
        if r.get("key"):
            lens[r["key"]] = lens_for(r, f)
    decided_rows = [row for _, row in sorted(decided, key=lambda x: x[0])]

    threshold = float(cfg.get("materiality_30d", MATERIAL_30D))
    days_held = held(blocks_doc)
    moves, move_targets, move_lens = no_decision(blocks, records, roots, f, threshold, as_of, days_held=days_held)
    targets.update(move_targets)
    lens.update(move_lens)
    priced = (config.read_json("prices.json", default={}) or {}).get("blocks") or {}
    shown = example(result["records"], blocks, priced, roots, f)

    totals = result["totals"]
    on_purpose = totals.get("accepted_monthly") or 0.0
    strip = [{"key": "saved", "label": "Saved", "text": f.m(totals.get("saved_monthly")), "href": "s-dec"},
             {"key": "avoided", "label": "Avoided", "text": "~" + f.m(totals.get("avoided_monthly")), "est": True, "href": "s-dec"},
             {"key": "accepted", "label": "On purpose", "text": ("+" if on_purpose > 0.004 else "") + f.m(on_purpose), "href": "s-dec"},
             {"key": "none", "label": "No decision", "text": str(len(moves)), "dot": bool(moves), "href": "s-moves" if moves else "s-dec"}]
    sections = []
    if moves:
        sections.append({"id": "s-moves", "title": "No decision", "note": move_note(days_held), "rows": moves})
    sections.append({"id": "s-dec", "title": "Decided", "rows": decided_rows,
                     "empty": None if decided_rows else "Nothing decided yet. Press Decide on a block, and the decision lands here with what it changed."})
    if shown:
        row, target, note = shown
        targets[row["id"]] = target
        sections.append({"id": "g-example", "title": "What a fork looks like", "note": note, "rows": [row]})
    sections.append({"id": "s-acc", "title": None, "rows": [estimates_row(result.get("misses") or [])]})
    nav = [["s-answer", "Summary"]] + [[s["id"], {"s-moves": "No decision", "s-dec": "Decided", "g-example": "Example", "s-acc": "Estimates"}[s["id"]]]
                                       for s in sections]
    window = blocks_doc.get("window") or {}
    when = f"{day(window.get('from'))} – {day(window.get('to'))} · a month" if window.get("from") else f"To {day(as_of.isoformat())} · a month"
    page = {"schema": SCHEMA, "as_of": as_of.isoformat(), "currency": source.get("currency", "USD"), "window_label": when, "strip": strip,
            "sections": sections, "nav": nav, "foot": f"~ estimate. Everything else is from {_bills(source.get('providers') or ['AWS'])}."}
    # What DIF shows at a block: its other option, priced at the block's own usage. Recording a decision there starts from it.
    alternatives = {b["key"]: f"Same usage on {alt['label']}: ~{f.m(alt['monthly'])} a month, against {f.m(alt['own_monthly'])} on {alt['own_label']}. "
                              f"{alt['source']}." for b in blocks for alt in [priced.get(prices.block_id(b))] if alt and b.get("key")}
    status = {"saved": f.m(totals.get("saved_monthly")), "avoided": "~" + f.m(totals.get("avoided_monthly")), "none": len(moves),
              "as_of": as_of.isoformat()}
    return {"page": page, "lens": lens, "targets": targets, "status": status, "alternatives": alternatives}

