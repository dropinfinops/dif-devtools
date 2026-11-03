// The DIF panel on the right: which button, which resource, which project, the project's decisions, the chat, and the
// review card for a decision. It only draws what the extension sends, and a reply arrives here already escaped.

const FIELDS = ["what", "why", "expected", "rejected", "review"];

function sidePanel(nonce) {
  return `<!doctype html><html><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'nonce-${nonce}'">
<style>
:root{--coral:#E07A5F;--line:var(--vscode-panel-border,var(--vscode-widget-border,rgba(128,128,128,.3)));--soft:var(--vscode-editorWidget-background,rgba(128,128,128,.08));--dim:var(--vscode-descriptionForeground)}
*{box-sizing:border-box}html,body{height:100%;margin:0}
body{display:flex;flex-direction:column;padding:0;color:var(--vscode-foreground);font:var(--vscode-font-size,13px)/1.5 var(--vscode-font-family,system-ui,sans-serif)}
a{color:var(--vscode-textLink-foreground);text-decoration:none;cursor:pointer}a:hover{text-decoration:underline}
header{padding:10px 14px;border-bottom:1px solid var(--line)}
#button{display:inline-block;padding:0 7px;border-radius:9px;background:var(--coral);color:#fff;font-size:11px;font-weight:600;line-height:18px;margin-right:6px}
#resource{font-weight:600;word-break:break-all}
#project{color:var(--dim)}
#blank{color:var(--dim)}
details{border-bottom:1px solid var(--line);padding:6px 14px;flex:none;max-height:32%;overflow:auto}
summary{cursor:pointer;color:var(--dim);font-size:12px;user-select:none}
#list{list-style:none;margin:6px 0 2px;padding:0}
#list li{padding:4px 0;border-top:1px solid var(--line)}#list li:first-child{border-top:0}
#list a{display:block;word-break:break-all}
#list .said{display:block;color:var(--dim);font-size:12px}
#list .lost{color:var(--vscode-errorForeground)}
#scroll{flex:1;min-height:0;overflow:auto;padding:0 14px 8px}
.m{padding:10px 0;border-bottom:1px solid var(--line)}.m:last-child{border-bottom:0}
.who{font-size:11px;font-weight:700;letter-spacing:.02em;margin-bottom:2px;color:var(--dim)}
.m.dif .who{color:var(--coral)}
.m.you .body{background:var(--soft);border-radius:6px;padding:6px 10px}
.body p{margin:0 0 8px}.body p:last-child{margin-bottom:0}.body ul,.body ol{margin:0 0 8px;padding-left:18px}
.body code{font-family:var(--vscode-editor-font-family,monospace);background:var(--soft);padding:0 3px;border-radius:3px;font-size:.92em}
.body pre{font-family:var(--vscode-editor-font-family,monospace);font-size:12px;background:var(--soft);padding:8px;border-radius:4px;overflow:auto}
.wide{overflow-x:auto;margin:0 0 8px}table{border-collapse:collapse;font-size:12px}th,td{padding:2px 8px 2px 0;text-align:left;white-space:nowrap}th{color:var(--dim);font-weight:600}.num{text-align:right}
td:first-child{white-space:normal;word-break:break-all;min-width:110px}
#status{color:var(--dim);font-size:12px;padding:6px 0;min-height:0}#status:empty{display:none}
#status::after{content:'';display:inline-block;width:1.2em;text-align:left;animation:dots 1.2s steps(4,end) infinite}
@keyframes dots{0%{content:''}25%{content:'.'}50%{content:'..'}75%{content:'...'}}
#review{margin:10px 0;padding:10px;border:1px solid var(--coral);border-radius:6px}
#review h2{font-size:12px;margin:0 0 8px;font-weight:700}
label{display:block;font-size:12px;color:var(--dim);margin:8px 0 2px}
input,textarea{width:100%;padding:4px 6px;border:1px solid var(--vscode-input-border,var(--line));background:var(--vscode-input-background);color:var(--vscode-input-foreground);font:inherit;border-radius:3px;outline:none;resize:vertical}
input:focus,textarea:focus{border-color:var(--vscode-focusBorder)}
#kinds{display:flex;gap:4px}
#kinds button{flex:1;background:transparent;color:var(--vscode-foreground);border:1px solid var(--line)}
#kinds button.on{background:var(--coral);border-color:var(--coral);color:#fff}
#money{display:flex;gap:8px}#money>div{flex:1;min-width:0}
#change{margin-top:10px;font:12px/1.5 var(--vscode-editor-font-family,monospace);border:1px solid var(--line);border-radius:4px;max-height:220px;overflow:auto;white-space:pre-wrap;word-break:break-all}
#change:empty{display:none}
#change div{padding:0 6px}#change .add{background:var(--vscode-diffEditor-insertedLineBackground,rgba(46,160,67,.2))}#change .del{background:var(--vscode-diffEditor-removedLineBackground,rgba(248,81,73,.2))}#change .same{color:var(--dim)}
#note{font-size:12px;color:var(--vscode-editorWarning-foreground,#cca700);margin-top:8px}#note:empty{display:none}
input.bad,textarea.bad,#kinds.bad button{border-color:var(--vscode-editorWarning-foreground,#cca700)}
body.vscode-dark input[type=date]{color-scheme:dark}body.vscode-light input[type=date]{color-scheme:light}
#actions{display:flex;gap:6px;margin-top:10px}
button{border:0;border-radius:3px;padding:4px 12px;background:var(--vscode-button-background);color:var(--vscode-button-foreground);font:inherit;cursor:pointer}
button:hover:not(:disabled){background:var(--vscode-button-hoverBackground)}
button:disabled{opacity:.5;cursor:default}
button.quiet{background:var(--vscode-button-secondaryBackground,transparent);color:var(--vscode-button-secondaryForeground,var(--vscode-foreground))}
form{display:flex;gap:6px;padding:8px 14px 12px;border-top:1px solid var(--line)}
#q{flex:1;max-height:140px;resize:none}
</style></head><body>
<header><div id="blank">Press Why? on a block or a report row.</div><div id="named" hidden><span id="button"></span><span id="resource"></span><div id="project"></div><a id="back"></a></div></header>
<details id="decisions" open hidden><summary id="count"></summary><ul id="list"></ul></details>
<div id="scroll"><div id="log"></div><div id="status"></div>
<section id="review" hidden><h2 id="reviewing"></h2>
<label>Kind</label><div id="kinds"><button type="button" data-kind="saved" title="This lowers spend. The bill will prove it.">Saved</button><button type="button" data-kind="avoided" title="You rejected a costlier option. Stays a labelled estimate.">Avoided</button><button type="button" data-kind="accepted" title="This costs more, and that's a deliberate choice.">Accepted</button></div>
<label for="what">What</label><input id="what" autocomplete="off">
<label for="why">Why, the part the bill can't show</label><textarea id="why" rows="3"></textarea>
<div id="money"><div><label for="expected">Expected a month</label><input id="expected" autocomplete="off" inputmode="decimal"></div><div id="rejectedBox"><label for="rejected">Rejected option a month</label><input id="rejected" autocomplete="off" inputmode="decimal"></div></div>
<label for="review_">Review date</label><input id="review_" type="date">
<div id="change"></div><div id="note"></div>
<div id="actions"><button type="button" id="ok" disabled>Record decision</button><button type="button" id="cancel" class="quiet">Cancel</button></div>
</section></div>
<form id="ask"><textarea id="q" rows="1" placeholder="Ask, or say record this"></textarea><button id="send">Send</button></form>
<script nonce="${nonce}">
const vscode = acquireVsCodeApi();
const $ = (id) => document.getElementById(id);
const input = (name) => $(name === 'review' ? 'review_' : name);
const NAMES = ${JSON.stringify(FIELDS)};
let state = { busy: false };
let kind = '';
let card = null;    // which review is on screen
let form = -1;      // which version of its fields
let change = 0;     // how many edits the person has made
let touched = new Set();
let timer = null;

function fields() {
  const out = { kind };
  for (const name of NAMES) out[name] = input(name).value;
  return out;
}
function setKind(value) {
  kind = value;
  for (const b of document.querySelectorAll('#kinds button')) b.classList.toggle('on', b.dataset.kind === value);
  $('rejectedBox').hidden = value !== 'avoided';
}
function edited(name) {
  touched.add(name);
  change += 1;
  $('ok').disabled = true;
  clearTimeout(timer);
  const seq = change;
  timer = setTimeout(() => vscode.postMessage({ type: 'reviewChange', fields: fields(), touched: [...touched], seq }), 200);
}
function drawHead(m) {
  $('blank').hidden = Boolean(m.target);
  $('named').hidden = !m.target;
  if (m.target) {
    $('button').textContent = m.target.button;
    $('resource').textContent = m.target.resource;
    $('project').textContent = m.target.project;
    $('back').textContent = m.link ? m.link.label : '';
    $('back').hidden = !m.link;
  }
}
function drawDecisions(m) {
  $('decisions').hidden = !m.decisions.length;
  $('count').textContent = m.scope + ' (' + m.decisions.length + ')';
  $('list').replaceChildren(...m.decisions.map((d) => {
    const li = document.createElement('li');
    const a = document.createElement('a');
    a.textContent = d.block;
    a.title = d.what || '';
    a.addEventListener('click', () => vscode.postMessage({ type: 'jump', key: d.key, path: d.path, found: d.found }));
    const said = document.createElement('span');
    said.className = 'said' + (d.found ? '' : ' lost');
    said.textContent = d.label;
    li.append(a, said);
    return li;
  }));
}
function drawLog(m) {
  const scroll = $('scroll');
  const pinned = scroll.scrollHeight - scroll.scrollTop - scroll.clientHeight < 40;
  $('log').replaceChildren(...m.messages.map((x) => {
    const box = document.createElement('div');
    box.className = 'm ' + x.role;
    const who = document.createElement('div');
    who.className = 'who';
    who.textContent = x.role === 'you' ? 'You' : 'dif_';
    const body = document.createElement('div');
    body.className = 'body';
    body.innerHTML = x.html;
    box.append(who, body);
    return box;
  }));
  $('status').textContent = m.status || '';
  if (pinned) scroll.scrollTop = scroll.scrollHeight;
}
function drawReview(m) {
  const r = m.review;
  $('review').hidden = !r;
  if (!r) { card = null; return; }
  $('reviewing').textContent = r.isNew ? 'New decision, review before it is written' : 'Update to this decision, review the change';
  if (r.id !== card) {
    card = r.id;
    form = -1;
    change = r.seq;
    touched = new Set();
    $('review').scrollIntoView({ block: 'start' });
  }
  if (r.form !== form) {
    form = r.form;
    if (!touched.has('kind')) setKind(r.fields.kind);
    for (const name of NAMES) if (!touched.has(name)) input(name).value = r.fields[name];
  }
  $('change').innerHTML = r.diff || '';
  $('note').textContent = r.note || '';
  for (const el of document.querySelectorAll('.bad')) el.classList.remove('bad');
  if (r.bad) (r.bad === 'kind' ? $('kinds') : input(r.bad)).classList.add('bad');
  $('ok').disabled = !r.ready || r.seq !== change || r.saving;
}
function shown(m) {
  vscode.postMessage({ type: 'shown', target: m.target ? $('button').textContent + ' · ' + $('resource').textContent + ' · ' + $('project').textContent : null,
    link: $('back').textContent, messages: $('log').children.length, boundaries: document.querySelectorAll('.m .who').length, decisions: $('list').children.length,
    status: $('status').textContent, review: !$('review').hidden, ok: !$('ok').disabled, diff: $('change').textContent, note: $('note').textContent, expected: input('expected').value, why: input('why').value, reviewDate: input('review').value,
    bad: m.review ? m.review.bad || null : null, okLabel: $('ok').textContent, last: ($('log').lastElementChild || {}).textContent || '' });
}
for (const name of NAMES) input(name).addEventListener('input', () => edited(name));
for (const b of document.querySelectorAll('#kinds button')) b.addEventListener('click', () => { setKind(b.dataset.kind); edited('kind'); });
$('ok').addEventListener('click', () => { $('ok').disabled = true; vscode.postMessage({ type: 'reviewOk', fields: fields(), seq: change }); });
$('cancel').addEventListener('click', () => vscode.postMessage({ type: 'reviewCancel' }));
$('back').addEventListener('click', () => vscode.postMessage({ type: 'back' }));
function submit() {
  const text = $('q').value.trim();
  if (!text || state.busy) return;
  $('q').value = '';
  $('q').style.height = '';
  vscode.postMessage({ type: 'ask', text });
}
$('ask').addEventListener('submit', (e) => { e.preventDefault(); submit(); });
$('q').addEventListener('keydown', (e) => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); submit(); } });
$('q').addEventListener('input', () => { $('q').style.height = ''; $('q').style.height = $('q').scrollHeight + 2 + 'px'; });
window.addEventListener('message', (e) => {
  const m = e.data;
  if (m.type === 'state') {
    state = m;
    $('send').disabled = m.busy;
    drawHead(m); drawDecisions(m); drawLog(m); drawReview(m);
    shown(m);
  }
  if (m.type === 'focus') $('q').focus();
  if (m.type === 'test') {
    if (m.field) { input(m.field).value = m.value; input(m.field).dispatchEvent(new Event('input')); }
    if (m.kind) document.querySelector('[data-kind=' + m.kind + ']').click();
    if (m.press) $(m.press).click();
    if (m.ask) { $('q').value = m.ask; submit(); }
  }
});
vscode.postMessage({ type: 'ready' });
</script></body></html>`;
}

module.exports = { sidePanel };
