"""
Decision records: one small file per Terraform block, drafted by DIF and confirmed by a person, then checked against the bill.

The file is named after the block and never moves, so a new decision is a diff on the same file. Git holds the history,
which is why there's no date in the name and no version list inside.

Three kinds, and they never add together. Saved is proven by the bill. Avoided is an estimate of a path not taken,
so it carries the track record of DIF's estimates and stops counting at its review date unless reconfirmed.
Accepted is spend chosen on purpose, with its reason.
"""
import glob
import hashlib
import os
import re
import statistics
import subprocess
from collections import defaultdict
from datetime import date, timedelta
from typing import Any, Dict, List, Optional, Set

from . import config

KINDS = ("saved", "avoided", "accepted")
DEFAULT_REVIEW_DAYS = 90
TOLERANCE = 1.10
RECENT_DAYS = 14  # the facts keep this many days per resource
FIELDS = ("kind", "what", "who", "team", "block", "file", "service", "date", "review", "baseline_monthly", "expected_monthly",
          "rejected_monthly", "reconfirmed")
NUMBERS = ("baseline_monthly", "expected_monthly", "rejected_monthly")
NOT_YET = "Not on the bill yet"
NOT_FOUND = "Block not found"
UNREADABLE = "Can't read this record"
DUPLICATE = "Another file holds this block, not counted"
SKIP_FOLDERS = (".git", ".terraform", "node_modules")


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
        raise SystemExit(f"{file} isn't in a stack DIF knows. Add its folder to stacks in config.json.")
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


def write(folder: str, record: Dict[str, Any], why: str) -> str:
    os.makedirs(folder, exist_ok=True)
    target = os.path.join(folder, file_name(record.get("block") or ""))
    with open(target, "w", encoding="utf-8") as fh:
        fh.write(render(record, why))
    return target


def draft(folder: str, kind: str, what: str, why: str, expected: Optional[float], block: str, file: str = "", service: str = "",
          team: str = "", baseline: Optional[float] = None, rejected: Optional[float] = None, review: str = "", who: str = "") -> Dict[str, Any]:
    """What the block's file would hold, beside what it holds now. Writes nothing.

    A new kind or a new `what` is a new decision, so its date and baseline restart. Rewording one keeps them, so the
    bill goes on being read from the day it was made.
    """
    if kind not in KINDS:
        raise SystemExit(f"Kind must be one of: {', '.join(KINDS)}.")
    if not block:
        raise SystemExit("A decision belongs to a block.")
    if not what.strip():
        raise SystemExit("Say what was decided.")
    if not why.strip():
        raise SystemExit("A reason is what makes this worth recording.")
    if kind == "avoided" and rejected is None:
        raise SystemExit("An avoided decision needs the monthly cost of the option you rejected.")
    if review:
        try:
            date.fromisoformat(review)
        except ValueError:
            raise SystemExit("Review date must look like 2027-01-31.")
    target = os.path.join(folder, file_name(block))
    before = ""
    if os.path.exists(target):
        with open(target, encoding="utf-8") as fh:
            before = fh.read()
    old = parse(before) or {} if before else {}
    same = old.get("kind") == kind and old.get("what") == _one_line(what)
    today = date.today()
    # Relative, because this file goes in the repo and a local path means nothing to anyone else.
    file = os.path.relpath(file, os.path.dirname(os.path.abspath(folder))) if file else ""
    fields = {"kind": kind, "what": what, "who": who or _git_user(folder), "team": team, "block": block, "file": file, "service": service,
              "date": today.isoformat(), "review": review or old.get("review") or (today + timedelta(days=DEFAULT_REVIEW_DAYS)).isoformat(),
              "baseline_monthly": baseline, "expected_monthly": expected, "rejected_monthly": rejected}
    if same:
        fields.update(who=old.get("who") or fields["who"], date=old.get("date") or fields["date"], baseline_monthly=old.get("baseline_monthly"),
                      reconfirmed=old.get("reconfirmed"))
    return {"path": target, "before": before, "after": render(fields, why), "sha": _sha(before), "fields": fields, "ignored": ignored_by_git(target)}


def record(folder: str, kind: str, what: str, why: str, expected: Optional[float], block: str, file: str = "", service: str = "",
           team: str = "", baseline: Optional[float] = None, rejected: Optional[float] = None, review: str = "", who: str = "",
           reviewed: Optional[str] = None) -> str:
    """Write the file. Replacing a decision needs the fingerprint of the version the person reviewed, so nothing is overwritten unseen."""
    plan = draft(folder, kind, what, why, expected, block, file, service, team, baseline, rejected, review, who)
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


def _actual_monthly(block: Dict[str, Any], decided: date, as_of: date) -> Optional[float]:
    """Only days after the decision count, so the reading is the new state rather than a blend of old and new.

    A day with no bill line is a day at zero, so the average runs over every day read, not just the billed ones.
    A once-a-month charge isn't in the days, so it's added once rather than multiplied by the month.
    """
    days = {date.fromisoformat(d): v for d, v in (block.get("days") or {}).items()}
    after = [v for d, v in days.items() if decided < d <= as_of]
    if after:
        return round(sum(after) / min((as_of - decided).days, RECENT_DAYS) * 30 + (block.get("monthly_30d") or 0), 4)
    return round(block.get("effective_30d") or 0, 4) if (as_of - decided).days >= 30 else None


def _day(day: date) -> str:
    return f"{day:%b} {day.day}"


def _not_yet(decided: date, as_of: date) -> str:
    """Only billed days after the decision count. Say which day that is, and how far the bill reaches."""
    if as_of <= decided:
        return f"{NOT_YET}: decided {_day(decided)}, bill runs to {_day(as_of)}"
    return f"No bill lines since {_day(decided)}; reads at 30 days, {_day(decided + timedelta(days=30))}"


def _unread(r: Dict[str, Any], status: str) -> Dict[str, Any]:
    return dict(r, actual_monthly=None, months_held=0, counted_monthly=None, status=status)


def _assess(r: Dict[str, Any], actual: Optional[float], as_of: date) -> Dict[str, Any]:
    review = date.fromisoformat(r["review"]) if r.get("review") else None
    decided = date.fromisoformat(r["date"])
    held = max(0, (as_of - decided).days // 30)
    expected = r.get("expected_monthly")
    out = dict(r, actual_monthly=actual, months_held=held, counted_monthly=None)
    if actual is None:
        return dict(out, status=_not_yet(decided, as_of))
    kind = r["kind"]
    if kind == "saved":
        over = expected is not None and actual > max(expected, 0.01) * TOLERANCE
        amount = (r.get("baseline_monthly") or 0) - actual
        return dict(out, counted_monthly=round(amount, 4), status="Spend came back" if over else f"Holding, {held} months" if held else "Holding")
    if kind == "avoided":
        if review and as_of > review and not r.get("reconfirmed"):
            return dict(out, status="Expired at review, reconfirm to count")
        amount = (r.get("rejected_monthly") or 0) - actual
        return dict(out, counted_monthly=round(amount, 4), status="Estimate, chosen option on the bill")
    amount = actual - (r.get("baseline_monthly") or 0)
    over = expected is not None and actual > max(expected, 0.01) * TOLERANCE
    return dict(out, counted_monthly=round(amount, 4), status="Over the estimate" if over else "Within the estimate")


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
            actual = _actual_monthly(block, date.fromisoformat(r["date"]), as_of) if block else None
            assessed = _assess(r, actual, as_of)
        records.append(dict(assessed, key=_block_key(r, block), service=r.get("service") or (block or {}).get("service")))
    errors = [abs(r["actual_monthly"] - r["expected_monthly"]) / r["expected_monthly"]
              for r in records if r.get("actual_monthly") is not None and r.get("expected_monthly")]
    totals: Dict[str, float] = {}
    for kind in KINDS:
        totals[f"{kind}_monthly"] = round(sum(r["counted_monthly"] or 0 for r in records if r.get("kind") == kind), 4)
    teams: Dict[str, Dict[str, float]] = {}
    for r in records:
        if r["counted_monthly"] is not None:
            team = teams.setdefault(r.get("team") or "Unowned", {k: 0.0 for k in KINDS})
            team[r["kind"]] = round(team[r["kind"]] + r["counted_monthly"], 4)
    result = {"as_of": as_of.isoformat(), "records": sorted(records, key=lambda r: r.get("date") or "", reverse=True), "totals": totals, "by_team": teams,
              "accuracy": f"±{statistics.median(errors) * 100:.0f}%" if errors else None, "accuracy_count": len(errors)}
    config.write_json(result, "decisions.json")
    return result
