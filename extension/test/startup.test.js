// When dif can't start, Check setup's row says what happened and gives the one fix: a Python that never ran is told apart
// from a step that ran and failed, and the fix fits whose Python it was and the system.
const assert = require("node:assert");
const test = require("node:test");
const { failure, neverRan } = require("../startup");

const spawnError = (code) => Object.assign(new Error(`spawn C:\\dif\\python.exe ${code}`), { code });
const exitError = (message, code = 1) => Object.assign(new Error(message), { code });

test("a Python the system wouldn't start never ran; one that ran and failed did", () => {
  for (const code of ["ENOENT", "EACCES", "EPERM", "UNKNOWN"]) assert.ok(neverRan(spawnError(code)), code);
  assert.ok(neverRan(Object.assign(new Error("killed"), { code: null, signal: "SIGKILL" })), "killed as it started");
  assert.ok(!neverRan(exitError("Traceback ... PermissionError")), "an exit code means it ran");
});

test("the Python dif carries, blocked on Windows: the row names it and points to a Python already on the computer", () => {
  const row = failure("init", spawnError("UNKNOWN"), { platform: "win32", ownPython: false, python: "C:\\dif\\python.exe" });
  assert.strictEqual(row.name, "dif's Python");
  assert.match(row.text, /didn't let the Python that dif carries run/);
  assert.match(row.fix, /company policy/);
  assert.match(row.fix, /dif: Python in your User settings/);
  assert.match(row.fix, /python\.org/);
  assert.match(row.fix, /Check again/);
});

test("the same on a Mac or Linux, without the Windows words", () => {
  const row = failure("init", spawnError("EACCES"), { platform: "darwin", ownPython: false, python: "/x/python3" });
  assert.strictEqual(row.name, "dif's Python");
  assert.doesNotMatch(row.fix, /python\.org|company policy/);
  assert.match(row.fix, /dif: Python in your User settings/);
});

test("the person's own Python that didn't run: the row shows its path, and clearing the setting is the way back", () => {
  const row = failure("init", spawnError("ENOENT"), { platform: "win32", ownPython: true, python: "C:\\nope\\python.exe" });
  assert.match(row.text, /C:\\nope\\python\.exe/);
  assert.match(row.fix, /clear it to use the one dif carries/);
});

test("a step that ran and failed names the step and keeps the error's last words", () => {
  const row = failure("report", exitError("PermissionError: [Errno 13] report.html"), { platform: "linux", ownPython: false, python: "/x/python3" });
  assert.strictEqual(row.name, "Drawing Decision Tracking");
  assert.strictEqual(row.text, "Stopped: PermissionError: [Errno 13] report.html");
  assert.match(row.fix, /View > Output > dif/);
});

test("the rows' words follow the copy rules: no em dash", () => {
  const rows = [
    failure("init", spawnError("UNKNOWN"), { platform: "win32", ownPython: false, python: "p" }),
    failure("init", spawnError("ENOENT"), { platform: "win32", ownPython: true, python: "p" }),
    failure("check", exitError("x"), { platform: "darwin", ownPython: false, python: "p" }),
  ];
  for (const row of rows) for (const words of [row.name, row.text, row.fix]) assert.doesNotMatch(words, /—/);
});
