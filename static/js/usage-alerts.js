/* Usage alerts (hubstore/usage_alerts.py, hub 1.71.0): a panel on Settings, Usage and alerts (on the Status page under Usage and cost before 1.74.0). Lines on usage that alert once when
   they are crossed: usage left at or under a share, tokens or cost over a day, week or month, a computer gone quiet, a busy day. Each rule
   alerts once per crossing and again only after it cleared; alerts go where Settings, Alerts sends the usage event, and to webhooks that want
   usage. On a hub for more than one person, people's own rules are listed too, with their owner. Both looks load this script, after
   usage-cost.js and before status.js. Every top-level name here starts with usageAlerts or USAGE_ALERTS. */
const USAGE_ALERTS_SCOPES={hub:'Everything',project:'A project',agent:'An agent',key:'A computer or app',person:'A person',people:'Each person'};
const USAGE_ALERTS_METERS={'':'Any limit',five_hour:'The 5-hour limit',seven_day:'The 7-day limit',spend_limit:'A spend limit',monthly:'A monthly limit',credits:'Credits'};
const USAGE_ALERTS_PERIODS={day:'A day',week:'A week (from Monday)',month:'A month'};
const USAGE_ALERTS_FIELDS={left:'usage-alert-left',amount:'usage-alert-amount-fields',quiet:'usage-alert-quiet',busy:'usage-alert-busy'};
let usageAlertsBusy=false,usageAlertsLast=null;
function usageAlertsWhen(t){return t?fmtDateTime(t):''}   // hub 1.217.0: static/js/display.js
function usageAlertsPanel(){
  let box=$('usage-alerts');
  if(box)return box;
  box=el('article',undefined,'panel');box.id='usage-alerts';
  const head=el('div',undefined,'panel-heading');head.append(el('h3','Usage alerts'));
  const list=el('div',undefined,'rows');list.id='usage-alerts-list';list.append(...skelRows(1));
  const recent=el('div',undefined,'rows');recent.id='usage-alerts-recent';
  box.append(head,el('p','Lines on usage that alert once when they are crossed, and again only after they clear: usage left running low, tokens or cost over an amount, a computer gone quiet, a busy day. Alerts go where Settings, Alerts sends the usage event, and to webhooks that want usage.','muted small-note'),
    list,usageAlertsForm(),el('h4','Latest alerts'),recent);
  const slot=typeof settingsSlot==='function'&&settingsSlot('usage-alerts');   // 1.74.0: on Settings, Usage and alerts; under Usage and cost before
  if(slot)slot.append(box);else ($('usage-cost')||$('usage-days')||$('status-grid')).after(box);
  return box;
}
function usageAlertsRow(r,may){
  const row=el('div',undefined,'token-row'),info=el('span',undefined,'row-info'),head=el('span',undefined,'row-title');
  head.append(el('strong',r.name));
  if(r.paused)head.append(' ',pill(r.enabled?'waits':'off','neutral'));
  else if(r.crossed)head.append(' ',pill(r.crossed===1?'crossed':`crossed for ${r.crossed}`,'warn'));
  const sub=[r.kind_label];
  if(r.owner)sub.push(`${r.owner.name}'s own`);
  if(r.paused&&r.enabled)sub.push(r.paused);
  if(r.crossed&&r.crossed_since)sub.push('since '+usageAlertsWhen(r.crossed_since));
  info.append(head,el('small',sub.join(' · '),'muted'));
  const acts=el('div',undefined,'row-actions');
  if(may&&!r.owner){
    const flip=el('button',r.enabled?'Turn off':'Turn on','sm');flip.type='button';
    flip.onclick=busyHandler(flip,async()=>{
      await api('usage_alert_set',{id:r.id,kind:r.kind,scope:r.scope,target:r.target,settings:r.settings,enabled:!r.enabled});
      notice(r.enabled?'Usage alert turned off.':'Usage alert turned on.');await usageAlertsRefresh();
    });
    acts.append(flip);
  }
  if(may){
    const remove=el('button','Remove','sm');remove.type='button';
    remove.onclick=busyHandler(remove,async()=>{
      if(!await askYesNo({title:`Remove the usage alert "${r.name}"`+(r.owner?` (${r.owner.name}'s own)?`:'?'),yes:'Remove alert',danger:true}))return;
      await api('usage_alert_remove',{id:r.id});notice('Usage alert removed.');await usageAlertsRefresh();
    });
    acts.append(remove);
  }
  row.append(icon('alert','row-ico'),info,acts);
  return row;
}
async function usageAlertsTargets(scope,select,text){   // the target of a rule: a list for projects, keys and people, a name for an agent
  const need=['project','key','person'].includes(scope);
  select.closest('label').hidden=!need;text.closest('label').hidden=scope!=='agent';
  if(!need)return;
  let items=[];
  if(scope==='project')items=(await api('list_projects')).map(p=>[p.id,p.name]);
  if(scope==='key')items=(await api('tokens_list')).map(k=>[k.id,k.label]);
  if(scope==='person')items=(await api('people_list')).people.map(u=>[u.id,u.name]);
  select.replaceChildren(...items.map(([v,t])=>{const o=el('option',t);o.value=v;return o}));
}
function usageAlertsKind(){   // the scopes a kind takes and its own fields
  const kind=$('usage-alert-kind').value,k=(usageAlertsLast?.kinds||[]).find(x=>x.id===kind);
  usageCostOptions($('usage-alert-scope'),(k?k.scopes:['hub']).map(s=>[s,USAGE_ALERTS_SCOPES[s]]),true);
  for(const [id,box] of Object.entries(USAGE_ALERTS_FIELDS))$(box).hidden=id!==kind;
  return usageAlertsTargets($('usage-alert-scope').value,$('usage-alert-target'),$('usage-alert-agent-target'));
}
function usageAlertsForm(){
  const more=document.createElement('details'),form=document.createElement('form');form.id='usage-alerts-form';
  more.id='usage-alerts-add';more.append(el('summary','Add a usage alert'),form);
  const kind=usageCostSelect('usage-alert-kind','Alert when',[['left','Usage left is low'],['amount','Tokens or cost over an amount'],['quiet','A computer goes quiet'],['busy','A busy day']]);
  const scope=usageCostSelect('usage-alert-scope','About',[]),target=usageCostSelect('usage-alert-target','Which',[]);
  const agentTarget=usageCostInput('usage-alert-agent-target','text',{maxlength:'64',placeholder:'claude'});
  const p1=el('div',undefined,'field-pair'),p2=el('div',undefined,'field-pair');
  p1.append(usageCostField('Alert when',kind),usageCostField('About',scope));p2.append(usageCostField('Which',target),usageCostField('Agent name',agentTarget));
  const left=el('div',undefined,'field-pair');left.id='usage-alert-left';
  left.append(usageCostField('At or under this share left (%)',usageCostInput('usage-alert-percent','number',{min:'1',max:'99',step:'1',value:'10'})),
    usageCostField('Agent (empty: any)',usageCostInput('usage-alert-agent','text',{maxlength:'64',placeholder:'any agent'})),
    usageCostField('Which limit',usageCostSelect('usage-alert-meter','Which limit',Object.entries(USAGE_ALERTS_METERS))));
  const amount=el('div',undefined,'field-pair');amount.id='usage-alert-amount-fields';amount.hidden=true;
  amount.append(usageCostField('Measured in',usageCostSelect('usage-alert-metric','Measured in',[['cost','US dollars'],['tokens','Tokens']])),
    usageCostField('Amount',usageCostInput('usage-alert-amount','number',{min:'0',step:'any'})),
    usageCostField('In',usageCostSelect('usage-alert-period','In',Object.entries(USAGE_ALERTS_PERIODS))));
  const quiet=el('div',undefined,'field-pair');quiet.id='usage-alert-quiet';quiet.hidden=true;
  quiet.append(usageCostField('Not seen for this many hours',usageCostInput('usage-alert-hours','number',{min:'1',max:'720',step:'1',value:'24'})));
  const busy=el('div',undefined,'field-pair');busy.id='usage-alert-busy';busy.hidden=true;
  busy.append(usageCostField('Counting',usageCostSelect('usage-alert-measure','Counting',[['saves','Saves'],['tokens','Tokens']])),
    usageCostField('This many or more in a day',usageCostInput('usage-alert-busy-amount','number',{min:'1',step:'1'})),
    usageCostField('And this many times its usual day (empty: any)',usageCostInput('usage-alert-times','number',{min:'1.5',max:'100',step:'any'})));
  kind.onchange=run(()=>usageAlertsKind());
  scope.onchange=run(()=>usageAlertsTargets(scope.value,target,agentTarget));
  const acts=el('div',undefined,'actions start'),add=el('button','Add usage alert');add.type='submit';acts.append(add);
  form.append(p1,p2,left,amount,quiet,busy,acts);
  more.addEventListener('toggle',()=>{if(more.open)usageAlertsKind().catch(e=>notice(e.message,true))});
  form.onsubmit=busyHandler(add,async()=>{
    const k=kind.value,s=scope.value,t=s==='agent'?agentTarget.value.trim():['project','key','person'].includes(s)?target.value:'';
    const num=id=>{const v=$(id).value.trim();return v===''?undefined:Number(v)};
    const settings=k==='left'?{percent:num('usage-alert-percent')??10,agent:$('usage-alert-agent').value.trim(),meter:$('usage-alert-meter').value}
      :k==='amount'?{metric:$('usage-alert-metric').value,amount:num('usage-alert-amount'),period:$('usage-alert-period').value}
      :k==='quiet'?{hours:num('usage-alert-hours')??24}
      :{measure:$('usage-alert-measure').value,amount:num('usage-alert-busy-amount'),times:num('usage-alert-times')||0};
    const r=await api('usage_alert_set',{kind:k,scope:s,target:t,settings});
    notice(r.crossed?'Usage alert added. It is already crossed, so it alerts now.':'Usage alert added.');await usageAlertsRefresh();
  });
  return more;
}
async function usageAlertsRefresh(){
  if(usageAlertsBusy)return;
  usageAlertsBusy=true;
  try{
    usageAlertsPanel();
    const who=typeof portalWho==='function'?await portalWho():null;
    const may=typeof portalMay!=='function'||portalMay('usage_alert_set',who);
    const r=await api('usage_alerts');usageAlertsLast=r;
    $('usage-alerts-add').hidden=!may;
    const list=$('usage-alerts-list');list.replaceChildren(...r.rules.map(x=>usageAlertsRow(x,may)));
    if(!r.rules.length)list.append(el('p','No usage alerts yet.'+(may?' Add one below: for example, when Claude has 10% of its weekly limit left, or when a computer has not been seen for a day.':''),'muted small-note'));
    else fold(list,{keep:6,noun:'usage alerts',key:'usage-alerts'});
    const recent=$('usage-alerts-recent');
    recent.replaceChildren(...r.recent.map(a=>{
      const row=el('div',undefined,'token-row'),info=el('span',undefined,'row-info');
      info.append(el('strong',a.title),el('small',usageAlertsWhen(a.at)+' · '+a.body,'muted'));row.append(info);return row;
    }));
    if(!r.recent.length)recent.append(el('p','None sent yet.','muted small-note'));
    else fold(recent,{keep:3,noun:'alerts',key:'usage-alerts-recent'});
  }finally{usageAlertsBusy=false}
}
