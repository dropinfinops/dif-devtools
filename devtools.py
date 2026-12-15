#!/usr/bin/env python3
"""
dif-devtools: real bill context while you work, and a report that builds itself.

    python3 devtools.py init                 set up ~/.dif, folding a machine's older configs into one
    python3 devtools.py find-stacks DIR...   the Terraform stacks under these folders, as JSON
    python3 devtools.py connect-stacks FILE  add the stacks listed in FILE (as find-stacks printed them) to the config
    python3 devtools.py update               pull the bills and rebuild everything
    python3 devtools.py update --no-pull     rebuild from the bills already here
    python3 devtools.py report [--pdf]       redraw Decision Tracking
    python3 devtools.py blocks               put cost on Terraform blocks
    python3 devtools.py fork --file F --block B   both sides of a decision on this block, worked out by code
    python3 devtools.py decide ...           record a block's decision in the repo
    python3 devtools.py check                check every decision against the bill
    python3 devtools.py doctor [--json]      check what this needs is installed, and how each bill's last pull went

Needs Python 3.9 or later. No other packages. Reads files on this machine; `update` is the only step that reaches
the cloud: dif-engine pulls your own bill exports, and list prices are read from the AWS Price List, with the AWS CLI.
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
from typing import Optional

from dif_devtools import blocks, card, cli, config, decisions, report, stacks, update

HERE = os.path.dirname(os.path.abspath(__file__))
TEMPLATE = {"title": "Cloud spend", "bills": [], "stacks": [], "accounts": {}}


def init() -> int:
    os.makedirs(config.home(), exist_ok=True)
    folded = config.migrate()
    if folded:
        print(folded)
    if not os.path.exists(config.path("config.json")):
        config.write_json(TEMPLATE, "config.json")
    with open(os.path.join(HERE, "dif_devtools", "assets", "chat.md"), encoding="utf-8") as fh:
        text = fh.read().replace("{{DEVTOOLS}}", os.path.join(HERE, "devtools.py"))
    for name in ("AGENTS.md", "CLAUDE.md"):
        with open(config.path(name), "w", encoding="utf-8") as fh:
            fh.write(text)
    print(f"ready: {config.home()}. Open the dif panel in VS Code and press Connect, then Update.")
    return 0


def _version(command: str) -> str:
    try:
        out = subprocess.run(cli.command([command, "--version"]), capture_output=True, text=True, timeout=20)
        return (out.stdout or out.stderr).strip().split("\n")[0][:60]
    except (OSError, subprocess.TimeoutExpired):
        return ""


def _quiet_run(command: list, env: Optional[dict] = None, keep_output: bool = True):
    """One sign-in check: returncode, the output kept only when asked for, and the error text. A token a CLI prints is never kept."""
    try:
        done = subprocess.run(cli.command(command), env=env, timeout=30, text=True,
                              stdout=subprocess.PIPE if keep_output else subprocess.DEVNULL, stderr=subprocess.PIPE)
        return done.returncode, (done.stdout or "").strip() if keep_output else "", (done.stderr or "").strip()
    except (OSError, ValueError, subprocess.TimeoutExpired) as error:
        return 1, "", str(error)


def _last_line(text: str) -> str:
    lines = [line for line in (text or "").splitlines() if line.strip()]
    return (lines[-1] if lines else "it didn't answer")[:200]


def sign_ins(cfg: dict, run=_quiet_run, which=cli.which) -> list:
    """Whether each cloud's sign-in works right now, checked with a call that reads nothing but who's signed in: one row per
    AWS profile a bill uses, and one for Azure and GCP. With no bills yet, every cloud whose CLI is here, so Connect can find
    them. An expired sign-in shows here with the command that renews it, before a pull fails on it."""
    bills = cfg.get("bills", [])
    used = {update_cloud(b) for b in bills} if bills else {c for t, c in (("aws", "AWS"), ("az", "Azure"), ("gcloud", "GCP")) if which(t)}
    jobs = []
    if "AWS" in used:
        for profile in sorted({b.get("profile", "") for b in bills if update_cloud(b) == "AWS"} or {""}):
            jobs.append(("AWS", profile))
    jobs += [(c, "") for c in ("Azure", "GCP") if c in used]

    def one(job):
        cloud, profile = job
        if cloud == "AWS":
            code, out, err = run(["aws", "sts", "get-caller-identity", "--query", "Account", "--output", "text"],
                                 env=config.aws_env(profile) if profile else None)
            name = f"AWS profile {profile}" if profile else "AWS"
            low = err.lower()
            fix = (f"Sign in again: aws sso login{' --profile ' + profile if profile else ''}" if "sso" in low or "expired" in low or "token" in low
                   else f"Sign in: aws configure sso{' --profile ' + profile if profile else ''}" if "credentials" in low
                   else _last_line(err))
            return (name, True, f"signed in, account {out}", "") if code == 0 else (name, False, "not signed in", fix)
        if cloud == "Azure":
            code, out, err = run(["az", "account", "get-access-token", "--query", "expiresOn", "--output", "tsv"])
            if code:
                return ("Azure", False, "not signed in", "Sign in: az login")
            _, who, _ = run(["az", "account", "show", "--query", "user.name", "--output", "tsv"])
            return ("Azure", True, f"signed in as {who}" if who else "signed in", "")
        code, _, err = run(["gcloud", "auth", "print-access-token", "--quiet"], keep_output=False)
        if code:
            return ("GCP", False, "not signed in", "Sign in: gcloud auth login")
        _, who, _ = run(["gcloud", "config", "get-value", "account"])
        return ("GCP", True, f"signed in as {who}" if who else "signed in", "")

    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(max_workers=max(1, min(6, len(jobs)))) as pool:
        return list(pool.map(one, jobs))


# A copy of dif-engine's discover.AWS_POWERSHELL: AWS's own install script, then this window's PATH (the installer adds the CLI
# to the user's PATH, which a window already open doesn't see), then the sign-in. Run as written on Windows 11 on 12-15.
AWS_POWERSHELL = ("irm https://awscli.amazonaws.com/v2/install.ps1 | iex\n"
                  '$env:Path += ";$env:LOCALAPPDATA\\Programs\\Amazon\\AWSCLIV2"\n'
                  "aws configure")


def install_fix(cloud: str, windows: Optional[bool] = None) -> str:
    """Check setup's fix for a cloud CLI that isn't installed: its install page, and on Windows AWS's PowerShell lines. The page
    comes first: Check setup links only a fix's first https address, and the script's must stay text to copy."""
    windows = os.name == "nt" if windows is None else windows
    fix = {"AWS": "Install the AWS CLI: https://docs.aws.amazon.com/cli/latest/userguide/getting-started-install.html",
           "Azure": "Install the Azure CLI: https://learn.microsoft.com/cli/azure/install-azure-cli",
           "GCP": "Install the Google Cloud CLI: https://cloud.google.com/sdk/docs/install"}[cloud]
    if windows and cloud == "AWS":
        fix += f" or in PowerShell:\n{AWS_POWERSHELL}\nthen press Check again."
    return fix


def checks() -> list:
    """Each thing DIF needs, as one row: working, missing with its one fix, or waiting. The editor's Check setup shows these."""
    rows = []

    def row(area, name, ok, text, fix=""):
        rows.append({"area": area, "name": name, "ok": ok, "text": text, "fix": fix})

    py = sys.version_info >= (3, 9)
    row("Runs on", "Python", py, f"{sys.version.split()[0]} at {sys.executable}", "" if py else "dif needs Python 3.9 or later.")
    duck = shutil.which("duckdb")
    row("Runs on", "DuckDB", bool(duck), f"{_version('duckdb')} at {duck}" if duck else "missing",
        "" if duck else "Reinstall dif DevTools: its package carries DuckDB.")
    cfg = config.load()
    try:
        row("Runs on", "dif-engine", True, config.engine(cfg))
    except SystemExit as error:
        row("Runs on", "dif-engine", False, "missing", str(error))
    browser = report.find_browser()
    row("Runs on", "Browser for PDFs", bool(browser), browser or "missing",
        "" if browser else "Install Chrome, Edge or Chromium to save PDFs. Everything else works without one.")
    for tool, cloud in (("aws", "AWS"), ("az", "Azure"), ("bq", "GCP")):
        found = cli.which(tool)
        used = any(update_cloud(b) == cloud for b in cfg.get("bills", []))
        if found or used:
            row("Clouds", f"{cloud} CLI", bool(found), found or "missing", "" if found else install_fix(cloud))
    for name, ok, text, fix in sign_ins(cfg):
        row("Sign-ins", name, ok, text, fix)
    statuses = {s.get("name"): s for s in (config.read_json("pulls.json", default={}) or {}).get("bills", [])}
    for bill in cfg.get("bills", []):
        last = statuses.get(bill.get("name"))
        if not last:
            row("Bills", bill.get("name"), None, "not pulled yet: press Update")
        elif not last.get("ok"):
            row("Bills", bill.get("name"), False, "last pull failed" + (", using what's held" if last.get("has_files") else ""),
                last.get("error", ""))
        elif not last.get("has_files"):
            row("Bills", bill.get("name"), None, last.get("note") or "no bill files yet",
                "Nothing to do: the next Update reads it once the cloud delivers it.")
        else:
            months = last.get("months") or []
            span = f"{months[0]} to {months[-1]}" if months else ""
            row("Bills", bill.get("name"), True, ", ".join(x for x in (span, last.get("note", "")) if x) or "pulled",)
    if not cfg.get("bills"):
        row("Bills", "Bills", False, "none set up", "Press Connect in the dif panel.")
    for stack in cfg.get("stacks", []):
        if not os.path.isdir(stack.get("root", "")):
            row("Stacks", stack.get("name"), False, f"folder is gone: {stack.get('root', '')}",
                "It moved or was deleted. Press Connect to remove it and pick it up where it is now.")
        elif stack.get("s3_state"):
            row("Stacks", stack.get("name"), True, f"state in {stack['s3_state']}, read at Update")
        else:
            state = os.path.join(stack.get("root", ""), stack.get("state", "terraform.tfstate"))
            ok = os.path.exists(state)
            row("Stacks", stack.get("name"), ok, state if ok else f"no state file at {state}",
                "" if ok else "Apply the stack once, or press Connect if its state moved.")
    return rows


def update_cloud(bill: dict) -> str:
    return "AWS" if bill.get("aws_s3") else "Azure" if bill.get("azure") else "GCP" if bill.get("bigquery") else ""


def doctor(as_json: bool = False) -> int:
    rows = checks()
    if as_json:
        print(json.dumps(rows, indent=2))
        return 0
    for r in rows:
        mark = {True: "ok", False: "NO", None: ".."}[r["ok"]]
        print(f"{mark:3} {r['area']:8} {r['name'][:28]:28} {r['text']}" + (f"\n    {r['fix']}" if r["fix"] and r["ok"] is False else ""))
    return 0 if all(r["ok"] is not False for r in rows) else 2


def find_stacks(args: argparse.Namespace) -> int:
    found = stacks.find(args.folders)
    known = {os.path.abspath(os.path.expanduser(s.get("root", ""))) for s in config.load().get("stacks", [])}
    profiles = []
    if cli.which("aws") and any(s.get("s3_state") and not s.get("profile") for s in found["stacks"]):
        out = subprocess.run(cli.command(["aws", "configure", "list-profiles"]), capture_output=True, text=True)
        profiles = out.stdout.split()
    stacks.pick_profiles(found["stacks"], profiles)
    for stack in found["stacks"]:
        stack["known"] = os.path.abspath(stack["root"]) in known
        stack["resources"] = stacks.resources(stack)
    print(json.dumps(found, indent=2))
    return 0


def connect_stacks(args: argparse.Namespace) -> int:
    with open(args.file, encoding="utf-8") as fh:
        chosen = json.load(fh)
    cfg = config.load()
    done = stacks.merge(cfg, chosen)
    config.write_json(cfg, "config.json")
    print(json.dumps(done))
    return 0


def report_command(args: argparse.Namespace) -> int:
    try:
        if args.stale and report.is_current():
            print("report is current")
            return 0
        target = report.build()
        print(f"wrote {target}")
        if args.pdf:
            print(f"wrote {report.pdf()}")
    except report.ReportError as e:
        print(f"dif: {e}", file=sys.stderr)
        return 2
    return 0


def blocks_command(_: argparse.Namespace) -> int:
    found = blocks.build()
    for left in found["left_out"]:
        print(blocks.said(left), file=sys.stderr)
    print(json.dumps(found["coverage"], indent=2))
    return 0


def _edit(args: argparse.Namespace) -> dict:
    return {"setting": args.edit, "was": args.was, "now": args.now} if args.edit else {}


def decide(args: argparse.Namespace) -> int:
    folder = decisions.folder_for(args.file)
    fields = dict(file=args.file, service=args.service, team=args.team, review=args.review, who=args.who, edit=_edit(args),
                  why_by=args.why_by, reconfirm=args.reconfirm)
    if args.preview:
        plan = decisions.draft(folder, args.kind, args.what, args.why, args.block, **fields)
        print(json.dumps({key: plan[key] for key in ("path", "before", "after", "sha", "ignored")}))
    else:
        print(decisions.record(folder, args.kind, args.what, args.why, args.block, reviewed=args.reviewed, **fields))
    return 0


def fork(args: argparse.Namespace) -> int:
    """Both sides of a decision on this block, for the card: what it costs now, and the option not taken."""
    print(json.dumps(card.fork(args.file, args.block, _edit(args))))
    return 0


def check(_: argparse.Namespace) -> int:
    result = decisions.check()
    print(json.dumps({k: result[k] for k in ("totals", "accuracy", "accuracy_count", "by_team")}, indent=2))
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(prog="dif-devtools")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("init")
    doc = sub.add_parser("doctor")
    doc.add_argument("--json", action="store_true")
    found = sub.add_parser("find-stacks")
    found.add_argument("folders", nargs="+")
    joined = sub.add_parser("connect-stacks")
    joined.add_argument("file", help="a JSON list of stacks, as find-stacks printed them")
    pull = sub.add_parser("update")
    pull.add_argument("--no-pull", action="store_true", help="rebuild from the bills already on this machine")
    draw = sub.add_parser("report")
    draw.add_argument("--pdf", action="store_true")
    draw.add_argument("--stale", action="store_true", help="only if report.html was drawn by another version")
    sub.add_parser("blocks")
    sub.add_parser("check")
    both = sub.add_parser("fork")
    both.add_argument("--file", required=True)
    both.add_argument("--block", required=True)
    new = sub.add_parser("decide")
    new.add_argument("--file", required=True, help="the Terraform file holding the block. The record goes in decisions/ beside its stack")
    new.add_argument("--block", required=True)
    new.add_argument("--kind", required=True, choices=decisions.KINDS)
    new.add_argument("--what", required=True)
    new.add_argument("--why", required=True)
    new.add_argument("--service", default="")
    new.add_argument("--team", default="")
    new.add_argument("--review", default="")
    new.add_argument("--who", default="")
    new.add_argument("--why-by", default="", choices=("", "dif"), help="dif when the reason was drafted by dif and the person typed no words")
    new.add_argument("--reconfirm", action="store_true", help="the decision on record still holds: count its estimate again")
    new.add_argument("--preview", action="store_true", help="print the file as it is and as it would be, and write nothing")
    new.add_argument("--reviewed", help="the fingerprint --preview gave. Needed to replace a block's decision")
    for command in (both, new):
        command.add_argument("--edit", default="", help="a cost setting edited since the last commit, as code found it")
        command.add_argument("--was", default="")
        command.add_argument("--now", default="")
    args = parser.parse_args()
    if args.command == "init":
        return init()
    if args.command == "doctor":
        return doctor(args.json)
    if args.command == "update":
        update.run(pull_bills=not args.no_pull)
        return 0
    return {"report": report_command, "blocks": blocks_command, "decide": decide, "fork": fork, "check": check,
            "find-stacks": find_stacks, "connect-stacks": connect_stacks}[args.command](args)


if __name__ == "__main__":
    sys.exit(main())
