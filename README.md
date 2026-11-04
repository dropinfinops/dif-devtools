# dif-devtools

Real billed cost on your Terraform blocks, a record of what was decided and why, and a report that builds itself.

Other tools estimate from price lists. This reads your own bill, on your own machine. There's no account, no
service and nothing to deploy.

## What you get

**On each Terraform block:** what it actually cost over the last 30 days, what changed, who owns it, and any decision
on record. Hover for the cost split into what exists, how much, what rate and how long, with the 30 days before.

**A Why? button:** press it on a block or a report row and the DIF panel opens on the right, already knowing which
button, which resource and which project, and it answers. It holds the chat for blocks and the report, shows live what
the agent is doing, and lists the project's decisions so you can jump to each. Nothing opens a terminal. Chat at a block
can read but not change anything, and it runs through the coding agent you already have.

**A decision record:** one small file per block in your repo, named after the block. DIF offers to record one when you
edit a [cost setting](docs/cost-settings.md) or the block is at least 1% of the bill, and stays quiet otherwise. Saying
"record this" in chat always works. The agent drafts it, you see the exact change, and when you click OK code writes the
file for you to commit. The agent never writes a file or a number. There's no version list: git holds the history, so the diff
between commits shows what changed. A daily check compares each record with the bill:

- **Saved:** spend went down, and the bill proves it.
- **Avoided:** you rejected a costlier option. This stays a labelled estimate, is never added to Saved, and stops
  counting at its review date unless someone reconfirms it.
- **Accepted:** this costs more, on purpose, and here's why.

**A report:** one scroll, top to bottom: one figure and what moved first, then 12 months by service, team, product
and account. A section with nothing to say is one line, its chart a click away. It's a single HTML file, with its
script, styles and fonts inside and no network calls, plus a PDF, so it opens anywhere.
Every chart is checked to sum to the bill, and the page says so. Change it by asking your agent: it edits a small
settings file and code redraws the page, so a model never touches a number. In the editor, you ask in the DIF panel.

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

Install the editor extension from the `.vsix`, then run **DIF: Open Report**.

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
