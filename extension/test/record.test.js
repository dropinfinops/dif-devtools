const assert = require("node:assert");
const test = require("node:test");
const record = require("../record");
const { toHtml } = require("../markdown");

test("recording is offered on an edited cost setting or at 1% of the bill, and otherwise stays quiet", () => {
  assert.strictEqual(record.shouldOffer({ bill_share_pct: 1 }, []), true);
  assert.strictEqual(record.shouldOffer({ bill_share_pct: 0.99 }, []), false);
  assert.strictEqual(record.shouldOffer({ bill_share_pct: 0 }, [{ setting: "instance_type" }]), true);
  assert.strictEqual(record.shouldOffer(undefined, undefined), false);
});

test("record this is heard, and talking about a record isn't", () => {
  for (const text of ["record this", "Please record this", "ok log it", "record the decision", "can you record that?"]) assert.ok(record.wantsRecord(text), text);
  for (const text of ["is it worth recording?", "what's on record for this", "why does this cost so much"]) assert.ok(!record.wantsRecord(text), text);
});

test("a draft comes out of the reply and holds words only", () => {
  const reply = 'Here it is.\n```dif-decision\n{"kind":"saved","what":"Resize it","why":"Oversized","expected_monthly":12,"review":"2030-01-01"}\n```';
  const { clean, draft } = record.parseDraft(reply);
  assert.strictEqual(clean, "Here it is.");
  assert.deepStrictEqual(draft, { kind: "saved", what: "Resize it", why: "Oversized" });
});

test("an empty reason stays empty rather than overwriting one", () => {
  assert.deepStrictEqual(record.parseDraft('```dif-decision\n{"kind":"saved","what":"x","why":""}\n```').draft, { kind: "saved", what: "x" });
});

test("a broken draft or an unknown kind can't get through", () => {
  assert.strictEqual(record.parseDraft("```dif-decision\nnot json\n```").draft, null);
  assert.deepStrictEqual(record.parseDraft('```dif-decision\n{"kind":"nonsense","what":"x"}\n```').draft, { what: "x" });
});

test("a half-streamed draft isn't shown as raw JSON", () => {
  assert.strictEqual(record.parseDraft('Here it is.\n```dif-decision\n{"kind":"sa').clean, "Here it is.");
});

test("a figure in a draft stays only if the person said it first", () => {
  assert.strictEqual(record.scrub("Saves $70 a month, about 40%", "why is this so big"), `Saves ${record.REMOVED} a month, about ${record.REMOVED}`);
  assert.strictEqual(record.scrub("Saves $70 a month", "we'd save $70 here"), "Saves $70 a month");
  assert.strictEqual(record.scrub("Move to t3.micro in us-east-1", ""), "Move to t3.micro in us-east-1");
});

test("a draft can quote this block's own bill, rounded as it likes, and nothing else", () => {
  const zone = { effective_30d: 0.507522, prior_30d: 0.507644, lines: [{ effective_cost: 0.5, effective_prior: 0.5, rate: 0.5 }] };
  const values = record.blockFigures(zone);
  assert.strictEqual(record.scrub("The zone is $0.50 a month, $0.51 in all, $0.507522 exactly.", "", values), "The zone is $0.50 a month, $0.51 in all, $0.507522 exactly.");
  assert.strictEqual(record.scrub("It saves $70 a month.", "", values), `It saves ${record.REMOVED} a month.`);
});

test("the review date arrives filled in, 90 days out, so there's nothing to type", () => {
  assert.strictEqual(record.reviewDefault(new Date(2026, 10, 3)), "2027-02-01");
  assert.strictEqual(record.seed({ type: "a", name: "b" }, null, new Date(2026, 10, 3)).review, "2027-02-01");
  assert.strictEqual(record.seed({}, { kind: "saved", what: "x", why: "y", review: "2027-05-05" }).review, "2027-05-05");
});

test("the card has nothing for a person to type a number into, and its words come from the block", () => {
  const fields = record.seed({ type: "aws_s3_bucket", name: "tfstate", effective_30d: 0.000915 }, null);
  assert.deepStrictEqual(Object.keys(fields), ["kind", "what", "why", "review"]);
  assert.strictEqual(fields.what, "Change aws_s3_bucket.tfstate");
});

test("the card says what's stopping Record, and in which field", () => {
  const good = { kind: "saved", what: "x", why: "y", review: "2027-01-31" };
  assert.strictEqual(record.problem(good), null);
  assert.deepStrictEqual(record.problem({ ...good, review: "" }), { field: "review", text: "Pick a review date." });
  assert.strictEqual(record.problem({ ...good, why: " " }).field, "why");
  assert.strictEqual(record.problem({ ...good, kind: "avoided" }, false).field, "kind");
  assert.strictEqual(record.problem({ ...good, kind: "avoided" }, true), null);
});

test("what's on record comes back into the card", () => {
  const fields = record.seed({ effective_30d: 5 }, { kind: "avoided", what: "Skip it", why: "Too big", expected_monthly: 0, rejected_monthly: 120, review: "2027-01-31" });
  assert.deepStrictEqual(fields, { kind: "avoided", what: "Skip it", why: "Too big", review: "2027-01-31" });
});

test("the card refuses what code can't write", () => {
  const good = { kind: "saved", what: "x", why: "y", review: "2027-01-31" };
  assert.ok(record.problem({ ...good, kind: "" }).text.includes("Pick"));
  assert.ok(record.problem({ ...good, why: `Saves ${record.REMOVED}` }).text.includes("Replace"));
});

test("after each reply, code says what's in the card and what's missing", () => {
  const line = record.inCard({ kind: "avoided", what: "Use Claude Haiku 4.5 for the chat", why: "Fine in evals", review: "" });
  assert.deepStrictEqual(line, { text: "In the card: Avoided · Use Claude Haiku 4.5 for the chat.", missing: "Missing: review date" });
  assert.strictEqual(record.inCard({ kind: "saved", what: "x", why: "y", review: "2027-01-31" }).missing, "Ready to record.");
  assert.strictEqual(record.inCard({ kind: "", what: "", why: "", review: "2027-01-31" }).missing, "Missing: kind, what, why");
  assert.strictEqual(record.inCard({ kind: "avoided", what: "x", why: "y", review: "2027-01-31" }, false).missing, "Missing: kind");
});

test("no figure goes to the command, and a value starting with a dash can't read as a flag", () => {
  const args = record.decideArgs({ file: "/r/main.tf", address: "aws_x.y", effective_30d: 0.000915 }, { kind: "accepted", what: "-weird", why: "because", review: "" });
  assert.ok(args.includes("--what=-weird"));
  assert.ok(!args.some((a) => /^--(baseline|expected|rejected)/.test(a)));
  const more = record.decideArgs({ file: "/r/main.tf", address: "aws_x.y" }, { kind: "saved", what: "gp3", why: "cheaper", review: "" },
    { edit: { setting: "type", was: '"gp2"', now: '"gp3"' }, whyBy: "dif", reconfirm: true });
  assert.deepStrictEqual(more.slice(-5), ["--edit=type", '--was="gp2"', '--now="gp3"', "--why-by=dif", "--reconfirm"]);
});

test("the setting an edit replaced names the option not taken; a new block or an added setting doesn't", () => {
  assert.deepStrictEqual(record.replaced([{ setting: "a new block", was: null, now: "added" }, { setting: "type", was: '"gp2"', now: '"gp3"' }]), { setting: "type", was: '"gp2"', now: '"gp3"' });
  assert.strictEqual(record.replaced([{ setting: "iops", was: null, now: "3000" }]), null);
  assert.strictEqual(record.replaced(undefined), null);
});

test("the change shows only what moved", () => {
  const lines = record.diffLines("a\nb\nc\n", "a\nB\nc\n");
  assert.deepStrictEqual(lines, [{ op: " ", text: "a" }, { op: "+", text: "B" }, { op: "-", text: "b" }, { op: " ", text: "c" }]);
  assert.ok(record.diffLines("", "new\n").every((l) => l.op === "+"));
  assert.ok(record.diffHtml("", "<b>\n").includes("&lt;b&gt;"));
});

const TABLE = { any: { count: "what exists" }, resources: { aws_db_instance: { instance_class: "what rate", allocated_storage: "how much" } } };
const BEFORE = 'resource "aws_db_instance" "db" {\n  instance_class = "db.t3.micro" # small\n  allocated_storage = 20\n  tags = { Name = "x" }\n}\n\nresource "aws_s3_bucket" "b" {\n  bucket = "x"\n}\n';

test("an edited cost setting is found, and an edit to anything else isn't", () => {
  const edits = record.settingEdits(BEFORE, BEFORE.replace("db.t3.micro", "db.t3.small"), TABLE);
  assert.deepStrictEqual([...edits.keys()], ["aws_db_instance::db"]);
  assert.deepStrictEqual(edits.get("aws_db_instance::db"), [{ setting: "instance_class", term: "what rate", was: '"db.t3.micro"', now: '"db.t3.small"' }]);
  assert.strictEqual(record.settingEdits(BEFORE, BEFORE.replace('Name = "x"', 'Name = "y"').replace("# small", "# tiny"), TABLE).size, 0);
});

test("a new block with a cost setting counts as edited, and an unknown type stays quiet", () => {
  const added = `${BEFORE}\nresource "aws_db_instance" "new" {\n  instance_class = "db.r5.large"\n}\n\nresource "aws_iam_role" "r" {\n  name = "x"\n}\n`;
  assert.deepStrictEqual([...record.settingEdits(BEFORE, added, TABLE).keys()], ["aws_db_instance::new"]);
});

test("a block that bills for existing counts just by being added", () => {
  const table = { resources: { aws_nat_gateway: { "(the block)": "what exists" } } };
  const added = `${BEFORE}\nresource "aws_nat_gateway" "n" {\n  subnet_id = "x"\n}\n`;
  assert.deepStrictEqual(record.settingEdits(BEFORE, added, table).get("aws_nat_gateway::n"), [{ setting: "a new block", term: "what exists", was: null, now: "added" }]);
  assert.strictEqual(record.settingEdits(added, added, table).size, 0);
});

test("the real settings table reads the Lap 1 webapp's settings", () => {
  const table = require("../../dif_devtools/assets/cost_settings.json");
  const task = 'resource "aws_ecs_task_definition" "api" {\n  cpu = "256"\n  runtime_platform {\n    cpu_architecture = "X86_64"\n  }\n}\n';
  const edits = record.settingEdits(task, task.replace("256", "512").replace("X86_64", "ARM64"), table).get("aws_ecs_task_definition::api");
  assert.deepStrictEqual(edits.map((e) => [e.setting, e.term]), [["cpu", "how much"], ["cpu_architecture", "what rate"]]);
});

test("adding count to any resource reads as a change", () => {
  const edits = record.settingEdits(BEFORE, BEFORE.replace('bucket = "x"', 'bucket = "x"\n  count = 3'), TABLE);
  assert.strictEqual(edits.get("aws_s3_bucket::b")[0].setting, "count");
});

test("a reply can't add markup to the panel", () => {
  const html = toHtml('<script>alert(1)</script> **bold** `code`');
  assert.ok(!html.includes("<script>") && html.includes("<strong>bold</strong>") && html.includes("<code>code</code>"));
});

test("tables, lists and code blocks survive", () => {
  const html = toHtml("Intro\n\n- one\n- two\n\n| A | B |\n|---|---:|\n| x | 1 |\n\n```\ncode <b>\n```");
  assert.ok(html.includes("<ul><li>one</li>") && html.includes('<th class="num">B</th>') && html.includes("<pre>code &lt;b&gt;</pre>"));
});
