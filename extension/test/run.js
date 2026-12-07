// Runs the extension inside the real installed VS Code, with an isolated profile.
const fs = require("fs");
const os = require("os");
const path = require("path");
const { downloadAndUnzipVSCode, runTests } = require("@vscode/test-electron");

async function main() {
  const root = process.env.DIF_TEST_EXTENSION || path.resolve(__dirname, "..", "..");
  const scratch = process.env.DIF_TEST_SCRATCH || path.join(os.tmpdir(), "dif-vscode-test");
  const env = { DIF_FAKE_LOG: path.join(scratch, "agent.log") };
  if (process.env.DIF_HOME) env.DIF_HOME = process.env.DIF_HOME;
  // The suite reads this run's agent calls from the log, so a log left by an earlier run would answer for this one.
  fs.mkdirSync(scratch, { recursive: true });
  fs.rmSync(env.DIF_FAKE_LOG, { force: true });
  // A suite can start VS Code with user settings already in place, such as a dif.python that can't run.
  if (process.env.DIF_TEST_SETTINGS) {
    const user = path.join(scratch, "user", "User");
    fs.mkdirSync(user, { recursive: true });
    fs.writeFileSync(path.join(user, "settings.json"), process.env.DIF_TEST_SETTINGS);
  }
  // The fake agent is a Node script. Windows can't start a .js file, so there it's wrapped in a .cmd launcher, which also
  // exercises the way an npm-installed claude.cmd is started.
  if (!process.env.DIF_REAL_AGENT) {
    if (process.platform === "win32") {
      const wrapper = path.join(scratch, "fake-agent.cmd");
      fs.writeFileSync(wrapper, `@"${process.execPath}" "${path.join(__dirname, "fake-agent.js")}" %*\r\n`);
      env.DIF_AGENT = wrapper;
    } else {
      env.DIF_AGENT = path.join(__dirname, "fake-agent.js");
    }
  }
  // The installed VS Code on a Mac; anywhere else (CI), the test downloads the stable release. On a Mac, VS Code 1.14x names
  // its binary Code where test-electron 2.5.2 still expects Electron (found by CI on macOS, 11-06), so whichever is there is used.
  const mac = "/Applications/Visual Studio Code.app/Contents/MacOS/Code";
  let executable = process.env.DIF_VSCODE || (fs.existsSync(mac) ? mac : undefined);
  if (!executable) {
    executable = await downloadAndUnzipVSCode({ version: process.env.DIF_VSCODE_VERSION || "stable" });
    const code = path.join(path.dirname(executable), "Code");
    if (!fs.existsSync(executable) && fs.existsSync(code)) executable = code;
  }
  await runTests({
    vscodeExecutablePath: executable,
    extensionDevelopmentPath: root,
    extensionTestsPath: path.join(__dirname, process.env.DIF_TEST_SUITE || "suite.js"),
    extensionTestsEnv: env,
    launchArgs: [process.env.DIF_TEST_STACK, "--user-data-dir", path.join(scratch, "user"), "--extensions-dir", path.join(scratch, "ext"), "--disable-workspace-trust", "--skip-welcome", "--skip-release-notes"],
  });
}

main().catch((error) => {
  console.error(error);
  process.exit(1);
});
