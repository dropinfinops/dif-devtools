"""
The report: one scroll, built from the facts by code, with no model and no network.

`report.spec.json` says which sections appear and how. Chat edits that file and code redraws the page, so a model
never touches a number. Python computes every number and writes every sentence; the shared display script only draws
charts from the numbers it's handed. Anything the facts don't hold raises an error instead of being drawn.

The page follows the DIF data display: the answer first, a sentence before every chart, and a section with nothing
to say is one quiet line with its chart a click away. Whether a section is a card or a quiet line is decided here.
"""
import hashlib
import html
import json
import os
import re
import shutil
import subprocess
from collections import Counter
from datetime import date
from typing import Any, Dict, List, Optional, Sequence, Tuple

from . import __version__, config, display
from .display import fixed, pct

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_SPEC = os.path.join(HERE, "assets", "report.spec.json")
# Earlier default specs, by fingerprint. A spec still exactly one of these was never edited, so it moves to the new default.
OLD_DEFAULTS = {"c1ca6fc4d8ca3ed8f39e0f32c9bac15d14c953a4cc3b9a1623ee1c0d10a8a8da"}  # 0.2.0 to 0.3.1
TOP_DEFAULT, TOP_LIMIT = 5, 8  # eight chart colours; past them the rest fold into Other
FULL_MONTHS = 12
HELD_DAYS = 7  # a daily level counts as held once it lasts a week
NO_TAG = "(no tag)"
OTHER = "Other"
UNOWNED = "Unowned"
KINDS = {OTHER: "other", NO_TAG: "none", UNOWNED: "unalloc"}
ALWAYS_CARDS = ("service", "team")
SAME_TAG = ({"prod", "production"}, {"dev", "development"}, {"stg", "stage", "staging"}, {"test", "testing"})
MONTHS = "January February March April May June July August September October November December".split()
GROUPS = (("trend", "Trend"), ("breakdown", "Breakdown"), ("decisions", "Decisions"), ("quiet", "Also on this bill"))
# Why? works inside the editor only, and a recorded reason sits under its row's name.
PAGE_CSS = (".go[data-why]{display:none}.in-editor .go[data-why]{display:inline-block}"
            ".row .why{display:block;font-weight:400;font-size:12.5px;color:var(--text-2);white-space:normal}")

SERVICE_NAMES = {
    "AmazonEC2": "EC2", "AmazonS3": "S3", "AmazonRDS": "RDS", "awskms": "KMS", "AWSSecretsManager": "Secrets Manager",
    "AmazonRoute53": "Route 53", "AmazonCloudWatch": "CloudWatch", "AWSCloudTrail": "CloudTrail", "AmazonCognito": "Cognito",
    "AmazonAthena": "Athena", "AWSLambda": "Lambda", "AmazonVPC": "VPC", "AmazonECS": "ECS", "AmazonElastiCache": "ElastiCache",
    "AWSCostExplorer": "Cost Explorer", "AWSELB": "Load Balancing", "AmazonDynamoDB": "DynamoDB", "AmazonCloudFront": "CloudFront",
    "AmazonSNS": "SNS", "AmazonSQS": "SQS", "AWSGlue": "Glue", "AmazonECR": "ECR",
}


class SpecError(Exception):
    """A spec that asks for something the report can't draw."""


def esc(text: Any) -> str:
    return html.escape(str(text))


def b(text: Any) -> str:
    return f"<b>{esc(text)}</b>"


def friendly(name: Any) -> str:
    text = str(name)
    return SERVICE_NAMES.get(text, text.replace(" (Amazon Bedrock Edition)", ""))


def month_label(month: str) -> str:
    return MONTHS[int(month[5:7]) - 1][:3] if len(month) >= 7 else month


def month_name(month: str) -> str:
    return MONTHS[int(month[5:7]) - 1] if len(month) >= 7 else month


def day_label(day: str) -> str:
    return f"{month_label(day)} {int(day[8:10])}"


def _up(change: float) -> str:
    return "up" if change > 0 else "down"


class Context:
    def __init__(self, document: Dict[str, Any], ownership: Optional[Dict[str, Any]] = None,
                 decisions: Optional[Dict[str, Any]] = None):
        self.document = document
        self.facts = document["facts"]
        self.ownership = ownership
        self.decisions = decisions or {}
        self.currency = (document.get("source") or {}).get("currency", "USD")
        self.sym = display.symbol(self.currency)
        self.trends = self.facts["trends"]
        self.partial = bool(self.trends.get("partial_month"))
        self.keep = FULL_MONTHS + (1 if self.partial else 0)
        self.months = self.trends["months"][-self.keep:]
        self.totals = self.trends["total"][-self.keep:]
        self.last_full = len(self.months) - (2 if self.partial else 1)
        self.charts: List[Dict[str, Any]] = []
        self.ids: set = set()
        self.splits: Dict[str, Tuple[str, List[float]]] = {}  # breakdowns drawn as cards: by -> (word, split)
        self.moves = _movement(self)
        self.top_move = abs(self.moves[0]["change"]) if self.moves else 0.0

    def shown(self, values: List[float]) -> List[float]:
        return values[-self.keep:]

    def money(self, value: Optional[float], exact: bool = False) -> str:
        return display.money(value, self.sym, exact)

    def signed(self, value: Optional[float]) -> str:
        return display.signed(value, self.sym)

    def notable(self, total: float) -> float:
        return max(abs(total) * 0.02, 0.01)

    def uid(self, base: str) -> str:
        base = re.sub(r"[^a-z0-9]+", "-", base.lower()).strip("-") or "section"
        name, n = base, 2
        while name in self.ids:
            name, n = f"{base}-{n}", n + 1
        self.ids.add(name)
        return name

    def chart(self, kind: str, cfg: Dict[str, Any]) -> str:
        """A place for a chart. The numbers go into the page with it, and the script only draws them."""
        cid = f"c{len(self.charts)}"
        self.charts.append({"id": cid, "kind": kind, "cfg": cfg})
        return f'<div id="{cid}"></div>'

    def axis(self, months: Optional[Sequence[str]] = None) -> Dict[str, Any]:
        months = list(months if months is not None else self.months)
        partial = self.partial and months[-1:] == self.months[-1:]
        return {"labels": [month_label(m) for m in months], "titles": [f"{month_label(m)} {m[:4]}" for m in months],
                "partial": len(months) - 1 if partial else None, "focus": len(months) - (2 if partial else 1)}

    def in_progress_note(self) -> str:
        return " · lighter bar is in progress" if self.partial else ""


# ---------- what goes on the page --------------------------------------------------------------------------------------

def _attrs(sid: str, name: str, value: str) -> str:
    return f'id="{sid}" data-sec data-name="{esc(name)}" data-val="{esc(value)}"'


def _card(slot: str, sid: str, name: str, value: str, title: str, eyebrow: str, say: str, body: str) -> Dict[str, str]:
    return {"slot": slot, "html": f'<section class="card" {_attrs(sid, name, value)}><h2 class="h2">{esc(title)}</h2>'
                                  f'<div class="eyebrow">{esc(eyebrow)}</div><p class="say">{say}</p>{body}</section>'}


def _quiet(sid: str, name: str, value: str, text: str, figure: str, body: str) -> Dict[str, str]:
    return {"slot": "quiet", "html": f'<details class="quiet" {_attrs(sid, name, value)}><summary><span class="q-n">{esc(name)}</span>'
                                     f'<span class="q-t">{esc(text)}</span><span class="q-v">{esc(figure)}</span></summary>'
                                     f'<div class="q-body">{body}</div></details>'}


def _shown_as(section: Dict[str, Any], card: bool) -> bool:
    """A spec can pin a section as a card or a quiet line. Otherwise the rule decides."""
    show = section.get("show")
    return True if show == "card" else False if show == "quiet" else card


def _word(section: Dict[str, Any], by: str) -> str:
    """What one name in a breakdown is: product, team, account. Taken from the title, so it reads as the person wrote it."""
    label = by[4:].lower() if by.startswith("tag:") else by
    title = section.get("title") or f"By {label}"
    word = re.sub(r"^(spend\s+)?by\s+", "", title.strip(), flags=re.IGNORECASE)
    return word or label


def _cap(word: str) -> str:
    return word[:1].upper() + word[1:]


# ---------- the numbers behind the digest ------------------------------------------------------------------------------

def _closed_month(ctx: Context) -> List[Dict[str, Any]]:
    """Each service, last full month against the one before."""
    i = ctx.last_full
    if i < 1:
        return []
    rows = []
    for s in ctx.trends["by"]["service"]:
        if s["name"] == OTHER:
            continue
        values = ctx.shown(s["values"])
        now, before = values[i], values[i - 1]
        if abs(now - before) >= 0.0001:
            rows.append({"service": s["name"], "cost_now": now, "cost_before": before, "change": round(now - before, 4)})
    return sorted(rows, key=lambda r: abs(r["change"]), reverse=True)


def _in_progress(ctx: Context) -> bool:
    return bool((ctx.facts.get("month_movement") or {}).get("services"))


def _movement(ctx: Context) -> List[Dict[str, Any]]:
    rows = _closed_month(ctx) if not _in_progress(ctx) else list(ctx.facts["month_movement"]["services"])
    return sorted(rows, key=lambda r: abs(r.get("change") or 0), reverse=True)


def _held(values: List[float], sym: str, monthly: Sequence[int] = ()) -> Optional[Tuple[int, List[int], List[int]]]:
    """Where the last level started, if it has held for a week: the same amount as shown, or within 15% of the latest day.
    A day when once-a-month lines post (`monthly`, by position) doesn't break the level: it's set aside, to be named.
    Returns where the level starts, the days in it, and the days set aside."""
    plain = [i for i in range(len(values)) if i not in monthly]
    if len(plain) < HELD_DAYS:
        return None
    latest = values[plain[-1]]
    same = lambda v: display.money(v, sym) == display.money(latest, sym) or abs(v - latest) <= 0.15 * abs(latest)
    start, aside = len(values), []
    for i in range(len(values) - 1, -1, -1):
        if same(values[i]):
            start = i
        elif i in monthly:
            aside.append(i)
        else:
            break
    run = [i for i in range(start, len(values)) if i not in aside]
    if len(run) < HELD_DAYS:
        return None
    return start, run, sorted(i for i in aside if i > start)


def _daily(ctx: Context, count: int = 30) -> List[Dict[str, Any]]:
    return (ctx.facts["account_summary"].get("daily_trend") or [])[-count:]


def _daily_level(ctx: Context, rows: List[Dict[str, Any]]) -> Optional[Tuple[int, float, List[int], float]]:
    """The daily level, if one has held: where it starts, the amount, the monthly-charge days set aside, and the day before."""
    values = [r.get("cost") or 0 for r in rows]
    # The bill names its once-a-month lines and the day of the month they post on.
    days = {line.get("day_of_month") for line in (ctx.facts.get("monthly_charges") or []) if line.get("day_of_month")}
    monthly = [i for i, r in enumerate(rows) if int(r["date"][8:10]) in days]
    found = _held(values, ctx.sym, monthly)
    if not found:
        return None
    start, run, aside = found
    before = next((values[i] for i in range(start - 1, -1, -1) if i not in monthly), values[start - 1] if start else 0.0)
    return start, sum(values[i] for i in run) / len(run), aside, before


def _apart(ctx: Context, rows: List[Dict[str, Any]], aside: List[int]) -> str:
    if not aside:
        return ""
    days = ", ".join(f"{day_label(rows[i]['date'])} ({ctx.money(rows[i].get('cost'))})" for i in aside)
    return f", apart from monthly charges on {days}"


def _owned(ctx: Context, by: str = "team") -> Optional[List[float]]:
    """The share of each month's spend that has an owner. None when the bill can't say."""
    try:
        series = _series_for(ctx, by)
    except SpecError:
        return None
    gap = next((ctx.shown(s["values"]) for s in series if s["name"] in (NO_TAG, UNOWNED)), None)
    if gap is None:
        return None
    return [round(100 * (1 - g / t), 1) if t > 0 else 0.0 for g, t in zip(gap, ctx.totals)]


def _share_change(values: List[float], i: int, before_name: str = "") -> str:
    now, before = fixed(values[i], 0), fixed(values[i - 1], 0)
    if now == before:
        return f"flat on {before_name}" if before_name else "flat"
    return f"{_up(values[i] - values[i - 1])} from {before}%" + (f" in {before_name}" if before_name else "")


# ---------- sections ---------------------------------------------------------------------------------------------------

def summary(ctx: Context, section: Dict[str, Any]) -> Dict[str, str]:
    forecast = ctx.facts.get("forecast") or {}
    i = ctx.last_full
    if i < 0:
        return {"slot": "digest", "html": '<div class="empty">No full month on the bill yet.</div>', "value": ""}
    last = ctx.totals[i]
    full = ctx.totals[:i + 1][-FULL_MONTHS:]
    facts: List[Tuple[str, str, str]] = []
    if _in_progress(ctx):
        moved = ctx.facts["month_movement"]
        current = ctx.months[-1]
        now, before = forecast.get("month_to_date_actual", moved.get("total_now")), moved.get("total_before") or 0
        change, ratio = (now or 0) - before, pct(now, before)
        prev = month_label(ctx.months[i])
        eyebrow = f"{month_name(current)} {current[:4]} · {forecast.get('days_elapsed_this_month', '?')} days in"
        delta = (f"flat on the same days in {prev} ({ctx.money(before)})" if ratio == "flat" else
                 f"{ctx.signed(change)} ({ratio}) on the same days in {prev} ({ctx.money(before)})")
        lede = (f"{month_name(current)} so far is flat on the same days in {month_name(ctx.months[i])}." if ratio == "flat" else
                f"{month_name(current)} so far is {_up(change)} {ctx.money(abs(change))} on the same days in {month_name(ctx.months[i])}.")
        figure, spark, partial = now, ctx.totals[-(FULL_MONTHS + 1):], True
        if forecast.get("projected_calendar_month_end") is not None:
            facts.append(("Month-end forecast", ctx.money(forecast["projected_calendar_month_end"]), f"{forecast.get('confidence', '')} confidence"))
        facts.append((f"{month_label(ctx.months[i])} total", ctx.money(last), "last full month"))
        value = f"{ctx.money(now)} so far"
    else:
        before = ctx.totals[i - 1] if i >= 1 else None
        ratio = pct(last, before) if before is not None else ""
        eyebrow = f"{month_name(ctx.months[i])} {ctx.months[i][:4]} · last full month"
        if before is None:
            delta, lede = "", f"{month_name(ctx.months[i])} is the first full month on the bill."
        else:
            prev = month_label(ctx.months[i - 1])
            change = last - before
            delta = (f"flat on {prev} ({ctx.money(before)})" if ratio == "flat" else
                     f"{ctx.signed(change)} ({ratio}) on {prev} ({ctx.money(before)})")
            lede = (f"{month_name(ctx.months[i])} closed flat." if ratio == "flat" else
                    f"{month_name(ctx.months[i])} closed {_up(change)} {ctx.money(abs(change))} on {month_name(ctx.months[i - 1])}.")
        figure, spark, partial = last, full, False
        if forecast.get("projected_next_30d") is not None:
            facts.append(("Next 30 days", ctx.money(forecast["projected_next_30d"]), f"{forecast.get('confidence', '')} confidence"))
        value = f"{ctx.money(last)} · {ratio}" if ratio else ctx.money(last)
    facts.insert(0, (f"{len(full)} months", ctx.money(sum(full)), ""))
    owned = _owned(ctx)
    if owned and i >= 0:
        facts.append(("With an owner", f"{fixed(owned[i], 0)}%", _share_change(owned, i) if i >= 1 else ""))
    rows = _daily(ctx)
    level = _daily_level(ctx, rows)
    if level and level[0] > 0:
        start, amount, aside, prior = level
        lede += (f" Daily spend {'fell' if prior > amount else 'rose'} to {ctx.money(amount)} a day from "
                 f"{day_label(rows[start]['date'])} and has held there{_apart(ctx, rows, aside)}.")
    elif ctx.moves:
        top = ctx.moves[0]
        lede += f" The biggest move is {friendly(top['service'])}, {ctx.signed(top.get('change'))}."
    cells = "".join(f'<div class="fact"><span class="eyebrow">{esc(k)}</span><span class="fig">{esc(v)}</span>'
                    + (f'<span class="d">{esc(d)}</span>' if d else "") + "</div>" for k, v, d in facts)
    spark_id = ctx.uid("spark")
    ctx.charts.append({"id": spark_id, "kind": "spark", "values": spark, "opts": {"partial": partial}})
    page = (f'<div class="eyebrow">{esc(eyebrow)}</div><div class="hero"><div class="fig-xl">{esc(ctx.money(figure))}</div>'
            + (f'<div class="delta">{esc(delta)}</div>' if delta else "") + f'<div class="spark" id="{spark_id}"></div></div>'
            f'<p class="lede">{esc(lede)}</p><div class="facts">{cells}</div>')
    return {"slot": "digest", "html": page, "value": value}


def movers(ctx: Context, section: Dict[str, Any]) -> Dict[str, str]:
    closed = not _in_progress(ctx)
    rows = [r for r in ctx.moves if abs(r.get("change") or 0) >= 0.005]
    if section.get("sort", "change") == "now":
        rows = sorted(rows, key=lambda s: s.get("cost_now") or 0, reverse=True)
    rows = rows[: int(section.get("top", 6))]
    reasons = {d["service"]: d for d in (ctx.decisions.get("records") or []) if d.get("service") and d.get("why")}
    i = ctx.last_full
    window = (f"{month_label(ctx.months[i])} against {month_label(ctx.months[i - 1])}" if closed and i >= 1
              else "This month against the same days last month")
    head = (f"What moved · {month_label(ctx.months[i])} vs {month_label(ctx.months[i - 1])}" if closed and i >= 1
            else "What moved · this month vs the same days last month")
    if not rows:
        return {"slot": "digest", "html": f'<div class="block"><div class="eyebrow">{esc(head)}</div>'
                                          '<p class="rows-note">Nothing moved by a cent or more.</p></div>'}
    # The Why? button says where its row came from, so the agent reads the same numbers the reader sees.
    source = "trends.json" if closed else "month_movement.json"
    out = []
    for r in rows:
        name = friendly(r.get("service"))
        decided = reasons.get(r.get("service"))
        why = f'<span class="why">{esc(decided["why"])}</span>' if decided else ""
        target = json.dumps({"label": name, "service": r.get("service"), "change": ctx.signed(r.get("change")),
                             "window": window[:1].lower() + window[1:], "source": source})
        out.append(f'<div class="row"><span class="nm">{esc(name)}{why}</span><span class="amt">{esc(ctx.signed(r.get("change")))}</span>'
                   f'<span class="pc">{esc(pct(r.get("cost_now"), r.get("cost_before")))}</span>'
                   f'<span class="now">{esc(ctx.money(r.get("cost_now")))}</span>'
                   f'<button class="go" data-why="{esc(target)}">Why?</button></div>')
    note = "" if any(reasons.get(r.get("service")) for r in rows) else '<p class="rows-note">No reasons on record yet.</p>'
    return {"slot": "digest", "html": f'<div class="block"><div class="eyebrow">{esc(head)}</div><div class="rows">{"".join(out)}</div>{note}</div>'}


def findings(ctx: Context, section: Dict[str, Any]) -> Optional[Dict[str, str]]:
    rows = (ctx.facts.get("findings") or [])[: int(section.get("top", 5))]
    if not rows:
        return None
    out = []
    for f in rows:
        cost = (f.get("context") or {}).get("matched_cost")
        out.append(f'<div class="row sig"><span class="nm"><span class="mk"></span>{esc(f.get("label"))}</span>'
                   f'<span class="amt">{esc(ctx.money(cost)) if cost else ""}</span></div>')
    return {"slot": "digest", "html": f'<div class="block"><div class="eyebrow">{esc(section.get("title", "Worth a look"))}</div>'
                                      f'<div class="rows">{"".join(out)}</div></div>'}


def history(ctx: Context, section: Dict[str, Any]) -> Dict[str, str]:
    count = int(section.get("months", ctx.keep))
    months, totals = ctx.months[-count:], ctx.totals[-count:]
    axis = ctx.axis(months)
    last = axis["focus"]
    full = totals[:last + 1]
    title = section.get("title", "Monthly spend")
    sid = ctx.uid("monthly")
    if not full:
        return _quiet(sid, title, "", "No full month on the bill yet", "", "")
    peak = max(range(len(full)), key=lambda n: full[n])
    say = (f"{b(ctx.money(sum(full)))} over {len(full)} months. Peak {b(ctx.money(full[peak]))} in {month_label(months[peak])}"
           + (", the latest full month." if peak == last else f"; {month_label(months[last])} {b(ctx.money(full[last]))}."))
    caps = ["peak"] if peak == last else ["peak", last]
    # A month in progress is what the headline is about, so it's the bar in focus: coral, drawn lighter, its amount so far labelled.
    partial = axis["partial"]
    if partial is not None:
        say += f" {month_label(months[partial])} so far {b(ctx.money(totals[partial]))}."
        axis, caps = dict(axis, focus=partial), caps + [partial]
    chart = ctx.chart("bars", dict(axis, series=[{"name": "Billed", "values": totals}], caps=caps, label=title))
    value = f"Peak {ctx.money(full[peak])} {month_label(months[peak])}"
    if not _shown_as(section, True):
        return _quiet(sid, title, value, f"Peak in {month_label(months[peak])}, {len(full)} months shown", ctx.money(full[peak]), chart)
    return _card("trend", sid, title, value, title, f"Billed · last {len(full)} full months{ctx.in_progress_note()}", say, chart)


def daily(ctx: Context, section: Dict[str, Any]) -> Dict[str, str]:
    rows = _daily(ctx, int(section.get("days", 30)))
    title = section.get("title", "Daily spend")
    sid = ctx.uid("daily")
    if not rows:
        return _quiet(sid, title, "none", "No daily figures on this bill", "", "")
    values = [r.get("cost") or 0 for r in rows]
    level = _daily_level(ctx, rows)
    peak = max(range(len(values)), key=lambda n: values[n])
    if level and level[0] > 0:
        say = f"From {b(day_label(rows[level[0]]['date']))}, spend held at {b(ctx.money(level[1]))} a day{esc(_apart(ctx, rows, level[2]))}."
        value = f"{ctx.money(level[1])}/day since {day_label(rows[level[0]]['date'])}"
    elif level:
        say = f"Spend held near {b(ctx.money(level[1]))} a day for all {len(rows)} days{esc(_apart(ctx, rows, level[2]))}."
        value = f"{ctx.money(level[1])}/day"
    else:
        say = (f"Peak {b(ctx.money(values[peak]))} on {day_label(rows[peak]['date'])}; "
               f"{b(ctx.money(values[-1]))} on {day_label(rows[-1]['date'])}.")
        value = f"Peak {ctx.money(values[peak])} {day_label(rows[peak]['date'])}"
    titles = [f"{day_label(r['date'])}, {r['date'][:4]}" for r in rows]
    chart = ctx.chart("bars", {"labels": [str(int(r["date"][8:10])) for r in rows], "titles": titles, "labelW": 24,
                               "series": [{"name": "Daily", "values": values}], "focus": -1, "caps": ["peak"], "label": title})
    if not _shown_as(section, True):
        return _quiet(sid, title, value, re.sub(r"<[^>]+>", "", say), ctx.money(values[-1]), chart)
    return _card("trend", sid, title, value, title, f"Last {len(rows)} days", say, chart)


def runrate(ctx: Context, section: Dict[str, Any]) -> Dict[str, str]:
    """Average spend per day, so short months and the month in progress compare fairly."""
    as_of = date.fromisoformat(ctx.document["as_of"])
    days = []
    for m in ctx.months:
        year, number = int(m[:4]), int(m[5:7])
        last = date(year + (number == 12), number % 12 + 1, 1).toordinal() - date(year, number, 1).toordinal()
        days.append(as_of.day if m == ctx.trends.get("partial_month") else last)
    values = [round(t / d, 4) for t, d in zip(ctx.totals, days)]
    title = section.get("title", "Run rate")
    sid = ctx.uid("rate")
    i = ctx.last_full
    axis = ctx.axis()
    if axis["partial"] is not None:
        axis = dict(axis, focus=axis["partial"])
    caps = ([i] if i >= 0 else []) + ([axis["partial"]] if axis["partial"] is not None else [])
    chart = ctx.chart("bars", dict(axis, series=[{"name": "Per day", "values": values}], caps=caps, label=title))
    if i < 1:
        return _quiet(sid, title, "", "Needs two full months", "", chart)
    now, before, prev = values[i], values[i - 1], month_label(ctx.months[i - 1])
    # Month lengths alone move a steady bill's daily rate a few percent, so it takes 10% to be worth a card.
    flat = pct(now, before) == "flat" or ctx.money(now) == ctx.money(before)
    moved = not flat and (abs(now - before) / abs(before) * 100 >= 10 if before else True)
    value = f"{ctx.money(now)}/day"
    if not _shown_as(section, moved):
        text = f"Average per day, flat on {prev}" if flat else f"Average per day, {pct(now, before)} on {prev}"
        return _quiet(sid, title, value, text, value, chart)
    say = (f"{month_label(ctx.months[i])} ran at {b(ctx.money(now))} a day, {b(ctx.money(abs(now - before)))} "
           f"{'higher' if now > before else 'lower'} than {prev}.")
    return _card("trend", sid, title, value, title, f"Average per day, by month{ctx.in_progress_note()}", say, chart)


def coverage(ctx: Context, section: Dict[str, Any]) -> Dict[str, str]:
    """How much of the bill has an owner, month by month. This is the line allocation work moves."""
    by = section.get("by", "team")
    _series_for(ctx, by)  # a dimension the bill doesn't have is an error, not an empty chart
    values = _owned(ctx, by) or [100.0] * len(ctx.months)
    title = section.get("title", "Ownership")
    sid = ctx.uid("owner")
    i = ctx.last_full
    axis = ctx.axis()
    chart = ctx.chart("line", {"labels": axis["labels"], "titles": axis["titles"], "values": values, "pct": True,
                               "partial": ctx.partial, "label": "Share with an owner"})
    if i < 0:
        return _quiet(sid, title, "", "No full month on the bill yet", "", chart)
    share = f"{fixed(values[i], 0)}%"
    change = _share_change(values, i, month_label(ctx.months[i - 1])) if i >= 1 else ""
    if not _shown_as(section, False):
        return _quiet(sid, title, f"{share} owned", "Share of spend with an owner" + (f", {change}" if change else ""), share, chart)
    say = f"{b(share)} of {month_label(ctx.months[i])}'s spend has an owner" + (f", {change}." if change else ".")
    return _card("trend", sid, title, f"{share} owned", title, f"Share of each month's spend{ctx.in_progress_note()}", say, chart)


# ---------- breakdowns: a card when it has something to say, otherwise one line ----------------------------------------

def _series_for(ctx: Context, by: str) -> List[Dict[str, Any]]:
    trends = ctx.trends
    if by in trends["by"]:
        return trends["by"][by]
    if by == "team" and ctx.ownership:
        return ctx.ownership["series"]
    if by == "team":
        by = "tag:Team"
    if by.startswith("tag:"):
        key = by[4:]
        tags = trends.get("tags") or {}
        if key not in tags:
            raise SpecError(f"No tag called {key} on this bill. Tags: {', '.join(tags) or 'none'}.")
        return tags[key]["series"]
    raise SpecError(f"Can't chart by {by}. Choose service, cloud, account, region, category, team or tag:<key>.")


def _fold(ctx: Context, series: List[Dict[str, Any]], top: int, key: str = "values") -> List[Dict[str, Any]]:
    """Keep the `top` largest over the months shown and fold the rest into Other, so every month still sums to the bill.
    Unowned and untagged spend stays apart. The chart orders them; this only chooses which get a name."""
    series = sorted((dict(s, **{key: ctx.shown(s[key])}) for s in series), key=lambda s: -sum(abs(v) for v in s[key]))
    named = [s for s in series if s["name"] not in KINDS and any(s[key])]
    kept, rest = named[:top], named[top:]
    out: List[Dict[str, Any]] = [{"name": friendly(s["name"]), "values": s[key]} for s in kept]
    extra = rest + [s for s in series if s["name"] == OTHER]
    if extra:
        folded = [round(sum(v), 4) for v in zip(*[s[key] for s in extra])]
        if any(folded):
            out.append({"name": OTHER, "values": folded, "kind": "other"})
    for s in series:
        if s["name"] in (NO_TAG, UNOWNED) and any(s[key]):
            out.append({"name": s["name"], "values": s[key], "kind": KINDS[s["name"]]})
    return out


def _breakdown(ctx: Context, section: Dict[str, Any]) -> Tuple[str, List[Dict[str, Any]], List[Dict[str, Any]], str]:
    by = section.get("by", "service")
    top = max(1, min(int(section.get("top", TOP_DEFAULT)), TOP_LIMIT))
    key = "effective" if section.get("cost") == "effective" else "values"
    series = _series_for(ctx, by)
    if key == "effective" and series and "effective" not in series[0]:
        key = "values"
    return by, series, _fold(ctx, series, top, key), key


def _split(folded: List[Dict[str, Any]], i: int) -> List[float]:
    return sorted((s["values"][i] for s in folded if abs(s["values"][i]) >= 0.005), reverse=True) if i >= 0 else []


def _same_split(a: List[float], other: List[float]) -> bool:
    return len(a) >= 2 and len(a) == len(other) and all(abs(x - y) <= 0.01 for x, y in zip(a, other))


def _clash(names: List[str]) -> Optional[Tuple[str, str]]:
    """Two tag values that mean the same thing, like prod and production."""
    for n, first in enumerate(names):
        for second in names[n + 1:]:
            a, z = first.lower(), second.lower()
            if a == z or any(a in group and z in group for group in SAME_TAG):
                return first, second
    return None


def _moved(ctx: Context, members: List[Dict[str, Any]], i: int) -> bool:
    """The largest name moved 10% or more, or at least as much as the top row of What moved."""
    big = max(members, key=lambda s: s["values"][i])
    now, before = big["values"][i], big["values"][i - 1]
    change = abs(now - before)
    ratio = change / abs(before) * 100 if before else (100.0 if now else 0.0)
    total = sum(s["values"][i] for s in members)
    return ratio >= 10 or change >= (ctx.top_move or ctx.notable(total)) - 1e-9


def _gap(folded: List[Dict[str, Any]], i: int) -> Tuple[float, float, str]:
    gap = sum(s["values"][i] for s in folded if s.get("kind") in ("none", "unalloc"))
    total = sum(s["values"][i] for s in folded)
    what = "no owner" if any(s.get("kind") == "unalloc" for s in folded) else "no tag"
    return gap, total, what


def _stopped(ctx: Context, members: List[Dict[str, Any]], i: int) -> str:
    """A name that billed before and has billed nothing for two months or more."""
    best = None
    for s in members:
        values = s["values"]
        k = i
        while k > 0 and abs(values[k - 1]) < 0.005:
            k -= 1
        if abs(values[i]) >= 0.005 or k > i - 1 or k == 0:
            continue
        peak = max(range(k), key=lambda n: values[n])
        if values[peak] >= ctx.notable(ctx.totals[i]) and (best is None or values[peak] > best[2]):
            best = (s["name"], k, values[peak], peak)
    if not best:
        return ""
    name, k, amount, peak = best
    return (f" {b(name)} has billed nothing since {month_label(ctx.months[k])}, down from {b(ctx.money(amount))} "
            f"in {month_label(ctx.months[peak])}.")


def _say_breakdown(ctx: Context, folded: List[Dict[str, Any]], members: List[Dict[str, Any]], clash: Optional[Tuple[str, str]]) -> str:
    i = ctx.last_full
    if i < 0 or not members:
        return "Nothing carries this label yet."
    now = month_label(ctx.months[i])
    big = max(members, key=lambda s: s["values"][i])
    text = f"{b(big['name'])} was largest in {now} at {b(ctx.money(big['values'][i]))}"
    if i >= 1:
        before = month_label(ctx.months[i - 1])
        change = big["values"][i] - big["values"][i - 1]
        text += f", {_up(change)} {ctx.money(abs(change))} on {before}." if abs(change) >= 0.005 else "."
        mover = max(members, key=lambda s: abs(s["values"][i] - s["values"][i - 1]))
        moved = mover["values"][i] - mover["values"][i - 1]
        if mover is not big and abs(moved) >= 0.005:
            text += f" {b(mover['name'])} moved most, {_up(moved)} {ctx.money(abs(moved))} on {before}."
    else:
        text += "."
    text += _stopped(ctx, members, i)
    gap, total, what = _gap(folded, i)
    if gap >= 0.005 and total > 0:
        text += f" {b(fixed(gap / total * 100, 0) + '%')} of {now} has {what}."
    if clash:
        text += f" {esc(clash[0])} and {esc(clash[1])} are both in use."
    return text


def _quiet_breakdown(ctx: Context, folded: List[Dict[str, Any]], members: List[Dict[str, Any]],
                     clash: Optional[Tuple[str, str]], dup: Optional[str]) -> Tuple[str, str, str]:
    """The one line: what's largest, then anything worth fixing. Returns the text, the figure and the menu's value."""
    i = ctx.last_full
    if i < 0 or not members:
        return "Nothing carries this label yet", "", "none"
    now = month_label(ctx.months[i])
    big = max(members, key=lambda s: s["values"][i])
    amount = big["values"][i]
    figure = ctx.money(amount) if abs(amount) >= 0.005 else ""
    if len(members) == 1:
        text, value = f"{big['name']} only", f"{big['name']} only"
        gap, total, what = _gap(folded, i)
        if gap >= 0.005 and total > 0:
            text += f"; {fixed(gap / total * 100, 0)}% of {now} has {what}"
    else:
        total = sum(s["values"][i] for s in folded)
        text = f"{big['name']} is all of {now}" if total > 0 and amount >= 0.995 * total else f"{big['name']} largest"
        value = f"{big['name']} {ctx.money(amount)}"
    if clash:
        text += f"; {clash[0]} and {clash[1]} are both in use"
    if dup:
        text += f"; same split as {dup}"
    if i >= 1 and len(members) > 1:
        others = [s for s in members if s is not big]
        mover = max(others, key=lambda s: abs(s["values"][i] - s["values"][i - 1]))
        moved = mover["values"][i] - mover["values"][i - 1]
        if abs(moved) >= 0.005:
            text += f"; {mover['name']} {_up(moved)} from {ctx.money(mover['values'][i - 1])}"
    return text, figure, value


def _register(ctx: Context, section: Dict[str, Any]) -> None:
    """Sections that are always cards, noted first, so a later breakdown can say it repeats one of them."""
    by, _, folded, _ = _breakdown(ctx, section)
    ctx.splits.setdefault(by, (_word(section, by).lower(), _split(folded, ctx.last_full)))


def trend(ctx: Context, section: Dict[str, Any]) -> Dict[str, str]:
    by, series, folded, key = _breakdown(ctx, section)
    word = _word(section, by)
    title = section.get("title") or f"By {word}"
    members = [s for s in folded if "kind" not in s]
    i = ctx.last_full
    clash = _clash([str(s["name"]) for s in series if s["name"] not in KINDS])
    split = _split(folded, i)
    dup = None
    if len(members) <= 1:
        card = False
    elif by in ALWAYS_CARDS:
        card = True
    else:
        dup = next((w for other_by, (w, other) in ctx.splits.items() if other_by != by and _same_split(split, other)), None)
        card = not dup and i >= 1 and _moved(ctx, members, i)
    card = _shown_as(section, card)
    if card:
        ctx.splits.setdefault(by, (word.lower(), split))
    chart = ctx.chart("bars", dict(ctx.axis(), series=folded, cloud=by == "cloud", label=title))
    sid = ctx.uid(word)
    text, figure, value = _quiet_breakdown(ctx, folded, members, clash, dup)
    if not card:
        return _quiet(sid, _cap(word), value, text, figure, chart)
    eyebrow = "Per month" + (" · effective cost" if key == "effective" else "") + ctx.in_progress_note()
    return _card("breakdown", sid, _cap(word), value, title, eyebrow, _say_breakdown(ctx, folded, members, clash), chart)


# ---------- decisions --------------------------------------------------------------------------------------------------

def decisions(ctx: Context, section: Dict[str, Any]) -> Dict[str, str]:
    data = ctx.decisions
    records = data.get("records") or []
    title = section.get("title", "Decisions")
    sid = ctx.uid("decisions")
    if not records:
        body = ('<div class="empty"><b>No decisions recorded yet.</b> Record one from a Terraform block and it appears here '
                'with its expected cost, then what the bill says.</div>')
        return _quiet(sid, title, "none yet", "None recorded yet", "", body)
    kinds = Counter(r.get("kind") or "recorded" for r in records)
    order = sorted(kinds, key=lambda k: ("saved", "avoided", "accepted").index(k) if k in ("saved", "avoided", "accepted") else 3)
    counted = ", ".join(f"{kinds[k]} {k}" for k in order)
    on_bill = [r for r in records if r.get("actual_monthly") is not None]
    show_expected = any(r.get("expected_monthly") for r in records)
    badge = {"saved": "b-ok", "avoided": "b-warn", "accepted": "b-grey"}
    head = "<th>Decision</th><th>Team</th>" + ('<th class="r">Expected</th>' if show_expected else "")
    head += ('<th class="r">On the bill</th>' if on_bill else "") + "<th>Status</th>"
    rows = []
    for d in records[: int(section.get("top", 8))]:
        kind = d.get("kind", "")
        cells = (f'<td><span class="badge {badge.get(kind, "b-grey")}">{esc(kind)}</span> {esc(d.get("what", ""))}'
                 + (f'<div class="why">{esc(d["why"])}</div>' if d.get("why") else "") + f'</td><td>{esc(d.get("team") or UNOWNED)}</td>')
        if show_expected:
            cells += f'<td class="r">{esc(ctx.money(d.get("expected_monthly")))}</td>'
        if on_bill:
            cells += f'<td class="r">{esc("waiting" if d.get("actual_monthly") is None else ctx.money(d["actual_monthly"]))}</td>'
        rows.append(f"<tr>{cells}<td>{esc(d.get('status', ''))}</td></tr>")
    table = f'<div class="tbl"><table><thead><tr>{head}</tr></thead><tbody>{"".join(rows)}</tbody></table></div>'
    if not _shown_as(section, bool(on_bill)):
        return _quiet(sid, title, counted, f"{counted}, none on the bill yet" if not on_bill else counted, str(len(records)), table)
    totals = data.get("totals") or {}
    say = []
    if totals.get("saved_monthly"):
        say.append(f"Saved {b(ctx.money(totals['saved_monthly']))} a month, proven by the bill.")
    if totals.get("avoided_monthly"):
        say.append(f"Avoided {b(ctx.money(totals['avoided_monthly']))} a month, an estimate that's never added to Saved.")
    if totals.get("accepted_monthly"):
        say.append(f"Accepted {b(ctx.money(totals['accepted_monthly']))} a month, chosen on purpose.")
    if data.get("accuracy"):
        say.append(f"Estimates were {esc(data['accuracy'])} on {data.get('accuracy_count', 0)} decisions on the bill.")
    text = " ".join(say) or f"{len(on_bill)} of {len(records)} decisions are on the bill."
    return _card("decisions", sid, title, counted, title, "What was chosen, and what the bill says", text, table)


SECTIONS = {"summary": summary, "history": history, "trend": trend, "runrate": runrate, "coverage": coverage, "daily": daily,
            "movers": movers, "decisions": decisions, "findings": findings}


def reconcile(ctx: Context) -> Tuple[bool, float]:
    """Every dimension must sum to the bill, month by month. This line is what lets a reader trust the page."""
    trends = ctx.trends
    ok = True
    groups = list(trends["by"].values()) + [t["series"] for t in (trends.get("tags") or {}).values()]
    for series in groups:
        for i, month_total in enumerate(trends["total"]):
            if abs(sum(s["values"][i] for s in series) - month_total) > 0.02:
                ok = False
    return ok, sum(ctx.totals)


LOGO = ('<div class="dif-logo"><div class="dif-tile"><span><span class="c-d">d</span><span class="c-i">i</span><span class="c-f">f</span>'
        '</span></div><div class="dif-word"><span class="c-d">drop</span><span class="c-i">in</span><span class="c-f">finops</span></div></div>')


def render(document: Dict[str, Any], spec: Dict[str, Any], ownership: Optional[Dict[str, Any]] = None,
           decisions_data: Optional[Dict[str, Any]] = None, masked: bool = False) -> str:
    ctx = Context(document, ownership, decisions_data)
    title = spec.get("title", "Cloud spend")
    sections = spec.get("sections", [])
    for section in sections:
        if section.get("type") not in SECTIONS:
            raise SpecError(f"Unknown section: {section.get('type')}. Sections: {', '.join(SECTIONS)}.")
    for section in sections:
        if section.get("type") == "trend" and (section.get("by", "service") in ALWAYS_CARDS or section.get("show") == "card"):
            _register(ctx, section)
    ctx.ids.add("summary")
    top, value, blocks = "", "", []
    slots: Dict[str, List[str]] = {slot: [] for slot, _ in GROUPS}
    for section in sections:
        part = SECTIONS[section["type"]](ctx, section)
        if not part:
            continue
        if part["slot"] == "digest" and section["type"] == "summary":
            top, value = part["html"], part.get("value", "")
        elif part["slot"] == "digest":
            blocks.append(part["html"])
        else:
            slots[part["slot"]].append(part["html"])
    digest = (f'<section class="digest" {_attrs("summary", "Summary", value)}><h1 class="h1">{esc(title)}</h1>'
              f'{top}{"".join(blocks)}</section>')
    groups = "".join(f'<div class="eyebrow group">{label}</div>' + "".join(slots[slot]) for slot, label in GROUPS if slots[slot])
    ok, total = reconcile(ctx)
    source = document.get("source") or {}
    check = (f'<span class="ok">Reconciled</span><span>Every chart sums to the bill: {esc(ctx.money(total))}</span>' if ok else
             '<span class="bad">Doesn\'t reconcile</span><span>A chart doesn\'t sum to the bill, so don\'t rely on this page</span>')
    where = " · ".join([f"Data through {document['as_of']}"] + list(source.get("providers") or []) + [ctx.currency])
    footer = (f'<footer class="foot">{check}<span>{esc(where)}</span><span>Computed by code, not a model</span>'
              f'<span>DIF DevTools {__version__}</span></footer>')
    payload = json.dumps({"currency": ctx.currency, "charts": ctx.charts}, separators=(",", ":"), ensure_ascii=False).replace("<", "\\u003c")
    tag = '<span class="dif-tag">Masked</span>' if masked else ""
    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            f'<meta name="dif-version" content="{__version__}"><title>{esc(title)}</title><style>{display.stylesheet()}{PAGE_CSS}</style></head><body><div class="dif">'
            f'<header class="dif-top">{LOGO}<div class="bar"></div><div class="sec">{esc(title)}</div>{tag}<div class="grow"></div>'
            f'<div class="sec">As of {esc(document["as_of"])}</div></header>'
            '<details class="dif-menu"><summary>Sections</summary><nav id="menu"></nav></details>'
            f'<div class="dif-layout"><nav class="dif-rail" id="rail"></nav><main class="dif-main">{digest}{groups}{footer}</main></div></div>'
            f'<script type="application/json" id="dif-charts">{payload}</script>'
            f'<script>{display.script()}</script><script>{display.read_asset("report.js")}</script></body></html>')


def _fingerprint(spec: Any) -> str:
    return hashlib.sha256(json.dumps(spec, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def load_spec() -> Dict[str, Any]:
    """The person's spec. A missing one, or one still exactly an earlier default, becomes the current default."""
    file = config.path("report.spec.json")
    if os.path.exists(file):
        with open(file, encoding="utf-8") as fh:
            try:
                unedited = _fingerprint(json.load(fh)) in OLD_DEFAULTS
            except ValueError:
                unedited = False
        if not unedited:
            with open(file, encoding="utf-8") as fh:
                return json.load(fh)
    shutil.copyfile(DEFAULT_SPEC, file)
    with open(file, encoding="utf-8") as fh:
        return json.load(fh)


def is_current() -> bool:
    """Whether report.html was drawn by this version, so an upgrade redraws it without anyone asking."""
    try:
        with open(config.path("report.html"), encoding="utf-8") as fh:
            head = fh.read(4096)
    except OSError:
        return False
    return f'<meta name="dif-version" content="{__version__}">' in head


def build() -> str:
    """Draw report.html from the current facts and spec."""
    document = config.read_json("facts.json")
    if document is None:
        raise SpecError("No facts yet. Run: python3 devtools.py update")
    spec = load_spec()
    spec.setdefault("title", config.load().get("title", "Cloud spend"))
    page = render(document, spec, config.read_json("ownership.json"), config.read_json("decisions.json"))
    target = config.path("report.html")
    with open(target, "w", encoding="utf-8") as fh:
        fh.write(page)
    return target


BROWSERS = ("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome", "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
            "/Applications/Chromium.app/Contents/MacOS/Chromium", "google-chrome", "chromium", "chromium-browser", "microsoft-edge", "msedge", "chrome")


def find_browser() -> Optional[str]:
    for name in BROWSERS:
        if os.path.exists(name) or shutil.which(name):
            return name
    return None


def pdf(source: Optional[str] = None, target: Optional[str] = None) -> str:
    """Print the report to PDF with a local browser, after the page has drawn its charts."""
    source = source or config.path("report.html")
    target = target or config.path("report.pdf")
    browser = find_browser()
    if not browser:
        raise SpecError("No Chrome, Edge or Chromium found for PDF. report.html opens in any browser and can be printed from there.")
    if os.path.exists(target):
        os.unlink(target)
    subprocess.run([browser, "--headless=new", "--disable-gpu", "--no-first-run", "--disable-extensions",
                    f"--user-data-dir={config.path('.browser')}", "--no-pdf-header-footer", "--print-to-pdf-no-header",
                    "--virtual-time-budget=10000", f"--print-to-pdf={target}", "file://" + os.path.abspath(source)],
                   capture_output=True, text=True, timeout=120)
    if not os.path.exists(target):
        raise SpecError("The browser didn't write a PDF. report.html opens in any browser and can be printed from there.")
    return target
