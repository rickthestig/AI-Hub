/* Alerts and notifications (static/alerts.html, opened from the portal's Settings menu). Turn the hub's alerts on or off, get them on this
   phone or computer (the browser's own push service, through the portal's service worker ../sw.js) or in a Discord, Slack or Teams channel,
   choose which alerts each place gets, send a test, set what people's own alerts may reach (a multi-user hub, hub 1.49.0), and install the
   portal as an app. The server checks every address and decides; adding a place
   for alerts needs a recent sign-in when the portal asks for one. Classic script, no inline code (strict CSP). */
(()=>{
const $=id=>document.getElementById(id);
const el=(tag,text,cls)=>{const n=document.createElement(tag);if(text!=null)n.textContent=text;if(cls)n.className=cls;return n};
const pill=(node,text,tone)=>{node.textContent=text;node.className='pill pill-'+tone};
const note=(t,bad)=>{const n=$('note');n.textContent=t;n.className=t?(bad?'err':'ok'):''};
const unb64u=s=>Uint8Array.from(atob(s.replace(/-/g,'+').replace(/_/g,'/')+'='.repeat((4-s.length%4)%4)),c=>c.charCodeAt(0));
const when=t=>new Date(t*1000).toLocaleString(undefined,{month:'short',day:'numeric',hour:'numeric',minute:'2-digit'});
const pushable='serviceWorker' in navigator&&'PushManager' in window&&'Notification' in window;
const ios=/iPhone|iPad|iPod/.test(navigator.userAgent||'')||(navigator.platform==='MacIntel'&&navigator.maxTouchPoints>1);
const installed=matchMedia('(display-mode: standalone)').matches||navigator.standalone===true;
let state=null,mine='',where=location.hash.slice(1),installer=null;

const back=()=>encodeURIComponent(location.pathname+(where?'#'+where:''));
const safeUrl=u=>{
 if(typeof u!=='string'||!u)return '';
 try{const p=new URL(u,location.href);if(p.origin===location.origin&&(p.protocol==='http:'||p.protocol==='https:'))return p.pathname+p.search}catch(e){}
 return '';
};
const signinUrl=(stepup,url)=>{
 const u=stepup?safeUrl(url):'';
 if(u)return u+(u.includes('?')?'&':'?')+'next='+back();
 return '../oauth/portal?'+(stepup?'stepup=1&':'')+'next='+back();
};
function stepupBanner(on,url){$('stepup-link').href=signinUrl(true,url);$('stepup').hidden=!on;if(on)$('stepup').scrollIntoView({block:'nearest'})}
async function api(op,args={}){
 const r=await fetch('../api/rpc',{method:'POST',headers:{'Content-Type':'application/json','X-AI-Request':'1'},body:JSON.stringify({op,args})});
 const d=await r.json().catch(()=>({}));
 if(r.status===401&&d.error==='Authentication required'){location.assign(signinUrl(false));throw Error('Signing in again...')}
 if(r.status===403&&d.stepup){stepupBanner(true,d.url);throw Error('Confirm it is you first (the button at the top), then try again.')}
 if(!r.ok)throw Error(d.error||'Request failed');
 return d;
}
const run=(f,section)=>async e=>{
 if(e&&e.preventDefault)e.preventDefault();
 const btn=e?(e.submitter||(e.currentTarget&&e.currentTarget.tagName==='BUTTON'?e.currentTarget:null)):null;
 if(section)where=section;
 if(btn){btn.disabled=true;btn.setAttribute('aria-busy','true')}
 try{note('');await f()}catch(x){note(x.message||String(x),true)}
 finally{if(btn){btn.disabled=false;btn.removeAttribute('aria-busy')}}
};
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
async function registration(){
 await navigator.serviceWorker.register('../sw.js',{scope:'../'});
 return navigator.serviceWorker.ready;
}
async function currentSubscription(){
 if(!pushable)return null;
 const reg=await navigator.serviceWorker.getRegistration('../');
 return reg?reg.pushManager.getSubscription():null;
}

// ---- What is set up ----
const KIND={push:'Phone or computer',discord:'Discord',slack:'Slack',teams:'Teams'};
function tested(results){
 if(!results.length)return ['Nothing to test yet: add a place for alerts first.',true];
 const bad=results.filter(r=>!r.ok);
 if(!bad.length)return [results.length===1?'Test sent. It should arrive in a moment.':'Test sent to all '+results.length+'. They should arrive in a moment.',false];
 return ['Test sent to '+(results.length-bad.length)+' of '+results.length+'. '+bad.map(r=>r.name+': '+(r.error||'failed')).join('; ')+'.',true];
}
function row(t){
 const r=el('div',null,'token-row'),info=el('div',null,'row-info'),title=el('div',null,'row-title'),acts=el('div',null,'row-actions');
 title.append(el('strong',t.name),' ',el('span',KIND[t.kind]||t.kind,'pill pill-neutral'));
 if(!t.enabled)title.append(' ',el('span','Paused','pill pill-warn'));
 if(t.kind==='push'&&t.fingerprint===mine)title.append(' ',el('span','This device','pill pill-success'));
 const last=t.last_error?el('small',t.where+' · last try failed: '+t.last_error,'al-bad'):el('small',t.where+' · '+(t.last_ok?'last sent '+when(t.last_ok):'nothing sent yet'));
 const ticks=el('div',null,'al-events');
 for(const ev of state.events){
  const box=el('input');box.type='checkbox';box.checked=ev.always||t.events.includes(ev.id);box.disabled=!!ev.always;   // always: admin changes and break-glass (hub 1.45.0) reach every destination
  box.onchange=run(async()=>{
   const events=[...ticks.querySelectorAll('input')].filter(b=>b.checked).map(b=>b.dataset.event);
   await api('notify_target_set',{id:t.id,events});note('Saved: '+t.name+' gets '+(events.length?events.length+' kind'+(events.length===1?'':'s')+' of alert.':'no alerts.'));await load();
  },'targets');
  box.dataset.event=ev.id;
  const lab=el('label');lab.append(box,ev.label);if(ev.security)lab.append(' ',el('span','Security','pill pill-neutral'));ticks.append(lab);
 }
 info.append(title,last,ticks);
 const test=el('button','Test','ghost sm');test.type='button';test.setAttribute('aria-label','Send a test alert to '+t.name);
 test.onclick=run(async()=>{const [text,bad]=tested((await api('notify_test',{id:t.id})).results);note(text,bad);await load()},'targets');
 const pause=el('button',t.enabled?'Pause':'Turn on','ghost sm');pause.type='button';
 pause.onclick=run(async()=>{await api('notify_target_set',{id:t.id,enabled:!t.enabled});note(t.enabled?t.name+' is paused.':t.name+' gets alerts again.');await load()},'targets');
 const rm=el('button','Remove','danger-ghost sm');rm.type='button';rm.setAttribute('aria-label','Remove '+t.name);
 rm.onclick=run(async()=>{
  if(!confirm('Stop sending alerts to "'+t.name+'"?'))return;
  if(t.kind==='push'&&t.fingerprint===mine){const sub=await currentSubscription();if(sub)await sub.unsubscribe()}
  await api('notify_target_remove',{id:t.id});note(t.name+' removed.');await load();
 },'targets');
 acts.append(test,pause,rm);r.append(info,acts);return r;
}
function show(s){
 state=s;
 const n=s.targets.filter(t=>t.enabled).length;
 pill($('state'),s.enabled?'On':'Off',s.enabled?'success':'neutral');
 $('turn-on').hidden=s.enabled;$('turn-off').hidden=!s.enabled;$('test-all').hidden=!s.targets.length;
 $('state-help').textContent=!s.enabled?'Nothing is sent while alerts are off. You can still add places below and send them a test.':n?n+' place'+(n===1?' gets':'s get')+' alerts.':'Add a place below: this device or a chat channel.';
 if(document.activeElement!==$('contact'))$('contact').value=s.contact;
 // This device
 const here=s.targets.find(t=>t.kind==='push'&&t.fingerprint===mine);
 $('dev-ios').hidden=!(ios&&!installed);
 $('dev-stop').hidden=!here;
 $('dev-add').textContent=here?'Update this device':'Get alerts on this device';
 $('dev-add').disabled=!pushable;
 $('dev-name').placeholder=deviceName();
 $('dev-state').textContent=!pushable?'This browser cannot get push alerts.':window.Notification.permission==='denied'?'Notifications are blocked for this site in this browser\'s settings. Allow them there, then try again.':here?'This device gets alerts as "'+here.name+'".':'This device does not get alerts yet.';
 // People's own alerts (a multi-user hub)
 $('people').hidden=s.mode!=='multi';
 if(document.activeElement!==$('people-mode'))$('people-mode').value=s.people||'push';
 const pt=s.people_targets||{count:0,people:0};
 $('people-help').textContent=pt.count?pt.people+' '+(pt.people===1?'person has':'people have')+' set up '+pt.count+' place'+(pt.count===1?'':'s')+' for their alerts.':'Nobody has set up alerts of their own yet.';
 // Destinations
 const list=$('list');list.replaceChildren();
 if(!s.targets.length)list.append(el('p','No places for alerts yet.','muted'));
 for(const t of s.targets)list.append(row(t));
}
async function load(){
 const sub=await currentSubscription().catch(()=>null);
 mine=sub?await fingerprint(sub.endpoint):'';
 show(await api('notify_settings'));
}

// ---- Changes ----
$('turn-on').onclick=run(async()=>{show(await api('notify_configure',{enabled:true}));note('Alerts are on.')},'switch');
$('turn-off').onclick=run(async()=>{show(await api('notify_configure',{enabled:false}));note('Alerts are off: nothing is sent until you turn them on again.')},'switch');
$('test-all').onclick=run(async()=>{const [text,bad]=tested((await api('notify_test',{})).results);note(text,bad);await load()},'switch');
$('contact-form').onsubmit=run(async()=>{show(await api('notify_configure',{contact:$('contact').value.trim()}));note('Contact address saved.')},'switch');
$('dev-form').onsubmit=run(async()=>{
 if(!pushable)throw Error('This browser cannot get push alerts.');
 if(ios&&!installed)throw Error('Install the app first: tap Share, then Add to Home Screen, and open it from your home screen.');
 if(await Notification.requestPermission()!=='granted')throw Error('Notifications were not allowed. Allow them for this site in the browser\'s settings, then try again.');
 const reg=await registration(),key=unb64u(state.push_key);
 let sub=await reg.pushManager.getSubscription();
 const old=sub&&sub.options.applicationServerKey?new Uint8Array(sub.options.applicationServerKey):null;
 if(sub&&!(old&&old.length===key.length&&old.every((b,i)=>b===key[i]))){await sub.unsubscribe();sub=null}   // made for another hub's key
 if(!sub)sub=await reg.pushManager.subscribe({userVisibleOnly:true,applicationServerKey:key});
 await api('notify_push_add',{subscription:sub.toJSON(),name:$('dev-name').value.trim()||deviceName()});
 $('dev-name').value='';await load();
 note(state.enabled?'This device gets alerts now. Send it a test below.':'This device is added. Turn alerts on at the top to start getting them.');
},'device');
$('dev-stop').onclick=run(async()=>{
 const here=state.targets.find(t=>t.kind==='push'&&t.fingerprint===mine),sub=await currentSubscription();
 if(sub)await sub.unsubscribe();
 if(here)await api('notify_target_remove',{id:here.id});
 await load();note('This device no longer gets alerts.');
},'device');
$('people-form').onsubmit=run(async()=>{const v=$('people-mode').value;show(await api('notify_configure',{people:v}));note(v==='off'?'People get no alerts of their own.':v==='push'?'People may get alerts on their phones and computers.':'People may get alerts on their phones, computers and their own chat channels.')},'people');
$('hook-form').onsubmit=run(async()=>{
 const kind=$('hook-kind').value,t=await api('notify_webhook_add',{kind,url:$('hook-url').value.trim(),name:$('hook-name').value.trim()});
 $('hook-url').value='';$('hook-name').value='';await load();
 note(t.name+' added.'+(state.enabled?' Send it a test below.':' Turn alerts on at the top to start getting them.'));
},'chat');

// ---- Install as an app ----
window.addEventListener('beforeinstallprompt',e=>{e.preventDefault();installer=e;$('install-btn').hidden=false});
window.addEventListener('appinstalled',()=>{installer=null;$('install-btn').hidden=true;$('install-state').textContent='Installed.'});
$('install-btn').onclick=run(async()=>{if(!installer)return;installer.prompt();const c=await installer.userChoice;installer=null;$('install-btn').hidden=true;if(c&&c.outcome==='accepted')$('install-state').textContent='Installed.'},'install');
if(installed)$('install-state').textContent='You are using the installed app.';

api('hub_identity').then(h=>{document.title='Alerts and notifications · '+h.name;$('install-btn').textContent='Install '+h.name}).catch(()=>{});   // the hub's name (Settings, then Name and links)
load().catch(x=>note(x.message||String(x),true));
if(where){const s=$(where);if(s)s.scrollIntoView({block:'start'})}
})();
