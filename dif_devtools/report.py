"""
The report: what was decided, what each decision cost or saved, and what moved with no decision. One file, no network.

It isn't a bill report: spend by service, team and month is Report Builder's job. Every figure, label and sentence comes
from decisions.json, worked out by code (page.py); the shared display script only lays them out. Nothing to configure:
the page is current whenever it's looked at, because Update and every recorded decision redraw it.
"""
import html
import json
import os
import shutil
import signal
import subprocess
from typing import Any, Dict, Optional

from . import __version__, config, display, review

# The buttons on a row act in the editor, so they show only there. A copy passed on as a file or a PDF has none.
PAGE_CSS = "[data-act]{display:none!important}.in-editor .acts [data-act]{display:inline-flex!important}"


def _logo() -> str:
    """The dif mark for the dark brand bar, inline, because the page opens with no network."""
    return f'<div class="dif-logo">{display.read_asset("dif-dark.svg").strip()}</div>'


class ReportError(Exception):
    """Something the report needs isn't there yet."""


def esc(text: Any) -> str:
    return html.escape(str(text))


def _layout() -> str:
    """The version and the layout the page was drawn with: a new layout redraws the page even within one version."""
    return f'<meta name="dif-version" content="{__version__}"><meta name="dif-layout" content="review-{review.SCHEMA}">'


def render(data: Dict[str, Any], masked: bool = False) -> str:
    """The page, from decisions.json. Only `review` goes into it, which holds no local path, so the file can be passed on."""
    page = data.get("review")
    if not page:
        raise ReportError("No decisions checked yet. Run: python3 devtools.py check")
    nav = "".join(f'<a class="nav-a" href="#{esc(sid)}"><span class="n">{esc(name)}</span></a>' for sid, name in page["nav"])
    payload = json.dumps(page, separators=(",", ":"), ensure_ascii=False).replace("<", "\\u003c")
    tag = '<span class="dif-tag">Masked</span>' if masked else ""
    foot = (f'<footer class="foot"><span>{esc(page["foot"])}</span><span>Data through {esc(page["as_of"])}</span>'
            f'<span>Computed by code, not a model</span><span>dif DevTools {__version__}</span></footer>')
    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            f'{_layout()}<title>Decision Tracking</title><style>{display.stylesheet()}{display.read_asset("review.css")}{PAGE_CSS}</style></head><body><div class="dif">'
            f'<header class="dif-top">{_logo()}<div class="bar"></div><div class="sec">DevTools</div>{tag}<div class="grow"></div>'
            f'<div class="sec">Through {esc(page["as_of"])}</div></header>'
            + (f'<details class="dif-menu"><summary>Sections</summary><nav>{nav}</nav></details>' if nav else '')
            + f'<div class="dif-layout{"" if nav else " solo"}">' + (f'<nav class="dif-rail">{nav}</nav>' if nav else '')
            + f'<main class="dif-main"><div id="decisions"></div>{foot}</main></div></div>'
            f'<script type="application/json" id="dif-page">{payload}</script>'
            f'<script>{display.script()}</script><script>{display.read_asset("review.js")}</script></body></html>')


def is_current() -> bool:
    """Whether report.html was drawn by this version, so an upgrade redraws it without anyone asking."""
    try:
        with open(config.path("report.html"), encoding="utf-8") as fh:
            head = fh.read(4096)
    except OSError:
        return False
    return _layout() in head


def build() -> str:
    """Draw report.html from the last check of the decisions."""
    data = config.read_json("decisions.json")
    if not data or (data.get("review") or {}).get("schema") != review.SCHEMA:
        from . import decisions
        data = decisions.check()
    target = config.path("report.html")
    with open(target, "w", encoding="utf-8") as fh:
        fh.write(render(data))
    return target


# Windows: Edge comes with every Windows 10 and 11; Chrome installs for everyone or for one user.
WINDOWS_BROWSERS = tuple(os.path.join(base, *rest) for base, rest in (
    (os.environ.get("PROGRAMFILES(X86)", r"C:\Program Files (x86)"), ("Microsoft", "Edge", "Application", "msedge.exe")),
    (os.environ.get("PROGRAMFILES", r"C:\Program Files"), ("Microsoft", "Edge", "Application", "msedge.exe")),
    (os.environ.get("PROGRAMFILES", r"C:\Program Files"), ("Google", "Chrome", "Application", "chrome.exe")),
    (os.environ.get("PROGRAMFILES(X86)", r"C:\Program Files (x86)"), ("Google", "Chrome", "Application", "chrome.exe")),
    (os.environ.get("LOCALAPPDATA", ""), ("Google", "Chrome", "Application", "chrome.exe")),
) if base)
BROWSERS = ("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome", "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
            "/Applications/Chromium.app/Contents/MacOS/Chromium", "google-chrome", "google-chrome-stable", "chromium", "chromium-browser",
            "microsoft-edge", "microsoft-edge-stable", "msedge", "chrome") + WINDOWS_BROWSERS


# Headless Chrome is started so it never asks a keychain or password store for anything (DIF needs none of it), with no pipes
# to wait on, and in a process group of its own, so on a timeout its helper processes go with it and nothing can hang.
BROWSER_FLAGS = ["--headless=new", "--disable-gpu", "--no-first-run", "--disable-extensions", "--use-mock-keychain",
                 "--password-store=basic"]


def run_browser(args: list, timeout: int) -> None:
    quiet = {"stdin": subprocess.DEVNULL, "stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL}
    if os.name == "nt":
        quiet["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
    else:
        quiet["start_new_session"] = True
    # VS Code's processes on Windows carry the compatibility layer DetectorsAppHealth. Edge started with it quits at once and a
    # second Edge prints a moment later, so the PDF looked missing. That one layer is dropped; any other stays.
    env = dict(os.environ)
    layers = [name for name in env.pop("__COMPAT_LAYER", "").split() if name.lower() != "detectorsapphealth"]
    if layers:
        env["__COMPAT_LAYER"] = " ".join(layers)
    proc = subprocess.Popen(args, env=env, **quiet)
    try:
        proc.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        if os.name == "nt":
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], capture_output=True)
        else:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except OSError:
                pass
        proc.wait()


def find_browser() -> Optional[str]:
    for name in BROWSERS:
        if os.path.exists(name) or shutil.which(name):
            return name
    return None


def pdf(source: Optional[str] = None, target: Optional[str] = None) -> str:
    """Print the report to PDF with a local browser. Every row is printed open, with its fork drawn."""
    source = source or config.path("report.html")
    target = target or config.path("report.pdf")
    browser = find_browser()
    if not browser:
        raise ReportError("No Chrome, Edge or Chromium found for PDF. report.html opens in any browser and can be printed from there.")
    with open(source, encoding="utf-8") as fh:
        page = fh.read().replace('<html lang="en">', '<html lang="en" data-print>', 1)
    printable = config.path(".report-print.html")
    with open(printable, "w", encoding="utf-8") as fh:
        fh.write(page)
    if os.path.exists(target):
        os.unlink(target)
    try:
        run_browser([browser, *BROWSER_FLAGS, f"--user-data-dir={config.path('.browser')}", "--no-pdf-header-footer",
                     "--print-to-pdf-no-header", "--virtual-time-budget=10000", f"--print-to-pdf={target}",
                     "file://" + os.path.abspath(printable)], timeout=120)
    finally:
        os.unlink(printable)
    if not os.path.exists(target):
        raise ReportError("The browser didn't write a PDF. report.html opens in any browser and can be printed from there.")
    return target
