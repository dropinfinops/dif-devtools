"""
The option not taken, priced: the same usage the bill shows, at the other option's list price.

Nobody types this number. A rule in assets/alternatives.json says which swap a block allows (a Claude model for another,
gp2 for gp3, x86 for Arm). Each bill line is then repriced by the ratio of the two list prices, so the person's own
discount carries over and the figure moves with their usage. A price the list doesn't hold, or holds twice, leaves the
option unpriced rather than guessed.

Prices are read from the AWS Price List during Update, the one step that already reaches the cloud, and kept in
prices.json with the day each was read. Everything else reads that file and never the network. AWS only for now.
docs/alternatives.md says the same in words.
"""
import json
import os
import re
import subprocess
from datetime import date
from typing import Any, Callable, Dict, Iterable, List, Optional, Tuple

from . import cli, config

HERE = os.path.dirname(os.path.abspath(__file__))
RULES_FILE = os.path.join(HERE, "assets", "alternatives.json")
PRICE_REGION = "us-east-1"  # the Price List API answers from here for every region's prices
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()

Need = Tuple[str, Tuple[Tuple[str, str], ...]]  # service code, filters


def rules() -> Dict[str, Any]:
    with open(RULES_FILE, encoding="utf-8") as fh:
        return json.load(fh)


def day_label(day: str) -> str:
    return f"{MONTHS[int(day[5:7]) - 1]} {int(day[8:10])}"


def cache_key(need: Need) -> str:
    code, filters = need
    return code + "|" + "|".join(f"{k}={v}" for k, v in filters)


def _need(code: str, usage_type: str, product: Optional[str] = None) -> Need:
    filters = (("servicename", product),) if product else ()
    return code, filters + (("usagetype", usage_type),)


def _value(rule: Dict[str, Any], value: str) -> str:
    return (rule.get("names") or {}).get(value, value)


def _billed(block: Dict[str, Any]) -> List[Dict[str, Any]]:
    return [line for line in block.get("lines") or [] if abs(line.get("effective_cost") or 0) > 0]


def plan(block: Dict[str, Any], rule_set: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Which rule fits this block, and for each bill line the two list prices to compare: its own, and the other option's.

    A line with no counterpart costs the same either way, unless the rule says the other option includes it for free
    (gp2 has no separate IOPS charge, so a gp3 IOPS line costs nothing on gp2)."""
    lines = _billed(block)
    if not lines:
        return None
    for rule in rule_set.get("rules", []):
        pattern = re.compile(rule["pattern"])
        code = rule["service_code"]
        if rule["match"] == "service":
            found = pattern.search(block.get("service") or "")
            if not found or found.group("v") not in rule["swap"]:
                continue
            value, other = found.group("v"), rule["swap"][found.group("v")]
            own, alt = block["service"], rule["product"].format(other)
            pairs = [(line, _need(code, line["usage_type"], own), _need(code, line["usage_type"], alt)) for line in lines]
        else:
            hits = [(line, pattern.search(line.get("usage_type") or "")) for line in lines]
            hits = [(line, m) for line, m in hits if m and m.group("v") in rule["swap"]]
            if not hits:
                continue
            value = max(hits, key=lambda h: abs(h[0]["effective_cost"]))[1].group("v")
            other = rule["swap"][value]
            free = re.compile(rule["free_on_other"]) if rule.get("free_on_other") else None
            pairs = []
            for line in lines:
                usage = line.get("usage_type") or ""
                m = pattern.search(usage)
                if m and m.group("v") == value:
                    swapped = usage[:m.start("v")] + other + usage[m.end("v"):]
                    pairs.append((line, _need(code, usage), _need(code, swapped)))
                elif free and free.search(usage):
                    pairs.append((line, None, "free"))
                else:
                    pairs.append((line, None, None))
        return {"rule": rule["name"], "value": _value(rule, value), "other": _value(rule, other),
                "own_label": rule["label"].format(_value(rule, value)), "label": rule["label"].format(_value(rule, other)), "pairs": pairs}
    return None


def needs(block: Dict[str, Any], rule_set: Dict[str, Any]) -> List[Need]:
    found = plan(block, rule_set)
    out: List[Need] = []
    for _, own, alt in (found or {}).get("pairs", []):
        out += [n for n in (own, alt) if isinstance(n, tuple)]
    return out


def price(block: Dict[str, Any], rule_set: Dict[str, Any], rates: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """The block's last 30 days at the other option's price, from cached list prices. None if any price is missing."""
    found = plan(block, rule_set)
    if not found:
        return None
    own_total, alt_total, read = 0.0, 0.0, []
    for line, own, alt in found["pairs"]:
        cost = line["effective_cost"]
        own_total += cost
        if own is None:
            alt_total += 0.0 if alt == "free" else cost
            continue
        a, b = rates.get(cache_key(own)) or {}, rates.get(cache_key(alt)) or {}
        if not a.get("usd") or b.get("usd") is None:
            return None
        alt_total += cost * b["usd"] / a["usd"]
        read += [a.get("read"), b.get("read")]
    if own_total <= 0:
        return None
    day = min(d for d in read if d) if any(read) else None
    return {"rule": found["rule"], "value": found["value"], "other": found["other"], "own_label": found["own_label"], "label": found["label"],
            "own_monthly": round(own_total, 6), "monthly": round(alt_total, 6), "ratio": round(alt_total / own_total, 6), "read": day,
            "source": f"AWS price list, read {day_label(day)}" if day else "AWS price list"}


def fetch(need: Need, profile: str) -> Optional[float]:
    """One list price from the AWS Price List, in USD. None when the list has no such product, or more than one price for it."""
    code, filters = need
    query = json.dumps([{"Type": "TERM_MATCH", "Field": k, "Value": v} for k, v in filters])
    try:
        command = cli.command(["aws", "pricing", "get-products", "--region", PRICE_REGION, "--service-code", code, "--filters", query,
                               "--max-items", "10", "--output", "json"])
    except cli.UnsafeArgument as error:     # an AWS CLI v1 launcher on Windows; the filters hold double quotes
        raise RuntimeError(str(error))
    out = subprocess.run(command, env=config.aws_env(profile), capture_output=True, text=True, timeout=60)
    if out.returncode:
        raise RuntimeError((out.stderr or "the price list didn't answer").strip().splitlines()[-1])
    return read_price(out.stdout)


def read_price(text: str) -> Optional[float]:
    """The one on-demand price in a Price List answer, from its first tier. None for no product, or for two that disagree."""
    found = set()
    for raw in json.loads(text or "{}").get("PriceList", []):
        product = json.loads(raw) if isinstance(raw, str) else raw
        for term in (product.get("terms") or {}).get("OnDemand", {}).values():
            for dim in term.get("priceDimensions", {}).values():
                if str(dim.get("beginRange", "0")) in ("0", "0.0") and "USD" in dim.get("pricePerUnit", {}):
                    found.add(float(dim["pricePerUnit"]["USD"]))
    return found.pop() if len(found) == 1 else None


def _stale(entry: Optional[Dict[str, Any]], today: date, max_age: int) -> bool:
    return not entry or not entry.get("read") or (today - date.fromisoformat(entry["read"])).days > max_age


def block_id(block: Dict[str, Any]) -> str:
    return f"{block.get('stack')}|{block.get('address')}"


def refresh(blocks: Iterable[Dict[str, Any]], profile: str, window: Dict[str, Any], get: Callable[[Need, str], Optional[float]] = fetch,
            today: Optional[date] = None) -> Dict[str, Any]:
    """Read the list prices the blocks on the bill need, if not read in the last month, then reprice each block.

    A block keeps its last pricing when it drops off the bill, so a fork can still be shown from its last billed days."""
    today = today or date.today()
    rule_set = rules()
    cache = config.read_json("prices.json", default={}) or {}
    rates, priced = cache.setdefault("rates", {}), cache.setdefault("blocks", {})
    blocks = [b for b in blocks if b.get("status") == "billed"]
    errors: List[str] = []
    for need in {n for b in blocks for n in needs(b, rule_set)}:
        key = cache_key(need)
        if not _stale(rates.get(key), today, rule_set.get("max_age_days", 30)) or errors:
            continue
        try:
            rates[key] = {"usd": get(need, profile), "read": today.isoformat()}
        except (RuntimeError, OSError, ValueError, subprocess.TimeoutExpired) as error:
            errors.append(str(error))  # one failure means the rest would fail too: stop asking, and use what's cached
    for b in blocks:
        result = price(b, rule_set, rates)
        if result:
            priced[block_id(b)] = dict(result, window={"from": window.get("from"), "to": window.get("to")})
    cache["error"] = errors[0] if errors else None
    config.write_json(cache, "prices.json")
    return cache


def cached(block: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """This block's other option, as last priced. Read from disk only."""
    return ((config.read_json("prices.json", default={}) or {}).get("blocks") or {}).get(block_id(block))
