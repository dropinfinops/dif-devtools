// The report panel: the decisions report itself, unchanged, in a frame. Its own scripts draw the rows. Chat is in the DIF panel on the right.
// A frame written from srcdoc keeps this panel's content policy, so the report's inline scripts get this panel's nonce, and nothing else runs.

function reportPanel(nonce) {
  return `<!doctype html><html><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; font-src data:; img-src data:; script-src 'nonce-${nonce}'; frame-src 'self' about: data:">
<style>
*{box-sizing:border-box}html,body{height:100%;margin:0}
body{background:#FAF6F1}
iframe{display:block;width:100%;height:100%;border:0;background:#FAF6F1}
</style></head><body>
<iframe id="report" sandbox="allow-same-origin allow-scripts" title="Decisions report"></iframe>
<script nonce="${nonce}">
const vscode = acquireVsCodeApi();
const frame = document.getElementById('report');
const nonce = ${JSON.stringify(nonce)};
frame.addEventListener('load', () => {
  const d = frame.contentDocument;
  if (!d || !d.body || !d.body.childElementCount) return;
  d.documentElement.classList.add('in-editor');
  d.addEventListener('click', (e) => {
    // Only a person's click reaches the editor. A click made by a script in the page isn't trusted, so it's ignored.
    // A row's button names the action and the row, never a file: the editor looks the row up in its own decisions.json.
    const button = e.isTrusted && e.target.closest && e.target.closest('[data-act]');
    if (button) vscode.postMessage(Object.assign({ type: 'act' }, JSON.parse(button.dataset.act)));
  });
  vscode.postMessage({ type: 'rendered', title: d.title, height: d.documentElement.scrollHeight, rows: d.querySelectorAll('details.dec').length,
    forks: d.querySelectorAll('.fk svg').length, actions: d.querySelectorAll('[data-act]').length });
});
window.addEventListener('message', (e) => {
  // Orders come from the editor, never from the report itself. A script written into report.html could still reach this
  // panel deliberately; the most it can do is open the card or a chat on one of its own rows, and nothing is written without a person's OK.
  if (e.source === frame.contentWindow) return;
  const m = e.data;
  if (m.type === 'report') {
    const top = frame.contentDocument ? frame.contentDocument.documentElement.scrollTop : 0;
    frame.addEventListener('load', function again() { frame.removeEventListener('load', again); if (frame.contentDocument) frame.contentDocument.documentElement.scrollTop = top; });
    frame.srcdoc = m.html.replace(/<script(?=[\\s>])/g, '<script nonce="' + nonce + '"');
  }
  // Report in the editor opens the page at a block's row.
  if (m.type === 'reveal') {
    const row = frame.contentDocument && frame.contentDocument.getElementById(m.id);
    if (row) { row.open = true; row.scrollIntoView({ block: 'start' }); }
  }
  // The editor test presses a row's button from the extension side, since a scripted click in the page is ignored.
  if (m.type === 'press') {
    const b = [...frame.contentDocument.querySelectorAll('[data-act]')].find((x) => JSON.parse(x.dataset.act).act === m.act);
    if (b) vscode.postMessage(Object.assign({ type: 'act' }, JSON.parse(b.dataset.act)));
  }
});
vscode.postMessage({ type: 'ready' });
</script></body></html>`;
}

module.exports = { reportPanel };
