/* A running preview on this device (hub 1.246.0; static/preview.html#pv_…, docs/open-previews.md). Here a signed-in person opens a preview for a while,
   sees who else has it open, and closes it. The preview itself is unreviewed code: it is shown in a frame without rights, whose address this page
   asks the hub for each time and never shows, or, when the owner gave previews an address of their own, in a tab of its own there, so that this page
   with its Close stays. The frame can tell this
   page three fixed words (static/preview-shim.js) and nothing else; they only choose which of our own sentences to show.
   The same page serves the portal (board_preview_…) and a person of a team hub (me_preview_…): whichever the hub lets this browser call. */
(()=>{
'use strict';
const $=id=>document.getElementById(id),el=(t,x,c)=>{const n=document.createElement(t);if(x!=null)n.textContent=x;if(c)n.className=c;return n};
const id=/^#(pv_[0-9a-f]{1,40})$/.exec(location.hash)?.[1]||'';
let kind='',view=null,frame=null,entered=null,seq=0,panel=false,busy=false,shownAt=0,note='',ended='';
const signIn=()=>'../oauth/portal?next='+encodeURIComponent(location.pathname+location.hash);
async function call(op,args){
  const r=await fetch('../api/rpc',{method:'POST',headers:{'Content-Type':'application/json','X-AI-Request':'1'},body:JSON.stringify({op,args})}),d=await r.json().catch(()=>({}));
  if(r.status===401){location.assign(signIn());throw Error('Sign in to go on.')}
  if(!r.ok){const e=Error(d.error||'The hub did not answer. Try again in a moment.');e.status=r.status;throw e}
  return d;
}
async function api(what,args){
  if(kind)return call(kind+what,args);
  let first=null;
  for(const k of ['board_preview_','me_preview_'])try{const d=await call(k+what,args);kind=k;return d}
  catch(e){if(e.status!==403&&!/^Unknown operation/.test(e.message)){kind=k;throw e}first=first||e}
  throw first;
}
const mins=s=>s>=5400?Math.round(s/3600)+' h left':s>=120?Math.round(s/60)+' min left':s>0?'about a minute left':'over';
const hoursText=h=>h===0?'Leave the time as it is':h===1?'1 hour':h+' hours';
function pill(text,tone){const p=$('pv-state');if(p.textContent!==text)p.textContent=text;p.className='pill pill-'+tone}
function say(text,button,run){
  const key=text+(button||'');if(key===note)return;note=key;
  const n=$('pv-note');n.replaceChildren();n.hidden=!text;if(!text)return;n.append(text);
  if(button){const b=el('button',button,'sm');b.type='button';b.onclick=press(run);n.append(b)}
}
/* One press at a time; what goes wrong is said on the page. */
function press(f){return async e=>{if(e&&e.preventDefault)e.preventDefault();if(busy)return;busy=true;try{await f()}catch(x){say(x.message)}finally{busy=false}}}
function computerWords(c){
  if(c.ready)return null;
  const p=el('span');
  if(c.why==='old')p.append(`${c.name} runs the client ${c.client}. Passing a preview on needs aihub-1.94.0 or newer: update it with Update all computers, or run `,el('code','aihub.py update'),' there.');
  else if(c.why==='switch')p.append(`${c.name} is on, but does not pass previews on yet. Its owner allows it there with `,el('code','aihub.py deploys previews on'),'. After that it takes up to half a minute.');
  else if(c.why==='gone')p.append('The computer that ran this preview is no longer connected to the hub.');
  else p.append(`${c.name} does not answer. It may be off, asleep or offline`+(c.last_seen?', and was last heard of '+new Date(c.last_seen*1000).toLocaleString():'')+'. This page goes on by itself when it is back.');
  return p;
}
const NOT={off:'Opening previews on other devices is off on this hub. An owner turns it on in Settings, Projects, Open previews on other devices.',project:'Opening previews on other devices is off for this project. An owner turns it on in Settings, Projects, Open previews on other devices.'};
function stateWords(v){
  if(v.allowed)return NOT[v.allowed]||'This preview cannot be opened here.';
  if(v.state==='starting'&&!v.services.length)return 'The preview is still starting. This page goes on by itself when it runs.';
  if(!['starting','running'].includes(v.state))return 'This preview is not running any more'+(v.why?': '+v.why.charAt(0).toLowerCase()+v.why.slice(1):'')+'.';
  if(!v.services.length)return 'This preview runs, but its app offers no page to open (no published port).';
  return '';
}
function draw(){
  const v=view,o=v.opening,open=!!o&&!v.allowed,framed=open&&!v.own_address;
  $('pv-title').textContent=v.title||'Preview';document.title=(v.title?v.title+' · ':'')+'Preview · AI Hub';
  const why=stateWords(v),pc=computerWords(v.computer),w=$('pv-why');
  w.replaceChildren(...[why?el('span',why):pc].filter(Boolean));w.hidden=!why&&!pc;
  $('pv-h').textContent=open?'Open on this device':why?'Not open':'Open this preview here';
  $('pv-what').textContent=`${v.project_name?v.project_name+'. ':''}It runs on ${v.computer.name} and is shown here through the hub.`+(ended&&!open?' '+ended:'');
  if(open&&v.own_address)$('pv-what').textContent+=' It opens in a tab of its own. Come back to this one to close it.';
  $('pv-form').hidden=!!why;
  if(!why){
    const h=$('pv-hours'),want=[...Array(v.longest).keys()].map(x=>x+1);if(open&&v.own_address)want.unshift(0);   // Go to the page keeps the time unless another is chosen
    if(h.options.length!==want.length){h.replaceChildren(...want.map(x=>{const n=el('option',hoursText(x));n.value=x;return n}));h.value=String(want[0]===0?0:Math.min(v.default,v.longest))}
    const s=$('pv-service');if(s.options.length!==v.services.length){s.replaceChildren(...v.services.map(x=>{const n=el('option',x);n.value=x;return n}));if(o)s.value=o.service}
    $('pv-service-l').hidden=v.services.length<2;$('pv-open').textContent=open?(v.own_address?'Go to the page':'Set the time again'):'Open on this device';
  }
  const others=$('pv-others');others.replaceChildren(...v.others.map(x=>el('p',`Also open for ${x.by}, ${mins(x.left_seconds)}.`)));
  if(why&&!open)pill(v.allowed?'Off':'Not running','neutral');else if(open)pill(v.computer.ready?mins(o.left_seconds):'Computer does not answer',v.computer.ready?'success':'warn');else pill('Ready','neutral');
  $('pv-acts').hidden=!open;$('pv-reload').hidden=$('pv-more').hidden=!framed;
  $('pv-panel').hidden=framed&&!panel;$('pv-more').setAttribute('aria-expanded',String(framed&&panel));$('pv-frame').hidden=!framed||panel;
  if(!framed&&frame){frame.remove();frame=null;entered=null}
  if(open&&o.live)say('This app wants to keep a connection open both ways (a WebSocket), for live updates. That part does not work here. The rest does.');
  else if(open&&!v.computer.ready)say(v.computer.name+' does not answer just now. What you see may be old.');
  else if(note&&(/does not answer just now/.test(note)))say('');
}
/* tab: an empty one the press opened, for a preview with an address of its own. Where the browser gave none, this page goes there, and Back comes back. */
async function enter(tab){
  const o=view.opening,got=await api('enter',{opening:o.id});
  if(got.own){if(tab&&!tab.closed)tab.location.replace(got.url);else location.assign(got.url);return true}
  const f=document.createElement('iframe');f.setAttribute('sandbox','allow-scripts allow-forms allow-modals');f.setAttribute('referrerpolicy','no-referrer');f.title='The preview: '+(view.title||'an app');
  entered={id:o.id,boot:got.boot,address:got.address,outside:o.outside,service:o.service};shownAt=0;const mine=f;
  f.src=got.url;$('pv-frame').replaceChildren(f);frame=f;
  setTimeout(()=>{if(frame===mine&&!shownAt&&view&&view.computer.ready&&!note)say('Nothing to see? The app may not show a page at its first address. If you run your own proxy in front of the hub, it may add page rules of its own: see the guide, Open previews.')},15000);
}
async function refresh(){
  const mine=++seq,v=await api('page',{id});if(mine!==seq)return;   // a later look has answered already
  const had=view&&view.opening;view=v;
  if(had&&!v.opening)ended=v.last?(v.last.why||'It was closed')+'.':'';
  draw();
  const o=v.opening;if(o&&!v.allowed&&!v.own_address&&(!entered||entered.id!==o.id||entered.boot!==v.boot||entered.outside!==o.outside||entered.service!==o.service||(entered.address&&(!v.address||entered.address<v.address))))await enter();   // the last: this device's address was dropped, as after many reloads elsewhere
}
async function open(hours,outside,tab){
  const fresh=!view.opening;ended='';await api('open',{id,hours,service:$('pv-service').value||'',outside});panel=false;say('');if(view.own_address)$('pv-hours').replaceChildren();
  if(fresh||view.own_address)entered=null;await refresh();if(view.own_address&&view.opening)return enter(tab);
}
/* A new tab has to be opened in the press itself, before the hub has answered; it is closed again when nothing came of it. */
async function openPressed(){
  const tab=view.own_address?window.open('about:blank','_blank'):null;let there=false;if(tab)try{tab.opener=null}catch(e){}
  const o=view.opening,hours=Number($('pv-hours').value),service=$('pv-service').value||'',outside=$('pv-outside').checked||!!o?.outside,same=o&&view.own_address&&!hours&&outside===o.outside&&(!service||service===o.service);
  try{there=same?await enter(tab):await open(hours,outside,tab)}
  finally{if(tab&&!there)tab.close()}
}
addEventListener('message',e=>{
  if(!frame||e.source!==frame.contentWindow||!e.data)return;const w=e.data.aihubPreview;
  if(w==='shown'){shownAt=Date.now();if(/^Nothing to see/.test(note))say('')}
  else if(w==='blocked'&&view.opening&&!view.opening.outside)say('This page asked for files from other sites, such as a CDN, and did not get them.','Allow them and reload',()=>open(0,true));
  else if(w==='live'&&view.opening){view.opening.live=true;draw()}
});
if(!id){$('pv-h').textContent='No preview named';$('pv-what').textContent='Open this page from a task: its preview has the link Open on this device.';pill('','neutral');return}
$('pv-form').onsubmit=press(openPressed);
$('pv-reload').onclick=press(async()=>{say('');await enter()});
$('pv-more').onclick=()=>{panel=!panel;draw();if(panel)$('pv-panel').focus()};
$('pv-close').onclick=press(async()=>{await api('close',{opening:view.opening.id});say('');panel=false;await refresh();if(!view.opening)say('Closed on every device you had it open on.');$('pv-panel').focus()});
const here=location.origin+location.pathname+location.hash;
$('pv-copy').onclick=press(async()=>{await navigator.clipboard.writeText(here);$('pv-copy').textContent='Copied';setTimeout(()=>{$('pv-copy').textContent='Copy link'},2000)});
if(/^(localhost|127\.|\[?::1\]?$)/i.test(location.hostname)){$('pv-ph-text').textContent='This hub is open by this computer\'s own address, which a phone cannot reach. Open the hub by its network address first.';$('pv-qr').hidden=true}
else try{$('pv-qr').append(window.aihubQRSvg(here,'QR code of this page\'s address'))}catch(e){$('pv-qr').hidden=true}
const look=()=>refresh().catch(e=>{if(!view){$('pv-h').textContent='Not available';$('pv-what').textContent=e.message;pill('','neutral')}else say(e.message)});
look();setInterval(()=>{if(!document.hidden&&!busy)look()},7000);
document.addEventListener('visibilitychange',()=>{if(!document.hidden&&!busy)look()});
})();
