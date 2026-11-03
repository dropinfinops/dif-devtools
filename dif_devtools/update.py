"""The daily step: pull each bill, rebuild the facts, and rebuild everything that reads them."""
import os
import subprocess
import sys
from typing import Any, Dict, List

from . import blocks, config, decisions, report

AWS_ENV_DROP = ("AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY", "AWS_SESSION_TOKEN", "AWS_DEFAULT_PROFILE")


def aws_env(profile: str) -> Dict[str, str]:
    env = {k: v for k, v in os.environ.items() if k not in AWS_ENV_DROP}
    env["AWS_PROFILE"] = profile
    return env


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


def rebuild() -> List[str]:
    """Everything downstream of the facts. Safe to rerun; nothing here touches the cloud."""
    done = []
    if (config.load().get("stacks")):
        blocks.build()
        done.append("blocks.json")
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
    for line in rebuild():
        print(f"built {line}")
