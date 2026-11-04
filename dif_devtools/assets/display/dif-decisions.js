/* DIF decisions: the summary strip, the decision row and its fork. Shared by DevTools, Report Builder and Core: change
   every product's copy together. No dependencies; it adds decisions, decisionRow, fork and dots to window.DIF. */
(function(){
'use strict';
var NS='http://www.w3.org/2000/svg',LINE='#3D5A80';
function S(tag,at,par){var e=document.createElementNS(NS,tag);for(var k in at)e.setAttribute(k,at[k]);if(par)par.appendChild(e);return e;}
function H(tag,cls,txt){var e=document.createElement(tag);if(cls)e.className=cls;if(txt!=null)e.textContent=txt;return e;}
var charts=[];var ro=window.ResizeObserver?new ResizeObserver(function(es){es.forEach(function(e){var el=e.target;if(el._w!==el.clientWidth){el._w=el.clientWidth;el._draw();}});}):null;
window.addEventListener('resize',function(){if(!ro)charts.forEach(function(c){c._draw()});});

/* Decisions. Code hands over every figure and word; this only lays them out. The person's words go in as text, never as HTML.
   A row: { id, title, meta[], impact[], compare[], fork, flags[], fields[], actions[], none, expired, open, quiet, dots, say }.
   A text part: { t, est, word, muted, cls }. An action carries { act, target: row id } in data-act for whoever hosts the page. */
var HATCH={coral:'dif-h-coral',extra:'dif-h-extra',none:'dif-h-none',expired:'dif-h-expired'};
function hatches(){if(document.getElementById('dif-hatches'))return;
  var svg=S('svg',{id:'dif-hatches',width:0,height:0,'aria-hidden':'true',style:'position:absolute'}),d=S('defs',{},svg);
  [['coral','rgba(224,122,95,.10)','#E07A5F',.6],['extra','rgba(61,90,128,.55)','#fff',.5],['expired','#F1EEE8','#A9A9A9',.6],['none','rgba(224,122,95,.18)','#E07A5F',.7]].forEach(function(h){
    var p=S('pattern',{id:HATCH[h[0]],width:6,height:6,patternUnits:'userSpaceOnUse',patternTransform:'rotate(45)'},d);
    S('rect',{width:6,height:6,fill:h[1]},p);S('line',{x1:0,y1:0,x2:0,y2:6,stroke:h[2],'stroke-width':1.5,opacity:h[3]},p);});
  document.body.appendChild(svg);}
function parts(el,list){(list||[]).forEach(function(p){var c=[p.est?'est':'',p.word?'kw':'',p.muted?'muted':'',p.cls||''].join(' ').trim();el.appendChild(H('span',c||null,p.t));});return el;}

/* The fork: now, and the option not taken, on one scale. Works the same for $0.52 and $52,000. */
function drawFork(el){var f=el._f,W=el.clientWidth;if(!W)return;el.innerHTML='';hatches();
  var is=f.current,o=f.other,mx=Math.max(is,o);if(!(mx>0))return;
  var narrow=W<520,bx=narrow?0:130,bw=W-bx-(narrow?4:70),Ht=narrow?146:108,sc=bw/mx,y1=narrow?20:6,y2=narrow?86:58,bh=26;
  var svg=S('svg',{width:W,height:Ht,viewBox:'0 0 '+W+' '+Ht,role:'img','aria-label':f.aria||''},el);
  function T(a,txt){var e=S('text',a,svg);e.textContent=txt;return e;}
  function lbl(cx,y,txt,cls){var w=txt.length*7,x=cx,an='middle';if(cx+w/2>W-4){x=W-4;an='end';}else if(cx-w/2<0){x=0;an='start';}T({x:x,y:y,'text-anchor':an,'class':cls},txt);}
  var name=f.other_label||'',short=name.length>18?name.slice(0,17)+'…':name;
  if(narrow){T({x:0,y:y1-6,'class':'lb'},'Current');T({x:0,y:y2-6,'class':'lb'},name);}
  else{T({x:0,y:y1+17,'class':'lb'},'Current');T({x:0,y:y2+17,'class':'lb'},short);}
  S('rect',{x:bx,y:y1,width:Math.max(is*sc,1),height:bh,rx:3,fill:LINE},svg);
  S('rect',{x:bx,y:y2,width:Math.min(is,o)*sc,height:bh,rx:3,fill:LINE,opacity:.22},svg);
  var fill='url(#'+HATCH[f.hatch||'coral']+')',cls='gp'+(f.grey?' g':'');
  if(o>is){S('rect',{x:bx+is*sc,y:y2,width:(o-is)*sc,height:bh,fill:fill},svg);lbl(bx+(is+(o-is)/2)*sc,y2+bh+16,f.gap_text,cls);}
  else if(is>o){S('rect',{x:bx+o*sc,y:y1,width:(is-o)*sc,height:bh,fill:fill},svg);lbl(bx+(o+(is-o)/2)*sc,y2+bh+16,f.gap_text,cls);}
  S('rect',{x:bx+.5,y:y2+.5,width:Math.max(o*sc-1,1),height:bh-1,rx:3,fill:'none',stroke:'#55575F','stroke-width':1.2,'stroke-dasharray':f.est?'5 3':'none'},svg);
  var ix=bx+is*sc,ox=bx+o*sc;
  if(!narrow){T({x:ix+8,y:y1+18,'class':'vl'},f.current_text);T({x:ox+8,y:y2+18,'class':'vl'},f.other_text);return;}
  var inside=ix>W-60;T({x:inside?ix-6:ix+6,y:y1+18,'text-anchor':inside?'end':'start','class':'vl'+(inside?' inv':'')},f.current_text);
  if(ox>70)T({x:ox-6,y:y2+18,'text-anchor':'end','class':'vl'},f.other_text);else T({x:ox+6,y:y2+18,'class':'vl'},f.other_text);}
function fork(el,f){el._f=f;el._draw=function(){drawFork(el);};if(ro)ro.observe(el);else charts.push(el);el._draw();return el;}

/* How good the estimates have been: one dot per checked decision, on a −30% to +30% line. Past the ends sits at the end. */
function drawDots(el){var v=el._v,W=el.clientWidth;if(!W)return;el.innerHTML='';var Ht=40,L=22,R=22,pw=W-L-R,mx=30;
  var svg=S('svg',{width:W,height:Ht,viewBox:'0 0 '+W+' '+Ht,role:'img','aria-label':v.length+' estimates checked'},el),X=function(p){return L+(Math.max(-mx,Math.min(mx,p))+mx)/(2*mx)*pw;};
  S('line',{x1:L,x2:W-R,y1:14,y2:14,stroke:'#D4C7A8'},svg);
  [-30,0,30].forEach(function(t){S('line',{x1:X(t),x2:X(t),y1:9,y2:19,stroke:'#D4C7A8'},svg);S('text',{x:X(t),y:34,'text-anchor':'middle','class':'tk'},svg).textContent=(t>0?'+':t<0?'−':'')+Math.abs(t)+'%';});
  v.forEach(function(p){S('circle',{cx:X(p),cy:14,r:5,fill:LINE,opacity:.7,stroke:'#fff','stroke-width':1.5},svg);});}
function dots(el,v){el._v=v;el._draw=function(){drawDots(el);};if(ro)ro.observe(el);else charts.push(el);el._draw();return el;}

function drawIn(d){if(d._drawn)return;d._drawn=true;var f=d.querySelector(':scope>.db>.fk'),s=d.querySelector(':scope>.db>.dots');
  if(f&&f._data)fork(f,f._data);if(s&&s._data)dots(s,s._data);}
function decisionRow(r){var d=H('details','dec'+(r.none?' nd':'')+(r.expired?' expired':''));d.id=r.id;d.setAttribute('data-dec','');
  var s=H('summary','dr'),w=H('span','dw');w.appendChild(H('span','dt',r.title));
  if(r.meta&&r.meta.length){var m=H('span','dm');r.meta.forEach(function(p,i){if(i)m.appendChild(document.createTextNode(' · '));parts(m,[p]);});w.appendChild(m);}
  var v=H('span','dv');v.appendChild(parts(H('span','dd'+(r.quiet?' muted':'')),r.impact));if(r.compare&&r.compare.length)v.appendChild(parts(H('span','dc'),r.compare));
  s.appendChild(w);s.appendChild(v);d.appendChild(s);
  var b=H('div','db');
  if(r.fork){var fk=H('div','fk');fk._data=r.fork;b.appendChild(fk);}
  if(r.dots){var ds=H('div','dots');ds._data=r.dots;b.appendChild(ds);}
  if(r.say)b.appendChild(H('p','say',r.say));
  (r.flags||[]).forEach(function(t){b.appendChild(H('div','flag',t));});
  if(r.fields&&r.fields.length){var rec=H('div','rec');r.fields.forEach(function(x){var row=H('div','rf'),val=H('span');row.appendChild(H('span','eyebrow',x.k));
    if(x.list)x.list.forEach(function(t,i){if(i)val.appendChild(H('br'));val.appendChild(H('span','loc',t));});else parts(val,x.v);row.appendChild(val);rec.appendChild(row);});b.appendChild(rec);}
  var acts=H('div','acts');(r.actions||[]).forEach(function(a){var e=H('button',a.primary?'btn pri':a.link?'go':'btn',a.label);e.type='button';
    e.setAttribute('data-act',JSON.stringify({act:a.act,target:r.id}));acts.appendChild(e);});b.appendChild(acts);
  d.appendChild(b);if(r.open)d.open=true;
  d.addEventListener('toggle',function(){if(d.open)drawIn(d);});
  return d;}
/* The whole page body: the strip, then each section of rows. Jumps are made here, not by the browser (see nav). */
function decisions(el,page){if(typeof el==='string')el=document.querySelector(el);el.innerHTML='';el.classList.add('dif-dec');
  var a=H('section','grp top');a.id='s-answer';a.setAttribute('data-sec','');a.appendChild(H('div','eyebrow',page.window_label));
  var ans=H('div','ans');(page.strip||[]).forEach(function(c){var x=H('a','af');x.href='#'+c.href;x.setAttribute('data-jump',c.href);x.appendChild(H('span','eyebrow',c.label));
    var fig=H('span','fig-l');if(c.dot)fig.appendChild(H('span','mk'));fig.appendChild(H('span',c.est?'est':null,c.text));x.appendChild(fig);ans.appendChild(x);});
  a.appendChild(ans);el.appendChild(a);
  (page.sections||[]).forEach(function(sec){var s=H('section','grp');s.id=sec.id;s.setAttribute('data-sec','');
    if(sec.title){var gh=H('div','gh');gh.appendChild(H('h2','h2',sec.title));if(sec.note)gh.appendChild(H('span','muted',sec.note));s.appendChild(gh);}
    if(sec.empty)s.appendChild(H('div','empty',sec.empty));
    if(sec.rows&&sec.rows.length){var rows=H('div','rows');sec.rows.forEach(function(r){rows.appendChild(decisionRow(r));});s.appendChild(rows);}
    el.appendChild(s);});
  el.addEventListener('click',function(e){var j=e.target.closest&&e.target.closest('[data-jump]');if(!j)return;var t=document.getElementById(j.getAttribute('data-jump'));
    if(!t)return;e.preventDefault();t.scrollIntoView({block:'start'});});
  [].forEach.call(el.querySelectorAll('details.dec[open]'),drawIn);
  return el;}

var DIF=window.DIF=window.DIF||{};
DIF.decisions=decisions;DIF.decisionRow=decisionRow;DIF.fork=fork;DIF.dots=dots;
})();
