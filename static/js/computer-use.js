/* Always on, or comes and goes (hub 1.262.0; hubstore/computer_use.py, hubweb/true_ops.py, docs/other-computers.md). In Computers: a word under a computer's name when it is off,
   and the choice in the Details of each of its keys. On a person's own page: their own computers with the same choice. Nothing here is red: a laptop that sleeps
   is no fault. The hub's words are shown as text. */
'use strict';
(()=>{
const mine=!!$('me-computers-panel'),op=n=>(mine?'me_':'')+n,may=n=>mine||typeof portalMay!=='function'||portalMay(n),OFF=900;   // seconds without a word in which a computer counts as off
const USES=[['on','Always on','Tell me when it is silent.'],['sleeps','Comes and goes','A laptop, or one that is switched off at night. Tell me only when work has waited an hour for it.']];
let ids=0,seq=0;
const since=t=>{const m=Math.floor((Date.now()/1000-t)/60),n=m<120?[m,'minute']:m<2880?[Math.floor(m/60),'hour']:[Math.floor(m/1440),'day'];return n[0]+' '+n[1]+(n[0]===1?'':'s')};
const seen=pc=>Math.max(Number(pc.last_seen)||0,...(pc.clients||[]).map(c=>Number(c.last_seen)||0));
/* "off for 2 hours, comes and goes", or '' while it is on. */
function word(pc){
  const at=seen(pc);if(at&&Date.now()/1000-at<=OFF)return '';
  return (at?'off for '+since(at):'never seen')+(pc.uses==='sleeps'?', comes and goes':'');
}
/* The choice for one computer: {id, name, uses}. done(): what to do once it is kept. */
function field(pc,done){
  const box=el('div',undefined,'computer-use'),id='computer-use-'+(++ids),label=el('label','This computer is'),s=el('select',undefined,'sm'),hint=el('small','','muted');
  label.htmlFor=s.id=id;hint.id=id+'-hint';s.setAttribute('aria-describedby',hint.id);
  for(const [v,t] of USES){const o=el('option',t);o.value=v;s.append(o)}
  s.value=pc.uses==='sleeps'?'sleeps':'on';s.disabled=!may('computer_use_set');
  const say=()=>{hint.textContent=USES.find(u=>u[0]===s.value)[2]};let kept=s.value,busy=false;
  s.onchange=async()=>{
    say();if(busy)return;
    busy=true;
    while(s.value!==kept){   // the last choice counts, also when it was changed while the one before was on its way
      const want=s.value;
      try{await api(op('computer_use_set'),{id:pc.id,uses:want});kept=want}
      catch(e){notice(e&&e.message||'That did not work',true);s.value=kept;say();break}
      if(s.value===kept){pc.uses=kept;notice(`${pc.name}: ${kept==='sleeps'?'comes and goes':'always on'}.`);if(done)await done()}
    }
    busy=false;
  };
  say();box.append(label,s,hint);return box;
}
window.computerUse={field,word};
if(!mine)return;
async function load(){
  const place=++seq;let g;
  try{g=await api('me_computer_uses')}catch(e){return}   // an older hub, or signed out
  if(place!==seq)return;
  const box=$('me-computers'),p=$('me-computers-panel');if(box.contains(document.activeElement))return;   // somebody is choosing
  p.hidden=!g.computers.length;
  box.replaceChildren(...g.computers.map(x=>{const r=el('div',undefined,'wake-row');r.dataset.pc=x.pc;r.append(el('strong',x.name),el('small',x.state==='on'?'On':x.state.charAt(0).toUpperCase()+x.state.slice(1),'muted'),x.shared?el('small',"Somebody else's key is on it too: only an owner of the hub can say how it is used.",'muted'):field({id:x.pc,name:x.name,uses:x.uses},load));return r}));
}
load();setInterval(()=>{if(!document.hidden)load()},60000);
})();
