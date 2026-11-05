"""Where DIF keeps its working files, and what it reads. Real bills live here, never in a repo.

~/.dif/config.json is the one config DIF's tools share: the bills (found and pulled by dif-engine), the Terraform stacks,
and the report's settings. A machine set up before 0.6 had a second one, ~/.dif/report/config.json; `migrate` folds it in.
"""
import json
import os
import shutil
from typing import Any, Dict, List, Optional

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
BACKUP = "config.before-one-config.json"
# What the report's old config held that the shared one now keeps. Its title becomes report_title: DevTools has its own.
REPORT_KEYS = ("currency", "calendar", "identities", "profiles", "notes")


def home() -> str:
    return os.path.expanduser(os.environ.get("DIF_HOME", "~/.dif"))


def path(*parts: str) -> str:
    return os.path.join(home(), *parts)


def load() -> Dict[str, Any]:
    file = path("config.json")
    if not os.path.exists(file):
        return {}
    with open(file, encoding="utf-8") as fh:
        return json.load(fh)


def read_json(*parts: str, default: Any = None) -> Any:
    file = path(*parts)
    if not os.path.exists(file):
        return default
    with open(file, encoding="utf-8") as fh:
        return json.load(fh)


AWS_ENV_DROP = ("AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY", "AWS_SESSION_TOKEN", "AWS_DEFAULT_PROFILE")


def aws_env(profile: str) -> Dict[str, str]:
    """The AWS CLI's environment for one named profile, with any keys in the shell taken out so the profile wins."""
    env = {k: v for k, v in os.environ.items() if k not in AWS_ENV_DROP}
    env["AWS_PROFILE"] = profile
    return env


def engine(cfg: Dict[str, Any]) -> str:
    """dif-engine's dif.py: the config's own, then the copy the extension carries (DIF_ENGINE), then the repo beside this one."""
    for candidate in (cfg.get("engine"), os.environ.get("DIF_ENGINE"), os.path.join(os.path.dirname(ROOT), "dif-engine", "dif.py")):
        if candidate and os.path.exists(os.path.expanduser(candidate)):
            return os.path.abspath(os.path.expanduser(candidate))
    raise SystemExit("DIF couldn't find dif-engine. Install DIF DevTools in VS Code, which carries it, or set engine in "
                     "~/.dif/config.json to its dif.py.")


def bill_folder(bill: Dict[str, Any]) -> str:
    """A bill's folder as a full path. A relative one (bills/aws-...) is inside the DIF folder, beside the config."""
    folder = os.path.expanduser(bill["folder"])
    return os.path.abspath(folder if os.path.isabs(folder) else os.path.join(home(), folder))


def source_of(bill: Dict[str, Any]) -> Optional[str]:
    """Where a bill comes from, as dif-engine's pull.source_key says: two bills from one source are one bill."""
    if bill.get("aws_s3"):
        return "AWS " + bill["aws_s3"].rstrip("/")
    if bill.get("azure"):
        a = bill["azure"]
        return " ".join(("Azure", a.get("account", ""), a.get("container", ""), (a.get("path") or "").strip("/")))
    if bill.get("bigquery"):
        table = bill["bigquery"].rsplit(".", 1)[-1]
        for prefix in ("gcp_billing_export_resource_v1_", "gcp_billing_export_v1_"):
            if table.startswith(prefix):
                return "GCP " + table[len(prefix):]
        return "GCP " + bill["bigquery"]
    return None


def bill_folders(cfg: Dict[str, Any]) -> List[str]:
    """Every bill folder that holds a bill file, each source and each folder once, so nothing counts twice. A bill that
    hasn't arrived yet isn't read."""
    out, seen = [], set()
    for bill in cfg.get("bills", []):
        folder = bill_folder(bill)
        source = source_of(bill)
        if folder in seen or (source and source in seen):
            continue
        seen.update(x for x in (folder, source) if x)
        if os.path.isdir(folder) and any(f.endswith((".parquet", ".csv", ".gz", ".json")) and not f.startswith(".")
                                         for _, _, names in os.walk(folder) for f in names):
            out.append(folder)
    return out


def migrate() -> Optional[str]:
    """Fold a machine's two configs into one. Both old files are kept, renamed, beside where they were."""
    cfg = load()
    legacy_file = path("report", "config.json")
    legacy = read_json("report", "config.json")
    if "bills" in cfg or (not cfg.get("exports") and legacy is None):
        return None
    bills = list((legacy or {}).get("bills") or [])
    # One bill per source: DevTools and Report Builder each listed the AWS exports. A DevTools export pulled into the DIF
    # folder's bills/<name>, which stays its folder.
    have = {bill_folder(b) for b in bills} | {source_of(b) for b in bills if source_of(b)}
    for export in cfg.get("exports", []):
        bill = {"name": f"AWS {export['name']}", "folder": export.get("folder") or os.path.join("bills", export["name"])}
        if export.get("s3"):
            bill.update(aws_s3=export["s3"], profile=export.get("profile", ""))
        if bill_folder(bill) in have or source_of(bill) in have:
            continue
        bills.append(bill)
    merged = {k: v for k, v in cfg.items() if k != "exports"}
    merged["bills"] = bills
    for key in REPORT_KEYS:
        if legacy and key in legacy and key not in merged:
            merged[key] = legacy[key]
    if legacy and legacy.get("title"):
        merged["report_title"] = legacy["title"]
    if not merged.get("engine") and legacy and legacy.get("engine"):
        merged["engine"] = legacy["engine"]
    if os.path.exists(path("config.json")):
        shutil.copyfile(path("config.json"), path(BACKUP))
    if legacy is not None:
        os.replace(legacy_file, path("report", BACKUP))
    write_json(merged, "config.json")
    return f"folded {len(bills)} bills into {path('config.json')}; the old files are kept as {BACKUP}"


def write_json(value: Any, *parts: str) -> str:
    file = path(*parts)
    os.makedirs(os.path.dirname(file), exist_ok=True)
    with open(file, "w", encoding="utf-8") as fh:
        json.dump(value, fh, indent=2)
        fh.write("\n")
    return file
