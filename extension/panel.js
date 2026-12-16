// A report panel: a report page itself, unchanged, in a frame. Its own scripts draw it. Chat is in the DIF panel on the right.
// A frame written from srcdoc keeps this panel's content policy, so the report's inline scripts get this panel's nonce, and nothing else runs.
// The same host shows the decisions report and Report Builder's cost report.

function reportPanel(nonce, { title = "Decision Tracking" } = {}) {
  return `<!doctype html><html><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; font-src data:; img-src data:; script-src 'nonce-${nonce}'; frame-src 'self' about: data:">
<style>
*{box-sizing:border-box}html,body{height:100%;margin:0}
body{background:#FAF6F1}
iframe{display:block;width:100%;height:100%;border:0;background:#FAF6F1}
</style></head><body>
<iframe id="report" sandbox="allow-same-origin allow-scripts" title=${JSON.stringify(title)}></iframe>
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
  // Report Builder's Ask buttons call window.difHost.ask(question, where, prompt, figures) when a host offers one, and copy a
  // prompt otherwise. The question goes to the DIF panel only right after a person's own click on an Ask button with that same
  // question, so a script in the page can't start a chat by itself. The page's own prompt is never used: the editor writes its
  // own. The figures (the numbers that part of the page shows, as [label, value] pairs) pass as short one-line text only.
  // Its PDF button calls window.difHost.pdf(): an editor panel can't open a print dialog, so the editor makes the PDF.
  let pressed = null;
  let printed = 0;
  d.addEventListener('click', (e) => {
    const ask = e.isTrusted && e.target.closest && e.target.closest('button.ask');
    pressed = ask ? { text: ask.textContent, at: Date.now() } : null;
    printed = e.isTrusted && e.target.closest && e.target.closest('button.print') ? Date.now() : 0;
  }, true);
  const line = (value, most) => String(value == null ? '' : value).replace(/[\\u0000-\\u001f\\u007f]+/g, ' ').trim().slice(0, most);
  const figuresOf = (figures) => (Array.isArray(figures) ? figures : []).slice(0, 30)
    .filter((f) => Array.isArray(f) && f.length === 2).map((f) => [line(f[0], 80), line(f[1], 160)]).filter((f) => f[0] && f[1]);
  frame.contentWindow.difHost = {
    ask(question, where, prompt, figures) {
      const ok = pressed && pressed.text === String(question) && Date.now() - pressed.at < 1500;
      pressed = null;
      if (ok) vscode.postMessage({ type: 'ask', question: line(question, 300), where: line(where, 120), figures: figuresOf(figures) });
    },
    pdf() {
      const ok = printed && Date.now() - printed < 1500;
      printed = 0;
      if (ok) vscode.postMessage({ type: 'pdf' });
    },
  };
  vscode.postMessage({ type: 'rendered', title: d.title, height: d.documentElement.scrollHeight, rows: d.querySelectorAll('details.dec').length,
    forks: d.querySelectorAll('.fk svg').length, actions: d.querySelectorAll('[data-act]').length, asks: d.querySelectorAll('button.ask').length });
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
    const fold = row && (row.matches('details') ? row : row.querySelector('details'));
    if (row) { if (fold) fold.open = true; row.scrollIntoView({ block: 'start' }); }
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
