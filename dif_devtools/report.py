"""
The report: one scroll, built from the facts by code, with no model and no network.

`report.spec.json` says which sections appear and how. Chat edits that file and code redraws the page, so a
model never touches a number. Anything the facts don't hold raises an error instead of being drawn.
"""
import html
import json
import os
import shutil
import subprocess
from datetime import date
from typing import Any, Dict, List, Optional, Tuple

from . import __version__, charts, config, theme
from .charts import money, month_label, signed

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_SPEC = os.path.join(HERE, "assets", "report.spec.json")
TOP_LIMIT = 5  # the design system has five chart colours
FULL_MONTHS = 12
SYMBOLS = {"USD": "$", "CAD": "$", "AUD": "$", "EUR": "€", "GBP": "£"}
NO_TAG = "(no tag)"
OTHER = "Other"
UNOWNED = "Unowned"

SERVICE_NAMES = {
    "AmazonEC2": "EC2", "AmazonS3": "S3", "AmazonRDS": "RDS", "awskms": "KMS", "AWSSecretsManager": "Secrets Manager",
    "AmazonRoute53": "Route 53", "AmazonCloudWatch": "CloudWatch", "AWSCloudTrail": "CloudTrail", "AmazonCognito": "Cognito",
    "AmazonAthena": "Athena", "AWSLambda": "Lambda", "AmazonVPC": "VPC", "AmazonECS": "ECS", "AmazonElastiCache": "ElastiCache",
    "AWSCostExplorer": "Cost Explorer", "AWSELB": "Load Balancing", "AmazonDynamoDB": "DynamoDB", "AmazonCloudFront": "CloudFront",
    "AmazonSNS": "SNS", "AmazonSQS": "SQS", "AWSGlue": "Glue", "AmazonECR": "ECR",
}


class SpecError(Exception):
    """A spec that asks for something the report can't draw."""


def friendly(name: Any) -> str:
    text = str(name)
    return SERVICE_NAMES.get(text, text.replace(" (Amazon Bedrock Edition)", ""))


def _month_name(month: str) -> str:
    return month_label(month) if month else ""


class Context:
    def __init__(self, document: Dict[str, Any], ownership: Optional[Dict[str, Any]] = None,
                 decisions: Optional[Dict[str, Any]] = None):
        self.document = document
        self.facts = document["facts"]
        self.ownership = ownership
        self.decisions = decisions or {}
        self.symbol = SYMBOLS.get((document.get("source") or {}).get("currency", "USD"), "$")
        self.trends = self.facts["trends"]
        self.partial = bool(self.trends.get("partial_month"))
        self.keep = FULL_MONTHS + (1 if self.partial else 0)
        self.months = self.trends["months"][-self.keep:]
        self.totals = self.trends["total"][-self.keep:]
        self.last_full = len(self.months) - (2 if self.partial else 1)

    def shown(self, values: List[float]) -> List[float]:
        return values[-self.keep:]

    def money(self, value: Optional[float]) -> str:
        return money(value, self.symbol)

    def signed(self, value: Optional[float]) -> str:
        return signed(value, self.symbol)


def _fold(ctx: Context, series: List[Dict[str, Any]], top: int, key: str = "values") -> List[Dict[str, Any]]:
    """Keep the `top` largest, in design-system colour order, and fold the rest into Other, so the lines still sum."""
    series = sorted((dict(s, **{key: ctx.shown(s[key])}) for s in series),
                    key=lambda s: -sum(abs(v) for v in s[key]))
    named = [s for s in series if s["name"] not in (OTHER, NO_TAG, UNOWNED)]
    kept, rest = named[:top], named[top:]
    out = []
    for i, s in enumerate(kept):
        out.append({"name": friendly(s["name"]), "values": s[key], "color": theme.SERIES[i]})
    extra = rest + [s for s in series if s["name"] == OTHER]
    if extra:
        out.append({"name": OTHER, "values": [round(sum(v), 4) for v in zip(*[s[key] for s in extra])],
                    "color": theme.OTHER_COLOR, "muted": True})
    for s in series:
        if s["name"] in (NO_TAG, UNOWNED):
            out.append({"name": s["name"], "values": s[key], "color": theme.UNOWNED_COLOR, "muted": True})
    return out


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


def _say_trend(ctx: Context, folded: List[Dict[str, Any]]) -> str:
    """One plain sentence: what's largest in the last full month, and what moved most."""
    i = ctx.last_full
    if i < 1:
        return ""
    now, before = _month_name(ctx.months[i]), _month_name(ctx.months[i - 1])
    named = [s for s in folded if s["name"] not in (OTHER, NO_TAG, UNOWNED)]
    if not named:
        return "Nothing here carries this label yet."
    biggest = max(named, key=lambda s: s["values"][i])
    mover = max(named, key=lambda s: abs(s["values"][i] - s["values"][i - 1]))
    name = biggest["name"][:1].upper() + biggest["name"][1:]
    text = f"{name} was largest in {now} at {ctx.money(biggest['values'][i])}"
    change = mover["values"][i] - mover["values"][i - 1]
    if abs(change) < 0.005:
        return text + "."
    word = "up" if change > 0 else "down"
    if mover is biggest:
        return f"{text}, {word} {ctx.money(abs(change))} on {before}."
    return f"{text}. {mover['name']} moved most, {word} {ctx.money(abs(change))} on {before}."


def _card(title: str, body: str, sub: str = "", say: str = "") -> str:
    head = f"<h4>{html.escape(title)}</h4>"
    if sub:
        head += f'<div class="sub">{html.escape(sub)}</div>'
    if say:
        head += f'<p class="say">{html.escape(say)}</p>'
    return f'<section class="chart-card">{head}{body}</section>'


def _closed_month(ctx: Context) -> List[Dict[str, Any]]:
    """Each service, last full month against the one before. Used when a new month has no days to compare."""
    i = ctx.last_full
    rows = []
    for s in ctx.trends["by"]["service"]:
        if s["name"] == OTHER:
            continue
        values = ctx.shown(s["values"])
        now, before = values[i], values[i - 1]
        how = "started" if now and not before else "stopped" if before and not now else "n/a"
        if abs(now - before) >= 0.0001:
            rows.append({"service": s["name"], "cost_now": now, "cost_before": before, "change": round(now - before, 4), "how": how})
    return sorted(rows, key=lambda r: abs(r["change"]), reverse=True)


def _in_progress(ctx: Context) -> bool:
    return bool((ctx.facts.get("month_movement") or {}).get("services"))


def summary(ctx: Context, section: Dict[str, Any]) -> str:
    forecast = ctx.facts.get("forecast") or {}
    i = ctx.last_full
    last = ctx.totals[i] if i >= 0 else None
    last_name = _month_name(ctx.months[i]) if i >= 0 else "Last month"
    if _in_progress(ctx):
        moved = ctx.facts["month_movement"]
        change = moved.get("change") or 0
        services = sorted(moved["services"], key=lambda s: abs(s.get("change") or 0), reverse=True)
        lede = f"Spend this month is {'up' if change > 0 else 'down'} {ctx.money(abs(change))} on the same days last month."
        stats = [("This month so far", ctx.money(forecast.get("month_to_date_actual")), f"{forecast.get('days_elapsed_this_month', '?')} days in"),
                 ("Same days last month", ctx.money(moved.get("total_before")), ctx.signed(change)),
                 ("Month-end forecast", ctx.money(forecast.get("projected_calendar_month_end")), f"{forecast.get('confidence', 'n/a')} confidence"),
                 (f"{last_name} total", ctx.money(last), "last full month")]
    else:
        before = ctx.totals[i - 1] if i >= 1 else None
        change = (last or 0) - (before or 0)
        before_name = _month_name(ctx.months[i - 1]) if i >= 1 else ""
        services = _closed_month(ctx) if i >= 1 else []
        lede = f"{last_name} closed at {ctx.money(last)}, {'up' if change > 0 else 'down'} {ctx.money(abs(change))} on {before_name}."
        stats = [(f"{last_name} total", ctx.money(last), "last full month"), (f"{before_name} total", ctx.money(before), ctx.signed(change)),
                 ("Next 30 days", ctx.money(forecast.get("projected_next_30d")), f"{forecast.get('confidence', 'n/a')} confidence"),
                 ("12 months", ctx.money(sum(ctx.totals[:i + 1])), "last 12 full months")]
    if services:
        lede += f" The biggest move is {friendly(services[0]['service'])}, {ctx.signed(services[0].get('change'))}."
    cells = "".join(f'<div class="stat"><div class="k">{html.escape(k)}</div><div class="v">{v}</div><div class="d">{html.escape(d)}</div></div>'
                    for k, v, d in stats)
    return f'<p class="lede">{html.escape(lede)}</p><div class="stats">{cells}</div>'


def history(ctx: Context, section: Dict[str, Any]) -> str:
    count = int(section.get("months", ctx.keep))
    months, totals = ctx.months[-count:], ctx.totals[-count:]
    labels = [month_label(m) for m in months]
    tips = [f"{m}: {ctx.money(t)}" for m, t in zip(months, totals)]
    body = charts.bars(labels, totals, tips, ctx.symbol, partial_last=ctx.partial)
    full = totals[:-1] if ctx.partial else totals
    say = ""
    if full:
        peak = max(range(len(full)), key=lambda n: full[n])
        say = (f"{ctx.money(sum(full))} over the last {len(full)} full months, peaking at {ctx.money(full[peak])} in "
               f"{_month_name(months[peak])}.")
    return _card(section.get("title", "12-month history"), body, "Billed spend per month" + (", lighter bar is in progress" if ctx.partial else ""), say)


def trend(ctx: Context, section: Dict[str, Any]) -> str:
    by = section.get("by", "service")
    top = min(int(section.get("top", TOP_LIMIT)), TOP_LIMIT)
    key = "effective" if section.get("cost") == "effective" else "values"
    series = _series_for(ctx, by)
    if key == "effective" and series and "effective" not in series[0]:
        key = "values"
    folded = _fold(ctx, series, top, key)
    if by == "cloud":
        for s in folded:
            s["color"] = theme.CLOUDS.get(s["name"], s["color"])
    label = by[4:] if by.startswith("tag:") else by
    title = section.get("title", f"Spend by {label}")
    say = _say_trend(ctx, folded)
    if by == "cloud" and len(folded) == 1:
        say = f"One cloud on this bill: {folded[0]['name']}."
    body = charts.lines(ctx.months, folded, ctx.symbol, partial_last=ctx.partial) + charts.legend(folded)
    sub = "Per month" + (", dotted line is the month in progress" if ctx.partial else "")
    return _card(title, body, sub, say)


def runrate(ctx: Context, section: Dict[str, Any]) -> str:
    """Average spend per day, so short months and the month in progress compare fairly."""
    as_of = date.fromisoformat(ctx.document["as_of"])
    days = []
    for m in ctx.months:
        year, number = int(m[:4]), int(m[5:7])
        last = date(year + (number == 12), number % 12 + 1, 1).toordinal() - date(year, number, 1).toordinal()
        days.append(as_of.day if m == ctx.trends.get("partial_month") else last)
    values = [round(t / d, 4) for t, d in zip(ctx.totals, days)]
    line = [{"name": "Per day", "values": values, "color": theme.CORAL}]
    body = charts.lines(ctx.months, line, ctx.symbol)
    i = ctx.last_full
    say = ""
    if i >= 1:
        change = values[i] - values[i - 1]
        word = "higher" if change > 0 else "lower"
        say = (f"{_month_name(ctx.months[i])} ran at {ctx.money(values[i])} a day, {ctx.money(abs(change))} {word} than "
               f"{_month_name(ctx.months[i - 1])}.")
    return _card(section.get("title", "Daily run rate"), body, "Average spend per day, by month", say)


def coverage(ctx: Context, section: Dict[str, Any]) -> str:
    """How much of the bill has an owner, month by month. This is the line allocation work moves."""
    series = _series_for(ctx, section.get("by", "team"))
    gap = next((ctx.shown(s["values"]) for s in series if s["name"] in (NO_TAG, UNOWNED)), [0.0] * len(ctx.months))
    values = [round(100 * (1 - g / t), 1) if t > 0 else 0.0 for g, t in zip(gap, ctx.totals)]
    line = [{"name": "With an owner", "values": values, "color": theme.TEAL}]
    body = charts.lines(ctx.months, line, ctx.symbol, fmt=lambda v: f"{v:.0f}%")
    i = ctx.last_full
    say = f"{values[i]:.0f}% of {_month_name(ctx.months[i])}'s spend has an owner." if i >= 0 else ""
    return _card(section.get("title", "Spend with an owner"), body, "Share of each month's spend", say)


def daily(ctx: Context, section: Dict[str, Any]) -> str:
    count = int(section.get("days", 30))
    rows = (ctx.facts["account_summary"].get("daily_trend") or [])[-count:]
    labels = [r["date"][5:] for r in rows]
    tips = [f'{r["date"]}: {ctx.money(r.get("cost"))}' for r in rows]
    body = charts.bars(labels, [r.get("cost") or 0 for r in rows], tips, ctx.symbol, color=theme.TEAL, every=max(1, len(rows) // 6))
    return _card(section.get("title", "Daily spend"), body, f"Last {len(rows)} days")


def _how(service: Dict[str, Any]) -> str:
    for line in service.get("usage_types") or []:
        if line.get("kind") and line["kind"] != "no usage quantity in the bill":
            return line["kind"]
    return "tax only" if service.get("usage_types") else "n/a"


def movers(ctx: Context, section: Dict[str, Any]) -> str:
    closed = not _in_progress(ctx)
    rows = _closed_month(ctx) if closed else ctx.facts["month_movement"]["services"]
    if section.get("sort", "change") == "now":
        rows = sorted(rows, key=lambda s: s.get("cost_now") or 0, reverse=True)
    else:
        rows = sorted(rows, key=lambda s: abs(s.get("change") or 0), reverse=True)
    rows = rows[: int(section.get("top", 6))]
    reasons = {d["service"]: d for d in (ctx.decisions.get("records") or []) if d.get("service")}
    i = ctx.last_full
    sub = (f"{_month_name(ctx.months[i])} against {_month_name(ctx.months[i - 1])}" if closed and i >= 1
           else "This month against the same days last month")
    # The Why? button says where its row came from, so the agent reads the same numbers the reader sees.
    source = "trends.json" if closed else "month_movement.json"
    hows = [r.get("how") or _how(r) for r in rows]
    show_how = any(h != "n/a" for h in hows)
    head = "<th>How</th>" if show_how else ""
    body = [f'<table><thead><tr><th>Service</th><th class="num">Now</th><th class="num">Before</th><th class="num">Change</th>{head}'
            '<th>Why</th></tr></thead><tbody>']
    for r, how in zip(rows, hows):
        decided = reasons.get(r.get("service"))
        why = (f'<span class="why">{html.escape(decided["why"])}</span>' if decided else '<span class="none">No reason on record</span>')
        target = json.dumps({"label": friendly(r.get("service")), "service": r.get("service"), "change": ctx.signed(r.get("change")),
                             "window": sub[:1].lower() + sub[1:], "source": source})
        why += f' <button class="why-button" data-why="{html.escape(target, quote=True)}">Why?</button>'
        body.append(f'<tr><td>{html.escape(friendly(r.get("service")))}</td><td class="num">{ctx.money(r.get("cost_now"))}</td>'
                    f'<td class="num">{ctx.money(r.get("cost_before"))}</td><td class="num">{ctx.signed(r.get("change"))}</td>'
                    + (f'<td>{html.escape(how)}</td>' if show_how else "") + f'<td>{why}</td></tr>')
    body.append("</tbody></table>")
    return _card(section.get("title", "What moved"), "".join(body), sub)


def decisions(ctx: Context, section: Dict[str, Any]) -> str:
    data = ctx.decisions
    records = data.get("records") or []
    if not records:
        body = ('<p class="say">No decisions recorded yet. Record one from a Terraform block and it appears here with its '
                'expected cost, then what the bill says.</p>')
        return _card(section.get("title", "Decisions"), body)
    totals = data.get("totals") or {}
    cells = (f'<div class="stat"><div class="k">Saved, bill-proven</div><div class="v">{ctx.money(totals.get("saved_monthly"))}</div><div class="d">per month</div></div>'
             f'<div class="stat"><div class="k">Avoided, estimate</div><div class="v">{ctx.money(totals.get("avoided_monthly"))}</div><div class="d">per month, never added to saved</div></div>'
             f'<div class="stat"><div class="k">Accepted</div><div class="v">{ctx.money(totals.get("accepted_monthly"))}</div><div class="d">per month, chosen on purpose</div></div>'
             f'<div class="stat"><div class="k">Estimate accuracy</div><div class="v">{html.escape(str(data.get("accuracy") or "n/a"))}</div><div class="d">{data.get("accuracy_count", 0)} decisions on the bill</div></div>')
    badge = {"saved": "b-green", "avoided": "b-teal", "accepted": "b-grey"}
    rows = ['<table><thead><tr><th>Decision</th><th>Team</th><th class="num">Expected</th><th class="num">On the bill</th><th>Status</th></tr></thead><tbody>']
    for d in records[: int(section.get("top", 8))]:
        kind = d.get("kind", "")
        waiting = "waiting" if d.get("status") == "Waiting for the bill" else "n/a"
        actual = waiting if d.get("actual_monthly") is None else ctx.money(d["actual_monthly"])
        rows.append(f'<tr><td><span class="badge {badge.get(kind, "b-grey")}">{html.escape(kind)}</span> {html.escape(d.get("what", ""))}'
                    f'<div class="why">{html.escape(d.get("why", ""))}</div></td><td>{html.escape(d.get("team") or UNOWNED)}</td>'
                    f'<td class="num">{ctx.money(d.get("expected_monthly"))}</td><td class="num">{actual}</td><td>{html.escape(d.get("status", ""))}</td></tr>')
    rows.append("</tbody></table>")
    return _card(section.get("title", "Decisions"), f'<div class="stats">{cells}</div>' + "".join(rows), "What was chosen, and what the bill says")


def findings(ctx: Context, section: Dict[str, Any]) -> str:
    rows = (ctx.facts.get("findings") or [])[: int(section.get("top", 5))]
    if not rows:
        return ""
    body = ["<table><tbody>"]
    for f in rows:
        cost = (f.get("context") or {}).get("matched_cost")
        body.append(f'<tr><td>{html.escape(str(f.get("label")))}</td><td class="num">{ctx.money(cost)}</td></tr>')
    body.append("</tbody></table>")
    return _card(section.get("title", "Worth a look"), "".join(body), "From the checks that ran on this bill")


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


def render(document: Dict[str, Any], spec: Dict[str, Any], ownership: Optional[Dict[str, Any]] = None,
           decisions_data: Optional[Dict[str, Any]] = None) -> str:
    ctx = Context(document, ownership, decisions_data)
    title = spec.get("title", "Cloud spend")
    parts = []
    for section in spec.get("sections", []):
        kind = section.get("type")
        if kind not in SECTIONS:
            raise SpecError(f"Unknown section: {kind}. Sections: {', '.join(SECTIONS)}.")
        parts.append(SECTIONS[kind](ctx, section))
    ok, total = reconcile(ctx)
    check = (f'<span class="ok">Reconciled.</span> Every chart sums to the bill: {ctx.money(total)} across the months shown.'
             if ok else '<span class="bad">Doesn\'t reconcile.</span> A chart doesn\'t sum to the bill, so don\'t rely on this page.')
    source = document.get("source") or {}
    clouds = ", ".join(source.get("providers") or [])
    footer = (f'<footer>{check} Data through {html.escape(document["as_of"])}, from {html.escape(clouds)}. Amounts in '
              f'{html.escape(source.get("currency", "USD"))}. Computed from the bill by code, not by a model. DIF DevTools {__version__}.</footer>')
    logo = ('<div class="logo-tile"><div class="glyphs"><span class="g-d">d</span><span class="g-i">i</span><span class="g-f">f</span></div></div>'
            '<div class="logo-word"><span class="drop">drop</span><span class="in">in</span><span class="finops">finops</span></div>')
    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            f'<title>{html.escape(title)}</title><style>{theme.stylesheet()}</style></head><body>'
            f'<div class="topbar">{logo}<div class="topbar-divider"></div><div class="topbar-section">Cloud spend</div>'
            f'<div class="topbar-spacer"></div><div class="topbar-section">As of {html.escape(document["as_of"])}</div></div>'
            f'<main><h1>{html.escape(title)}</h1>{"".join(parts)}{footer}</main></body></html>')


def load_spec() -> Dict[str, Any]:
    file = config.path("report.spec.json")
    if not os.path.exists(file):
        shutil.copyfile(DEFAULT_SPEC, file)
    with open(file, encoding="utf-8") as fh:
        return json.load(fh)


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
    """Print the report to PDF with a local browser. Without one, the HTML still opens and prints anywhere."""
    source = source or config.path("report.html")
    target = target or config.path("report.pdf")
    browser = find_browser()
    if not browser:
        raise SpecError("No Chrome, Edge or Chromium found for PDF. report.html opens in any browser and can be printed from there.")
    subprocess.run([browser, "--headless=new", "--disable-gpu", "--no-first-run", "--disable-extensions",
                    f"--user-data-dir={config.path('.browser')}", "--no-pdf-header-footer", "--print-to-pdf-no-header",
                    f"--print-to-pdf={target}", "file://" + os.path.abspath(source)],
                   capture_output=True, text=True, timeout=120)
    if not os.path.exists(target):
        raise SpecError("The browser didn't write a PDF. report.html opens in any browser and can be printed from there.")
    return target
