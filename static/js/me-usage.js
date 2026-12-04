/* Your usage, on a person's own page (hub 1.54.0; static/me.html, hubweb/sso_ops.py me_usage, hubstore/usage_cost.py me_usage_of). The tokens and
   cost your agents reported in a month by agent, project and model, your monthly budget and your storage quota, when the hub's owner shows people
   their own usage. Costs are list prices; a budget alerts and never stops an agent. Uses me.js's helpers ($, el, notice, api, act). Classic script,
   no inline code. */
'use strict';
(()=>{
const money=x=>x>0&&x<0.01?'under $0.01':'$'+x.toLocaleString(undefined,{minimumFractionDigits:2,maximumFractionDigits:2});
const tokens=n=>n>=1e9?(n/1e9).toFixed(1)+'B':n>=1e6?(n/1e6).toFixed(1)+'M':n>=1e4?Math.round(n/1e3)+'K':n.toLocaleString();
const bytes=n=>{for(const u of ['bytes','KB','MB','GB','TB']){if(n<1000||u==='TB')return u==='bytes'?n+' bytes':n.toFixed(1)+' '+u;n/=1000}};
const LEVEL={warn:['Near its limit','pill-warn'],over:['Over','pill-danger']};
function line(x,what){
  const r=el('div',undefined,'token-row'),info=el('span',undefined,'row-info');
  info.append(el('strong',x.name),el('small',`${money(x.cost)} · ${tokens(x.tokens)} tokens · ${x.reports} ${x.reports===1?'report':'reports'}`,'muted'));
  r.dataset.what=what;r.append(info);return r;
}
function state(title,used,amount,share,level,extra){
  const r=el('div',undefined,'token-row'),info=el('span',undefined,'row-info'),head=el('span');
  head.append(el('strong',title));
  if(LEVEL[level])head.append(' ',el('span',LEVEL[level][0],'pill '+LEVEL[level][1]));
  info.append(head,el('small',`${used} of ${amount} (${share}%)`+(extra?' · '+extra:''),'muted'));r.append(info);return r;
}
async function show(month){
  let u;
  try{u=await api('me_usage',{month})}
  catch(x){$('me-usage-panel').hidden=true;return}   // an older hub
  const panel=$('me-usage-panel');
  if(!u.shown){panel.hidden=true;return}
  panel.hidden=false;
  const sel=$('me-usage-month');
  sel.replaceChildren(...u.months.map(m=>{const o=el('option',new Date(m+'-15T12:00:00Z').toLocaleDateString(undefined,{month:'long',year:'numeric'}));o.value=m;return o}));
  sel.value=u.month;
  const t=u.totals;
  $('me-usage-total').textContent=t.reports?`${money(t.cost)} for ${tokens(t.tokens)} tokens in ${t.reports} ${t.reports===1?'report':'reports'}`+(t.unpriced_tokens?`, ${tokens(t.unpriced_tokens)} of them without a price`:'')+'.':'Nothing reported this month.';
  const rows=[];
  if(u.budget){const b=u.budget,f=v=>b.metric==='cost'?money(v):tokens(v)+' tokens';rows.push(state(b.scope==='people'?'Your monthly budget (the same for each person)':'Your monthly budget',f(b.used),f(b.amount),b.share,b.level,'alerts at '+b.warn_at+'%'))}
  if(u.storage){const q=u.storage;rows.push(state('Your storage',bytes(q.used),bytes(q.bytes),q.share,q.level,q.mode==='block'?'saves that add more past it are refused':'a warning when you pass it'))}
  for(const [key,label] of [['agent','By agent'],['project','By project']])if(u[key].length){rows.push(el('h3',label));for(const x of u[key].slice(0,8))rows.push(line(x,key))}
  $('me-usage').replaceChildren(...rows);
  $('me-usage-note').textContent=u.note;
}
$('me-usage-month').onchange=act(null,()=>show($('me-usage-month').value));
show('');
})();
