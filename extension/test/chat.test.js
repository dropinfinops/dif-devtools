const assert = require("node:assert");
const test = require("node:test");
const chat = require("../chat");

const line = (value) => JSON.stringify(value);
const delta = (text) => line({ type: "stream_event", session_id: "s1", event: { delta: { type: "text_delta", text } } });

test("text streams from partial messages", () => {
  assert.deepStrictEqual(chat.parseLine(delta("Hello")), { session: "s1", text: "Hello" });
});

test("noise in the stream is ignored", () => {
  assert.deepStrictEqual(chat.parseLine("not json"), {});
  assert.deepStrictEqual(chat.parseLine(line({ type: "rate_limit_event" })), {});
});

test("a failed run reports its reason", () => {
  assert.strictEqual(chat.parseLine(line({ type: "result", is_error: true, result: "Not logged in" })).error, "Not logged in");
});

// What Claude Code 2.1 prints when it isn't signed in (read 12-21 from a run with an empty config folder), then it exits 1.
const SIGNED_OUT_RUN = [
  { type: "system", subtype: "init", session_id: "s1" },
  { type: "assistant", error: "authentication_failed", session_id: "s1",
    message: { content: [{ type: "text", text: "Not logged in · Please run /login" }] } },
  { type: "result", subtype: "success", is_error: true, result: "Not logged in · Please run /login", session_id: "s1" },
];

test("signed out, chat says how to sign in instead of asking for /login", async () => {
  assert.strictEqual(chat.parseLine(line(SIGNED_OUT_RUN[1])).error, chat.SIGNED_OUT);
  const agent = process.execPath;   // node, standing in for Claude Code
  const script = `process.stdout.write(${JSON.stringify(SIGNED_OUT_RUN.map(line).join("\n") + "\n")}); process.exit(1);`;
  await assert.rejects(
    chat.ask({ agent, args: ["-e", script], input: "Why?", cwd: process.cwd(), onText: () => {}, onStatus: () => {} }),
    (error) => error.message === chat.SIGNED_OUT,
  );
  assert.doesNotMatch(chat.SIGNED_OUT, /\/login/);
});

test("status names what the agent is doing, in plain words", () => {
  const read = (file_path) => chat.parseLine(line({ type: "assistant", message: { content: [{ type: "tool_use", name: "Read", input: { file_path } }] } })).status;
  assert.strictEqual(read("/h/.dif/facts/brief.md"), "Reading the bill");
  assert.strictEqual(read("/h/.dif/decisions.json"), "Reading your decisions");
  assert.strictEqual(read("/repo/main.tf"), "Reading the Terraform");
  assert.strictEqual(chat.statusFor("Grep", { path: "/repo" }), "Searching the code");
  assert.strictEqual(chat.statusFor("Bash", {}), "Redrawing the report");
  const started = chat.parseLine(line({ type: "stream_event", event: { type: "content_block_start", content_block: { type: "thinking" } } }));
  assert.strictEqual(started.status, "Thinking");
});

test("only the last turn's words are the answer", () => {
  const reply = chat.collector();
  reply.add({ text: "Let me check the file." });
  reply.add({ turn: true });
  reply.add({ text: "It costs $5." });
  assert.strictEqual(reply.text(), "It costs $5.");
});

test("chat at a block can read and nothing more", () => {
  const args = chat.agentArgs({ tools: chat.READ_ONLY, allowed: chat.READ_ONLY, addDirs: ["/repo"], model: "haiku", systemFile: "/tmp/dif-rules-1.txt" });
  assert.strictEqual(args[args.indexOf("--tools") + 1], "Read,Grep,Glob");
  assert.ok(!args.join(" ").includes("Edit"));
  assert.ok(args.includes("/repo"));
});

test("a follow-up resumes the same conversation", () => {
  const args = chat.agentArgs({ session: "s1", tools: chat.READ_ONLY });
  assert.strictEqual(args[args.indexOf("--resume") + 1], "s1");
  assert.ok(!chat.agentArgs({ tools: chat.READ_ONLY }).includes("--resume"));
});

test("no one's words go on the command line: the question goes to stdin and the rules to a file", () => {
  const args = chat.agentArgs({ prompt: "Why did NAT & egress rise 40%?", tools: chat.READ_ONLY, systemFile: "/tmp/dif-rules-1.txt" });
  assert.ok(!args.join(" ").includes("NAT"), "the question isn't an argument");
  assert.strictEqual(args[args.indexOf("--append-system-prompt-file") + 1], "/tmp/dif-rules-1.txt");
  assert.ok(!args.includes("--append-system-prompt"), "the rules aren't an argument either");
});

test("a Windows launcher gets every part quoted, and what cmd.exe would change is refused", () => {
  assert.strictEqual(chat.quoteForCmd("C:\\Users\\Jo Smith\\AppData\\Roaming\\npm\\claude.cmd"), '"C:\\Users\\Jo Smith\\AppData\\Roaming\\npm\\claude.cmd"');
  assert.strictEqual(chat.quoteForCmd("C:\\dir\\"), '"C:\\dir\\\\"');
  assert.throws(() => chat.quoteForCmd("%PATH%"));
  assert.throws(() => chat.quoteForCmd('say "hi"'));
});

test("the rules forbid invented numbers, and a draft is words only", () => {
  assert.ok(chat.BLOCK_RULES.includes("never compute"));
  assert.ok(chat.BLOCK_RULES.includes("No amounts or percentages"));
  assert.ok(chat.BLOCK_RULES.includes("Never offer to record"));
  assert.ok(chat.BLOCK_RULES.includes("Ask at most one question"));
  assert.ok(chat.REPORT_RULES.includes("Never invent a number"));
  assert.ok(chat.REPORT_RULES.includes("can't change anything"));
});
