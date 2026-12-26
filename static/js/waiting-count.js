/* How many things wait for you, in the browser tab (hub 1.222.0; Q-12 and feature idea 3 in docs/audits/qol-2026-12-21/usability.md).
   Loaded after offline-banner.js and before app.js. Every top-level name starts with waiting or WAITING.
   - The tab's title reads "(2) Board · My hub" when two things wait (static/js/polish.js polishTitleCount); none shows no count. The tab's
     icon gets a small dot as well, drawn over whichever icon the hub uses (its own, or the owner's), and the plain icon comes back at
     none. If the icon cannot be drawn on, it is left alone.
   - What counts is what Home's "Needs you" and Approvals already show: the approvals inbox (deploys held, removals, changes, clashes and
     the rest that wait for a yes: approvals_inbox count) and the board's tasks in Needs you (board_list, counted the way Home counts them).
   - No new read: the numbers are taken from the answers the page already gets (Home every 15 seconds, the Approvals panel, the Board, and
     after every decision). Only when those have gone quiet, on another page or in a tab you are not looking at, the same two reads are
     asked again, once a minute at most (every two minutes in a hidden tab), and only the ones this person may make. Nothing is asked while
     the hub cannot be reached. */
const WAITING_FRESH_MS=60000,WAITING_HIDDEN_MS=120000,WAITING_TICK_MS=30000;
const WAITING_READS=[['approvals','approvals_inbox',{}],['board','board_list',{done:0}],...(typeof pplDue==='function'?[['people','people_tasks_list',{done:0}]]:[]),...(typeof leadGo==='function'?[['leads','leads_waiting',{}]]:[])];   // people: hub 1.259.0, your own tasks that are due
const waitingState={approvals:null,board:null,people:null,leads:null,at:{approvals:0,board:0,people:0,leads:0},busy:false,shown:-1,icons:null};
/* The board's tasks that need you, counted the way Home's strip counts them (home.js groupHome). */
function waitingBoard(b){
  if(!b||typeof b.columns!=='object'||!b.columns)return null;
  if(typeof groupHome==='function'){try{const n=groupHome(b).attention.total;if(Number.isFinite(n))return n}catch(e){}}
  const rows=[...Object.values(b.columns).flat(),...((b.repeating&&b.repeating.open)||[]),...(b.items||[])];
  return rows.filter(t=>t&&t.status==='needs_you').length;
}
function waitingTotal(){return (waitingState.approvals||0)+(waitingState.board||0)+(waitingState.people||0)+(waitingState.leads||0)}
/* An answer the page got: keep its number. Returns true when it was one of the two reads. */
function waitingHeard(op,args,r){
  let key='',n=null;
  if(op==='approvals_inbox'&&r){key='approvals';n=Number.isFinite(r.count)?r.count:Array.isArray(r.waiting)?r.waiting.length:null}
  else if(op==='board_list'&&r&&!(args&&args.project_id)){key='board';n=waitingBoard(r);if(n!==null&&(typeof portalMay!=='function'||portalMay('approvals_inbox')))n-=(r.items||[]).filter(t=>t&&t.plan).length}   // 1.264.0: a plan to look at counts once, in Approvals
    // one project's board is not the whole count
  else if(op==='people_tasks_list'&&r&&typeof pplDue==='function'&&!(args&&args.project_id)){key='people';n=pplDue(r.tasks).length}
  else if(op==='leads_waiting'&&r){key='leads';n=(r.rows||[]).reduce((n,x)=>n+x.asks+x.starts+(x.paused?1:0),0)}   // 1.320.0: what project leads ask you
  if(!key||n===null)return false;
  waitingState[key]=Math.max(0,n);waitingState.at[key]=Date.now();
  if(key==='approvals'){waitingReview(waitingState.approvals);if(Array.isArray(r.waiting)&&typeof approvalsHeard==='function')approvalsHeard(r)}   // 1.307.0
  waitingPaint();
  return true;
}
/* 1.307.0: the number beside Review in the menu: what its page lists. */
function waitingReview(n){
  const tab=document.getElementById('review-tab');if(!tab)return;
  let b=[...tab.children].find(x=>x.classList.contains('nav-count'));
  if(!n){if(b)b.remove();return}
  if(!b){b=document.createElement('span');b.className='nav-count is-waiting';tab.append(b)}
  const seen=document.createElement('span'),said=document.createElement('span');
  seen.textContent=String(n);seen.setAttribute('aria-hidden','true');said.className='sr-only';said.textContent=', '+n+(n===1?' waits':' wait')+' for your yes';
  b.replaceChildren(seen,said);
}
function waitingPaint(){
  const n=waitingTotal();
  if(n===waitingState.shown)return n;
  waitingState.shown=n;
  if(typeof polishTitleCount==='function')polishTitleCount(n);
  try{waitingIcon(n)}catch(e){}
  return n;
}
/* A dot on the tab's icon. The icon is drawn from the page's own 32 pixel icon (the owner's when they set one), so it needs no second
   picture; any failure leaves the icons as they are. */
function waitingIcon(n){
  const links=[...document.querySelectorAll('link[rel~=icon]')];
  if(!links.length)return false;
  if(!n){
    if(!waitingState.icons)return false;
    for(const [l,href,type] of waitingState.icons){l.href=href;if(type)l.type=type;else l.removeAttribute('type')}
    waitingState.icons=null;return true;
  }
  if(waitingState.icons)return true;   // the dot is already there; the number is in the title
  const png=links.find(l=>/png/.test(l.type||l.getAttribute('href')||''))||links[0],colour=getComputedStyle(document.documentElement).getPropertyValue('--danger').trim();
  if(!colour||typeof Image!=='function')return false;
  const img=new Image();
  img.onload=()=>{
    try{
      if(!waitingTotal()||waitingState.icons)return;
      const c=document.createElement('canvas');c.width=c.height=32;
      const g=c.getContext('2d');
      g.drawImage(img,0,0,32,32);
      g.beginPath();g.arc(23,9,8,0,2*Math.PI);g.fillStyle=getComputedStyle(document.documentElement).getPropertyValue('--bg').trim()||colour;g.fill();   // a ring in the page's colour sets it off
      g.beginPath();g.arc(23,9,6,0,2*Math.PI);g.fillStyle=colour;g.fill();
      const url=c.toDataURL('image/png');
      waitingState.icons=links.map(l=>[l,l.getAttribute('href'),l.getAttribute('type')]);
      for(const l of links){l.type='image/png';l.href=url}
    }catch(e){waitingState.icons=null}
  };
  img.src=png.getAttribute('href');
  return true;
}
/* Ask again only what has gone quiet. */
async function waitingTick(){
  if(waitingState.busy)return 0;
  if(typeof ofb==='object'&&ofb&&ofb.down)return 0;
  if(typeof navigator==='object'&&navigator.onLine===false)return 0;
  waitingState.busy=true;
  let asked=0;
  try{
    const who=typeof portalWho==='function'?await portalWho():null;
    if(!who)return 0;
    const now=Date.now(),fresh=document.hidden?WAITING_HIDDEN_MS:WAITING_FRESH_MS;
    for(const [key,op,args] of WAITING_READS){
      if(now-waitingState.at[key]<fresh||!portalMay(op,who))continue;
      waitingState.at[key]=now;asked++;   // asked now, answered or not: no faster than this
      try{await api(op,args,typeof portalDeadline==='function'?portalDeadline():undefined)}catch(e){/* the next round asks again */}
    }
  }finally{waitingState.busy=false}
  return asked;
}
function waitingStart(){
  const f=typeof api==='function'?api:null;
  if(f&&!f.waitingWrapped){
    const wrapped=async function(op,args,signal){
      const r=await f(op,args,signal);
      try{waitingHeard(op,args,r)}catch(e){}
      return r;
    };
    wrapped.waitingWrapped=true;
    window.api=wrapped;
  }
  setInterval(waitingTick,WAITING_TICK_MS);
  setTimeout(waitingTick,4000);   // after the first page has made its own reads
  document.addEventListener('visibilitychange',()=>{if(!document.hidden)waitingTick()});
}
if(typeof document!=='undefined'&&typeof window!=='undefined'&&!window.waitingNoStart)waitingStart();
