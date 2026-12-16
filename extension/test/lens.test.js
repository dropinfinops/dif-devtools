const assert = require("node:assert");
const test = require("node:test");
const lens = require("../lens");

const block = {
  status: "billed", address: "module.core.aws_kms_key.key", file: "/repo/main.tf", line: 60, effective_30d: 18.4, prior_30d: 16.4,
  instances: 1, team: "platform", team_source: "CODEOWNERS",
  lines: [{ usage_type: "KMS-Keys", unit: "Keys", quantity: 1, rate: 1, days_billed: 30, effective_cost: 18.4, effective_prior: 16.4 }],
};

test("finds every resource block and its line", () => {
  const found = lens.findBlocks('\nresource "aws_s3_bucket" "logs" {\n}\n  resource "aws_kms_key" "k" {\n}\ndata "aws_caller_identity" "me" {}\n');
  assert.deepStrictEqual(found, [{ line: 1, type: "aws_s3_bucket", name: "logs" }, { line: 3, type: "aws_kms_key", name: "k" }]);
});

test("a billed block says what it cost, what changed and who owns it", () => {
  assert.strictEqual(lens.title(block), "dif: $18.40 billed, last 30 days · 1 line · +$2.00 on the 30 before · platform");
});

test("a block DIF doesn't know is new", () => {
  assert.strictEqual(lens.title(undefined), "dif: new block, not on the bill yet");
});

test("configuration blocks stay silent", () => {
  assert.strictEqual(lens.title({ status: "no_charge" }), null);
});

test("a configuration block says it doesn't bill by itself", () => {
  assert.ok(lens.seed({ type: "aws_s3_bucket_lifecycle_configuration", name: "x", status: "no_charge" }).includes("doesn't bill by itself"));
});

test("a billable block with no line says so", () => {
  assert.strictEqual(lens.title({ status: "no_bill_line" }), "dif: no bill line in the last 30 days");
});

test("small amounts stay readable", () => {
  assert.strictEqual(lens.money(0.0043), "$0.0043");
  assert.strictEqual(lens.money(0), "$0.00");
  assert.strictEqual(lens.money(1.035), "$1.04");   // stored as 1.03499...: half up from the decimal, as the report does
  assert.strictEqual(lens.money(0.045 * 23), "$1.04");
  assert.strictEqual(lens.money(1234.5), "$1,235");
  assert.strictEqual(lens.signed(-2), "-$2.00");
});

test("the hover shows the four terms", () => {
  const text = lens.terms(block);
  for (const word of ["What exists", "How much", "Rate", "How long", "KMS-Keys", "from CODEOWNERS"]) assert.ok(text.includes(word), word);
});

test("the button says which button, on what, in which project", () => {
  const target = lens.blockTarget({ ...block, stack: "Landing page" });
  assert.strictEqual(lens.targetLabel(target), "Why? · module.core.aws_kms_key.key · Landing page");
});

test("the agent is told which button, resource and project, and not to pass guesses as fact", () => {
  const text = lens.whyPrompt({ ...block, stack: "Landing page" }, "/home/.dif");
  for (const part of ["Why? button", "module.core.aws_kms_key.key", "Landing page", "/repo/main.tf:60", "/home/.dif/facts/brief.md", "apart from what you're inferring"]) assert.ok(text.includes(part), part);
});

test("the same button works on blocks that stopped billing together, and names each one", () => {
  const target = { stack: "DIF platform", last_day: "2026-10-09", addresses: ["module.core.aws_kms_key.a", "module.core.aws_s3_bucket.b"] };
  const text = lens.whyEventPrompt(target);
  for (const part of ["Why? button on 2 blocks that stopped billing in DIF platform", "Decision Tracking", "2026-10-09", "module.core.aws_s3_bucket.b", "a guess"]) {
    assert.ok(text.includes(part), part);
  }
});

test("each line shows its prior 30 days, and a line that's gone isn't counted as billing", () => {
  const gone = { usage_type: "Old", unit: "GB", quantity: 0, rate: null, days_billed: 0, effective_cost: 0, effective_prior: 3 };
  const moved = { ...block, lines: [...block.lines, gone] };
  assert.ok(lens.terms(moved).includes("| 30 before |") && lens.terms(moved).includes("$16.40 |") && lens.terms(moved).includes("$3.00 |"));
  assert.ok(lens.title(moved).includes("1 line ·"));
});

test("a tiny rate reads as a plain number", () => {
  const dns = { ...block, lines: [{ usage_type: "DNS-Queries", unit: "Queries", quantity: 18804, rate: 4e-7, days_billed: 30, effective_cost: 0.0075, effective_prior: 0.0076 }] };
  assert.ok(lens.terms(dns).includes("$0.0000004 |") && !lens.terms(dns).includes("e-7"));
});

test("a monthly charge reads as monthly, not 1 of 30", () => {
  const zone = { ...block, lines: [{ usage_type: "HostedZone", unit: "HostedZone", quantity: 1, rate: 0.5, days_billed: 1, effective_cost: 0.5, effective_prior: 0.5, monthly: true }] };
  assert.ok(lens.terms(zone).includes("| monthly |") && !lens.terms(zone).includes("1 of 30"));
  assert.ok(lens.whyPrompt(zone, "/h").includes("billed once a month"));
});

test("a chat opens by saying what it's about, before any model runs", () => {
  const text = lens.seed({ ...block, stack: "Landing page" });
  assert.ok(text.startsWith("**module.core.aws_kms_key.key** in **Landing page**"));
  assert.ok(text.includes("**KMS-Keys:** $18.40, was $16.40") && text.includes("1 Keys × $1 × 30 of 30"), "the cost stays in view in a narrow panel");
});

test("a new block still knows its project", () => {
  const text = lens.whyPrompt({ type: "aws_db_instance", name: "db", file: "/a/main.tf", status: "new", project: "payments" }, "/h");
  assert.ok(text.includes("aws_db_instance.db in payments") && text.includes("no bill line yet"));
});

test("hover offers the one button, and stays quiet about recording unless told", () => {
  assert.ok(lens.hoverActions("k").includes("Why?") && lens.hoverActions("k").includes("dif.whyAt"));
  assert.ok(!lens.hoverActions("k").includes("Record"));
  assert.ok(lens.hoverActions("k", { offer: true }).includes("dif.recordAt"));
  assert.ok(lens.hoverActions("k", { record: { path: "/r.md" } }).includes("dif.openDecision"));
});

const decided = { kind: "accepted", status: "Waiting for the bill", what: "Keep the bucket", why: "A future repurpose", expected_monthly: 0.000915, actual_monthly: null, review: "2027-01-31" };

test("a block's line shows its decision, wherever the block stands", () => {
  assert.strictEqual(lens.marker(block, decided).text, "dif_ $18.40 / 30 days · Accepted: Waiting for the bill");
  assert.strictEqual(lens.marker({ status: "no_bill_line" }, decided).text, "dif_ no bill line · Accepted: Waiting for the bill");
  assert.strictEqual(lens.marker(undefined, decided).text, "dif_ new, not on the bill yet · Accepted: Waiting for the bill");
  assert.strictEqual(lens.marker({ status: "no_charge" }, decided).text, "dif_ Accepted: Waiting for the bill");
});

test("the hover shows the decision with its reason, the estimate and the bill", () => {
  const text = lens.decisionHover({ ...decided, actual_monthly: 2 });
  for (const part of ["Accepted: Waiting for the bill", "Keep the bucket", "A future repurpose", "Expected $0.0009 a month", "on the bill $2.00 a month"]) assert.ok(text.includes(part), part);
  assert.ok(!text.includes("review"), "no review date: the bill is current");
});

test("a record with no reachable block is told apart", () => {
  assert.ok(lens.isLost({ status: "Block not found" }));
  assert.ok(lens.isLost({ status: "Another file holds this block, not counted" }));
  assert.ok(!lens.isLost(decided));
});

test("asked in chat with the card open, the agent sees what's on record and is told to draft", () => {
  const text = lens.draftRequest(lens.firstMessage({ ...block, stack: "Landing page" }, "/h", "Keep it, we need it for launch.", decided));
  for (const part of ["Landing page", "On record: Accepted", "Keep it, we need it for launch.", "Draft the decision now"]) assert.ok(text.includes(part), part);
});

test("a billed block gets a label that names its cost", () => {
  assert.deepStrictEqual(lens.marker(block), { kind: "billed", text: "dif_ $18.40 / 30 days" });
});

test("a new block gets a label, and configuration blocks stay silent", () => {
  assert.strictEqual(lens.marker(undefined).kind, "new");
  assert.strictEqual(lens.marker({ status: "no_charge" }), null);
});
