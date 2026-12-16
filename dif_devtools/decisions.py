"""
Decision records: one small file per Terraform block, drafted by DIF and confirmed by a person, then checked against the bill.

The file is named after the block and never moves, so a new decision is a diff on the same file. Git holds the history,
which is why there's no date in the name and no version list inside.

A decision is a fork: what the bill says now, against the option not taken. Nobody types either number. "Now" is the bill.
The option not taken is the bill before the change, or the same usage at the other option's list price (prices.py), or
there's none. Three kinds, and they never add together. Saved is proven by the bill. Avoided is an estimate of a path not
taken, so it stops counting at its review date unless reconfirmed. Accepted is spend chosen on purpose, with its reason.
"""
import glob
import hashlib
import os
import re
import subprocess
from collections import defaultdict
from datetime import date, timedelta
from typing import Any, Dict, List, Optional, Set, Tuple

from . import config, prices

KINDS = ("saved", "avoided", "accepted")
DEFAULT_REVIEW_DAYS = 90
TOLERANCE = 1.10
CHECK_DAYS = 30  # an estimate is checked against the bill once a decision has this many billed days
RECENT_DAYS = 14  # the facts keep this many days per resource
STOPPED_DAYS = 3  # a block whose last bill line is at least this old has stopped billing
FIELDS = ("kind", "what", "who", "team", "block", "file", "service", "date", "review", "baseline_monthly", "expected_monthly",
          "rejected_monthly", "instead", "instead_source", "instead_ratio", "why_by", "reconfirmed")
NUMBERS = ("baseline_monthly", "expected_monthly", "rejected_monthly", "instead_ratio")
FROM_THE_BILL = "Bill before the change"
BEFORE = "Bill before the decision"
NOT_YET = "Not on the bill yet"
NOT_BILLED = "Not on the bill: no bill line for this block in the bills read"
NOT_FOUND = "Block not found"
UNREADABLE = "Can't read this record"
DUPLICATE = "Another file holds this block, not counted"
SKIP_FOLDERS = (".git", ".terraform", "node_modules")


def same(a: Optional[float], b: Optional[float]) -> bool:
    """Two monthly costs within 2% (and half a cent) of each other count as the same."""
    if a is None or b is None:
        return False
    return abs(a - b) <= max(0.005, 0.02 * max(abs(a), abs(b)))


def file_name(block: str) -> str:
    """The address without module indexes: a block is one block, however many instances it makes.

    Dots become dashes because Terraform repos ignore `*.tfstate.*`, and a bucket called tfstate would otherwise never reach git.
    """
    return re.sub(r"[^A-Za-z0-9_-]+", "-", re.sub(r"\[[^\]]*\]", "", block)).strip("-") + ".md"


def folder_for(file: str) -> str:
    """Records live beside the stack: decisions/ in its root, so they're reviewed in the PR with the change."""
    best = ""
    for stack in config.load().get("stacks", []):
        root = os.path.abspath(stack["root"])
        if os.path.abspath(file).startswith(root + os.sep) and len(root) > len(best):
            best = root
    if not best:
        raise SystemExit(f"{file} isn't in a stack dif knows. Add its folder to stacks in config.json.")
    return os.path.join(best, "decisions")


def _git_user(folder: str) -> str:
    out = subprocess.run(["git", "-C", os.path.dirname(folder), "config", "user.name"], capture_output=True, text=True)
    return out.stdout.strip() or os.environ.get("USER", "unknown")


def _one_line(value: Any) -> str:
    return " ".join(str(value).split())


def ignored_by_git(file: str) -> bool:
    """Git holds a decision's history, so a record git ignores has none."""
    folder = os.path.dirname(os.path.dirname(file))
    return subprocess.run(["git", "-C", folder, "check-ignore", "-q", file], capture_output=True).returncode == 0


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def render(record: Dict[str, Any], why: str) -> str:
    lines = ["---"] + [f"{k}: {_one_line(record[k])}" for k in FIELDS if record.get(k) not in (None, "")] + ["---", "", why.strip(), ""]
    return "\n".join(lines)


def real_record(folder: str, target: str) -> bool:
    """A record is a real file in its stack's own decisions/: not a link, not under a linked folder, and inside the stack once
    every link on the way is resolved. So a repo can't point DIF's read or write at a file outside it (security audit 2, E4)."""
    if os.path.islink(folder) or os.path.islink(target):
        return False
    root = os.path.realpath(os.path.dirname(os.path.abspath(folder)))
    return os.path.realpath(target).startswith(root + os.sep)


def _refuse_link(folder: str, target: str) -> None:
    if not real_record(folder, target):
        raise SystemExit(f"{target} is a link, or leads outside its repo. dif reads and writes a decision only as a real file in "
                         "the stack's own decisions/ folder.")


def write(folder: str, record: Dict[str, Any], why: str) -> str:
    target = os.path.join(folder, file_name(record.get("block") or ""))
    _refuse_link(folder, target)
    os.makedirs(folder, exist_ok=True)
    nofollow = getattr(os, "O_NOFOLLOW", 0)
    if nofollow:   # the file itself is never followed, even if it became a link after the check
        fh = os.fdopen(os.open(target, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | nofollow, 0o666), "w", encoding="utf-8")
    else:          # Windows has no O_NOFOLLOW: the check above is the guard
        fh = open(target, "w", encoding="utf-8")
    with fh:
        fh.write(render(record, why))
    return target


def stack_for(file: str) -> Optional[Dict[str, Any]]:
    best = None
    for stack in config.load().get("stacks", []):
        root = os.path.abspath(stack["root"])
        if os.path.abspath(file).startswith(root + os.sep) and (best is None or len(root) > len(os.path.abspath(best["root"]))):
            best = stack
    return best


def find_block(block: str, file: str = "") -> Optional[Dict[str, Any]]:
    """The block's bill, from blocks.json: by its address in its stack, or by where it lives if it isn't applied under that name."""
    stack = stack_for(file) if file else None
    found = config.read_json("blocks.json", default={"blocks": []})["blocks"]
    parts = _parts(block)
    key = f"{os.path.abspath(file)}::{parts[0]}::{parts[1]}" if file and len(parts) == 2 else None
    for b in found:
        if b.get("address") == block and (stack is None or b.get("stack") == stack.get("name")):
            return b
    return next((b for b in found if key and b.get("key") == key), None)


def fork_for(block: Optional[Dict[str, Any]], other: Optional[Dict[str, Any]], edit: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Both sides of the decision, worked out by code: the bill now, and the option not taken.

    An edited setting means the option not taken is what the bill shows now. Otherwise it's the other option DIF priced for
    the block, at the same usage. Otherwise there isn't one. `suggested` is the kind the direction points to, for the person
    to confirm; None when both sides cost the same."""
    billed = block is not None and block.get("status") == "billed"
    baseline = round(block.get("effective_30d") or 0.0, 6) if billed else None
    out: Dict[str, Any] = {"baseline": baseline, "expected": baseline, "instead": None, "rejected": None, "ratio": None, "source": None,
                           "est": False, "suggested": None, "priced": False}
    if edit and edit.get("was") and edit.get("now") and baseline is not None:
        expected = baseline
        if other and str(other.get("other", "")).lower() in str(edit["now"]).lower():
            expected = round(other["monthly"], 6)
        out.update(expected=expected, instead=f"{_bare(edit['was'])}, the setting it replaced", rejected=baseline, source=FROM_THE_BILL)
        if not same(expected, baseline):
            out["suggested"] = "saved" if expected < baseline else "accepted"
        return out
    if other and baseline is not None and baseline > 0:
        out.update(instead=other["label"], rejected=round(other["monthly"], 6), ratio=other["ratio"], source=other["source"], est=True, priced=True)
        if not same(other["monthly"], baseline):
            out["suggested"] = "avoided" if other["monthly"] > baseline else "accepted"
    return out


def _bare(value: str) -> str:
    return str(value).strip().strip('"').strip("[]").strip('"')


def draft(folder: str, kind: str, what: str, why: str, block: str, file: str = "", service: str = "", team: str = "", review: str = "",
          who: str = "", edit: Optional[Dict[str, Any]] = None, why_by: str = "", reconfirm: bool = False) -> Dict[str, Any]:
    """What the block's file would hold, beside what it holds now. Writes nothing.

    Every number comes from the bill or a dated list price, worked out here. A new kind or a new `what` is a new decision, so its
    date and both sides of its fork restart. Rewording one keeps them, so the bill goes on being read from the day it was made.
    """
    if kind not in KINDS:
        raise SystemExit(f"Kind must be one of: {', '.join(KINDS)}.")
    if not block:
        raise SystemExit("A decision belongs to a block.")
    if not what.strip():
        raise SystemExit("Say what was decided.")
    if not why.strip():
        raise SystemExit("A reason is what makes this worth recording.")
    if review:
        try:
            date.fromisoformat(review)
        except ValueError:
            raise SystemExit("Review date must look like 2027-01-31.")
    target = os.path.join(folder, file_name(block))
    _refuse_link(folder, target)
    before = ""
    if os.path.exists(target):
        with open(target, encoding="utf-8") as fh:
            before = fh.read()
    old = parse(before) or {} if before else {}
    kept = old.get("kind") == kind and old.get("what") == _one_line(what)
    if reconfirm and not kept:
        raise SystemExit("Only the decision on record can be reconfirmed. Change it instead.")
    found = find_block(block, file)
    fork = fork_for(found, prices.cached(found) if found else None, edit)
    if kind == "avoided" and not (kept and old.get("rejected_monthly") is not None) and not fork["priced"]:
        raise SystemExit("dif can't price another option for this block yet, so it can't be Avoided. Pick Saved or Accepted.")
    today = date.today()
    # Relative, because this file goes in the repo and a local path means nothing to anyone else; with forward slashes,
    # so a record made on Windows reads the same on a teammate's Mac or Linux.
    try:
        rel = os.path.relpath(file, os.path.dirname(os.path.abspath(folder))).replace(os.sep, "/") if file else ""
    except ValueError:      # Windows: the file is on another drive than the records
        rel = os.path.basename(file)
    fields = {"kind": kind, "what": what, "who": who or _git_user(folder), "team": team, "block": block, "file": rel, "service": service,
              "date": today.isoformat(), "review": review or old.get("review") or (today + timedelta(days=DEFAULT_REVIEW_DAYS)).isoformat(),
              "baseline_monthly": fork["baseline"], "expected_monthly": fork["expected"], "rejected_monthly": fork["rejected"],
              "instead": fork["instead"], "instead_source": fork["source"], "instead_ratio": fork["ratio"], "why_by": why_by or None}
    if kept:
        fields.update({k: old.get(k) for k in ("who", "date", "baseline_monthly", "expected_monthly", "rejected_monthly", "instead",
                                               "instead_source", "instead_ratio", "reconfirmed")})
        fields["who"] = fields["who"] or who or _git_user(folder)
        fields["date"] = fields["date"] or today.isoformat()
    if reconfirm:
        fields["reconfirmed"] = today.isoformat()
    return {"path": target, "before": before, "after": render(fields, why), "sha": _sha(before), "fields": fields, "ignored": ignored_by_git(target),
            "fork": fork}


def record(folder: str, kind: str, what: str, why: str, block: str, reviewed: Optional[str] = None, **extra: Any) -> str:
    """Write the file. Replacing a decision needs the fingerprint of the version the person reviewed, so nothing is overwritten unseen."""
    plan = draft(folder, kind, what, why, block, **extra)
    if plan["before"] and reviewed is None:
        raise SystemExit(f"{plan['path']} already holds this block's decision. Review the change before replacing it.")
    if reviewed is not None and reviewed != plan["sha"]:
        raise SystemExit(f"{plan['path']} changed since you reviewed it. Review it again.")
    return write(folder, plan["fields"], why)


def parse(text: str) -> Optional[Dict[str, Any]]:
    found = re.match(r"---\n(.*?)\n---\n?(.*)", text, re.S)
    if not found:
        return None
    out: Dict[str, Any] = {}
    for line in found.group(1).split("\n"):
        if ":" in line:
            key, value = line.split(":", 1)
            out[key.strip()] = value.strip()
    out["why"] = found.group(2).strip()
    # These files get edited by hand, so a bad one is flagged rather than stopping every other record being read.
    try:
        numbers = {key: float(out[key]) if out.get(key) else None for key in NUMBERS}
        date.fromisoformat(out.get("date", ""))
        if out.get("review"):
            date.fromisoformat(out["review"])
    except ValueError:
        return dict(out, unreadable=True, **{key: None for key in NUMBERS})
    return dict(out, unreadable=out.get("kind") not in KINDS, **numbers)


def load_all(cfg: Dict[str, Any]) -> List[Dict[str, Any]]:
    records = []
    seen: Set[str] = set()
    for stack in cfg.get("stacks", []):
        real = os.path.realpath(stack["root"])
        if real in seen:
            continue
        seen.add(real)
        for file in sorted(glob.glob(os.path.join(stack["root"], "decisions", "*.md"))):
            if not real_record(os.path.join(stack["root"], "decisions"), file):
                continue   # a link, or a file outside the repo: never read into a report
            with open(file, encoding="utf-8") as fh:
                parsed = parse(fh.read())
            if parsed:
                parsed.update(path=file, stack=stack.get("name"), root=stack["root"])
                records.append(parsed)
    return records


def _extra_copies(records: List[Dict[str, Any]]) -> Set[str]:
    """A block has one record: the file named after it, or else the newest. Any other file claiming it is left out of the totals."""
    claims: Dict[Any, List[Dict[str, Any]]] = defaultdict(list)
    for r in records:
        if r.get("block") and not r["unreadable"]:
            claims[(r["stack"], r["block"])].append(r)
    extra: Set[str] = set()
    for group in claims.values():
        group.sort(key=lambda r: (os.path.basename(r["path"]) == file_name(r["block"]), r["date"]), reverse=True)
        extra.update(r["path"] for r in group[1:])
    return extra


def _parts(address: str) -> List[str]:
    return address.split(".")[-2:]


def in_code(r: Dict[str, Any]) -> bool:
    """Whether the block is still in the Terraform. One that isn't on the bill yet is fine; one that's gone from the code isn't."""
    parts = _parts(r.get("block") or "")
    if len(parts) != 2:
        return False
    pattern = re.compile(r'^[ \t]*resource\s+"%s"\s+"%s"' % (re.escape(parts[0]), re.escape(parts[1])), re.M)

    def holds(file: str) -> bool:
        if not os.path.isfile(file):
            return False
        with open(file, encoding="utf-8", errors="replace") as fh:
            return bool(pattern.search(fh.read()))

    if r.get("file") and holds(os.path.join(r["root"], r["file"])):
        return True
    for folder, subfolders, files in os.walk(r["root"]):
        subfolders[:] = [s for s in subfolders if s not in SKIP_FOLDERS]
        if any(holds(os.path.join(folder, f)) for f in files if f.endswith(".tf")):
            return True
    return False


def _now(block: Dict[str, Any], decided: date, as_of: date, window: Dict[str, Any]) -> Tuple[Optional[float], Optional[str], Optional[str], int]:
    """The bill now, at a month's rate, and the days it was read from.

    Only days after the decision count, so the reading is the new state rather than a blend of old and new.
    A day with no bill line is a day at zero, so the average runs over every day read, not just the billed ones.
    A once-a-month charge isn't in the days, so it's added once rather than multiplied by the month.
    Past 30 days with no bill line since the decision, it's the block's last 30 days.
    """
    days = {date.fromisoformat(d): v for d, v in (block.get("days") or {}).items()}
    after = [v for d, v in days.items() if decided < d <= as_of]
    if after:
        span = min((as_of - decided).days, RECENT_DAYS)
        value = round(sum(after) / span * 30 + (block.get("monthly_30d") or 0), 4)
        return value, (as_of - timedelta(days=span - 1)).isoformat(), as_of.isoformat(), span
    if (as_of - decided).days >= 30:
        return round(block.get("effective_30d") or 0, 4), window.get("from"), window.get("to") or as_of.isoformat(), 30
    return None, None, None, 0


def had_cost(block: Optional[Dict[str, Any]]) -> bool:
    """Whether the bills read hold any cost for the block: a month, a day, or either 30-day window."""
    if not block:
        return False
    values = list((block.get("months") or {}).values()) + list((block.get("days") or {}).values())
    values += [block.get("effective_30d") or 0, block.get("prior_30d") or 0]
    return any(abs(v or 0) > 1e-9 for v in values)


def ever_billed(block: Optional[Dict[str, Any]]) -> bool:
    """Whether the bills read hold the block at all: a cost, or a bill line with usage at no charge (a free tier, say)."""
    if not block:
        return False
    if block.get("status") == "billed" or any((x.get("quantity") or 0) > 0 for x in block.get("lines") or []):
        return True
    return had_cost(block)


def stopped(block: Dict[str, Any], as_of: date) -> bool:
    """A block that had a cost and whose last bill line is days old. One still on the bill at $0 hasn't stopped."""
    last = block.get("last_day")
    return had_cost(block) and (not last or (as_of - date.fromisoformat(last)).days >= STOPPED_DAYS)


def _commit(path: str) -> Optional[Dict[str, Any]]:
    """The commit that last wrote the record: its author (who made the call, as git keeps it), whether it's signed (G or U:
    a good signature), and whether the file has changed since. The record's own audit trail."""
    folder = os.path.dirname(path)
    try:
        log = subprocess.run(["git", "-C", folder, "log", "-1", "--format=%h%x09%cs%x09%an%x09%G?", "--", path],
                             capture_output=True, text=True, timeout=10)
        found = log.stdout.strip().split("\t")
        if log.returncode or len(found) != 4:
            return None
        status = subprocess.run(["git", "-C", folder, "status", "--porcelain", "--", path], capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return None
    return {"sha": found[0], "day": found[1], "author": found[2], "signed": found[3] in ("G", "U"), "changed": bool(status.stdout.strip())}


def _day(day: date) -> str:
    return f"{day:%b} {day.day}"


def _not_yet(decided: date, as_of: date) -> str:
    """Only billed days after the decision count. Say which day that is, and how far the bill reaches."""
    if as_of <= decided:
        return f"{NOT_YET}: decided {_day(decided)}, bill runs to {_day(as_of)}"
    return f"No bill lines since {_day(decided)}; reads at 30 days, {_day(decided + timedelta(days=30))}"


def _unread(r: Dict[str, Any], status: str) -> Dict[str, Any]:
    return dict(r, actual_monthly=None, months_held=0, counted_monthly=None, status=status)


def instead_now(r: Dict[str, Any], actual: Optional[float]) -> Tuple[Optional[float], bool]:
    """The option not taken, today, and whether it's an estimate.

    Priced from a list, it's the bill since the decision at the other option's price, so it moves with usage. From the bill,
    it's what the block cost before. A record with neither has no other side."""
    ratio = r.get("instead_ratio")
    if ratio is not None and actual is not None:
        return round(actual * ratio, 6), True
    if r.get("rejected_monthly") is not None:
        return r["rejected_monthly"], not str(r.get("instead_source") or "").startswith("Bill")
    if r.get("baseline_monthly") is not None and r.get("kind") in ("saved", "accepted"):
        return r["baseline_monthly"], False
    return None, False


def expired(r: Dict[str, Any], as_of: date) -> bool:
    """An avoided cost is an estimate, so it stops counting at its review date unless someone reconfirms it."""
    review = date.fromisoformat(r["review"]) if r.get("review") else None
    reconfirmed = date.fromisoformat(r["reconfirmed"]) if r.get("reconfirmed") else None
    return r.get("kind") == "avoided" and review is not None and as_of > review and not (reconfirmed and reconfirmed >= review)


def due(r: Dict[str, Any], as_of: date) -> bool:
    """A decision whose review date has come, for any kind, until someone reconfirms it on or after that date."""
    review = date.fromisoformat(r["review"]) if r.get("review") else None
    reconfirmed = date.fromisoformat(r["reconfirmed"]) if r.get("reconfirmed") else None
    return review is not None and as_of >= review and not (reconfirmed and reconfirmed >= review)


def _assess(r: Dict[str, Any], actual: Optional[float], as_of: date, block: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """What the decision counts, judged on the bill alone, and conservatively: a figure that holds up when someone checks it.

    A block the bills never held counts nothing. A block that stopped billing counts only the change its decision expected
    (all of it, when the decision was to turn it off), because the bill can't say the decision did the rest. On purpose
    counts only a rise that's on the bill."""
    decided = date.fromisoformat(r["date"])
    held = max(0, (as_of - decided).days // 30)
    expected = r.get("expected_monthly")
    other, est = instead_now(r, actual)
    out = dict(r, actual_monthly=actual, months_held=held, counted_monthly=None, instead_monthly=other, instead_est=est,
               expired=expired(r, as_of), due=due(r, as_of), stopped=None)
    if actual is None:
        return dict(out, status=_not_yet(decided, as_of))
    if block is not None and not ever_billed(block):
        return dict(out, status=NOT_BILLED)
    kind = r["kind"]
    if block is not None and actual <= 1e-9 and stopped(block, as_of):
        last = block.get("last_day")
        out["stopped"] = last or r["date"]
        when = f"Stopped billing {_day(date.fromisoformat(last))}" if last else "Not billing since the decision"
        if kind == "saved" and other is not None and expected is not None:
            return dict(out, counted_monthly=round(max(0.0, other - max(expected, 0.0)), 4),
                        status=f"{when}; counts only the change it expected" if expected >= 0.005 else f"{when}, as decided")
        return dict(out, counted_monthly=0.0, status=f"{when}; nothing to count")
    if kind == "saved":
        over = expected is not None and actual > max(expected, 0.01) * TOLERANCE
        amount = (other if other is not None else 0.0) - actual
        return dict(out, counted_monthly=round(amount, 4), status="Spend came back" if over else f"Holding, {held} months" if held else "Holding")
    if kind == "avoided":
        if out["expired"]:
            return dict(out, status="Expired at review, reconfirm to count")
        amount = (other if other is not None else 0.0) - actual
        return dict(out, counted_monthly=round(amount, 4), status="Estimate, chosen option on the bill")
    amount = max(0.0, actual - (other if other is not None else 0.0))
    over = expected is not None and actual > max(expected, 0.01) * TOLERANCE
    return dict(out, counted_monthly=round(amount, 4), status="Over the estimate" if over else "Within the estimate")


def _checked(r: Dict[str, Any], as_of: date) -> Optional[float]:
    """How far the expected cost of the chosen option was from the bill, in percent, once the decision has 30 billed days."""
    if r.get("actual_monthly") is None or not r.get("expected_monthly") or r.get("unreadable") or r.get("stopped") or r.get("status") == NOT_BILLED:
        return None
    if (as_of - date.fromisoformat(r["date"])).days < CHECK_DAYS:
        return None
    return round((r["actual_monthly"] - r["expected_monthly"]) / r["expected_monthly"] * 100, 1)


def _block_key(r: Dict[str, Any], block: Optional[Dict[str, Any]]) -> Optional[str]:
    """The editor's name for the block, so a block not on the bill yet still finds its record."""
    if block and block.get("file"):
        return block["key"]
    parts = _parts(r.get("block") or "")
    if len(parts) != 2 or not r.get("file"):
        return None
    return f"{os.path.normpath(os.path.join(r['root'], r['file']))}::{parts[0]}::{parts[1]}"


def check() -> Dict[str, Any]:
    """Each decision against the bill. Designed to run daily, so a decision is a test that keeps running."""
    from . import page, review  # the pages read these results, so they're loaded here rather than at the top

    cfg = config.load()
    blocks = config.read_json("blocks.json", default={"blocks": []})
    document = config.read_json("facts.json")
    as_of = date.fromisoformat(document["as_of"]) if document else date.today()
    by_address = {(b.get("stack"), b["address"]): b for b in blocks["blocks"]}
    by_key = {b["key"]: b for b in blocks["blocks"]}
    loaded = load_all(cfg)
    extra = _extra_copies(loaded)
    records = []
    for r in loaded:
        # A block recorded before it was applied has no module path in its address yet, so fall back to where it lives.
        block = by_address.get((r["stack"], r.get("block"))) or by_key.get(_block_key(r, None))
        if r["unreadable"]:
            assessed = _unread(r, UNREADABLE)
        elif r["path"] in extra:
            assessed = _unread(r, DUPLICATE)
        elif not (block and block.get("file")) and not in_code(r):
            assessed = _unread(r, NOT_FOUND)
        else:
            actual, now_from, now_to, now_days = _now(block, date.fromisoformat(r["date"]), as_of, blocks.get("window") or {}) if block else (None, None, None, 0)
            assessed = dict(_assess(r, actual, as_of, block), now_from=now_from, now_to=now_to, now_days=now_days)
        records.append(dict(assessed, key=_block_key(r, block), service=r.get("service") or (block or {}).get("service"),
                            line=(block or {}).get("line"), address=(block or {}).get("address") or r.get("block"),
                            commit=None if r["unreadable"] else _commit(r["path"])))
    misses = [m for m in (_checked(r, as_of) for r in records) if m is not None]
    totals: Dict[str, float] = {}
    for kind in KINDS:
        totals[f"{kind}_monthly"] = round(sum(r["counted_monthly"] or 0 for r in records if r.get("kind") == kind), 4)
    teams: Dict[str, Dict[str, float]] = {}
    for r in records:
        if r["counted_monthly"] is not None:
            team = teams.setdefault(r.get("team") or "Unowned", {k: 0.0 for k in KINDS})
            team[r["kind"]] = round(team[r["kind"]] + r["counted_monthly"], 4)
    result = {"as_of": as_of.isoformat(), "records": sorted(records, key=lambda r: r.get("date") or "", reverse=True), "totals": totals, "by_team": teams,
              "accuracy": f"±{sum(abs(m) for m in misses) / len(misses):.0f}%" if misses else None, "accuracy_count": len(misses), "misses": misses}
    result.update(page.build(result, blocks, document or {}, cfg, as_of))
    # Decision Tracking's own page. `page` stays as Report Builder and Core read it.
    result["review"] = review.build(result, blocks, document or {}, cfg, as_of)
    # Copy for your review: the editor copies the line from here, never from the page.
    for section in result["review"]["sections"]:
        for row in section.get("rows") or []:
            if row.get("credit") and row["id"] in result["targets"]:
                result["targets"][row["id"]]["credit"] = row["credit"]
    config.write_json(result, "decisions.json")
    return result
