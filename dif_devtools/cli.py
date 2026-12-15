"""
A copy of dif-engine's dif_engine/cli.py (products never import the engine). Change every copy together.

Starting the command-line tools DIF uses (aws, az, bq, gcloud, duckdb) the same way on macOS, Linux and Windows.

Each tool is started by its full path, found the way a shell would find it. On Windows that matters: az, gcloud and bq are
.cmd launchers, and Windows finds a bare name only when it's an .exe, so `az` alone would read as not installed.

A .cmd launcher hands its arguments to cmd.exe, which reads & | < > ^ as commands of its own (an Azure URL's `&` would end
the command there). So for a launcher every argument is put in double quotes, where cmd.exe leaves those alone. Two things
quotes don't protect, a double quote inside an argument and %NAME%, which cmd.exe always expands, are refused before
anything runs, and so is a line break, which ends a command. DIF's own arguments never carry them.

Windows gives a changed PATH only to programs started after the change. A CLI installed while VS Code is open isn't on the
PATH VS Code, and so DIF, started with, and closing every window and opening VS Code again was the only way to reach it (seen
12-15 on Windows 11: Reload Window wasn't enough). So a tool not found there is looked for again on the PATH Windows has saved.
"""
import os
import re
import shutil
from typing import Callable, List, Optional, Sequence, Union

LAUNCHERS = (".cmd", ".bat")


class UnsafeArgument(ValueError):
    """An argument cmd.exe would change on its way to a .cmd launcher."""


def saved_path() -> str:
    """On Windows, the PATH a program started now would get: the system's entries, then the user's, read from where Windows
    keeps them. Empty on other systems, and when neither can be read."""
    if os.name != "nt":
        return ""
    import winreg
    parts = []
    for root, key in ((winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment"),
                      (winreg.HKEY_CURRENT_USER, "Environment")):
        try:
            with winreg.OpenKey(root, key) as handle:
                value, _ = winreg.QueryValueEx(handle, "Path")
        except OSError:
            continue
        if isinstance(value, str) and value:
            parts.append(winreg.ExpandEnvironmentStrings(value))
    return os.pathsep.join(parts)


def which(name: str) -> Optional[str]:
    """A tool's full path, found the way a shell would find it, or None when it isn't installed. The PATH this program
    started with comes first; on Windows, the PATH saved since then is looked at too."""
    # Windows would otherwise look in the current folder first, where a repo could hold its own aws.cmd.
    if os.name == "nt":
        os.environ.setdefault("NoDefaultCurrentDirectoryInExePath", "1")
    found = shutil.which(name)
    if found:
        return found
    saved = saved_path()
    return shutil.which(name, path=saved) if saved else None


def resolve(name: str, which: Callable[[str], Optional[str]] = which) -> str:
    """A tool's full path, or the name as given when it isn't found (the caller then says it isn't installed)."""
    if os.path.dirname(name):
        return name
    return which(name) or name


def _quoted(arg: str) -> str:
    if '"' in arg or "%" in arg or "\r" in arg or "\n" in arg:
        raise UnsafeArgument(f"{arg[:80]!r} can't be passed to a Windows .cmd launcher safely (it holds a double quote, % or a line break).")
    # Backslashes just before the closing quote would escape it, so the whole run of them is doubled.
    return '"' + re.sub(r"(\\+)$", r"\1\1", arg) + '"'


def command(cmd: Sequence[str], windows: Optional[bool] = None,
            which: Callable[[str], Optional[str]] = which) -> Union[List[str], str]:
    """What to hand subprocess: the list with the tool's full path, or, for a Windows launcher, one command line with every
    argument quoted."""
    windows = os.name == "nt" if windows is None else windows
    program = resolve(cmd[0], which)
    args = [program, *cmd[1:]]
    if windows and program.lower().endswith(LAUNCHERS):
        return " ".join(_quoted(a) for a in args)
    return args
