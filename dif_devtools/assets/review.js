/* Decision Tracking: lays out what review.py worked out, and computes nothing. DevTools' own; Report Builder and Core draw
   decisions with the shared row (dif-decisions.js), which this leaves as it is. One card per decision, and each card is the
   whole answer: when, who made the call, what was decided, what could have been against what is, and what that's worth.
   A card opens to its evidence. A printed page opens every card. The person's words go in as text, never as HTML.
   A card: { id, reason, when, who{name,initials,signed}, status{t,tone}, title, bars{rows[{k,v,t,note,est,side}],gap},
   result[], tone, quote, drafted, flags[], meta[], fields[], spark, actions[], compact, none, open, search }. */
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

  /* A year of a block's cost, word-sized: the decision a thin mark where it falls, the newest month dashed while it fills. */
  function spark(el, s) {
    var v = s.v || [], n = v.length, W = 160, Ht = 34, P = 3;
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

  /* Could have been, against what is, on one scale. The gap is hatched: coral where cost never happened, ink where it was
     added on purpose, grey once an estimate has expired. An estimate's outline is dashed. */
  function bars(b) {
    var box = H('div', 'bars'), top = Math.max.apply(null, b.rows.map(function (r) { return r.v; }).concat([0]));
    if (!(top > 0)) return box;
    var could = b.rows[0].v, is = b.rows[1].v;
    b.rows.forEach(function (r) {
      var row = H('div', 'br ' + r.side), track = H('span', 'bt'), bar = H('span', 'bf' + (r.est ? ' est' : ''));
      bar.style.width = Math.max(r.v / top * 100, 0.6) + '%';
      var gap = null;
      if (r.side === 'could' && could > is) gap = { from: is / could * 100, cls: b.gap === 'expired' ? 'grey' : 'coral' };
      if (r.side === 'is' && is > could) gap = { from: could / is * 100, cls: b.gap === 'none' ? 'coral' : 'ink' };
      if (gap) { var h = H('span', 'bh ' + gap.cls); h.style.left = gap.from + '%'; bar.appendChild(h); }
      track.appendChild(bar);
      row.appendChild(H('span', 'bk', r.k));
      row.appendChild(track);
      row.appendChild(H('span', 'bv' + (r.est ? ' est' : ''), r.t));
      if (r.note) row.appendChild(H('span', 'bn', r.note));
      box.appendChild(row);
    });
    return box;
  }

  function who(w, when) {
    var el = H('span', 'who');
    if (w) {
      el.appendChild(H('span', 'av', w.initials));
      el.appendChild(H('span', 'wn', w.name));
    }
    if (when) el.appendChild(H('span', 'wd', (w ? ' · ' : '') + when));
    return el;
  }

  /* One card: the answer on its face, the evidence inside. */
  function card(c) {
    var d = H('details', 'dec dcard' + (c.compact ? ' cp' : '') + (c.none ? ' nd' : '') + (c.expired ? ' expired' : ''));
    d.id = c.id;
    d.setAttribute('data-dec', '');
    d.setAttribute('data-search', c.search || '');
    var s = H('summary', 'cd');
    if (c.reason) s.appendChild(H('span', 'rs', c.reason));
    if (c.who || c.when || c.status) {
      var top = H('span', 'cd-top');
      top.appendChild(who(c.who, c.when));
      if (c.status) { var st = H('span', 'st ' + (c.status.tone || 'quiet')); st.appendChild(H('i')); st.appendChild(document.createTextNode(c.status.t)); top.appendChild(st); }
      s.appendChild(top);
    }
    s.appendChild(H('span', 'ttl', c.title));
    if (!c.compact) {
      if (c.bars) s.appendChild(bars(c.bars));
      if (c.result && c.result.length) s.appendChild(parts(H('span', 'res ' + (c.tone || 'quiet')), c.result));
      if (c.quote) s.appendChild(H('span', 'qt', '“' + c.quote + '”'));
    }
    var foot = H('span', 'cd-foot'), mt = H('span', 'mt');
    (c.meta || []).forEach(function (p, i) { if (i) mt.appendChild(document.createTextNode(' · ')); parts(mt, [p]); });
    foot.appendChild(mt);
    foot.appendChild(H('span', 'ev', c.compact ? 'Why' : 'Evidence'));
    s.appendChild(foot);
    d.appendChild(s);
    var b = H('div', 'db');
    if (c.compact && c.result && c.result.length) b.appendChild(parts(H('p', 'say'), c.result));
    if (c.drafted) b.appendChild(H('div', 'flag', 'Drafted by dif from the chat, not your words. Confirm or rewrite.'));
    (c.flags || []).forEach(function (t) { if (t.indexOf('Drafted by dif') !== 0) b.appendChild(H('div', 'flag', t)); });
    var rec = H('div', 'rec');
    (c.fields || []).forEach(function (x) {
      var f = H('div', 'rf'), val = H('span');
      f.appendChild(H('span', 'eyebrow', x.k));
      if (x.list) x.list.forEach(function (t, i) { if (i) val.appendChild(H('br')); val.appendChild(H('span', 'loc', t)); });
      else parts(val, x.v);
      if (x.note) val.appendChild(H('span', 'rn', x.note));
      f.appendChild(val);
      rec.appendChild(f);
    });
    if (c.spark) {
      var f = H('div', 'rf'), val = H('span', 'spk');
      f.appendChild(H('span', 'eyebrow', 'Each month'));
      spark(val, c.spark);
      val.appendChild(H('span', 'rn', 'a year of the block’s cost' + (c.spark.mark != null ? ', the decision marked' : '')));
      f.appendChild(val);
      rec.appendChild(f);
    }
    if (rec.childNodes.length) b.appendChild(rec);
    var acts = H('div', 'acts');
    (c.actions || []).forEach(function (a) {
      var e = H('button', a.primary ? 'btn pri' : a.link ? 'go' : 'btn', a.label);
      e.type = 'button';
      e.setAttribute('data-act', JSON.stringify({ act: a.act, target: c.id }));
      acts.appendChild(e);
    });
    b.appendChild(acts);
    d.appendChild(b);
    if (c.open) d.open = true;
    return d;
  }

  /* The heading: the page's name and a PDF button, the bill it reads, one sentence with the answer, and a filter. */
  function head(el, h) {
    var hd = H('div', 'hd'), top = H('div', 'hd-top');
    top.appendChild(H('h1', 'h1', h.title));
    if (h.pdf) {
      var p = H('button', 'btn print', 'PDF');
      p.type = 'button';
      p.title = 'Save this page as a PDF, every card open';
      p.addEventListener('click', function () { if (window.difHost && typeof window.difHost.pdf === 'function') window.difHost.pdf(); else window.print(); });
      top.appendChild(p);
    }
    hd.appendChild(top);
    hd.appendChild(H('div', 'eyebrow', h.line));
    if (h.say && h.say.length) hd.appendChild(parts(H('p', 'lede'), h.say));
    el.appendChild(hd);
    if (!h.filter) return null;
    var bar = H('label', 'flt'), input = H('input');
    input.type = 'search';
    input.placeholder = 'Filter by block, file, person or reason';
    input.setAttribute('aria-label', 'Filter decisions');
    bar.appendChild(input);
    var count = H('span', 'fc');
    bar.appendChild(count);
    el.appendChild(bar);
    return { input: input, count: count };
  }

  /* The filter keeps the cards that hold every word typed, anywhere in what they say. */
  function filtering(el, f) {
    if (!f) return;
    var cards = [].slice.call(el.querySelectorAll('details.dcard'));
    f.input.addEventListener('input', function () {
      var words = f.input.value.toLowerCase().split(/\s+/).filter(Boolean), shown = 0;
      cards.forEach(function (c) {
        var hit = words.every(function (w) { return (c.getAttribute('data-search') || '').indexOf(w) >= 0; });
        c.hidden = !hit;
        if (hit) shown++;
      });
      [].forEach.call(el.querySelectorAll('section.grp[data-cards]'), function (s) { s.hidden = !s.querySelector('details.dcard:not([hidden])'); });
      f.count.textContent = words.length ? shown + ' of ' + cards.length : '';
    });
  }

  function page(el, pg) {
    el.innerHTML = '';
    el.classList.add('dif-dec', 'dif-rv');
    var a = H('section', 'grp top');
    a.id = 's-answer';
    a.setAttribute('data-sec', '');
    var f = head(a, pg.head);
    el.appendChild(a);
    (pg.sections || []).forEach(function (sec) {
      var s = H('section', 'grp');
      s.id = sec.id;
      s.setAttribute('data-sec', '');
      if (sec.rows && sec.rows.length) s.setAttribute('data-cards', '');
      var holder = s;
      if (sec.fold) {
        var fold = H('details', 'fold'), sum = H('summary', 'gh');
        sum.appendChild(H('h2', 'h2', sec.title));
        if (sec.note) sum.appendChild(H('span', 'muted', sec.note));
        fold.appendChild(sum);
        s.appendChild(fold);
        holder = fold;
      } else if (sec.title) {
        var gh = H('div', 'gh');
        gh.appendChild(H('h2', 'h2', sec.title));
        if (sec.note) gh.appendChild(H('span', 'muted', sec.note));
        s.appendChild(gh);
      }
      if (sec.empty) holder.appendChild(H('div', 'empty', sec.empty));
      if (sec.rows && sec.rows.length) {
        var rows = H('div', 'cards' + (sec.fold ? ' tight' : ''));
        sec.rows.forEach(function (r) { rows.appendChild(card(r)); });
        holder.appendChild(rows);
      }
      el.appendChild(s);
    });
    if (pg.notes && pg.notes.length) {
      var ul = H('ul', 'notes');
      pg.notes.forEach(function (t) { ul.appendChild(H('li', null, t)); });
      el.appendChild(ul);
    }
    filtering(el, f);
    return el;
  }

  var data = JSON.parse(document.getElementById('dif-page').textContent);
  DIF.currency(data.currency);
  var printing = document.documentElement.hasAttribute('data-print');
  if (printing) data.sections.forEach(function (s) { (s.rows || []).forEach(function (r) { r.open = true; }); });
  page(document.getElementById('decisions'), data);
  if (printing) [].forEach.call(document.querySelectorAll('details.fold'), function (d) { d.open = true; });
  if (DIF.nav) DIF.nav();
  window.addEventListener('beforeprint', function () { [].forEach.call(document.querySelectorAll('details'), function (d) { d.open = true; }); });
})();
