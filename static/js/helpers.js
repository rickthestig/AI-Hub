/* Formatting and busy-state helpers used across the portal (bytes, durations, busy buttons, counting figures, stat tiles). */
/* ---- Helpers ---- */
function fmtBytes(n){
  if(typeof n!=='number'||!isFinite(n))return '—';
  const units=['B','KiB','MiB','GiB','TiB'];
  let i=0;
  while(n>=1024&&i<units.length-1){n/=1024;i++}
  return (i===0?String(n):n.toFixed(n>=100?0:1))+' '+units[i];
}
/* "1 file", "3 files" (hub 1.210.1). Its own name on purpose: widgets.js, clashes.js and ui/core.js each keep a plural() of their own that
   the other portal scripts cannot see. */
/* What becomes of work that was just added, by the answer of the hub (hub 1.307.0): never "breaks it into tasks" for what cannot start now. */
function boardAddedWords(t,plan){
  t=t||{};const one=t.kind==='task',then=one?'an agent takes it':plan?'the leader plans it, and the plan waits for you':'the leader breaks it into tasks',said=one?'Added as one task':'Added';
  if(t.needs_yes)return said+': it waits for a yes, then '+then+'.';
  if(t.stopped)return said+'. Nothing starts yet: '+t.stopped.replace(/^Automation is paused for this project/,'its project is paused').replace(/^[A-Z](?=[a-z])/,x=>x.toLowerCase()).replace(/[.]?$/,'.');
  if(t.not_before&&t.not_before>Date.now()/1000)return said+'. It does not go out before '+(typeof laterWhen==='function'?laterWhen(t.not_before):new Date(t.not_before*1000).toLocaleString())+'.';
  if(t.paused)return said+'. It is paused.';
  if(t.room)return said+'. It goes out when a plan has room.';
  if((t.depends||[]).length)return said+'. It waits for '+countNoun(t.depends.length,'other task')+' first.';
  return one?'Added as one ready task.':said+': '+then+'.';
}
/* The colour codes a terminal program prints (ESC [0m and the like) taken out of what is drawn (hub 1.323.0): the hub and the client drop them from now on, but what was kept before
   still has them. A text comes back without them; a list or an object is cleaned in place. */
const TERM_CODES=/\x1b\[[0-?]*[ -\/]*[@-~]|\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)?|\x1b[ -\/]*[0-~]?|\x9b[0-?]*[ -\/]*[@-~]/g;
function termPlain(x){
  if(typeof x==='string')return /[\x1b\x9b]/.test(x)?x.replace(TERM_CODES,''):x;
  if(x&&typeof x==='object')for(const k of Object.keys(x)){const v=x[k];if(v&&(typeof v==='string'||typeof v==='object')){const w=termPlain(v);if(w!==v)x[k]=w}}
  return x;
}
function countNoun(n,one,many){return n+' '+(n===1?one:(many||one+'s'))}
/* Bring a line or row into view inside the part that scrolls (hub 1.307.0): scrollIntoView moved the whole page as well, so the button just pressed was gone. The page
   moves only when the line would still be out of sight. how: center, start (at the top, as a heading: 1.312.6) or nearest (nothing moves when it can be seen already). smooth: only
   where the page itself scrolls. */
function paneShow(n,how='center',smooth=false){
  const page=smooth?{block:how,behavior:'smooth'}:{block:how};
  if(!n||!n.scrollIntoView)return;
  if(typeof getComputedStyle!=='function'||!n.getBoundingClientRect||!n.parentElement)return n.scrollIntoView(page);
  const p=paneOf(n);if(!p)return n.scrollIntoView(page);
  const a=n.getBoundingClientRect(),b=p.getBoundingClientRect(),above=a.top-b.top-p.clientTop;
  if(how==='start')p.scrollTop+=above-(parseFloat(getComputedStyle(n).scrollMarginTop)||0);
  else if(how==='center'||above<0||above+a.height>p.clientHeight)p.scrollTop+=above-Math.max(0,(p.clientHeight-a.height)/2);
  n.scrollIntoView({block:'nearest'});
}
function paneOf(n){   // the part around n that scrolls now, or null: the page
  let p=n&&n.parentElement;
  while(p&&p!==document.body&&p!==document.documentElement&&!(p.scrollHeight>p.clientHeight+1&&/auto|scroll/.test(getComputedStyle(p).overflowY)))p=p.parentElement;
  return !p||p===document.body||p===document.documentElement?null:p;
}
/* The open project at the moment of asking (hub 1.231.0): take it before a request, call it after. False once another project (or another
   revision) is open, so a late answer is never drawn or acted on under a project it does not belong to. */
function projectStill(){const id=current&&current.id,rev=current&&current.selected_revision;return ()=>!!current&&current.id===id&&current.selected_revision===rev}
/* After a save: open the project again, but only when it is still the one on screen, so a slow save never pulls you back to it. */
async function projectReload(id,revision){if(current&&current.id===id&&(typeof currentView==='undefined'||currentView==='detail'))await openProject(id,revision)}
/* A form of a project was sent and another project is open now: its kept draft (polish.js) goes too, unless it was changed since. */
function projectDraftSent(id,sent){
  const d=typeof polishDrafts!=='undefined'&&polishDrafts.get(id);
  if(d)for(const [f,text] of Object.entries(sent))if(d[f]===text)delete d[f];
  if(d)polishDrafts.set(id,d);   // 1.305.0: a store gives a copy
}
function dur(s){
  if(s<3600)return Math.floor(s/60)+' min';
  if(s<86400)return Math.floor(s/3600)+' h';
  return Math.floor(s/86400)+' d '+Math.floor(s%86400/3600)+' h';
}
/* A menu that changes what someone may do (hub 1.231.0). ask(to, was) gives the question, or nothing when none is needed; save(to) sends it and
   may give back what to do after (draw the list again), which can fail without the menu going back. The
   menu goes back to what it was when the answer is no or the hub refuses, so it never shows a role the hub does not hold. */
function choiceAsk(select,{ask,save}){
  let was=select.value;
  select.onchange=run(async()=>{
    const to=select.value;if(to===was)return;
    const q=ask&&ask(to,was);
    if(q&&!await askYesNo(q)){select.value=was;return}
    select.disabled=true;let after;
    try{after=await save(to);was=to}catch(e){select.value=was;throw e}finally{select.disabled=false}
    if(typeof after==='function')await after();
  });
  return select;
}
/* 1.258.1: a button that is off while it works loses the focus. A pop-up it opens meanwhile reads here who opened it (static/js/access-keys.js), and
   the button takes the focus back when it is done, unless the focus went on to something else. */
let busyPressed=null;
async function withBusy(btn,fn){
  const was=btn.disabled,at=()=>typeof document==='object'?document.activeElement:null,had=at()===btn;
  if(had)busyPressed=btn;
  btn.disabled=true;btn.setAttribute('aria-busy','true');
  try{await fn()}finally{
    btn.disabled=was;btn.removeAttribute('aria-busy');if(busyPressed===btn)busyPressed=null;
    if(had&&btn.isConnected!==false&&!btn.disabled&&(!at()||at()===document.body))btn.focus({preventScroll:true});
  }
}
function busyHandler(btn,fn){return run(()=>withBusy(btn,fn))}
// Figures count up from their previous value (or 0) the first time they are shown or when they change.
const shownStats=new Map();
function countUp(node,key,value){
  const whole=Number.isInteger(value),text=whole?value.toLocaleString():String(value);   // 1.307.0: 14,270, as everywhere else
  if(whole&&value>999){shownStats.set(key,text);node.textContent=text;return}   // no counting up through the separators
  const m=/^(\d+(?:\.\d+)?)(.*)$/s.exec(text),prev=shownStats.get(key);
  shownStats.set(key,text);
  node.textContent=text;
  if(!m||prev===text||!motionOK())return;
  const to=parseFloat(m[1]),dec=(m[1].split('.')[1]||'').length,pm=prev&&/^(\d+(?:\.\d+)?)/.exec(prev);
  const from=pm&&prev.slice(pm[1].length)===m[2]?parseFloat(pm[1]):0;
  if(from===to)return;
  const t0=performance.now(),D=700;let done=false;
  const finish=()=>{done=true;node.textContent=text};
  const step=now=>{
    if(done)return;
    const p=Math.max(0,Math.min(1,(now-t0)/D)),e=1-Math.pow(1-p,3);
    if(p>=1)return finish();
    node.textContent=(from+(to-from)*e).toFixed(dec)+m[2];
    requestAnimationFrame(step);
  };
  node.textContent=from.toFixed(dec)+m[2];
  requestAnimationFrame(step);
  setTimeout(finish,D+150); // the final value never depends on frames being rendered (background tabs, headless)
}
function stat(label,value,cls,opts={}){
  const box=el('div',undefined,'stat'+(cls?' '+cls:''));
  const strong=el('strong');
  if(opts.count===false)strong.textContent=Number.isInteger(value)?value.toLocaleString():String(value);else countUp(strong,(opts.scope||'')+label,value);
  box.append(strong,el('small',label,'muted'));
  if(opts.sub)box.append(el('span',opts.sub,'stat-sub'));
  return box;
}
/* ---- A list the hub sends the newest part of (hub 1.231.0): it says when it stops, with Show more while the hub has more to give. The page asks
   for one row more than it shows (listWant), so it knows. key: the list; start: rows shown at first; cap: the most the hub sends. The
   choice is kept while the page is open. ---- */
const listShown=new Map();
function listN(key,start){return listShown.get(key)||start}
function listWant(key,start,cap){return Math.min(listN(key,start)+1,cap)}
// Under the list (box) and its Show all button. got: how many rows came; load: asks and draws again; foldKey: the list's key in fold().
function listEnd(box,{key,start,cap,got,noun,foldKey,load}){
  if(box._listEnd){box._listEnd.remove();box._listEnd=null}
  const n=listN(key,start);
  const paint=()=>{if(box._foldPaint)box._foldPaint()};   // 1.258.1: a folded list has one button, and does not call its newest rows all
  if(got<=n&&!(n>=cap&&got>=cap)){paint();return}
  const line=el('div',undefined,'actions start list-end');
  if(n<cap){
    const b=el('button','Show more','sm');b.type='button';b.setAttribute('aria-label','Show more '+noun);
    b.onclick=busyHandler(b,async()=>{
      listShown.set(key,Math.min(n+Math.max(start,50),cap));if(foldKey)foldOpen.add(foldKey);
      try{await load()}catch(e){listShown.set(key,n);throw e}
      const next=box._listEnd&&box._listEnd.querySelector('button');if(next)next.focus({preventScroll:true});
    });
    line.append(b,el('span',`Newest ${n} ${noun} shown.`,'muted small-note'));
  }else line.append(el('span',`Newest ${cap} ${noun} shown. Older ones are not listed here.`,'muted small-note'));
  (box._foldBtn||box).after(line);box._listEnd=line;paint();
}
/* ---- Long lists: show the first few rows and a button for the rest. The choice is kept per list while the page is open.
   rows: the rows to fold (default: the box's children); pin(row): rows always shown (a failed task, the open revision);
   total: how many things the rows hold, when one row stands for several. ---- */
const foldOpen=new Set();
function fold(box,{keep=2,rows,noun='items',key,pin,total}={}){
  if(!box)return;
  if(box._foldBtn){box._foldBtn.remove();box._foldBtn=null}
  box._foldPaint=null;if(box._listEnd)box._listEnd.hidden=false;
  const list=rows||[...box.children];
  const extra=list.filter((r,i)=>i>=keep&&!(pin&&pin(r)));
  if(extra.length<2){for(const r of extra)r.hidden=false;return}   // one more row is shorter than a button
  const k=key||box.id;
  const btn=el('button',undefined,'fold-toggle ghost sm');btn.type='button';
  const paint=()=>{
    const open=foldOpen.has(k);
    for(const r of extra)r.hidden=!open;
    btn.textContent=open?'Show fewer':`Show ${box._listEnd?'the newest':'all'} ${total||list.length} ${noun}`;
    if(box._listEnd)box._listEnd.hidden=!open;
    btn.setAttribute('aria-expanded',String(open));
  };
  btn.onclick=()=>{if(foldOpen.has(k))foldOpen.delete(k);else foldOpen.add(k);paint()};
  paint();
  box.after(btn);
  box._foldBtn=btn;box._foldPaint=paint;
}
/* One save made in parts, in words: "4 parts, revisions 1500 to 1504". over: no more parts are to come. */
function partsWords(parts,of,over){
  const at=parts.map(x=>x.revision),n=parts.length;
  return (n>=of?`${of} parts`:`${n} of ${of} parts${over?'':' so far'}`)+`, revisions ${Math.min(...at)} to ${Math.max(...at)}`;
}
/* ---- A panel that could not be read (hub 1.231.0, Q-07). It used to stay away with no word. Now it says "Couldn't load …" with a Retry,
   and what it already shows stays. No word where there is nothing to do about it: an older hub that has no such thing, a role that may not
   read it, and while offline or signed out, when a banner says so. ---- */
const PANEL_NONE=/^unknown operation|^not allowed|^not available|^only (an?|the) /i;
function panelAway(err){return !!(err&&err.signedOut)||(typeof reauth==='object'&&reauth.out)||(typeof ofb==='object'&&ofb.down)}
function panelQuiet(err){return !err||err.name==='AbortError'||PANEL_NONE.test(err.message||'')||panelAway(err)}
/* box: the panel; err: what went wrong, or nothing once it was read; name: what it holds ("the routines"); retry: reads it again. A panel
   that is still hidden because it was never read shows its heading and the note alone (.panel-unread in style.css). */
function panelNote(box,err,name,retry){
  if(!box)return false;
  let n=box._panelNote;
  if(panelQuiet(err)){
    if(n){n.remove();box._panelNote=null}
    if(box.classList.contains('panel-unread')){box.classList.remove('panel-unread');if(err)box.hidden=true}
    return false;
  }
  if(box.hidden){box.classList.add('panel-unread');box.hidden=false}
  if(!n||n.parentNode!==box){
    n=box._panelNote=el('p',undefined,'panel-note');n.setAttribute('role','status');
    const again=el('button','Retry','sm');again.type='button';
    n.append(el('span'),again);
    const first=box.children[0];
    if(first&&(/^(H\d|SUMMARY)$/.test(first.tagName||'')||first.classList.contains('panel-heading')))first.after(n);else box.prepend(n);
  }
  const text=`Couldn't load ${name}: ${String(err.message||'no answer').replace(/\.$/,'')}. `,said=n.children[0],b=n.children[1];
  if(said.textContent!==text)said.textContent=text;   // the same trouble again is not read out again
  b.onclick=run(async()=>{b.disabled=true;try{await retry()}finally{b.disabled=false}});
  return true;
}
