"""
A copy of dif-engine's dif_engine/cli.py (products never import the engine). Change every copy together.

Starting the command-line tools DIF uses (aws, az, bq, gcloud, duckdb) the same way on macOS, Linux and Windows.

Each tool is started by its full path, found the way a shell would find it. On Windows that matters: az, gcloud and bq are
.cmd launchers, and Windows finds a bare name only when it's an .exe, so `az` alone would read as not installed.

A .cmd launcher hands its arguments to cmd.exe, which reads & | < > ^ as commands of its own (an Azure URL's `&` would end
the command there). So for a launcher every argument is put in double quotes, where cmd.exe leaves those alone. Two things
quotes don't protect, a double quote inside an argument and %NAME%, which cmd.exe always expands, are refused before
anything runs, and so is a line break, which ends a command. DIF's own arguments never carry them.
"""
import os
import re
import shutil
from typing import Callable, List, Optional, Sequence, Union

LAUNCHERS = (".cmd", ".bat")


class UnsafeArgument(ValueError):
    """An argument cmd.exe would change on its way to a .cmd launcher."""


def resolve(name: str, which: Callable[[str], Optional[str]] = shutil.which) -> str:
    """A tool's full path, or the name as given when it isn't found (the caller then says it isn't installed)."""
    if os.path.dirname(name):
        return name
    # Windows would otherwise look in the current folder first, where a repo could hold its own aws.cmd.
    if os.name == "nt":
        os.environ.setdefault("NoDefaultCurrentDirectoryInExePath", "1")
    return which(name) or name


def _quoted(arg: str) -> str:
    if '"' in arg or "%" in arg or "\r" in arg or "\n" in arg:
        raise UnsafeArgument(f"{arg[:80]!r} can't be passed to a Windows .cmd launcher safely (it holds a double quote, % or a line break).")
    # Backslashes just before the closing quote would escape it, so the whole run of them is doubled.
    return '"' + re.sub(r"(\\+)$", r"\1\1", arg) + '"'


def command(cmd: Sequence[str], windows: Optional[bool] = None,
            which: Callable[[str], Optional[str]] = shutil.which) -> Union[List[str], str]:
    """What to hand subprocess: the list with the tool's full path, or, for a Windows launcher, one command line with every
    argument quoted."""
    windows = os.name == "nt" if windows is None else windows
    program = resolve(cmd[0], which)
    args = [program, *cmd[1:]]
    if windows and program.lower().endswith(LAUNCHERS):
        return " ".join(_quoted(a) for a in args)
    return args
