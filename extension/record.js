// Drafting a decision: when to offer one, what a model's draft may hold, and the change a person sees before OK.
// Kept apart from the editor so it can be tested on its own.
const lens = require("./lens");
const { escapeHtml } = require("./markdown");

const KINDS = ["saved", "avoided", "accepted"];
const SHARE_TO_OFFER = 1; // percent of the bill
const REVIEW_DAYS = 90;
const REMOVED = "[figure removed]";
const THE_BLOCK = "(the block)"; // in the settings table: this block bills just for existing
const FENCE = /```dif-decision[^\n]*\n([\s\S]*?)(```|$)/;
const FIGURE = /[$€£]\s?\d[\d,]*(?:\.\d+)?|\d[\d,]*(?:\.\d+)?\s?(?:%|percent\b|dollars?\b|usd\b)/gi;
const ASKS_TO_RECORD = /\b(record|log)\s+(this|that|it|the decision|a decision|my decision|our decision)\b/i;
const ATTRIBUTE = /^\s*([A-Za-z0-9_-]+)\s*=\s*(.*?)\s*$/;

function wantsRecord(text) {
  return ASKS_TO_RECORD.test(text);
}

// The model's words, with the draft taken out. A draft holds words only: code drops anything else, so it can't carry a number.
function parseDraft(text) {
  const found = FENCE.exec(text);
  if (!found) return { clean: text.trim(), draft: null };
  const clean = text.replace(FENCE, "").trim();
  try {
    const value = JSON.parse(found[1]);
    const draft = {};
    if (KINDS.includes(value.kind)) draft.kind = value.kind;
    for (const name of ["what", "why"]) if (typeof value[name] === "string" && value[name].trim()) draft[name] = value[name].trim();
    return { clean, draft };
  } catch {
    return { clean, draft: null };
  }
}

// The numbers code already gave for this block, so a draft can quote its own bill.
function blockFigures(block) {
  const lines = (block && block.lines) || [];
  const values = [block && block.effective_30d, block && block.prior_30d, block && block.monthly_30d, block && block.bill_share_pct,
    ...lines.flatMap((l) => [l.effective_cost, l.effective_prior, l.rate])];
  return values.filter((v) => typeof v === "number" && Number.isFinite(v));
}

function fromTheBill(figure, values) {
  const digits = figure.replace(/[^\d.]/g, "");
  const places = (digits.split(".")[1] || "").length;
  return values.some((v) => Math.abs(v).toFixed(places) === Number(digits).toFixed(places));
}

// A figure in a draft stays only if the person said it or it's this block's bill, as rounded where it's quoted.
function scrub(text, theirWords, values = []) {
  return text.replace(FIGURE, (figure) => (theirWords.includes(figure) || fromTheBill(figure, values) ? figure : REMOVED));
}

function reviewDefault(today = new Date()) {
  const day = new Date(today.getFullYear(), today.getMonth(), today.getDate() + REVIEW_DAYS);
  return `${day.getFullYear()}-${String(day.getMonth() + 1).padStart(2, "0")}-${String(day.getDate()).padStart(2, "0")}`;
}

function shouldOffer(block, edits) {
  return Boolean(edits && edits.length) || Boolean(block && block.bill_share_pct >= SHARE_TO_OFFER);
}

// The card's words. Every number on it comes from code (devtools.py fork), so there's nothing here for a person to type one into.
function seed(block, existing, today = new Date()) {
  return {
    kind: existing ? existing.kind : "",
    what: existing ? existing.what : `Change ${block.type}.${block.name}`,
    why: existing ? existing.why : "",
    review: (existing && existing.review) || reviewDefault(today),
  };
}

// Everything still missing, in the card's order. `canAvoid` is false when DIF couldn't price another option for this block.
function missing(fields, canAvoid = true) {
  const out = [];
  if (!KINDS.includes(fields.kind) || (fields.kind === "avoided" && !canAvoid)) out.push("kind");
  if (!fields.what.trim()) out.push("what");
  if (!fields.why.trim()) out.push("why");
  if (!/^\d{4}-\d{2}-\d{2}$/.test(fields.review)) out.push("review date");
  return out;
}

// What's stopping Record, and which field it's in, so the card can point at it.
function problem(fields, canAvoid = true) {
  if (!KINDS.includes(fields.kind)) return { field: "kind", text: "Pick Saved, Avoided or Accepted." };
  if (fields.kind === "avoided" && !canAvoid) return { field: "kind", text: "dif can't price another option for this block yet, so it can't be Avoided." };
  if (!fields.what.trim()) return { field: "what", text: "Say what was decided." };
  for (const name of ["what", "why"]) {
    if (fields[name].includes(REMOVED)) return { field: name, text: `Replace ${REMOVED}. Figures come from you or the bill.` };
  }
  if (!fields.why.trim()) return { field: "why", text: "Add the reason, or ask dif to work it out. It's the part the bill can't show." };
  if (!/^\d{4}-\d{2}-\d{2}$/.test(fields.review)) return { field: "review", text: "Pick a review date." };
  return null;
}

const KIND_NAMES = { saved: "Saved", avoided: "Avoided", accepted: "Accepted" };

// The line under each reply while the card is open. Written by code from the card itself, never by the model.
function inCard(fields, canAvoid = true) {
  const kind = KIND_NAMES[fields.kind] || "No kind yet";
  const what = fields.what.trim() || "nothing yet";
  const gaps = missing(fields, canAvoid);
  return { text: `In the card: ${kind} · ${what}.`, missing: gaps.length ? `Missing: ${gaps.join(", ")}` : "Ready to record." };
}

// The first edited setting that replaced a value, as code found it. It names the option not taken.
function replaced(edits) {
  return (edits || []).find((e) => e.was && e.now && e.setting !== "a new block") || null;
}

// Text fields go as --name=value so a value starting with a dash can't read as a flag. No figure goes through: code works them out.
function decideArgs(block, fields, extra = {}) {
  const args = ["decide", `--file=${block.file}`, `--block=${block.address || `${block.type}.${block.name}`}`, `--kind=${fields.kind}`, `--what=${fields.what}`, `--why=${fields.why}`];
  if (fields.review) args.push(`--review=${fields.review}`);
  if (block.service) args.push(`--service=${block.service}`);
  if (block.team) args.push(`--team=${block.team}`);
  return args.concat(extraArgs(extra));
}

function extraArgs({ edit = null, whyBy = "", reconfirm = false } = {}) {
  const args = [];
  if (edit) args.push(`--edit=${edit.setting}`, `--was=${edit.was}`, `--now=${edit.now}`);
  if (whyBy) args.push(`--why-by=${whyBy}`);
  if (reconfirm) args.push("--reconfirm");
  return args;
}

function forkArgs(block, edit) {
  return ["fork", `--file=${block.file}`, `--block=${block.address || `${block.type}.${block.name}`}`, ...extraArgs({ edit })];
}

// Line by line, longest common run first. A record is a few dozen lines at most.
function diffLines(before, after) {
  const a = before ? before.replace(/\n$/, "").split("\n") : [];
  const b = after.replace(/\n$/, "").split("\n");
  const lcs = Array.from({ length: a.length + 1 }, () => new Array(b.length + 1).fill(0));
  for (let i = a.length - 1; i >= 0; i -= 1) {
    for (let j = b.length - 1; j >= 0; j -= 1) {
      lcs[i][j] = a[i] === b[j] ? lcs[i + 1][j + 1] + 1 : Math.max(lcs[i + 1][j], lcs[i][j + 1]);
    }
  }
  const out = [];
  let i = 0;
  let j = 0;
  while (i < a.length || j < b.length) {
    if (i < a.length && j < b.length && a[i] === b[j]) {
      out.push({ op: " ", text: a[i] });
      i += 1;
      j += 1;
    } else if (j < b.length && (i === a.length || lcs[i][j + 1] >= lcs[i + 1][j])) {
      out.push({ op: "+", text: b[j] });
      j += 1;
    } else {
      out.push({ op: "-", text: a[i] });
      i += 1;
    }
  }
  return out;
}

function diffHtml(before, after) {
  const css = { " ": "same", "+": "add", "-": "del" };
  return diffLines(before, after).map((l) => `<div class="${css[l.op]}">${l.op} ${escapeHtml(l.text) || " "}</div>`).join("");
}

// Each resource's settings, whatever they're nested in. Repeats keep every value, so adding a nested block reads as a change.
function settingsByBlock(text) {
  const out = new Map();
  const lines = text.split("\n");
  for (const found of lens.findBlocks(text)) {
    const settings = {};
    let depth = 0;
    for (let i = found.line; i < lines.length; i += 1) {
      const line = lines[i].replace(/("(?:[^"\\]|\\.)*")|(#|\/\/).*$/g, "$1");
      const match = i > found.line ? ATTRIBUTE.exec(line) : null;
      if (match) (settings[match[1]] = settings[match[1]] || []).push(match[2]);
      const bare = line.replace(/"(?:[^"\\]|\\.)*"/g, "");
      depth += (bare.match(/[{[(]/g) || []).length - (bare.match(/[}\])]/g) || []).length;
      if (depth <= 0 && i > found.line) break;
    }
    out.set(`${found.type}::${found.name}`, settings);
  }
  return out;
}

// Which cost settings differ from the last commit, per block. A block that's new to the file shows all of its cost settings.
function settingEdits(before, now, table) {
  const was = settingsByBlock(before);
  const out = new Map();
  for (const [id, settings] of settingsByBlock(now)) {
    const type = id.split("::")[0];
    const rules = { ...(table.any || {}), ...((table.resources || {})[type] || {}) };
    const old = was.get(id) || {};
    const edits = [];
    for (const [setting, term] of Object.entries(rules)) {
      if (setting === THE_BLOCK) {
        if (!was.has(id)) edits.push({ setting: "a new block", term, was: null, now: "added" });
        continue;
      }
      const a = (old[setting] || []).join(", ");
      const b = (settings[setting] || []).join(", ");
      if (a !== b) edits.push({ setting, term, was: a || null, now: b || null });
    }
    if (edits.length) out.set(id, edits);
  }
  return out;
}

module.exports = { KINDS, REMOVED, blockFigures, decideArgs, diffHtml, diffLines, forkArgs, inCard, missing, parseDraft, problem, replaced, reviewDefault, scrub, seed, settingEdits, shouldOffer, wantsRecord };
