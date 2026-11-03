# dif-devtools

Puts real billed cost on Terraform blocks, records decisions and builds a report. `devtools.py` does the work. The
extension in `extension/` is a thin layer over it, so chat and CI get the same answers as the editor.

Everything happens inside the editor. `extension/chat.js` runs the person's own coding agent and streams the reply into
one DIF panel on the right (`extension/sidepanel.js`, `viewsContainers.secondarySidebar`). It holds the chat for blocks and the
report. There's one button, Why?, and its target always says which button, which resource and which project (`blockTarget`,
`reportTarget` in `extension/lens.js`). Reuse it for new surfaces.

## Changing the code

- `python3 -m unittest discover -s tests` and `npm test` run everything. `npm run test:editor` runs inside VS Code.
- Numbers come from `facts.json`, computed by code. Never let a model compute one or write one into a spec.
- Read the facts and never import the engine. A missing fact is an engine change, a minor version bump.
- Chart rules live in `dif_devtools/charts.py`, colours and type in `dif_devtools/theme.py`. Follow the DIF design
  system: chart order is coral, charcoal, grey, teal, coral tint. A chart gets one axis and direct labels.
- Report pages stay one file: no scripts, no network, fonts embedded.
- State files can hold secrets. Read ids and types only, and never write state to disk.
- Join a cost to the block that owns the id. Add a type to `NO_CHARGE_PREFIXES` if it only references one.
- Chat at a block is read-only. Only report chat may edit, and only `report.spec.json`.
- A decision is one file per block, named by `decisions.file_name`, with no date in the name and no version list. Git holds the history.
- A model drafts words only (`kind`, `what`, `why`), and code drops anything else. Numbers come from the bill or the person. Code writes the
  file, after the person has seen the change and clicked OK, and refuses if the file moved since they reviewed it.
- Recording is offered only for an edited cost setting or a block at 1% of the bill. "Record this" in chat always works.
- Which settings are cost settings lives in `dif_devtools/assets/cost_settings.json`. Change `docs/cost-settings.md` with it.
- Keep Saved and Avoided apart. Avoided is an estimate and is never added to Saved.
- Real bills never go in this repo.
