# DIF DevTools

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

| Connect | The DIF panel |
|---|---|
| ![Connect](docs/images/connect.png) | ![The DIF panel](docs/images/panel.png) |

![Decision Tracking](docs/images/decision-tracking.png)

**Later:** the DIF panel is in the right sidebar (⌥⌘B, or Ctrl+Alt+B). A new export: **DIF: Connect Your Clouds**. Something
wrong: **DIF: Check Setup**.

**Read-only.** Your bills stay on your machine. DIF is designed around least privilege and read-only approaches to deliver
the context you need.

Step by step, with what to check at each step: [the Docs](https://dropinfinops.com/resources/install-devtools/). The
pictures here are made-up sample bills.

More in [the guide](docs/guide.md): each cloud's export and the access it needs, setting up an Azure export, what to do when
something's wrong, known issues, and how it works.
