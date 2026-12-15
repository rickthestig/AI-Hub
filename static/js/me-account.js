/* Your account, on a person's own page (hub 1.107.0; hubstore/accounts.py, hubweb/sso_ops.py me_account_*, me_key_rename, me_prefs_*,
   docs/accounts.md). Every key a person adds (computers, and apps such as Claude they connect) belongs to one account. This panel renames a key
   so two of the same kind can be told apart, sets the theme, colours and see-through panels, and turns syncing on or off: while it is on,
   those choices and the portal's views follow the person to their other devices (static/js/prefs-sync.js). Shows the owner's limit on keys,
   if any. Uses me.js's helpers ($, el, notice, api, act, row, button, when). Classic script, no inline code. */
'use strict';
(()=>{
const THEMES=[['auto','Follow the system'],['dark','Dark'],['light','Light']];
// The same ids and names as GROUPS in static/app.js (static/palettes.css draws them).
const PALETTES=[['default','Default'],['violet','Violet Daybreak'],['peach','Peach Sunrise'],['sakura','Sakura Pond'],['lagoon','Lagoon Morning'],['sunflower','Sunflower Noon'],['bamboo','Bamboo Light'],['camellia','Camellia Dusk'],['orchid','Orchid Twilight'],['star','Star River'],
  ['indigo','Indigo Hour'],['cedar','Cedar Smoke'],['moonhaze','Moon Haze'],['kyoto','Kyoto Dusk'],['harbor','Harbor Dawn'],['moss','Moss Light'],['yuzu','Yuzu Grove'],['aurora','Aurora Field'],['sage','Sage Horizon'],['kelp','Kelp Forest'],['lowtide','Low Tide'],['fuji','Fuji Morning'],['snow','Snow Country'],['lantern','Lantern Dusk'],['tottori','Tottori Dunes'],['autumn','Autumn Ridge'],['persimmon','Persimmon Haze'],['plumember','Plum Ember'],['shrine','Shrine Gate'],['redhorizon','Red Horizon'],
  ['ember','Ember Rain'],['bloom','Signal Bloom'],['dune','Satin Dune'],['lilac','Lilac Tide']];
const GLASS=[['off','Off'],['light','Light'],['medium','Medium'],['strong','Strong']];
const get=(k,list,d)=>{let v=d;try{v=localStorage.getItem(k)||d}catch(e){}return list.some(([x])=>x===v)?v:d};
const put=(k,v)=>{try{localStorage.setItem(k,v)}catch(e){}};   // prefs-sync.js sends it on while syncing is on
function look(){
  const root=document.documentElement,theme=get('aihub-theme',THEMES,'auto'),pal=get('aihub-palette',PALETTES,'default');
  if(theme==='auto')delete root.dataset.theme;else root.dataset.theme=theme;
  root.dataset.scheme=theme==='light'||(theme==='auto'&&matchMedia('(prefers-color-scheme: light)').matches)?'light':'dark';
  if(pal==='default')delete root.dataset.palette;else root.dataset.palette=pal;
  root.dataset.glass=get('aihub-glass',GLASS,'off');
}
function choose(id,label,key,list,d){
  const s=document.createElement('select');s.id=id;
  for(const [k,text] of list){const o=document.createElement('option');o.value=k;o.textContent=text;s.append(o)}
  s.value=get(key,list,d);s.onchange=()=>{put(key,s.value);look()};
  const l=el('label',label);l.htmlFor=id;
  const wrap=el('div',undefined,'me-form');wrap.append(l,s);return wrap;
}
function keyRow(k){
  const sub=[k.kind==='app'?'connected app':'computer',k.read_only?'read only':'','last used '+when(k.last_seen)].filter(Boolean).join(' · ');
  const r=row(k.label||k.id,sub,button('Rename','ghost',async()=>{
    const input=document.createElement('input');input.value=k.label||'';input.maxLength=100;input.setAttribute('aria-label','New name for '+(k.label||k.id));
    const save=button('Save','',async()=>{await api('me_key_rename',{id:k.id,label:input.value});notice('Renamed.');await show();if(typeof keys==='function')await keys()});
    input.onkeydown=e=>{if(e.key==='Enter'){e.preventDefault();save.click()}};
    r.replaceChildren(input,save,button('Cancel','ghost',async()=>r.replaceWith(keyRow(k))));input.focus();
  }));
  return r;
}
async function show(){
  let a;
  try{a=await api('me_account_get')}
  catch(x){$('me-account-panel').hidden=true;return}   // an older hub
  const panel=$('me-account-panel'),body=$('me-account');panel.hidden=false;
  const kids=[el('p',`${a.computers} computer${a.computers===1?'':'s'} and ${a.apps} connected app${a.apps===1?'':'s'} on your account.`+(a.rules&&a.rules.people_keys_max?` This hub lets each person add up to ${a.rules.people_keys_max}.`:''),'muted small-note')];
  const list=el('div',undefined,'rows');for(const k of a.keys)list.append(keyRow(k));kids.push(list);
  kids.push(el('h3','Look'));
  kids.push(choose('me-look-theme','Theme','aihub-theme',THEMES,'auto'),choose('me-look-palette','Colours','aihub-palette',PALETTES,'default'),choose('me-look-glass','See-through panels','aihub-glass',GLASS,'off'));
  kids.push(el('h3','Sync across devices'));
  kids.push(el('p',a.sync?'On: your theme, colours and the portal\'s views follow you to your other devices.':(a.why||'Off')+': each browser keeps its own choices.','muted small-note'));
  const acts=el('div',undefined,'row-actions');
  if(a.sync_choice||a.why!=="The hub's owner turned syncing off for people")
    acts.append(button(a.sync_choice?'Stop syncing':'Sync across devices','',async()=>{await api('me_account_set',{sync:!a.sync_choice});notice(a.sync_choice?'Syncing is off.':'Syncing is on.');if(typeof prefsSync==='object')await prefsSync.pull();await show()}));
  if(a.sync&&typeof prefsSyncSeed==='function')acts.append(button('Use this browser\'s look everywhere','ghost',async()=>{const r=await prefsSyncSeed();if(!r.on)throw Error(r.why||'Syncing is off.');notice(r.sent?`Copied ${r.sent} choice${r.sent===1?'':'s'} to your account.`:'Nothing new to copy, or it did not go through. Try again in a moment.');await show()}));
  if(a.prefs)acts.append(button('Clear and stop syncing','ghost',async()=>{await api('me_prefs_clear');notice('Cleared. Each browser keeps what it shows now.');await show()}));
  kids.push(acts);
  body.replaceChildren(...kids);
}
addEventListener('aihub-prefs',()=>{look();for(const [id,key,list,d] of [['me-look-theme','aihub-theme',THEMES,'auto'],['me-look-palette','aihub-palette',PALETTES,'default'],['me-look-glass','aihub-glass',GLASS,'off']]){const s=$(id);if(s)s.value=get(key,list,d)}});
show();
})();
