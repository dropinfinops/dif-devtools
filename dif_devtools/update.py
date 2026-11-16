"""The daily step: pull each bill (dif-engine does it, once for every DIF tool), rebuild the facts, and rebuild everything
that reads them."""
import os
import subprocess
import sys
from typing import Any, Dict, List

from . import blocks, config, decisions, prices, report

def pull(engine: str) -> None:
    """Every bill in the config, read-only, with the sign-ins on this machine. dif-engine writes how each went to pulls.json."""
    subprocess.run([sys.executable, engine, "pull", "--config", config.path("config.json"), "--status", config.path("pulls.json")],
                   check=True, cwd=os.path.dirname(engine))


def facts(folders: List[str], cfg: Dict[str, Any], engine: str) -> None:
    # Every amount in one currency, the shared config's (USD unless it says otherwise), the same one Your Cloud Cost Report
    # uses. With USD the engine reads every bill and converts each row with its bill's own figures; facts.json lists what it
    # converted and anything left out, and the brief says so.
    command = [sys.executable, engine, "facts"] + folders + ["--out", config.path("facts.json"),
                                                             "--currency", cfg.get("currency") or "USD"]
    if cfg.get("as_of"):
        command += ["--as-of", cfg["as_of"]]
    subprocess.run(command, check=True, cwd=os.path.dirname(engine))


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
        for left in blocks.build()["left_out"]:
            print(blocks.said(left))
        done.append("blocks.json")
        if profile:
            done.append(price(profile))
    decisions.check()
    done.append("decisions.json")
    done.append(report.build())
    return done


def run(pull_bills: bool = True) -> None:
    cfg = config.load()
    if not cfg.get("bills"):
        raise SystemExit("No bills set up yet. Open the DIF panel and press Connect, or run: python3 devtools.py init")
    engine = config.engine(cfg)
    if pull_bills:
        pull(engine)
    folders = config.bill_folders(cfg)
    if not folders:
        print("no bill has arrived yet: nothing to rebuild")
        return
    facts(folders, cfg, engine)
    # List prices are read with the first AWS bill's profile, which needs pricing:GetProducts.
    profile = next((b.get("profile", "") for b in cfg.get("bills", []) if b.get("aws_s3") and b.get("profile")), "") if pull_bills else ""
    for line in rebuild(profile):
        print(f"built {line}")
