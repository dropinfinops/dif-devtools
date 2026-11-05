# dif-devtools

Real billed cost on your Terraform blocks, a record of what was decided and why, and a report of what each decision
changed: what could have been against what is, so the cost that never happened becomes visible.

Other tools estimate from price lists. This reads your own bill, on your own machine. There's no account, no
service and nothing to deploy.

## What you get

**On each Terraform block:** what it actually cost over the last 30 days, what changed, who owns it, and any decision
on record. Hover for the cost split into what exists, how much, what rate and how long, with the 30 days before.

**A Why? button:** press it on a block or a report row and the DIF panel opens on the right, already knowing which
button, which resource and which project, and it answers. It holds the chat for blocks and the report, shows live what
the agent is doing, and lists the project's decisions so you can jump to each. Nothing opens a terminal. Chat at a block
can read but not change anything, and it runs through the coding agent you already have.

**A decision record:** one small file per block in your repo, named after the block. Press **Decide** and the card opens,
pinned in the panel. DIF offers it when you edit a [cost setting](docs/cost-settings.md), the block is at least 1% of the
bill, or its cost moved with no decision on record, and stays quiet otherwise. Saying "record this" in chat always works.

You never type a number. DIF fills in the [option not taken](docs/alternatives.md) and what the block costs now, from the
bill or a dated list price, and preselects the kind from the direction of the cost. The agent drafts the words from what
you said, and after each reply code writes one line saying what's in the card and what's missing. Press **Record** and
code writes the file for you to commit. The agent never writes a file or a number. There's no version list: git holds
the history, so the diff between commits shows what changed. A daily check compares each record with the bill:

- **Saved:** spend went down, and the bill proves it.
- **Avoided:** you rejected a costlier option. This stays a labelled estimate, is never added to Saved, and stops
  counting at its review date unless someone reconfirms it.
- **Accepted:** this costs more, on purpose, and here's why.

**A report of decisions,** not of the bill (spend by service and month is [Report Builder](../dif-report-builder)'s job).
Saved, Avoided and On purpose, each its own figure and never added up; then what moved with no decision; then each
decision as a fork, what could have been against what is. Each row opens to its record, and in the editor its buttons
work: **Decide**, **Change**, **Reconfirm**, **Why?** and **Open** the block. It's current whenever you look, because
Update and every recorded decision redraw it. It's a single HTML file with no network calls, plus a PDF, so it opens
anywhere.

**Beside the code, quietly:** a line above each decided block says what the decision did ("Avoided ~$1.04/mo vs Claude
Sonnet 4.5"), and above a block that moved with nothing on record, by how much. The status bar says plain **DIF** until
something moved with no decision.

## Set it up

You need VS Code 1.106 or later for the panel, Python 3.9 or later, the DuckDB CLI and [dif-engine](../dif-engine).

```bash
python3 devtools.py init        # creates ~/.dif
```

Then fill in `~/.dif/config.json`:

```json
{
  "title": "Cloud spend",
  "engine": "/path/to/dif-engine/dif.py",
  "exports": [{"name": "prod", "profile": "my-aws-profile", "s3": "s3://my-bucket/my-prefix/data/"}],
  "stacks": [{"name": "Platform", "root": "/path/to/terraform", "state": "terraform.tfstate", "team": "platform"}],
  "accounts": {"production": "platform"}
}
```

A stack can read remote state instead: use `"s3_state": "s3://bucket/key"` with `"profile"`. State is read in memory
for ids and types only, and is never written to disk.

```bash
python3 devtools.py update      # pull the bills and rebuild everything
```

Install the editor extension from the `.vsix`. The DIF panel on the right has three buttons in its title bar: **Your Cloud Cost Report**
(DIF Report Builder's report of your bills), **Decision Tracking** (this one), and **Update**, which pulls the bills
and rebuilds both. Typing `/report`, `/decisions` or `/update` in the panel's chat box does the same. Your Cloud Cost Report needs
Report Builder set up on the machine; DIF finds it beside the engine, or set `dif.reportBuilder` to its `report.py`.

`update` reads list prices for each block's other option from the AWS Price List, with the first export's profile, which
needs `pricing:GetProducts`. If it can't, the option not taken stays unpriced and nothing else changes.

## Every day

**DIF: Update From the Bill** in the editor, or `python3 devtools.py update`. Anything can trigger it: a schedule, CI
or you. Bills refresh about daily.

Chat needs Claude Code, which DIF finds on its own. Set `dif.agentPath` to use another install, and `dif.chatModel` to
change the model. A smaller model answers faster.

## How a team is found, with no tags

Credit goes to teams, and DIF looks in this order:

1. `CODEOWNERS`, for the stack calling the block rather than a shared module
2. The stack's `team` in `config.json`
3. The account, from `accounts` in `config.json`
4. A `Team` or `Owner` tag, if there is one
5. Otherwise **Unowned**, shown openly

A shared resource shows its owner and isn't split. The bill has one line for it, so nothing can divide it from the
bill alone.

## Known limits

- Spend with no Terraform block stays unattached and is listed. A Bedrock system inference profile is the common
  case: code creates that cost, not a resource.
- New blocks say they're not on the bill yet. Estimates for them aren't built.
- The option not taken is priced for AWS only, and for the swaps in [alternatives](docs/alternatives.md). A newer instance
  type or a runtime upgrade is measured from the bill before and after, since a list price would mislead.
- Blocks that stopped billing together are one row with no Decide: a decision is recorded against one block, not a stack.
- Next-day readings cover only the last 14 days of a resource.
- A renamed or deleted block both show **Block not found**, and the record stops counting. So a saving made by deleting
  a block isn't credited yet.
- In free chat, "never compute a number" is a rule the model is given, not something code can enforce. A decision draft is
  enforced: code drops any number the person didn't say.
- Edits to a setting held in a variable, a `.tfvars` file, `locals` or a module input aren't noticed. See
  [cost settings](docs/cost-settings.md).
- Tested on two small AWS accounts. Azure and GCP id forms are tested, not proven on a real join.

## Tests

```bash
python3 -m unittest discover -s tests   # the numbers
npm test                                # what a block says
npm run test:editor                     # inside real VS Code, with DIF_TEST_STACK set to a Terraform folder
```

## License

Apache-2.0. The fonts in `dif_devtools/assets/fonts` are under the SIL Open Font License.
