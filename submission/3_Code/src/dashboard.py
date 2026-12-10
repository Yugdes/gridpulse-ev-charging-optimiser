"""Builds deliverables/dashboard/GridPulse_dashboard.html: one offline file, plotly.js inlined."""
import json, os
from plotly.offline import get_plotlyjs
from . import params as P, texts

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

CSS = """
:root{--paper:#F5F7F6;--ink:#17222E;--muted:#5C6773;--rule:#D5DCDF;--ai:#0F7B7A;--base:#9AA4AE;
--sun:#E2A31B;--re:#3E9B5A;--iex:#2F6DB5;--disc:#7B6BA8;--short:#C2453B;--card:#FFFFFF}
@media (prefers-color-scheme: dark){:root:not([data-theme="light"]){--paper:#0E1A22;--ink:#E6ECEF;--muted:#9AA9B4;
--rule:#2A3A45;--card:#13232D;--base:#6E7C88}}
*{box-sizing:border-box}body{margin:0;background:var(--paper);color:var(--ink);
font-family:"Segoe UI",system-ui,-apple-system,Roboto,sans-serif;font-size:15px;line-height:1.5}
.wrap{max-width:1240px;margin:0 auto;padding:28px 16px 60px}
h1,h2,.num{font-family:Bahnschrift,"DIN Alternate","Segoe UI",system-ui,sans-serif;font-weight:600;letter-spacing:-.01em}
h1{font-size:34px;margin:0 0 6px;line-height:1.15}h2{font-size:20px;margin:0 0 4px}
.lede{max-width:72ch;color:var(--muted);margin:0 0 6px}
.note{font-size:13px;color:var(--muted);border-left:3px solid var(--sun);padding:4px 10px;margin:12px 0 22px;max-width:90ch}
.controls{display:flex;flex-wrap:wrap;gap:14px 22px;align-items:end;padding:14px 0;border-top:1px solid var(--rule);
border-bottom:1px solid var(--rule);margin-bottom:22px;position:sticky;top:0;background:var(--paper);z-index:5}
label{font-size:13px;color:var(--muted);display:block;margin-bottom:3px}
select{max-width:100%}#tbl{overflow-x:auto}.panel{overflow:hidden}
select,button{font:inherit;color:var(--ink);background:var(--card);border:1px solid var(--rule);border-radius:6px;padding:6px 10px}
.seg button{border-radius:0;margin-left:-1px}.seg button:first-child{border-radius:6px 0 0 6px}
.seg button:last-child{border-radius:0 6px 6px 0}.seg button[aria-pressed=true]{background:var(--ai);color:#fff;border-color:var(--ai)}
:focus-visible{outline:3px solid var(--sun);outline-offset:2px}
.kpis{display:grid;grid-template-columns:repeat(4,1fr);gap:0;margin-bottom:28px;border:1px solid var(--rule);background:var(--card);border-radius:10px}
.kpi{padding:16px 18px;border-right:1px solid var(--rule)}.kpi:last-child{border-right:0}
.kpi .t{font-size:13px;color:var(--muted);min-height:3.2em}.kpi .num{font-size:30px;line-height:1.1;margin-top:4px}
.kpi .from{font-size:13px;color:var(--muted)}
.bullet{position:relative;height:10px;background:var(--rule);border-radius:5px;margin:12px 0 4px}
.bullet i{position:absolute;top:0;height:10px;border-radius:5px}.bullet b{position:absolute;top:-4px;width:2px;height:18px;background:var(--ink)}
.bl{font-size:12px;color:var(--muted);display:flex;justify-content:space-between}
.grid{display:grid;grid-template-columns:1fr 1fr;gap:26px}.panel{min-width:0}
.panel p{margin:0 0 6px;color:var(--muted);font-size:13.5px;max-width:70ch}.chart{height:330px}
.full{grid-column:1/-1}.read{font-size:13.5px;margin:0 0 8px;max-width:75ch}.read b{color:var(--ink)}
details.gloss{margin:0 0 22px;max-width:90ch;border:1px solid var(--rule);border-radius:8px;padding:10px 14px;background:var(--card)}
details.gloss summary{cursor:pointer;font-weight:600}details.gloss dl{margin:10px 0 0;display:grid;grid-template-columns:max-content 1fr;gap:6px 14px;font-size:14px}
details.gloss dt{font-weight:600}details.gloss dd{margin:0;color:var(--muted)}
@media (max-width:600px){details.gloss dl{grid-template-columns:1fr}details.gloss dd{margin-bottom:6px}}table{border-collapse:collapse;width:100%;font-size:14px}
th,td{padding:7px 8px;border-bottom:1px solid var(--rule);text-align:right}th:first-child,td:first-child{text-align:left}
th{font-weight:600;color:var(--muted)}td.good{color:var(--ai);font-weight:600}
@media (max-width:860px){.controls{position:static}.kpis{grid-template-columns:1fr 1fr}.kpi:nth-child(2){border-right:0}
.kpi:nth-child(-n+2){border-bottom:1px solid var(--rule)}.grid{grid-template-columns:1fr}h1{font-size:27px}}
@media (prefers-reduced-motion:reduce){*{transition:none!important}}
"""

JS = r"""
const S=DATA.summary, SER=DATA.series, KEYS=DATA.keys, NAMES=DATA.names;
const css=n=>getComputedStyle(document.documentElement).getPropertyValue(n).trim();
let cl='ALL', wk=0, pol='ai';
const fmt=(v,d=1)=>Number(v).toFixed(d);
function kpiSet(){
  const b= cl==='ALL'? S.baseline : S.baseline_clusters[KEYS.indexOf(cl)];
  const a= cl==='ALL'? S.ai : S.ai_clusters[KEYS.indexOf(cl)];
  const minb= cl==='ALL'? S.baseline.min_cluster_margin_pct : b.ebitda_margin_pct;
  const mina= cl==='ALL'? S.ai.min_cluster_margin_pct : a.ebitda_margin_pct;
  return [
   {t:'Demand served (reliability): share of requested energy and swaps we actually delivered',a:a.reliability_pct,b:b.reliability_pct,u:'%',tgt:89.7,lo:60,hi:100,good:'up',d:1},
   {t:'Energy lost in chargers, batteries and wires, as a share of energy bought',a:a.loss_pct,b:b.loss_pct,u:'%',tgt:8,lo:5,hi:12,good:'down',d:2},
   {t:cl==='ALL'?'Operating profit margin (EBITDA) in the weakest city':'Operating profit margin (EBITDA) in this city',a:mina,b:minb,u:'%',tgt:12,lo:0,hi:Math.max(40,mina+5),good:'up',d:1},
   {t:'Operating profit (EBITDA) per year, all cities',a:a.ebitda_cr,b:b.ebitda_cr,u:' cr',tgt:null,lo:0,hi:Math.max(a.ebitda_cr,b.ebitda_cr)*1.15,good:'up',d:0,pre:'Rs '}];
}
function drawKpis(){
  const el=document.getElementById('kpis'); el.innerHTML='';
  for(const k of kpiSet()){
    const pos=v=>Math.max(0,Math.min(100,(v-k.lo)/(k.hi-k.lo)*100));
    const met = k.tgt==null ? true : (k.good==='up'? k.a>=k.tgt : k.a<=k.tgt);
    el.insertAdjacentHTML('beforeend',`<div class="kpi"><div class="t">${k.t}</div>
     <div class="num">${k.pre||''}${fmt(k.a,k.d)}${k.u}</div>
     <div class="from">today ${k.pre||''}${fmt(k.b,k.d)}${k.u}${k.tgt!=null?`, target ${k.good==='up'?'≥':'≤'} ${k.tgt}${k.u}`:''}</div>
     <div class="bullet" role="img" aria-label="baseline ${fmt(k.b,k.d)}, with AI ${fmt(k.a,k.d)}">
      <i style="left:0;width:${pos(k.b)}%;background:var(--base)"></i>
      <i style="left:0;width:${pos(k.a)}%;background:${met?'var(--ai)':'var(--short)'};opacity:.85;height:4px;top:3px"></i>
      ${k.tgt!=null?`<b style="left:${pos(k.tgt)}%"></b>`:''}</div>
     <div class="bl"><span></span><span>${k.tgt==null?'':(met?'target met':'target missed')}</span></div></div>`);
  }
}
const L=()=>({margin:{l:48,r:12,t:10,b:36},paper_bgcolor:'rgba(0,0,0,0)',plot_bgcolor:'rgba(0,0,0,0)',
  font:{family:'Segoe UI, system-ui, sans-serif',size:12,color:css('--ink')},legend:{orientation:'h',y:-0.18},
  xaxis:{gridcolor:css('--rule'),type:'date'},yaxis:{gridcolor:css('--rule'),zeroline:false},hovermode:'x unified'});
const cfg={displayModeBar:false,responsive:true};
function slice(p,key){const s=SER[p];const n=168;const o=wk*n;const t=s.time.slice(o,o+n);
  let v; if(cl==='ALL'){v=t.map((_,i)=>KEYS.reduce((acc,_,c)=>acc+s[key][c][o+i],0));
    if(['soc','inv','price','iex_price'].includes(key)) v=v.map(x=>x/KEYS.length);}
  else v=s[key][KEYS.indexOf(cl)].slice(o,o+n); return [t,v];}
function drawCharts(){
  const p=pol;
  const mix=[['re_use','Renewable (open access)','--re'],['iex','IEX day-ahead','--iex'],['disc','DISCOM','--disc'],['bd','Battery discharge','--sun']];
  Plotly.react('mix',mix.map(([k,n,c])=>{const [t,v]=slice(p,k);return {x:t,y:v,name:n,stackgroup:'one',line:{width:0},fillcolor:css(c),hovertemplate:'%{y:.0f} MWh'}})
   .concat([(()=>{const [t,v]=slice(p,'demand');return {x:t,y:v,name:'Demand (delivered energy)',line:{color:css('--ink'),width:1.5,dash:'dot'}}})()]),
   {...L(),yaxis:{...L().yaxis,title:'MWh per hour'}},cfg);
  const [t1,s1]=slice(p,'soc'),[,i1]=slice(p,'inv'),[,s0]=slice('baseline','soc'),[,i0]=slice('baseline','inv');
  Plotly.react('soc',[{x:t1,y:s1.map(x=>x*100),name:'Battery charge, GridPulse',line:{color:css('--ai'),width:2}},
   {x:t1,y:s0.map(x=>x*100),name:'Battery charge, today',line:{color:css('--base'),width:1.5}}],
   {...L(),yaxis:{...L().yaxis,title:'% of usable MWh',range:[0,102]}},cfg);
  Plotly.react('inv',[{x:t1,y:i1.map(x=>x*100),name:'Charged packs, GridPulse',line:{color:css('--ai'),width:2}},
   {x:t1,y:i0.map(x=>x*100),name:'Charged packs, today',line:{color:css('--base'),width:1.5}},
   {x:[t1[0],t1[t1.length-1]],y:[5,5],name:'5% reserve',line:{color:css('--short'),dash:'dash',width:1}}],
   {...L(),yaxis:{...L().yaxis,title:'% of pack stock charged',range:[0,102]}},cfg);
  const [t2,pr]=slice(p,'iex_price'),[,dm]=slice(p,'demand'),[,sv]=slice(p,'served'),[,cp]=slice(p,'price');
  Plotly.react('price',[{x:t2,y:dm,name:'Demand',type:'bar',marker:{color:css('--rule')}},
   {x:t2,y:sv,name:'Served',type:'scatter',line:{color:css('--ai'),width:1.5}},
   {x:t2,y:pr,name:'IEX price (Rs/kWh)',yaxis:'y2',line:{color:css('--sun'),width:2}},
   {x:t2,y:cp,name:'Our DC tariff (Rs/kWh)',yaxis:'y2',line:{color:css('--disc'),width:1.5,dash:'dot'}}],
   {...L(),barmode:'overlay',yaxis:{...L().yaxis,title:'MWh per hour'},yaxis2:{overlaying:'y',side:'right',title:'Rs/kWh',
    gridcolor:'rgba(0,0,0,0)',range:[0,22]}},cfg);
}
function drawStress(i){
  const r=S.stress[i];
  document.getElementById('stressTitle').textContent=r.scenario;
  Plotly.react('stress',[{y:['Reliability %','Losses %','EBITDA margin %','Lowest cluster margin %'],
    x:[r.baseline_reliability,r.baseline_loss,r.baseline_margin,r.baseline_min_cluster_margin],name:'Today',type:'bar',orientation:'h',marker:{color:css('--base')}},
   {y:['Reliability %','Losses %','EBITDA margin %','Lowest cluster margin %'],
    x:[r.ai_reliability,r.ai_loss,r.ai_margin,r.ai_min_cluster_margin],name:'With GridPulse',type:'bar',orientation:'h',marker:{color:css('--ai')},
    text:[r.ai_reliability,r.ai_loss,r.ai_margin,r.ai_min_cluster_margin].map(v=>fmt(v)),textposition:'outside'}],
   {...L(),barmode:'group',xaxis:{gridcolor:css('--rule')},yaxis:{autorange:'reversed'},margin:{l:150,r:30,t:10,b:30},hovermode:false},cfg);
}
function table(){
  const rows=KEYS.map((k,i)=>{const b=S.baseline_clusters[i],a=S.ai_clusters[i];
   return `<tr><td>${NAMES[i]}</td><td>${fmt(b.reliability_pct)}</td><td class="good">${fmt(a.reliability_pct)}</td>
   <td>${fmt(b.loss_pct,2)}</td><td class="good">${fmt(a.loss_pct,2)}</td><td>${fmt(b.ebitda_margin_pct)}</td>
   <td class="good">${fmt(a.ebitda_margin_pct)}</td><td>${fmt(a.unserved_sessions_per_day,0)} (${fmt(b.unserved_sessions_per_day,0)})</td></tr>`}).join('');
  document.getElementById('tbl').innerHTML=`<table><thead><tr><th>Cluster</th><th>Reliability today %</th><th>With GridPulse %</th>
   <th>Losses today %</th><th>With GridPulse %</th><th>EBITDA margin today %</th><th>With GridPulse %</th><th>Charging sessions turned away per day, GridPulse (today)</th></tr></thead><tbody>${rows}</tbody></table>`;
}
function all(){drawKpis();drawCharts();}
document.getElementById('cl').addEventListener('change',e=>{cl=e.target.value;all();});
document.getElementById('wk').addEventListener('change',e=>{wk=+e.target.value;drawCharts();});
document.querySelectorAll('#pol button').forEach(b=>b.addEventListener('click',()=>{pol=b.dataset.p;
  document.querySelectorAll('#pol button').forEach(x=>x.setAttribute('aria-pressed',x===b));drawCharts();}));
document.getElementById('st').addEventListener('change',e=>drawStress(+e.target.value));
all();drawStress(0);table();
"""


def build(summary, series):
    data = {"summary": summary, "series": series, "keys": P.KEYS, "names": P.CLUSTERS}
    b, a = summary["baseline"], summary["ai"]
    f = texts.facts(summary)
    opts_c = "".join(f'<option value="{k}">{n}</option>' for k, n in zip(P.KEYS, P.CLUSTERS))
    opts_w = "".join(f'<option value="{i}">Week from 1 {w} 2025</option>' for i, w in enumerate(series["weeks"]))
    opts_s = "".join(f'<option value="{i}">{r["scenario"]}</option>' for i, r in enumerate(summary["stress"]))
    html = f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>GridPulse Dashboard</title>
<style>{CSS}</style><script>{get_plotlyjs()}</script></head><body><div class="wrap">
<h1>GridPulse: one plan a day for every hub, battery and bid</h1>
<p class="lede">An EV charging company runs fast-charging hubs and battery-swap stations in five Indian cities. Today it turns away
about {round(f['sess0'], -3):,.0f} charging sessions' worth of energy every day, mostly in the evening rush, because its power, batteries
and prices are planned with fixed rules. GridPulse is our software that plans tomorrow in advance. It predicts how much
energy drivers will want and how much solar, wind and market power will cost, then decides when to buy power, when to
charge batteries and spare swap packs, and how to set prices so some fleets charge at quieter times.</p>
<p class="lede">In our 2025 test, the share of demand served goes from {b['reliability_pct']:.1f}% to {a['reliability_pct']:.1f}%,
energy losses fall from {b['loss_pct']:.1f}% to {a['loss_pct']:.1f}%, and yearly operating profit rises by Rs {summary['ebitda_gain_cr']:.0f} crore.</p>
<p class="note">Please note: the operating data here is simulated by our code, because the case gave no real data. Demand, swaps,
solar and wind output, power prices and battery health are all simulated. The weather is real (Open-Meteo, 2021-2025).
We first tuned the simulation so that today's way of working matches the case exactly (78% of demand served, 10% energy
lost), then switched on GridPulse and changed nothing else. Every number on this page comes from running <code>python run_all.py</code>.</p>
<details class="gloss"><summary>What the terms on this page mean</summary><dl>
<dt>Reliability</dt><dd>Out of all the energy and battery swaps customers asked for, the share we actually delivered.</dd>
<dt>Losses</dt><dd>Energy we paid for that never reached a vehicle: heat in chargers, battery charging losses, idle packs slowly draining, and wiring losses.</dd>
<dt>EBITDA margin</dt><dd>Operating profit as a share of revenue, before interest, tax and depreciation. The company wants it above 12% in every city.</dd>
<dt>IEX</dt><dd>The Indian Energy Exchange, a power market where electricity for each hour of tomorrow is bought a day ahead. Prices swing from about Rs 2/kWh at noon (lots of solar) to the Rs 10/kWh cap in the evening.</dd>
<dt>DISCOM</dt><dd>The local electricity distribution company. It always supplies power, at a fixed tariff of Rs 4.5 to 8.2/kWh depending on the city.</dd>
<dt>Open-access renewables</dt><dd>Solar and wind power the company buys on long-term contracts. It pays for this power whether or not it uses it.</dd>
<dt>Grid connection limit</dt><dd>The maximum power a site can draw from the grid at once. In the evening rush this limit, not the number of chargers, is what turns cars away.</dd>
<dt>Stationary battery</dt><dd>A large battery at the hub that stores cheap energy and releases it when the grid connection is full.</dd>
<dt>Swap packs</dt><dd>Charged batteries kept at swap stations. A two- or three-wheeler rider swaps an empty pack for a full one in about a minute.</dd>
<dt>5% reserve</dt><dd>A rule from the case: 5% of charging capacity and charged packs is always kept free for priority fleets and emergencies.</dd>
<dt>Today's rules</dt><dd>How the company runs now: batteries on a fixed timer, packs charged the moment they return, power bought as a fixed share, flat prices.</dd>
</dl></details>
<div class="controls">
 <div><label for="cl">Pick a city</label><select id="cl"><option value="ALL">All five cities together</option>{opts_c}</select></div>
 <div><label for="wk">Pick a week to show in the charts</label><select id="wk">{opts_w}</select></div>
 <div><label>Compare</label><div class="seg" id="pol"><button data-p="ai" aria-pressed="true">With GridPulse</button><button data-p="baseline" aria-pressed="false">Today's rules</button></div></div>
</div>
<p class="read"><b>The four scorecards</b> compare today's rules with GridPulse over the whole of 2025, and change when you pick a city. In each card the grey bar is today, the coloured bar is GridPulse (teal if it meets the target, red if not) and the black line is the target.</p>
<section class="kpis" id="kpis" aria-label="Key results"></section>
<div class="grid">
 <div class="panel full"><h2>Where each hour's electricity comes from</h2>
 <p class="read"><b>What it shows:</b> each coloured layer is one source of electricity, hour by hour: green is solar and wind, blue is power bought on the exchange (IEX), purple is power from the local utility (DISCOM), and orange is the hub's own battery. The dotted line is what customers wanted.</p>
 <p class="read"><b>What to notice:</b> the flat top of the colours is the grid connection limit. In the evening the dotted line rises above it, and that gap is customers turned away. Switch between "With GridPulse" and "Today's rules" to see GridPulse fill the quiet midday hours and use the battery at the evening peak.</p>
 <div id="mix" class="chart"></div></div>
 <div class="panel"><h2>How full the hub battery is</h2>
 <p class="read"><b>What it shows:</b> how much energy is stored in the hub's battery, from empty (0%) to full (100%).</p>
 <p class="read"><b>What to notice:</b> under today's rules (grey) the battery may only charge from 10 am to 4 pm, and only if the grid has spare room, which is rare, so it mostly sits empty. GridPulse (teal) fills it when power is spare or cheap and empties it in the evening rush, when it helps most.</p>
 <div id="soc" class="chart"></div></div>
 <div class="panel"><h2>Charged swap batteries ready for riders</h2>
 <p class="read"><b>What it shows:</b> the share of swap packs that are charged and ready, hour by hour.</p>
 <p class="read"><b>What to notice:</b> today's rules try to keep every pack full, which wastes energy as they sit idle and fights the cars for the grid at peak. GridPulse keeps just enough ready for the next few hours. The red dashed line is the 5% reserve, which is never touched.</p>
 <div id="inv" class="chart"></div></div>
 <div class="panel full"><h2>Electricity price and customer demand</h2>
 <p class="read"><b>What it shows:</b> grey bars are customer demand each hour and the teal line is what was actually delivered. The orange line is the exchange (IEX) price and the dotted purple line is the price we charge drivers (right-hand scale, Rs/kWh).</p>
 <p class="read"><b>What to notice:</b> power costs about Rs 2/kWh at noon and up to Rs 10/kWh in the evening. GridPulse offers fleets a 15% discount to charge at cheaper times, and moves our daily price by at most 20%, as the case requires. Where the teal line sits below the grey bars, demand was not met.</p>
 <div id="price" class="chart"></div></div>
 <div class="panel full"><h2>What happens in a bad fortnight (stress tests)</h2>
 <p class="read">We hit the network with five 14-day shocks, such as a heat wave or a power-price spike, without warning the forecasts, and compared today's rules (grey) with GridPulse (teal). Longer teal bars are better on every row except losses, where shorter is better. Pick a scenario:</p>
 <p id="stressTitle" class="read"></p>
 <label for="st">Scenario</label><select id="st">{opts_s}</select><div id="stress" class="chart" style="height:260px"></div></div>
 <div class="panel full"><h2>Results city by city, whole of 2025</h2>
 <p class="read">Each city compared under today's rules and with GridPulse: share of demand served, energy lost, operating profit margin, and how many charging sessions' worth of energy are turned away each day (counting 30 kWh per session).</p>
 <div id="tbl"></div></div>
</div></div>
<script>const DATA={json.dumps(data, default=float)};</script><script>{JS}</script></body></html>"""
    out = os.path.join(ROOT, "deliverables", "dashboard", "GridPulse_dashboard.html")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    open(out, "w", encoding="utf-8").write(html)
    return out
