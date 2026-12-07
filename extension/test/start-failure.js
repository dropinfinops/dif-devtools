// Inside VS Code, dif with a Python that can't run: Check setup opens by itself with the failure on its own row and its fix,
// the whole error is in View > Output > dif, and once the setting is cleared, Check again starts dif and the row is gone.
//
//   DIF_TEST_SUITE=start-failure.js DIF_HOME=<empty folder> DIF_TEST_STACK=<any folder> DIF_TEST_SCRATCH=<new folder> \
//     DIF_TEST_SETTINGS='{"dif.python": "/nowhere/python3"}' node extension/test/run.js
const assert = require("node:assert");
const fs = require("fs");
const path = require("path");
const vscode = require("vscode");

const wait = (ms) => new Promise((r) => setTimeout(r, ms));

async function until(check, label, seconds = 30) {
  for (let i = 0; i < seconds * 4; i += 1) {
    const value = await check();
    if (value) return value;
    await wait(250);
  }
  throw new Error(`Timed out after ${seconds}s: ${label}`);
}

// Output > dif as VS Code keeps it: a dif.log under the profile's logs.
function outputLog(folder) {
  if (!fs.existsSync(folder)) return "";
  for (const entry of fs.readdirSync(folder, { withFileTypes: true })) {
    const file = path.join(folder, entry.name);
    if (entry.isDirectory()) {
      const found = outputLog(file);
      if (found) return found;
    } else if (entry.name === "dif.log") return fs.readFileSync(file, "utf8");
  }
  return "";
}

async function run() {
  const api = await vscode.extensions.getExtension("dropinfinops.dif-devtools").activate();
  const checks = await until(() => api.seen.checks, "Check setup opened by itself");
  assert.ok(api.connect.open(), "the page is open");
  assert.strictEqual(checks.title, "dif couldn't start");
  const row = checks.rows.find((r) => r.name === "dif's Python");
  console.log("row:", JSON.stringify(row));
  assert.ok(row && row.ok === false, "the failure has its own row");
  assert.match(row.text, /nowhere/, "it names the Python that didn't run");
  assert.match(row.fix, /clear it to use the one dif carries/);
  assert.strictEqual(checks.rows.filter((r) => r.ok === false && r.area === "Runs on").length, 1, "one row says it");

  const log = await until(() => outputLog(path.join(process.env.DIF_TEST_SCRATCH, "user", "logs")), "Output > dif written");
  console.log("Output > dif:", log.trim().split("\n").slice(0, 3).join(" | "));
  assert.match(log, /devtools\.py init failed/, "the whole error is in Output > dif");

  await vscode.workspace.getConfiguration("dif").update("python", undefined, vscode.ConfigurationTarget.Global);
  await api.checkAgain();
  const after = api.seen.checks;
  console.log("after Check again:", after.rows.filter((r) => r.area === "Runs on").map((r) => `${r.ok ? "ok" : "no"} ${r.name}`).join(", "));
  assert.strictEqual(after.title, undefined, "Check again started dif");
  assert.ok(!after.rows.some((r) => r.name === "dif's Python"), "the row is gone");
  assert.ok(after.rows.some((r) => r.name === "Python" && r.ok === true), "Check setup's own Python row is back");
}

module.exports = { run };
