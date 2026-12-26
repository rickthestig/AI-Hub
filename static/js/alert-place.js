/* Where a tapped alert opens (hub 1.262.0; hubstore/places.py, docs/phone-alerts.md). static/js/route.js asks here first:
   - alertPlaceGo(parts): the addresses that name one thing inside a page: #connections/tasks/<routine>, #connections/quick/<quick task>, #connections/flow/<routine>,
     #connections/computers/<key or computer>, #connections/later/<id>, #board/person/<id>, #board/lessons/<id>, #status/wrong/<problem>, #status/usage and
     #status/digest. A promise, or null when the address is none of them. A thing that is gone raises, as the hub's own answer does.
   - alertPlaceList(address, error): what to open instead when the hub says that the thing is gone, or null for any other fault (a hub that cannot be asked
     has not said that anything is settled).
   - alertPlacePanel(id): a panel of the open project (#project/<id>/<tab>/at/<panel>), once it is drawn.
   Also on a person's own page (static/me.html): #me-..., one of its panels. */
'use strict';
(()=>{
const GONE=/\bno such\b|\bnot found\b|\bnot (?:here|in the list|on this hub) any ?more\b|may never have waited here/i,WAIT=150,TRIES=40;
const gone=()=>{throw Error('No such thing any more')},sleep=ms=>new Promise(r=>setTimeout(r,ms));
async function find(look){for(let n=0;n<TRIES;n++){const got=look();if(got)return got;await sleep(WAIT)}return null}
function show(node,to){
  if(typeof revealIn==='function')revealIn(node);
  const h=to||node;if(!h.hasAttribute||!h.hasAttribute('tabindex'))h.tabIndex=-1;
  node.scrollIntoView({block:'center'});h.focus({preventScroll:true});
}
if($('me-notice')){   // a person's own page
  const PANEL=/^#(me-[a-z-]{2,40})$/;let seq=0;
  const go=async()=>{
    const m=PANEL.exec(location.hash),mine=++seq;if(!m)return;
    const box=await find(()=>{const n=$(m[1]);return mine!==seq||n&&!n.hidden?n||true:null});
    if(mine!==seq)return;
    if(box&&box!==true)show(box,box.querySelector('h2,h3'));else notice('That is already settled.');
    try{history.replaceState(history.state,'',location.pathname+location.search)}catch(e){}   // said once, not at each reload
  };
  addEventListener('hashchange',go);
  if('serviceWorker' in navigator)navigator.serviceWorker.addEventListener('message',e=>{const r=e.data&&e.data.route;if(typeof r==='string'&&PANEL.test(r)){if(location.hash===r)go();else location.hash=r}});
  go();return;
}
const tab=(name,key)=>{const t=typeof viewTabSets==='object'?viewTabSets[name]:null;if(t)t.select(key)};
async function devices(key){view('connections');tab('connections',key);if(typeof connectionsLoad==='function')return connectionsLoad()}
const row=(list,id)=>()=>{const box=$(list);return box&&[...box.children].find(r=>r.dataset&&r.dataset.id===id)||null};
/* A row of a list that is folded: open the fold first. */
function rowShow(r,list){if(r.hidden&&list._foldBtn)list._foldBtn.click();show(r)}
async function routine(id){
  devices('tasks').catch(()=>{});const got=(await api('routines_list')).routines||[];if(!got.some(r=>r.id===id))gone();
  const r=await find(row('routine-list',id));if(r)rowShow(r,$('routine-list'));
}
async function quick(id){
  devices('tasks').catch(()=>{});const h=await api('prompt_handoff_read',{id});
  if(h.talk&&typeof talkOpen==='function')return talkOpen(h.talk);
  if(typeof laterDialog!=='function'||typeof promptRow!=='function')return;
  const {d,body,acts}=laterDialog('Quick task'),close=el('button','Close'),r=promptRow(h),more=r.querySelector('details');close.type='button';close.onclick=()=>shut(d);
  if(more)more.open=true;body.append(r);acts.append(close);openDialog(d);close.focus();
}
async function flow(id){
  devices('tasks').catch(()=>{});const r=((await api('routines_list')).routines||[]).find(x=>x.id===id);if(!r)gone();
  if(typeof recipeFlowOpen==='function')await recipeFlowOpen({id,name:r.name});
}
async function computer(id){
  await devices('computers');
  if(typeof connDetails==='object'&&connDetails.has(id))return connShow(id);
  const head=[...document.querySelectorAll('#tokens [data-pc]')].find(n=>n.dataset.pc===id);if(!head)gone();show(head);
}
async function lesson(id){
  await lessonsFocus(id);if(/^sg_/.test(id))return;
  if(!await find(()=>typeof lessonsBusy==='undefined'||!lessonsBusy))return;
  const r=document.querySelector(`[data-lesson="${CSS.escape(id)}"]`);if(!r)gone();show(r);
}
async function wrong(id){
  await statusGo('wrong');
  const v=typeof hubHealth==='object'?hubHealth.last:null;if(!v)return;
  const line=[...document.querySelectorAll('[data-hh-line]')].find(n=>n.dataset.hhLine===id);
  if(line)return show(line);
  if(!v.left.some(l=>l.id===id))gone();   // left for a while: it stands under Left for now
}
async function usage(){await statusGo('usage');if(typeof popupOpen==='function')popupOpen('usage-cost')}
async function digest(){await statusGo('digest');const box=await find(()=>{const n=$('weekly-digest');return n&&!n.hidden?n:null});if(box){if(box.tagName==='DETAILS')box.open=true;show(box,box.querySelector('h2,h3'))}}
const TO={'connections/tasks':routine,'connections/quick':quick,'connections/flow':flow,'connections/computers':computer,
 'connections/later':async id=>{devices('tasks').catch(()=>{});await laterOpen(id)},'board/person':async id=>{view('board');await pplOpen(id)},'board/lessons':lesson,'status/wrong':wrong};
window.alertPlaceGo=([kind,one,two])=>{
  if(kind==='status'&&!two)return one==='usage'?usage():one==='digest'?digest():null;
  const f=two&&TO[kind+'/'+one];return f?f(two):null;
};
window.alertPlaceList=(hash,e)=>{
  if(!GONE.test(String(e&&e.message||'')))return null;
  const [kind,one]=String(hash||'').replace(/^#/,'').split('/');
  return {decision:()=>openHubSettings('approvals'),project:()=>view('projects'),board:()=>{view('board');if(one==='lessons')tab('board','lessons')},talk:()=>{if(typeof talkShow==='function')talkShow('')},
   connections:()=>{view('connections');tab('connections',one==='computers'?'computers':'tasks')},status:()=>{if(currentView!=='status')return statusGo('wrong')}}[kind]||null;
};
window.alertPlacePanel=async id=>{if(!/^[a-z][a-z-]{1,60}$/.test(id||''))return;const p=await find(()=>{const n=$(id);return n&&!n.hidden&&n.children.length?n:null});if(p)show(p,p.querySelector('h2,h3'))};
})();
