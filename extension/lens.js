// What a block says. Kept apart from the editor so it can be tested on its own.

const RESOURCE = /^[ \t]*resource\s+"([^"]+)"\s+"([^"]+)"/;

function money(value) {
  const size = Math.abs(value || 0);
  const sign = value < 0 ? "-" : "";
  if (size >= 1000) return `${sign}$${Math.round(size).toLocaleString("en-US")}`;
  if (size >= 0.01 || size === 0) return `${sign}$${size.toFixed(2)}`;
  return `${sign}$${size.toFixed(4)}`;
}

function signed(value) {
  return (value > 0 ? "+" : "") + money(value);
}

function blockKey(file, type, name) {
  return `${file}::${type}::${name}`;
}

function findBlocks(text) {
  const found = [];
  text.split("\n").forEach((line, index) => {
    const match = RESOURCE.exec(line);
    if (match) found.push({ line: index, type: match[1], name: match[2] });
  });
  return found;
}

function moneyOrNone(value) {
  return value === null || value === undefined ? "n/a" : money(value);
}

const KIND_NAMES = { saved: "Saved", avoided: "Avoided", accepted: "Accepted" };

// A decision in a few words, for the end of a block's line.
function decisionLabel(record) {
  return `${KIND_NAMES[record.kind] || "Decision"}: ${record.status}`;
}

// A record whose block can't be reached: its row opens the file instead.
function isLost(record) {
  return record.status === "Block not found" || record.status === "Can't read this record" || record.status.endsWith("not counted");
}

function decisionHover(record) {
  const actual = record.actual_monthly === null || record.actual_monthly === undefined ? "not read yet" : `${money(record.actual_monthly)} a month`;
  const facts = [`Expected ${moneyOrNone(record.expected_monthly)} a month`, `on the bill ${actual}`];
  if (record.review) facts.push(`review ${record.review}`);
  const why = record.why ? `\n\n${record.why}` : "";
  return `**${decisionLabel(record)}.** ${record.what || ""}${why}\n\n${facts.join(" · ")}`;
}

function title(block) {
  if (!block) return "DIF: new block, not on the bill yet";
  if (block.status === "no_charge") return null;
  if (block.status === "no_bill_line") return "DIF: no bill line in the last 30 days";
  const monthly = block.effective_30d;
  const parts = [`${money(monthly)} billed, last 30 days`];
  const count = (block.lines || []).filter((line) => line.days_billed > 0).length;
  if (count) parts.push(`${count} ${count === 1 ? "line" : "lines"}`);
  const change = monthly - (block.prior_30d || 0);
  if (Math.abs(change) >= 0.01) parts.push(`${signed(change)} on the 30 before`);
  if (block.instances > 1) parts.push(`${block.instances} instances`);
  if (block.team) parts.push(block.team);
  return `DIF: ${parts.join(" · ")}`;
}

// The label at the end of the line, in brand colour, so a block's cost can't be missed.
function marker(block, record) {
  const tail = record ? ` · ${decisionLabel(record)}` : "";
  if (!block) return { kind: "new", text: `dif_ new, not on the bill yet${tail}` };
  if (block.status === "no_charge") return record ? { kind: "quiet", text: `dif_ ${decisionLabel(record)}` } : null;
  if (block.status === "no_bill_line") return { kind: "quiet", text: `dif_ no bill line${tail}` };
  return { kind: "billed", text: `dif_ ${money(block.effective_30d)} / 30 days${tail}` };
}

function quantity(value) {
  if (value >= 1000) return Math.round(value).toLocaleString("en-US");
  return String(Number(value.toFixed(3)));
}

// Per-unit rates can be tiny, and $4e-7 isn't something a person reads.
function rateText(rate) {
  if (rate === null || rate === undefined) return "n/a";
  const short = rate.toPrecision(3);
  return `$${short.includes("e") ? rate.toFixed(8).replace(/0+$/, "") : Number(short)}`;
}

function howLong(line) {
  return line.monthly ? "monthly" : `${line.days_billed} of 30`;
}

// The block's cost as the equation: what exists, how much, what rate, how long.
function terms(block) {
  const rows = (block.lines || []).map((line) => {
    const unit = line.unit || "units";
    return `| ${line.usage_type || "n/a"} | ${quantity(line.quantity)} ${unit} | ${rateText(line.rate)} | ${howLong(line)} | ${money(line.effective_cost)} | ${money(line.effective_prior)} |`;
  });
  const out = [
    `**${money(block.effective_30d)} over the last 30 days**, was ${money(block.prior_30d)} the 30 before.`,
    "",
    "| What exists | How much | Rate | How long | Cost | 30 before |",
    "|---|---:|---:|---:|---:|---:|",
    ...rows,
  ];
  const owner = block.team ? `Team: ${block.team}${block.team_source ? ` (from ${block.team_source})` : ""}.` : "No team on record.";
  out.push("", owner, "", "_From your bill, computed by code._");
  return out.join("\n");
}

// The same terms for a narrow panel, where a table would push the cost out of sight.
function termsAsLines(block) {
  const lines = (block.lines || []).map((line) => {
    const amount = `${quantity(line.quantity)} ${line.unit || "units"} × ${rateText(line.rate)} × ${howLong(line)}`;
    return `**${line.usage_type || "n/a"}:** ${money(line.effective_cost)}, was ${money(line.effective_prior)}\n${amount}`;
  });
  const owner = block.team ? `Team: ${block.team}${block.team_source ? ` (from ${block.team_source})` : ""}.` : "No team on record.";
  return [`**${money(block.effective_30d)} over the last 30 days**, was ${money(block.prior_30d)} the 30 before.`, ...lines, owner, "_From your bill, computed by code._"].join("\n\n");
}

// One button, reusable anywhere. A target always says which button, on what, and in which project.
function blockTarget(block, button = "Why?") {
  const where = block.file ? `${block.file}${block.line ? `:${block.line}` : ""}` : "";
  return { button, resource: block.address || `${block.type}.${block.name}`, project: block.stack || block.project || "this project", where };
}

// A row on the decisions report for blocks that stopped billing together: the stack, and how many blocks.
function eventTarget(target) {
  return { button: "Why?", resource: `${target.addresses.length} blocks that stopped billing`, project: target.stack, where: "Decision Tracking" };
}

function targetLabel(target) {
  return `${target.button} · ${target.resource} · ${target.project}`;
}

function pressed(target) {
  const where = target.where ? ` (${target.where})` : "";
  return `I pressed the ${target.button} button on ${target.resource} in ${target.project}${where}.`;
}

function onRecord(record) {
  if (!record) return [];
  return [`On record: ${decisionLabel(record)}. ${record.what} Why: ${record.why} Expected ${moneyOrNone(record.expected_monthly)} a month, review date ${record.review || "not set"}.`];
}

function context(block, home, record) {
  const billedFor = (l) => (l.monthly ? "billed once a month" : `${l.days_billed} days`);
  const lines = (block.lines || []).slice(0, 8).map((l) => `- ${l.usage_type}: ${money(l.effective_cost)}, ${quantity(l.quantity)} ${l.unit || "units"}, ${billedFor(l)}, was ${money(l.effective_prior)} the 30 before`);
  const cost = block.status === "billed"
    ? [`DIF says it cost ${money(block.effective_30d)} over the last 30 days, against ${money(block.prior_30d)} the 30 before.`]
    : ["It has no bill line yet."];
  return [
    ...cost,
    ...(lines.length ? ["Its bill lines:", ...lines] : []),
    ...onRecord(record),
    "",
    `Start with ${home}/facts/brief.md. ${home}/blocks.json holds cost per block and ${home}/decisions.json holds recorded decisions. Search large files; don't read them whole.`,
  ].join("\n");
}

const WHY = "Say why this costs what it costs: what drives it, from the bill lines and the Terraform. If it moved, say what moved. Quote a recorded decision if there is one. Keep what the bill proves apart from what you're inferring.";

const DRAFT = "Draft the decision now, as your rules say. Give the block even if parts are empty, and ask for what's missing in your one sentence. Keep what's already on record unless they changed it.";

function whyPrompt(block, home, record) {
  return `${pressed(blockTarget(block))}\n${context(block, home, record)}\n\n${WHY}`;
}

function editsSaid(edits) {
  if (!edits || !edits.length) return [];
  return ["Cost settings edited since the last commit:", ...edits.map((e) => `- ${e.setting} (${e.term}): ${e.was || "not set"} to ${e.now || "not set"}`)];
}

function recordPrompt(block, home, record, edits) {
  return [pressed(blockTarget(block, "Decide")), context(block, home, record), ...editsSaid(edits), "", DRAFT].join("\n");
}

function whyEventPrompt(target) {
  const list = target.addresses.map((a) => `- ${a}`).join("\n");
  return `${pressed(eventTarget(target))}\nThese blocks in ${target.stack} all stopped billing on ${target.last_day}, and nothing is on record for them:\n${list}\n`
    + "blocks.json holds each block's bill, and facts/resources.json its resources and days. Say what the bill shows about when and how they stopped. "
    + "Whether someone took them down on purpose is a guess: say so.";
}

function firstMessage(block, home, question, record) {
  return `I'm asking about ${blockTarget(block).resource} in ${blockTarget(block).project}.\n${context(block, home, record)}\n\n${question}`;
}

function draftRequest(question) {
  return `${question}\n\n${DRAFT}`;
}

// The opening of a chat: what's already known, with no model spent.
function seed(block) {
  const target = blockTarget(block);
  const head = `**${target.resource}** in **${target.project}**`;
  if (block.status === "billed") return `${head}\n\n${termsAsLines(block)}`;
  if (block.status === "no_charge") return `${head}\n\nThis block doesn't bill by itself. It configures something that does.`;
  return `${head}\n\nThis block isn't on the bill yet.`;
}

function editsHover(edits) {
  return `**Cost settings edited:** ${edits.map((e) => `\`${e.setting}\` (${e.term})`).join(", ")}`;
}

function hoverActions(key, { offer = false, record = null } = {}) {
  const args = encodeURIComponent(JSON.stringify([key]));
  const actions = [`[**Why?**](command:dif.whyAt?${args})`];
  if (offer) actions.push(`[Decide](command:dif.recordAt?${args})`);
  if (record) actions.push(`[Open record](command:dif.openDecision?${encodeURIComponent(JSON.stringify([record.path]))})`);
  return `\n\n${actions.join(" · ")}`;
}

// What the panel's chat box does with a slash word. Code handles these; they never reach the model.
const SLASH = { "/report": "cost", "/cost": "cost", "/decisions": "decisions", "/update": "update", "/connect": "connect", "/check": "check" };

function slashCommand(text) {
  return SLASH[String(text || "").trim().toLowerCase()] || null;
}

// The prompt for a question asked from the cost report: the question, where on the page, and the numbers that part of the page
// shows, worked out by the report's code. The model quotes them; it never computes one. Every piece is cleaned to one short line.
function oneLine(value, most) {
  return String(value == null ? "" : value).replace(/[\u0000-\u001f\u007f]+/g, " ").trim().slice(0, most);
}

function costPrompt(question, where, figures) {
  const rows = (Array.isArray(figures) ? figures : []).slice(0, 30)
    .filter((f) => Array.isArray(f) && f.length === 2).map((f) => [oneLine(f[0], 80), oneLine(f[1], 160)]).filter((f) => f[0] && f[1]);
  const lines = [oneLine(question, 300), "", `Asked from Your Cloud Cost Report${where ? `, ${oneLine(where, 120)}` : ""}.`];
  if (rows.length) lines.push("Numbers that part of the page shows, worked out by the report's code. Quote them as they are:", ...rows.map(([k, v]) => `- ${k}: ${v}`));
  else lines.push("The page sent no numbers with this question.");
  return lines.join("\n");
}

module.exports = {
  blockKey, costPrompt, blockTarget, decisionHover, decisionLabel, draftRequest, editsHover, eventTarget, findBlocks, firstMessage, hoverActions, isLost, marker, money, recordPrompt, seed, signed,
  slashCommand, targetLabel, terms, title, whyEventPrompt, whyPrompt,
};
