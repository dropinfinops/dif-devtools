// From nothing, inside the real VS Code: a fresh profile and an empty DIF folder (DIF_HOME). Connect opens by itself, finds
// what this machine's sign-ins can read, and one press connects it, runs the first Update and draws both reports. This is
// the install a new person gets. It reads real clouds, read-only, so it runs by hand:
//
//   DIF_TEST_SUITE=first-run.js DIF_HOME=<empty folder> DIF_TEST_STACK=<a folder with Terraform> DIF_TEST_EXTENSION=<unpacked .vsix> node extension/test/run.js
const assert = require("node:assert");
const fs = require("fs");
const path = require("path");
const vscode = require("vscode");

const wait = (ms) => new Promise((r) => setTimeout(r, ms));

async function until(check, label, seconds) {
  for (let i = 0; i < seconds * 4; i += 1) {
    const value = await check();
    if (value) return value;
    await wait(250);
  }
  throw new Error(`Timed out after ${seconds}s: ${label}`);
}

async function run() {
  const home = process.env.DIF_HOME;
  assert.ok(home, "DIF_HOME names the empty folder this run starts from");
  const before = fs.existsSync(path.join(home, "config.json")) ? JSON.parse(fs.readFileSync(path.join(home, "config.json"), "utf8")) : {};
  assert.ok(!(before.bills || []).length, "starts with no bills connected");
  const started = Date.now();
  const seconds = () => ((Date.now() - started) / 1000).toFixed(1);
  const api = await vscode.extensions.getExtension("dropinfinops.dif-devtools").activate();

  await until(() => api.connect.open(), "Connect opens by itself", 60);
  console.log(`${seconds()}s Connect is open`);
  const found = await until(() => api.connect.found(), "what this machine can read", 180);
  console.log(`${seconds()}s found ${found.bills.length} bills (${found.bills.map((b) => b.name).join(", ")}), ` +
    `${found.stacks.length} stacks, ${found.notes.length + found.stackNotes.length} notes`);
  assert.ok(found.bills.length > 0, "at least one bill");

  // What the page ticks: every bill, and each stack with resources or readable remote state.
  const stacks = found.stacks.map((s, i) => (s.known || (s.s3_state && !s.unreadable) || s.resources > 0 ? i : -1)).filter((i) => i >= 0);
  api.connect.press({ type: "connect", bills: found.bills.map((_, i) => i), stacks });
  const done = await until(() => api.seen.connected, "connect and the first Update", 900);
  assert.ok(!done.error, done.error);
  console.log(`${seconds()}s connected and updated; a bill has arrived: ${done.held}`);
  assert.ok(done.held, "a bill arrived, so both reports can be drawn");

  await until(() => api.seen.cost && api.seen.cost.height > 0, "the cost report drew", 60);
  await until(() => api.seen.rendered, "the decisions report drew", 60);
  console.log(`${seconds()}s both reports drawn: cost report ${api.seen.cost.asks} Ask buttons, decisions report "${api.seen.rendered.title}"`);
  for (const row of done.rows) console.log(`  ${row.ok === true ? "ok" : row.ok === false ? "NO" : ".."} ${row.area} · ${row.name}: ${row.text}${row.fix ? " — " + row.fix : ""}`);
  const after = JSON.parse(fs.readFileSync(path.join(home, "config.json"), "utf8"));
  assert.strictEqual(after.bills.length, found.bills.length, "every bill ticked is in the one config");
  assert.ok(!fs.existsSync(path.join(home, "report", "config.json")), "one config: Report Builder has none of its own");
}

module.exports = { run };
