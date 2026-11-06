// CI, on each system: the package itself, inside VS Code, from a DIF folder of sample bills (fixture-home.py) and no cloud
// sign-ins. Update builds both reports from both bills, in USD; both reports draw, the decision page carries its name, and a
// question reaches the coding agent on stdin (on Windows through a .cmd launcher, as an npm-installed claude.cmd would) with
// its rules read from their file. The question holds % & | on purpose: none of it may change on the way.
//
//   DIF_TEST_SUITE=ci.js DIF_HOME=<sample home> DIF_TEST_STACK=<sample stack> DIF_TEST_EXTENSION=<unpacked .vsix> node extension/test/run.js
const assert = require("node:assert");
const fs = require("fs");
const path = require("path");
const vscode = require("vscode");

const wait = (ms) => new Promise((r) => setTimeout(r, ms));
const QUESTION = "What moved most? Count 100% of NAT & S3 | not tax";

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
  const started = Date.now();
  const seconds = () => ((Date.now() - started) / 1000).toFixed(1);
  const api = await vscode.extensions.getExtension("dropinfinops.dif-devtools").activate();
  console.log(`${seconds()}s active on ${process.platform}-${process.arch}`);

  await vscode.commands.executeCommand("dif.update");
  const facts = JSON.parse(fs.readFileSync(path.join(home, "facts.json"), "utf8"));
  console.log(`${seconds()}s updated: ${facts.source.providers.join(", ")} in ${facts.source.currency}`);
  assert.deepStrictEqual(facts.source.providers, ["AWS", "Azure"], "both sample bills were read");
  assert.strictEqual(facts.source.currency, "USD");
  assert.strictEqual(facts.source.converted[0].currency, "CAD", "the Azure bill was converted with its own figures");
  const blocks = JSON.parse(fs.readFileSync(path.join(home, "blocks.json"), "utf8")).blocks;
  assert.ok(blocks.filter((b) => b.status === "billed").length >= 3, "the sample stack's blocks have billed cost");
  assert.ok(fs.existsSync(path.join(home, "report", "report.html")), "Your Cloud Cost Report was built");

  await vscode.commands.executeCommand("dif.openReport");
  const rendered = await until(() => api.seen.rendered, "Decision Tracking drew", 60);
  assert.strictEqual(rendered.title, "Decision Tracking");
  await vscode.commands.executeCommand("dif.openCostReport");
  const cost = await until(() => api.seen.cost && api.seen.cost.height > 0 && api.seen.cost, "Your Cloud Cost Report drew", 60);
  console.log(`${seconds()}s both reports drawn: decision page "${rendered.title}", cost report ${cost.height}px`);

  const log = () => (fs.existsSync(process.env.DIF_FAKE_LOG) ? fs.readFileSync(process.env.DIF_FAKE_LOG, "utf8") : "");
  await vscode.commands.executeCommand("dif.ask");
  const talk = await until(() => api.talks.get("report"), "the report chat opened", 30);
  await until(() => api.seen.side, "the DIF panel is ready", 60);
  await until(() => !talk.busy, "the report chat is free", 60);
  await api.toSide({ ask: QUESTION });
  try {
    await until(() => log().includes("What moved most?"), "the question reached the agent", 60);
  } catch (error) {
    console.log("chat so far:", JSON.stringify(talk.messages.slice(-2)), "agent log:", log().slice(-400));
    throw error;
  }
  await until(() => !talk.busy, "the agent answered", 60);
  const call = JSON.parse(log().trim().split("\n").pop());
  assert.ok(call[1].includes(QUESTION), `the question arrived exactly as asked: ${JSON.stringify(call[1].slice(0, 120))}`);
  assert.ok(!call.slice(2).join(" ").includes("What moved most?"), "and not as an argument");
  assert.ok(call.includes("--rules-read"), "the agent read its rules from the file");
  const reply = talk.messages[talk.messages.length - 1].text;
  assert.ok(reply.includes("The bill says"), `the reply came back: ${reply.slice(0, 80)}`);
  console.log(`${seconds()}s chat round trip: question on stdin, rules from a file, reply "${reply.slice(0, 40)}"`);

  // A row's Why? on Decision Tracking: the NAT gateway moved with no decision, so its row has one.
  const before = log().trim().split("\n").length;
  await vscode.commands.executeCommand("dif.openReport");
  await until(() => api.seen.rendered, "Decision Tracking is open", 30);
  await api.press("why");
  await until(() => log().trim().split("\n").length > before, "a row's Why? reached the agent", 60);
  const why = JSON.parse(log().trim().split("\n").pop());
  assert.ok(why[1].includes("aws_nat_gateway.egress"), `the row's block went with it: ${why[1].slice(0, 120)}`);
  console.log(`${seconds()}s a row's Why? reached the agent about aws_nat_gateway.egress`);
}

module.exports = { run };
