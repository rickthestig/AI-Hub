/* Admin API and metrics (hub 1.65.0; hubstore/admin_api.py, hubweb/admin_api_web.py, docs/admin-api.md): the "Admin API and metrics" panel on
   Settings, Security. Scripts and IT tools manage the hub with an admin API key of their own (aia_...) at the base URL shown here, and
   Prometheus or an OpenTelemetry Collector scrapes the metrics address with a key that has the metrics scope. A key is shown once. On a
   one-person hub the hub account makes, changes and revokes keys and an end date is optional; on a multi-user hub only owners make and change
   them (with a fresh sign-in), security admins may revoke one, every key has an end date and the people scope is offered. settings-page.js
   calls adminApiBuild and adminApiLoad. Every top-level name here starts with adminApi. Key names are the owner's text. */
let adminApiSeq=0;
function adminApiBase(){return new URL('admin-api/v1',document.baseURI).href}
function adminApiWhen(t){return t?fmtDateTime(t):'never'}   // hub 1.217.0: static/js/display.js
function adminApiMay(op){return typeof portalMay!=='function'||portalMay(op)}
function adminApiBuild(){
  if($('settings-admin-api')||!$('settings-pane-security'))return null;
  const p=settingsPanel('security','settings-admin-api','Admin API and metrics','Scripts and IT tools manage this hub with an admin API key of their own. Each key has scopes that say what it may do, and every call it makes goes to the audit trail as "Admin API: <key name>". A key with the metrics scope lets Prometheus or an OpenTelemetry Collector read the hub\'s metrics. Setup and examples: docs/admin-api.md.');
  const body=el('div');body.id='admin-api-body';p.append(body);
  return p;
}
async function adminApiLoad(){
  if(!adminApiBuild()&&!$('settings-admin-api'))return;
  const seq=++adminApiSeq,p=$('settings-admin-api');
  if(!adminApiMay('admin_api_list')){p.hidden=true;return}
  const s=await api('admin_api_list').catch(()=>null);
  if(seq!==adminApiSeq)return;
  p.hidden=!s;if(s)adminApiRender(s);
}
function adminApiRender(s,shown){
  const body=$('admin-api-body');if(!body)return;
  const multi=s.mode==='multi',kids=[];
  const where=el('p','','small-note');where.append('Base URL for scripts: ',el('code',adminApiBase()),' · Metrics: ',el('code',adminApiBase()+'/metrics'));
  kids.push(where,el('p','Behind the bundled proxy these addresses need their own block in the proxy settings (docs/admin-api.md), because a script sends its own key, not your proxy login.','muted small-note'));
  kids.push(el('p',multi?`Multi-user hub: only owners make and change keys, each time with a fresh sign-in; security admins may revoke one. Every key ends within ${s.max_days} days (${s.default_days} unless you choose). A key never changes a hub admin, an admin's keys or the hub account's keys, the keys it makes are people's keys, and making, changing or revoking one alerts every admin.`:`One-person hub: an end date is optional (at most ${s.max_days} days). The people scope appears when the hub is for more than one person, and keys without an end date then stop until you give them one.`,'muted small-note'));
  if(shown)kids.push(shown);
  const list=el('div',undefined,'rows');
  for(const k of s.keys){
    const row=el('div',undefined,'token-row'),info=el('span',undefined,'row-info'),head=el('span',undefined,'row-title');
    head.append(el('strong',k.label));
    if(k.state==='expired')head.append(' ',pill('ended','danger'));else if(k.state!=='ok')head.append(' ',pill(k.state,'warn'));
    const bits=[k.scopes.join(', '),k.expires?'until '+new Date(k.expires*1000).toLocaleDateString():'no end date',`${k.per_minute} calls a minute`];
    if(k.networks.length)bits.push('only from '+k.networks.join(', '));
    info.append(head,el('small',bits.join(' · '),'muted'),el('small',`Made ${adminApiWhen(k.created)} by ${k.created_by||'an owner'} · last used ${adminApiWhen(k.last_used)}${k.last_address?' from '+k.last_address:''}`,'muted'));
    const acts=el('span',undefined,'row-actions');
    if(adminApiMay('admin_api_set')){const ch=el('button','Change','sm');ch.type='button';ch.onclick=()=>{const f=adminApiForm(s,k);row.after(f);ch.disabled=true};acts.append(ch)}
    if(adminApiMay('admin_api_revoke')){
      const rm=el('button','Revoke','sm danger-ghost');rm.type='button';
      rm.onclick=busyHandler(rm,async()=>{if(!await askYesNo({title:`Revoke the admin API key ${k.label}?`,text:'Scripts and scrapers using it are turned away at once; what they did stays in the audit trail.',yes:'Revoke key',danger:true}))return;await api('admin_api_revoke',{id:k.id});notice('Admin API key revoked.');await adminApiLoad()});
      acts.append(rm);
    }
    row.append(icon('device','row-ico'),info,acts);list.append(row);
  }
  if(!s.keys.length)list.append(el('p','No admin API key yet.','muted small-note'));
  kids.push(el('h4','Keys'),list);
  if(adminApiMay('admin_api_create')&&s.keys.length<s.max_keys)kids.push(el('h4','Make a key'),adminApiForm(s));
  body.replaceChildren(...kids);
}
function adminApiForm(s,k){   // a new key (k undefined) or a change to k
  const multi=s.mode==='multi',f=el('form');
  const name=document.createElement('input');name.maxLength=60;name.required=true;name.autocomplete='off';name.value=k?k.label:'';name.placeholder='IT scripts';
  const boxes=el('div');boxes.append(el('p','Scopes','small-note'));
  const picks={};
  for(const sc of s.scopes){
    const c=document.createElement('input');c.type='checkbox';c.value=sc.id;c.checked=k?k.scopes.includes(sc.id):sc.id==='read';picks[sc.id]=c;
    const l=el('label',undefined,'inline');l.append(c,' ',el('strong',sc.id),String.fromCharCode(160),el('span',': '+sc.text,'muted'));const d=el('div');d.append(l);boxes.append(d);
  }
  const days=document.createElement('input');days.type='number';days.min=multi?1:0;days.max=s.max_days;days.step=1;
  if(!k&&multi)days.value=String(s.default_days);
  days.placeholder=k?'unchanged':multi?String(s.default_days):'no end date';
  const nets=document.createElement('textarea');nets.rows=2;nets.spellcheck=false;nets.placeholder='local\n203.0.113.0/24';nets.value=k?k.networks.join('\n'):'';
  const rate=document.createElement('input');rate.type='number';rate.min=1;rate.max=600;rate.step=1;rate.value=String(k?k.per_minute:60);
  const pair=el('div',undefined,'field-pair');
  pair.append(settingsField(k?'Works for (days from now; empty to keep its end date'+(multi?')':', 0 for none)'):multi?`Works for (days, 1 to ${s.max_days})`:`Works for (days, empty or 0 for no end date, at most ${s.max_days})`,days),
    settingsField('Calls a minute (1 to 600)',rate));
  const go=el('button',k?'Save changes':'Make the key','primary');go.type='submit';
  const acts=el('div',undefined,'actions start');acts.append(go);
  if(k){const no=el('button','Cancel','sm');no.type='button';no.onclick=()=>adminApiLoad();acts.append(no)}
  f.append(settingsField('Key name',name),boxes,pair,settingsField('Only from these networks (one a line: addresses, ranges or local; empty for anywhere)',nets),acts);
  f.onsubmit=busyHandler(go,async()=>{
    const scopes=Object.keys(picks).filter(id=>picks[id].checked);
    if(!scopes.length){notice('Tick at least one scope.',true);return}
    const args={label:name.value.trim(),scopes,networks:nets.value.split('\n').map(x=>x.trim()).filter(Boolean),per_minute:Number(rate.value)||60};
    if(days.value!=='')args.days=Number(days.value);
    if(k){
      const r=await api('admin_api_set',{id:k.id,...args});
      notice(r.changed_now?'Admin API key changed.':'Nothing changed.');await adminApiLoad();return;
    }
    const r=await api('admin_api_create',args);
    const box=el('div',undefined,'key-hygiene-shown'),pre=el('pre',r.token,'admins-code');pre.setAttribute('aria-label','New admin API key');
    const copy=el('button','Copy key','sm');copy.type='button';copy.onclick=run(async()=>{await navigator.clipboard.writeText(r.token);notice('Key copied.')});
    const hide=el('button','I saved it: hide the key','sm');hide.type='button';hide.onclick=()=>box.remove();
    const row=el('div',undefined,'actions start');row.append(copy,hide);
    box.append(el('p',`Your admin API key ${r.label}. Put it in your script's or scraper's secret store now: it is shown only this once, and anyone holding it can do what its scopes allow.`,'banner banner-warn'),pre,row);
    notice('Admin API key made. Copy it now.');
    const fresh=await api('admin_api_list').catch(()=>null);
    if(fresh)adminApiRender(fresh,box);
  });
  return f;
}
