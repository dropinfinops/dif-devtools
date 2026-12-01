<!-- The dark header's address is absolute because vsce rewrites an img src for the package but not a srcset. -->
<h1><picture><source media="(prefers-color-scheme: dark)" srcset="https://github.com/dropinfinops/dif-devtools/raw/HEAD/docs/images/dif-devtools-dark.png"><img alt="dif devtools" src="docs/images/dif-devtools.png" width="300"></picture></h1>

Your real cloud bill inside VS Code: what each Terraform block costs, what you decided about it, and a cloud cost report,
built on your own machine from your own bills.

![Your Cloud Spend](docs/images/cost-report.png)

## Get going

1. **Download** the `.vsix` for your system from [Releases](../../releases): `win32`, `linux` or `darwin`, then `x64`
   (Intel or AMD) or `arm64`.
2. **Install:** VS Code > Extensions > **…** > **Install from VSIX…**
3. **Connect** opens by itself. Press it, and both reports open in about a minute.

You need VS Code 1.106 or later, your cloud CLIs signed in (`aws`, `az`, `gcloud`), and read access to a billing export.
Python and DuckDB come inside. Chat needs Claude Code, and is optional.

| Connect | The dif panel |
|---|---|
| ![Connect](docs/images/connect.png) | ![The dif panel](docs/images/panel.png) |

![Decision Tracking](docs/images/decision-tracking.png)

**Later:** the dif panel is in the right sidebar (⌥⌘B, or Ctrl+Alt+B). A new export: **dif: Connect Your Clouds**. Something
wrong: **dif: Check Setup**.

**Read-only.** Your bills stay on your machine. dif is designed around least privilege and read-only approaches to deliver
the context you need.

Step by step, with what to check at each step: [the Docs](https://dropinfinops.com/resources/install-devtools/). The
pictures here are made-up sample bills.

More in [the guide](docs/guide.md): each cloud's export and the access it needs, setting up an Azure export, what to do when
something's wrong, known issues, and how it works.
