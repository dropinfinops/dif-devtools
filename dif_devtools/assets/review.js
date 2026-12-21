/* Decision Tracking: lays out what review.py worked out, and computes nothing. DevTools' own; Report Builder and Core draw
   decisions with the shared row (dif-decisions.js), which this leaves as it is. A card has three parts: its face (what was
   decided, could have been against what is, what that's worth), which opens to the evidence when clicked; the evidence;
   and a foot with when and where, and at most one button. The face holds no button or link, since it's the click that opens
   the card. A printed page opens every card. The person's words go in as text, never as HTML.
   A card: { id, title, bars{rows[{k,v,t,est,side}],gap}, result[], tone, note[], foot{when,service,where,open}, action{act,label},
   inside[{act,label}], fields[{k, v[] | list[] | rows[[]], note}], spark{v,mark,part,aria,face}, compact, none, open, search }.
   One picture on a face: the bars, or a year of cost beside what it's worth (spark.face), never both. */
(function () {
  'use strict';
  var NS = 'http://www.w3.org/2000/svg', LINE = '#3D5A80', INK = '#2D3142';
  function S(tag, at, par) { var e = document.createElementNS(NS, tag); for (var k in at) e.setAttribute(k, at[k]); if (par) par.appendChild(e); return e; }
  function H(tag, cls, txt) { var e = document.createElement(tag); if (cls) e.className = cls; if (txt != null) e.textContent = txt; return e; }
  function parts(el, list) {
    (list || []).forEach(function (p) {
      var c = [p.est ? 'est' : '', p.muted ? 'muted' : '', p.cls || ''].join(' ').trim();
      el.appendChild(H('span', c || null, p.t));
    });
    return el;
  }
  function button(cls, label, act, id) {
    var b = H('button', cls, label);
    b.type = 'button';
    b.setAttribute('data-act', JSON.stringify({ act: act, target: id }));
    return b;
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
     added on purpose. A figure below zero draws as nothing (review.py says it in words), so the hatch stays on its bar. */
  function bars(b) {
    var box = H('div', 'bars'), val = function (r) { return Math.max(+r.v || 0, 0); };
    var top = Math.max.apply(null, b.rows.map(val).concat([0]));
    if (!(top > 0)) return box;
    var could = val(b.rows[0]), is = val(b.rows[1]);
    b.rows.forEach(function (r) {
      var row = H('div', 'br ' + r.side), track = H('span', 'bt'), bar = H('span', 'bf');
      bar.style.width = Math.max(val(r) / top * 100, 0.6) + '%';
      var gap = null;
      if (r.side === 'could' && could > is) gap = { from: is / could * 100, cls: 'coral' };
      if (r.side === 'is' && is > could) gap = { from: could / is * 100, cls: b.gap === 'none' ? 'coral' : 'ink' };
      if (gap) { var h = H('span', 'bh ' + gap.cls); h.style.left = Math.min(Math.max(gap.from, 0), 100) + '%'; bar.appendChild(h); }
      track.appendChild(bar);
      row.appendChild(H('span', 'bk', r.k));
      row.appendChild(track);
      row.appendChild(H('span', 'bv', r.t));
      box.appendChild(row);
    });
    return box;
  }

  /* When and where, and the card's one button. In the editor the file is a link to the block; on paper it's plain text. */
  function foot(c) {
    var ft = H('div', 'cd-foot'), mt = H('span', 'mt'), w = c.foot || {};
    [w.when, w.service].forEach(function (t) {
      if (!t) return;
      if (mt.childNodes.length) mt.appendChild(document.createTextNode(' · '));
      mt.appendChild(H('span', 'wd', t));
    });
    if (w.where) {
      if (mt.childNodes.length) mt.appendChild(document.createTextNode(' · '));
      mt.appendChild(H('span', 'loc plain', w.where));
      if (w.open) { var o = button('go loc', w.where, 'open', c.id); o.title = 'Open ' + w.where; mt.appendChild(o); }
    }
    ft.appendChild(mt);
    if (c.action) ft.appendChild(button('btn pri', c.action.label, c.action.act, c.id));
    return ft;
  }

  function card(c) {
    var a = H('article', 'dcard' + (c.compact ? ' cp' : '') + (c.none ? ' nd' : ''));
    a.id = c.id;
    a.setAttribute('data-dec', '');
    a.setAttribute('data-search', c.search || '');
    var d = H('details', 'dec'), s = H('summary', 'cd'), tr = H('span', 'ttl-r');
    tr.appendChild(H('span', 'ttl', c.title));
    tr.appendChild(H('span', 'chev'));
    s.appendChild(tr);
    if (c.bars && !c.compact) s.appendChild(bars(c.bars));
    var face = c.spark && c.spark.face, res = c.result && c.result.length ? parts(H('span', 'res ' + (c.tone || 'quiet')), c.result) : null;
    if (face) {
      var row = H('span', 'res-yr');
      if (res) row.appendChild(res);
      row.appendChild(spark(H('span', 'yr'), c.spark));
      s.appendChild(row);
    } else if (res) s.appendChild(res);
    if (c.note && c.note.length) s.appendChild(parts(H('span', 'res attn'), c.note));
    d.appendChild(s);
    var b = H('div', 'db'), rec = H('div', 'rec');
    (c.fields || []).forEach(function (x) {
      var f = H('div', 'rf'), v = H('span');
      f.appendChild(H('span', 'eyebrow', x.k));
      if (x.list) x.list.forEach(function (t, i) { if (i) v.appendChild(H('br')); v.appendChild(H('span', 'loc', t)); });
      else if (x.rows) x.rows.forEach(function (p) { v.appendChild(parts(H('span', 'basis'), p)); });
      else parts(v, x.v);
      if (x.note) v.appendChild(H('span', 'rn', x.note));
      f.appendChild(v);
      rec.appendChild(f);
    });
    if (c.spark && !face) {
      var f = H('div', 'rf'), v = H('span', 'spk');
      f.appendChild(H('span', 'eyebrow', 'A year'));
      spark(v, c.spark);
      f.appendChild(v);
      rec.appendChild(f);
    }
    if (rec.childNodes.length) b.appendChild(rec);
    if (c.inside && c.inside.length) {
      var acts = H('div', 'acts');
      c.inside.forEach(function (x) { acts.appendChild(button(x.act === 'change' ? 'btn' : 'go', x.label, x.act, c.id)); });
      b.appendChild(acts);
    }
    if (b.childNodes.length) d.appendChild(b);
    a.appendChild(d);
    a.appendChild(foot(c));
    if (c.open) d.open = true;
    return a;
  }

  /* The heading: the page's name and a PDF button, one sentence with the answer, and a filter. */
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
    if (h.say && h.say.length) hd.appendChild(parts(H('p', 'lede'), h.say));
    el.appendChild(hd);
    if (!h.filter) return null;
    var bar = H('label', 'flt'), input = H('input'), count = H('span', 'fc'), none = H('p', 'nomatch');
    input.type = 'search';
    input.placeholder = 'Filter by service, file or word';
    input.setAttribute('aria-label', 'Filter decisions');
    bar.appendChild(input);
    bar.appendChild(count);
    el.appendChild(bar);
    none.hidden = true;
    el.appendChild(none);
    return { input: input, count: count, none: none };
  }

  /* The filter keeps the cards that hold every word typed, as plain text: nothing typed is read as a pattern. A match in a
     folded section opens it while the filter holds, and the fold goes back as it was once the filter is cleared. */
  function filtering(el, f) {
    if (!f) return;
    var cards = [].slice.call(el.querySelectorAll('.dcard'));
    f.input.addEventListener('input', function () {
      var typed = f.input.value.trim(), words = typed.toLowerCase().split(/\s+/).filter(Boolean), shown = 0;
      cards.forEach(function (c) {
        var text = c.getAttribute('data-search') || '', hit = words.every(function (w) { return text.indexOf(w) >= 0; });
        c.hidden = !hit;
        if (hit) shown++;
      });
      [].forEach.call(el.querySelectorAll('section.grp[data-cards]'), function (s) { s.hidden = !s.querySelector('.dcard:not([hidden])'); });
      [].forEach.call(el.querySelectorAll('details.fold'), function (fd) {
        if (words.length) {
          if (fd.dataset.was == null) fd.dataset.was = fd.open ? '1' : '';
          if (fd.querySelector('.dcard:not([hidden])')) fd.open = true;
        } else if (fd.dataset.was != null) {
          fd.open = fd.dataset.was === '1';
          delete fd.dataset.was;
        }
      });
      f.count.textContent = words.length ? shown + ' of ' + cards.length : '';
      f.none.hidden = !(words.length && !shown);
      f.none.textContent = f.none.hidden ? '' : 'Nothing matches “' + typed + '”.';
    });
  }

  function section(el, sec) {
    var s = H('section', 'grp');
    s.id = sec.id;
    s.setAttribute('data-sec', '');
    if (sec.rows && sec.rows.length) s.setAttribute('data-cards', '');
    var holder = s;
    if (sec.fold) {
      var fold = H('details', 'fold'), sum = H('summary', 'gh');
      sum.appendChild(H('h2', 'h2', sec.title));
      fold.appendChild(sum);
      s.appendChild(fold);
      holder = fold;
    } else if (sec.title) {
      var gh = H('div', 'gh');
      gh.appendChild(H('h2', 'h2', sec.title));
      s.appendChild(gh);
    }
    if (sec.empty) holder.appendChild(H('div', 'empty', sec.empty));
    if (sec.rows && sec.rows.length) {
      var rows = H('div', 'cards' + (sec.fold ? ' tight' : ''));
      sec.rows.forEach(function (r) { rows.appendChild(card(r)); });
      holder.appendChild(rows);
    }
    if (sec.notes && sec.notes.length) {
      var ul = H('ul', 'notes');
      sec.notes.forEach(function (t) { ul.appendChild(H('li', null, t)); });
      holder.appendChild(ul);
    }
    el.appendChild(s);
  }

  function page(el, pg) {
    el.innerHTML = '';
    el.classList.add('dif-dec', 'dif-rv');
    var a = H('section', 'grp top');
    a.id = 's-answer';
    a.setAttribute('data-sec', '');
    var f = head(a, pg.head);
    el.appendChild(a);
    (pg.sections || []).forEach(function (sec) { section(el, sec); });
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
