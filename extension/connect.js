// Connect your clouds, and Check setup: one page in an editor tab. It opens by itself the first time DIF starts with
// nothing connected. DIF looks at what this machine can already read (bill exports through the cloud CLIs' sign-ins, and
// Terraform stacks in the open folders), everything worth reading is ticked, and one button connects it, runs the first
// Update and opens both reports. Nothing to type. The page only draws what the extension sends: every name is set as
// text, never as HTML, and a fix's link opens only if it's https.
const fs = require("fs");
const path = require("path");

// The dif mark, inline (the page loads nothing): the light file and the dark one, and the theme picks.
const mark = (name) => fs.readFileSync(path.join(__dirname, "..", "dif_devtools", "assets", name), "utf8").trim();

function connectPage(nonce) {
  return `<!doctype html><html><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'nonce-${nonce}'">
<style>
:root{--coral:#E07A5F;--coral-ink:#B4553D;--ok:var(--vscode-testing-iconPassed,#3F8F5A);--bad:var(--vscode-errorForeground,#C4452F);
--line:var(--vscode-panel-border,var(--vscode-widget-border,rgba(128,128,128,.3)));--soft:var(--vscode-editorWidget-background,rgba(128,128,128,.08));
--dim:var(--vscode-descriptionForeground,rgba(128,128,128,.9));--mono:var(--vscode-editor-font-family,ui-monospace,Menlo,monospace)}
*{box-sizing:border-box}
body{margin:0;padding:28px 32px 48px;max-width:860px;color:var(--vscode-foreground);font:var(--vscode-font-size,13px)/1.55 var(--vscode-font-family,system-ui,sans-serif)}
h1{font-size:20px;font-weight:600;margin:0 0 4px}
h1 .mark svg{height:22px;width:auto;aspect-ratio:228/150}
h1 .mark .dk,body.vscode-dark h1 .mark .lt,body.vscode-high-contrast:not(.vscode-high-contrast-light) h1 .mark .lt{display:none}
body.vscode-dark h1 .mark .dk,body.vscode-high-contrast:not(.vscode-high-contrast-light) h1 .mark .dk{display:inline}
.lede{color:var(--dim);margin:0 0 22px}
h2{font-size:11px;font-weight:700;letter-spacing:.07em;text-transform:uppercase;color:var(--dim);margin:22px 0 6px}
.row{display:flex;gap:10px;align-items:flex-start;padding:8px 0;border-top:1px solid var(--line)}
.row:first-of-type{border-top:0}
.row input{margin-top:3px}
.row .name{font-weight:600}
.row .about{display:block;color:var(--dim);font-size:12px}
.tag{display:inline-block;font-size:10.5px;font-weight:600;padding:0 6px;border-radius:8px;margin-left:6px;vertical-align:1px;background:var(--soft);color:var(--dim)}
.tag.wait{color:var(--vscode-editorWarning-foreground,#8A6516)}
.note{padding:6px 0 6px 12px;border-left:2px solid var(--line);margin:6px 0;color:var(--dim);font-size:12px}
.note b{color:var(--vscode-foreground);font-weight:600}
.fix{display:block;color:var(--vscode-foreground);margin-top:2px;white-space:pre-line}
.reads{background:var(--soft);border-radius:6px;padding:10px 14px;font-size:12px;color:var(--dim);margin:0 0 6px}
.reads li{margin:2px 0}.reads ul{margin:4px 0 0;padding-left:18px}
button{font:inherit;border:0;border-radius:4px;padding:7px 16px;cursor:pointer}
#go{background:var(--coral);color:#fff;font-weight:600;font-size:14px;padding:9px 22px}
#go:disabled{opacity:.5;cursor:default}
.quiet{background:transparent;color:var(--vscode-textLink-foreground);padding:7px 4px}
.bar{display:flex;gap:14px;align-items:center;margin-top:24px}
#log{font:12px/1.5 var(--mono);color:var(--dim);white-space:pre-wrap;max-height:260px;overflow:auto;margin-top:16px}
#log:empty{display:none}
.spin{display:inline-block;width:10px;height:10px;border:2px solid var(--line);border-top-color:var(--coral);border-radius:50%;animation:s 0.8s linear infinite;margin-right:8px;vertical-align:-1px}
@keyframes s{to{transform:rotate(360deg)}}
table{border-collapse:collapse;width:100%;font-size:12.5px}
td{padding:6px 10px 6px 0;border-top:1px solid var(--line);vertical-align:top}
td.mk{width:18px;font-weight:700}td.mk.ok{color:var(--ok)}td.mk.no{color:var(--bad)}td.mk.wait{color:var(--dim)}
td.area{color:var(--dim);width:80px}td.what{font-weight:600;width:200px}
.empty{color:var(--dim)}
a{color:var(--vscode-textLink-foreground);cursor:pointer}
</style></head><body>
<h1><span class="mark"><span class="lt">${mark("dif.svg")}</span><span class="dk">${mark("dif-dark.svg")}</span></span> · <span id="title">Connect your clouds</span></h1>
<p class="lede" id="lede">Read-only, with the sign-ins already on this machine. Nothing leaves it.</p>
<div id="main"></div>
<div id="log"></div>
<script nonce="${nonce}">
const vscode = acquireVsCodeApi();
const main = document.getElementById('main');
const log = document.getElementById('log');
const LEDE = document.getElementById('lede').textContent;
let found = null;
let busy = false;

function el(tag, cls, text) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text != null) e.textContent = String(text);
  return e;
}
function clear() { main.textContent = ''; }
function heading(text) { main.appendChild(el('h2', '', text)); }

function fixLine(text) {
  // A fix can carry one https link. It's opened by the editor, never by the page.
  const span = el('span', 'fix');
  const match = /https:\\/\\/[^\\s)]+/.exec(text || '');
  if (!match) { span.textContent = text || ''; return span; }
  span.appendChild(document.createTextNode(text.slice(0, match.index)));
  const a = el('a', '', match[0]);
  a.addEventListener('click', () => vscode.postMessage({ type: 'link', url: match[0] }));
  span.appendChild(a);
  span.appendChild(document.createTextNode(text.slice(match.index + match[0].length)));
  return span;
}

function note(n) {
  const d = el('div', 'note');
  if (n.cloud) d.appendChild(el('b', '', n.cloud + ': '));
  d.appendChild(document.createTextNode(n.text || ''));
  if (n.fix) d.appendChild(fixLine(n.fix));
  return d;
}

function finding(folders) {
  clear();
  const box = el('div', 'reads');
  const p = el('div');
  p.appendChild(el('span', 'spin'));
  p.appendChild(document.createTextNode('Looking at what this machine can already read'));
  box.appendChild(p);
  const ul = el('ul');
  ['AWS: the profiles in ~/.aws, then each one\\'s billing data exports',
   'Azure: cost exports on your subscriptions, billing accounts and billing profiles',
   'GCP: billing tables in the BigQuery projects your sign-in can see',
   'Terraform: the .tf files in ' + (folders && folders.length ? folders.join(', ') : 'the open folders')].forEach((t) => ul.appendChild(el('li', '', t)));
  box.appendChild(ul);
  main.appendChild(box);
}

function item(kind, i, ticked, name, about, tag, tagClass) {
  const row = el('label', 'row');
  const box = el('input');
  box.type = 'checkbox';
  box.checked = ticked;
  box.dataset.kind = kind;
  box.dataset.i = String(i);
  box.addEventListener('change', count);
  row.appendChild(box);
  const text = el('div');
  const n = el('span', 'name', name);
  text.appendChild(n);
  if (tag) text.appendChild(el('span', 'tag ' + (tagClass || ''), tag));
  if (about) text.appendChild(el('span', 'about', about));
  row.appendChild(text);
  return row;
}

function count() {
  const go = document.getElementById('go');
  if (go) go.disabled = busy || !main.querySelector('input[type=checkbox]:checked');
}

function show(data) {
  found = data;
  clear();
  heading('Bills');
  if (!data.bills.length) main.appendChild(el('p', 'empty', 'No bill exports found with the sign-ins on this machine.'));
  data.bills.forEach((b, i) => main.appendChild(item('bill', i, true, b.name, b.about,
    b.known ? 'connected' : b.waiting ? 'waiting for its first delivery' : '', b.waiting ? 'wait' : '')));
  data.notes.forEach((n) => main.appendChild(note(n)));
  heading('Terraform stacks');
  if (!data.stacks.length) main.appendChild(el('p', 'empty', 'No Terraform stacks in the open folders. Open a folder with one to put cost on its blocks.'));
  data.stacks.forEach((s, i) => {
    const where = s.s3_state ? 'state in ' + s.s3_state + (s.profile ? ', read with profile ' + s.profile : '') : (s.state || 'terraform.tfstate');
    const size = s.resources == null ? '' : s.resources === 0 ? 'empty state' : s.resources + ' resources';
    const ticked = Boolean(s.known || (s.s3_state && !s.unreadable) || s.resources > 0);
    main.appendChild(item('stack', i, ticked, s.name, [s.root, where, size, s.unreadable].filter(Boolean).join(' · '), s.known ? 'connected' : ''));
  });
  data.stackNotes.forEach((t) => main.appendChild(note({ text: t })));
  const bar = el('div', 'bar');
  const go = el('button', '', 'Connect and update');
  go.id = 'go';
  go.addEventListener('click', () => {
    const chosen = (kind) => [...main.querySelectorAll('input[data-kind=' + kind + ']:checked')].map((b) => Number(b.dataset.i));
    busy = true;
    count();
    vscode.postMessage({ type: 'connect', bills: chosen('bill'), stacks: chosen('stack') });
  });
  bar.appendChild(go);
  const again = el('button', 'quiet', 'Look again');
  again.addEventListener('click', () => vscode.postMessage({ type: 'find' }));
  bar.appendChild(again);
  main.appendChild(bar);
  count();
}

function checks(rows, title) {
  document.getElementById('title').textContent = title || 'Check setup';
  document.getElementById('lede').textContent = 'What dif needs, and how each bill\\'s last pull went.';
  clear();
  let area = null;
  let table = null;
  rows.forEach((r) => {
    if (r.area !== area) {
      area = r.area;
      heading(area);
      table = el('table');
      main.appendChild(table);
    }
    const tr = el('tr');
    const mark = r.ok === true ? ['✓', 'ok'] : r.ok === false ? ['✗', 'no'] : ['…', 'wait'];
    tr.appendChild(el('td', 'mk ' + mark[1], mark[0]));
    tr.appendChild(el('td', 'what', r.name));
    const td = el('td', '', r.text);
    if (r.fix) td.appendChild(fixLine(r.fix));
    tr.appendChild(td);
    table.appendChild(tr);
  });
  const bar = el('div', 'bar');
  const again = el('button', 'quiet', 'Check again');
  again.addEventListener('click', () => vscode.postMessage({ type: 'check' }));
  bar.appendChild(again);
  const connect = el('button', 'quiet', 'Connect more');
  connect.addEventListener('click', () => vscode.postMessage({ type: 'find' }));
  bar.appendChild(connect);
  main.appendChild(bar);
}

window.addEventListener('message', (e) => {
  const m = e.data;
  if (m.type === 'finding') { busy = false; log.textContent = ''; document.getElementById('title').textContent = 'Connect your clouds'; document.getElementById('lede').textContent = LEDE; finding(m.folders); }
  if (m.type === 'found') { busy = false; show(m); }
  if (m.type === 'progress') { log.textContent += m.text + '\\n'; log.scrollTop = log.scrollHeight; }
  if (m.type === 'checks') { busy = false; checks(m.rows, m.title); }
  if (m.type === 'failed') { busy = false; count(); main.appendChild(note({ cloud: 'dif', text: m.text })); }
});
vscode.postMessage({ type: 'ready' });
</script></body></html>`;
}

// What makes two bills the same bill: where it comes from, as dif-engine's discover.source_key says. A bill already in the
// config is shown as connected.
function sourceKey(bill) {
  if (bill.aws_s3) return "AWS " + bill.aws_s3.replace(/\/+$/, "");
  if (bill.azure) return ["Azure", bill.azure.account, bill.azure.container, String(bill.azure.path || "").replace(/^\/+|\/+$/g, "")].join(" ");
  if (bill.bigquery) {
    const m = /^gcp_billing_export_(?:resource_)?v1_(.+)$/.exec(bill.bigquery.split(".").pop());
    return "GCP " + (m ? m[1] : bill.bigquery);
  }
  return null;
}

// What connect-stacks did, as the one line Connect shows.
function stacksLine(done) {
  const parts = [`${done.added.length} added`];
  if (done.kept.length) parts.push(`${done.kept.length} already connected`);
  if ((done.moved || []).length) parts.push(`${done.moved.join(", ")} now read from where its state moved`);
  if ((done.removed || []).length) parts.push(`${done.removed.join(", ")} removed because its folder is gone`);
  return `stacks: ${parts.join(", ")}`;
}

// The stacks the last Update left out, and why, for those still in the config: Connect may have removed one since.
function leftOut(blocks, stacks, resolve = (p) => p) {
  const roots = new Set((stacks || []).map((s) => resolve(s.root || "")));
  return ((blocks || {}).left_out || []).filter((s) => roots.has(resolve(s.root || "")));
}

module.exports = { connectPage, sourceKey, stacksLine, leftOut };
