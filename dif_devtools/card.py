"""
What the record card says about cost, worked out by code before anyone types a word: the option not taken, what the
block costs now (or is expected to cost once the edit lands), and which kind the direction points to.

The person confirms the kind. They never type a number: every figure here comes from the bill or a dated list price.
"""
from typing import Any, Dict, Optional

from . import config, decisions, page, prices


def fork(file: str, block: str, edit: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    found = decisions.find_block(block, file)
    other = prices.cached(found) if found else None
    both = decisions.fork_for(found, other, edit or None)
    currency = ((config.read_json("facts.json", default={}) or {}).get("source") or {}).get("currency", "USD")
    f = page.Fmt(currency)
    out: Dict[str, Any] = {"suggested": both["suggested"], "can_avoid": both["priced"], "instead": None}
    if both["instead"]:
        est = both["est"]
        out["instead"] = {"label": both["instead"], "figure": ("~" if est else "") + f.m(both["rejected"]) + "/mo", "est": est,
                          "source": (both["source"] if est else "From the bill, last 30 days") + " · by DIF"}
    if both["baseline"] is None:
        out.update(now_label="Now", now="Not on the bill yet", gap=None)
    elif both["instead"] and not both["est"]:
        # An edit not yet applied: the bill still shows the option being replaced, so what matters is the cost expected after.
        expected, base = both["expected"], both["baseline"]
        priced = other and expected != base
        out.update(now_label="Expected", now=("~" + f.m(expected) + "/mo at list price") if priced else "Not priced until it's on the bill",
                   gap=None if not priced or decisions.same(expected, base) else
                   (f"~{f.m(base - expected)} less" if expected < base else f"~{f.m(expected - base)} more"))
    else:
        now, alt = both["baseline"], both["rejected"]
        out.update(now_label="Now", now=f"{f.m(now)}/mo on the bill",
                   gap=None if alt is None or decisions.same(now, alt) else (f"~{f.m(alt - now)} less" if alt > now else f"~{f.m(now - alt)} more"))
    out["file"] = decisions.file_name(block)
    return out
