"""
Find the Terraform stacks in the folders open in the editor, so nobody types a path. Read-only: it reads .tf text and
looks for a state file, and never runs terraform or opens state.

A stack is a folder whose .tf files name a backend, or that holds a state file. A folder of .tf files with neither is a
module or was never applied, so it isn't one. DIF reads local state and state in S3. Any other backend is listed with a
note, so it's visible and not silently dropped.
"""
import json
import os
import re
import subprocess
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Callable, Dict, Iterable, List, Optional, Tuple

from . import cli

SKIP = {".terraform", ".git", "node_modules", "__pycache__", ".venv", "venv"}
MAX_DEPTH = 5
BACKEND = re.compile(r'\bbackend\s+"(\w+)"\s*\{', re.S)
CLOUD = re.compile(r'\bcloud\s*\{', re.S)
SETTING = re.compile(r'^\s*(\w+)\s*=\s*"([^"]*)"', re.M)
STATE_FILES = ("terraform.tfstate", "terraform.tfstate.backup")


def _block(text: str, start: int) -> str:
    """The body of the { } block that opens at or after start."""
    open_at = text.index("{", start)
    depth = 0
    for i in range(open_at, len(text)):
        depth += {"{": 1, "}": -1}.get(text[i], 0)
        if depth == 0:
            return text[open_at + 1:i]
    return text[open_at + 1:]


def _tf_text(folder: str, names: Iterable[str]) -> str:
    out = []
    for name in sorted(names):
        if name.endswith(".tf"):
            try:
                with open(os.path.join(folder, name), encoding="utf-8", errors="replace") as fh:
                    out.append(fh.read())
            except OSError:
                pass
    return "\n".join(out)


def stack_of(folder: str, names: List[str]) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
    """One folder as a stack, or a note saying why DIF can't read it, or neither when it isn't a stack."""
    text = _tf_text(folder, names)
    name = os.path.basename(os.path.abspath(folder))
    found = BACKEND.search(text)
    if found:
        kind = found.group(1)
        settings = dict(SETTING.findall(_block(text, found.start())))
        if kind == "s3" and settings.get("bucket") and settings.get("key"):
            stack = {"name": name, "root": folder, "s3_state": f"s3://{settings['bucket']}/{settings['key']}"}
            if settings.get("profile"):
                stack["profile"] = settings["profile"]
            return stack, None
        if kind == "local":
            return {"name": name, "root": folder, "state": settings.get("path", "terraform.tfstate")}, None
        return None, f"{folder}: its state is in a {kind} backend, which DIF can't read yet (it reads local and S3 state)."
    if CLOUD.search(text) and re.search(r"\bterraform\s*\{[^}]*\bcloud\s*\{", text, re.S):
        return None, f"{folder}: its state is in HCP Terraform, which DIF can't read yet (it reads local and S3 state)."
    for state in STATE_FILES:
        if state in names:
            return {"name": name, "root": folder, "state": state}, None
    return None, None


def find(roots: Iterable[str]) -> Dict[str, List[Any]]:
    stacks, notes, seen = [], [], set()
    for root in roots:
        root = os.path.abspath(os.path.expanduser(root))
        base = root.rstrip(os.sep).count(os.sep)
        for folder, dirs, names in os.walk(root):
            dirs[:] = [d for d in dirs if d not in SKIP and not d.startswith(".")]
            if folder.count(os.sep) - base >= MAX_DEPTH:
                dirs[:] = []
            if folder in seen or not any(n.endswith(".tf") for n in names):
                continue
            seen.add(folder)
            stack, note = stack_of(folder, names)
            if stack:
                stacks.append(stack)
            if note:
                notes.append(note)
    names = [s["name"] for s in stacks]
    for stack in stacks:
        if names.count(stack["name"]) > 1:
            stack["name"] = os.path.join(os.path.basename(os.path.dirname(stack["root"])), stack["name"])
    return {"stacks": stacks, "notes": notes}


def resources(stack: Dict[str, Any]) -> Optional[int]:
    """How many resources a local state holds, counted in memory. None for remote state, which is read at Update."""
    if stack.get("s3_state"):
        return None
    try:
        with open(os.path.join(stack["root"], stack.get("state", "terraform.tfstate")), encoding="utf-8") as fh:
            state = json.load(fh)
    except (OSError, ValueError):
        return 0
    return sum(1 for r in state.get("resources", []) if r.get("mode") == "managed" and r.get("instances"))


def _can_read(uri: str, profile: str) -> bool:
    bucket, key = uri[len("s3://"):].split("/", 1)
    env = {k: v for k, v in os.environ.items() if k not in ("AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY", "AWS_SESSION_TOKEN",
                                                              "AWS_DEFAULT_PROFILE")}
    env["AWS_PROFILE"] = profile
    try:
        return subprocess.run(cli.command(["aws", "s3api", "head-object", "--bucket", bucket, "--key", key]), env=env, capture_output=True,
                              timeout=30).returncode == 0
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return False


def pick_profiles(found: List[Dict[str, Any]], profiles: List[str], can_read: Callable[[str, str], bool] = _can_read) -> None:
    """S3 state whose backend names no profile: the first profile on this machine that can read it. Read-only (a HEAD)."""
    for stack in found:
        if stack.get("s3_state") and not stack.get("profile") and profiles:
            with ThreadPoolExecutor(max_workers=min(8, len(profiles))) as pool:
                hits = list(pool.map(lambda p: can_read(stack["s3_state"], p), profiles))
            reader = next((p for p, ok in zip(profiles, hits) if ok), None)
            if reader:
                stack["profile"] = reader
            else:
                stack["unreadable"] = "No AWS profile on this machine can read this state."


LOCATION = ("state", "s3_state", "profile")


def merge(cfg: Dict[str, Any], chosen: List[Dict[str, Any]]) -> Dict[str, List[str]]:
    """Add the chosen stacks, and remove any whose folder is gone: it moved or was deleted, and Connect finds it where it is now.

    One already there, by its folder, keeps its name, team, product and state file: those are the person's. Its state is read
    from where Connect found it only when the backend changed (local to S3, S3 to local, or another bucket or key), because
    Terraform leaves the old local file behind and DIF would go on reading it, or when its local state file is gone."""
    have = cfg.setdefault("stacks", [])
    removed = [s.get("name") for s in have if not os.path.isdir(os.path.expanduser(s.get("root", "")))]
    have[:] = [s for s in have if os.path.isdir(os.path.expanduser(s.get("root", "")))]
    by_root = {os.path.abspath(os.path.expanduser(s.get("root", ""))): s for s in have}
    added, kept, moved = [], [], []
    for stack in chosen:
        root = os.path.abspath(os.path.expanduser(stack["root"]))
        known = by_root.get(root)
        if known is None:
            entry = {k: v for k, v in stack.items() if k in ("name", "root") + LOCATION}
            have.append(entry)
            by_root[root] = entry
            added.append(stack["name"])
            continue
        kept.append(stack["name"])
        local_gone = not known.get("s3_state") and not os.path.isfile(os.path.join(root, known.get("state") or "terraform.tfstate"))
        if (known.get("s3_state") or None) != (stack.get("s3_state") or None) or local_gone:
            for key in LOCATION:
                known.pop(key, None)
            known.update({k: stack[k] for k in LOCATION if stack.get(k)})
            moved.append(known.get("name") or stack["name"])
    return {"added": added, "kept": kept, "moved": moved, "removed": removed}
