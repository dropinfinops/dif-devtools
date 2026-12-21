// The decisions report as the editor shows it: the real report panel (extension/panel.js) in headless Chrome, the report inside
// it from srcdoc, and clicks made the way a person makes them. The menu keeps the report in place, a row opens to its fork,
// only a person's click reaches the editor, and nothing scrolls sideways at panel, tab or browser width.
//
//   node tests/page.test.mjs [report.html]
//
// Without a path it draws a report from made-up decisions, one of each kind. Needs Node 22 or later and Chrome, Edge or Chromium.
import { spawn, spawnSync } from 'node:child_process';
import { existsSync, mkdtempSync, readFileSync, writeFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import { tmpdir } from 'node:os';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const root = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const browser = ['/Applications/Google Chrome.app/Contents/MacOS/Google Chrome', '/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge',
  '/Applications/Chromium.app/Contents/MacOS/Chromium', '/usr/bin/google-chrome', '/usr/bin/chromium'].find(existsSync);
if (!browser) { console.log('skip: no Chrome, Edge or Chromium'); process.exit(0); }

const FIXTURE = `
import json, os, sys, tempfile
home = tempfile.mkdtemp()
os.environ['DIF_HOME'] = home
sys.path.insert(0, '.')
from dif_devtools import config, decisions, report
repo = os.path.join(home, 'repo')
os.makedirs(repo)
open(os.path.join(repo, 'main.tf'), 'w').write(''.join('resource "aws_db_instance" "%s" {\\n}\\n' % n for n in 'abcdefgh'))
config.write_json({'stacks': [{'name': 'Platform', 'root': repo}]}, 'config.json')
config.write_json({'as_of': '2026-10-31', 'source': {'currency': 'USD', 'providers': ['AWS']}}, 'facts.json')
days = {'2026-10-%02d' % d: 1.0 for d in range(18, 32)}
def block(name, now=30.0, before=30.0, **extra):
    return dict({'address': 'aws_db_instance.' + name, 'stack': 'Platform', 'key': os.path.join(repo, 'main.tf') + '::aws_db_instance::' + name,
                 'file': os.path.join(repo, 'main.tf'), 'line': 1 + 'abcdefgh'.index(name) * 2, 'name': name, 'type': 'aws_db_instance', 'status': 'billed',
                 'effective_30d': now, 'prior_30d': before, 'days': days, 'lines': [],
                 'months': {'2026-%02d' % m: now for m in range(1, 11)}}, **extra)
config.write_json({'window': {'from': '2026-10-02', 'to': '2026-10-31'}, 'blocks': [block(n) for n in 'abcdh'] + [
    block('e', now=412.0, before=316.0), block('f', now=0.1, before=0.6, last_day='2026-10-09'), block('g', now=0.1, before=0.5, last_day='2026-10-09')]}, 'blocks.json')
folder = os.path.join(repo, 'decisions')
base = {'who': 'Sam', 'team': 'core', 'file': 'main.tf', 'date': '2026-09-01'}
decisions.write(folder, dict(base, kind='saved', what='Data volumes from gp2 to gp3', block='aws_db_instance.a', baseline_monthly=40.0, expected_monthly=30.0,
                             instead='gp2, the setting it replaced', instead_source='Bill before the change', rejected_monthly=40.0), 'gp3 is cheaper at the same IOPS.')
decisions.write(folder, dict(base, kind='avoided', what='Use Claude Haiku 4.5 for the chat', block='aws_db_instance.b', baseline_monthly=30.0, expected_monthly=30.0,
                             instead='Claude Sonnet 4.5', instead_source='AWS price list, read Sep 1', instead_ratio=3.0, rejected_monthly=90.0), 'Haiku did fine in the evals.')
decisions.write(folder, dict(base, kind='accepted', what='Production database to Multi-AZ', block='aws_db_instance.c', baseline_monthly=15.0, expected_monthly=30.0,
                             instead='Single-AZ, the setting it replaced', instead_source='Bill before the change', rejected_monthly=15.0, why_by='dif'), 'Checkout <b>cannot</b> go down.')
decisions.write(folder, dict(base, kind='avoided', what='Run batch jobs on Spot', block='aws_db_instance.d', baseline_monthly=30.0,
                             expected_monthly=30.0, rejected_monthly=95.0), 'Jobs retry.')
decisions.write(folder, dict(base, kind='saved', what='Drop the old queue', block='aws_sqs_queue.old', baseline_monthly=5.0, expected_monthly=0.0), 'Nothing reads it.')
decisions.write(folder, dict(base, kind='accepted', what='Keep the read replica', block='aws_db_instance.h', baseline_monthly=30.0, expected_monthly=30.0), 'Reports read from it.')
sys.stdout.write(report.render(decisions.check()))
`;
const report = process.argv[2] ? readFileSync(resolve(process.argv[2]), 'utf8')
  : spawnSync('python3', ['-c', FIXTURE], { cwd: root, encoding: 'utf8', maxBuffer: 1 << 26 }).stdout;
if (!report.includes('dif-page')) { console.log('FAIL no report to test'); process.exit(1); }

// The panel page exactly as the extension writes it, with a stand-in for the editor that keeps what the panel sends.
const { reportPanel } = createRequire(import.meta.url)(join(root, 'extension', 'panel.js'));
const folder = mkdtempSync(join(tmpdir(), 'dif-page-'));
const stand = '<script nonce="test">window.acquireVsCodeApi = () => ({ postMessage: (m) => (window.sent = window.sent || []).push(m) });</script>';
writeFileSync(join(folder, 'panel.html'), reportPanel('test').replace('<body>', '<body>' + stand));

const port = 9300 + Math.floor(Math.random() * 500);
const chrome = spawn(browser, ['--headless=new', '--disable-gpu', '--no-first-run', `--remote-debugging-port=${port}`, `--user-data-dir=${join(folder, 'profile')}`,
  '--hide-scrollbars', 'about:blank'], { stdio: 'ignore' });
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
let target;
// Chrome can answer before its page exists, so every attempt that finds none waits before the next.
for (let i = 0; i < 100 && !target; i++) {
  try { target = (await (await fetch(`http://127.0.0.1:${port}/json/list`)).json()).find((t) => t.type === 'page'); } catch { /* not listening yet */ }
  if (!target) await sleep(100);
}
if (!target) throw new Error('Chrome never opened a page');
const ws = new WebSocket(target.webSocketDebuggerUrl);
await new Promise((r) => ws.addEventListener('open', r));
let seq = 0;
const pending = new Map();
const errors = [];
const contexts = [];
ws.addEventListener('message', (m) => {
  const msg = JSON.parse(m.data);
  if (msg.method === 'Runtime.executionContextCreated') contexts.push(msg.params.context);
  if (msg.id && pending.has(msg.id)) { pending.get(msg.id)(msg); pending.delete(msg.id); }
  if (msg.method === 'Runtime.exceptionThrown') errors.push(msg.params.exceptionDetails.exception?.description || msg.params.exceptionDetails.text);
  if (msg.method === 'Runtime.consoleAPICalled' && msg.params.type === 'error') errors.push(msg.params.args.map((a) => a.value).join(' '));
});
const send = (method, params = {}) => new Promise((r) => { const id = ++seq; pending.set(id, r); ws.send(JSON.stringify({ id, method, params })); });
const run = async (expr) => {
  const out = await send('Runtime.evaluate', { expression: `(() => { const f = document.getElementById('report'); let d = null; try { d = f.contentDocument; } catch (e) {} ${expr} })()`,
    returnByValue: true, awaitPromise: true });
  if (out.result.exceptionDetails) throw new Error(out.result.exceptionDetails.exception?.description || 'evaluate failed');
  return out.result.result.value;
};
// Code run as the report's own script, in its own frame: what a script written into report.html could do.
const inReport = async (expr) => {
  const tree = (await send('Page.getFrameTree')).result.frameTree;
  const frameId = tree.childFrames[0].frame.id;
  const context = contexts.filter((c) => c.auxData && c.auxData.frameId === frameId && c.auxData.isDefault).pop();
  await send('Runtime.evaluate', { expression: expr, contextId: context.id });
};
const width = (w) => send('Emulation.setDeviceMetricsOverride', { width: w, height: 900, deviceScaleFactor: 1, mobile: false });
// A person's click: real mouse events at the element's middle, which the page sees as trusted.
const click = async (selector) => {
  const box = await run(`const e = d.querySelector(${JSON.stringify(selector)}); if (!e) return null; e.scrollIntoView({ block: 'center' });
    const r = e.getBoundingClientRect(), o = f.getBoundingClientRect(); return { x: o.left + r.left + r.width / 2, y: o.top + r.top + r.height / 2 };`);
  if (!box) throw new Error('nothing to click: ' + selector);
  for (const type of ['mousePressed', 'mouseReleased']) await send('Input.dispatchMouseEvent', { type, x: box.x, y: box.y, button: 'left', clickCount: 1 });
  await sleep(400);
};
const sent = (type) => run(`return (window.sent || []).filter((m) => m.type === ${JSON.stringify(type)}).length;`);

let failed = 0;
const check = (name, ok, detail = '') => { console.log(`${ok ? 'ok  ' : 'FAIL'} ${name}${detail ? ' — ' + detail : ''}`); if (!ok) failed++; };

await send('Runtime.enable');
await send('Page.enable');
await width(1280);
await send('Page.navigate', { url: 'file://' + join(folder, 'panel.html') });
await sleep(600);
await run(`window.postMessage({ type: 'report', html: ${JSON.stringify(report)} }, '*'); return 1;`);
await sleep(1500);

const drawn = await run(`return (window.sent || []).find((m) => m.type === 'rendered') || null;`);
check('the page drew inside the panel, with its own script', drawn && drawn.rows === 8 && drawn.actions > 0, JSON.stringify(drawn));
check('the panel marks it as in the editor, so the card buttons show', await run(`return d.documentElement.classList.contains('in-editor') && getComputedStyle(d.querySelector('.cd-foot .btn')).display !== 'none';`));
check('in the editor the file is a link to the block; on paper it is plain text', await run(`const ft = d.querySelector('#d-platform-aws-db-instance-a .cd-foot');
  return getComputedStyle(ft.querySelector('.go')).display !== 'none' && getComputedStyle(ft.querySelector('.plain')).display === 'none';`));
const lede = await run(`return d.querySelector('.lede').textContent;`);
check('one sentence: decisions first, then what they are worth, never a total', lede
  === '3 to decide. 6 decided: $10.00 a month saved, ~$125.00 avoided, $15.00 on purpose.', JSON.stringify(lede));
check('the date is said once, in the top bar', await run(`return !d.querySelector('.hd > .eyebrow');`));
check('no squares of figures', await run(`return !d.querySelector('.af, .ans');`));
check('To decide comes first, biggest change first, nothing open, one button on its face', await run(`const r = d.querySelector('#s-look .dcard');
  return r.id === 'm-platform-aws-db-instance-e' && !d.querySelector('#s-look details[open]') && [...r.querySelectorAll('.cd-foot button.btn')].map((b) => b.textContent).join() === 'Decide';`));
check('a settled card has no button on its face, and says when and where', await run(`const c = d.querySelector('#d-platform-aws-db-instance-a');
  return c.querySelectorAll('.cd-foot button.btn').length + ' ' + c.querySelector('.cd-foot .mt').innerText + ' ' + !c.querySelector('.av, .st, .qt, .rs');`), '0 Sep 1 · main.tf:1 true');
check('could have been against what is, on its face', await run(`return [...d.querySelectorAll('#d-platform-aws-db-instance-b .br .bk')].map((e) => e.textContent).join(' | ');`) === 'Could have been | What is');
check('an estimate is marked ~, and only that', await run(`const c = d.querySelector('#d-platform-aws-db-instance-b');
  return c.querySelector('.br.could .bv').textContent === '~$90.00' && getComputedStyle(c.querySelector('.br.could .bf')).outlineStyle === 'none'
    && getComputedStyle(c.querySelector('.res .est')).borderBottomStyle === 'none';`));
check('the person\'s words stay words, inside the card', await run(`const w = d.querySelector('#d-platform-aws-db-instance-c .rf .eyebrow').parentElement;
  return w.firstChild.textContent === 'Why' && !w.querySelector('b') && w.textContent.includes('Checkout <b>cannot</b> go down.');`));
check('a reason drafted by dif puts the card under To decide, in a few words', await run(`const c = d.querySelector('#s-look #d-platform-aws-db-instance-c');
  return c.querySelector('.res.attn').textContent + ' | ' + c.querySelector('.cd-foot .btn').textContent;`) === 'dif drafted this reason. Confirm or rewrite it. | Change');
check('what the bill can\'t count is folded, and How it\'s counted too', await run(`return !d.querySelector('#s-quiet details.fold').open && !d.querySelector('#s-how details.fold').open;`));
check('the PDF button is on the page', await run(`return !!d.querySelector('.hd button.print');`));

// A card opens to its evidence, with a year of the block's cost.
await click('#d-platform-aws-db-instance-a summary');
check('a card opens to its evidence, the decision first', await run(`const c = d.querySelector('#d-platform-aws-db-instance-a'); const k = [...c.querySelectorAll('.rf .eyebrow')].map((e) => e.textContent);
  return c.querySelector('details').open && k.join() === 'Why,Who,Figures,A year';`));
check('the day it was decided is said once, in the foot', await run(`const c = d.querySelector('#d-platform-aws-db-instance-a');
  return [...c.querySelectorAll('.rf')].every((f) => !f.innerText.includes('Sep 1')) && c.querySelector('.cd-foot').innerText.includes('Sep 1');`));
const basis = await run(`return [...d.querySelectorAll('#d-platform-aws-db-instance-a .rf .basis')].map((e) => e.innerText + ' [' + getComputedStyle(e).fontWeight + ' ' + getComputedStyle(e).display + ']').join(' | ');`);
check('where each figure comes from reads as plain text, one line each', basis === "Could have been: gp2, the setting it replaced, the bill before the decision [400 block] | What is: the bill, Oct 18–31, at a month's rate [400 block] | So far: $10.00 · 1 whole month since, from Oct 2026 [400 block]", basis);
check('a card with bars has no year on its face', await run(`return !d.querySelector('#d-platform-aws-db-instance-a summary .yr');`));
const yearFace = await run(`const c = d.querySelector('#d-platform-aws-db-instance-h');
  return !c.querySelector('summary .bars') && c.querySelector('summary .res-yr .res').textContent + ' ' + c.querySelectorAll('summary .yr svg circle').length;`);
check('with nothing to compare, a year of its cost is the face, beside what it is worth', yearFace === '$30.00 a month, as chosen 2', JSON.stringify(yearFace));
check('the evidence shows a year of its cost, the decision marked', await run(`const s = d.querySelector('#d-platform-aws-db-instance-a .spk svg'); return !!s && s.querySelectorAll('circle').length === 2;`));

// The filter keeps the cards that hold every word typed.
await run(`const i = d.querySelector('.flt input'); i.value = 'haiku'; i.dispatchEvent(new Event('input')); return 1;`);
check('the filter keeps only the cards that match', await run(`return [...d.querySelectorAll('.dcard')].filter((c) => !c.hidden).map((c) => c.id).join(',') + ' ' + d.querySelector('.fc').textContent;`)
  === 'd-platform-aws-db-instance-b 1 of 8');
check('a section with nothing left is hidden', await run(`return d.querySelector('#s-look').hidden && !d.querySelector('#s-log').hidden;`));
await run(`const i = d.querySelector('.flt input'); i.value = 'queue'; i.dispatchEvent(new Event('input')); return 1;`);
check('a match in a folded section opens the fold', await run(`const fd = d.querySelector('#s-quiet details.fold'); return fd.open && !fd.querySelector('.dcard').hidden;`));
await run(`const i = d.querySelector('.flt input'); i.value = 'zzz (*[\\\\'; i.dispatchEvent(new Event('input')); return 1;`);
check('nothing matched says so, whatever was typed', await run(`const n = d.querySelector('.nomatch'); return !n.hidden && n.textContent;`) === 'Nothing matches “zzz (*[\\”.');
await run(`const i = d.querySelector('.flt input'); i.value = ''; i.dispatchEvent(new Event('input')); return 1;`);
check('clearing the filter brings every card back, and folds close again', await run(`return [...d.querySelectorAll('.dcard')].every((c) => !c.hidden) && d.querySelector('.fc').textContent === ''
  && d.querySelector('.nomatch').hidden && !d.querySelector('#s-quiet details.fold').open;`));

// Only a person's click reaches the editor, and it names the card, never a file.
const before = await sent('act');
await run(`d.querySelector('[data-act]').click(); return 1;`);
await sleep(300);
check('a click made by a script sends nothing', (await sent('act')) === before);
await inReport(`parent.postMessage({ type: 'press', act: 'decide' }, '*')`);
await sleep(300);
check('an order posted by the report itself is ignored', (await sent('act')) === before);
await click('#m-platform-aws-db-instance-e .cd-foot .btn.pri');
const act = await run(`return (window.sent || []).filter((m) => m.type === 'act').pop() || null;`);
check("a person's click sends the action and the card", act && act.act === 'decide' && /^m-/.test(act.target) && !JSON.stringify(act).includes('/'), JSON.stringify(act));
await click('#d-platform-aws-db-instance-a [data-act*="copy"]');
const copied = await run(`return (window.sent || []).filter((m) => m.type === 'act').pop() || null;`);
check('Copy for review names the card, never the words', copied && copied.act === 'copy' && copied.target === 'd-platform-aws-db-instance-a' && Object.keys(copied).length === 3, JSON.stringify(copied));
await click('#d-platform-aws-db-instance-a .cd-foot .go');
const opened = await run(`return (window.sent || []).filter((m) => m.type === 'act').pop() || null;`);
check('the file in the foot opens the block', opened && opened.act === 'open' && opened.target === 'd-platform-aws-db-instance-a', JSON.stringify(opened));

const pdfs = await sent('pdf');
await click('.hd button.print');
check("a person's click on the page's PDF asks the editor for the PDF", (await sent('pdf')) === pdfs + 1);

for (const w of [380, 760, 1280]) {
  await width(w);
  await sleep(500);
  const fit = await run(`return { overflow: d.documentElement.scrollWidth - d.documentElement.clientWidth, rail: !!d.querySelector('.dif-rail'), menu: !!d.querySelector('.dif-menu') };`);
  check(`${w}px: no sideways scroll`, fit.overflow <= 1, `${fit.overflow}px`);
  check(`${w}px: one column, no section menu`, !fit.rail && !fit.menu);
}
await width(1280);

// The cost report in the same host: Report Builder's Ask buttons call window.difHost.ask(question, where, prompt).
// A stand-in page with one such button, wired the way Report Builder's app.js wires it.
const COST = `<!doctype html><html><head><title>Cost report</title></head><body><div class="asks"><button class="ask">What moved most?</button></div>
<button class="btn print">PDF</button><script>document.querySelector('.print').addEventListener('click', function () {
  if (window.difHost && typeof window.difHost.pdf === 'function') window.difHost.pdf(); else window.print(); });</script>
<script>document.querySelector('.ask').addEventListener('click', function (ev) { ev.stopPropagation();
  if (window.difHost && typeof window.difHost.ask === 'function') window.difHost.ask('What moved most?', 'the digest', 'A PROMPT FROM THE PAGE', [['Spend', '$12.00 (+5%)'], ['Line one\\nLine two', 'x'], 'junk']); });</script></body></html>`;
await width(1280);
await run(`window.postMessage({ type: 'report', html: ${JSON.stringify(COST)} }, '*'); return 1;`);
await sleep(800);
check('the cost page drew in the same host', await run(`return !!(d && d.querySelector('button.ask'));`));
await run(`d.querySelector('button.ask').click(); return 1;`);
await sleep(300);
check('an Ask clicked by a script starts no chat', (await sent('ask')) === 0);
await inReport(`window.difHost.ask('What moved most?', 'the digest', 'x')`);
await sleep(300);
check('the page calling the host by itself starts no chat', (await sent('ask')) === 0);
await click('button.ask');
const asked = await run(`return (window.sent || []).filter((m) => m.type === 'ask').pop() || null;`);
check("a person's click on Ask sends the question and where, never the page's prompt",
  asked && asked.question === 'What moved most?' && asked.where === 'the digest' && !JSON.stringify(asked).includes('PROMPT'), JSON.stringify(asked));
await run(`d.querySelector('button.print').click(); return 1;`);
await sleep(300);
await inReport(`window.difHost.pdf()`);
await sleep(300);
check('PDF clicked by a script, or called by the page itself, makes nothing', (await sent('pdf')) === pdfs + 1);
await click('button.print');
check("a person's click on PDF asks the editor for the PDF", (await sent('pdf')) === pdfs + 2);
check('the figures behind it come along, each a clean one-line pair, junk dropped',
  asked && JSON.stringify(asked.figures) === JSON.stringify([['Spend', '$12.00 (+5%)'], ['Line one Line two', 'x']]), JSON.stringify(asked && asked.figures));

check('no page errors', errors.length === 0, errors.slice(0, 3).join(' | '));
ws.close();
chrome.kill();
console.log(failed ? `${failed} failed` : 'all passed');
process.exit(failed ? 1 : 0);
