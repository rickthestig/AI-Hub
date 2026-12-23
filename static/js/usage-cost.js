/* Usage and cost (hubstore/usage_cost.py, hub 1.54.0): a panel that opens from its figure on the Status page (before 1.74.0, under Usage by day;
   since then the budgets, quotas, prices and settings are a panel of their own on Settings, Usage and alerts). The tokens and cost agents reported in one
   month, one row per project, agent, model, computer or app, or (several people) person, with a bar for each day; CSV export; the soft monthly
   budgets and storage quotas with their state; and, folded away, adding a budget or a quota, the model prices and the settings. Costs are list
   prices. 1.71.0: on a hub for more than one person, a Person filter shows one person's usage alone (the exports follow it). Both looks load
   this script, before status.js. Every top-level name here starts with usageCost or USAGE_COST. */
const USAGE_COST_GROUPS={project:'By project',agent:'By agent',model:'By model',key:'By computer or app',person:'By person'};
const USAGE_COST_SCOPES={hub:'The whole hub',project:'A project',agent:'An agent',key:'A computer or app',person:'A person',people:'Each person'};
const USAGE_COST_QSCOPES={hub:'The whole hub',project:'A project',projects:'Each project',person:'A person',people:'Each person'};
const USAGE_COST_LEVELS={warn:['near its limit','warn'],over:['over','danger'],paused:['waits for several people','neutral']};
let usageCostBusy=false,usageCostLast=null;
function usageCostPrice(x){return fmtMoney(x,{min:0,max:4,convert:false})}   // a price list entry: US dollars only
function usageCostMoney(x){return fmtMoney(x,{under:true})}   // hub 1.217.0: static/js/display.js writes US dollars the way the person chose
function usageCostTokens(n){return n>=1e9?(n/1e9).toFixed(1)+'B':n>=1e6?(n/1e6).toFixed(1)+'M':n>=1e4?Math.round(n/1e3)+'K':n.toLocaleString()}
function usageCostBytes(n){for(const u of ['bytes','KB','MB','GB','TB']){if(n<1000||u==='TB')return u==='bytes'?n+' bytes':n.toFixed(1)+' '+u;n/=1000}}
function usageCostAmount(b,v){return b.metric==='cost'?usageCostMoney(v):usageCostTokens(v)+' tokens'}
function usageCostPill(level){const l=USAGE_COST_LEVELS[level];return l?pill(l[0],l[1]):null}
function usageCostDownload(out){
  const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([out.content],{type:out.mime}));a.download=out.filename;
  document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(a.href),10000);
  notice(`Exported ${out.count} ${out.count===1?'line':'lines'}`+(out.truncated?'. There were more: the export stops at 50,000.':'.'),out.truncated);
}
function usageCostSelect(id,label,options){
  const s=document.createElement('select');s.id=id;s.setAttribute('aria-label',label);
  for(const [v,t] of options){const o=el('option',t);o.value=v;s.append(o)}
  return s;
}
function usageCostField(text,input){const l=el('label',text);l.append(input);return l}
function usageCostInput(id,type,attrs={}){const i=document.createElement('input');i.id=id;i.type=type;for(const [k,v] of Object.entries(attrs))i.setAttribute(k,v);return i}
function usageCostPanel(){
  let box=$('usage-cost');
  if(box)return box;
  box=el('article',undefined,'panel');box.id='usage-cost';
  const head=el('div',undefined,'panel-heading'),month=usageCostSelect('usage-cost-month','Month',[]);
  month.onchange=run(()=>usageCostRefresh());
  head.append(el('h3','Usage and cost'),month);
  const by=usageCostSelect('usage-cost-by','Group by',Object.entries(USAGE_COST_GROUPS));by.onchange=run(()=>usageCostRefresh());
  const person=usageCostSelect('usage-cost-person','Person',[['','Everyone']]);person.hidden=true;person.onchange=run(()=>usageCostRefresh());
  const acts=el('div',undefined,'actions start'),all=el('button','Export every report','sm'),view=el('button','Export this view','sm'),backfill=el('button','Backfill past tokens','sm');
  all.type=view.type=backfill.type='button';
  backfill.id='usage-cost-backfill';backfill.hidden=true;
  backfill.title='Ask enrolled computers (client 1.26.0 or newer) to send past Claude Code and Codex token usage from their local transcripts';
  all.onclick=busyHandler(all,async()=>usageCostDownload(await api('usage_cost_export',{month:month.value,by:'entries',person:person.value})));
  view.onclick=busyHandler(view,async()=>usageCostDownload(await api('usage_cost_export',{month:month.value,by:by.value,person:person.value})));
  backfill.onclick=busyHandler(backfill,async()=>{
    const r=await api('usage_backfill_request',{days:400});
    const n=Number(r&&r.queued)||0,days=(r&&r.days)||400;
    notice(n?`Backfill queued for ${n} ${n===1?'computer':'computers'} (last ${days} days). Progress shows under Recent device tasks.`:'No enrolled computers were queued (none seen recently, or a backfill is already pending).');
  });
  acts.append(by,person,all,view,backfill);
  const sum=el('p','','muted small-note');sum.id='usage-cost-summary';
  const list=el('div',undefined,'rows');list.id='usage-cost-list';list.append(...skelRows(2));
  const budgets=el('div',undefined,'rows');budgets.id='usage-cost-budgets';
  const quotas=el('div',undefined,'rows');quotas.id='usage-cost-quotas';
  box.append(head,el('p','Tokens and cost your agents reported, priced at list prices (on a subscription plan: what the same work would cost through the API). Budgets alert; they never stop an agent.','muted small-note'),
    sum,acts,list);
  if(typeof plansMount==='function')plansMount(box);   // hub 1.256.0: Does my plan pay off? (static/js/plans.js)
  const limits=[el('h4','Monthly budgets'),budgets,usageCostBudgetForm(),el('h4','Storage quotas'),quotas,usageCostQuotaForm(),usageCostSettingsForm()];
  // 1.74.0: the report opens from its figure on Status, in a pop-up; budgets, quotas, prices and settings are on Settings, Usage and alerts.
  // An older page keeps them all in this one panel on Status.
  const home=typeof popupBody==='function'&&popupBody('usage-cost'),slot=typeof settingsSlot==='function'&&settingsSlot('usage-cost-limits');
  if(slot){
    const p=el('article',undefined,'panel');p.id='usage-cost-limits';
    p.append(el('h3','Budgets, quotas and prices'),el('p','Budgets alert when spending reaches their warning share and again when used up; they never stop an agent. Quotas cap stored files. Prices turn reported tokens into cost.','muted small-note'),...limits);
    slot.append(p);
  }else box.append(...limits);
  if(home)home.append(box);else ($('usage-days')||$('status-grid')).after(box);
  return box;
}
function usageCostRow(r,days,by){
  const row=el('div',undefined,'token-row'),info=el('span',undefined,'row-info'),head=el('span',undefined,'row-title');
  head.append(el('strong',r.name));
  if(r.unpriced_tokens)head.append(' ',pill('some unpriced','warn'));
  const meta=[usageCostMoney(r.cost),usageCostTokens(r.tokens)+' tokens',`${r.reports} ${r.reports===1?'report':'reports'}`];
  info.append(head,el('small',meta.join(' · '),'muted'));
  info.append(el('small',`Input ${usageCostTokens(r.input)} · output ${usageCostTokens(r.output)} · cache read ${usageCostTokens(r.cache_read)} · cache write ${usageCostTokens(r.cache_write)}`,'muted'));
  if(by!=='model'&&r.models.length)info.append(el('small','Models: '+r.models.join(', '),'muted'));
  const costly=r.per_day.some(d=>d.cost>0),vals=r.per_day.map(d=>costly?d.cost:d.tokens),top=Math.max(...vals)||1;
  const bars=el('div',undefined,'usage-bars');bars.setAttribute('role','img');
  bars.setAttribute('aria-label',`${costly?'Cost':'Tokens'} per day, ${days[0]} to ${days[days.length-1]}`);
  r.per_day.forEach((d,i)=>{
    const b=el('span',undefined,vals[i]?'':'zero');
    if(vals[i])b.style.height=Math.max(8,Math.round(100*vals[i]/top))+'%';
    b.title=days[i]+': '+(d.tokens?usageCostMoney(d.cost)+', '+usageCostTokens(d.tokens)+' tokens':'nothing');
    bars.append(b);
  });
  info.append(bars);
  row.append(icon(by==='project'?'project':by==='person'?'user':'device','row-ico'),info);
  return row;
}
function usageCostBudgetRow(b){
  const row=el('div',undefined,'token-row'),info=el('span',undefined,'row-info'),head=el('span',undefined,'row-title');
  head.append(el('strong',b.name));const p=usageCostPill(b.level);if(p)head.append(' ',p);
  const what=b.scope==='people'?`${usageCostAmount(b,b.amount)} each a month · ${b.people.length} ${b.people.length===1?'person':'people'} used some`+(b.people.length?`, the most ${b.share}%`:'')
    :`${usageCostAmount(b,b.used)} of ${usageCostAmount(b,b.amount)} this month (${b.share}%)`;
  info.append(head,el('small',`${USAGE_COST_SCOPES[b.scope]} · ${what} · alerts at ${b.warn_at}%`,'muted'));
  if(b.scope==='people'){
    const near=b.people.filter(x=>x.level!=='ok').slice(0,5);
    if(near.length)info.append(el('small',near.map(x=>`${x.name}: ${usageCostAmount(b,x.used)} (${x.share}%)`).join(' · '),'muted'));
  }
  const acts=el('div',undefined,'row-actions'),change=el('button','Change','sm'),remove=el('button','Remove','sm');change.type=remove.type='button';
  change.onclick=busyHandler(change,async()=>{
    // hub 1.211.0: one pop-up for both figures (static/js/ask.js)
    const f=await askForm({title:`Change the budget for ${b.name}`,yes:'Change budget',fields:[
      {name:'amount',label:`Monthly ${b.metric==='cost'?'budget in dollars':'budget in tokens'}`,type:'number',value:String(b.amount),required:true,whole:b.metric==='tokens'},
      {name:'warn',label:'Alert first at this share (1 to 99 %)',type:'number',value:String(b.warn_at),required:true,min:1,max:99}]});if(f===null)return;
    await api('usage_budget_set',{scope:b.scope,id:b.id,amount:Number(f.amount),metric:b.metric,warn_at:parseInt(f.warn,10)});notice('Budget changed.');await usageCostRefresh();
  });
  remove.onclick=busyHandler(remove,async()=>{if(!await askYesNo({title:`Remove the budget for ${b.name}?`,yes:'Remove budget',danger:true}))return;await api('usage_budget_remove',{id:b.id});notice('Budget removed.');await usageCostRefresh()});
  acts.append(change,remove);row.append(icon('alert','row-ico'),info,acts);
  return row;
}
function usageCostQuotaRow(q){
  const row=el('div',undefined,'token-row'),info=el('span',undefined,'row-info'),head=el('span',undefined,'row-title');
  head.append(el('strong',q.name));const p=usageCostPill(q.level);if(p)head.append(' ',p);
  const mode=q.mode==='block'?'refuses saves past it':'warns';
  if(q.each){
    info.append(head,el('small',`${USAGE_COST_QSCOPES[q.scope]} · ${usageCostBytes(q.bytes)} each · ${mode} · ${q.count} measured, ${q.over} over, ${q.warn} near`,'muted'));
    const near=q.each.filter(x=>x.level!=='ok').slice(0,5);
    if(near.length)info.append(el('small',near.map(x=>`${x.name}: ${usageCostBytes(x.used)} (${x.share}%)`).join(' · '),'muted'));
  }else info.append(head,el('small',`${usageCostBytes(q.used)} of ${usageCostBytes(q.bytes)} (${q.share}%) · ${mode} · alerts at ${q.warn_at}%`,'muted'));
  const acts=el('div',undefined,'row-actions'),change=el('button','Change','sm'),remove=el('button','Remove','sm');change.type=remove.type='button';
  change.onclick=busyHandler(change,async()=>{
    // hub 1.211.0: the size and a choice of warn or block in one pop-up; nothing to type but the number
    const f=await askForm({title:`Change the storage quota for ${q.name}`,yes:'Change quota',fields:[
      {name:'mb',label:'Storage quota in MB',type:'number',value:String(Math.round(q.bytes/1e6)),required:true},
      {name:'mode',label:'When the quota is reached',type:'choice',value:q.mode,required:true,options:[
        {value:'warn',label:'Warn',hint:'An alert and a warning on the save.'},{value:'block',label:'Block',hint:'Saves that add more past it are refused.'}]}]});if(f===null)return;
    await api('storage_quota_set',{scope:q.scope,id:q.id,bytes:Math.round(Number(f.mb)*1e6),mode:f.mode,warn_at:q.warn_at});notice('Quota changed.');await usageCostRefresh();
  });
  remove.onclick=busyHandler(remove,async()=>{if(!await askYesNo({title:`Remove the storage quota for ${q.name}?`,yes:'Remove quota',danger:true}))return;await api('storage_quota_remove',{id:q.id});notice('Quota removed.');await usageCostRefresh()});
  acts.append(change,remove);row.append(icon('file','row-ico'),info,acts);
  return row;
}
async function usageCostTargets(scope,select,text){   // the target of a budget or a quota: a list for projects, keys and people, a name for an agent
  const need=['project','key','person'].includes(scope);
  select.closest('label').hidden=!need;if(text)text.closest('label').hidden=scope!=='agent';
  if(!need)return;
  let items=[];
  if(scope==='project')items=(await api('list_projects')).map(p=>[p.id,p.name]);
  if(scope==='key')items=(await api('tokens_list')).map(k=>[k.id,k.label]);
  if(scope==='person')items=(await api('people_list')).people.map(u=>[u.id,u.name]);
  select.replaceChildren(...items.map(([v,t])=>{const o=el('option',t);o.value=v;return o}));
}
function usageCostBudgetForm(){
  const more=document.createElement('details'),form=document.createElement('form');form.id='usage-cost-budget-form';
  more.append(el('summary','Add a budget'),form);
  const scope=usageCostSelect('usage-budget-scope','For',[]),target=usageCostSelect('usage-budget-target','Which',[]),agent=usageCostInput('usage-budget-agent','text',{maxlength:'200',placeholder:'claude'});
  const metric=usageCostSelect('usage-budget-metric','Measured in',[['cost','US dollars'],['tokens','Tokens']]);
  const amount=usageCostInput('usage-budget-amount','number',{min:'0',step:'any',required:''}),warn=usageCostInput('usage-budget-warn','number',{min:'1',max:'99',step:'1',value:'80'});
  const p1=el('div',undefined,'field-pair'),p2=el('div',undefined,'field-pair'),p3=el('div',undefined,'field-pair');
  p1.append(usageCostField('For',scope),usageCostField('Which',target));p1.append(usageCostField('Agent name',agent));
  p2.append(usageCostField('Measured in',metric),usageCostField('Monthly amount',amount));p3.append(usageCostField('Alert first at this share (%)',warn));
  scope.onchange=run(()=>usageCostTargets(scope.value,target,agent));
  const acts=el('div',undefined,'actions start'),add=el('button','Add budget');add.type='submit';acts.append(add);
  form.append(p1,p2,p3,acts);
  more.addEventListener('toggle',()=>{if(more.open)usageCostTargets(scope.value,target,agent).catch(e=>notice(e.message,true))});
  form.onsubmit=busyHandler(add,async()=>{
    const s=scope.value,t=s==='agent'?agent.value.trim():['project','key','person'].includes(s)?target.value:'';
    await api('usage_budget_set',{scope:s,target:t,amount:Number(amount.value),metric:metric.value,warn_at:parseInt(warn.value,10)||80});
    notice('Budget added.');amount.value='';await usageCostRefresh();
  });
  return more;
}
function usageCostQuotaForm(){
  const more=document.createElement('details'),form=document.createElement('form');form.id='usage-cost-quota-form';
  more.append(el('summary','Add a storage quota'),form);
  const scope=usageCostSelect('usage-quota-scope','For',[]),target=usageCostSelect('usage-quota-target','Which',[]);
  const size=usageCostInput('usage-quota-size','number',{min:'1',step:'any',required:''}),unit=usageCostSelect('usage-quota-unit','Unit',[['1000000','MB'],['1000000000','GB']]);
  const mode=usageCostSelect('usage-quota-mode','When it is reached',[['warn','Warn: an alert and a warning on the save'],['block','Block: refuse saves that add more']]);
  const warn=usageCostInput('usage-quota-warn','number',{min:'1',max:'99',step:'1',value:'90'});
  const p1=el('div',undefined,'field-pair'),p2=el('div',undefined,'field-pair'),p3=el('div',undefined,'field-pair');
  p1.append(usageCostField('For',scope),usageCostField('Which',target));
  p2.append(usageCostField('Size',size),usageCostField('Unit',unit));p3.append(usageCostField('When it is reached',mode),usageCostField('Alert first at this share (%)',warn));
  scope.onchange=run(()=>usageCostTargets(scope.value,target,null));
  const acts=el('div',undefined,'actions start'),add=el('button','Add quota');add.type='submit';acts.append(add);
  form.append(p1,p2,p3,el('p','A project counts every stored version its history keeps; a person, the file versions their keys saved; the hub, every stored file. Deleting files and pruning always pass, and the portal is never refused.','muted small-note'),acts);
  more.addEventListener('toggle',()=>{if(more.open)usageCostTargets(scope.value,target,null).catch(e=>notice(e.message,true))});
  form.onsubmit=busyHandler(add,async()=>{
    const s=scope.value,t=['project','person'].includes(s)?target.value:'';
    await api('storage_quota_set',{scope:s,target:t,bytes:Math.round(Number(size.value)*Number(unit.value)),mode:mode.value,warn_at:parseInt(warn.value,10)||90});
    notice('Quota added.');size.value='';await usageCostRefresh();
  });
  return more;
}
function usageCostSettingsForm(){
  const more=document.createElement('details');more.id='usage-cost-settings';
  more.append(el('summary','Prices and settings'));
  const prices=el('div',undefined,'rows');prices.id='usage-cost-prices';
  const form=document.createElement('form');form.id='usage-cost-price-form';
  const model=usageCostInput('usage-price-model','text',{maxlength:'100',required:'',placeholder:'claude-sonnet-4-6'}),inp=usageCostInput('usage-price-input','number',{min:'0',step:'any',required:''}),
    out=usageCostInput('usage-price-output','number',{min:'0',step:'any',required:''});
  const p1=el('div',undefined,'field-pair'),p2=el('div',undefined,'field-pair');
  p1.append(usageCostField('Model (matches names that start with it)',model));p2.append(usageCostField('Input, in US dollars per million tokens',inp),usageCostField('Output, in US dollars per million tokens',out));
  const a1=el('div',undefined,'actions start'),save=el('button','Save price');save.type='submit';a1.append(save);
  form.append(p1,p2,el('p','Cache reads cost a tenth of the input price and cache writes 1.25 times it, unless the price list says otherwise.','muted small-note'),a1);
  form.onsubmit=busyHandler(save,async()=>{await api('usage_price_set',{model:model.value.trim(),input:Number(inp.value),output:Number(out.value)});notice('Price saved.');model.value='';await usageCostRefresh()});
  const sform=document.createElement('form');sform.id='usage-cost-settings-form';
  const keep=usageCostInput('usage-cost-keep','number',{min:'30',max:'3650',step:'1',required:''}),own=usageCostSelect('usage-cost-own','People see their own usage',[['on','Yes, on their own page'],['off','No']]);
  const p3=el('div',undefined,'field-pair');p3.append(usageCostField('Keep token reports this many days',keep),usageCostField('People see their own usage and budget',own));
  const a2=el('div',undefined,'actions start'),ss=el('button','Save settings'),tz=el('button','Months start at my midnight');ss.type='submit';tz.type='button';a2.append(ss,tz);
  const tzNote=el('p','','muted small-note');tzNote.id='usage-cost-tz';
  sform.append(p3,tzNote,a2);
  sform.onsubmit=busyHandler(ss,async()=>{
    const args={keep_days:parseInt(keep.value,10)};if(!own.closest('label').hidden)args.people_see_own=own.value;
    await api('usage_cost_settings_set',args);notice('Settings saved.');await usageCostRefresh();
  });
  tz.onclick=busyHandler(tz,async()=>{await api('usage_cost_settings_set',{tz_minutes:-new Date().getTimezoneOffset()});notice('Months now start at midnight in your time zone.');await usageCostRefresh()});
  more.append(el('h4','Model prices'),prices,form,el('h4','Settings'),sform);
  return more;
}
function usageCostPrices(list){
  const box=$('usage-cost-prices');box.replaceChildren();
  for(const p of list){
    const row=el('div',undefined,'token-row'),info=el('span',undefined,'row-info'),head=el('span',undefined,'row-title');
    head.append(el('strong',p.model));if(p.source==='owner')head.append(' ',pill('yours','info'));
    const cr=p.cache_read===null?p.input*0.1:p.cache_read,cw=p.cache_write===null?p.input*1.25:p.cache_write;
    info.append(head,el('small',`Input ${usageCostPrice(p.input)} · output ${usageCostPrice(p.output)} · cache read ${usageCostPrice(cr)} · cache write ${usageCostPrice(cw)} per million tokens`,'muted'));
    const acts=el('div',undefined,'row-actions'),rm=el('button','Remove','sm');rm.type='button';
    rm.onclick=busyHandler(rm,async()=>{if(!await askYesNo({title:`Remove the price of ${p.model}?`,text:'Its tokens then count as unpriced.',yes:'Remove price',danger:true}))return;await api('usage_price_set',{model:p.model,remove:true});await usageCostRefresh()});
    acts.append(rm);row.append(info,acts);box.append(row);
  }
  fold(box,{keep:4,noun:'prices',key:'usage-cost-prices'});
}
function usageCostOptions(select,entries,keep){
  const was=select.value;select.replaceChildren(...entries.map(([v,t])=>{const o=el('option',t);o.value=v;return o}));
  if(keep&&entries.some(([v])=>v===was))select.value=was;
}
async function usageCostRefresh(){
  if(usageCostBusy)return;
  usageCostBusy=true;
  try{
    usageCostPanel();
    const who=typeof portalWho==='function'?await portalWho():null;
    const bf=$('usage-cost-backfill');
    if(bf)bf.hidden=!(typeof portalMay!=='function'||portalMay('usage_backfill_request',who));
    const month=$('usage-cost-month').value||'',by=$('usage-cost-by').value||'project',ps=$('usage-cost-person');
    const view=()=>api('usage_cost',{month,by,person:ps.value});
    const [r,s]=await Promise.all([view().catch(e=>{if(!ps.value)throw e;ps.value='';return view()}),api('usage_cost_settings')]);   // a person removed since: everyone
    usageCostLast=r;
    usageCostOptions(ps,[['','Everyone'],...(r.people||[]).map(p=>[p.id,p.name])],false);ps.value=r.person||'';ps.hidden=r.mode!=='multi';
    usageCostOptions($('usage-cost-month'),r.months.map(m=>[m,new Date(m+'-15T12:00:00Z').toLocaleDateString(undefined,{month:'long',year:'numeric'})]),false);$('usage-cost-month').value=r.month;
    usageCostOptions($('usage-cost-by'),r.groups.map(g=>[g,USAGE_COST_GROUPS[g]]),false);$('usage-cost-by').value=r.by;
    for(const id of ['usage-budget-scope','usage-quota-scope'])usageCostOptions($(id),(id==='usage-budget-scope'?s.budget_scopes:s.quota_scopes).map(x=>[x,(id==='usage-budget-scope'?USAGE_COST_SCOPES:USAGE_COST_QSCOPES)[x]]),true);
    for(const [scope,target,text] of [['usage-budget-scope','usage-budget-target','usage-budget-agent'],['usage-quota-scope','usage-quota-target','']]){
      const sc=$(scope).value;$(target).closest('label').hidden=!['project','key','person'].includes(sc);if(text)$(text).closest('label').hidden=sc!=='agent';
    }
    const t=r.totals,label=$('usage-cost-month').selectedOptions[0]?.textContent||r.month;
    const one=r.person?(ps.selectedOptions[0]?.textContent||'One person')+', ':'';
    $('usage-cost-summary').textContent=t.reports?`${one}${label}: ${usageCostMoney(t.cost)} for ${usageCostTokens(t.tokens)} tokens in ${t.reports} ${t.reports===1?'report':'reports'}.`
      +(r.unpriced.length?` Not priced (no price for the model): ${r.unpriced.map(u=>`${u.model}, ${usageCostTokens(u.tokens)} tokens`).join('; ')}.`:''):'';
    const list=$('usage-cost-list');list.replaceChildren();
    for(const x of r.rows)list.append(usageCostRow(x,r.days,r.by));
    if(!r.rows.length&&r.person)list.append(emptyState('ill-inbox','No tokens reported for this person this month.','Pick Everyone to see the whole hub.',true));
    else if(!r.rows.length)list.append(emptyState('ill-inbox','No tokens reported this month.','Computers with AI Hub client 1.24.0 or later report what Claude Code and Codex use after each turn; other agents can call report_usage.',true));
    else fold(list,{keep:6,noun:USAGE_COST_GROUPS[r.by].replace('By ','')+'s',key:'usage-cost'});
    const bl=$('usage-cost-budgets');bl.replaceChildren(...r.budgets.items.map(usageCostBudgetRow));
    if(!r.budgets.items.length)bl.append(el('p','No budgets yet. A budget alerts when spending reaches its warning share and again when it is used up.','muted small-note'));
    if(!r.budgets.current&&r.budgets.items.length)bl.prepend(el('p','Budgets show this month\'s spending, whichever month the usage report shows.','muted small-note'));
    const ql=$('usage-cost-quotas');ql.replaceChildren(...r.quotas.map(usageCostQuotaRow));
    if(!r.quotas.length)ql.append(el('p','No storage quotas yet.','muted small-note'));
    usageCostPrices(s.prices);
    $('usage-cost-keep').value=String(s.settings.keep_days);$('usage-cost-own').value=s.settings.people_see_own;
    $('usage-cost-own').closest('label').hidden=s.mode!=='multi';
    const tzm=s.settings.tz_minutes;$('usage-cost-tz').textContent=`Months start at midnight ${tzm?'UTC'+(tzm>0?'+':'-')+String(Math.floor(Math.abs(tzm)/60)).padStart(2,'0')+':'+String(Math.abs(tzm)%60).padStart(2,'0'):'UTC'}.`;
  }finally{usageCostBusy=false}
  if(typeof plansRefresh==='function')await plansRefresh();
}
