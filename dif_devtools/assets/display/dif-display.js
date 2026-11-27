/* DIF data display — formatting + charts. No dependencies. window.DIF */
(function(){
'use strict';
var NS='http://www.w3.org/2000/svg';
var PAL=['#E07A5F','#2A78D6','#1BAF7A','#6250D6','#EDA100','#E87BA4','#008300','#B04BC4'];
var SPECIAL={other:'#CFC6B4',none:'#A9A9A9',unalloc:'#6B6B6B'};
var CLOUD={AWS:'#E07A5F',GCP:'#2A78D6',Azure:'#1BAF7A',OCI:'#6250D6'};
var BAR='#A3AAB8',FOCUS='#E07A5F',LINE='#3D5A80';
var SYM='$',SYMS={USD:'$',CAD:'CA$',EUR:'€',GBP:'£',AUD:'A$'};
/* The currency symbol for every format below. Unknown codes are written out: "SEK 12.00". */
function currency(code){SYM=SYMS[code]||(code?code+' ':'$');return SYM;}

/* Half up from the decimal the float stands for: (1.035).toFixed(2) is "1.03", since 1.035 is stored as 1.03499... */
function fx(a,d){return (Math.round(+(a.toFixed(9)+'e'+d))/Math.pow(10,d)).toFixed(d);}
function money(v,o){o=o||{};var a=Math.abs(+v||0),s=v<0?'−':'';
  if(a>=1e6)return s+SYM+fx(a/1e6,a>=1e7?1:2)+'M';
  if(a>=1000)return s+SYM+Math.round(a).toLocaleString('en-US');
  if(a>=0.01||a===0)return s+SYM+fx(a,2);
  if(!o.exact)return '<'+SYM+'0.01';
  var d=Math.min(12,1-Math.floor(Math.log10(a)));return s+SYM+a.toFixed(d).replace(/0+$/,'');}
function signed(v){if(Math.abs(v)<0.005)return 'flat';return (v>0?'+':'−')+money(Math.abs(v));}
function pct(now,before){if(!before)return now?'new':'—';var p=(now-before)/Math.abs(before)*100,a=Math.abs(p);
  if(a<0.5)return 'flat';return (p>0?'+':'−')+(a>=10?Math.round(a):fx(a,1))+'%';}
function axisMoney(v){if(v===0)return SYM+'0';if(v>=1e6)return SYM+(+(v/1e6).toFixed(1))+'M';if(v>=1000)return SYM+(+(v/1000).toFixed(1))+'K';
  if(v>=1)return SYM+(+v.toFixed(1));return SYM+(+v.toPrecision(2));}
function axisPct(v){return Math.round(v)+'%';}
function nice(max,count){var raw=max/count,p=Math.pow(10,Math.floor(Math.log10(raw))),m=raw/p,
  st=(m<=1?1:m<=2?2:m<=2.5?2.5:m<=5?5:10)*p,out=[];
  for(var v=0;;v+=st){out.push(+v.toFixed(10));if(v>=max-1e-9)break;}return out;}
function S(tag,at,par){var e=document.createElementNS(NS,tag);for(var k in at)e.setAttribute(k,at[k]);if(par)par.appendChild(e);return e;}
function H(tag,cls,txt){var e=document.createElement(tag);if(cls)e.className=cls;if(txt!=null)e.textContent=txt;return e;}

/* Series order = stack order = legend order: largest in the focus period first, specials (Other, untagged, unowned) last. */
function prep(series,o){var n=series[0].values.length,li=o.focus==null||o.focus<0||o.focus>=n?n-1:o.focus,k=0;
  var s=series.map(function(x){var t=0;x.values.forEach(function(v){t+=Math.abs(v)});return Object.assign({},x,{_t:t,_l:Math.abs(x.values[li]||0)});});
  s.sort(function(a,b){var sa=a.kind?1:0,sb=b.kind?1:0;return (sa-sb)||(b._l-a._l)||(b._t-a._t);});
  s.forEach(function(x){if(!x.color)x.color=x.kind?SPECIAL[x.kind]:(o.cloud&&CLOUD[x.name])?CLOUD[x.name]:PAL[k++%PAL.length];});
  return s;}

var tip;function getTip(){if(!tip){tip=H('div','dif-tip');document.body.appendChild(tip);}return tip;}
function moveTip(e){var t=getTip(),x=e.clientX+14,y=e.clientY+14,r=t.getBoundingClientRect();
  if(x+r.width>innerWidth-8)x=e.clientX-r.width-14;if(y+r.height>innerHeight-8)y=e.clientY-r.height-14;t.style.left=x+'px';t.style.top=y+'px';}
function showTip(e,head,total,rows,fmt){var t=getTip();t.innerHTML='';t.appendChild(H('div','th',head));
  if(total!=null)t.appendChild(H('div','tt',total));
  rows.slice(0,6).forEach(function(r){var d=H('div','tr'),i=H('i');i.style.background=r.c;d.appendChild(i);d.appendChild(H('span','n',r.n));d.appendChild(H('span','v',fmt(r.v)));t.appendChild(d);});
  if(rows.length>6)t.appendChild(H('div','more',(rows.length-6)+' more'));
  t.classList.add('on');moveTip(e);}
function hideTip(){if(tip)tip.classList.remove('on');}

var charts=[];var ro=window.ResizeObserver?new ResizeObserver(function(es){es.forEach(function(e){var el=e.target;if(el._w!==el.clientWidth){el._w=el.clientWidth;el._draw();}});}):null;
function mount(el,cfg,draw){el.innerHTML='';el.classList.add('chart');var plot=H('div','dif-plot');el.appendChild(plot);
  el._c=cfg;el._plot=plot;el._draw=function(){draw(el);};charts.push(el);if(ro)ro.observe(plot);plot._draw=el._draw;el._draw();return el;}

function axes(svg,ticks,top,L,R,T,ph,W,fmt,lo){lo=lo||0;ticks.forEach(function(t){var y=T+ph-((t-lo)/(top-lo))*ph;
  S('line',{x1:L,x2:W-R,y1:y,y2:y,'class':t===0?'ax':'gl'},svg);S('text',{x:L-6,y:y+3.5,'text-anchor':'end','class':'tk'},svg).textContent=fmt(t);});}

function drawBars(el){var c=el._c,box=el._plot,W=box.clientWidth;if(!W)return;box.innerHTML='';
  var narrow=W<520,Ht=c.height||(narrow?150:180),fmt=c.pct?pctTxt:money,afmt=c.pct?axisPct:axisMoney;
  var ss=c._s,n=c.labels.length,L=narrow?34:42,R=2,T=c.caps?18:6,B=20,pw=W-L-R,ph=Ht-T-B,tot=[],neg=[],i;
  for(i=0;i<n;i++){tot[i]=0;neg[i]=0;ss.forEach(function(s){var v=s.values[i]||0;if(v>0)tot[i]+=v;else neg[i]+=v;});}
  /* Credits and refunds are negative: they stack below zero so every column still nets to the bill. */
  var low=Math.min.apply(null,neg),ticks=nice(c.max||Math.max(Math.max.apply(null,tot),-low)||1,narrow?3:4),st=ticks[1]-ticks[0];
  if(!c.max){var hi=Math.max.apply(null,tot);ticks=ticks.filter(function(t,k){return k===0||ticks[k-1]<hi-1e-9;});if(ticks.length<2)ticks.push(st);}
  for(var lo=0;lo>low+1e-9;){lo=+(lo-st).toFixed(10);ticks.unshift(lo);}
  var top=ticks[ticks.length-1],bot=ticks[0],Y=function(v){return T+ph-((v-bot)/(top-bot))*ph;};
  var svg=S('svg',{width:W,height:Ht,viewBox:'0 0 '+W+' '+Ht,role:'img','aria-label':c.label||''},box);
  axes(svg,ticks,top,L,R,T,ph,W,afmt,bot);
  var bw=pw/n,gap=Math.max(1,Math.min(10,bw*.24)),w=bw-gap,focus=c.focus==null?n-1:c.focus,single=ss.length===1&&!ss[0].color0;
  /* A period still in progress is drawn lighter and its label slanted, so a short month can't read as a fall. */
  var part=c.partial===true?n-1:c.partial==null||c.partial===false?-1:c.partial;
  var every=Math.max(1,Math.ceil(n/Math.max(1,Math.floor(pw/(c.labelW||30))))),bands=S('g',{},svg),g=S('g',{},svg),hits=S('g',{},svg);
  for(i=0;i<n;i++){(function(i){var x=L+i*bw+gap/2,up=Y(0),dn=Y(0),band=S('rect',{x:L+i*bw,y:T,width:bw,height:ph,'class':'band'},bands);
    ss.forEach(function(s){var v=s.values[i]||0;if(!v)return;var h=Math.abs(v)/(top-bot)*ph,y;
      if(v>0){y=up-h;up=y;}else{y=dn;dn+=h;}
      var r=S('rect',{x:x,y:y,width:w,height:Math.max(h-(ss.length>1?1:0),.6),rx:Math.min(2,w/4),fill:single?(i===focus?FOCUS:BAR):s.color,'data-s':s.name},g);
      if(i===part)r.setAttribute('fill-opacity',.42);});
    if((n-1-i)%every===0){var tl=S('text',{x:x+w/2,y:Ht-5,'text-anchor':'middle','class':'tk'},svg);tl.textContent=c.labels[i];if(i===part)tl.setAttribute('font-style','italic');}
    var hit=S('rect',{x:L+i*bw,y:T,width:bw,height:ph+B,fill:'transparent'},hits);
    hit.addEventListener('mousemove',function(e){band.classList.add('on');
      var rows=ss.filter(function(s){return s.values[i]}).map(function(s){return {n:s.name,v:s.values[i],c:s.color}}).sort(function(a,b){return b.v-a.v});
      showTip(e,(c.titles||c.labels)[i]+(i===part?' · in progress':''),fmt(tot[i]+neg[i],{exact:true}),ss.length>1?rows:[],function(v){return fmt(v,{exact:true})});});
    hit.addEventListener('mouseleave',function(){band.classList.remove('on');hideTip();});})(i);}
  var net=tot.map(function(v,k){return v+neg[k];});
  (c.caps||[]).forEach(function(k){var j=k==='peak'?net.indexOf(Math.max.apply(null,net)):k==='last'?n-1:k;if(j<0||j>=n)return;
    S('text',{x:L+j*bw+bw/2,y:Y(tot[j])-6,'text-anchor':'middle','class':'cap'},svg).textContent=fmt(net[j]);});
  if(el._hl)highlight(el,el._hl);}
function pctTxt(v){return Math.round(v)+'%';}

function drawLine(el){var c=el._c,box=el._plot,W=box.clientWidth;if(!W)return;box.innerHTML='';
  var narrow=W<520,Ht=c.height||(narrow?130:150),n=c.values.length,L=narrow?34:42,R=10,T=14,B=20,pw=W-L-R,ph=Ht-T-B;
  var top=c.pct?100:nice(Math.max.apply(null,c.values)||1,3).pop(),ticks=c.pct?[0,50,100]:nice(top,3),fmt=c.pct?pctTxt:money;
  var svg=S('svg',{width:W,height:Ht,viewBox:'0 0 '+W+' '+Ht,role:'img','aria-label':c.label||''},box);
  axes(svg,ticks,top,L,R,T,ph,W,c.pct?axisPct:axisMoney);
  var step=pw/(n-1),pts=c.values.map(function(v,i){return [L+i*step,T+ph-v/top*ph];});
  S('path',{d:'M'+pts.map(function(p){return p.join(',')}).join('L')+'L'+pts[n-1][0]+','+(T+ph)+'L'+L+','+(T+ph)+'Z',fill:'rgba(61,90,128,.07)'},svg);
  var solid=c.partial&&n>1?pts.slice(0,-1):pts;
  S('path',{d:'M'+solid.map(function(p){return p.join(',')}).join('L'),fill:'none',stroke:LINE,'stroke-width':2,'stroke-linejoin':'round'},svg);
  if(c.partial&&n>1)S('path',{d:'M'+pts.slice(-2).map(function(p){return p.join(',')}).join('L'),fill:'none',stroke:LINE,'stroke-width':2,'stroke-dasharray':'2 4'},svg);
  var lp=pts[n-1];S('circle',{cx:lp[0],cy:lp[1],r:4,fill:c.partial?'#fff':FOCUS,stroke:c.partial?FOCUS:'#fff','stroke-width':2},svg);
  S('text',{x:lp[0],y:lp[1]-9,'text-anchor':'end','class':'cap'},svg).textContent=fmt(c.values[n-1]);
  var every=Math.max(1,Math.ceil(n/Math.max(1,Math.floor(pw/(c.labelW||30)))));
  c.labels.forEach(function(l,i){if((n-1-i)%every===0)S('text',{x:L+i*step,y:Ht-5,'text-anchor':'middle','class':'tk'},svg).textContent=l;});
  var dot=S('circle',{r:3.5,fill:LINE,opacity:0},svg),hit=S('rect',{x:L-step/2,y:T,width:pw+step,height:ph+B,fill:'transparent'},svg);
  hit.addEventListener('mousemove',function(e){var r=svg.getBoundingClientRect(),i=Math.max(0,Math.min(n-1,Math.round((e.clientX-r.left-L)/step)));
    dot.setAttribute('cx',pts[i][0]);dot.setAttribute('cy',pts[i][1]);dot.setAttribute('opacity',1);showTip(e,(c.titles||c.labels)[i]+(c.partial&&i===n-1?' · in progress':''),fmt(c.values[i]),[],fmt);});
  hit.addEventListener('mouseleave',function(){dot.setAttribute('opacity',0);hideTip();});}

function highlight(el,name){el._hl=name;el._plot.querySelectorAll('[data-s]').forEach(function(r){r.style.opacity=!name||r.getAttribute('data-s')===name?1:.18;});}
function legend(el,ss,focus,fmt){var lg=H('div','legend');ss.forEach(function(s){var k=H('span','key'),sw=H('span','sw');sw.style.background=s.color;
  k.appendChild(sw);k.appendChild(H('span',null,s.name));k.appendChild(H('span','kv',fmt(s.values[focus])));
  k.addEventListener('mouseenter',function(){highlight(el,s.name)});k.addEventListener('mouseleave',function(){highlight(el,null)});lg.appendChild(k);});el.appendChild(lg);}

function bars(el,cfg){if(typeof el==='string')el=document.querySelector(el);cfg._s=prep(cfg.series,cfg);mount(el,cfg,drawBars);
  if(cfg._s.length>1&&cfg.legend!==false)legend(el,cfg._s,cfg.focus==null?cfg.labels.length-1:cfg.focus,cfg.pct?pctTxt:money);return el;}
function line(el,cfg){if(typeof el==='string')el=document.querySelector(el);return mount(el,cfg,drawLine);}
function spark(el,values,o){if(typeof el==='string')el=document.querySelector(el);o=o||{};var w=o.width||120,h=o.height||30,n=values.length,mx=Math.max.apply(null,values)||1,bw=w/n;
  var svg=S('svg',{width:w,height:h,viewBox:'0 0 '+w+' '+h,'aria-hidden':'true'});
  values.forEach(function(v,i){var bh=Math.max(1,Math.max(0,v)/mx*h),r=S('rect',{x:i*bw+1,y:h-bh,width:Math.max(1,bw-2),height:bh,rx:1,fill:i===n-1?FOCUS:BAR},svg);if(o.partial&&i===n-1)r.setAttribute('fill-opacity',.42);});
  el.innerHTML='';el.appendChild(svg);}

/* Section nav: rail (wide) and menu (narrow) share links; the current section is marked; a link to a quiet row opens it.
   The jump is made here, not by the browser: a page shown from srcdoc (an editor panel) resolves "#id" against its
   host's address and would navigate away. A section picked near the bottom stays marked, since it can't scroll up to the line. */
function nav(){var links=[].slice.call(document.querySelectorAll('.nav-a')),picked=null,until=0;
  function mark(id){links.forEach(function(a){if(a.getAttribute('href')==='#'+id)a.setAttribute('aria-current','true');else a.removeAttribute('aria-current');});}
  function atBottom(){var d=document.documentElement;return window.scrollY+window.innerHeight>=d.scrollHeight-4;}
  links.forEach(function(a){a.addEventListener('click',function(e){var id=(a.getAttribute('href')||'').slice(1),t=id&&document.getElementById(id);if(!t)return;
    e.preventDefault();if(t.tagName==='DETAILS')t.open=true;t.scrollIntoView({block:'start'});
    var m=a.closest('.dif-menu');if(m)m.open=false;picked=id;until=Date.now()+900;mark(id);});});
  if(!window.IntersectionObserver)return;var secs=[].slice.call(document.querySelectorAll('[data-sec]'));
  var io=new IntersectionObserver(function(es){if(picked&&(Date.now()<until||atBottom())){mark(picked);return;}picked=null;
    es.forEach(function(e){if(e.isIntersecting)mark(e.target.id);});},{rootMargin:'-20% 0px -70% 0px'});
  secs.forEach(function(s){io.observe(s)});}
document.addEventListener('toggle',function(e){if(e.target.tagName==='DETAILS')e.target.querySelectorAll('.dif-plot').forEach(function(p){p._draw&&p._draw();});},true);
window.addEventListener('resize',function(){if(!ro)charts.forEach(function(c){c._draw()});});

window.DIF={money:money,signed:signed,pct:pct,currency:currency,order:function(series,o){return prep(series,o||{});},
  bars:bars,line:line,spark:spark,nav:nav,palette:PAL,special:SPECIAL};
})();
