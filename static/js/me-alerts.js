/* Your alerts, on a person's own page (hub 1.49.0; static/me.html, hubweb/sso_ops.py me_alert_*, hubstore/notify_people.py). A person gets
   alerts about their own work on this phone or computer (the browser's push service, through the hub's service worker sw.js) or, when the
   hub's owner allows it, in their own Discord, Slack or Teams channel, and picks which alerts each place gets. Uses me.js's helpers ($, el,
   notice, api, act, button). The hub checks every address and decides; adding a place needs a recent sign-in. Classic script, no inline code. */
'use strict';
(()=>{
const pushable='serviceWorker' in navigator&&'PushManager' in window&&'Notification' in window;
const ios=/iPhone|iPad|iPod/.test(navigator.userAgent||'')||(navigator.platform==='MacIntel'&&navigator.maxTouchPoints>1);
const installed=matchMedia('(display-mode: standalone)').matches||navigator.standalone===true;
const unb64u=s=>Uint8Array.from(atob(s.replace(/-/g,'+').replace(/_/g,'/')+'='.repeat((4-s.length%4)%4)),c=>c.charCodeAt(0));
const KIND={push:'Phone or computer',discord:'Discord',slack:'Slack',teams:'Teams'};
let state=null,mine='';
function deviceName(){
  const ua=navigator.userAgent||'';
  const os=/iPhone/.test(ua)?'iPhone':/iPad/.test(ua)?'iPad':/Android/.test(ua)?'Android':/Windows/.test(ua)?'Windows':/CrOS/.test(ua)?'Chromebook':/Mac OS X|Macintosh/.test(ua)?'Mac':/Linux/.test(ua)?'Linux':'';
  const br=/Edg\//.test(ua)?'Edge':/OPR\//.test(ua)?'Opera':/Firefox\//.test(ua)?'Firefox':/Chrome\//.test(ua)?'Chrome':/Safari\//.test(ua)?'Safari':'';
  return [os,br].filter(Boolean).join(' · ')||'This device';
}
async function fingerprint(endpoint){
  const h=new Uint8Array(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(endpoint)));
  return [...h].map(b=>b.toString(16).padStart(2,'0')).join('').slice(0,16);
}
async function currentSubscription(){
  if(!pushable)return null;
  const reg=await navigator.serviceWorker.getRegistration('./');
  return reg?reg.pushManager.getSubscription():null;
}
function tested(results){
  const bad=(results||[]).filter(r=>!r.ok);
  return bad.length?['The test did not arrive: '+bad.map(r=>r.error||'failed').join('; ')+'.',true]:['Test sent. It should arrive in a moment.',false];
}
function target(t){
  const r=el('div',undefined,'token-row'),info=el('span',undefined,'row-info'),title=el('span'),acts=el('span',undefined,'row-actions');
  title.append(el('strong',t.name),' ',el('span',KIND[t.kind]||t.kind,'pill pill-neutral'));
  if(!t.enabled)title.append(' ',el('span','Paused','pill pill-warn'));
  if(t.kind==='push'&&t.fingerprint===mine)title.append(' ',el('span','This device','pill pill-success'));
  const last=t.last_error?el('small',t.where+' · last try failed: '+t.last_error,'me-al-bad'):el('small',t.where+' · '+(t.last_ok?'last sent '+when(t.last_ok):'nothing sent yet'),'muted');
  const ticks=el('div',undefined,'me-al-events');
  for(const ev of state.events){
    const box=el('input');box.type='checkbox';box.checked=t.events.includes(ev.id);box.dataset.event=ev.id;
    box.onchange=act(null,async()=>{
      const events=[...ticks.querySelectorAll('input')].filter(b=>b.checked).map(b=>b.dataset.event);
      await api('me_alert_set',{id:t.id,events});notice('Saved: '+t.name+' gets '+(events.length?events.length+' kind'+(events.length===1?'':'s')+' of alert.':'no alerts.'));await load();
    });
    const lab=el('label');lab.append(box,ev.label);ticks.append(lab);
  }
  info.append(title,last,ticks);
  acts.append(
    button('Test','ghost',async()=>{const [text,bad]=tested((await api('me_alert_test',{id:t.id})).results);notice(text,bad);await load()}),
    button(t.enabled?'Pause':'Turn on','ghost',async()=>{await api('me_alert_set',{id:t.id,enabled:!t.enabled});notice(t.enabled?t.name+' is paused.':t.name+' gets alerts again.');await load()}),
    button('Remove','danger-ghost',async()=>{
      if(!confirm('Stop sending your alerts to "'+t.name+'"?'))return;
      if(t.kind==='push'&&t.fingerprint===mine){const sub=await currentSubscription();if(sub)await sub.unsubscribe()}
      await api('me_alert_remove',{id:t.id});notice(t.name+' removed.');await load();
    }));
  r.append(info,acts);return r;
}
function show(s){
  state=s;$('me-alerts-panel').hidden=false;
  const why=$('me-alerts-why');why.textContent=s.why||'';why.hidden=!s.why;
  $('me-alerts-add').hidden=!s.allowed;
  const here=s.targets.find(t=>t.kind==='push'&&t.fingerprint===mine);
  $('me-alert-ios').hidden=!(ios&&!installed);
  $('me-alert-dev-add').disabled=!pushable;
  $('me-alert-dev-add').textContent=!pushable?'This browser cannot get alerts':here?'Update this device':'Get alerts on this device';
  $('me-alert-dev-name').placeholder=deviceName();
  const kinds=Object.entries(s.kinds||{}),pick=$('me-alert-hook-kind');
  $('me-alert-hook-form').hidden=!(s.allowed&&s.chat&&kinds.length);
  if(pick.options.length!==kinds.length)pick.replaceChildren(...kinds.map(([id,name])=>{const o=el('option',name);o.value=id;return o}));
  const rows=s.targets.map(target);
  $('me-alerts').replaceChildren(...(rows.length?rows:[el('p',s.allowed?'No places for your alerts yet.':'','muted small-note')]));
}
async function load(){
  let s;
  try{s=await api('me_alerts')}
  catch(x){$('me-alerts-panel').hidden=true;return}   // an older hub, or alerts are not for this account
  const sub=await currentSubscription().catch(()=>null);
  mine=sub?await fingerprint(sub.endpoint):'';
  show(s);
}
$('me-alert-dev-form').onsubmit=act($('me-alert-dev-add'),async()=>{
  if(!pushable)throw Error('This browser cannot get push alerts.');
  if(ios&&!installed)throw Error('Install the app first: tap Share, then Add to Home Screen, and open this page from the app.');
  if(await Notification.requestPermission()!=='granted')throw Error('Notifications were not allowed. Allow them for this site in the browser\'s settings, then try again.');
  await navigator.serviceWorker.register('sw.js',{scope:'./'});
  const reg=await navigator.serviceWorker.ready,key=unb64u(state.push_key);
  let sub=await reg.pushManager.getSubscription();
  const old=sub&&sub.options.applicationServerKey?new Uint8Array(sub.options.applicationServerKey):null;
  if(sub&&!(old&&old.length===key.length&&old.every((b,i)=>b===key[i]))){await sub.unsubscribe();sub=null}   // made for another hub's key
  if(!sub)sub=await reg.pushManager.subscribe({userVisibleOnly:true,applicationServerKey:key});
  await api('me_alert_push_add',{subscription:sub.toJSON(),name:$('me-alert-dev-name').value.trim()||deviceName()});
  $('me-alert-dev-name').value='';await load();
  notice(state.enabled?'This device gets your alerts now. Send it a test below.':'This device is added. You get alerts here once the hub\'s owner turns alerts on.');
});
$('me-alert-hook-form').onsubmit=act($('me-alert-hook-form').querySelector('button'),async()=>{
  const t=await api('me_alert_webhook_add',{kind:$('me-alert-hook-kind').value,url:$('me-alert-hook-url').value.trim(),name:$('me-alert-hook-name').value.trim()});
  $('me-alert-hook-url').value='';$('me-alert-hook-name').value='';await load();notice(t.name+' added. Send it a test below.');
});
load();
})();
