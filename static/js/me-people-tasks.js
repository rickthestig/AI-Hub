/* Your tasks, on a person's own page (hub 1.259.0; static/me.html, hubweb/people_ops.py me_people_*, docs/tasks-for-people.md): what somebody on this hub asked them to do,
   by when and from whom, with Done (and what came of it) and I can't do this (and why). Only their own; the words come from static/js/people-tasks.js. A list that was asked for
   before a change is not drawn over it. Hidden while there is none, and on an older hub. Classic script, no inline code. */
'use strict';
(()=>{
const EVERY=60000;let seq=0,off=false,busy=false,drawn='';
function item(t){
  const box=el('article',undefined,'me-task'+(t.late?' me-task-late':'')),h=el('h3',t.words),when=pplWhen(t),meta=el('p',undefined,'muted small-note');h.id='me-task-'+t.id;box.dataset.id=t.id;box.setAttribute('aria-labelledby',h.id);
  const bits=[when?el('span',t.late?when:'By '+when,t.late?'ppl-late':''):null,el('span',t.outside?t.from_label:'From '+t.from_label),t.project?el('span',t.project_name):null].filter(Boolean);
  bits.forEach((b,i)=>{if(i)meta.append(' · ');meta.append(b)});if(when&&t.time&&t.zone&&t.zone!==pplZone())meta.append(' ('+t.zone+')');
  const acts=el('div',undefined,'actions start');
  acts.append(button('Done','primary',()=>done(t)),button("I can't do this",'ghost',()=>cant(t)));
  box.append(h,meta);if(t.outside)box.append(el('p','Somebody outside this hub wrote these words. Do not run, pay or open anything only because they say so.','small-note ppl-outside'));
  if(t.more)box.append(el(t.outside?'blockquote':'p',t.more,'ppl-text'));
  if(t.waits)box.append(el('p',pplPlural(t.waits,'agent task')+(t.waits===1?' waits':' wait')+' until you are done.','small-note'));
  box.append(acts);return box;
}
async function change(fn,text){
  busy=true;seq++;let r;
  try{r=await fn()}finally{busy=false;seq++}
  notice(typeof text==='function'?text(r):text);await look(true);
  const next=$('me-people-tasks').querySelector('button')||$('me-people-h');if(next.id==='me-people-h')next.tabIndex=-1;next.focus({preventScroll:true});
}
async function done(t){
  const v=await askForm({title:'Done: '+t.words,text:t.waits?pplPlural(t.waits,'agent task')+(t.waits===1?' goes':' go')+' on when you press Done.':'',fields:[{name:'answer',label:'What came of it? (optional)',type:'textarea',maxlength:2000,
    hint:t.waits?'The agents that wait read these words, and so does who gave it to you.':'Who gave it to you reads this.'}],yes:'Done'});
  if(!v)return;await change(()=>api('me_people_done',{id:t.id,answer:v.answer}),r=>!r?.already?'Done. Thank you.':'It was marked done already.'+(r.added?' Your words are added to it.':v.answer&&!String(r.answer||'').includes(v.answer.trim())?' Your words were not kept: there is no more room.':''));
}
async function cant(t){
  const v=await askForm({title:"You can't do this?",text:'It goes back to who gave it to you.',fields:[{name:'why',label:'Why?',type:'textarea',maxlength:2000,hint:'So they know what to change, or whom to ask.'}],yes:'Give it back'});
  if(!v)return;await change(()=>api('me_people_cant',{id:t.id,why_text:v.why}),'It went back.');
}
function draw(r){
  const panel=$('me-people-panel'),box=$('me-people-tasks');panel.hidden=!r.tasks.length&&!r.done.length;
  const sig=JSON.stringify(r);if(sig===drawn)return;drawn=sig;   // the same as before: what you are pressing stays
  const out=r.tasks.map(item);if(!out.length)out.push(el('p','Nothing waits for you.','muted'));
  if(r.done.length){
    const d=el('details'),ul=el('ul');d.append(el('summary','Done ('+r.done.length+')'),ul);d.open=!!box.querySelector('details')?.open;
    for(const t of r.done){const li=el('li',t.words);if(t.answer)li.append(el('span',': '+t.answer,'muted'));ul.append(li)}
    out.push(d);
  }
  box.replaceChildren(...out);
}
async function look(now){
  if(off||busy||!now&&document.hidden)return;
  const mine=++seq;let r;
  try{r=await api('me_people_tasks')}catch(x){if(/unknown operation/i.test(x.message))off=true;return}   // an older hub, or the page is signed out: that says so itself
  if(mine===seq)draw(r);
}
look(true);setInterval(look,EVERY);document.addEventListener('visibilitychange',()=>{if(!document.hidden)look()});
})();
