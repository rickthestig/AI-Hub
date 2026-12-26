/* Portal base: shared state, motion and DOM helpers, toasts, api(), dialogs.
   The portal is several classic scripts sharing one global scope, loaded in order by index.html; static/app.js runs last and starts it. */
const $=id=>document.getElementById(id);
let projects=[],current=null,deviceBundle=null;
/* ---- Motion and DOM helpers ---- */
const reduceMotion=matchMedia('(prefers-reduced-motion: reduce)');
const motionOK=()=>!reduceMotion.matches;
const EASE='cubic-bezier(.22,1,.36,1)';          // ease-out-quint: fast start, soft landing
const SPRING='cubic-bezier(.34,1.45,.64,1)';     // slight overshoot, a CSS stand-in for a stiff spring
function anim(node,frames,opts={}){
  if(!node||!motionOK()||!node.animate)return null;
  try{return node.animate(frames,{duration:220,easing:EASE,...opts})}catch(e){return null}
}
function el(tag,text,cls){const n=document.createElement(tag);if(text!==undefined)n.textContent=text;if(cls)n.className=cls;return n}
function icon(name,cls){
  const src=$('icons').content.querySelector(`[data-i="${name}"]`);
  const n=src?src.cloneNode(true):el('span');
  n.removeAttribute('data-i');
  if(cls)n.classList.add(...cls.split(' '));
  return n;
}
function skel(cls){const n=el('span',undefined,'skel'+(cls?' '+cls:''));n.setAttribute('aria-hidden','true');return n}
function skelRows(n,cls='skel-row'){const out=[];for(let i=0;i<n;i++){const r=el('div',undefined,cls);r.append(skel('w30'),skel('w70'),skel('w45 thin'));out.push(r)}return out}
function skelStats(n){const out=[];for(let i=0;i<n;i++){const s=el('div',undefined,'stat');s.append(skel('w45 tall'),skel('w70 thin'));out.push(s)}return out}
function emptyState(ill,title,text,compact){
  const n=el('div',undefined,'empty'+(compact?' compact':''));
  n.append(icon(ill));
  const t=el('div');t.append(el(compact?'strong':'h3',title));if(text)t.append(el('p',text,'muted'));
  n.append(t);
  return n;
}
/* ---- Toast notices (the #notice element is the toast region) ---- */
const TOAST_MS=5200;
/* How long a message stays (hub 1.210.1): the base time for a short one, longer for a long one, so there is time to read it. */
function toastMs(t){const n=((t&&t.querySelector&&t.querySelector('.toast-text')||{}).textContent||'').length;return Math.min(15000,Math.max(TOAST_MS,2400+n*55))}
/* A modal pop-up makes the rest of the page inert and draws over it, so a message raised while one is open went unseen and unread
   (hub 1.210.1). Show the toasts inside the pop-up that is in use, and put them back in the page when it closes. */
/* The box itself is kept here (hub 1.306.2): a pop-up that clears what is in it, as Add widgets does when it closes, took the box out of the page with
   it, and every message after that failed as "Cannot read properties of null". What a pop-up clears away now goes back to the page. */
let noticeKept=null;
function noticeBox(){const box=$('notice');if(box)noticeKept=box;else if(noticeKept)toastHost(noticeKept);return box||noticeKept}
function toastHost(box){
  try{
    let host=null;
    if(document.querySelectorAll){
      const open=[...document.querySelectorAll('dialog[open]')].filter(d=>{try{return d.matches(':modal')||d.classList.contains('bs-left')}catch(e){return false}});
      host=open.find(d=>d.contains(document.activeElement))||open[open.length-1]||null;
    }
    if(!box._home&&box.parentNode)box._home={parent:box.parentNode,next:box.nextSibling};
    if(host){
      if(box.parentNode!==host){
        host.append(box);
        const back=()=>{if(box.parentNode===host||!box.parentNode)toastHost(box)};
        host.addEventListener('close',back,{once:true});
        if(typeof MutationObserver==='function'){
          const watch=new MutationObserver(()=>{if(box.parentNode===host)return;watch.disconnect();if(!box.parentNode)back()});
          watch.observe(host,{childList:true});
        }
      }
    }else if(box._home&&box.parentNode!==box._home.parent){
      const h=box._home;
      if(h.next&&h.next.parentNode===h.parent)h.parent.insertBefore(box,h.next);else h.parent.append(box);
    }
  }catch(e){}
}
/* A pop-up that scrolls as a whole keeps its messages at its foot (hub 1.307.0): where it stood at its end, with the buttons on show, it is scrolled on by the
   height of the new message, so that the buttons stay clear of it. */
function toastClear(box){
  const d=box&&box.parentNode;if(!d||String(d.tagName||'').toUpperCase()!=='DIALOG'||!(d.scrollHeight>d.clientHeight))return;
  if(d.scrollHeight-d.clientHeight-d.scrollTop<=box.offsetHeight+24)d.scrollTop=d.scrollHeight;
}
function dismissToast(t){
  if(!t||t.classList.contains('leaving'))return;
  t.classList.add('leaving');clearTimeout(t._timer);
  const a=anim(t,[{opacity:1,transform:'none'},{opacity:0,transform:'translateX(16px) scale(.98)'}],{duration:180,easing:'ease-in',fill:'forwards'});
  if(a){a.onfinish=()=>t.remove();setTimeout(()=>t.remove(),400)}else t.remove();
}
function scheduleToast(t){clearTimeout(t._timer);t._timer=setTimeout(()=>dismissToast(t),toastMs(t))}
/* A fault in the hub's own scripts says nothing to the person who meets it (hub 1.306.2): they read what to do, and the browser's console keeps the words. */
const SCRIPT_FAULT=/^(Cannot (read|set) propert|Cannot access '|(null|undefined) is not an? |undefined is not |can't access property |Failed to execute '|Maximum call stack|Assignment to constant)|^\S+ is not (defined|iterable|a function|a constructor)( or its return value is not iterable)?$/;
function plainError(text){
  if(!SCRIPT_FAULT.test(String(text)))return text;
  if(typeof console!=='undefined')console.error('[AI Hub]',text);
  return 'Something went wrong on this page. Reload it, then look whether your last change is there before you try again.';
}
/* Scripts that want to hear every message as it is shown (hub 1.211.0: the recent-messages list) add a function here: fn(text,error). */
const noticeListeners=[];
/* notice(text) shows a message, notice(text,true) an error. A third argument (hub 1.211.0) adds one button to the message, for "Deleted. Undo":
   {action:{label,run}, ms}. Such a message gets a toast of its own (it never replaces, and is never replaced by, the shared progress message),
   stays ms milliseconds (10 seconds unless given; hovering or focusing it holds it), and calls opts.onGone(pressed) once when it leaves:
   pressed is true when the button was used. Returns the toast element. */
const notice=(text,error=false,opts)=>{
  if(error&&typeof reauthQuiet==='function'&&reauthQuiet(text))return null;   // 1.231.0: a timer's "sign in" while the signed-out banner says it
  if(error)text=plainError(text);
  const box=noticeBox();
  toastHost(box);
  for(const fn of noticeListeners){try{fn(text,!!error)}catch(e){}}
  if(opts&&opts.action){
    const t=el('div',undefined,'toast has-action');
    t.setAttribute('role','status');
    const ms=Math.max(3000,+opts.ms||10000);
    let gone=false;
    const leave=pressed=>{if(gone)return;gone=true;clearTimeout(t._timer);dismissToast(t);if(typeof opts.onGone==='function'){try{opts.onGone(!!pressed)}catch(e){}}};
    const arm=()=>{clearTimeout(t._timer);t._timer=setTimeout(()=>leave(false),ms)};
    const act=el('button',opts.action.label,'toast-action');act.type='button';
    act.onclick=async()=>{if(gone)return;leave(true);try{await opts.action.run()}catch(e){notice(e.message,true)}};
    const x=el('button',undefined,'toast-close');x.type='button';x.setAttribute('aria-label','Dismiss notification');x.append(icon('x'));
    x.onclick=()=>leave(false);
    t.append(icon('check','toast-ico'),el('span',text,'toast-text'),act,x);
    t.onmouseenter=()=>clearTimeout(t._timer);t.onmouseleave=arm;
    t.addEventListener('focusin',()=>clearTimeout(t._timer));t.addEventListener('focusout',arm);
    t._leave=leave;
    box.append(t);toastClear(box);
    anim(t,[{opacity:0,transform:'translateY(12px) scale(.96)'},{opacity:1,transform:'none'}],{duration:320,easing:SPRING});
    arm();
    const liveNow=box.querySelectorAll('.toast:not(.leaving)');
    if(liveNow.length>4){const first=[...liveNow].find(n=>!n.classList.contains('has-action'));if(first)dismissToast(first)}
    return t;
  }
  // One slot for informational messages (progress updates replace each other); errors stack and stay, except the same error again
  // (a button pressed twice, a refresh that keeps failing), which brings the one already shown forward instead of adding another (1.194.1).
  let t=error?[...box.querySelectorAll('.toast.error')].find(x=>!x.classList.contains('leaving')&&x.querySelector('.toast-text')?.textContent===text)
    :box.querySelector('.toast:not(.error):not(.leaving):not(.has-action)');
  if(t){
    t.querySelector('.toast-text').textContent=text;
    if(error)box.append(t);   // the newest stays nearest the corner
    anim(t,[{transform:'scale(1.02)'},{transform:'none'}],{duration:260,easing:SPRING});
  }else{
    t=el('div',undefined,'toast'+(error?' error':''));
    t.setAttribute('role',error?'alert':'status');
    const x=el('button',undefined,'toast-close');x.type='button';x.setAttribute('aria-label','Dismiss notification');x.append(icon('x'));
    x.onclick=()=>dismissToast(t);
    t.append(icon(error?'alert':'check','toast-ico'),el('span',text,'toast-text'),x);
    if(!error){
      t.onmouseenter=()=>clearTimeout(t._timer);t.onmouseleave=()=>scheduleToast(t);
      t.addEventListener('focusin',()=>clearTimeout(t._timer));t.addEventListener('focusout',()=>scheduleToast(t));
    }
    box.append(t);toastClear(box);
    anim(t,[{opacity:0,transform:'translateY(12px) scale(.96)'},{opacity:1,transform:'none'}],{duration:320,easing:SPRING});
  }
  if(!error)scheduleToast(t);
  const live=box.querySelectorAll('.toast:not(.leaving)');
  if(live.length>4){const first=[...live].find(n=>!n.classList.contains('has-action'))||live[0];if(first._leave)first._leave(false);else dismissToast(first)}
  return t;
};
const API_BAD=Symbol('bad-json');
/* A request that never reached the hub (hub 1.210.1): say so in plain words instead of the browser's own "Failed to fetch". It stays a
   TypeError with the browser's error as its cause, so code that tells a lost answer from a refusal still can; a cancelled or timed-out
   request is passed on unchanged. Both messages keep the word "connection": projects.js (projectLost) and pending-outcomes.js (poLost) read
   a lost answer from the message. */
function apiUnreachable(e){
  if(!e||e.name==='AbortError'||e.name==='TimeoutError'||!(e instanceof TypeError))return e;
  const off=typeof navigator!=='undefined'&&navigator.onLine===false;
  const n=new TypeError(off?'You are offline. Check your connection, then try again.':'Could not reach the hub. Check your connection, then try again.');
  n.cause=e;n.unreachable=true;return n;
}
/* Reads that timers make over and over (hub 1.231.0, N7): each gives up after 20 seconds, so a connection that died while the laptop slept
   cannot hold a panel still until the page is loaded again. Reads only, by name: a change is never cut off, it may have been made. */
const API_READ_MS=20000,API_TIMED=new Set(['board_list','board_stamp','board_task_get','board_completed','board_agents','board_settings','board_lessons','agent_results_list',
  'agent_status_list','task_inbox_list','routing_get','routines_list','prompt_handoffs_list','computers_list','approvals_inbox','offsite_get','backup_full_get','agent_asks_list','people_tasks_list','lead_get','leads_waiting']);
function apiLate(){const e=Error('The hub has not answered for 20 seconds.');e.name='TimeoutError';return e}
async function api(op,args={},signal){
  if(typeof reauthHeld==='function'&&reauthHeld(op))throw reauthError(true);   // 1.231.0: signed out, and nobody pressed anything (static/js/reauth.js)
  const timed=!signal&&API_TIMED.has(op),gaveUp=e=>timed&&(!!(signal&&signal.aborted)||!!e&&(e.name==='TimeoutError'||e.name==='AbortError'));
  if(timed)signal=portalDeadline(API_READ_MS);
  let r;
  try{r=await fetch('api/rpc',{method:'POST',signal,headers:{'Content-Type':'application/json','X-AI-Request':'1'},body:JSON.stringify({op,args})})}
  catch(e){throw gaveUp(e)?apiLate():apiUnreachable(e)}
  const data=await r.json().catch(e=>{if(gaveUp(e))throw apiLate();return API_BAD}),d=data===API_BAD?{}:(data||{});
  if(r.status===401&&d.error==='Authentication required'){
    const to='oauth/portal?next='+stepUpBack();
    if(typeof sessionEnded==='function'){sessionEnded(to);throw reauthError()}
    stepUp('',to);throw Error('Sign in to continue, then retry.');
  }
  if((r.ok||d.stepup)&&typeof reauthOk==='function')reauthOk();
  if(r.status===403&&d.stepup){stepUp(d.url);throw Error('Confirm it is you (sign in again), then try that again.')}
  if(!r.ok)throw Error(d.error||`Request failed (${r.status})`);
  if(data===API_BAD)throw Error('The hub sent an unreadable response.');
  if(data&&data.revision&&typeof nrHeard==='function')nrHeard(op,args,data);   // 1.312.6: what this page saved itself (static/js/newer-revision.js)
  if(data&&Array.isArray(data.secrets)&&data.secrets.length&&typeof secretChecksNotice==='function')secretChecksNotice(data);
  return data;
}
let portalWhoPromise=null,portalWhoData=null;
function portalDeadline(ms=15000){
  if(typeof AbortSignal!=='undefined'&&AbortSignal.timeout)return AbortSignal.timeout(ms);
  const controller=new AbortController();
  setTimeout(()=>controller.abort(),ms);
  return controller.signal;
}
function portalWho(fresh){
  if(fresh||!portalWhoPromise){
    const check=api('portal_whoami',{},portalDeadline()).then(w=>{
      if(portalWhoPromise===check)portalWhoData=w;
      return w;
    },()=>{
      if(portalWhoPromise===check){portalWhoPromise=null;portalWhoData=null}
      return null;
    });
    portalWhoPromise=check;
  }
  return portalWhoPromise;
}
function portalMay(op,w=portalWhoData){
  if(!w||w.hub_account)return true;
  if(Array.isArray(w.hub_account_only)&&w.hub_account_only.includes(op))return false;
  if(w.role==='owner'||w.ops==null)return true;
  return Array.isArray(w.ops)&&w.ops.includes(op);
}
/* Changes that admit a new client or change how you sign in need a sign-in from the last few minutes (step-up). Offer it in this tab:
   the sign-in page comes straight back here, to the same view and tab (the whole address, with the # that static/js/route.js keeps, is the
   sign-in's next; hub 1.53.0), and the change is then made again by hand. */
function stepUpBack(){return encodeURIComponent(location.pathname+location.hash)}
/* run(fn): a handler that shows what goes wrong. Hub 1.231.0 (Q-15): a second press of the same button while the first still runs does nothing,
   so nothing is made or sent twice. The place you are in counts: a way in (a tab, a project's card) pressed again after you went somewhere else
   is a new press, and after a minute without an answer the button works again. again=true lets every press through (a board card: the last
   one pressed wins). */
const RUN_BUSY_MS=60000,runBusy=new WeakMap();   // button -> {place, at}
function runButton(e){
  const b=e&&(e.submitter||e.currentTarget);
  return b&&/^(BUTTON|FORM)$/i.test(b.tagName||'')?b:null;
}
/* 1.258.1: an error that a press raised stays until it is read, but not once it is no longer true: it leaves when the same button succeeds (btn),
   or when you go to another page (nothing given, views.js). 1.312.6: what a form said ("Fill in goal first.") leaves with the form: when its pop-up closes, or at the next press
   that works once the form is gone. Other errors stay as they were. */
function noticeSettled(btn){
  const box=noticeBox();if(!box||!box.querySelectorAll)return;
  for(const t of box.querySelectorAll('.toast.error'))if(t._from&&(!btn||t._from===btn)||t._form&&t._form.isConnected===false)dismissToast(t);
}
// 1.312.7: a plain Cancel, which does not go through run(), takes a form away too. {} is no button: only what a form that is gone had said leaves.
if(typeof document.addEventListener==='function')document.addEventListener('click',()=>setTimeout(()=>noticeSettled({}),0));
function runPlace(){return typeof currentView==='string'?currentView:''}
function run(fn,again){return async e=>{
  if(e)e.preventDefault();
  const from=runButton(e),b=again?null:from,was=b&&runBusy.get(b),mine={place:'',at:Date.now()};
  if(was&&was.place===runPlace()&&mine.at-was.at<RUN_BUSY_MS)return;
  try{
    const going=fn(e);
    if(b&&going&&typeof going.then==='function'){mine.place=runPlace();runBusy.set(b,mine)}   // the place after the press: a tab has moved by now
    await going;
    if(from)noticeSettled(from);
  }catch(err){
    const t=notice(err.message,true),form=from&&from.closest&&from.closest('form'),d=form&&form.closest('dialog');if(t){t._from=from||true;if(form)t._form=form}
    if(t&&d&&d.open&&!d._closing)d.addEventListener('close',()=>dismissToast(t),{once:true});   // not one that is closing already: that was the form's own doing, and nobody has read this yet
  }
  finally{if(b&&runBusy.get(b)===mine)runBusy.delete(b)}
}}
/* ---- Dialogs: animated open/close, Esc animates, light dismiss for read-only dialogs ---- */
function openDialog(d){
  if(d.open)return;
  if(typeof bsLeftDock==='function'&&bsLeftDock(d))return;   // while something is held beside, it opens in the left half: static/js/beside.js
  d._closing=false;
  d.showModal();
  anim(d,[{opacity:0,transform:'translateY(14px) scale(.97)'},{opacity:1,transform:'none'}],{duration:300,easing:SPRING});
}
function shut(d){
  if(!d.open||d._closing)return;
  d._closing=true;
  const a=anim(d,[{opacity:1,transform:'none'},{opacity:0,transform:'translateY(8px) scale(.98)'}],{duration:150,easing:'ease-in'});
  const done=()=>{if(!d._closing)return;d._closing=false;if(d.open)d.close()};
  if(a){a.onfinish=done;setTimeout(done,300)}else done();
}
for(const d of document.querySelectorAll('dialog')){
  d.addEventListener('cancel',e=>{e.preventDefault();shut(d)});
  // 1.210.1: once something was typed in a pop-up, a stray click outside it no longer closes it and throws the text away
  d.addEventListener('input',()=>{d._typed=true});d.addEventListener('close',()=>{d._typed=false});
  if(d.classList.contains('wide'))d.addEventListener('click',e=>{
    if(e.target!==d||d._typed)return;
    const r=d.getBoundingClientRect();
    if(e.clientX<r.left||e.clientX>r.right||e.clientY<r.top||e.clientY>r.bottom)shut(d);
  });
}
