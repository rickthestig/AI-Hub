/* Connections: computers, clients, update requests. */
/* ---- Connections ---- */
let latestClient='';
const openSettings=new Set();   // computers whose Settings line is open; kept while the page is open
function olderVersion(mine,latest){const n=v=>(String(v).match(/\d+/g)||[]).slice(0,3).map(Number);const a=n(mine),b=n(latest);for(let i=0;i<3;i++){if((a[i]||0)!==(b[i]||0))return (a[i]||0)<(b[i]||0)}return false}
$('update-all').onclick=busyHandler($('update-all'),async()=>{
  const kit=$('update-kit').checked;
  if(!confirm('Ask every enrolled computer to install the client this hub carries'+(kit?' and update the Agent Kit':'')+'?'))return;
  const r=await api('update_request',{include_kit:kit});
  notice(r.queued?`Update requested on ${r.queued} client${r.queued===1?'':'s'}. Progress shows under Status → Recent device tasks.`:'No enrolled computers were seen in the last 30 days.');
});
function policyButton(t,withExpiry=true){   // withExpiry=false for approved apps: their access expiry is managed by the hub
  const policy=el('button','Key permissions','sm');
  policy.onclick=run(async()=>{
    const mode=prompt('Enter read-only, write, or publish (write, publish skills and change hub-wide memories)',t.read_only?'read-only':t.can_publish?'publish':'write');
    if(mode===null)return;
    if(!['read-only','write','publish'].includes(mode))throw Error('Unknown permission');
    const date=withExpiry?prompt('Expiry in UTC (YYYY-MM-DD), or blank for no expiry',t.expires?new Date(t.expires*1000).toISOString().slice(0,10):''):'';
    if(date===null)return;
    const expires=date?Date.parse(date+'T00:00:00Z')/1000:null;
    if(date&&(!Number.isFinite(expires)||new Date(expires*1000).toISOString().slice(0,10)!==date))throw Error('Invalid date');
    await api('key_policy',{id:t.id,read_only:mode==='read-only',can_publish:mode==='publish',expires});
    await connections();
  });
  return policy;
}
async function connections(){
  view('connections');
  if(!$('tokens').children.length||$('tokens').querySelector('.skel'))$('tokens').replaceChildren(...skelRows(2));
  const [all,computers,latest]=await Promise.all([api('tokens_list'),api('computers_list'),api('client_latest').catch(()=>({client:''}))]);
  latestClient=latest.client||'';
  $('tokens').replaceChildren();
  // Clients are listed under their computer: keys that presented the same signature belong to one computer.
  const byId=Object.fromEntries(all.filter(t=>!t.id.startsWith('oc_')).map(t=>[t.id,t])),list=[];   // approved apps have their own panel
  for(const pc of computers){
    const members=pc.clients.map(c=>byId[c.id]).filter(Boolean);
    if(pc.id){const head=el('div',undefined,'computer-head');head.append(el('strong',pc.name),' ',el('small',`${pc.id} · ${members.length} client${members.length===1?'':'s'}`,'muted'));members[0].groupHead=head}
    list.push(...members);
  }
  for(const t of Object.values(byId))if(!list.includes(t))list.push(t);
  for(const t of list){
    if(t.groupHead)$('tokens').append(t.groupHead);
    const row=el('div',undefined,'token-row');
    const b=el('button','Revoke','danger-ghost sm');b.type='button';
    b.onclick=run(async()=>{if(!confirm('Revoke access for '+t.label+'?'))return;await api('tokens_revoke',{id:t.id});await connections()});
    const info=el('span',undefined,'row-info');
    const head=el('span',undefined,'row-title');head.append(el('strong',t.label),' ',pill(t.enrolled?'enrolled':t.bound?'needs enrollment':'not bound',t.enrolled?'success':t.bound?'warn':'neutral'));
    if(t.enrolled&&latestClient&&t.info.client&&olderVersion(t.info.client,latestClient)){const u=pill('update available','warn');u.title=t.info.client+' → '+latestClient;head.append(' ',u)}
    if(t.bound&&!t.enrolled)head.title='This client predates computer enrollment. Update its aihub.py and run: python aihub.py enroll';
    const agents=[...new Set([t.info.agent,t.info.agents].filter(Boolean).join(',').split(',').filter(Boolean))];
    info.append(head,el('small',[t.info.hostname||'not yet connected',agents.length?'agents: '+agents.join(', '):'',t.info.client||'',t.last_seen?'seen '+ago(t.last_seen):'never seen',t.bound?'fingerprint '+t.fingerprint:'not bound to a computer yet',t.homes.length?'home of '+t.homes.length+' project(s)':''].filter(Boolean).join(' · '),'muted'));
    // Revoke and a Settings button stay on the row; the rarely used controls sit on a line of their own under it.
    const actions=el('span',undefined,'row-actions'),more=el('span',undefined,'row-actions row-settings');
    if(t.bound){const u=el('button','Unbind','sm');u.type='button';u.title='Let this key pair with a replacement computer';u.onclick=run(async()=>{if(!confirm('Unbind '+t.label+'? The next computer to use its key becomes its device.'))return;await api('device_unbind',{id:t.id});await connections()});more.append(u)}
    more.append(policyButton(t));
    const restrict=el('button',t.restricted?'Allow all projects':'Limit to granted projects','sm');
    restrict.onclick=run(async()=>{await api('device_restrict',{id:t.id,restricted:!t.restricted});await connections()});
    // Mode per client, chosen here and applied by the client at its next check-in (about every ten minutes). "computer decides" sends nothing.
    const modes=t.modes||{},wish=(key,label,options,actual)=>{
      const s=el('select',undefined,'sm mode-select');s.title=label+(actual?' (now on that computer: '+actual+')':'');
      for(const [value,text] of options){const o=el('option',text);o.value=value;if((modes[key]||'')===value)o.selected=true;s.append(o)}
      s.onchange=run(async()=>{await api('device_mode_set',{id:t.id,handoffs:key==='handoffs'?s.value:modes.handoffs||'',launch:key==='launch'?s.value:modes.launch||''});await connections()});
      return s;
    };
    more.append(
      wish('handoffs','Incoming handoffs',[['','Handoffs: computer decides'],['notify','Handoffs: ask first'],['auto','Handoffs: open automatically'],['off','Handoffs: off']],t.info.handoff_mode),
      wish('launch','How agents open',[['','Agents: computer decides'],['auto','Agents: app, else terminal'],['desktop','Agents: desktop app only'],['terminal','Agents: terminal only']],t.info.launch_mode));
    more.append(restrict);
    const gear=el('button','Settings','sm');gear.type='button';
    const paint=()=>{const open=openSettings.has(t.id);more.hidden=!open;gear.setAttribute('aria-expanded',String(open));gear.title=open?'Hide this key\'s settings':'Permissions, handoffs, how agents open, project limits'};
    gear.onclick=()=>{if(openSettings.has(t.id))openSettings.delete(t.id);else openSettings.add(t.id);paint()};
    paint();
    const set=[t.read_only?'read-only':t.can_publish?'can publish':'',t.restricted?'limited to granted projects':'',modes.handoffs?'handoffs: '+({notify:'ask first',auto:'open automatically',off:'off'}[modes.handoffs]||modes.handoffs):'',modes.launch?'agents: '+({auto:'app, else terminal',desktop:'desktop app only',terminal:'terminal only'}[modes.launch]||modes.launch):''].filter(Boolean);
    if(set.length)info.append(el('small',set.join(' · '),'muted row-set'));
    actions.append(gear,b);
    row.append(icon('device','row-ico'),info,actions,more);
    $('tokens').append(row);
  }
  if(!list.length)$('tokens').append(emptyState('ill-inbox','No computers yet.','Add one with the steps on this page.',true));
  await Promise.all([connectors(),signinWaiting()]);
}
function windowText(p){return p.register_window?'Open for '+Math.ceil(p.register_window/60)+' more minute(s).':'Closed.'}
async function connectors(){
  $('connector-url').textContent=new URL('mcp',location.href).href;
  const [apps,portal]=await Promise.all([api('connectors_list'),api('portal_status')]);
  $('window-state').textContent=windowText(portal);
  const box=$('connectors');box.replaceChildren();
  for(const a of apps){
    const row=el('div',undefined,'token-row'),info=el('span',undefined,'row-info'),head=el('span',undefined,'row-title');
    head.append(el('strong',a.name),' ',pill('approved','success'));
    if(a.read_only)head.append(' ',pill('read-only','neutral'));
    if(a.restricted)head.append(' ',pill('limited projects','neutral'));
    info.append(head,el('small',[a.host?'via '+a.host:'','approved '+ago(a.approved),a.last_seen?'last used '+ago(a.last_seen):'never used','stays signed in until '+new Date(a.renews_until*1000).toLocaleDateString()+' if unused'].filter(Boolean).join(' · '),'muted'));
    const actions=el('span',undefined,'row-actions'),revoke=el('button','Disconnect','danger-ghost sm');revoke.type='button';
    revoke.onclick=run(async()=>{if(!confirm('Disconnect '+a.name+'? It must be approved again to reconnect.'))return;await api('tokens_revoke',{id:a.id});await connections()});
    const restrict=el('button',a.restricted?'Allow all projects':'Limit to granted projects','sm');restrict.type='button';
    restrict.onclick=run(async()=>{await api('device_restrict',{id:a.id,restricted:!a.restricted});await connections()});
    actions.append(policyButton(a,false),restrict,revoke);row.append(icon('device','row-ico'),info,actions);box.append(row);
  }
  if(!apps.length)box.append(emptyState('ill-inbox','No apps connected yet.','Add the address above in Claude Duet and approve it.',true));
  fold(box,{keep:2,noun:'apps'});
}
$('window-open').onclick=run(async()=>{const p=await api('connector_window_open');$('window-state').textContent=windowText(p);notice('New apps may register for the next 10 minutes.')});
$('window-close').onclick=run(async()=>{const p=await api('connector_window_close');$('window-state').textContent=windowText(p)});
