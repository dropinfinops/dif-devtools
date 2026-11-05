// A thin editor layer. The numbers and the join live in devtools.py, so chat and CI read the same answers. Everything
// happens inside the editor: one DIF panel on the right holds the chat for blocks and the report.
const vscode = require("vscode");
const childProcess = require("child_process");
const crypto = require("crypto");
const fs = require("fs");
const os = require("os");
const path = require("path");
const chat = require("./chat");
const lens = require("./lens");
const record = require("./record");
const { toHtml } = require("./markdown");
const { reportPanel } = require("./panel");
const { sidePanel } = require("./sidepanel");

const PANEL = "difReport";
const COST_PANEL = "difCostReport";
const SIDE_VIEW = "dif.panel";
const REPORT = "report";
const COST = "cost";
// Talks about a whole report rather than one block: they run in the DIF folder, read-only, and never draft a decision.
const PAGE_TALKS = new Set([REPORT, COST]);
const CORAL = "#E07A5F";
// What a person pressed, not what they said. Their own words are everything else they typed into the chat.
const PRESSED = new Set(["Why?", "Decide", "Change", "Reconfirm", "Record decision"]);
const GREY = "#8C8E97";
const STREAM_MS = 120;
const COMMIT_MS = 15000;

let index = new Map();
let records = [];
let checked = { lens: {}, targets: {}, status: null, alternatives: {} };
let stacks = [];
let costSettings = {};
let asOf = null;
let panel = null;
let costPanel = null;
let side = null;
let shown = null;
let statusItem = null;
let extensionPath = "";
let billedMark = null;
let newMark = null;
let agentPath = null;
let pushTimer = null;
let reviews = 0;
const talks = new Map();
const committed = new Map();
const lensChanged = new vscode.EventEmitter();
const seen = { rendered: null, cost: null, side: null, statuses: new Set() };

function settings() {
  return vscode.workspace.getConfiguration("dif");
}

function home() {
  return settings().get("home") || process.env.DIF_HOME || path.join(os.homedir(), ".dif");
}

function devtools() {
  return path.join(extensionPath, "devtools.py");
}

function python() {
  return settings().get("python") || "python3";
}

function runScript(script, args) {
  return new Promise((resolve, reject) => {
    childProcess.execFile(python(), [script, ...args], { cwd: path.dirname(script), env: { ...process.env, DIF_HOME: home() }, maxBuffer: 1 << 24 }, (error, stdout, stderr) => {
      if (error) reject(new Error((stderr || error.message).trim().split("\n").slice(-3).join(" ")));
      else resolve(stdout);
    });
  });
}

function run(args) {
  return runScript(devtools(), args);
}

// Report Builder's report.py: the setting, then a copy carried in the extension, then the repo beside the engine named in config.json.
function reportBuilder() {
  const candidates = [settings().get("reportBuilder"), path.join(extensionPath, "report-builder", "report.py")];
  const engine = (readHome("config.json") || {}).engine;
  if (engine) candidates.push(path.join(path.dirname(path.dirname(engine)), "dif-report-builder", "report.py"));
  return candidates.find((file) => file && fs.existsSync(file)) || null;
}

function costReady() {
  return Boolean(reportBuilder()) && fs.existsSync(path.join(home(), "report", "config.json"));
}

function runBuilder(args) {
  const script = reportBuilder();
  if (!script) return Promise.reject(new Error("DIF couldn't find Report Builder. Set dif.reportBuilder to its report.py."));
  return runScript(script, args);
}

function findAgent() {
  if (agentPath) return agentPath;
  const claude = vscode.extensions.getExtension("anthropic.claude-code");
  const bundled = claude && path.join(claude.extensionPath, "resources", "native-binary", "claude");
  agentPath = settings().get("agentPath") || process.env.DIF_AGENT || (bundled && fs.existsSync(bundled) ? bundled : null) || chat.shellPath("claude");
  return agentPath;
}

function readHome(name) {
  try {
    return JSON.parse(fs.readFileSync(path.join(home(), name), "utf8"));
  } catch (error) {
    if (error.code !== "ENOENT") vscode.window.showWarningMessage(`DIF couldn't read ${name}: ${error.message}`);
    return null;
  }
}

function loadBlocks() {
  index = new Map();
  const data = readHome("blocks.json");
  asOf = data ? data.as_of : null;
  for (const block of data ? data.blocks : []) index.set(block.key, block);
  const found = readHome("decisions.json") || { records: [] };
  records = found.records || [];
  checked = { lens: found.lens || {}, targets: found.targets || {}, status: found.status || null, alternatives: found.alternatives || {} };
  stacks = (readHome("config.json") || {}).stacks || [];
  lensChanged.fire();
  showStatus();
  vscode.window.visibleTextEditors.forEach(decorate);
  push();
}

// Quiet until it matters: plain DIF when everything that moved has a decision, and a coral dot with the count when something hasn't.
function showStatus() {
  if (!statusItem) return;
  const none = checked.status ? checked.status.none : 0;
  statusItem.text = none ? `$(circle-filled) DIF · ${none} ${none === 1 ? "move" : "moves"}, no decision` : "DIF";
  statusItem.color = none ? CORAL : undefined;
  statusItem.tooltip = asOf ? `Bill through ${asOf}. Open the decisions report.` : "No bill yet. Run DIF: Update From the Bill.";
}

// The report row for a block, so Report in the editor opens the page at it.
function rowFor(key) {
  return Object.keys(checked.targets).find((id) => {
    const t = checked.targets[id];
    return t.key === key || (t.keys || []).includes(key);
  });
}

function recordFor(key) {
  return records.find((r) => r.key === key);
}

function isTerraform(document) {
  return document.uri.fsPath.endsWith(".tf");
}

function blocksIn(document) {
  return lens.findBlocks(document.getText()).map((found) => {
    const key = lens.blockKey(document.uri.fsPath, found.type, found.name);
    return { found, key, block: index.get(key), decision: recordFor(key) };
  });
}

function decorate(editor) {
  if (!billedMark || !isTerraform(editor.document) || !index.size) return;
  const billed = [];
  const others = [];
  for (const { found, block, decision } of blocksIn(editor.document)) {
    const mark = lens.marker(block, decision);
    if (!mark) continue;
    const option = { range: new vscode.Range(found.line, 0, found.line, 0), renderOptions: { after: { contentText: mark.text } } };
    (mark.kind === "billed" ? billed : others).push(option);
  }
  editor.setDecorations(billedMark, billed);
  editor.setDecorations(newMark, others);
}

function stackOf(file) {
  const inside = stacks.filter((s) => file.startsWith(path.resolve(s.root) + path.sep));
  return inside.sort((a, b) => b.root.length - a.root.length)[0];
}

// A block DIF has never seen still gets a chat, from what's in the file.
function resolve(key) {
  if (index.has(key)) return index.get(key);
  const [file, type, name] = key.split("::");
  const folder = vscode.workspace.getWorkspaceFolder(vscode.Uri.file(file));
  const stack = stackOf(file);
  return { key, file, type, name, status: "new", stack: stack && stack.name, project: folder ? folder.name : path.basename(path.dirname(file)) };
}

// The file as of the last commit: empty if it's new to git, null outside a repository. A commit moves this, so it isn't kept long.
function lastCommitted(file) {
  const held = committed.get(file);
  if (held && Date.now() - held.at < COMMIT_MS) return held.text;
  const git = (...args) => new Promise((done) => {
    childProcess.execFile("git", ["-C", path.dirname(file), ...args], { maxBuffer: 1 << 24 }, (error, stdout) => done(error ? null : stdout));
  });
  const text = git("rev-parse", "HEAD").then((head) => (head === null ? null : git("show", `HEAD:./${path.basename(file)}`).then((old) => old || "")));
  committed.set(file, { at: Date.now(), text });
  return text;
}

async function editsIn(document) {
  const before = await lastCommitted(document.uri.fsPath);
  if (before === null) return new Map();
  const edits = record.settingEdits(before, document.getText(), costSettings);
  return new Map([...edits].map(([id, list]) => [`${document.uri.fsPath}::${id}`, list]));
}

const codeLenses = {
  onDidChangeCodeLenses: lensChanged.event,
  async provideCodeLenses(document) {
    if (!index.size) return [];
    const edits = await editsIn(document);
    const out = [];
    for (const { found, key, block, decision } of blocksIn(document)) {
      const range = new vscode.Range(found.line, 0, found.line, 0);
      const said = checked.lens[key];
      const why = new vscode.CodeLens(range, { title: "Why?", command: "dif.whyAt", arguments: [key], tooltip: "Ask why, in the DIF panel" });
      const decide = new vscode.CodeLens(range, { title: "Decide", command: "dif.recordAt", arguments: [key], tooltip: "Record a decision on this block" });
      // A decided block says what the decision did; a block that moved with nothing on record says so. Both come from the daily check.
      if (said && decision) {
        out.push(new vscode.CodeLens(range, { title: `DIF · ${said}`, command: "dif.whyAt", arguments: [key] }), why,
          new vscode.CodeLens(range, { title: "Report", command: "dif.openReport", arguments: [rowFor(key)] }));
        continue;
      }
      if (said) {
        out.push(new vscode.CodeLens(range, { title: `DIF · ${said}`, command: "dif.whyAt", arguments: [key] }), decide, why);
        continue;
      }
      const label = lens.title(block);
      const offer = record.shouldOffer(block, edits.get(key));
      if (!label && !offer) continue;
      if (label) out.push(new vscode.CodeLens(range, { title: label, command: "dif.whyAt", arguments: [key] }));
      out.push(why);
      if (offer) out.push(decide);
    }
    return out;
  },
};

const hovers = {
  async provideHover(document, position) {
    const here = blocksIn(document).find((b) => b.found.line === position.line);
    if (!here) return null;
    const edits = (await editsIn(document)).get(here.key);
    if (here.block && here.block.status === "no_charge" && !here.decision && !edits) return null;
    const parts = [here.block && here.block.status === "billed" ? lens.terms(here.block) : lens.seed(resolve(here.key))];
    if (checked.alternatives[here.key]) parts.push(`_${checked.alternatives[here.key]}_`);
    if (here.decision) parts.push(lens.decisionHover(here.decision));
    if (edits) parts.push(lens.editsHover(edits));
    const actions = lens.hoverActions(here.key, { offer: record.shouldOffer(here.block, edits), record: here.decision });
    const text = new vscode.MarkdownString(parts.join("\n\n") + actions);
    text.isTrusted = { enabledCommands: ["dif.whyAt", "dif.recordAt", "dif.openDecision"] };
    return new vscode.Hover(text);
  },
};

function conversation(key, make) {
  if (!talks.has(key)) talks.set(key, { key, messages: [], session: null, busy: false, asked: false, status: "", review: null, ...make() });
  return talks.get(key);
}

function blockTalk(key) {
  const block = resolve(key);
  const talk = conversation(key, () => ({ messages: [{ role: "dif", text: lens.seed(block) }] }));
  talk.link = { key, label: `${path.basename(block.file)}${block.line ? `:${block.line}` : ""}` };
  return talk;
}

function reportTalk(target) {
  const talk = conversation(REPORT, () => ({ target: { button: "Ask", resource: "The decisions report", project: "Decisions" } }));
  if (target) talk.target = target;
  return talk;
}

function costTalk(where) {
  const talk = conversation(COST, () => ({ target: { button: "Ask", resource: "The cost report", project: "Cost report" } }));
  if (where) talk.target = { button: "Ask", resource: where, project: "Cost report" };
  return talk;
}

function decisionRow(r) {
  const found = Boolean(r.key) && !lens.isLost(r);
  return { key: r.key, path: r.path, found, block: r.block || path.basename(r.path), what: r.what, label: checked.lens[r.key] || lens.decisionLabel(r) };
}

function sideState() {
  const talk = shown && talks.get(shown);
  const inProject = talk && !PAGE_TALKS.has(talk.key);
  const rows = records.filter((r) => !inProject || r.stack === talk.target.project).map(decisionRow);
  const review = talk && talk.review;
  return {
    type: "state", target: talk ? talk.target : null, link: talk ? talk.link : null, busy: Boolean(talk && talk.busy), status: talk ? talk.status : "",
    scope: inProject ? `Decisions in ${talk.target.project}` : "All decisions", decisions: rows, totals: checked.status,
    messages: talk ? talk.messages.map((m) => (m.role === "card" ? m : { role: m.role, html: toHtml(m.text || "…") })) : [],
    review: review && { id: review.id, fields: review.fields, form: review.form, seq: review.seq, saving: review.saving, isNew: !recordFor(talk.key), bad: review.bad,
      fork: review.fork, reconfirm: review.reconfirm,
      ready: Boolean(review.plan) && !review.note, diff: review.plan ? record.diffHtml(review.plan.before, review.plan.after) : "",
      note: review.note || (review.plan && review.plan.ignored ? "Git ignores this file, so it won't be committed. Check the repo's .gitignore." : null) },
  };
}

function push() {
  if (side) side.webview.postMessage(sideState());
}

function pushSoon() {
  if (pushTimer) return;
  pushTimer = setTimeout(() => { pushTimer = null; push(); }, STREAM_MS);
}

async function showTalk(talk) {
  shown = talk.key;
  push();
  await vscode.commands.executeCommand(`${SIDE_VIEW}.focus`);
}

function agentRequest(talk) {
  if (talk.key === REPORT) {
    // Report chat runs in the DIF folder and can read, never change: the page has nothing to configure.
    return { tools: chat.READ_ONLY, allowed: chat.READ_ONLY, system: chat.REPORT_RULES };
  }
  if (talk.key === COST) {
    // Cost report chat reads the bill's facts and the report's own rules and spec. Editing them by chat is S2.1, not built.
    return { tools: chat.READ_ONLY, allowed: chat.READ_ONLY, system: chat.COST_RULES };
  }
  return { tools: chat.READ_ONLY, allowed: chat.READ_ONLY, addDirs: [path.dirname(resolve(talk.key).file)], system: chat.BLOCK_RULES };
}

function theirWords(talk) {
  return talk.messages.filter((m) => m.role === "you" && !PRESSED.has(m.text) && !m.text.startsWith("Why? · ")).map((m) => m.text).join("\n");
}

// The line under a reply while the card is open: what's in it and what's missing, written by code from the card itself.
function cardLine(talk) {
  const review = talk.review;
  if (!review) return;
  const line = record.inCard(review.fields, !review.fork || review.fork.can_avoid !== false);
  talk.messages.push({ role: "card", text: line.text, missing: line.missing, ready: line.missing === "Ready to record." });
}

function extras(talk) {
  const review = talk.review;
  // A reason the model wrote, when the person typed nothing of their own, is flagged on the report until they confirm or rewrite it.
  const whyBy = review.fields.why.trim() && !review.touched.has("why") && !theirWords(talk).trim() ? "dif" : "";
  return { edit: review.edit, whyBy, reconfirm: review.reconfirm };
}

function takeDraft(talk, draft) {
  const review = talk.review;
  if (!review || !draft) return;
  for (const [name, value] of Object.entries(draft)) {
    if (review.touched.has(name)) continue;
    // The kind follows the direction of the cost when code knows it. The model's guess only fills a kind code couldn't tell.
    if (name === "kind" && (review.fork && review.fork.suggested || (value === "avoided" && review.fork && review.fork.can_avoid === false))) continue;
    review.fields[name] = name === "kind" ? value : record.scrub(value, theirWords(talk), record.blockFigures(resolve(talk.key)));
  }
  review.form += 1;
  preview(talk);
}

async function send(talk, question, prompt) {
  if (talk.busy) return;
  const reply = { role: "dif", text: "" };
  talk.messages.push({ role: "you", text: question }, reply);
  const agent = findAgent();
  if (!agent) {
    reply.text = "No coding agent found. Install Claude Code, or set `dif.agentPath`.";
    push();
    return;
  }
  talk.busy = true;
  talk.asked = true;
  talk.status = "Starting";
  push();
  try {
    const opening = PAGE_TALKS.has(talk.key) ? question : lens.firstMessage(resolve(talk.key), home(), question, recordFor(talk.key));
    const args = chat.agentArgs({ prompt: prompt || (talk.session ? question : opening), session: talk.session, model: settings().get("chatModel"), ...agentRequest(talk) });
    const result = await chat.ask({
      agent, args, cwd: home(),
      onText: (text) => { reply.text = record.parseDraft(text).clean; pushSoon(); },
      onStatus: (status) => { talk.status = status; pushSoon(); },
    });
    talk.session = result.session || talk.session;
    const { clean, draft } = record.parseDraft(result.text);
    reply.text = clean || (draft ? "Here's a draft. Check it below." : result.text);
    takeDraft(talk, draft);
    cardLine(talk);
  } catch (error) {
    reply.text = `Couldn't reach the agent: ${error.message}`;
  } finally {
    talk.busy = false;
    talk.status = "";
    push();
  }
}

// The button: opens the panel with its context, and asks. A second press just brings the chat back.
async function whyAt(key) {
  const talk = blockTalk(key);
  const block = resolve(key);
  talk.target = lens.blockTarget(block);
  await showTalk(talk);
  if (!talk.asked) await send(talk, "Why?", lens.whyPrompt(block, home(), recordFor(key)));
  return talk;
}

async function preview(talk) {
  const review = talk.review;
  if (!review) return;
  review.ticket += 1;
  const ticket = review.ticket;
  const unfit = record.problem(review.fields, !review.fork || review.fork.can_avoid !== false);
  try {
    review.note = unfit && unfit.text;
    review.bad = unfit && unfit.field;
    review.plan = unfit ? null : JSON.parse(await run([...record.decideArgs(resolve(talk.key), review.fields, extras(talk)), "--preview"]));
  } catch (error) {
    review.plan = null;
    review.note = error.message;
  }
  if (ticket === review.ticket) push();
}

// The card. Both sides of the decision come from code first (devtools.py fork): the option not taken and what it costs now.
// The kind is preselected from that direction for the person to confirm. A reconfirm keeps the decision and asks for the next review date.
async function openReview(talk, { edit = null, reconfirm = false } = {}) {
  if (talk.review) return;
  const block = resolve(talk.key);
  if (!stackOf(block.file)) {
    talk.messages.push({ role: "dif", text: "This file isn't in a stack DIF knows, so a decision here wouldn't be checked against the bill. Add its folder to `stacks` in `~/.dif/config.json`." });
    return;
  }
  reviews += 1;
  const existing = recordFor(talk.key);
  const fields = record.seed(block, existing);
  if (reconfirm) fields.review = "";
  const review = { id: reviews, fields, form: 0, seq: 0, ticket: 0, touched: new Set(), plan: null, note: null, saving: false, edit, reconfirm, fork: { loading: true } };
  talk.review = review;
  push();
  try {
    review.fork = JSON.parse(await run(record.forkArgs(block, edit)));
  } catch (error) {
    review.fork = { can_avoid: false, now: `Couldn't work out the cost: ${error.message}` };
  }
  if (!existing && review.fork.suggested && !review.touched.has("kind")) review.fields.kind = review.fork.suggested;
  review.form += 1;
  await preview(talk);
}

// Decide drafts a new decision with the model, from the bill and the edit. Change and Reconfirm open the card on what's on record,
// with no model call: the person changes what they want, or says it in the chat.
async function recordAt(key, how = "Decide") {
  const talk = blockTalk(key);
  const block = resolve(key);
  talk.target = lens.blockTarget(block, how);
  if (talk.review && how !== "Decide") talk.review = null;
  const document = await vscode.workspace.openTextDocument(block.file);
  const edits = (await editsIn(document)).get(key);
  const opening = openReview(talk, { edit: record.replaced(edits), reconfirm: how === "Reconfirm" });
  await showTalk(talk);
  await opening;
  if (!talk.review || how !== "Decide" || recordFor(key)) return push();
  await send(talk, "Decide", lens.recordPrompt(block, home(), recordFor(key), edits));
}

async function reviewChange(talk, message) {
  const review = talk.review;
  if (!review) return;
  review.fields = message.fields;
  review.seq = message.seq;
  review.touched = new Set(message.touched);
  await preview(talk);
}

// The file is written; the rest is only keeping the editor and the report in step with it.
async function refreshDecisions() {
  await run(["check"]).catch((error) => vscode.window.showWarningMessage(`DIF couldn't check decisions: ${error.message}`));
  loadBlocks();
  await run(["report"]).catch(() => {});
}

async function reviewOk(talk, message) {
  const review = talk.review;
  if (!review || !review.plan || message.seq !== review.seq || review.saving) return;
  review.saving = true;
  push();
  let written;
  try {
    written = (await run([...record.decideArgs(resolve(talk.key), review.fields, extras(talk)), `--reviewed=${review.plan.sha}`])).trim();
  } catch (error) {
    review.saving = false;
    talk.messages.push({ role: "dif", text: `Nothing was written. ${error.message}` });
    await preview(talk);
    return;
  }
  talk.review = null;
  talk.messages.push({ role: "dif", text: `Written to \`${path.basename(path.dirname(written))}/${path.basename(written)}\`. Commit it when you're ready.` });
  push();
  await refreshDecisions();
}

async function typed(text) {
  const slash = lens.slashCommand(text);
  if (slash === "cost") return openCostReport();
  if (slash === "decisions") return openReport();
  if (slash === "update") return vscode.commands.executeCommand("dif.update");
  const talk = shown ? talks.get(shown) : reportTalk();
  shown = talk.key;
  if (!talk.review && !record.wantsRecord(text)) return send(talk, text);
  if (PAGE_TALKS.has(talk.key)) {
    talk.messages.push({ role: "you", text }, { role: "dif", text: "A decision belongs to a block. Press Why? on the block, then say record this." });
    return push();
  }
  if (!talk.review) {
    const document = await vscode.workspace.openTextDocument(resolve(talk.key).file);
    await openReview(talk, { edit: record.replaced((await editsIn(document)).get(talk.key)) });
  }
  if (!talk.review) return push();
  const asked = talk.session ? text : lens.firstMessage(resolve(talk.key), home(), text, recordFor(talk.key));
  return send(talk, text, lens.draftRequest(asked));
}

async function goToBlock(key) {
  const block = resolve(key);
  const document = await vscode.workspace.openTextDocument(block.file);
  const here = lens.findBlocks(document.getText()).find((b) => b.type === block.type && b.name === block.name);
  const line = here ? here.line : Math.max((block.line || 1) - 1, 0);
  const editor = await vscode.window.showTextDocument(document, { preview: false, viewColumn: vscode.ViewColumn.One });
  const position = new vscode.Position(line, 0);
  editor.selection = new vscode.Selection(position, position);
  editor.revealRange(new vscode.Range(position, position), vscode.TextEditorRevealType.InCenterIfOutsideViewport);
}

async function openDecision(file) {
  await vscode.window.showTextDocument(await vscode.workspace.openTextDocument(file), { preview: true, viewColumn: vscode.ViewColumn.One });
}

function hear(message) {
  const talk = shown && talks.get(shown);
  if (message.type === "ready") push();
  if (message.type === "shown") {
    seen.side = message;
    seen.statuses.add(message.status);
  }
  if (message.type === "ask") typed(message.text);
  if (message.type === "back" && talk && talk.link) goToBlock(talk.link.key);
  if (message.type === "jump") { if (message.found) goToBlock(message.key); else openDecision(message.path); }
  if (message.type === "reviewChange" && talk) reviewChange(talk, message);
  if (message.type === "reviewOk" && talk) reviewOk(talk, message);
  if (message.type === "reviewCancel" && talk) { talk.review = null; push(); }
  if (message.type === "openReport") openReport();
}

const sideView = {
  resolveWebviewView(view) {
    side = view;
    view.webview.options = { enableScripts: true };
    view.webview.html = sidePanel(crypto.randomBytes(16).toString("hex"));
    view.webview.onDidReceiveMessage(hear);
    view.onDidDispose(() => { side = null; seen.side = null; });
  },
};

function reportHtml() {
  try {
    return fs.readFileSync(path.join(home(), "report.html"), "utf8");
  } catch {
    return "<!doctype html><body style='font-family:sans-serif;padding:24px'>No report yet. Run DIF: Update From the Bill.</body>";
  }
}


// A button on a report row. The page names the row; the row's block comes from this machine's decisions.json, never from the page.
async function act(message) {
  const target = checked.targets[message.target];
  if (!target) return;
  if (message.act === "why" && target.kind === "event") {
    const talk = reportTalk(lens.eventTarget(target));
    await showTalk(talk);
    return send(talk, `Why? · ${target.stack}`, lens.whyEventPrompt(target));
  }
  if (!target.key) return;
  if (message.act === "open") return goToBlock(target.key);
  if (message.act === "why") return whyAt(target.key);
  if (message.act === "decide") return recordAt(target.key, "Decide");
  if (message.act === "change") return recordAt(target.key, "Change");
  if (message.act === "reconfirm") return recordAt(target.key, "Reconfirm");
}

let reveal = null;

// Opens the report, at a row when one is named: the editor's Report link lands on that block's decision.
function openReport(row) {
  reveal = typeof row === "string" ? row : null;
  if (panel) {
    panel.reveal();
    if (reveal) panel.webview.postMessage({ type: "reveal", id: reveal });
    return panel;
  }
  panel = vscode.window.createWebviewPanel(PANEL, "DIF report", vscode.ViewColumn.Beside, { enableScripts: true, retainContextWhenHidden: true, localResourceRoots: [] });
  panel.iconPath = vscode.Uri.file(path.join(extensionPath, "media", "icon.png"));
  panel.webview.html = reportPanel(crypto.randomBytes(16).toString("hex"));
  panel.webview.onDidReceiveMessage((message) => {
    if (message.type === "ready") panel.webview.postMessage({ type: "report", html: reportHtml() });
    if (message.type === "act") act(message);
    if (message.type === "rendered") {
      seen.rendered = message;
      if (reveal) panel.webview.postMessage({ type: "reveal", id: reveal });
      reveal = null;
    }
  });
  panel.onDidDispose(() => { panel = null; seen.rendered = null; });
  return panel;
}

// The cost report: Report Builder's page, shown as it is, in the same frame as the decisions report.
function costHtml() {
  const file = path.join(home(), "report", "report.html");
  if (fs.existsSync(file)) return fs.readFileSync(file, "utf8");
  const why = !reportBuilder() ? "DIF couldn't find Report Builder. Set <code>dif.reportBuilder</code> to its <code>report.py</code>."
    : !costReady() ? "Report Builder isn't set up on this machine yet: it has no <code>report/config.json</code> in the DIF folder."
    : "No cost report yet. Press Update in the DIF panel.";
  return `<!doctype html><body style='font-family:sans-serif;padding:24px;color:#1f2430'>${why}</body>`;
}

function openCostReport() {
  if (costPanel) {
    costPanel.reveal();
    return costPanel;
  }
  costPanel = vscode.window.createWebviewPanel(COST_PANEL, "DIF cost report", vscode.ViewColumn.Beside, { enableScripts: true, retainContextWhenHidden: true, localResourceRoots: [] });
  costPanel.iconPath = vscode.Uri.file(path.join(extensionPath, "media", "icon.png"));
  costPanel.webview.html = reportPanel(crypto.randomBytes(16).toString("hex"), { title: "Cost report" });
  costPanel.webview.onDidReceiveMessage(async (message) => {
    if (message.type === "ready") costPanel.webview.postMessage({ type: "report", html: costHtml() });
    if (message.type === "rendered") seen.cost = message;
    if (message.type === "pdf") vscode.commands.executeCommand("dif.exportCostPdf");
    if (message.type === "ask") {
      const talk = costTalk(message.where);
      await showTalk(talk);
      // The chat shows the question; the agent also gets the figures that part of the page shows. Each button carries its own,
      // so a second button in the same chat brings its part of the page with it.
      send(talk, message.question, lens.costPrompt(message.question, message.where, message.figures));
    }
  });
  costPanel.onDidDispose(() => { costPanel = null; seen.cost = null; });
  return costPanel;
}

function watch(context) {
  const folder = home();
  if (!fs.existsSync(folder)) return;
  let timer = null;
  const watcher = fs.watch(folder, (_, name) => {
    if (!["report.html", "blocks.json", "decisions.json", "prices.json"].includes(name)) return;
    clearTimeout(timer);
    timer = setTimeout(() => {
      loadBlocks();
      if (panel) panel.webview.postMessage({ type: "report", html: reportHtml() });
    }, 250);
  });
  context.subscriptions.push({ dispose: () => watcher.close() });
  // Report Builder writes its page into report/, which the watcher above doesn't see. A missing folder is watched once it exists.
  const costFolder = path.join(folder, "report");
  if (!fs.existsSync(costFolder)) return;
  let costTimer = null;
  const costWatcher = fs.watch(costFolder, (_, name) => {
    if (name !== "report.html") return;
    clearTimeout(costTimer);
    costTimer = setTimeout(() => { if (costPanel) costPanel.webview.postMessage({ type: "report", html: costHtml() }); }, 250);
  });
  context.subscriptions.push({ dispose: () => costWatcher.close() });
}

function withProgress(message, work) {
  return vscode.window.withProgress({ location: vscode.ProgressLocation.Notification, title: message }, work);
}

function blockAtCursor() {
  const editor = vscode.window.activeTextEditor;
  const found = editor && lens.findBlocks(editor.document.getText()).filter((b) => b.line <= editor.selection.active.line).pop();
  return found ? lens.blockKey(editor.document.uri.fsPath, found.type, found.name) : null;
}

function loadCostSettings() {
  try {
    costSettings = JSON.parse(fs.readFileSync(path.join(extensionPath, "dif_devtools", "assets", "cost_settings.json"), "utf8"));
  } catch (error) {
    vscode.window.showWarningMessage(`DIF couldn't read its cost settings: ${error.message}`);
  }
}

function activate(context) {
  extensionPath = context.extensionPath;
  loadCostSettings();
  statusItem = vscode.window.createStatusBarItem(vscode.StatusBarAlignment.Right, 80);
  statusItem.command = "dif.openReport";
  statusItem.color = CORAL;
  statusItem.show();
  const mark = (color, background) => ({
    isWholeLine: true, backgroundColor: background, overviewRulerColor: color, overviewRulerLane: vscode.OverviewRulerLane.Right,
    gutterIconPath: path.join(extensionPath, "media", "gutter.png"), gutterIconSize: "contain", after: { margin: "0 0 0 2.5em", color, fontWeight: "600" },
  });
  billedMark = vscode.window.createTextEditorDecorationType(mark(CORAL, "rgba(224,122,95,0.09)"));
  newMark = vscode.window.createTextEditorDecorationType(mark(GREY, "rgba(140,142,151,0.07)"));
  run(["init"]).then(() => run(["check"])).then(() => run(["report", "--stale"])).catch(() => {}).finally(() => { loadBlocks(); watch(context); });
  const tf = { pattern: "**/*.tf" };
  const register = (name, fn) => vscode.commands.registerCommand(name, fn);
  let typing = null;
  context.subscriptions.push(
    statusItem, billedMark, newMark,
    vscode.window.registerWebviewViewProvider(SIDE_VIEW, sideView, { webviewOptions: { retainContextWhenHidden: true } }),
    vscode.window.onDidChangeVisibleTextEditors((editors) => editors.forEach(decorate)),
    vscode.workspace.onDidChangeTextDocument((event) => {
      clearTimeout(typing);
      typing = setTimeout(() => vscode.window.visibleTextEditors.filter((e) => e.document === event.document).forEach(decorate), 200);
    }),
    vscode.languages.registerCodeLensProvider(tf, codeLenses),
    vscode.languages.registerHoverProvider(tf, hovers),
    register("dif.openReport", openReport),
    register("dif.whyAt", whyAt),
    register("dif.recordAt", recordAt),
    register("dif.openDecision", openDecision),
    // One Update: the decisions side first, then the cost report when Report Builder is set up here. Each reads the bills it pulls.
    register("dif.update", () => withProgress("DIF: pulling the bills and rebuilding", async (progress) => {
      try {
        progress.report({ message: "decisions" });
        await run(["update"]);
        if (costReady()) {
          progress.report({ message: "cost report" });
          await runBuilder(["update"]);
        }
        vscode.window.showInformationMessage("DIF is up to date.");
      } catch (error) {
        vscode.window.showErrorMessage(`DIF update failed: ${error.message}`);
      }
    })),
    register("dif.openCostReport", openCostReport),
    register("dif.exportCostPdf", () => withProgress("DIF: writing the cost report's PDF", async () => {
      try {
        const out = await runBuilder(["pdf"]);
        const pdf = out.trim().split("\n").pop().replace("wrote ", "");
        const choice = await vscode.window.showInformationMessage(`Saved ${pdf}`, "Open");
        if (choice) await vscode.env.openExternal(vscode.Uri.file(pdf));
      } catch (error) {
        vscode.window.showErrorMessage(`DIF: ${error.message}`);
      }
    })),
    register("dif.openCostInBrowser", () => vscode.env.openExternal(vscode.Uri.file(path.join(home(), "report", "report.html")))),
    register("dif.askCost", async () => {
      await showTalk(costTalk());
      if (side) side.webview.postMessage({ type: "focus" });
    }),
    register("dif.exportPdf", () => withProgress("DIF: writing the PDF", async () => {
      try {
        const out = await run(["report", "--pdf"]);
        const pdf = out.trim().split("\n").pop().replace("wrote ", "");
        const choice = await vscode.window.showInformationMessage(`Saved ${pdf}`, "Open");
        if (choice) await vscode.env.openExternal(vscode.Uri.file(pdf));
      } catch (error) {
        vscode.window.showErrorMessage(`DIF: ${error.message}`);
      }
    })),
    register("dif.openInBrowser", () => vscode.env.openExternal(vscode.Uri.file(path.join(home(), "report.html")))),
    register("dif.ask", async () => {
      await showTalk(reportTalk());
      if (side) side.webview.postMessage({ type: "focus" });
    }),
    register("dif.recordDecision", () => {
      const key = blockAtCursor();
      if (key) recordAt(key);
      else vscode.window.showWarningMessage("Put the cursor in a Terraform resource block.");
    }),
  );
  return {
    talks, seen,
    toSide: (message) => side && side.webview.postMessage({ type: "test", ...message }),
    press: (which) => panel && panel.webview.postMessage({ type: "press", act: which }),
    statusText: () => statusItem && statusItem.text,
  };
}

function deactivate() {}

module.exports = { activate, deactivate };
