// The report panel: the report itself, unchanged, in a frame. Its own scripts draw the charts. Chat about it is in the DIF panel on the right.
// A frame written from srcdoc keeps this panel's content policy, so the report's inline scripts get this panel's nonce, and nothing else runs.

function reportPanel(nonce) {
  return `<!doctype html><html><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; font-src data:; img-src data:; script-src 'nonce-${nonce}'; frame-src 'self' about: data:">
<style>
*{box-sizing:border-box}html,body{height:100%;margin:0}
body{background:#FAF6F1}
iframe{display:block;width:100%;height:100%;border:0;background:#FAF6F1}
</style></head><body>
<iframe id="report" sandbox="allow-same-origin allow-scripts" title="Cloud spend report"></iframe>
<script nonce="${nonce}">
const vscode = acquireVsCodeApi();
const frame = document.getElementById('report');
const nonce = ${JSON.stringify(nonce)};
frame.addEventListener('load', () => {
  const d = frame.contentDocument;
  if (!d || !d.body || !d.body.childElementCount) return;
  d.documentElement.classList.add('in-editor');
  d.addEventListener('click', (e) => {
    // Only a person's click asks the agent. A click made by a script in the page isn't trusted, so it's ignored.
    const target = e.isTrusted && e.target.closest && e.target.closest('[data-why]');
    if (target) vscode.postMessage({ type: 'why', row: JSON.parse(target.dataset.why) });
  });
  vscode.postMessage({ type: 'rendered', title: d.title, height: d.documentElement.scrollHeight, buttons: d.querySelectorAll('[data-why]').length,
    charts: d.querySelectorAll('.dif-plot svg').length, plots: d.querySelectorAll('.dif-plot').length });
});
window.addEventListener('message', (e) => {
  // Orders come from the editor, never from the report itself. A script written into report.html could still reach this
  // panel deliberately; the most it can do is ask the agent a Why?, and that agent can only read, edit the spec and redraw.
  if (e.source === frame.contentWindow) return;
  const m = e.data;
  if (m.type === 'report') {
    const top = frame.contentDocument ? frame.contentDocument.documentElement.scrollTop : 0;
    frame.addEventListener('load', function again() { frame.removeEventListener('load', again); if (frame.contentDocument) frame.contentDocument.documentElement.scrollTop = top; });
    frame.srcdoc = m.html.replace(/<script(?=[\\s>])/g, '<script nonce="' + nonce + '"');
  }
  // The editor test asks for the first row's Why? from the extension side, since a scripted click in the page is ignored.
  if (m.type === 'pressWhy') { const b = frame.contentDocument.querySelector('[data-why]'); if (b) vscode.postMessage({ type: 'why', row: JSON.parse(b.dataset.why) }); }
});
vscode.postMessage({ type: 'ready' });
</script></body></html>`;
}

module.exports = { reportPanel };
