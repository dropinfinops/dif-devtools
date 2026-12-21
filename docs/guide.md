# dif DevTools: the guide

The [README](../README.md) gets you going. This is everything else.

Real billed cost on your Terraform blocks, a record of what was decided and why, and a report of what each decision
changed: what could have been against what is, so the cost that never happened becomes visible.

Other tools estimate from price lists. This reads your own bill, on your own machine. There's no account, no
service and nothing to deploy.

## What you get

**On each Terraform block:** what it actually cost over the last 30 days, what changed, who owns it, and any decision
on record. Hover for the cost split into what exists, how much, what rate and how long, with the 30 days before.

**A Why? button:** press it on a block or a report row and the dif panel opens on the right, already knowing which
button, which resource and which project, and it answers. It holds the chat for blocks and the report, shows live what
the agent is doing, and lists the project's decisions so you can jump to each. Nothing opens a terminal. Chat at a block
can read but not change anything, and it runs through the coding agent you already have.

**A decision record:** one small file per block in your repo, named after the block. Press **Decide** and the card opens,
pinned in the panel. dif offers it when you edit a [cost setting](cost-settings.md), the block is at least 1% of the
bill, or its cost moved with no decision on record, and stays quiet otherwise. Saying "record this" in chat always works.

You never type a number. dif fills in the [option not taken](alternatives.md) and what the block costs now, from the
bill or a dated list price, and preselects the kind from the direction of the cost. You write the words, or paste them
from a similar decision. Nothing runs until you ask: say something in the chat while the card is open and the agent
drafts into the fields you haven't touched, and after each reply code writes one line saying what's in the card and
what's missing. Press **Record** and
code writes the file for you to commit. The agent never writes a file or a number. There's no version list: git holds
the history, so the diff between commits shows what changed. A daily check compares each record with the bill:

- **Saved:** spend went down, and the bill proves it.
- **Avoided:** you rejected a costlier option. This stays a labelled estimate and is never added to Saved. It counts
  while the block is on the bill: the option you rejected, priced at today's usage from a dated list price.

There's no review date to pick or come back to. The bill is current after every Update, so a decision that stops holding
shows on its own: spend that came back, or a cost over its estimate.
- **Accepted:** this costs more, on purpose, and here's why.

**Decision Tracking,** your decisions and what each one changed, not a report of the bill (spend by service and month
is Your Cloud Spend, from [Report Builder](../../dif-report-builder)). It follows a decision's flow. One sentence says how
many are to decide and decided, and what the decided ones are worth. **To decide** comes first, the biggest change first:
a cost that moved with nothing on record, a saving that came back, a cost over its estimate, a record to confirm. A move
is last week's typical day against the four weeks before it, so a one-day spike never shows; it waits for a decision until
the cost goes back, for up to four weeks. Each has one button, **Decide** or **Change**. Then **Decided**, newest first. A card's face holds what was decided, one picture, what that's worth a month, and when and
where (in the editor the file opens the block). The picture is **what could have been** against **what is** when there's
something to set against it, else a year of the block's cost; at no charge there's none.
Open a card for the rest, each said once: why, who made the call and the record's commit, where each figure comes from,
the bill lines, and the year when the bars are the face. Inside a decided card: **Change**, and **Copy
for review**, one line to paste into a self-review, a PR or a wins channel. What the bill can't count (a block gone from
the code, or one the bills never held) and how it's counted are folded away at the end. Type in the filter to find a
service, a file, a person or a word from a reason. It's current whenever you look, because Update and every recorded decision redraw it. It's a single HTML file
with no network calls, plus a PDF (its PDF button), so it opens anywhere.

**Beside the code, quietly:** a line above each decided block says what the decision did ("Avoided ~$1.04/mo vs Claude
Sonnet 4.5"), and above a block that moved with nothing on record, by how much. The status bar says plain **dif** until
something moved with no decision.

## Install

dif runs inside VS Code on your own machine. There's no account, no service and nothing to deploy, and it reads your bills
with the cloud sign-ins you already have.

### What you need

- **VS Code 1.106 or later** on macOS, Windows or Linux, on Intel/AMD or ARM. On Linux, VS Code itself needs glibc 2.28 or
  later (Ubuntu 20.04, Debian 10, RHEL 8 or newer).
- **The CLI for each cloud you read, signed in.** AWS: the [AWS CLI v2](https://docs.aws.amazon.com/cli/latest/userguide/getting-started-install.html), signed in with
  `aws configure sso` or keys. Azure: the [Azure CLI](https://learn.microsoft.com/cli/azure/install-azure-cli), signed in with `az login`. GCP: the
  [Google Cloud CLI](https://cloud.google.com/sdk/docs/install), signed in with `gcloud auth login` (it includes `bq`).
- **Read access to a billing export** for each cloud. See [the billing exports dif reads](#the-billing-exports-dif-reads).
- **For chat, optional:** [Claude Code](https://code.claude.com/docs/en/setup), signed in. The Claude Code extension for VS
  Code is enough; dif uses the agent it carries. Everything except chat works without it.
- **For PDFs, optional:** Chrome or Edge. Edge comes with Windows.

That's all. Python and DuckDB come inside the extension, so there's nothing else to install.

### Download the package for your system

| Your system | Package |
|---|---|
| Windows, Intel or AMD | `dif-devtools-<version>-win32-x64.vsix` |
| Windows on ARM (Snapdragon, Surface Pro X) | `dif-devtools-<version>-win32-arm64.vsix` |
| Linux, Intel or AMD | `dif-devtools-<version>-linux-x64.vsix` |
| Linux on ARM | `dif-devtools-<version>-linux-arm64.vsix` |
| Mac with Apple silicon (M1 or later) | `dif-devtools-<version>-darwin-arm64.vsix` |
| Mac with Intel | `dif-devtools-<version>-darwin-x64.vsix` |

They're on this repository's **Releases** page. Not sure which? Windows: Settings > System > About > System type. Linux:
`uname -m` says `x86_64` or `aarch64`. Mac: Apple menu > About This Mac.

### Install it and connect

1. In VS Code, open the Extensions view, click **…** at its top right, choose **Install from VSIX…** and pick the file.
   From a terminal instead: `code --install-extension dif-devtools-<version>-<system>.vsix`.
2. Open the folder that holds your Terraform. **Connect** opens by itself the first time. It lists the bills your sign-ins
   can read and the Terraform stacks in your open folders, and ticks everything worth reading.
3. Press **Connect**. dif copies each bill to your machine, builds both reports and opens them: **Decision Tracking** and
   **Your Cloud Spend**. The first time takes about a minute; a large bill takes longer.
4. Anything missing shows in **dif: Check Setup** (or type `/check` in the dif panel), each row with the one thing that
   fixes it: a CLI to install, a sign-in that expired, a bill not delivered yet.

From then on, **Update** in the dif panel pulls the bills again and rebuilds both reports. Bills refresh about daily.

### Finding dif in VS Code

- **The dif panel** is in the right-hand sidebar. Press ⌥⌘B on a Mac or Ctrl+Alt+B on Windows and Linux (View > Appearance >
  Secondary Side Bar), then pick the **dif** tab. Its title bar has **Your Cloud Spend**, **Decision Tracking** and
  **Update**, and its chat box also takes `/report`, `/decisions`, `/update`, `/connect` and `/check`.
- **Every action is in the Command Palette** (⇧⌘P on a Mac, Ctrl+Shift+P on Windows and Linux). Type `dif` to see them.
- **The dif item in the status bar**, bottom right, opens Decision Tracking.

### Adding a bill later

Connect opens by itself only the first time. When a new export appears (another account, another cloud, an export you've
just set up), run **dif: Connect Your Clouds** from the Command Palette, or type `/connect` in the dif panel. The new export is
ticked, and the bills you already have stay as they are.

## The billing exports dif reads

dif reads one export per cloud and never creates or changes one. With no export, Connect says so and links to where you'd
make it. Read access is all it needs. The roles below are the usual ones, from each cloud's documentation (read 11-06);
your organisation may grant the same reads another way.

| Cloud | The export | Read access dif needs |
|---|---|---|
| AWS | A FOCUS 1.0 export: Billing and Cost Management > Data Exports > Create, "FOCUS 1.0 with AWS columns", Parquet, overwrite. It usually lives in the management (payer) account. CUR 2.0 and FOCUS 1.2 can't be read yet. | `bcm-data-exports:ListExports` and `GetExport` to find it, and `s3:ListBucket` and `s3:GetObject` on its bucket and prefix. `pricing:GetProducts` is optional: it prices the option not taken. |
| Azure | A FOCUS cost export: Cost Management > Exports > Add > "Cost and usage (FOCUS)", Parquet, daily. It can sit on a subscription, a billing account or a billing profile. | To find it, a Cost Management read role at the export's scope (for example Cost Management Reader), or **Reader** on the storage account it writes to: dif then finds it by its files. To read the files, **Storage Blob Data Reader** on that storage account or its container. If that storage account has a firewall, your network's public IP must be allowed. |
| GCP | The BigQuery billing export: Billing > Billing export > BigQuery export. Standard works; detailed usage cost adds resource ids, so costs can reach your Terraform blocks. | **BigQuery Data Viewer** on the export's dataset, and **BigQuery Job User** on a project to run the queries. |

Bills in another currency are converted to US dollars with the bill's own figures (Azure's USD columns, GCP's rate on each
row), never an outside rate. Anything the bill gives no rate for is left out and listed.

### Setting up an Azure FOCUS export

1. Make sure the subscription has the `Microsoft.CostManagementExports` resource provider registered (Subscriptions >
   your subscription > Resource providers). Without it, Azure accepts an export and delivers nothing.
2. Cost Management > Exports > **Add**. Pick **Cost and usage details (FOCUS)**, daily, month to date.
3. Choose a storage account, a container and a folder, **Parquet**, and turn **overwrite** on, so each month is one copy.
4. Give yourself **Storage Blob Data Reader** on that storage account. A reader that should see only this bill needs **Reader**
   on the storage account and **Storage Blob Data Reader** on the container: dif then finds the export by its files.
5. The first run arrives within a day. Then run **dif: Connect Your Clouds** to add it (see [adding a bill later](#adding-a-bill-later)).

## What dif reads, and what it never does

- It reads with your own sign-ins, read-only. It never creates or changes an export, a resource or a setting in any cloud.
- Bills are copied to `~/.dif` on your machine (on Windows, `C:\Users\<you>\.dif`) and stay there.
- Terraform state is read in memory for resource ids and types only, and never written anywhere.
- dif itself sends nothing anywhere: no account, no telemetry. Chat runs through your own coding agent, which sends your
  question and the files it reads (the bill facts, the report) to its model provider under your account, as it does for
  anything else you ask it.

## When something's wrong

| You see | What to do |
|---|---|
| Check setup: a sign-in "not signed in" | Run the command on that row: `aws sso login --profile <name>`, `az login` or `gcloud auth login`. Then press Update. |
| "The storage account's firewall doesn't let this machine in" | Your IP changed, or isn't on the storage account's list. Its owner adds it under the storage account's Networking, or runs the command shown. |
| Connect finds no bills for a cloud | No export, or your sign-in can't read it. The note on that cloud says which, with the link. |
| "No coding agent found" | Install Claude Code and sign in, or set `dif.agentPath` to the agent. |
| A cloud's CLI is missing, though you installed it | Restart VS Code, so it picks up the new PATH. |
| No PDF | Install Chrome, or on Linux Chromium. Everything else works without one. |
| Update says a stack "is left out. Its folder is gone" | The stack moved or was deleted. Press Connect: it removes the old one and picks the stack up where it is now. The rest of Update ran. |
| Update says there's "no state at" a stack's path yet | It hasn't been applied, or its state moved. Apply it once, or press Connect. |
| Update can't read a stack's state in S3 | The line says what AWS answered. If the sign-in expired, run `aws sso login --profile <name>`, then press Update. |

## Known issues

These are open, and being fixed:

- In VS Code, Your Cloud Spend shows no Ask buttons. They work in a browser: **dif: Open Your Cloud Spend in
  Browser**.

## Running it from a terminal

`python3 devtools.py update` does what the Update button does, with the same `~/.dif/config.json` that Connect writes.
`python3 devtools.py doctor` prints Check setup. The extension carries the Python and DuckDB it uses; a terminal needs
Python 3.9 or later, the DuckDB CLI and [dif-engine](../../dif-engine) beside this folder.

Chat needs Claude Code, which dif finds on its own. Set `dif.agentPath` to use another install, and `dif.chatModel` to
change the model. A smaller model answers faster.

## How a team is found, with no tags

Credit goes to teams, and dif looks in this order:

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
- The option not taken is priced for AWS only, and for the swaps in [alternatives](alternatives.md). A newer instance
  type or a runtime upgrade is measured from the bill before and after, since a list price would mislead.
- Blocks that stopped billing together are one row with no Decide: a decision is recorded against one block, not a stack.
- Next-day readings cover only the last 14 days of a resource.
- A renamed or deleted block both show **Block not found**, and the record stops counting. So a saving made by deleting
  a block isn't credited yet.
- In free chat, "never compute a number" is a rule the model is given, not something code can enforce. A decision draft is
  enforced: code drops any number the person didn't say.
- Edits to a setting held in a variable, a `.tfvars` file, `locals` or a module input aren't noticed. See
  [cost settings](cost-settings.md).
- Proven on two small AWS accounts, a real Azure FOCUS export and a real GCP billing export. Azure and GCP costs reach
  Terraform blocks in tests, and aren't proven on a real join yet.

## Tests

```bash
python3 -m unittest discover -s tests   # the numbers
npm test                                # what a block says
npm run test:editor                     # inside real VS Code, with DIF_TEST_STACK set to a Terraform folder
npm run package:all                     # the six packages, one per system
```

CI (`.github/workflows`) runs the tests on Linux and Windows, Intel/AMD and ARM, on every push. On each release it installs
every package on its own system and runs it inside VS Code from made-up sample bills (`extension/test/fixture-home.py`,
`extension/test/ci.js`). No cloud keys are used or stored.

## License

Apache-2.0. The fonts in `dif_devtools/assets/fonts` are under the SIL Open Font License.
