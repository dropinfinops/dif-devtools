"""
Charts as plain SVG, drawn from numbers already computed. No scripts, so a chart looks the same in a browser,
an editor panel and a PDF. The rules live here, not in a prompt: one axis, thin marks, a label on each line,
a legend when there's more than one series, and a month still in progress drawn dashed so it can't read as a fall.
"""
import html
from typing import Callable, Dict, List, Optional, Sequence, Tuple

from . import theme

WIDTH = 816
Series = Dict[str, object]


def money(value: Optional[float], symbol: str = "$") -> str:
    value = value or 0
    sign = "-" if value < 0 else ""
    size = abs(value)
    if size >= 1000:
        return f"{sign}{symbol}{size:,.0f}"
    if size >= 0.01 or size == 0:
        return f"{sign}{symbol}{size:,.2f}"
    return f"{sign}{symbol}{size:.4f}"


def signed(value: Optional[float], symbol: str = "$") -> str:
    return ("+" if (value or 0) > 0 else "") + money(value, symbol)


def _step(top: float) -> float:
    for scale in (0.001, 0.01, 0.1, 1, 10, 100, 1000, 10000, 100000, 1000000):
        for m in (1, 2, 2.5, 5):
            if top / (m * scale) <= 4:
                return m * scale
    return top / 4


def _axis(peak: float) -> Tuple[float, float]:
    peak = peak if peak > 0 else 1.0
    step = _step(peak)
    count = int(peak / step)
    return (count if count * step >= peak else count + 1) * step, step


def _gridlines(axis_top: float, step: float, left: int, right: int, top: int, plot_h: float, fmt: Callable[[float], str]) -> List[str]:
    out = []
    tick = 0.0
    while tick <= axis_top + 1e-9:
        y = top + plot_h - plot_h * tick / axis_top
        out.append(f'<line x1="{left}" x2="{right}" y1="{y:.1f}" y2="{y:.1f}" class="grid"/>')
        out.append(f'<text x="{left - 8}" y="{y + 3.5:.1f}" text-anchor="end" class="tick">{fmt(tick)}</text>')
        tick += step
    return out


def month_label(month: str) -> str:
    names = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
    return names[int(month[5:7]) - 1] if len(month) >= 7 else month


def _round_top(x: float, y: float, width: float, base: float) -> str:
    r = min(4.0, width / 2, max(base - y, 0))
    return (f"M{x:.1f},{base:.1f} V{y + r:.1f} Q{x:.1f},{y:.1f} {x + r:.1f},{y:.1f} "
            f"H{x + width - r:.1f} Q{x + width:.1f},{y:.1f} {x + width:.1f},{y + r:.1f} V{base:.1f} Z")


def bars(labels: Sequence[str], values: Sequence[float], tips: Sequence[str], symbol: str = "$", partial_last: bool = False,
         color: str = theme.CORAL, every: int = 1) -> str:
    """Bars on one axis from zero, the largest labelled."""
    height, left, right, top, bottom = 220, 58, 8, 20, 24
    plot_w, plot_h = WIDTH - left - right, height - top - bottom
    axis_top, step = _axis(max(list(values) + [0.0]))
    gap = 3
    bar = max(3.0, plot_w / max(len(values), 1) - gap)
    out = [f'<svg viewBox="0 0 {WIDTH} {height}" role="img" xmlns="http://www.w3.org/2000/svg">']
    out += _gridlines(axis_top, step, left, WIDTH - right, top, plot_h, lambda v: money(v, symbol))
    base = top + plot_h
    best = max(range(len(values)), key=lambda i: values[i]) if len(values) else -1
    for i, value in enumerate(values):
        x = left + i * (bar + gap)
        y = base - plot_h * max(value, 0) / axis_top
        fill = f'fill="{color}"'
        if partial_last and i == len(values) - 1:
            fill = f'fill="{color}" fill-opacity="0.38"'
        out.append(f'<path {fill} d="{_round_top(x, y, bar, base)}"><title>{html.escape(tips[i])}</title></path>')
        if i % every == 0:
            out.append(f'<text x="{x + bar / 2:.1f}" y="{height - 7}" text-anchor="middle" class="tick">{html.escape(labels[i])}</text>')
        if i == best and value > 0:
            out.append(f'<text x="{x + bar / 2:.1f}" y="{y - 5:.1f}" text-anchor="middle" class="peak">{money(value, symbol)}</text>')
    out.append("</svg>")
    return "".join(out)


def _spread(wanted: List[float], gap: float, low: float, high: float) -> List[float]:
    """Move end labels apart just enough to stay readable, keeping their order."""
    order = sorted(range(len(wanted)), key=lambda i: wanted[i])
    placed = list(wanted)
    for a, b in zip(order, order[1:]):
        if placed[b] - placed[a] < gap:
            placed[b] = placed[a] + gap
    overflow = placed[order[-1]] - high if order else 0
    if overflow > 0:
        placed[order[-1]] -= overflow
        for a, b in zip(reversed(order[:-1]), reversed(order[1:])):
            if placed[b] - placed[a] < gap:
                placed[a] = placed[b] - gap
    return [max(low, p) for p in placed]


def lines(months: Sequence[str], series: Sequence[Series], symbol: str = "$", partial_last: bool = False,
          fmt: Optional[Callable[[float], str]] = None) -> str:
    """Trend lines on one axis. Every series has a colour and a name; each line is labelled at its end."""
    fmt = fmt or (lambda v: money(v, symbol))
    height, left, right, top, bottom = 250, 58, 158, 14, 24
    plot_w, plot_h = WIDTH - left - right, height - top - bottom
    peak = max([max(s["values"]) for s in series if s["values"]] + [0.0])  # type: ignore[arg-type]
    axis_top, step = _axis(peak)
    out = [f'<svg viewBox="0 0 {WIDTH} {height}" role="img" xmlns="http://www.w3.org/2000/svg">']
    out += _gridlines(axis_top, step, left, WIDTH - right, top, plot_h, fmt)
    base = top + plot_h
    spacing = plot_w / max(len(months) - 1, 1)
    x_of = lambda i: left + i * spacing
    y_of = lambda v: base - plot_h * max(v, 0) / axis_top
    for i, month in enumerate(months):
        if len(months) <= 14 or i % 2 == 0:
            out.append(f'<text x="{x_of(i):.1f}" y="{height - 7}" text-anchor="middle" class="tick">{month_label(month)}</text>')
    ends = []
    for s in series:
        values = s["values"]
        color = s["color"]
        dash = ' stroke-dasharray="3 4"' if s.get("muted") else ""
        count = len(values)  # type: ignore[arg-type]
        solid = count - 1 if partial_last and count > 1 else count
        points = " ".join(f"{x_of(i):.1f},{y_of(values[i]):.1f}" for i in range(solid))  # type: ignore[index]
        out.append(f'<polyline fill="none" stroke="{color}" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"{dash} points="{points}"/>')
        if partial_last and count > 1:
            out.append(f'<line x1="{x_of(count - 2):.1f}" y1="{y_of(values[count - 2]):.1f}" x2="{x_of(count - 1):.1f}" '  # type: ignore[index]
                       f'y2="{y_of(values[count - 1]):.1f}" stroke="{color}" stroke-width="2" stroke-dasharray="2 5" stroke-linecap="round"/>')  # type: ignore[index]
        for i, value in enumerate(values):  # type: ignore[arg-type]
            tip = f"{s['name']}, {months[i]}: {fmt(value)}"
            out.append(f'<circle cx="{x_of(i):.1f}" cy="{y_of(value):.1f}" r="9" fill="transparent"><title>{html.escape(tip)}</title></circle>')
        last = values[-1]  # type: ignore[index]
        hollow = "#FFFFFF" if partial_last else color
        out.append(f'<circle cx="{x_of(count - 1):.1f}" cy="{y_of(last):.1f}" r="4" fill="{hollow}" stroke="{color}" stroke-width="2"/>')
        ends.append((str(s["name"]), last, y_of(last)))
    placed = _spread([e[2] + 3.5 for e in ends], 13, top + 8, base + 2)
    for (name, last, _), y in zip(ends, placed):
        label = name if len(name) <= 17 else name[:16] + "…"
        out.append(f'<text x="{WIDTH - right + 10:.1f}" y="{y:.1f}" class="end">{html.escape(label)} '
                   f'<tspan class="tick">{fmt(last)}</tspan></text>')
    out.append("</svg>")
    return "".join(out)


def legend(series: Sequence[Series]) -> str:
    keys = "".join(f'<span class="key"><span class="dot" style="background:{s["color"]}"></span>{html.escape(str(s["name"]))}</span>'
                   for s in series)
    return f'<div class="chart-legend">{keys}</div>'
