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
open(os.path.join(repo, 'main.tf'), 'w').write(''.join('resource "aws_db_instance" "%s" {\\n}\\n' % n for n in 'abcdefg'))
config.write_json({'stacks': [{'name': 'Platform', 'root': repo}]}, 'config.json')
config.write_json({'as_of': '2026-10-31', 'source': {'currency': 'USD', 'providers': ['AWS']}}, 'facts.json')
days = {'2026-10-%02d' % d: 1.0 for d in range(18, 32)}
def block(name, now=30.0, before=30.0, **extra):
    return dict({'address': 'aws_db_instance.' + name, 'stack': 'Platform', 'key': os.path.join(repo, 'main.tf') + '::aws_db_instance::' + name,
                 'file': os.path.join(repo, 'main.tf'), 'line': 1 + 'abcdefg'.index(name) * 2, 'name': name, 'type': 'aws_db_instance', 'status': 'billed',
                 'effective_30d': now, 'prior_30d': before, 'days': days, 'lines': [],
                 'months': {'2026-%02d' % m: now for m in range(1, 11)}}, **extra)
config.write_json({'window': {'from': '2026-10-02', 'to': '2026-10-31'}, 'blocks': [block(n) for n in 'abcd'] + [
    block('e', now=412.0, before=316.0), block('f', now=0.1, before=0.6, last_day='2026-10-09'), block('g', now=0.1, before=0.5, last_day='2026-10-09')]}, 'blocks.json')
folder = os.path.join(repo, 'decisions')
base = {'who': 'Sam', 'team': 'core', 'file': 'main.tf', 'date': '2026-09-01', 'review': '2027-03-01'}
decisions.write(folder, dict(base, kind='saved', what='Data volumes from gp2 to gp3', block='aws_db_instance.a', baseline_monthly=40.0, expected_monthly=30.0,
                             instead='gp2, the setting it replaced', instead_source='Bill before the change', rejected_monthly=40.0), 'gp3 is cheaper at the same IOPS.')
decisions.write(folder, dict(base, kind='avoided', what='Use Claude Haiku 4.5 for the chat', block='aws_db_instance.b', baseline_monthly=30.0, expected_monthly=30.0,
                             instead='Claude Sonnet 4.5', instead_source='AWS price list, read Sep 1', instead_ratio=3.0, rejected_monthly=90.0), 'Haiku did fine in the evals.')
decisions.write(folder, dict(base, kind='accepted', what='Production database to Multi-AZ', block='aws_db_instance.c', baseline_monthly=15.0, expected_monthly=30.0,
                             instead='Single-AZ, the setting it replaced', instead_source='Bill before the change', rejected_monthly=15.0, why_by='dif'), 'Checkout <b>cannot</b> go down.')
decisions.write(folder, dict(base, kind='avoided', what='Run batch jobs on Spot', block='aws_db_instance.d', review='2026-10-15', baseline_monthly=30.0,
                             expected_monthly=30.0, rejected_monthly=95.0), 'Jobs retry.')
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
const still = () => run(`return { url: d ? d.URL : '(gone)', report: !!(d && d.querySelector('#s-answer')) };`);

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
check('the report drew inside the panel, with its own script', drawn && drawn.rows === 7 && drawn.actions > 0, JSON.stringify(drawn));
check('the panel marks it as in the editor, so the row buttons show', await run(`return d.documentElement.classList.contains('in-editor') && getComputedStyle(d.querySelector('.acts .btn')).display !== 'none';`));
check('every figure came from code: the strip says what decisions.json says', await run(`return [...d.querySelectorAll('.af .fig-l')].map((e) => e.textContent).join(' | ');`) === '$10.00 | ~$60.00 | +$15.00 | 3');
check('each figure says what it rests on, and none is a total', await run(`return [...d.querySelectorAll('.af .bs')].map((e) => e.textContent).join(' | ');`)
  === 'a month · on the bill | a month · estimate | a month · chosen | waiting for you');
check('the page opens on what needs a person: the heading says it first', /^3 to review: /.test(await run(`return d.querySelector('.lede').textContent;`)));
check('the first thing to review is open, with its evidence', await run(`const r = d.querySelector('#s-review details.dec'); return r.open && r.id === 'd-platform-aws-db-instance-d' && !!r.querySelector('.rec');`));
check('a decision shows a year of its cost, the decision marked', await run(`const s = d.querySelector('#d-platform-aws-db-instance-a .sp svg'); return !!s && s.querySelectorAll('circle').length === 2;`));
check('the PDF button is on the page and not on paper', await run(`return !!d.querySelector('.hd button.print');`));
check('an estimate is underlined wherever it appears', await run(`return d.querySelectorAll('.af .est').length === 1 && !!d.querySelector('#d-platform-aws-db-instance-b .dd .est');`));
check('an expired estimate is struck through', await run(`return getComputedStyle(d.querySelector('details.dec.expired .dd')).textDecorationLine === 'line-through';`));

// A row opens to its fork, drawn at the row's width.
await click('#d-platform-aws-db-instance-b > summary');
check('a row opens to its fork', await run(`return d.querySelector('#d-platform-aws-db-instance-b').open && !!d.querySelector('#d-platform-aws-db-instance-b .fk svg');`));
check('the fork says what never happened', await run(`return d.querySelector('#d-platform-aws-db-instance-b .fk .gp').textContent;`) === '~$60.00 never billed');
check('the person\'s words stay words', await run(`const w = d.querySelector('#d-platform-aws-db-instance-c'); w.open = true; return !w.querySelector('b') && w.textContent.includes('Checkout <b>cannot</b> go down.');`));

// The menu jumps within the report.
await click('.dif-rail .nav-a[href="#s-method"]');
let where = await still();
check('a rail link keeps the report in place', where.url === 'about:srcdoc' && where.report, where.url);
check('it marks the section', await run(`return d.querySelector('.dif-rail .nav-a[aria-current]')?.getAttribute('href') === '#s-method';`));
await click('.af[data-jump="s-review"]');
where = await still();
check('a figure in the strip jumps to its section and keeps the report', where.url === 'about:srcdoc' && where.report, where.url);

// Only a person's click reaches the editor, and it names the row, never a file.
const before = await sent('act');
await run(`d.querySelector('[data-act]').click(); return 1;`);
await sleep(300);
check('a click made by a script sends nothing', (await sent('act')) === before);
await inReport(`parent.postMessage({ type: 'press', act: 'decide' }, '*')`);
await sleep(300);
check('an order posted by the report itself is ignored', (await sent('act')) === before);
await click('#m-platform-aws-db-instance-e > summary');
await click('#m-platform-aws-db-instance-e .btn.pri');
const act = await run(`return (window.sent || []).filter((m) => m.type === 'act').pop() || null;`);
check("a person's click sends the action and the row", act && act.act === 'decide' && /^m-/.test(act.target) && !JSON.stringify(act).includes('/'), JSON.stringify(act));

const pdfs = await sent('pdf');
await click('.hd button.print');
check("a person's click on the page's PDF asks the editor for the PDF", (await sent('pdf')) === pdfs + 1);

for (const w of [380, 760, 1280]) {
  await width(w);
  await sleep(500);
  const fit = await run(`return { overflow: d.documentElement.scrollWidth - d.documentElement.clientWidth,
    rail: getComputedStyle(d.querySelector('.dif-rail')).display, menu: getComputedStyle(d.querySelector('.dif-menu')).display };`);
  check(`${w}px: no sideways scroll`, fit.overflow <= 1, `${fit.overflow}px`);
  check(`${w}px: ${w >= 1000 ? 'rail' : 'menu'} shows`, w >= 1000 ? fit.rail !== 'none' && fit.menu === 'none' : fit.menu !== 'none' && fit.rail === 'none');
}

// Narrow: the menu works the same way, and closes after the jump.
await width(380);
await sleep(300);
await run(`d.defaultView.scrollTo(0, 0); return 1;`);
await click('.dif-menu summary');
const last = await run(`const links = d.querySelectorAll('.dif-menu .nav-a'); return links[links.length - 1].getAttribute('href');`);
await click(`.dif-menu .nav-a[href="${last}"]`);
where = await still();
check('a menu link keeps the report in place', where.url === 'about:srcdoc' && where.report, where.url);
check('the menu closes after the jump', await run(`return !d.querySelector('.dif-menu').open && d.defaultView.scrollY > 0;`));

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
