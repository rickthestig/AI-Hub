/* Your alerts, on a person's own page (hub 1.49.0; static/me.html, hubweb/sso_ops.py me_alert_*, hubstore/notify_people.py). A person gets
   alerts about their own work on this phone or computer (the browser's push service, through the hub's service worker sw.js) or, when the
   hub's owner allows it, in their own Discord, Slack or Teams channel, and picks which alerts each place gets. Uses me.js's helpers ($, el,
   notice, api, act, button). Hub 1.111.0: inside the AI Hub desktop app (window.aihubDesktop), "this device" is the app, which fetches its
   alerts with a token handed to it once (hubstore/notify_desktop.py). The hub checks every address and decides; adding a place needs a recent sign-in. Classic script, no inline code. */
'use strict';
(()=>{
const pushable='serviceWorker' in navigator&&'PushManager' in window&&'Notification' in window;
const ios=/iPhone|iPad|iPod/.test(navigator.userAgent||'')||(navigator.platform==='MacIntel'&&navigator.maxTouchPoints>1);
const desk=window.aihubDesktop&&typeof window.aihubDesktop.pair==='function'&&typeof window.aihubDesktop.install==='string'?window.aihubDesktop:null;
const installed=!!desk||matchMedia('(display-mode: standalone)').matches||navigator.standalone===true;
const unb64u=s=>Uint8Array.from(atob(s.replace(/-/g,'+').replace(/_/g,'/')+'='.repeat((4-s.length%4)%4)),c=>c.charCodeAt(0));
const KIND={push:'Phone or computer',desktop:'Desktop app',discord:'Discord',slack:'Slack',teams:'Teams'};
let state=null,mine='',deskMine='';
const isHere=t=>t.kind==='desktop'?!!deskMine&&t.fingerprint===deskMine:t.kind==='push'&&!!mine&&t.fingerprint===mine;
function deviceName(){
  const ua=navigator.userAgent||'';
  const os=/iPhone/.test(ua)?'iPhone':/iPad/.test(ua)?'iPad':/Android/.test(ua)?'Android':/Windows/.test(ua)?'Windows':/CrOS/.test(ua)?'Chromebook':/Mac OS X|Macintosh/.test(ua)?'Mac':/Linux/.test(ua)?'Linux':'';
  const br=/Edg\//.test(ua)?'Edge':/OPR\//.test(ua)?'Opera':/Firefox\//.test(ua)?'Firefox':/Chrome\//.test(ua)?'Chrome':/Safari\//.test(ua)?'Safari':'';
  if(desk)return (os?os+' ':'')+'desktop app';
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
// Hub 1.109.0: a ready-made choice of alerts (the hub's presets) above the boxes, and quiet hours on a phone or computer.
function presetOf(events){
  const key=list=>[...list].sort().join(),p=(state.presets||[]).find(p=>key(p.events)===key(events));
  return p?p.id:'';
}
function presetPick(t){
  const lab=el('label',undefined,'me-al-preset'),sel=el('select');lab.append('Alerts: ',sel);
  for(const p of [...(state.presets||[]),{id:'',name:'Custom (the boxes below)'}]){const o=el('option',p.name);o.value=p.id;sel.append(o)}
  sel.value=presetOf(t.events);
  sel.onchange=act(null,async()=>{
    const p=(state.presets||[]).find(p=>p.id===sel.value);if(!p)return;
    await api('me_alert_set',{id:t.id,events:p.events});notice('Saved: '+t.name+' gets '+p.name.toLowerCase()+'.');await load();
  });
  return lab;
}
function quietPick(t){
  const box=el('div',undefined,'me-al-quiet'),from=el('input'),to=el('input'),[f,u]=(t.quiet||'').split('-');
  from.type=to.type='time';from.value=f||'';to.value=u||'';
  from.setAttribute('aria-label','Quiet hours on '+t.name+' start');to.setAttribute('aria-label','Quiet hours on '+t.name+' end');
  const save=act(null,async()=>{
    if(!!from.value!==!!to.value)return;   // wait for both times, or both cleared
    const quiet=from.value?from.value.slice(0,5)+'-'+to.value.slice(0,5):'';
    await api('me_alert_set',{id:t.id,quiet});notice(quiet?t.name+' is silent from '+from.value.slice(0,5)+' to '+to.value.slice(0,5)+' (its own time).':t.name+' has no quiet hours.');await load();
  });
  from.onchange=to.onchange=save;
  box.append(el('span','Quiet hours (alerts arrive silently, in this device\'s own time): '),from,' to ',to);
  if(t.quiet)box.append(' ',button('No quiet hours','ghost',async()=>{await api('me_alert_set',{id:t.id,quiet:''});notice(t.name+' has no quiet hours.');await load()}));
  return box;
}
// Hub 1.238.0: alerts that wait for a place that cannot be reached, or why the hub paused it (static/alerts.js says the same to the owner).
function waits(t){
  const lost=t.dropped?t.dropped+' alert'+(t.dropped===1?' was':'s were')+' not delivered here and '+(t.dropped===1?'is':'are')+' gone.':'';
  if(!t.enabled&&t.paused_why)return 'The hub paused it because '+t.paused_why+'.'+(t.waiting?' '+t.waiting+' alert'+(t.waiting===1?' waits.':'s wait.'):'')+(lost?' '+lost:'');
  if(!t.waiting)return lost;
  return (lost?lost+' ':'')+t.waiting+' alert'+(t.waiting===1?' waits':'s wait')+' for this place'+(t.failing_since?', which could not be reached since '+when(t.failing_since):'')+'.'+(t.next_try?' Next try '+when(t.next_try)+'.':'');
}
function target(t){
  const r=el('div',undefined,'token-row'),info=el('span',undefined,'row-info'),title=el('span'),acts=el('span',undefined,'row-actions');
  title.append(el('strong',t.name),' ',el('span',KIND[t.kind]||t.kind,'pill pill-neutral'));
  if(!t.enabled)title.append(' ',el('span','Paused','pill pill-warn'));
  if(isHere(t))title.append(' ',el('span',t.kind==='desktop'?'This app':'This device','pill pill-success'));
  const looked=t.kind==='desktop'?(t.seen?' · the app last looked '+when(t.seen.at):' · the app has not looked yet'):'';
  const last=t.last_error?el('small',t.where+' · last try failed: '+t.last_error,'me-al-bad'):el('small',t.where+' · '+(t.last_ok?'last sent '+when(t.last_ok):'nothing sent yet')+looked,'muted');
  const ticks=el('div',undefined,'me-al-events');
  for(const ev of state.events){
    const box=el('input');box.type='checkbox';box.checked=t.events.includes(ev.id);box.dataset.event=ev.id;
    box.onchange=act(null,async()=>{
      const events=[...ticks.querySelectorAll('input')].filter(b=>b.checked).map(b=>b.dataset.event);
      await api('me_alert_set',{id:t.id,events});notice('Saved: '+t.name+' gets '+(events.length?events.length+' kind'+(events.length===1?'':'s')+' of alert.':'no alerts.'));await load();
    });
    const lab=el('label');lab.append(box,ev.label);ticks.append(lab);
  }
  info.append(title,last);
  if(waits(t))info.append(el('small',waits(t),'me-al-bad'));
  if(state.presets&&state.presets.length)info.append(presetPick(t));
  info.append(ticks);
  if(t.kind==='push'||t.kind==='desktop')info.append(quietPick(t));
  if(t.enabled&&t.failing_since)acts.append(button('Try again','ghost',async()=>{await api('me_alert_set',{id:t.id,enabled:true});notice(t.waiting?'Trying '+t.name+' again: what waits goes in a few seconds.':'Trying '+t.name+' again with its next alert.');await load()}));
  acts.append(
    button('Test','ghost',async()=>{const [text,bad]=tested((await api('me_alert_test',{id:t.id})).results);notice(text,bad);await load()}),
    button(t.enabled?'Pause':t.paused_why?'Try again':'Turn on','ghost',async()=>{await api('me_alert_set',{id:t.id,enabled:!t.enabled});notice(t.enabled?t.name+' is paused.':t.name+' gets alerts again.');await load()}),
    button('Remove','danger-ghost',async()=>{
      if(!await askYesNo({title:'Stop sending your alerts to "'+t.name+'"?',yes:'Stop alerts',danger:true}))return;
      if(t.kind==='push'&&isHere(t)){const sub=await currentSubscription();if(sub)await sub.unsubscribe()}
      await api('me_alert_remove',{id:t.id});
      if(t.kind==='desktop'&&isHere(t)&&typeof desk.unpair==='function')desk.unpair();notice(t.name+' removed.');await load();
    }));
  r.append(info,acts);return r;
}
function show(s){
  state=s;$('me-alerts-panel').hidden=false;
  const why=$('me-alerts-why');why.textContent=s.why||'';why.hidden=!s.why;
  $('me-alerts-add').hidden=!s.allowed;
  const here=s.targets.find(isHere);
  $('me-alert-ios').hidden=!(ios&&!installed);
  $('me-alert-dev-add').disabled=!(pushable||desk);
  $('me-alert-dev-add').textContent=desk?(here?'Set up this app again':'Get alerts in this app'):!pushable?'This browser cannot get alerts':here?'Update this device':'Get alerts on this device';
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
  deskMine=desk?await fingerprint(desk.install):'';
  show(s);
}
$('me-alert-dev-form').onsubmit=act($('me-alert-dev-add'),async()=>{
  if(desk){   // 1.111.0: the desktop app gets a token of its own, handed to it here and never shown
    const t=await api('me_alert_desktop_add',{install:desk.install,name:$('me-alert-dev-name').value.trim()||deviceName()});
    desk.pair(t.token);$('me-alert-dev-name').value='';await load();
    notice(state.enabled?'This app gets your alerts now. Send it a test below.':'This app is added. You get alerts here once the hub\'s owner turns alerts on.');
    return;
  }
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
