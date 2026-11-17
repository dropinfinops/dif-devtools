// Inside VS Code: open a real Terraform file, press the real buttons, and check what the panel really drew.
// The decision steps write to the stack under test and clean up after themselves.
const assert = require("node:assert");
const childProcess = require("child_process");
const fs = require("fs");
const os = require("os");
const path = require("path");
const vscode = require("vscode");

const wait = (ms) => new Promise((r) => setTimeout(r, ms));

async function until(check, label, tries = 120) {
  for (let i = 0; i < tries; i += 1) {
    const value = await check();
    if (value) return value;
    await wait(250);
  }
  throw new Error(`Timed out: ${label}`);
}

async function run() {
  const home = process.env.DIF_HOME || path.join(os.homedir(), ".dif");
  const read = (name) => JSON.parse(fs.readFileSync(path.join(home, name), "utf8"));
  const stack = process.env.DIF_TEST_STACK;
  const blocks = read("blocks.json").blocks.filter((b) => b.file.startsWith(stack + path.sep));
  const recorded = new Set(read("decisions.json").records.map((r) => r.key));
  const said = read("decisions.json").lens || {};
  const billed = blocks.filter((b) => b.status === "billed" && b.effective_30d > 0 && !recorded.has(b.key))[0];
  const decided = blocks.find((b) => recorded.has(b.key));
  const extension = vscode.extensions.getExtension("dropinfinops.dif-devtools");
  const api = await extension.activate();
  const side = () => api.seen.side || {};

  const document = await vscode.workspace.openTextDocument(billed.file);
  await vscode.window.showTextDocument(document);
  const lenses = await until(async () => {
    const found = await vscode.commands.executeCommand("vscode.executeCodeLensProvider", document.uri, 20);
    return found && found.length ? found : null;
  }, "code lenses");
  const titles = lenses.filter((l) => l.range.start.line === billed.line - 1).map((l) => l.command && l.command.title);
  console.log("lenses on", billed.address, JSON.stringify(titles));
  assert.ok(titles.some((t) => t && (t.startsWith("DIF: $") || t.startsWith("DIF · "))), "cost lens on the billed block");
  assert.ok(titles.includes("Why?"), "the one button");
  assert.strictEqual(titles.includes("Decide"), billed.bill_share_pct >= 1 || Boolean(said[billed.key]), "Decide is offered at 1% of the bill or on a move with no decision");
  console.log("status bar:", api.statusText());
  assert.ok(/^(DIF|\$\(circle-filled\) DIF · \d+ moves?, no decision)$/.test(api.statusText()), "the status bar is quiet, or counts what has no decision");

  const hover = await vscode.commands.executeCommand("vscode.executeHoverProvider", document.uri, new vscode.Position(billed.line - 1, 2));
  const text = hover.flatMap((h) => h.contents.map((c) => c.value || "")).join("\n");
  assert.ok(text.includes("What exists"), "hover shows the equation");
  assert.ok(text.includes("Why?"), "hover offers the button");

  if (decided) {
    const opened = await vscode.workspace.openTextDocument(decided.file);
    const said = await vscode.commands.executeCommand("vscode.executeHoverProvider", opened.uri, new vscode.Position(decided.line - 1, 2));
    const words = said.flatMap((h) => h.contents.map((c) => c.value || "")).join("\n");
    console.log("decision in hover:", words.split("\n").filter((l) => l.startsWith("**Accepted") || l.startsWith("**Saved") || l.startsWith("**Avoided"))[0]);
    assert.ok(/\*\*(Saved|Avoided|Accepted): /.test(words), "the hover shows the decision");
    assert.ok(words.includes("dif.openDecision"), "and links to its record");
    const above = (await vscode.commands.executeCommand("vscode.executeCodeLensProvider", opened.uri, 20))
      .filter((l) => l.range.start.line === decided.line - 1).map((l) => l.command && l.command.title);
    console.log("lenses on", decided.address, JSON.stringify(above));
    assert.ok(above[0].startsWith("DIF · ") && above.includes("Decision Tracking"), "a decided block says what the decision did, and links to Decision Tracking");
  }

  const small = blocks.find((b) => b.status === "billed" && b.bill_share_pct < 1 && b.file === billed.file && !said[b.key]);
  const offered = async (block) => {
    const found = await vscode.commands.executeCommand("vscode.executeCodeLensProvider", document.uri, 20);
    return found.some((l) => l.range.start.line === block.line - 1 && l.command && l.command.title === "Decide");
  };
  if (small) assert.strictEqual(await offered(small), false, `${small.address} is under 1% of the bill, so DIF stays quiet`);
  const tunable = blocks.find((b) => b.type === "aws_lambda_function" && b.file === billed.file && b.bill_share_pct < 1 && !said[b.key]);
  assert.ok(tunable, "the stack under test has a small Lambda to edit");
  assert.strictEqual(await offered(tunable), false, "and DIF is quiet about it before the edit");
  const edit = new vscode.WorkspaceEdit();
  edit.insert(document.uri, document.lineAt(tunable.line - 1).range.end, "\n  memory_size = 12345");
  await vscode.workspace.applyEdit(edit);
  await until(() => offered(tunable), "editing a cost setting offers a decision");
  console.log("offered on", tunable.address, "after a cost setting edit");
  await vscode.commands.executeCommand("workbench.action.files.revert");
  await until(async () => !(await offered(tunable)), "undoing the edit goes quiet again");

  await vscode.commands.executeCommand("dif.whyAt", billed.key);
  const talk = api.talks.get(billed.key);
  assert.ok(talk, "chat opens in the panel");
  await until(() => side().target, "the panel drew");
  console.log("panel header:", side().target, "/", side().link);
  assert.strictEqual(side().target, `Why? · ${billed.address} · ${billed.stack}`, "which button, resource and project");
  assert.ok(side().link.includes(path.basename(billed.file)), "a link back to the block");
  await until(() => !talk.busy && side().messages === 3 && !side().status, "first reply");
  assert.strictEqual(talk.messages[1].text, "Why?");
  const first = talk.messages[2].text;
  console.log("reply:", first.slice(0, 320));
  assert.ok(first.length > 5, "the agent replied");
  assert.ok(!first.startsWith("Couldn't reach"), first);
  assert.ok(talk.messages[0].text.includes(billed.lines[0].usage_type), "chat opens with the block's context");
  assert.strictEqual(side().boundaries, 3, "every message is marked with who said it");
  if (decided) assert.ok(side().decisions >= 1, "the panel lists the project's decisions");

  await vscode.commands.executeCommand("dif.whyAt", billed.key);
  assert.strictEqual(talk.messages.length, 3, "a second press doesn't ask again");
  await api.toSide({ ask: process.env.DIF_REAL_AGENT ? "Say that in five words." : "And then?" });
  await until(() => talk.messages.length === 5 && !talk.busy, "second reply");
  console.log("live status seen:", JSON.stringify([...api.seen.statuses]));
  if (!process.env.DIF_REAL_AGENT) assert.ok(api.seen.statuses.has("Reading the bill"), "live status while the agent works");
  console.log("follow-up:", talk.messages[4].text.slice(0, 160));

  await vscode.commands.executeCommand("workbench.action.closeActiveEditor");
  await vscode.commands.executeCommand("dif.openReport");
  const rendered = await until(() => api.seen.rendered, "report drawn in the panel");
  console.log("report panel:", JSON.stringify(rendered));
  assert.ok(rendered.height > 400, "the report drew inside the panel");
  assert.strictEqual(rendered.title, "Decision Tracking");
  assert.ok(rendered.rows > 0, "the report's own script laid out its rows inside the panel");
  assert.ok(rendered.actions > 0, "and their buttons, since it's in the editor");

  if (process.env.DIF_REAL_AGENT) {
    await vscode.commands.executeCommand("dif.recordAt", billed.key);
    await until(() => side().review, "the review card opens");
    // A turn is done when the model has answered what was last said and code has written its card line under the reply.
    const lastYou = () => [...talk.messages].reverse().find((m) => m.role === "you");
    const said = () => [...talk.messages].reverse().find((m) => m.role === "dif").text;
    const answered = (text) => () => !talk.busy && lastYou() && lastYou().text.includes(text) && talk.messages[talk.messages.length - 1].role === "card";
    assert.ok(!talk.busy && !lastYou().text.includes("Decide"), "Decide opens the card and asks the model nothing");
    const review = talk.review;
    await api.toSide({ ask: "Work out from the Terraform why this block exists." });
    await until(answered("Work out"), "the model works out the why", 240);
    console.log("worked out:", JSON.stringify(review.fields), "\nreply:", said(), "\nnote:", review.note);
    assert.ok(review.fields.what, "the card has what");
    assert.ok(!said().includes("```"), "the draft doesn't show as raw text");
    assert.ok(review.fields.why.length > 20, "asking for the why fills it, with no click");
    await api.toSide({ ask: "Keep it. We need this domain for the launch." });
    await until(answered("launch"), "the reason reaches the model", 240);
    console.log("after the reason:", JSON.stringify(review.fields), "\nreply:", said());
    assert.ok(review.fields.kind, "a kind is in the card, from code's direction or what the person said");
    assert.ok(!("expected" in review.fields), "the card has no figure for anyone to fill");
    const replies = talk.messages.filter((m) => m.role === "dif").slice(1).map((m) => m.text);
    console.log("questions per reply:", JSON.stringify(replies.map((t) => (t.match(/\?/g) || []).length)));
    assert.ok(replies.every((t) => (t.match(/\?/g) || []).length <= 1), "the model asks one question at most");
    console.log("card lines:", JSON.stringify(side().cardLines));
    assert.ok(side().cardLines.length >= 2, "code writes the card line after every reply");
    await until(() => side().review && side().ok && side().diff.includes("kind:"), "the change is on screen and OK is live");
    console.log("statuses:", JSON.stringify([...api.seen.statuses]));
    await api.toSide({ press: "cancel" });
    await until(() => !side().review, "cancel closes the card");
    return;
  }

  const log = () => fs.readFileSync(process.env.DIF_FAKE_LOG, "utf8");
  const asked = log().trim().split("\n").length;
  await api.press("why");
  await until(() => log().trim().split("\n").length > asked, "a report row's Why? reached the agent");
  await until(() => side().target && side().target.startsWith("Why? · ") && !side().status, "the panel moved to that row");
  console.log("report row target:", side().target);
  await vscode.commands.executeCommand("dif.ask");
  const report = api.talks.get("report");
  await until(() => report && !report.busy, "report chat is free");
  await api.toSide({ ask: "Add a chart" });
  await until(() => log().includes("Add a chart"), "report chat reached the agent");
  await until(() => !report.busy, "report chat reply");
  await api.toSide({ ask: "record this" });
  await until(() => report.messages[report.messages.length - 1].text.includes("belongs to a block"), "a decision is for a block");
  const calls = log().trim().split("\n").map((l) => JSON.parse(l));
  console.log("first prompt:", calls[0][1].slice(0, 170));
  assert.ok(calls[0][1].includes(billed.address) && calls[0][1].includes(billed.stack), "the agent is told the resource and project");
  assert.strictEqual(calls[0][calls[0].indexOf("--tools") + 1], "Read,Grep,Glob", "block chat is read-only");
  assert.ok(calls[1].includes("--resume") && calls[1].includes("fake-session"), "follow-up resumes");
  const chart = calls.find((c) => c.join(" ").includes("Add a chart"));
  assert.strictEqual(chart[chart.indexOf("--tools") + 1], "Read,Grep,Glob", "report chat reads and never edits");
  console.log("agent calls checked:", calls.length);

  const written = path.join(stack, "decisions", `${billed.address.replace(/\[[^\]]*\]/g, "").replace(/[^A-Za-z0-9_-]+/g, "-")}.md`);
  assert.ok(!fs.existsSync(written), "the test starts with no record on this block");
  try {
    const beforeDecide = log().trim().split("\n").length;
    await vscode.commands.executeCommand("dif.recordAt", billed.key);
    await until(() => side().review, "the review card opens");
    assert.strictEqual(side().target, `Decide · ${billed.address} · ${billed.stack}`, "the header names the button");
    await until(() => side().now && side().now.includes("/mo on the bill"), "code fills what it costs now, before any model");
    console.log("card says:", side().instead, "/", side().now);
    assert.strictEqual(side().reviewDate, require("../record").reviewDefault(), "the review date arrives filled in");
    assert.strictEqual(side().okLabel, "Record", "the button says what it does");
    await until(() => side().note, "the card says what's missing");
    assert.ok(!side().ok, "Record waits for the words");
    assert.strictEqual(log().trim().split("\n").length, beforeDecide, "Decide opens the card and asks the agent nothing");
    assert.ok(!talk.busy && !talk.messages.some((m) => m.role === "you" && m.text === "Decide"), "the chat stays free");
    await api.toSide({ ask: "Keep it as it is." });
    await until(() => log().split("\n").slice(-2)[0].includes("Draft the decision"), "a message with the card open asks for a draft");
    await until(() => side().ok, "the model's draft fills the card and Record wakes up");
    console.log("card line:", side().cardLines.slice(-1)[0]);
    assert.ok(side().cardLines.slice(-1)[0].startsWith("In the card: Accepted · Keep this block as it is."), "code says what's in the card after the reply");
    console.log("draft diff:", side().diff.slice(0, 220));
    assert.ok(side().diff.includes("Keep this block as it is"), "the change is shown before OK");
    assert.ok(!side().diff.includes("999"), "a number from the model is dropped");
    assert.ok(!fs.existsSync(written), "nothing is written before OK");
    assert.ok(calls[0][calls[0].indexOf("--tools") + 1] === "Read,Grep,Glob" && !log().split("\n").slice(-2)[0].includes("Edit"), "the drafting model can't write");

    await api.toSide({ field: "why", value: "" });
    await until(() => !side().ok && side().note.includes("reason"), "OK waits for a reason");
    await api.toSide({ field: "why", value: "Worth keeping for launch." });
    await until(() => side().ok && side().diff.includes("Worth keeping for launch."), "the change follows the edit");
    await api.toSide({ field: "review", value: "90" });
    await until(() => !side().ok && side().bad === "review", "a date picker can't take 90, and the field shows it's what's missing");
    await api.toSide({ field: "review", value: "2027-03-01" });
    await until(() => side().ok && side().diff.includes("review: 2027-03-01"), "a picked date goes in the file");

    fs.mkdirSync(path.dirname(written), { recursive: true });
    fs.writeFileSync(written, "---\nkind: saved\n---\nA file that appeared meanwhile.\n");
    await api.toSide({ press: "ok" });
    await until(() => side().last && side().last.includes("Nothing was written"), "a file changed since review isn't overwritten");
    assert.ok(fs.readFileSync(written, "utf8").includes("appeared meanwhile"), "the other file is untouched");
    fs.unlinkSync(written);
    await api.toSide({ field: "why", value: "Worth keeping for launch, again." });
    await until(() => side().ok && side().diff.includes("launch, again."), "a fresh review");

    await api.toSide({ press: "ok" });
    await until(() => side().last && side().last.includes("Commit it"), "OK writes the file");
    const saved = fs.readFileSync(written, "utf8");
    console.log("written:\n" + saved);
    assert.ok(saved.includes("Worth keeping for launch, again.") && saved.includes(`baseline_monthly: ${billed.effective_30d}`), "the file holds what was reviewed");
    assert.ok(!side().review, "the card closes");
    await until(() => side().decisions >= (decided ? 2 : 1), "the list picks it up");
    const written_ = fs.readFileSync(written, "utf8");
    assert.ok(!/expected_monthly: 999/.test(written_), "no figure from the model reached the file");

    await until(async () => {
      const again = await vscode.commands.executeCommand("vscode.executeHoverProvider", document.uri, new vscode.Position(billed.line - 1, 2));
      return again.flatMap((h) => h.contents.map((c) => c.value || "")).join("\n").includes("Keep this block as it is");
    }, "the editor reads the new decision");

    await api.toSide({ ask: "record this, no reason given" });
    await until(() => side().review && !talk.busy && side().note === "" , "a card opens from chat");
    assert.ok(side().diff.includes("Worth keeping for launch, again."), "an empty reason in a draft leaves what's on record");
    await api.toSide({ ask: "figure please" });
    await until(() => !talk.busy && side().note.includes("Replace"), "while the card is open, chat feeds the draft, and a figure the person never said is blocked");
    console.log("blocked:", side().note);
    assert.ok(!side().ok, "OK stays off");
    await api.toSide({ field: "why", value: "It was worth it." });
    await until(() => side().ok && side().diff.includes("It was worth it."), "fixing the words unblocks it");
    assert.ok(side().diff.includes("- ") && side().diff.includes("+ "), "an update shows old and new");
    await api.toSide({ press: "cancel" });
    await until(() => !side().review, "cancel closes the card");
    assert.ok(!fs.readFileSync(written, "utf8").includes("It was worth it."), "cancel writes nothing");

    await until(() => api.seen.rendered && api.seen.rendered.rows > 0, "the report redrew");
    await api.press("change");
    await until(() => side().review && side().target.startsWith("Change · "), "Change on a report row opens the card on that decision");
    console.log("change from the report:", side().target);
    await api.toSide({ press: "cancel" });
    await until(() => !side().review, "Not a decision closes it, writing nothing");

    await vscode.commands.executeCommand("dif.recordAt", billed.key);
    await until(() => side().review && !talk.busy, "the card opens again");
    await api.toSide({ field: "why", value: "" });
    await until(() => side().bad === "why", "an empty reason is what's missing");
    await api.toSide({ press: "cancel" });
    await until(() => !side().review, "closed");
    await vscode.commands.executeCommand("dif.recordAt", billed.key);
    await until(() => side().review && !talk.busy, "a fresh card");
    await api.toSide({ ask: "work out why this block exists" });
    await until(() => !talk.busy && side().why === "It exists so the site's folder pages load.", "asking for the why fills it, with no click");
    await api.toSide({ press: "cancel" });
    await until(() => !side().review, "closed again");
  } finally {
    if (fs.existsSync(written)) fs.unlinkSync(written);
    childProcess.execFileSync("python3", [path.join(extension.extensionPath, "devtools.py"), "check"], { env: { ...process.env, DIF_HOME: home } });
  }

  const commands = await vscode.commands.getCommands(true);
  for (const name of ["dif.update", "dif.exportPdf", "dif.openInBrowser", "dif.ask", "dif.whyAt", "dif.recordAt", "dif.openDecision", "dif.panel.focus"]) {
    assert.ok(commands.includes(name), name);
  }
  assert.ok(!commands.includes("dif.chatSend"), "the chat under the block is gone");
}

module.exports = { run };
