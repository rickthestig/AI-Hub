/* Does my plan pay off? (hub 1.256.0; hubstore/plans.py, docs/does-my-plan-pay-off.md): in Usage and cost, under what was reported. A person writes down
   what a plan costs a month and the day it renews; the hub says what the same work would have cost by use since then and in the three periods before,
   and what is not in that figure. The hub decides whether enough is known for a verdict (state, why); this script only says it. No forecast and no advice.
   usage-cost.js mounts it and reads it again with its own refresh. Every top-level name here starts with plans or PLANS. */
const PLANS_METERS={five_hour:'5-hour limit',seven_day:'7-day limit',spend_limit:'Spend limit',monthly:'Monthly limit',credits:'Credits'};
let plansSeq=0,plansData=null;
function plansDate(day,opts){return new Date(day+'T12:00:00Z').toLocaleDateString(undefined,{month:'long',day:'numeric',timeZone:'UTC',...opts})}   // the hub's own day, never shifted by the browser's zone
function plansTimes(x){return (x<10?x.toFixed(1):String(Math.round(x)))+' times'}
function plansButton(text,fn,label){const b=el('button',text,'sm');b.type='button';if(label)b.setAttribute('aria-label',label);b.onclick=busyHandler(b,fn);return b}
/* "Set a price": the price list, with the model's name filled in. Also used by cost-stop.js. */
function plansPrice(model){
  const b=el('button','Set a price','link-button');b.type='button';
  b.onclick=()=>{
    if(typeof popupCloseAll==='function')popupCloseAll();
    if(typeof openHubSettings==='function')openHubSettings('usage','usage-cost-limits');
    const more=$('usage-cost-settings'),name=$('usage-price-model');
    if(more)more.open=true;
    if(name){name.value=model||'';const next=model?$('usage-price-input'):name;setTimeout(()=>{if(next){next.scrollIntoView({block:'center'});next.focus()}},60)}
  };
  return b;
}
function plansMount(box){
  if($('plans'))return;
  const part=el('section');part.id='plans';part.setAttribute('aria-labelledby','plans-title');
  const h=el('h4','Does my plan pay off?');h.id='plans-title';
  const list=el('div',undefined,'plans-list');list.id='plans-list';
  part.append(h,list);box.append(part);
}
function plansSince(n){return plansDate(n.start)}
/* The line that answers the question, for the period that runs. */
function plansVerdict(p){
  const n=p.now,line=el('p',undefined,'plans-verdict'),usd=usageCostMoney(n.cost),pay=usageCostMoney(p.usd);
  if(n.state==='worth')line.append(`Since ${plansSince(n)}: about `,el('strong',usd),` of work at list prices, ${plansTimes(n.times)} what you pay.`);
  else if(n.state==='early')line.append('About ',el('strong',usd),` of work for ${pay} so far, ${n.gone} of ${n.days} days gone.`);
  else if(n.state==='shared')line.append('About ',el('strong',usd),` of work since ${plansSince(n)}, also counted for ${plansNames(n.shared)}. `,...(n.together?[`Together you pay ${usageCostMoney(n.together.usd)}, and it is ${plansTimes(n.together.times)} that.`]:['So nothing can be said for this plan alone. ',...plansPick(p)]));
  else if(n.state==='none')line.append(`Nothing was reported since ${plansSince(n)}. Computers with the AI Hub client say what Claude Code and Codex use after each turn.`);
  else if(n.state==='gone')line.append(`The hub keeps token reports for ${plansData.keep_days} days, and this period is older.`);
  else line.append(`Too little is known since ${plansSince(n)} to say. `,...plansWhy(n,true));
  return line;
}
function plansNames(x){return x.length<2?x[0]||'':x.slice(0,-1).join(', ')+' and '+x[x.length-1]}
/* Two plans of one agent count the same work until each names its own computers. */
function plansPick(p){
  if(!portalMay('plan_set'))return [];
  const b=el('button','Choose its computers','link-button');b.type='button';b.setAttribute('aria-label','Choose the computers of '+p.name);b.onclick=busyHandler(b,()=>plansAsk(p,true));return [b];
}
function plansWhy(n,button){
  const out=[];
  if(n.why.includes('unpriced')){const m=n.unpriced[0]||{};out.push(`${usageCostTokens(n.unpriced_tokens)} of ${usageCostTokens(n.tokens)} tokens are of models without a price${m.model?', most of them '+m.model:''}. `);if(button&&portalMay('usage_price_set'))out.push(plansPrice(m.model),' ')}
  if(n.why.includes('silent'))out.push(`Nothing was reported on ${countNoun(n.silent,'day')} in a row, of ${button?countNoun(n.gone,'day')+' gone':n.days}. `);
  return out;
}
function plansBefore(p){
  const known=p.before.filter(b=>b.state!=='gone'&&b.state!=='none');
  if(!known.length)return null;
  const t=el('table',undefined,'data plans-table'),head=el('tr');
  for(const h of ['Before that','Work at list prices','Beside the plan']){const x=el('th',h);x.scope='col';head.append(x)}
  t.append(head);
  for(const b of p.before.filter(b=>b.state!=='gone')){
    const tr=el('tr'),far=b.start.slice(0,4)!==b.end.slice(0,4)?{year:'numeric'}:{};
    tr.append(el('td',`${plansDate(b.start,{month:'short',...far})} to ${plansDate(b.end,{month:'short',...far})}`));
    if(b.state==='none')tr.append(el('td','Nothing reported'),el('td','–'));
    else if(b.state==='unknown'){const td=el('td');td.colSpan=2;td.append('Too little known',el('small',plansWhy(b).join('').trim(),'muted'));tr.append(td)}
    else if(b.state==='shared')tr.append(el('td','about '+usageCostMoney(b.cost)),el('td','Also counted for '+plansNames(b.shared)));
    else tr.append(el('td','about '+usageCostMoney(b.cost)),el('td',plansTimes(b.times)));
    t.append(tr);
  }
  return t;
}
/* What the figure is made of, and always what is not in it. */
function plansNote(p){
  const n=p.now,out=el('p',undefined,'muted small-note plans-note'),not=[];
  if(n.computers)out.append(`Counted from ${countNoun(n.computers,'computer')}. `);
  if(p.board)not.push([`${countNoun(p.board,'run')} of board work`,!plansData.counting&&portalMay('cost_count_set')&&typeof costStopCount==='function'?costStopCount(plansRefresh):null]);   // hub 1.257.0
  if(n.unpriced_tokens&&!n.why.includes('unpriced'))not.push([`${usageCostTokens(n.unpriced_tokens)} tokens of models without a price`+(n.unpriced[0]?.model?` (${n.unpriced[0].model})`:''),portalMay('usage_price_set')?plansPrice(n.unpriced[0]?.model):null]);
  if(not.length){out.append('Not counted: ');not.forEach(([t,b],i)=>{out.append((i?', ':'')+t);if(b)out.append(' ',b)});out.append('. ')}
  out.append('By use you might have used less, or a cheaper model.');
  return out;
}
function plansCard(p){
  const card=el('div',undefined,'plans-card');card.dataset.plan=p.id;
  const head=el('div',undefined,'plans-head'),name=el('strong',p.name);head.append(name,el('span',`${p.name.toLowerCase().includes(p.agent_name.toLowerCase())?'':p.agent_name+', '}${usageCostMoney(p.usd)} a month`,'muted'));
  if(portalMay('plan_set')){
    const acts=el('span',undefined,'row-actions');
    acts.append(plansButton('Change',()=>plansAsk(p),'Change '+p.name),plansButton('Remove',async()=>{
      const got=await api('plan_delete',{id:p.id,undo:true});undoOffer(undoText(p.name,'Removed'),got,plansRefresh);await plansRefresh();
    },'Remove '+p.name));
    head.append(acts);
  }
  card.append(head,plansVerdict(p));
  const where=[p.person_name?`${p.person_name}'s computers`:'',p.keys.length?p.keys.map(k=>k.label).join(', '):''].filter(Boolean);
  if(where.length)card.append(el('p','Counts '+where.join(': ')+'.','muted small-note'));
  if(p.left.length)card.append(el('p',p.left.map(l=>`${PLANS_METERS[l.meter]||l.meter}: ${Math.round(l.left)}% left`+(l.resets?`, back ${plansBack(l.resets)}`:'')).join(' · '),'small-note plans-left'));
  const before=plansBefore(p);if(before)card.append(before);
  card.append(plansNote(p));
  return card;
}
function plansBack(at){return at*1000-Date.now()<20*3600e3?'at '+fmtTime(at):'on '+fmtDate(at,{weekday:true,year:false})}
/* Add or change a plan. Which computers is asked in a second question, only when it is not all of them. some: that is what the person came for. */
async function plansAsk(p,some=false){
  const d=plansData,agents=d.agents.map(a=>({value:a.id,label:a.name}));
  if(p&&!agents.some(a=>a.value===p.agent))agents.push({value:p.agent,label:p.agent_name});
  const people=d.mode==='multi'&&d.people.length;
  const f=await askForm({title:p?`Change ${p.name}`:'Add a plan',yes:p?'Save':'Add plan',fields:[
    {name:'name',label:'What do you call it?',value:p?p.name:'',required:true,maxlength:60,placeholder:'Claude Max'},
    {name:'agent',label:'For which agent?',type:'select',value:p?p.agent:'claude',required:true,options:agents},
    {name:'usd',label:'US dollars a month',type:'number',value:p?String(p.usd):'',required:true,min:.01,max:100000},
    {name:'day',label:'Day of the month it renews',type:'number',whole:true,value:p?String(p.day):'1',required:true,min:1,max:28,hint:'1 to 28. For the 29th to the 31st, pick 28.'},
    ...(people?[{name:'person',label:'Whose plan is it?',type:'select',value:p?p.person:'',options:[{value:'',label:'Not one person\'s'},...d.people.map(x=>({value:x.id,label:x.name}))]}]:[]),
    {name:'some',label:'Which computers use it?',type:'choice',value:some||!!(p&&p.keys.length),options:[{value:false,label:people?'All of them, or all of that person\'s':'All of them'},{value:true,label:'Only some',hint:'Leave out a computer where this agent is signed in with an API key: that work is paid by use, not by the plan.'}]}]});
  if(f===null)return;
  let keys=[];
  if(f.some){
    const was=p?p.keys:[],all=[...d.keys,...was.filter(k=>!d.keys.some(x=>x.id===k.id))];
    const g=await askForm({title:'Which computers use it?',yes:p?'Save':'Add plan',fields:all.map((k,i)=>({name:'k'+i,label:k.label,type:'checkbox',value:was.some(x=>x.id===k.id)}))});
    if(g===null)return;
    keys=all.filter((k,i)=>g['k'+i]).map(k=>k.id);
    if(!keys.length){notice('No computer was ticked, so nothing was saved.',true);return}
  }
  await api('plan_set',{name:f.name.trim(),agent:f.agent,usd:Number(f.usd),day:Number(f.day),keys,person:people?f.person||'':p?p.person:'',...(p?{id:p.id}:{})});
  notice(p?'Plan saved.':'Plan added.');await plansRefresh();
}
function plansDraw(){
  const box=$('plans-list');if(!box||!plansData)return;
  const may=portalMay('plan_set'),d=plansData;
  box.replaceChildren(...d.plans.map(plansCard));
  const add=may?plansButton(d.plans.length?'Add another plan':'Add a plan',()=>plansAsk(null)):null;if(add)add.id='plans-add';
  if(!d.plans.length)box.append(el('p','What do you pay for a plan? Add it and see what the same work would have cost by use.','muted small-note'));
  if(add)box.append(add);
}
async function plansRefresh(){
  if(!$('plans')||!portalMay('plan_worth'))return;
  const seq=++plansSeq;let got;
  try{got=await api('plan_worth')}catch(e){if(seq===plansSeq){if(/Unknown operation/.test(e.message))$('plans').hidden=true;else $('plans-list').replaceChildren(el('p','The plans could not be read: '+e.message,'muted small-note'))}return}
  if(seq!==plansSeq)return;   // a newer look came after this one
  plansData=got;plansDraw();
}
