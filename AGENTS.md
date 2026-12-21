# dif-devtools

Puts real billed cost on Terraform blocks, records decisions beside the code, and reports what each decision changed:
what could have been against what is, so cost that never happened becomes visible. `devtools.py` does the work. The
extension in `extension/` is a thin layer over it, so chat and CI get the same answers as the editor.

Everything happens inside the editor. `extension/chat.js` runs the person's own coding agent and streams the reply into
one DIF panel on the right (`extension/sidepanel.js`, `viewsContainers.secondarySidebar`). It holds the chat for blocks and the
report. There's one button, Why?, and its target always says which button, which resource and which project (`blockTarget`,
`eventTarget` in `extension/lens.js`). Reuse it for new surfaces.

## Install and setup

- Each system's package carries everything DIF runs on: Python and DuckDB in `runtime/`, dif-engine in `engine/`, Report
  Builder in `report-builder/`. `npm run package:all` builds all six (Mac, Linux and Windows; x64 and arm64) on one machine
  with `scripts/package.mjs`, pinned and checked by SHA-256. Nothing is downloaded when the extension runs. A person brings
  VS Code and the cloud sign-ins they already have. The carried Python is `runtime/python/python.exe` on Windows and
  `runtime/python/bin/python3` elsewhere (`CARRIED_PYTHON` in `extension/extension.js`).
- Every external program is started by full path (`dif_devtools/cli.py`, a copy of the engine's): on Windows the cloud CLIs
  are `.cmd` launchers. A person's words never go on a command line: chat sends the question on stdin and the rules in a file.
- Setup is the Connect screen (`extension/connect.js`), which opens by itself the first time nothing is connected: dif-engine
  finds the bills, `dif_devtools/stacks.py` finds the Terraform stacks, everything worth reading is ticked, and one button
  connects, runs the first Update and opens both reports. Nothing is typed. `DIF: Check Setup` (or `/check`) shows each piece.
- `~/.dif/config.json` is the one config. `config.migrate` folds an older machine's two configs into it, keeping both as backups.
- `npm run test:connect` drives the Connect page in Chrome. `extension/test/first-run.js` runs the whole install in VS Code
  from an empty DIF folder, against real clouds, by hand. `extension/test/ci.js` runs a package from made-up sample bills
  (`fixture-home.py`) on every system in CI (`.github/workflows/package.yml`), with no cloud keys.

## Changing the code

- `python3 -m unittest discover -s tests` and `npm test` run everything. `npm run test:page` drives the real report panel in
  Chrome, and `npm run test:editor` runs inside VS Code.
- Numbers come from `facts.json`, computed by code. Never let a model compute one or write one into a file.
- Read the facts and never import the engine. A missing fact is an engine change, a minor version bump.
- The report follows the DIF data display, shared with Report Builder: `dif_devtools/assets/display/dif-display.css`
  and `dif-display.js` (tokens, charts, colours, number formats), and the decision row in `dif-decisions.css` and `.js`.
  Change every product's copy together.
  `dif_devtools/display.py` writes numbers exactly as the script does; `tests/formats.json` holds both to it.
- Decision Tracking is a review of decisions, not the bill: spend by service, team and month is Report Builder's job.
  `review.py` works out its page (`review` in `decisions.json`): To decide first, then one card per decision. A card's face
  holds only what its one action needs (what, one picture, a month, when and where); its foot has at most one button,
  outside the click that opens the card. The picture is could have been against what is when there's something to set
  against it, else a year of the block's cost (`spark.face`), and none at no charge. Inside, each said once: why, who
  made the call and the record's commit, where each figure comes from (not the figure again), the bill lines. The day is in the foot only.
  `assets/review.js` and `review.css` draw it, DevTools' own. Who is the author of the commit that holds the record; Copy for
  review copies a line the editor reads from `targets`, never from the page. `page.py` writes
  `page`, the rows Report Builder and Core draw with the shared script; Your Cloud Spend reads it, so its shape stays.
  Neither holds a local path. The rows share ids, so one `targets` serves both.
- Counting holds up when checked: a block the bills never held counts nothing; one that stopped billing counts only the
  change its decision expected (all of it when the decision was to turn it off); On purpose counts only a rise on the bill.
- Saved, Avoided and On purpose are never added together, and no total appears anywhere. An estimate carries a `~`
  wherever it's shown. A rise isn't red: coral marks the gap and "no decision".
- Report pages stay one file: data, script, styles and fonts inline, no network. A row's buttons work in the editor only,
  and only a person's click reaches it.
- State files can hold secrets. Read ids and types only, and never write state to disk.
- Join a cost to the block that owns the id. Add a type to `NO_CHARGE_PREFIXES` if it only references one.
- Chat is read-only, at a block, on the report and on the cost report. The page has nothing to configure.
- The cost report is Report Builder's page in the same frame host (`extension/panel.js`). Its Ask buttons reach the chat through
  `window.difHost.ask` only right after a person's click, and bring the figures that part of the page shows, cleaned to short
  single lines (`lens.costPrompt`). The page's own prompt is never used.
- A decision is one file per block, named by `decisions.file_name`, with no date in the name and no version list. Git holds the history.
- A model drafts words only (`kind`, `what`, `why`), and code drops anything else. Nobody types a number: every figure comes
  from the bill or a dated list price, worked out by code (`decisions.fork_for`, `card.py`). Code writes the file, after the
  person has clicked Record, and refuses if the file moved since they reviewed it.
- The option not taken is the setting an edit replaced, else the other option DIF priced for the block, else the bill
  before. Which swaps DIF prices lives in `dif_devtools/assets/alternatives.json`; change `docs/alternatives.md` with it.
  Prices are read during Update only (`prices.py`), and everything else reads `prices.json`.
- A move with no decision is found by `moves.py` alone, for both pages and the editor's line: last week's typical day against
  the four weeks before it, held until the cost goes back, on the days the facts hold (`window.daily_days`, 60 from engine
  0.9.0). Facts from an older engine fall back to 30 days against 30, so a move is never hidden.
- Decide is offered for an edited cost setting, a block at 1% of the bill, or a block that moved with no decision. "Record
  this" in chat always works. After each reply while the card is open, code writes one "In the card" line.
- Which settings are cost settings lives in `dif_devtools/assets/cost_settings.json`. Change `docs/cost-settings.md` with it.
- Keep Saved and Avoided apart. Avoided is an estimate and is never added to Saved.
- Real bills never go in this repo.
