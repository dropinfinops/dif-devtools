// The report as the editor shows it: the real report panel (extension/panel.js) in headless Chrome, the report inside it from
// srcdoc, and clicks made the way a person makes them. The menu keeps the report in place, quiet rows open, only a person's click
// sends a Why?, and nothing scrolls sideways at panel, tab or browser width.
//
//   node tests/page.test.mjs [report.html]
//
// Without a path it draws a report from the unit tests' made-up bill. Needs Node 22 or later and Chrome, Edge or Chromium.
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
import json, sys
sys.path.insert(0, 'tests')
import test_devtools as t
from dif_devtools import report
spec = json.load(open('dif_devtools/assets/report.spec.json'))
spec['title'] = 'Cloud spend'
spec['sections'] = [s for s in spec['sections'] if not s.get('by', '').startswith('tag:')]
decided = {'records': [{'kind': 'accepted', 'what': 'Keep it', 'why': 'Needed for launch', 'team': 'web', 'status': 'Not on the bill yet',
                        'expected_monthly': 0.0, 'actual_monthly': None}], 'totals': {}}
sys.stdout.write(report.render(t.document(), spec, t.TEAMS, decided))
`;
const report = process.argv[2] ? readFileSync(resolve(process.argv[2]), 'utf8')
  : spawnSync('python3', ['-c', FIXTURE], { cwd: root, encoding: 'utf8', maxBuffer: 1 << 26 }).stdout;
if (!report.includes('dif-charts')) { console.log('FAIL no report to test'); process.exit(1); }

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
for (let i = 0; i < 50 && !target; i++) {
  try { target = (await (await fetch(`http://127.0.0.1:${port}/json/list`)).json()).find((t) => t.type === 'page'); } catch { await sleep(100); }
}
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
const still = () => run(`return { url: d ? d.URL : '(gone)', report: !!(d && d.querySelector('.digest')) };`);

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
check('the report drew inside the panel, with its own script', drawn && drawn.charts > 0 && drawn.charts === drawn.plots, JSON.stringify(drawn));
check('the panel marks it as in the editor, so Why? shows', await run(`return d.documentElement.classList.contains('in-editor') && getComputedStyle(d.querySelector('.go')).display !== 'none';`));

// The menu jumps within the report, and opens a quiet row it points to.
const quiet = await run(`const q = d.querySelector('details.quiet'); return q ? q.id : null;`);
await click(`.dif-rail .nav-a[href="#${quiet}"]`);
let where = await still();
check('a rail link keeps the report in place', where.url === 'about:srcdoc' && where.report, where.url);
check('it opens the quiet row and marks it', await run(`return d.getElementById(${JSON.stringify(quiet)}).open && d.querySelector('.dif-rail .nav-a[aria-current]')?.getAttribute('href') === '#${quiet}';`));

// Only a person's click asks the agent.
const before = await sent('why');
await run(`d.querySelector('.go[data-why]').click(); return 1;`);
await sleep(300);
check('a click made by a script sends nothing', (await sent('why')) === before);
await inReport(`parent.postMessage({ type: 'pressWhy' }, '*')`);
await sleep(300);
check('an order posted by the report itself is ignored', (await sent('why')) === before);
await click('.go[data-why]');
const why = await run(`return (window.sent || []).filter((m) => m.type === 'why').pop() || null;`);
check("a person's click sends the row", why && why.row && why.row.label && why.row.source, JSON.stringify(why && why.row));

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

check('no page errors', errors.length === 0, errors.slice(0, 3).join(' | '));
ws.close();
chrome.kill();
console.log(failed ? `${failed} failed` : 'all passed');
process.exit(failed ? 1 : 0);
