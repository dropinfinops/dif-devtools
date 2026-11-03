// The report panel: the report itself, unchanged and script-free in a sandboxed frame. Chat about it is in the DIF panel on the right.

function reportPanel(nonce) {
  return `<!doctype html><html><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; font-src data:; img-src data:; script-src 'nonce-${nonce}'; frame-src 'self' about: data:">
<style>
*{box-sizing:border-box}html,body{height:100%;margin:0}
body{background:#FAF6F1}
iframe{display:block;width:100%;height:100%;border:0;background:#FAF6F1}
</style></head><body>
<iframe id="report" sandbox="allow-same-origin" title="Cloud spend report"></iframe>
<script nonce="${nonce}">
const vscode = acquireVsCodeApi();
const frame = document.getElementById('report');
frame.addEventListener('load', () => {
  const d = frame.contentDocument;
  if (!d || !d.body || !d.body.childElementCount) return;
  d.documentElement.classList.add('in-editor');
  d.addEventListener('click', (e) => {
    const target = e.target.closest && e.target.closest('[data-why]');
    if (target) vscode.postMessage({ type: 'why', row: JSON.parse(target.dataset.why) });
  });
  vscode.postMessage({ type: 'rendered', title: d.title, height: d.documentElement.scrollHeight, buttons: d.querySelectorAll('[data-why]').length });
});
window.addEventListener('message', (e) => {
  const m = e.data;
  if (m.type === 'report') {
    const top = frame.contentDocument ? frame.contentDocument.documentElement.scrollTop : 0;
    frame.addEventListener('load', function again() { frame.removeEventListener('load', again); if (frame.contentDocument) frame.contentDocument.documentElement.scrollTop = top; });
    frame.srcdoc = m.html;
  }
  if (m.type === 'pressWhy') { const b = frame.contentDocument.querySelector('[data-why]'); if (b) b.click(); }
});
vscode.postMessage({ type: 'ready' });
</script></body></html>`;
}

module.exports = { reportPanel };
