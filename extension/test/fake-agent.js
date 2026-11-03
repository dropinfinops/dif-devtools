#!/usr/bin/env node
// Stands in for the coding agent in editor tests: records how it was called, shows its work and streams a known reply.
const fs = require("fs");
const path = require("path");

const args = process.argv.slice(2);
const prompt = args[args.indexOf("-p") + 1] || "";
fs.appendFileSync(process.env.DIF_FAKE_LOG, `${JSON.stringify(args)}\n`);
const emit = (value) => process.stdout.write(`${JSON.stringify(value)}\n`);
const say = (text) => emit({ type: "stream_event", session_id: "fake-session", event: { delta: { type: "text_delta", text } } });

emit({ type: "stream_event", session_id: "fake-session", event: { type: "message_start" } });
emit({ type: "assistant", session_id: "fake-session", message: { content: [{ type: "tool_use", name: "Read", input: { file_path: path.join(process.cwd(), "facts", "brief.md") } }] } });
setTimeout(() => {
  say("The bill says ");
  say("this block costs money.");
  if (prompt.includes("Draft the decision")) {
    const why = prompt.includes("figure please") ? "It saves $70 a month." : prompt.includes("no reason given") ? ""
      : prompt.includes("work out why") ? "It exists so the site's folder pages load." : "It's worth what it costs.";
    say(`\n\`\`\`dif-decision\n${JSON.stringify({ kind: "accepted", what: "Keep this block as it is", why, expected_monthly: 999 })}\n\`\`\``);
  }
  emit({ type: "result", session_id: "fake-session", subtype: "success" });
}, 600);
