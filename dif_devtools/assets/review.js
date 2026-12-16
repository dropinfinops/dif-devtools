/* Decision Tracking, the review page: lays out what review.py worked out, and computes nothing. DevTools' own: Report
   Builder and Core draw decisions with the shared row (dif-decisions.js), which this leaves as it is and borrows the fork and
   the estimates' dots from. A printed page opens every row, so each one's evidence is on paper.
   A row: { id, reason, title, verdict{t,tone}, say[], meta[], spark, impact[], compare[], fork, flags[], fields[], actions[],
   none, expired, open, quiet, dots }. A text part: { t, est, word, muted, cls }. The person's words go in as text, never HTML. */
(function () {
  'use strict';
  var NS = 'http://www.w3.org/2000/svg', LINE = '#3D5A80', INK = '#2D3142';
  function S(tag, at, par) { var e = document.createElementNS(NS, tag); for (var k in at) e.setAttribute(k, at[k]); if (par) par.appendChild(e); return e; }
  function H(tag, cls, txt) { var e = document.createElement(tag); if (cls) e.className = cls; if (txt != null) e.textContent = txt; return e; }
  function parts(el, list) {
    (list || []).forEach(function (p) {
      var c = [p.est ? 'est' : '', p.word ? 'kw' : '', p.muted ? 'muted' : '', p.cls || ''].join(' ').trim();
      el.appendChild(H('span', c || null, p.t));
    });
    return el;
  }

  /* A year of a block's cost, word-sized: the decision a thin mark where it falls, the newest month dashed while it fills.
     No axis and no labels: the figure beside it carries the number, and the line only says which way it went. */
  function spark(el, s) {
    var v = s.v || [], n = v.length, W = 112, Ht = 30, P = 3;
    if (n < 2) return el;
    var hi = Math.max.apply(null, v.concat([0])), lo = Math.min.apply(null, v.concat([0])), rg = (hi - lo) || 1;
    var X = function (i) { return P + i * (W - 2 * P) / (n - 1); }, Y = function (x) { return Ht - P - (x - lo) / rg * (Ht - 2 * P - 2); };
    var svg = S('svg', { width: W, height: Ht, viewBox: '0 0 ' + W + ' ' + Ht, role: 'img', 'aria-label': s.aria || '' }, el);
    if (s.aria) S('title', {}, svg).textContent = s.aria;
    var end = s.part ? n - 1 : n, d = '';
    for (var i = 0; i < end; i++) d += (i ? 'L' : 'M') + X(i).toFixed(1) + ' ' + Y(v[i]).toFixed(1);
    if (s.mark != null) {
      var mx = X(Math.min(s.mark, n - 1));
      S('line', { x1: mx, x2: mx, y1: 3, y2: Ht - P, stroke: INK, 'stroke-width': 1, opacity: 0.5 }, svg);
      S('circle', { cx: mx, cy: 3, r: 2.2, fill: INK }, svg);
    }
    S('path', { d: d, fill: 'none', stroke: LINE, 'stroke-width': 1.6, 'stroke-linejoin': 'round', 'stroke-linecap': 'round' }, svg);
    if (s.part) S('path', { d: 'M' + X(n - 2).toFixed(1) + ' ' + Y(v[n - 2]).toFixed(1) + 'L' + X(n - 1).toFixed(1) + ' ' + Y(v[n - 1]).toFixed(1),
      fill: 'none', stroke: LINE, 'stroke-width': 1.6, 'stroke-dasharray': '2 2.5', opacity: 0.7 }, svg);
    S('circle', { cx: X(n - 1), cy: Y(v[n - 1]), r: 2.4, fill: LINE }, svg);
    return el;
  }

  function drawIn(d) {
    if (d._drawn) return;
    d._drawn = true;
    var f = d.querySelector(':scope>.db>.fk'), s = d.querySelector(':scope>.db>.dots');
    if (f && f._data) DIF.fork(f, f._data);
    if (s && s._data) DIF.dots(s, s._data);
  }

  /* One row reads in one line: why it's waiting (when it is), the decision, where it stands and one sentence from the bill,
     its year, its figure. Opened: the fork, every line the figure stands on, and what a person can do. */
  function row(r) {
    // A row that counts nothing is one line: the decision and its label. Its sentence says why, once it's opened.
    var cp = !!r.compact;
    var d = H('details', 'dec' + (r.none ? ' nd' : '') + (r.expired ? ' expired' : '') + (r.quiet ? ' qt' : '') + (cp ? ' cp' : ''));
    d.id = r.id;
    d.setAttribute('data-dec', '');
    var s = H('summary', 'dr'), w = H('span', 'dw');
    if (r.reason) w.appendChild(H('span', 'rs', r.reason));
    w.appendChild(H('span', 'dt', r.title));
    if (!cp && (r.verdict || (r.say && r.say.length))) {
      var l = H('span', 'dl');
      if (r.verdict) l.appendChild(H('span', 'vd ' + (r.verdict.tone || 'quiet'), r.verdict.t));
      if (r.say && r.say.length) l.appendChild(parts(H('span', 'ds'), r.say));
      w.appendChild(l);
    }
    if (r.meta && r.meta.length) {
      var m = H('span', 'dm');
      r.meta.forEach(function (p, i) { if (i) m.appendChild(document.createTextNode(' · ')); parts(m, [p]); });
      w.appendChild(m);
    }
    s.appendChild(w);
    var v = H('span', 'dv');
    if (cp) {
      if (r.verdict) v.appendChild(H('span', 'vd ' + (r.verdict.tone || 'quiet'), r.verdict.t));
    } else {
      var sp = H('span', 'sp');
      if (r.spark) spark(sp, r.spark);
      s.appendChild(sp);
      v.appendChild(parts(H('span', 'dd' + (r.quiet ? ' muted' : '')), r.impact));
      if (r.compare && r.compare.length) v.appendChild(parts(H('span', 'dc'), r.compare));
    }
    s.appendChild(v);
    d.appendChild(s);
    var b = H('div', 'db');
    if (cp && r.say && r.say.length) b.appendChild(parts(H('p', 'say'), r.say));
    if (r.fork) { var fk = H('div', 'fk'); fk._data = r.fork; b.appendChild(fk); }
    if (r.dots) { var ds = H('div', 'dots'); ds._data = r.dots; b.appendChild(ds); }
    (r.flags || []).forEach(function (t) { b.appendChild(H('div', 'flag', t)); });
    if (r.fields && r.fields.length) {
      var rec = H('div', 'rec');
      r.fields.forEach(function (x) {
        var f = H('div', 'rf'), k = H('span', 'rk'), val = H('span');
        k.appendChild(H('span', 'eyebrow', x.k));
        f.appendChild(k);
        if (x.list) x.list.forEach(function (t, i) { if (i) val.appendChild(H('br')); val.appendChild(H('span', 'loc', t)); });
        else parts(val, x.v);
        if (x.note) val.appendChild(H('span', 'rn', x.note));
        f.appendChild(val);
        rec.appendChild(f);
      });
      b.appendChild(rec);
    }
    var acts = H('div', 'acts');
    (r.actions || []).forEach(function (a) {
      var e = H('button', a.primary ? 'btn pri' : a.link ? 'go' : 'btn', a.label);
      e.type = 'button';
      e.setAttribute('data-act', JSON.stringify({ act: a.act, target: r.id }));
      acts.appendChild(e);
    });
    b.appendChild(acts);
    if (b.childNodes.length > 1 || acts.childNodes.length) d.appendChild(b);
    else d.classList.add('flat');
    if (r.open) d.open = true;
    d.addEventListener('toggle', function () { if (d.open) drawIn(d); });
    return d;
  }

  /* The heading: the page's name and a PDF button, the bill it reads, one sentence with what needs a person first. */
  function head(a, h) {
    var hd = H('div', 'hd'), top = H('div', 'hd-top');
    top.appendChild(H('h1', 'h1', h.title));
    if (h.pdf) {
      var p = H('button', 'btn print', 'PDF');
      p.type = 'button';
      p.title = 'Save this page as a PDF, every row open';
      p.addEventListener('click', function () { if (window.difHost && typeof window.difHost.pdf === 'function') window.difHost.pdf(); else window.print(); });
      top.appendChild(p);
    }
    hd.appendChild(top);
    hd.appendChild(H('div', 'eyebrow', h.line));
    if (h.say && h.say.length) hd.appendChild(parts(H('p', 'lede'), h.say));
    a.appendChild(hd);
  }

  /* The page: heading, the three figures and the count to review (never a total), then each section. Jumps are made here,
     not by the browser, so the page stays where it is inside the editor's frame. */
  function review(el, page) {
    el.innerHTML = '';
    el.classList.add('dif-dec', 'dif-rv');
    var a = H('section', 'grp top');
    a.id = 's-answer';
    a.setAttribute('data-sec', '');
    head(a, page.head);
    var ans = H('div', 'ans');
    (page.strip || []).forEach(function (c) {
      var x = H('a', 'af af-' + c.key);
      x.href = '#' + c.href;
      x.setAttribute('data-jump', c.href);
      x.appendChild(H('span', 'eyebrow', c.label));
      var fig = H('span', 'fig-l');
      if (c.dot) fig.appendChild(H('span', 'mk'));
      fig.appendChild(H('span', c.est ? 'est' : null, c.text));
      x.appendChild(fig);
      if (c.basis) x.appendChild(H('span', 'bs', c.basis));
      ans.appendChild(x);
    });
    a.appendChild(ans);
    el.appendChild(a);
    (page.sections || []).forEach(function (sec) {
      var s = H('section', 'grp');
      s.id = sec.id;
      s.setAttribute('data-sec', '');
      if (sec.title) {
        var gh = H('div', 'gh');
        gh.appendChild(H('h2', 'h2', sec.title));
        if (sec.note) gh.appendChild(H('span', 'muted', sec.note));
        s.appendChild(gh);
      }
      if (sec.empty) s.appendChild(H('div', 'empty', sec.empty));
      if (sec.notes && sec.notes.length) {
        var ul = H('ul', 'notes');
        sec.notes.forEach(function (t) { ul.appendChild(H('li', null, t)); });
        s.appendChild(ul);
      }
      if (sec.rows && sec.rows.length) {
        var rows = H('div', 'rows');
        sec.rows.forEach(function (r) { rows.appendChild(row(r)); });
        s.appendChild(rows);
      }
      el.appendChild(s);
    });
    el.addEventListener('click', function (e) {
      var j = e.target.closest && e.target.closest('[data-jump]');
      if (!j) return;
      var t = document.getElementById(j.getAttribute('data-jump'));
      if (!t) return;
      e.preventDefault();
      t.scrollIntoView({ block: 'start' });
    });
    [].forEach.call(el.querySelectorAll('details.dec[open]'), drawIn);
    return el;
  }

  var page = JSON.parse(document.getElementById('dif-page').textContent);
  DIF.currency(page.currency);
  if (document.documentElement.hasAttribute('data-print')) {
    page.sections.forEach(function (s) { (s.rows || []).forEach(function (r) { r.open = true; }); });
  }
  review(document.getElementById('decisions'), page);
  DIF.nav();
  window.addEventListener('beforeprint', function () {
    [].forEach.call(document.querySelectorAll('details.dec'), function (d) { if (!d.open) { d.open = true; drawIn(d); } });
  });
})();
