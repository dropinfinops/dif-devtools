// The DIF panel on the right: which button, which resource, which project, a status line, the project's decisions, the chat,
// and the record card pinned between the chat and the input. It only draws what the extension sends, and a reply arrives
// here already escaped. Every figure on the card comes from code; the person types words and picks a date, nothing else.

const FIELDS = ["what", "why", "review"];

function sidePanel(nonce) {
  return `<!doctype html><html><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'nonce-${nonce}'">
<style>
:root{--coral:#E07A5F;--coral-ink:#B4553D;--amber:var(--vscode-editorWarning-foreground,#8A6516);--line:var(--vscode-panel-border,var(--vscode-widget-border,rgba(128,128,128,.3)));--soft:var(--vscode-editorWidget-background,rgba(128,128,128,.08));--dim:var(--vscode-descriptionForeground);--mono:var(--vscode-editor-font-family,ui-monospace,Menlo,monospace)}
*{box-sizing:border-box}html,body{height:100%;margin:0}
body{display:flex;flex-direction:column;padding:0;color:var(--vscode-foreground);font:var(--vscode-font-size,13px)/1.5 var(--vscode-font-family,system-ui,sans-serif)}
a{color:var(--vscode-textLink-foreground);text-decoration:none;cursor:pointer}a:hover{text-decoration:underline}
header{padding:10px 14px;border-bottom:1px solid var(--line)}
#button{display:inline-block;padding:0 7px;border-radius:9px;background:var(--coral);color:#fff;font-size:11px;font-weight:600;line-height:18px;margin-right:6px}
#resource{font-weight:600;word-break:break-all}
#project{color:var(--dim)}
#blank{color:var(--dim)}
#pline{display:flex;flex-wrap:wrap;gap:2px 10px;align-items:center;padding:6px 14px;border-bottom:1px solid var(--line);font-size:12px;color:var(--dim);background:var(--soft)}
#pline b{color:var(--vscode-foreground);font-variant-numeric:tabular-nums;font-weight:600}#pline .est{border-bottom:1px dashed var(--dim)}
#pline .mk{width:6px;height:6px;border-radius:50%;background:var(--coral);display:inline-block;margin-right:4px;vertical-align:1px}
#pline a{margin-left:auto;font-weight:600}
details#decisions{border-bottom:1px solid var(--line);padding:6px 14px;flex:none;max-height:28%;overflow:auto}
summary{cursor:pointer;color:var(--dim);font-size:12px;user-select:none}
#list{list-style:none;margin:6px 0 2px;padding:0}
#list li{padding:4px 0;border-top:1px solid var(--line)}#list li:first-child{border-top:0}
#list a{display:block;word-break:break-all}
#list .said{display:block;color:var(--dim);font-size:12px}
#list .lost{color:var(--vscode-errorForeground)}
#scroll{flex:1;min-height:60px;overflow:auto;padding:0 14px 8px}
.m{padding:10px 0;border-bottom:1px solid var(--line)}.m:last-child{border-bottom:0}
.who{font-size:11px;font-weight:700;letter-spacing:.02em;margin-bottom:2px;color:var(--dim)}
.m.dif .who{color:var(--coral)}
.m.you .body{background:var(--soft);border-radius:6px;padding:6px 10px}
.m.card{padding:4px 0 8px;border-bottom:0;font:11.5px/1.45 var(--mono);color:var(--dim)}.m.card b{color:var(--vscode-foreground);font-weight:500}.m.card .miss{color:var(--amber)}
.body p{margin:0 0 8px}.body p:last-child{margin-bottom:0}.body ul,.body ol{margin:0 0 8px;padding-left:18px}
.body code{font-family:var(--mono);background:var(--soft);padding:0 3px;border-radius:3px;font-size:.92em}
.body pre{font-family:var(--mono);font-size:12px;background:var(--soft);padding:8px;border-radius:4px;overflow:auto}
.wide{overflow-x:auto;margin:0 0 8px}table{border-collapse:collapse;font-size:12px}th,td{padding:2px 8px 2px 0;text-align:left;white-space:nowrap}th{color:var(--dim);font-weight:600}.num{text-align:right}
td:first-child{white-space:normal;word-break:break-all;min-width:110px}
#status{color:var(--dim);font-size:12px;padding:6px 0;min-height:0}#status:empty{display:none}
#status::after{content:'';display:inline-block;width:1.2em;text-align:left;animation:dots 1.2s steps(4,end) infinite}
@keyframes dots{0%{content:''}25%{content:'.'}50%{content:'..'}75%{content:'...'}}
#review{flex:none;margin:0 8px;max-height:62%;overflow:auto;padding:10px 12px;display:flex;flex-direction:column;gap:8px;border:1px solid var(--vscode-focusBorder,var(--line));border-radius:10px;background:var(--vscode-editorWidget-background,var(--vscode-sideBar-background));box-shadow:0 -4px 16px rgba(0,0,0,.08)}
#review[hidden]{display:none}
.cp-h{display:flex;align-items:center;gap:8px}
.eyebrow{font:500 10px/1.4 var(--mono);letter-spacing:.07em;text-transform:uppercase;color:var(--dim)}.eyebrow .nc{text-transform:none}
.cp-h .eyebrow{flex:1}
#close{border:0;background:none;color:var(--dim);cursor:pointer;font-size:15px;line-height:1;padding:0 2px}
#kinds{display:inline-flex;align-self:flex-start;border:1px solid var(--line);border-radius:999px;overflow:hidden}
#kinds button{background:transparent;color:var(--vscode-foreground);border:0;border-radius:0;padding:2px 11px;font-size:12px}
#kinds button.on{background:var(--vscode-button-background);color:var(--vscode-button-foreground)}
#kinds button:disabled{opacity:.4}
.fld{display:grid;grid-template-columns:62px minmax(0,1fr);gap:8px;align-items:baseline;font-size:12.5px}
.fld .eyebrow{font-size:9.5px}
input,textarea{width:100%;padding:3px 6px;border:1px solid var(--vscode-input-border,var(--line));background:var(--vscode-input-background);color:var(--vscode-input-foreground);font:inherit;border-radius:3px;outline:none;resize:vertical}
input:focus,textarea:focus{border-color:var(--vscode-focusBorder)}
.ins{background:var(--soft);border:1px dashed var(--line);border-radius:6px;padding:5px 8px;display:flex;flex-direction:column;gap:1px}
.ins .l1{display:flex;justify-content:space-between;gap:8px;font-weight:600}.ins .l2{font-size:11.5px;color:var(--dim)}.ins.none{color:var(--dim);font-weight:400}
.est{border-bottom:1px dashed var(--dim)}
#gap{color:var(--coral-ink);font-weight:600}body.vscode-dark #gap{color:#F2A98F}
.miss input,input.bad,textarea.bad,#kinds.bad{border-color:var(--amber)}
body.vscode-dark input[type=date]{color-scheme:dark}body.vscode-light input[type=date]{color-scheme:light}
#changeBox{font-size:12px}#changeBox[hidden]{display:none}
#change{margin-top:6px;font:12px/1.5 var(--mono);border:1px solid var(--line);border-radius:4px;max-height:180px;overflow:auto;white-space:pre-wrap;word-break:break-all}
#change div{padding:0 6px}#change .add{background:var(--vscode-diffEditor-insertedLineBackground,rgba(46,160,67,.2))}#change .del{background:var(--vscode-diffEditor-removedLineBackground,rgba(248,81,73,.2))}#change .same{color:var(--dim)}
#note{font-size:12px;color:var(--amber)}#note:empty{display:none}
.cp-a{display:flex;gap:8px;align-items:center;flex-wrap:wrap}
.cp-a .muted{font-size:11px;color:var(--dim);margin-left:auto;font-family:var(--mono);word-break:break-all}
button{border:0;border-radius:999px;padding:4px 14px;background:var(--vscode-button-background);color:var(--vscode-button-foreground);font:inherit;font-size:12.5px;font-weight:600;cursor:pointer}
button:hover:not(:disabled){background:var(--vscode-button-hoverBackground)}
button:disabled{opacity:.5;cursor:default}
button.quiet{background:var(--vscode-button-secondaryBackground,transparent);color:var(--vscode-button-secondaryForeground,var(--vscode-foreground))}
form{display:flex;gap:6px;padding:8px}
#q{flex:1;max-height:140px;resize:none}
#send{border-radius:3px}
</style></head><body>
<header><div id="blank">Press Why? or Decide on a block or a report row.</div><div id="named" hidden><span id="button"></span><span id="resource"></span><div id="project"></div><a id="back"></a></div></header>
<div id="pline" hidden></div>
<details id="decisions" hidden><summary id="count"></summary><ul id="list"></ul></details>
<div id="scroll"><div id="log"></div><div id="status"></div></div>
<section id="review" hidden>
<div class="cp-h"><span class="eyebrow" id="reviewing">Decision · drafted by <span class="nc">dif</span></span><button type="button" id="close" title="Close, writing nothing" aria-label="Close">×</button></div>
<div id="kinds"><button type="button" data-kind="saved" title="This lowers spend. The bill will prove it.">Saved</button><button type="button" data-kind="avoided" title="A costlier option wasn't taken. Stays a labelled estimate.">Avoided</button><button type="button" data-kind="accepted" title="This costs more, and that's a deliberate choice.">Accepted</button></div>
<div class="fld"><label class="eyebrow" for="what">What</label><input id="what" autocomplete="off"></div>
<div class="fld"><label class="eyebrow" for="why">Why</label><textarea id="why" rows="2" placeholder="Your reason, the part the bill can't show"></textarea></div>
<div class="fld"><span class="eyebrow">Instead of</span><div class="ins" id="instead"></div></div>
<div class="fld"><span class="eyebrow" id="nowLabel">Now</span><span id="now"></span></div>
<div class="fld" id="reviewRow"><label class="eyebrow" for="review_">Review</label><input id="review_" type="date"></div>
<details id="changeBox" hidden><summary>See the change to the record</summary><div id="change"></div></details>
<div id="note"></div>
<div class="cp-a"><button type="button" id="ok" disabled>Record</button><button type="button" id="cancel" class="quiet">Not a decision</button><span class="muted" id="writes"></span></div>
</section>
<form id="ask"><textarea id="q" rows="1" placeholder="Ask, or say why"></textarea><button id="send">Send</button></form>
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

function el(tag, cls, text) { const e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; }
function fields() {
  const out = { kind };
  for (const name of NAMES) out[name] = input(name).value;
  return out;
}
function setKind(value) {
  kind = value;
  for (const b of document.querySelectorAll('#kinds button')) b.classList.toggle('on', b.dataset.kind === value);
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
// saved · ~avoided · no decision · Report. Each figure as code wrote it in decisions.json.
function drawLine(m) {
  const s = m.totals;
  $('pline').hidden = !s;
  if (!s) return;
  const part = (fig, word, cls) => { const x = el('span'); const b = el('b', cls, fig); x.append(b, ' ' + word); return x; };
  const none = el('span');
  if (s.none) none.append(el('span', 'mk'));
  none.append(el('b', null, String(s.none)), ' no decision');
  const report = el('a', null, 'Decision Tracking');
  report.addEventListener('click', () => vscode.postMessage({ type: 'openReport' }));
  $('pline').replaceChildren(part(s.saved, 'saved'), part(s.avoided, 'avoided', 'est'), none, report);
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
    if (x.role === 'card') {
      const line = el('div', 'm card');
      line.append(el('b', null, x.text), ' ', el('span', x.ready ? null : 'miss', x.missing));
      return line;
    }
    const box = el('div', 'm ' + x.role);
    box.append(el('div', 'who', x.role === 'you' ? 'You' : 'dif_'));
    const body = el('div', 'body');
    body.innerHTML = x.html;
    box.append(body);
    return box;
  }));
  $('status').textContent = m.status || '';
  if (pinned) scroll.scrollTop = scroll.scrollHeight;
}
function drawFork(r) {
  const box = $('instead');
  const f = r.fork || {};
  box.classList.toggle('none', !f.instead);
  if (f.instead) {
    const l1 = el('span', 'l1');
    l1.append(el('span', null, f.instead.label), el('span', f.instead.est ? 'est' : null, f.instead.figure));
    box.replaceChildren(l1, el('span', 'l2', f.instead.source));
  } else {
    box.replaceChildren(el('span', null, f.loading ? 'Working it out…' : 'None dif can price yet'));
  }
  $('nowLabel').textContent = f.now_label || 'Now';
  const now = $('now');
  now.replaceChildren(el('span', null, f.now || ''));
  if (f.gap) {
    const gap = el('span', null, f.gap);
    gap.id = 'gap';
    now.append(' · ', gap);
  }
  const avoid = document.querySelector('#kinds [data-kind=avoided]');
  avoid.disabled = f.can_avoid === false;
  avoid.title = f.can_avoid === false ? "dif can't price another option for this block yet" : "A costlier option wasn't taken. Stays a labelled estimate.";
  $('writes').textContent = f.file ? 'Writes decisions/' + f.file : '';
}
function drawReview(m) {
  const r = m.review;
  $('review').hidden = !r;
  if (!r) { card = null; return; }
  $('reviewing').replaceChildren(...(r.reconfirm ? ['Reconfirm · pick the next review']
    : r.isNew ? ['Decision · drafted by ', el('span', 'nc', 'dif')] : ['Change this decision']));
  if (r.id !== card) {
    card = r.id;
    form = -1;
    change = r.seq;
    touched = new Set();
  }
  if (r.form !== form) {
    form = r.form;
    if (!touched.has('kind')) setKind(r.fields.kind);
    for (const name of NAMES) if (!touched.has(name)) input(name).value = r.fields[name];
  }
  drawFork(r);
  $('changeBox').hidden = r.isNew || !r.diff;
  $('change').innerHTML = r.diff || '';
  $('note').textContent = r.note || '';
  $('reviewRow').classList.toggle('miss', !input('review').value);
  for (const e of document.querySelectorAll('.bad')) e.classList.remove('bad');
  if (r.bad) (r.bad === 'kind' ? $('kinds') : input(r.bad)).classList.add('bad');
  $('ok').disabled = !r.ready || r.seq !== change || r.saving;
}
function shown(m) {
  vscode.postMessage({ type: 'shown', target: m.target ? $('button').textContent + ' · ' + $('resource').textContent + ' · ' + $('project').textContent : null,
    link: $('back').textContent, messages: $('log').querySelectorAll('.m:not(.card)').length, boundaries: document.querySelectorAll('.m .who').length, decisions: $('list').children.length,
    status: $('status').textContent, review: !$('review').hidden, ok: !$('ok').disabled, diff: $('change').textContent, note: $('note').textContent, why: input('why').value, reviewDate: input('review').value,
    kind, instead: $('instead').textContent, now: $('now').textContent, line: $('pline').textContent, cardLines: [...$('log').querySelectorAll('.m.card')].map((x) => x.textContent),
    bad: m.review ? m.review.bad || null : null, okLabel: $('ok').textContent, last: ($('log').querySelector('.m:not(.card):last-of-type') || $('log').lastElementChild || {}).textContent || '' });
}
for (const name of NAMES) input(name).addEventListener('input', () => edited(name));
for (const b of document.querySelectorAll('#kinds button')) b.addEventListener('click', () => { if (b.disabled) return; setKind(b.dataset.kind); edited('kind'); });
$('ok').addEventListener('click', () => { $('ok').disabled = true; vscode.postMessage({ type: 'reviewOk', fields: fields(), seq: change }); });
$('cancel').addEventListener('click', () => vscode.postMessage({ type: 'reviewCancel' }));
$('close').addEventListener('click', () => vscode.postMessage({ type: 'reviewCancel' }));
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
    drawHead(m); drawLine(m); drawDecisions(m); drawLog(m); drawReview(m);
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
