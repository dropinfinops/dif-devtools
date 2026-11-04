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


AWS_ENV_DROP = ("AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY", "AWS_SESSION_TOKEN", "AWS_DEFAULT_PROFILE")


def aws_env(profile: str) -> Dict[str, str]:
    """The AWS CLI's environment for one named profile, with any keys in the shell taken out so the profile wins."""
    env = {k: v for k, v in os.environ.items() if k not in AWS_ENV_DROP}
    env["AWS_PROFILE"] = profile
    return env


def write_json(value: Any, *parts: str) -> str:
    file = path(*parts)
    os.makedirs(os.path.dirname(file), exist_ok=True)
    with open(file, "w", encoding="utf-8") as fh:
        json.dump(value, fh, indent=2)
        fh.write("\n")
    return file
