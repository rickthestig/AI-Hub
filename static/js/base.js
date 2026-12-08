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
function dismissToast(t){
  if(!t||t.classList.contains('leaving'))return;
  t.classList.add('leaving');clearTimeout(t._timer);
  const a=anim(t,[{opacity:1,transform:'none'},{opacity:0,transform:'translateX(16px) scale(.98)'}],{duration:180,easing:'ease-in',fill:'forwards'});
  if(a){a.onfinish=()=>t.remove();setTimeout(()=>t.remove(),400)}else t.remove();
}
function scheduleToast(t){clearTimeout(t._timer);t._timer=setTimeout(()=>dismissToast(t),TOAST_MS)}
const notice=(text,error=false)=>{
  const box=$('notice');
  // One slot for informational messages (progress updates replace each other); errors stack and stay.
  let t=error?null:box.querySelector('.toast:not(.error):not(.leaving)');
  if(t){
    t.querySelector('.toast-text').textContent=text;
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
    box.append(t);
    anim(t,[{opacity:0,transform:'translateY(12px) scale(.96)'},{opacity:1,transform:'none'}],{duration:320,easing:SPRING});
  }
  if(!error)scheduleToast(t);
  const live=box.querySelectorAll('.toast:not(.leaving)');
  if(live.length>4)dismissToast(live[0]);
};
const API_BAD=Symbol('bad-json');
async function api(op,args={}){const r=await fetch('api/rpc',{method:'POST',headers:{'Content-Type':'application/json','X-AI-Request':'1'},body:JSON.stringify({op,args})});const data=await r.json().catch(()=>API_BAD);const d=data===API_BAD?{}:(data||{});if(r.status===401&&d.error==='Authentication required'){location.assign('oauth/portal?next='+stepUpBack());throw Error('Signing in again...')}if(r.status===403&&d.stepup){stepUp(d.url);throw Error('Confirm it is you (sign in again), then try that again.')}if(!r.ok)throw Error(d.error||`Request failed (${r.status})`);if(data===API_BAD)throw Error('The hub sent an unreadable response.');if(data&&Array.isArray(data.secrets)&&data.secrets.length&&typeof secretChecksNotice==='function')secretChecksNotice(data);return data}
let portalWhoPromise=null,portalWhoData=null;
function portalWho(fresh){
  if(fresh||!portalWhoPromise)portalWhoPromise=api('portal_whoami').then(w=>{portalWhoData=w;return w},()=>null);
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
function stepUp(url){   // url: a hub admin's team sign-in step-up (hub 1.45.0), which takes the same next
  if(!confirm('This change needs you to sign in again first. Sign in now? You come straight back to this page, then make the change again.'))return;
  let target='';
  if(typeof url==='string'&&url){try{const p=new URL(url,location.href);if(p.origin===location.origin&&(p.protocol==='http:'||p.protocol==='https:'))target=p.pathname+p.search}catch(e){}}
  location.assign(target?target+(target.includes('?')?'&':'?')+'next='+stepUpBack():'oauth/portal?stepup=1&next='+stepUpBack());
}
function run(fn){return async e=>{if(e)e.preventDefault();try{await fn(e)}catch(err){notice(err.message,true)}}}
/* ---- Dialogs: animated open/close, Esc animates, light dismiss for read-only dialogs ---- */
function openDialog(d){
  if(d.open)return;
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
  if(d.classList.contains('wide'))d.addEventListener('click',e=>{
    if(e.target!==d)return;
    const r=d.getBoundingClientRect();
    if(e.clientX<r.left||e.clientX>r.right||e.clientY<r.top||e.clientY>r.bottom)shut(d);
  });
}
