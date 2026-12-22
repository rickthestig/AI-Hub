/* Your usage, on a person's own page (hub 1.54.0; static/me.html, hubweb/sso_ops.py me_usage, hubstore/usage_cost.py me_usage_of). The tokens and
   cost your agents reported in a month by agent, project and model, your monthly budget and your storage quota, when the hub's owner shows people
   their own usage. Costs are list prices; a budget alerts and never stops an agent. 1.71.0: Your usage alerts (me_usage_alerts,
   hubstore/usage_alerts.py): lines on your own usage that alert you once when crossed, on your own alert destinations. Uses me.js's helpers
   ($, el, notice, api, act, row, button, when). Classic script, no inline code. */
'use strict';
(()=>{
const money=x=>fmtMoney(x,{under:true});   // hub 1.217.0: static/js/display.js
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
// ---- your usage alerts (hub 1.71.0) ----
const METERS=[['','Any limit'],['five_hour','The 5-hour limit'],['seven_day','The 7-day limit'],['spend_limit','A spend limit'],['monthly','A monthly limit'],['credits','Credits']];
const FIELDS={
  left:[['percent','At or under this share left (%)','number',{min:1,max:99,step:1,value:10}],['agent','Agent (empty: any)','text',{maxlength:64}],['meter','Which limit','select',METERS]],
  amount:[['metric','Measured in','select',[['cost','US dollars'],['tokens','Tokens']]],['amount','Amount','number',{min:0,step:'any',required:''}],['period','In','select',[['day','A day'],['week','A week (from Monday)'],['month','A month']]]],
  quiet:[['hours','Not seen for this many hours','number',{min:1,max:720,step:1,value:24}]],
  busy:[['measure','Counting','select',[['saves','Saves'],['tokens','Tokens']]],['amount','This many or more in a day','number',{min:1,step:1,required:''}],['times','And this many times your usual day (empty: any)','number',{min:1.5,max:100,step:'any'}]]};
function fields(kind){
  const box=$('me-ua-fields');box.replaceChildren();
  for(const [name,label,type,opts] of FIELDS[kind]||[]){
    const id='me-ua-f-'+name,l=el('label',label);l.htmlFor=id;
    let input;
    if(type==='select'){input=el('select');for(const [v,t] of opts){const o=el('option',t);o.value=v;input.append(o)}}
    else{input=el('input');input.type=type;input.autocomplete='off';for(const [k,v] of Object.entries(opts))input.setAttribute(k,String(v))}
    input.id=id;input.dataset.setting=name;box.append(l,input);
  }
}
function settings(kind){
  const out={};
  for(const i of $('me-ua-fields').querySelectorAll('[data-setting]')){const v=i.value.trim();if(i.type!=='number')out[i.dataset.setting]=v;else if(v!=='')out[i.dataset.setting]=Number(v)}
  if(kind==='busy'&&!out.times)out.times=0;
  return out;
}
async function alerts(){
  let r;
  try{r=await api('me_usage_alerts')}
  catch(x){$('me-ua').hidden=true;return}   // an older hub, or no longer shown
  if(!r.shown){$('me-ua').hidden=true;return}
  $('me-ua').hidden=false;$('me-ua-note').textContent=r.note;
  const kind=$('me-ua-kind');
  if(!kind.options.length){for(const k of r.kinds){const o=el('option',k.label);o.value=k.id;kind.append(o)}fields(kind.value)}
  const about=$('me-ua-about'),was=about.value;
  about.replaceChildren(...[['person','All my usage'],...r.keys.map(k=>['key:'+k.id,k.label])].map(([v,t])=>{const o=el('option',t);o.value=v;return o}));
  if([...about.options].some(o=>o.value===was))about.value=was;
  const rules=r.rules.map(x=>row(x.name,[x.kind_label,!x.enabled?'turned off':x.paused,x.crossed?'crossed now':''].filter(Boolean).join(' · '),
    button(x.enabled?'Turn off':'Turn on','',async()=>{await api('me_usage_alert_set',{id:x.id,kind:x.kind,scope:x.scope,target:x.target,settings:x.settings,enabled:!x.enabled});await alerts()}),
    button('Remove','',async()=>{if(!await askYesNo({title:`Remove your usage alert "${x.name}"?`,yes:'Remove alert',danger:true}))return;await api('me_usage_alert_remove',{id:x.id});notice('Usage alert removed.');await alerts()})));
  $('me-ua-rules').replaceChildren(...(rules.length?rules:[el('p','None yet. For example: when your agents have 10% of a limit left, or when you pass 20 US dollars in a day.','muted small-note')]));
  $('me-ua-add').hidden=r.rules.length>=r.max;
  const recent=r.recent.map(a=>row(a.title,when(a.at)+' · '+a.body));
  $('me-ua-recent').replaceChildren(...(recent.length?recent:[el('p','None yet.','muted small-note')]));
}
$('me-ua-kind').onchange=()=>fields($('me-ua-kind').value);
$('me-ua-form').onsubmit=act($('me-ua-save'),async()=>{
  const kind=$('me-ua-kind').value,about=$('me-ua-about').value,key=about.startsWith('key:')?about.slice(4):'';
  const r=await api('me_usage_alert_set',{kind,scope:key?'key':'person',target:key,settings:settings(kind)});
  notice(r.crossed?'Usage alert added. It is already crossed, so it alerts now.':'Usage alert added.');await alerts();
});
show('').then(alerts);
})();
