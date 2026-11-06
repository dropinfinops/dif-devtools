// The README's pictures, from a clean install's made-up sample bills (extension/test/fixture-home.py), drawn in headless
// Chrome: Your Cloud Cost Report, Decision Tracking, Connect, Check setup and the DIF panel (in VS Code's light colours).
// Nothing in them is a real bill or account.
//
//   node scripts/screenshots.mjs <sample DIF folder, after an Update> [out folder, default docs/images]
import { spawn } from 'node:child_process';
import { existsSync, mkdirSync, mkdtempSync, readFileSync, writeFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import { tmpdir } from 'node:os';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const root = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const home = resolve(process.argv[2] || '');
const out = resolve(process.argv[3] || join(root, 'docs', 'images'));
if (!existsSync(join(home, 'report', 'report.html'))) { console.error('usage: node scripts/screenshots.mjs <sample DIF folder after an Update> [out]'); process.exit(2); }
mkdirSync(out, { recursive: true });
const browser = ['/Applications/Google Chrome.app/Contents/MacOS/Google Chrome', '/usr/bin/google-chrome', '/usr/bin/chromium'].find(existsSync);
const req = createRequire(import.meta.url);
const { connectPage } = req(join(root, 'extension', 'connect.js'));
const { sidePanel } = req(join(root, 'extension', 'sidepanel.js'));

const tmp = mkdtempSync(join(tmpdir(), 'dif-shots-'));
const stand = '<script nonce="shot">window.acquireVsCodeApi = () => ({ postMessage: () => {} });</script>';
// VS Code's light theme, for the variables the panel uses.
const panelHtml = sidePanel('shot');
const vars = [...new Set(panelHtml.match(/--vscode-[A-Za-z0-9.-]+/g) || [])].map((v) => {
  const value = /font-family/.test(v) ? '-apple-system, "Segoe UI", sans-serif' : /font-size/.test(v) ? '13px'
    : /button-background|focusBorder|textLink|progressBar/.test(v) ? '#005fb8' : /button-foreground/.test(v) ? '#ffffff'
    : /border|widget-shadow/.test(v) ? '#e5e5e5' : /description|disabled|placeholder/.test(v) ? '#717171'
    : /background/.test(v) ? '#f8f8f8' : '#3b3b3b';
  return `${v}:${value}`;
}).join(';');
writeFileSync(join(tmp, 'panel.html'), panelHtml.replace('<body>', `<body style="${vars}">${stand}`).replace('<html', `<html style="${vars}"`));
writeFileSync(join(tmp, 'connect.html'), connectPage('shot').replace('<body>', '<body>' + stand));

const port = 9700 + Math.floor(Math.random() * 200);
const chrome = spawn(browser, ['--headless=new', '--disable-gpu', '--no-first-run', '--use-mock-keychain', '--password-store=basic',
  `--remote-debugging-port=${port}`, `--user-data-dir=${join(tmp, 'profile')}`, '--hide-scrollbars', 'about:blank'], { stdio: 'ignore' });
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
let target;
for (let i = 0; i < 100 && !target; i++) {
  try { target = (await (await fetch(`http://127.0.0.1:${port}/json/list`)).json()).find((t) => t.type === 'page'); } catch { /* not yet */ }
  if (!target) await sleep(100);
}
const ws = new WebSocket(target.webSocketDebuggerUrl);
await new Promise((r) => ws.addEventListener('open', r));
let seq = 0;
const send = (method, params = {}) => new Promise((r) => {
  const id = ++seq;
  const on = (e) => { const m = JSON.parse(e.data); if (m.id === id) { ws.removeEventListener('message', on); r(m.result); } };
  ws.addEventListener('message', on);
  ws.send(JSON.stringify({ id, method, params }));
});
const run = (js) => send('Runtime.evaluate', { expression: js, awaitPromise: true });

async function shot(name, url, width, height, before) {
  await send('Emulation.setDeviceMetricsOverride', { width, height, deviceScaleFactor: 2, mobile: false });
  await send('Page.navigate', { url });
  await sleep(1500);
  if (before) { await run(before); await sleep(600); }
  const { data } = await send('Page.captureScreenshot', { format: 'png' });
  writeFileSync(join(out, name), Buffer.from(data, 'base64'));
  console.log(`wrote ${join(out, name)}`);
}

const found = { type: 'found',
  bills: [{ name: 'AWS 1111', about: 'export focus, parquet, read with profile prod', aws_s3: 's3://billing/focus/data/' },
          { name: 'Azure focus-cost', about: 'FOCUS export to storage billing, last run succeeded', azure: { account: 'billing' } },
          { name: 'GCP shop-prod', about: 'with resource ids, 6,284 rows', bigquery: 'shop-prod.billing.gcp_billing_export_resource_v1_X' }],
  notes: [], stacks: [{ name: 'platform', root: '/repos/platform', state: 'terraform.tfstate', resources: 42 }], stackNotes: [] };
const checks = { type: 'checks', title: 'Connected. Decision Tracking and Your Cloud Cost Report are open', rows: [
  { area: 'Runs on', name: 'DIF DevTools', ok: true, text: '0.7.1, Python and DuckDB carried in the extension' },
  { area: 'Sign-ins', name: 'AWS profile prod', ok: true, text: 'signed in, account 111111111111' },
  { area: 'Sign-ins', name: 'Azure', ok: true, text: 'signed in as you@example.com' },
  { area: 'Sign-ins', name: 'GCP', ok: false, text: 'not signed in', fix: 'Sign in: gcloud auth login' },
  { area: 'Bills', name: 'AWS 1111', ok: true, text: '2025-07 to 2026-11' },
  { area: 'Bills', name: 'Azure focus-cost', ok: true, text: '2026-10 to 2026-11, read 2 month(s), each from its newest run' },
  { area: 'Stacks', name: 'platform', ok: true, text: '/repos/platform/terraform.tfstate' }] };
const state = { type: 'state', target: { button: 'Why?', resource: 'aws_nat_gateway.egress', project: 'platform / main.tf:5' }, busy: false, status: '',
  scope: 'Decisions in platform', decisions: [], totals: { saved: '$0', avoided: '~$0', none: 1 }, review: null,
  messages: [{ role: 'you', html: '<p>Why?</p>' },
    { role: 'dif', html: '<p>The NAT gateway doubled from <b>$1.08</b> to <b>$2.16</b> a day on Oct 7, and nothing was recorded for it. The bill shows the same 24 hours a day at twice the rate. Why isn\'t on the bill: if it was on purpose, press <b>Decide</b> and record it.</p>' }] };

await shot('cost-report.png', 'file://' + join(home, 'report', 'report.html') + '#g=month&n=12', 1280, 1000);
await shot('decision-tracking.png', 'file://' + join(home, 'report.html'), 1280, 820);
await shot('connect.png', 'file://' + join(tmp, 'connect.html'), 760, 620, `window.postMessage(${JSON.stringify(found)}, '*'); 1`);
await shot('check-setup.png', 'file://' + join(tmp, 'connect.html'), 760, 560, `window.postMessage(${JSON.stringify(checks)}, '*'); 1`);
await shot('panel.png', 'file://' + join(tmp, 'panel.html'), 420, 640, `window.postMessage(${JSON.stringify(state)}, '*'); 1`);
ws.close();
chrome.kill();
