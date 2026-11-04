/* The DevTools report: draws each chart from the numbers code put in the page, then the section menu. It computes nothing. */
(function () {
  'use strict';
  var data = JSON.parse(document.getElementById('dif-charts').textContent);
  DIF.currency(data.currency);
  data.charts.forEach(function (c) {
    var el = document.getElementById(c.id);
    if (!el) return;
    try {
      if (c.kind === 'spark') DIF.spark(el, c.values, c.opts);
      else DIF[c.kind](el, c.cfg);
    } catch (e) {
      el.textContent = 'This chart could not be drawn. Its numbers are in the sentence above.';
    }
  });
  var rail = document.getElementById('rail'), menu = document.getElementById('menu');
  [].forEach.call(document.querySelectorAll('[data-sec]'), function (s) {
    [rail, menu].forEach(function (holder) {
      var a = document.createElement('a'), n = document.createElement('span'), v = document.createElement('span');
      a.className = 'nav-a'; a.href = '#' + s.id;
      n.className = 'n'; n.textContent = s.dataset.name;
      v.className = 'v'; v.textContent = s.dataset.val;
      a.appendChild(n); a.appendChild(v); holder.appendChild(a);
    });
  });
  DIF.nav();
})();
