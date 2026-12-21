// Talks to the coding agent the person already has. No keys and no service of ours: DIF runs their CLI in print mode
// and streams the reply. Kept apart from the editor so it can be tested on its own.
const childProcess = require("child_process");
const fs = require("fs");
const path = require("path");

const READ_ONLY = ["Read", "Grep", "Glob"];
const BILL_FILES = /[\\/](facts[\\/]|facts\.json|blocks\.json|ownership\.json)/;

const BLOCK_RULES = [
  "You are dif, inside the person's editor, answering about one Terraform block they pressed a button on.",
  "Answer in under 120 words unless asked for more. Plain words, no preamble.",
  "Code computed every number. Quote them as they are and never compute your own: no percentages, shares, differences or sums.",
  "The bill shows what moved, not why, so label any cause as a guess.",
  "If the facts don't hold something, say so. You can read files but can't change anything.",
  "Never offer to record a decision. Ask at most one question in a reply.",
  "Only when told to draft one, say one short sentence, then always give a fenced block tagged dif-decision holding JSON with only",
  "kind (saved, avoided or accepted), what and why. What is the decision itself in a few words, such as Keep the hosted zone or Move to gp3, never a description of the block.",
  "Why is the person's reason: their own words, what's on record, or an explanation they asked you to work out in this chat. Leave it empty if there's none, and never make one up.",
  "No amounts or percentages: the person fills those in. dif shows them the draft and code writes the file once they confirm.",
].join(" ");

const REPORT_RULES = [
  "You are dif, inside the person's editor, in the panel beside Decision Tracking, their record of cost decisions.",
  "The report shows what was decided on each Terraform block, what each decision changed on the bill, and what moved with no decision.",
  "decisions.json holds it all, blocks.json each block's bill, and facts/ the bill itself. You can read files but can't change anything.",
  "Answer in under 120 words unless asked for more. Plain words, no preamble.",
  "Code computed every number. Quote them as they are and never compute your own: no percentages, shares, differences or sums.",
  "If the facts don't hold something, say so and stop. Never invent a number, a reason, a tag, a team or a cloud.",
].join(" ");

// The question goes to the agent on stdin and the rules in a file, never on the command line. So no one's words become part
// of a command, and Windows' limits don't bite: a command line holds 32,767 characters, 8,191 through a .cmd launcher, and
// cmd.exe reads & | % in one as its own.
function agentArgs({ session, model, tools, allowed, addDirs, systemFile }) {
  const args = ["-p", "--output-format", "stream-json", "--verbose", "--include-partial-messages", "--strict-mcp-config", "--setting-sources", "project",
    "--max-turns", "12", "--tools", tools.join(",")];
  if (model) args.push("--model", model);
  if (allowed && allowed.length) args.push("--allowedTools", ...allowed);
  if (systemFile) args.push("--append-system-prompt-file", systemFile);
  for (const dir of addDirs || []) args.push("--add-dir", dir);
  if (session) args.push("--resume", session);
  return args;
}

// What the agent is doing, in plain words, from the tool it just called.
function statusFor(tool, input) {
  const path = String((input && (input.file_path || input.path)) || "");
  let place = "";
  if (path.endsWith(".tf")) place = " the Terraform";
  else if (path.includes("decisions")) place = " your decisions";
  else if (path.includes("report.spec")) place = " the report settings";
  else if (BILL_FILES.test(path)) place = " the bill";
  else if (path) place = " the code";
  if (tool === "Read") return `Reading${place}`;
  if (tool === "Grep" || tool === "Glob") return `Searching${place}`;
  if (tool === "Edit") return "Changing the report";
  if (tool === "Bash") return "Redrawing the report";
  return "Working";
}

// Claude Code's own words for this ask for /login, which can't run in dif's panel.
const SIGNED_OUT = "Claude Code isn't signed in. Sign in from Claude Code's own panel, or run `claude auth login` in a terminal, then ask again.";

// One line of the agent's stream: any text to show, what it's doing, its session id, and whether it finished.
function parseLine(line) {
  let event;
  try {
    event = JSON.parse(line);
  } catch {
    return {};
  }
  const out = {};
  if (event.session_id) out.session = event.session_id;
  if (event.type === "stream_event") {
    const inner = event.event || {};
    const delta = inner.delta || {};
    const block = inner.content_block || {};
    if (delta.type === "text_delta") out.text = delta.text;
    if (inner.type === "message_start") out.turn = true;
    if (block.type === "thinking") out.status = "Thinking";
    if (block.type === "tool_use") out.status = statusFor(block.name);
  }
  if (event.type === "assistant") {
    if (event.error === "authentication_failed") out.error = SIGNED_OUT;
    const tool = ((event.message && event.message.content) || []).find((b) => b.type === "tool_use");
    if (tool) out.status = statusFor(tool.name, tool.input);
  }
  if (event.type === "result") {
    out.done = true;
    if (event.is_error) out.error = String(event.result || event.subtype || "The agent stopped.");
  }
  return out;
}

// A turn can narrate before it reads a file, so only the last turn's words are the answer.
function collector() {
  let current = "";
  return {
    add(parsed) {
      if (parsed.turn && current) current = "";
      if (parsed.text) current += parsed.text;
      return current;
    },
    text: () => current,
  };
}

// A Windows launcher (claude.cmd, from an npm install) runs through cmd.exe, which Node refuses to skip since April 2024.
// Every part is quoted, and none is a person's words: the question went to stdin.
function quoteForCmd(arg) {
  const text = String(arg);
  if (/["%\r\n]/.test(text)) throw new Error(`Can't pass ${JSON.stringify(text.slice(0, 60))} to a Windows launcher safely.`);
  return `"${text.endsWith("\\") ? text + "\\" : text}"`;
}

function spawnAgent(agent, args, options, platform = process.platform) {
  if (platform === "win32" && /\.(cmd|bat)$/i.test(agent)) {
    return childProcess.spawn([agent, ...args].map(quoteForCmd).join(" "), [], { ...options, shell: true, windowsHide: true });
  }
  return childProcess.spawn(agent, args, { ...options, windowsHide: true });
}

function ask({ agent, args, input, cwd, onText, onStatus }) {
  return new Promise((resolve, reject) => {
    let child;
    try {
      child = spawnAgent(agent, args, { cwd, env: process.env, stdio: ["pipe", "pipe", "pipe"] });
    } catch (error) {
      reject(error);
      return;
    }
    child.stdin.on("error", () => {});   // an agent that exits before reading its question
    child.stdin.end(input || "");
    const reply = collector();
    let buffer = "";
    let session = null;
    let failure = null;
    let errors = "";
    child.stdout.on("data", (chunk) => {
      buffer += chunk.toString();
      const lines = buffer.split("\n");
      buffer = lines.pop();
      for (const line of lines) {
        const parsed = parseLine(line);
        if (parsed.session) session = parsed.session;
        if (parsed.error && !failure) failure = parsed.error;   // the first reason: the result that follows only repeats it
        if (parsed.text || parsed.turn) onText(reply.add(parsed));
        if (parsed.status) onStatus(parsed.status);
        else if (parsed.text) onStatus("Writing the answer");
      }
    });
    child.stderr.on("data", (chunk) => { errors += chunk.toString(); });
    child.on("error", reject);
    child.on("close", (code) => {
      if (failure || (code && !reply.text())) reject(new Error(failure || errors.trim().split("\n").pop() || `The agent exited with ${code}.`));
      else resolve({ session, text: reply.text() });
    });
  });
}

// Where a command lives, as the person's own terminal would find it. On Windows that's `where`, and an .exe beats a .cmd
// launcher; elsewhere a login shell, so a PATH set in a profile (nvm, Homebrew) counts.
function shellPath(name, platform = process.platform) {
  if (platform === "win32") {
    const out = childProcess.spawnSync("where.exe", [name], { encoding: "utf8", timeout: 5000, windowsHide: true });
    const found = (out.stdout || "").split(/\r?\n/).map((line) => line.trim()).filter((line) => line && fs.existsSync(line));
    return found.find((file) => /\.exe$/i.test(file)) || found.find((file) => /\.(cmd|bat)$/i.test(file)) || null;
  }
  const shell = process.env.SHELL || "/bin/sh";
  const out = childProcess.spawnSync(shell, ["-lc", `command -v ${name}`], { encoding: "utf8", timeout: 5000 });
  const found = (out.stdout || "").trim().split("\n").pop();
  return found && path.isAbsolute(found) && fs.existsSync(found) ? found : null;
}

const COST_RULES = [
  "You are dif, inside the person's editor, in the panel beside Your Cloud Spend, drawn by dif Report Builder from their bills.",
  "The report shows spend by cloud, service, product, team and month, from the bill. A question from a button in the report comes with the",
  "numbers that part of the page shows, worked out by the report's code: answer from those first, and quote them as they are.",
  "For more, facts/ holds the bill's facts over 30-day windows: start with facts/brief.md, then read only the section file it names. Those",
  "windows aren't the report's periods, so never set a facts/ figure against a page figure as if they were the same period.",
  "report/rules.json says how spend is labelled and report/report.spec.json what the report shows.",
  "You can read files but can't change anything.",
  "Answer in under 120 words unless asked for more. Plain words, no preamble.",
  "Code computed every number. Quote them as they are and never compute your own: no percentages, shares, differences or sums.",
  "The bill shows what moved, not why, so label any cause as a guess.",
  "If the facts don't hold something, say so and stop. Never invent a number, a reason, a tag, a team or a cloud.",
].join(" ");

module.exports = { BLOCK_RULES, COST_RULES, READ_ONLY, REPORT_RULES, SIGNED_OUT, agentArgs, ask, collector, parseLine, quoteForCmd, shellPath, spawnAgent, statusFor };
