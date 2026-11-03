"""Where DIF keeps its working files, and what it reads. Real bills live here, never in a repo."""
import json
import os
from typing import Any, Dict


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


def write_json(value: Any, *parts: str) -> str:
    file = path(*parts)
    os.makedirs(os.path.dirname(file), exist_ok=True)
    with open(file, "w", encoding="utf-8") as fh:
        json.dump(value, fh, indent=2)
        fh.write("\n")
    return file
