// The Connect page as the editor shows it (extension/connect.js), in headless Chrome: what's found is drawn as text, the
// worthwhile things are ticked, one person's click sends the ticked ones, and Check setup lays out each row with its fix.
//
//   node tests/connect.test.mjs
//
// Needs Node 22 or later and Chrome, Edge or Chromium.
import { spawn } from 'node:child_process';
import { existsSync, mkdtempSync, writeFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import { tmpdir } from 'node:os';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const root = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const browser = ['/Applications/Google Chrome.app/Contents/MacOS/Google Chrome', '/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge',
  '/Applications/Chromium.app/Contents/MacOS/Chromium', '/usr/bin/google-chrome', '/usr/bin/chromium'].find(existsSync);
if (!browser) { console.log('skip: no Chrome, Edge or Chromium'); process.exit(0); }

const { connectPage, sourceKey, stacksLine, leftOut } = createRequire(import.meta.url)(join(root, 'extension', 'connect.js'));
const folder = mkdtempSync(join(tmpdir(), 'dif-connect-'));
const stand = '<script nonce="test">window.acquireVsCodeApi = () => ({ postMessage: (m) => (window.sent = window.sent || []).push(m) });</script>';
writeFileSync(join(folder, 'connect.html'), connectPage('test').replace('<body>', '<body>' + stand));

const port = 9800 + Math.floor(Math.random() * 150);
const chrome = spawn(browser, ['--headless=new', '--disable-gpu', '--no-first-run', `--remote-debugging-port=${port}`, `--user-data-dir=${join(folder, 'profile')}`,
  'about:blank'], { stdio: 'ignore' });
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
ws.addEventListener('message', (m) => {
  const msg = JSON.parse(m.data);
  if (msg.id && pending.has(msg.id)) { pending.get(msg.id)(msg); pending.delete(msg.id); }
  if (msg.method === 'Runtime.exceptionThrown') errors.push(msg.params.exceptionDetails.exception?.description || msg.params.exceptionDetails.text);
});
const send = (method, params = {}) => new Promise((r) => { const id = ++seq; pending.set(id, r); ws.send(JSON.stringify({ id, method, params })); });
const run = async (expr) => {
  const out = await send('Runtime.evaluate', { expression: `(() => { ${expr} })()`, returnByValue: true, awaitPromise: true });
  if (out.result.exceptionDetails) throw new Error(out.result.exceptionDetails.exception?.description || 'evaluate failed');
  return out.result.result.value;
};
const click = async (selector) => {
  const box = await run(`const e = document.querySelector(${JSON.stringify(selector)}); if (!e) return null; e.scrollIntoView({ block: "center" }); const r = e.getBoundingClientRect();
    return { x: r.left + r.width / 2, y: r.top + r.height / 2 };`);
  if (!box) throw new Error('nothing to click: ' + selector);
  for (const type of ['mousePressed', 'mouseReleased']) await send('Input.dispatchMouseEvent', { type, x: box.x, y: box.y, button: 'left', clickCount: 1 });
  await sleep(200);
};
let failed = 0;
const check = (name, ok, detail = '') => { console.log(`${ok ? 'ok  ' : 'FAIL'} ${name}${detail ? ' — ' + detail : ''}`); if (!ok) failed++; };

await send('Runtime.enable');
await send('Page.navigate', { url: 'file://' + join(folder, 'connect.html') });
await sleep(500);
check('the page asks the editor to look as soon as it opens', await run(`return (window.sent || []).some((m) => m.type === 'ready');`));

const found = {
  type: 'found',
  bills: [
    { name: 'AWS 9012', about: 'export focus, parquet, read with profile billing', aws_s3: 's3://b/p/focus/data/', known: true },
    { name: 'Azure <img src=x onerror="window.pwned=1">', about: 'no run yet', azure: { account: 'st' }, waiting: true },
  ],
  notes: [{ cloud: 'GCP', text: 'No BigQuery billing export visible.', fix: 'Turn it on in the console: https://console.cloud.google.com/billing then press Find.' }],
  stacks: [
    { name: 'web', root: '/r/web', s3_state: 's3://tf/web.tfstate', profile: 'billing', resources: null },
    { name: 'empty', root: '/r/empty', state: 'terraform.tfstate', resources: 0 },
    { name: 'db', root: '/r/db', state: 'terraform.tfstate', resources: 12 },
  ],
  stackNotes: ['/r/gcs: its state is in a gcs backend, which dif can\'t read yet.'],
};
await run(`window.postMessage(${JSON.stringify(found)}, '*'); return 1;`);
await sleep(300);
check('a name from a cloud is drawn as text, never run', await run(`return !window.pwned && !document.querySelector('#main img') &&
  document.body.textContent.includes('Azure <img src=x');`));
check('every bill is ticked, and a known one says connected', await run(`const b = [...document.querySelectorAll('input[data-kind=bill]')];
  return b.length === 2 && b.every((x) => x.checked) && document.body.textContent.includes('connected');`));
check('a stack with resources or remote state is ticked; an empty one is not', JSON.stringify(await run(`return [...document.querySelectorAll('input[data-kind=stack]')].map((x) => x.checked);`)) === '[true,false,true]');
check('a fix\'s link is offered, and opening it is the editor\'s job', await run(`return document.querySelectorAll('.note a').length === 1;`));
await click('.note a');
check('clicking the link sends only its https address', JSON.stringify(await run(`return (window.sent || []).filter((m) => m.type === 'link');`)) ===
  JSON.stringify([{ type: 'link', url: 'https://console.cloud.google.com/billing' }]));

await click('input[data-kind=bill][data-i="1"]');
await click('#go');
const connect = await run(`return (window.sent || []).filter((m) => m.type === 'connect');`);
check('one click sends the ticked bills and stacks, by position', JSON.stringify(connect) === JSON.stringify([{ type: 'connect', bills: [0], stacks: [0, 2] }]), JSON.stringify(connect));
check('the button waits while connecting', await run(`return document.getElementById('go').disabled;`));

await run(`window.postMessage({ type: 'progress', text: 'pulling AWS 9012' }, '*'); return 1;`);
await run(`window.postMessage({ type: 'checks', title: 'Connected. Both reports are open', rows: [
  { area: 'Runs on', name: 'Python', ok: true, text: '3.13.18' },
  { area: 'Bills', name: 'AWS 9012', ok: false, text: 'last pull failed', fix: 'The AWS sign-in has expired. Sign in again: aws sso login' },
  { area: 'Bills', name: 'Azure e', ok: null, text: 'the export hasn\\'t delivered a run yet' }] }, '*'); return 1;`);
await sleep(300);
check('Check setup shows each row with its mark and its fix', await run(`const t = document.body.textContent;
  return document.getElementById('title').textContent === 'Connected. Both reports are open' && document.querySelectorAll('td.mk.ok').length === 1 &&
    document.querySelectorAll('td.mk.no').length === 1 && document.querySelectorAll('td.mk.wait').length === 1 && t.includes('aws sso login');`));
check('what Update said stays visible', await run(`return document.getElementById('log').textContent.includes('pulling AWS 9012');`));
await run(`window.postMessage({ type: 'finding', folders: ['web'] }, '*'); return 1;`);
await sleep(200);
check('Connect more after Check setup brings back Connect\'s own title and line', await run(`return document.getElementById('title').textContent ===
  'Connect your clouds' && document.getElementById('lede').textContent === 'Read-only, with the sign-ins already on this machine. Nothing leaves it.';`));

check('a bill matches one already connected by where it comes from, not its name', sourceKey({ aws_s3: 's3://b/p/n/data/' }) === sourceKey({ aws_s3: 's3://b/p/n/data' }) &&
  sourceKey({ bigquery: 'p.d.gcp_billing_export_v1_ABC' }) === sourceKey({ bigquery: 'q.e.gcp_billing_export_resource_v1_ABC' }));
check('Connect says which stack moved and which was removed', stacksLine({ added: ['azure'], kept: ['web', 'db'], moved: ['Web'], removed: ['azure'] }) ===
  'stacks: 1 added, 2 already connected, Web now read from where its state moved, azure removed because its folder is gone');
check('Update names only the left-out stacks still connected', leftOut({ left_out: [{ name: 'a', root: '/x' }, { name: 'b', root: '/y' }] },
  [{ root: '/y' }]).map((s) => s.name).join() === 'b' && leftOut(null, []).length === 0);
const page = 'https://docs.aws.amazon.com/cli/latest/userguide/getting-started-install.html';
const windows = { type: 'found', bills: [], stacks: [], stackNotes: [], notes: [{ cloud: 'AWS', text: 'The AWS CLI isn\'t installed.',
  fix: `Install it from ${page} or in PowerShell:\nirm https://awscli.amazonaws.com/v2/install.ps1 | iex\n$env:Path += ";$env:LOCALAPPDATA\\Programs\\Amazon\\AWSCLIV2"\naws configure\nthen press Look again.` }] };
await run(`window.postMessage(${JSON.stringify(windows)}, '*'); return 1;`);
await sleep(300);
check('Windows PowerShell lines show one per line, and only the install page is a link', await run(`const fix = document.querySelector('.note .fix');
  const links = [...fix.querySelectorAll('a')].map((a) => a.textContent);
  const lines = fix.innerText.split('\\n');
  return links.length === 1 && links[0] === ${JSON.stringify(page)} && lines.includes('irm https://awscli.amazonaws.com/v2/install.ps1 | iex') &&
    lines.includes('aws configure');`));
check('no errors on the page', errors.length === 0, errors.join(' | '));

chrome.kill();
ws.close();
console.log(failed ? `${failed} failed` : 'all passed');
process.exit(failed ? 1 : 0);
