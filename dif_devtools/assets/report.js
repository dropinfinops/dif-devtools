/* The DevTools report: lays out the rows code put in the page, then the section menu. It computes nothing.
   A page printed to PDF opens every row, so each fork is drawn on paper. */
(function () {
  'use strict';
  var page = JSON.parse(document.getElementById('dif-page').textContent);
  DIF.currency(page.currency);
  if (document.documentElement.hasAttribute('data-print')) {
    page.sections.forEach(function (s) { s.rows.forEach(function (r) { r.open = true; }); });
  }
  DIF.decisions(document.getElementById('decisions'), page);
  DIF.nav();
  window.addEventListener('beforeprint', function () {
    [].forEach.call(document.querySelectorAll('details.dec'), function (d) { d.open = true; });
  });
})();
