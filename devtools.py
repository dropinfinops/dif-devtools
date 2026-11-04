#!/usr/bin/env python3
"""
dif-devtools: real bill context while you work, and a report that builds itself.

    python3 devtools.py init                 set up ~/.dif
    python3 devtools.py update               pull the bills and rebuild everything
    python3 devtools.py update --no-pull     rebuild from the bills already here
    python3 devtools.py report [--pdf]       redraw the decisions report
    python3 devtools.py blocks               put cost on Terraform blocks
    python3 devtools.py fork --file F --block B   both sides of a decision on this block, worked out by code
    python3 devtools.py decide ...           record a block's decision in the repo
    python3 devtools.py check                check every decision against the bill
    python3 devtools.py doctor               check what this needs is installed

Needs Python 3.9 or later. No other packages. Reads files on this machine; `update` is the only step that reaches
the cloud: to copy your own bill exports, and to read list prices from the AWS Price List, with the AWS CLI.
"""
import argparse
import json
import os
import shutil
import sys

from dif_devtools import blocks, card, config, decisions, report, update

HERE = os.path.dirname(os.path.abspath(__file__))
TEMPLATE = {"title": "Cloud spend", "engine": "", "exports": [], "stacks": [], "accounts": {}}


def init() -> int:
    os.makedirs(config.home(), exist_ok=True)
    if not os.path.exists(config.path("config.json")):
        config.write_json(TEMPLATE, "config.json")
    with open(os.path.join(HERE, "dif_devtools", "assets", "chat.md"), encoding="utf-8") as fh:
        text = fh.read().replace("{{DEVTOOLS}}", os.path.join(HERE, "devtools.py"))
    for name in ("AGENTS.md", "CLAUDE.md"):
        with open(config.path(name), "w", encoding="utf-8") as fh:
            fh.write(text)
    print(f"ready: {config.home()}. Edit config.json, then run: python3 devtools.py update")
    return 0


def doctor() -> int:
    needed = {"python3": sys.executable, "duckdb": shutil.which("duckdb"), "aws": shutil.which("aws"), "browser for PDF": report.find_browser()}
    for name, found in needed.items():
        print(f"{name:16} {found or 'missing'}")
    cfg = config.load()
    print(f"{'engine':16} {cfg.get('engine') or 'not set in config.json'}")
    print(f"{'bills':16} {len(cfg.get('exports', []))}, stacks {len(cfg.get('stacks', []))}")
    return 0 if needed["duckdb"] and cfg.get("engine") else 2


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
    print(json.dumps(blocks.build()["coverage"], indent=2))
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
    sub.add_parser("doctor")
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
    new.add_argument("--why-by", default="", choices=("", "dif"), help="dif when the reason was drafted by DIF and the person typed no words")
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
        return doctor()
    if args.command == "update":
        update.run(pull=not args.no_pull)
        return 0
    return {"report": report_command, "blocks": blocks_command, "decide": decide, "fork": fork, "check": check}[args.command](args)


if __name__ == "__main__":
    sys.exit(main())
