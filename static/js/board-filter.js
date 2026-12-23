/* Find work on the board (hub 1.239.0; docs/agent-board.md, "Filter the board"). Loaded after board-arrange.js; board.js asks bfOn and bfFits while it
   draws (boardDraw), so the filter works over the tasks that are loaded, in Board and in List, and asks the hub nothing.
   - A search box (title, detail, note, group, item and project; every word must be there), Needs me, Stuck, and under More filters the project,
     the agent, the computer and the priority. Each column says "4 of 31". Clear shows everything again.
   - The filter is part of the page's address (#board/find/..., static/js/route.js), so a reload keeps it and the address can be shared.
   - Save view gives a filter a name. Views are kept with your account when its choices are synced (account_prefs, hubstore/accounts.py; the same
     on your other devices), else in this browser under your account. Each has the link above; Jump to lists them.
   Every top-level name here starts with bf. Nothing here uses innerHTML. */
const BF_KEY='aihub.board.views',BF_VIEWS=12,BF_ROOM=2000,BF_SEEN=600;   // room: the most characters an account keeps for one choice; seen: how much of a detail the hub sends with the board
const BF_PICKS=[['project','Any project','Project'],['agent','Any agent','Agent'],['computer','Any computer','Computer'],['priority','Any priority','Priority']];
let bfNow={},bfViews=null,bfTimer=0,bfMore=false;
/* ---- the filter ---- */
function bfClean(f){   // only what is known, short, and not empty: an address may hold anything
  const out={};
  for(const k of ['q','project','agent','computer'])if(typeof f[k]==='string'&&f[k].trim())out[k]=f[k].trim().slice(0,100);
  if(['1','2','3'].includes(String(f.priority)))out.priority=String(f.priority);
  if(f.me&&f.me!=='0')out.me='1';if(f.stuck&&f.stuck!=='0')out.stuck='1';
  return out;
}
function bfText(f=bfNow){return new URLSearchParams(bfClean(f)).toString()}
function bfRead(text){return bfClean(Object.fromEntries(new URLSearchParams(String(text||'').slice(0,600))))}
function bfOn(){return Object.keys(bfNow).length>0}
function bfHash(f=bfNow){const t=bfText(f);return t?'#board/find/'+encodeURIComponent(t):''}
/* Who has a task: agents and computers, by name, from the roster entry it went to and the computer that took it. */
function bfWho(t){
  const agents=new Set(),computers=new Set(),name=a=>a?bAgentName(a):'';
  for(const id of [t.assignee,t.reviewer]){
    if(!id)continue;
    if(id.startsWith('leader:')){agents.add('The leader');continue}
    const e=boardAgentsState?.agents?.find(x=>x.id===id),any=/^any:([^@]*)@/.exec(id),agent=name(e?e.agent:any?any[1]:'');
    if(agent)agents.add(agent);
    if(e&&e.target&&id===t.assignee)computers.add(String(e.target_label||'').replace(/ \((?:computer|connector)\)$/,''));
  }
  if(t.pickup?.computer)computers.add(t.pickup.computer.replace(/ \(connector\)$/,''));
  return {agents,computers};
}
function bfNeedsMe(t){return t.status==='needs_you'||!!t.needs_yes||t.tools?.state==='needs_ok'||(Array.isArray(t.folders)&&t.folders.some(x=>x.state==='needs_ok'))}
function bfStuck(t){const p=t.pickup||{};return ['unclaimed','stalled'].includes(p.alert)||p.lease==='lost'||!!p.retry_reason||(t.status==='needs_you'&&!t.result&&!t.review)}
function bfOwn(t,f){
  if(f.project&&(t.project||'(none)')!==f.project)return false;
  if(f.priority&&String(t.priority)!==f.priority)return false;
  if(f.me&&!bfNeedsMe(t))return false;
  if(f.stuck&&!bfStuck(t))return false;
  if(f.agent||f.computer){const w=bfWho(t);if((f.agent&&!w.agents.has(f.agent))||(f.computer&&!w.computers.has(f.computer)))return false}
  if(f.q){
    const hay=[t.title,t.detail,t.note,t.group,t.id,t.job_label,t.product?boardTasks.get(t.product)?.title:'',bvProject(t)].filter(Boolean).join('\n').toLowerCase();
    if(!f.q.toLowerCase().split(/\s+/).every(w=>hay.includes(w)))return false;
  }
  return true;
}
// An item shows when it fits, or one of its open tasks does.
function bfFits(t){return bfOwn(t,bfNow)||(t.kind==='product'&&[...boardTasks.values()].some(k=>k.product===t.id&&!['done','cancelled'].includes(k.status)&&bfOwn(k,bfNow)))}
function bfSet(f,{type=false}={}){
  const next=bfClean(f);if(bfText(next)===bfText())return bfDraw();
  bfNow=next;clearTimeout(bfTimer);
  const go=()=>{if(boardLast&&!boardHeld())boardDraw();if(typeof bvBulkBar==='function'){bvTicks();bvBulkBar()}if(typeof routeWrite==='function'&&currentView==='board')routeWrite('replace')};
  bfDraw();if(type)bfTimer=setTimeout(go,150);else go();
}
/* ---- the bar over the columns ---- */
function bfBar(){
  let bar=$('bf-bar');if(bar)return bar;
  const box=$('board-panel'),before=$('board-items');if(!box||!before)return null;
  bar=el('div',undefined,'bf-bar');bar.id='bf-bar';bar.setAttribute('role','search');bar.setAttribute('aria-label','Filter the board');
  const q=bInput('','Find on the board',100,'search');q.id='bf-q';q.setAttribute('aria-label','Find on the board');
  q.addEventListener('input',()=>bfSet({...bfNow,q:q.value},{type:true}));
  const flip=(key,label,title)=>{const b=el('button',label,'chip');b.type='button';b.dataset.key=key;b.title=title;b.onclick=()=>bfSet({...bfNow,[key]:bfNow[key]?'':'1'});return b};
  const more=el('button','More filters','chip');more.type='button';more.id='bf-more';more.setAttribute('aria-controls','bf-picks');more.onclick=()=>{bfMore=!bfMore;bfDraw()};
  const picks=el('div',undefined,'bf-picks');picks.id='bf-picks';
  for(const [key,any,name] of BF_PICKS){const s=el('select');s.dataset.key=key;s.setAttribute('aria-label',name);s.append(new Option(any,''));s.onchange=()=>bfSet({...bfNow,[key]:s.value});picks.append(s)}
  const said=el('span','','bf-said muted small-note');said.id='bf-said';said.setAttribute('role','status');
  const past=el('button','Search finished tasks','link-button');past.type='button';past.id='bf-past';past.hidden=true;   // 1.258.1: Find looks only at open work
  past.onclick=()=>{const f=bfNow.q||'';boardPagePanel();$('board-page-query').value=f;return boardPageShow('all')};
  const clear=el('button','Clear','sm');clear.type='button';clear.id='bf-clear';clear.onclick=()=>{bfSet({});q.focus()};
  const views=el('div',undefined,'bf-views');views.id='bf-views';
  bar.append(q,flip('me','Needs me','Waits for your answer, your yes or your review'),flip('stuck','Stuck','Nobody took it, its agent went quiet or stopped, or its last try failed'),more,said,past,clear,picks,views);
  before.before(bar);bfLoad();return bar;
}
function bfChoices(){   // what there is to pick among the open tasks
  const open=[...boardTasks.values()].filter(t=>!['done','cancelled'].includes(t.status)),projects=new Map(),agents=new Set(),computers=new Set();
  for(const t of open){projects.set(t.project||'(none)',t.project?bvProject(t)||t.project:'No project');const w=bfWho(t);w.agents.forEach(x=>agents.add(x));w.computers.forEach(x=>x&&computers.add(x))}
  const list=s=>[...s].map(x=>[x,x]).sort((a,b)=>a[1].localeCompare(b[1]));
  return {project:[...projects].sort((a,b)=>a[1].localeCompare(b[1])),agent:list(agents),computer:list(computers),priority:BOARD_PRIORITY};
}
function bfDraw(){   // the bar as the filter is now; only what changed is touched, so an open list and the box you type in stay
  const bar=bfBar();if(!bar)return;
  const f=bfNow,cols=Object.values(boardLast?.columns||{}).flat().filter(t=>!['done','cancelled'].includes(t.status)),q=$('bf-q');
  bar.hidden=!cols.length&&!bfOn()&&!(boardLast?.items||[]).length;
  if(q!==document.activeElement&&q.value!==(f.q||''))q.value=f.q||'';
  for(const b of bar.querySelectorAll('.chip'))if(b.dataset.key)b.setAttribute('aria-pressed',String(!!f[b.dataset.key]));
  const picked=BF_PICKS.some(([k])=>f[k]),open=bfMore||picked,more=$('bf-more');more.setAttribute('aria-expanded',String(open));more.hidden=picked;$('bf-picks').hidden=!open;
  if(open){
    const all=bfChoices();
    for(const s of $('bf-picks').children){
      const key=s.dataset.key,rows=all[key];if(f[key]&&!rows.some(r=>r[0]===f[key]))rows.push([f[key],(key==='project'&&typeof bvNames!=='undefined'&&bvNames?.get(f[key])||f[key])+' (none now)']);
      const want=JSON.stringify(rows);if(s._rows!==want){s._rows=want;s.replaceChildren(s.children[0],...rows.map(([v,t])=>new Option(t,v)))}
      if(s.value!==(f[key]||''))s.value=f[key]||'';
      s.classList.toggle('bf-set',!!f[key]);
    }
  }
  const on=bfOn(),fit=on?cols.filter(bfFits).length:0,said=on?(fit?fit+' of '+countNoun(cols.length,'task'):'No open task matches')+(f.q&&cols.some(t=>/…$/.test(t.detail||'')&&t.detail.length>BF_SEEN-100)?`. Of a long detail, only the first ${BF_SEEN} characters are searched here; Search everything looks at all of it.`:''):'';
  if($('bf-said').textContent!==said)$('bf-said').textContent=said;
  $('bf-past').hidden=!f.q||typeof boardPageShow!=='function';$('bf-clear').hidden=!on;$('board-panel').classList.toggle('bf-on',on);
  bfViewsDraw();
}
function bfDrawn(){bfDraw()}
/* ---- named views ---- */
// 1.244.0: a view may hold the table's columns, sorting and groups too (t, static/js/board-table.js); one without them changes only the filter.
function bfTable(x){return typeof btText==='function'&&typeof x.t==='string'&&x.t?btText(btRead(x.t)):''}
function bfSame(v){return v.f===bfText()&&(!v.t||(typeof btViewText==='function'&&btViewText()===v.t))}
function bfShowView(v,on){if(typeof btViewShow==='function'&&v.t)btViewShow(on?v.t:'');bfSet(on?bfRead(v.f):{})}
function bfViewsClean(v){
  if(typeof v==='string')try{v=JSON.parse(v)}catch(e){v=[]}
  return (Array.isArray(v)?v:[]).filter(x=>x&&typeof x.n==='string'&&x.n.trim()&&typeof x.f==='string'&&(bfText(bfRead(x.f))||bfTable(x))).slice(0,BF_VIEWS).map(x=>({n:x.n.trim().slice(0,40),f:bfText(bfRead(x.f)),...(bfTable(x)?{t:bfTable(x)}:{})}));
}
async function bfAccount(changes){   // the account's copy: a list, or null where it is not synced or not to be had
  if(typeof portalMay==='function'&&!portalMay('account_prefs_get'))return null;
  try{const r=changes?await api('account_prefs_set',{changes,device:'portal'}):await api('account_prefs_get',{since:0});return r&&r.sync&&r.prefs?r.prefs:null}catch(e){if(changes)throw e;return null}
}
async function bfLoad(){
  bfViews=bfViewsClean(prefGet(BF_KEY,[]));
  const kept=await bfAccount();if(kept&&kept[BF_KEY]!==undefined){bfViews=bfViewsClean(kept[BF_KEY]);prefSet(BF_KEY,bfViews)}
  bfViewsDraw();
}
async function bfKeep(change){   // read again first: another device may have added one
  const kept=await bfAccount(),next=change(kept&&kept[BF_KEY]!==undefined?bfViewsClean(kept[BF_KEY]):bfViews||[]),text=JSON.stringify(next);
  if(next.length>BF_VIEWS)throw Error('You have '+BF_VIEWS+' views, which is the most there can be: delete one first.');
  if(text.length>BF_ROOM)throw Error('Your views take too much room together: delete one, or use a shorter name.');
  if(kept)await bfAccount({[BF_KEY]:text});
  prefSet(BF_KEY,next);bfViews=next;bfViewsDraw();return !!kept;
}
function bfViewsDraw(){
  const box=$('bf-views');if(!box)return;
  const views=bfViews||[],mine=views.find(v=>v.t&&bfSame(v))||views.find(bfSame),table=typeof btViewText==='function'&&!!btViewText(),nodes=[];
  const node=(key,make)=>{const old=[...box.children].find(n=>n._bf===key);const n=old||make();n._bf=key;nodes.push(n);return n};
  for(const v of views){
    const b=node('v:'+v.n+'\n'+v.f+'\n'+(v.t||''),()=>{const b=el('button',v.n,'chip');b.type='button';b.onclick=()=>bfShowView(v,!bfSame(v));return b});
    b.setAttribute('aria-pressed',String(v===mine));
  }
  if((bfOn()||table)&&bfViews){
    if(!mine||(table&&!mine.t))node('save',()=>bButton('Save view','sm ghost',async()=>{
      const f=bfText(),t=typeof btViewText==='function'?btViewText():'',name=await askText({title:'Save this view',label:'Name',hint:(t?'The columns, the order and the groups of the table are saved with the filter. ':'')+'A name you already use is replaced.',maxlength:40,required:true,yes:'Save view'});if(name===null||!name.trim())return;
      const n=name.trim(),synced=await bfKeep(l=>[...l.filter(v=>v.n.toLowerCase()!==n.toLowerCase()),{n,f,...(t?{t}:{})}]);
      notice(`View "${n}" saved${synced?' with your account':' in this browser'}.`)}));
    if(bfOn()&&typeof copyButton==='function')node('link',()=>copyButton(()=>location.origin+location.pathname+bfHash(),'link to this view','Copy link'));
    if(mine)node('gone',()=>bButton('Delete view','sm ghost',async()=>{
      const v=(bfViews||[]).find(x=>x.t&&bfSame(x))||(bfViews||[]).find(bfSame);if(!v)return;
      await bfKeep(l=>l.filter(x=>x.n!==v.n));
      notice(`View "${v.n}" deleted.`,false,{ms:10000,action:{label:'Undo',run:async()=>{await bfKeep(l=>[...l.filter(x=>x.n!==v.n),v])}}})}));
  }
  if(nodes.length!==box.children.length||nodes.some((n,i)=>n!==box.children[i]))box.replaceChildren(...nodes);
  box.hidden=!nodes.length;
}
/* An address with a filter in it (static/js/route.js), or a view picked in Jump to. */
function bfGo(text){view('board');if(typeof viewTabSets==='object'&&viewTabSets.board)viewTabSets.board.select(viewTabSets.board.buttons[0].dataset.tab);bfSet(bfRead(text))}
window.jumpToExtras=window.jumpToExtras||[];
window.jumpToExtras.push(()=>(bfViews||[]).map(v=>({label:'Board view: '+v.n,hint:'Board',run:()=>{bfGo(v.f);if(v.t&&typeof btViewShow==='function')btViewShow(v.t)}})));
