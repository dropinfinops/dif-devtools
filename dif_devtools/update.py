"""The daily step: pull each bill, rebuild the facts, and rebuild everything that reads them."""
import os
import subprocess
import sys
from typing import Any, Dict, List

from . import blocks, config, decisions, prices, report

aws_env = config.aws_env


def sync(export: Dict[str, Any]) -> str:
    """Mirror one export. --delete matters: an overwriting export can rename files, and a stale file would double-count."""
    folder = config.path("bills", export["name"])
    os.makedirs(folder, exist_ok=True)
    subprocess.run(["aws", "s3", "sync", export["s3"], folder, "--delete", "--only-show-errors", "--exclude", "*", "--include", "*.parquet"],
                   env=aws_env(export["profile"]), check=True)
    return folder


def facts(folders: List[str], cfg: Dict[str, Any]) -> None:
    command = [sys.executable, cfg["engine"], "facts"] + folders + ["--out", config.path("facts.json")]
    if cfg.get("as_of"):
        command += ["--as-of", cfg["as_of"]]
    subprocess.run(command, check=True, cwd=os.path.dirname(cfg["engine"]))


def price(profile: str) -> str:
    """List prices for each block's other option. A failure leaves the option unpriced and says why; it never stops Update."""
    found = config.read_json("blocks.json", default={"blocks": []})
    cache = prices.refresh(found["blocks"], profile, found.get("window") or {})
    if cache.get("error"):
        print(f"prices: couldn't read the AWS price list ({cache['error']}). The option not taken stays unpriced until it can.")
    return "prices.json"


def rebuild(profile: str = "") -> List[str]:
    """Everything downstream of the facts. With no profile, nothing here touches the cloud and it's safe to rerun."""
    done = []
    if (config.load().get("stacks")):
        blocks.build()
        done.append("blocks.json")
        if profile:
            done.append(price(profile))
    decisions.check()
    done.append("decisions.json")
    done.append(report.build())
    return done


def run(pull: bool = True) -> None:
    cfg = config.load()
    if not cfg.get("engine"):
        raise SystemExit("Set engine and exports in ~/.dif/config.json first. Run: python3 devtools.py init")
    folders = []
    for export in cfg.get("exports", []):
        if pull and export.get("s3"):
            print(f"pulling {export['name']}")
            folders.append(sync(export))
        else:
            folders.append(export.get("folder") or config.path("bills", export["name"]))
    facts(folders, cfg)
    profile = next((e["profile"] for e in cfg.get("exports", []) if e.get("profile")), "") if pull else ""
    for line in rebuild(profile):
        print(f"built {line}")
