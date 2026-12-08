/* Usage by day (hubstore/usage_days.py, hub 1.34.0): a panel that opens from its figure on the Status page (before 1.74.0, under the overview). One row per computer, app or person with
   what they did in the period (saves, handoffs, quick tasks, skill uses), a bar for each day, the models and agents behind the saves, and a flag
   for whoever has gone quiet or saves far more than usual. "When to flag" sets both limits. Both looks load this script, before status.js. */
const USAGE_WORDS={saves:['save','saves'],handoffs_sent:['handoff sent','handoffs sent'],handoffs_taken:['handoff taken','handoffs taken'],
  tasks_sent:['quick task sent','quick tasks sent'],tasks_taken:['quick task taken','quick tasks taken'],skills_used:['skill use','skill uses']};
let usageDaysBusy=false,usageDaysLast=null;
function usageCount(field,n){return n+' '+USAGE_WORDS[field][n===1?0:1]}
function usageDaysPanel(){
  let box=$('usage-days');
  if(box)return box;
  box=el('article',undefined,'panel');box.id='usage-days';
  const head=el('div',undefined,'panel-heading'),range=document.createElement('select');
  range.id='usage-days-range';range.setAttribute('aria-label','Days shown');
  for(const n of [7,14,30]){const o=el('option',n+' days');o.value=String(n);range.append(o)}
  range.value='14';range.onchange=run(()=>usageDaysRefresh());
  head.append(el('h3','Usage by day'),range);
  const sum=el('p','','muted small-note');sum.id='usage-days-summary';
  const list=el('div',undefined,'rows');list.id='usage-days-list';list.append(...skelRows(2));
  const form=document.createElement('form');form.id='usage-days-flags';
  const pair=el('div',undefined,'field-pair');
  const quiet=document.createElement('input'),busy=document.createElement('input');
  for(const [input,id,max] of [[quiet,'usage-quiet-days',90],[busy,'usage-busy-saves',100000]]){input.id=id;input.type='number';input.min='0';input.max=String(max);input.step='1';input.required=true}
  const l1=el('label','Quiet after this many days without activity (0 = never)');l1.append(quiet);
  const l2=el('label','Busy at this many saves in one day (0 = never)');l2.append(busy);
  pair.append(l1,l2);
  const acts=el('div',undefined,'actions start'),save=el('button','Save');save.type='submit';acts.append(save);
  form.append(pair,acts);
  form.onsubmit=busyHandler(save,async()=>{
    const r=await api('usage_settings',{quiet_days:parseInt(quiet.value,10)||0,busy_saves:parseInt(busy.value,10)||0});
    notice(`Flags: quiet after ${r.quiet_days||'never'}${r.quiet_days?' day'+(r.quiet_days===1?'':'s'):''}, busy at ${r.busy_saves||'never'}${r.busy_saves?' saves a day':''}.`);
    await usageDaysRefresh();
  });
  box.append(head,el('p','What each computer, app and person did each day: saves, handoffs, quick tasks and skill uses.','muted small-note'),sum,list);
  // 1.74.0: the report opens from its figure on Status, in a pop-up; when to flag is on Settings, Usage and alerts. An older page keeps both here.
  const home=typeof popupBody==='function'&&popupBody('usage-days'),slot=typeof settingsSlot==='function'&&settingsSlot('usage-days-flag-panel');
  if(slot){
    const flags=el('article',undefined,'panel');flags.id='usage-days-flag-panel';
    flags.append(el('h3','When usage is flagged'),el('p','A computer, app or person is flagged in Usage by day when it goes quiet for this long, or saves this much in one day.','muted small-note'),form);
    slot.append(flags);
  }else{const more=document.createElement('details');more.append(el('summary','When to flag'),form);box.append(more)}
  if(home)home.append(box);else $('status-grid').after(box);
  return box;
}
function usageDaysRow(r,days){
  const row=el('div',undefined,'token-row'),info=el('span',undefined,'row-info'),head=el('span',undefined,'row-title');
  head.append(el('strong',r.who));
  for(const f of r.flags){
    if(f.kind==='quiet')head.append(pill('quiet since '+shortDate(f.last),'warn'));
    if(f.kind==='busy')head.append(pill(f.saves+' saves on '+f.day,'danger'));
  }
  const did=Object.keys(USAGE_WORDS).filter(k=>r.totals[k]).map(k=>usageCount(k,r.totals[k])+(k==='saves'&&r.projects>1?` in ${r.projects} projects`:''));
  const meta=el('small',undefined,'muted');meta.append(did.join(' · ')+(r.last?' · last ':''));if(r.last)meta.append(timeEl(r.last));
  info.append(head,meta);
  const who=[r.agents.length?'Agents: '+r.agents.join(', '):'',r.models.length?'Models: '+r.models.join(', '):''].filter(Boolean).join(' · ');
  if(who)info.append(el('small',who,'muted'));
  const bars=el('div',undefined,'usage-bars'),sums=r.per_day.map(d=>Object.values(d).reduce((a,b)=>a+b,0)),top=Math.max(1,...sums);
  bars.setAttribute('role','img');
  bars.setAttribute('aria-label',`Activity per day, ${days[0]} to ${days[days.length-1]}, busiest day ${Math.max(...sums)}`);
  r.per_day.forEach((d,i)=>{
    const b=el('span',undefined,sums[i]?'':'zero');
    if(sums[i])b.style.height=Math.max(8,Math.round(100*sums[i]/top))+'%';
    const parts=Object.keys(USAGE_WORDS).filter(k=>d[k]).map(k=>usageCount(k,d[k]));
    b.title=days[i]+': '+(parts.join(', ')||'nothing');
    bars.append(b);
  });
  info.append(bars);
  row.append(icon('device','row-ico'),info);
  return row;
}
async function usageDaysRefresh(){
  if(usageDaysBusy)return;
  usageDaysBusy=true;
  try{
    usageDaysPanel();
    const n=parseInt($('usage-days-range').value,10)||14;
    const r=await api('usage_days',{days:n,tz_minutes:-new Date().getTimezoneOffset()});usageDaysLast=r;   // the Status figure reads it
    $('usage-quiet-days').value=String(r.settings.quiet_days);$('usage-busy-saves').value=String(r.settings.busy_saves);
    const list=$('usage-days-list');list.replaceChildren();
    const flagged=r.rows.filter(x=>x.flags.length).length;
    const did=Object.keys(USAGE_WORDS).filter(k=>r.totals[k]).map(k=>usageCount(k,r.totals[k]));
    const all=r.rows.length+r.more;
    $('usage-days-summary').textContent=all?`Last ${n} days: ${did.join(', ')} by ${all} ${all===1?'computer, app or person':'computers, apps and people'}.`+(flagged?` ${flagged} flagged.`:''):'';
    for(const x of r.rows)list.append(usageDaysRow(x,r.days));
    if(!r.rows.length)list.append(emptyState('ill-inbox','Nothing in this period.','Saves, handoffs, quick tasks and skill uses show here by day.',true));
    else fold(list,{keep:6,noun:'computers and apps',key:'usage-days'});
  }finally{usageDaysBusy=false}
}
