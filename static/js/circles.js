/* Stop a run that goes in circles (hub 1.267.0; hubstore/circles.py, docs/going-in-circles.md): an agent that repeats the same step without getting anywhere is
   paused, and you say how it goes on. A line on the card, the question at the top of the task's pop-up with its four ways on, and the choice in Board settings.
   What repeats is one line that came from the run: it is shown as text and marked as that. Used by board.js. Every top-level name here starts with circle or CIRCLE. */
const CIRCLE_CHOICES=[['ask','Pause and ask me'],['tell','Only tell me'],['off','Do nothing']];
const CIRCLE_WITH={pausing:'It is being paused, because it goes in circles.',going:'You let it go on. Its computer hears it within half a minute.',noting:'Your note is on its way to the agent.',
  moving:'It is being moved to review.',stopping:'It is being stopped, because it went in circles.'};
function circleMay(){return typeof portalMay!=='function'||portalMay('circle_answer')}
/* What repeats, as text: the parts between ` are a command or a file. */
function circleSays(text){return String(text||'').split('`').map((x,i,all)=>i%2&&i<all.length-1?el('code',x):i%2?'`'+x:x).filter(x=>x!=='')}
/* On the card, while it is only a first sign, or while the computer acts on what you said. Paused and waiting for you, its note says so. */
function circleCard(t){
  const c=t.circle;if(!c||c.waits||!c.state)return null;
  const line=el('small',undefined,'board-note circle-card');line.append(...(c.state==='told'?['May be going in circles: ',...circleSays(c.says)]:[CIRCLE_WITH[c.state]]));return line;
}
/* At the top of the pop-up. after: draws it again. */
function circlePart(t,after){
  const c=t.circle;if(!c)return [];
  const out=[];
  if(c.waits)out.push(circleAsk(t,c,after));
  else if(c.state==='told'){const p=el('p',undefined,'muted small-note circle-says');p.append('May be going in circles: ',...circleSays(c.says),'. Nothing is stopped.');out.push(p)}
  else if(c.state)out.push(el('p',CIRCLE_WITH[c.state],'muted small-note'));
  if(!c.waits&&typeof costStopKept==='function')for(const id of c.kept||[])out.push(costStopKept(id));
  return out;
}
function circleAsk(t,c,after){
  const box=el('section',undefined,'circle-ask'),h=el('h3','Going in circles'),facts=el('p',undefined,'small-note'),what=el('p',undefined,'circle-says');
  h.id='circle-ask-title';box.setAttribute('aria-labelledby',h.id);
  what.append('The agent ',...circleSays(c.says),'.');
  facts.append('It began ',timeEl(c.since),', and no file changed in between. ',...(c.spent?[`This task has used about ${typeof usageCostMoney==='function'?usageCostMoney(c.spent):'$'+c.spent.toFixed(2)} so far. `]:[]),
    'It is paused now',...(c.until?['. With no answer it is stopped ',timeEl(c.until)]:[]),'. What repeats comes from the run itself.');
  box.append(h,what,facts);
  if(c.away)box.append(el('p','Its computer has not been heard from for a while. It gets your answer when it is back.','small-note board-note'));
  if(!circleMay()){box.append(el('p','An owner of this hub decides how it goes on.','muted small-note'));return box}
  const row=el('div',undefined,'actions start'),acts=[];
  const send=async(how,note,said)=>{
    for(const b of acts)b.disabled=true;   // one answer: a second press while the first is on its way does nothing
    try{await api('circle_answer',{task:t.id,how,...(note?{note}:{})});notice(said)}catch(e){for(const b of acts)b.disabled=false;throw e}
    await after();
  };
  const go=bButton('Go on','sm primary',()=>send('on','','It goes on. You are not asked about this step again.')),
    review=bButton('Move to review','sm',()=>send('review','','Stopping it. What it has so far goes to review.')),
    stop=bButton('Stop','sm danger-ghost',()=>send('stop','','Stopping it. The task needs you with what it said last.'));
  acts.push(go,review,stop);
  if(c.can_note){
    const area=el('textarea'),label=el('label','Or tell it what to do differently');area.id='circle-note';area.rows=2;area.maxLength=4000;area.placeholder='For example: the fault is in the build file, look there first';label.htmlFor=area.id;
    const noteBtn=bButton('Send a note','sm',()=>{if(!area.value.trim()){area.focus();throw Error('Write what the agent should do differently.')}return send('note',area.value.trim(),'The agent gets your note and goes on.')});
    acts.push(noteBtn);const f=el('div',undefined,'circle-note');f.append(label,area,noteBtn);box.append(row,f);
  }else box.append(row,el('p',"A note can't reach this kind of worker while it runs.",'muted small-note'));
  row.append(go,review,stop);
  box.append(el('p','Go on: it is not asked about this step again. Move to review: what it has so far is reviewed. Stop: the task stays with you, and nothing unfinished is saved by itself.','muted small-note'));
  return box;
}
/* In Board settings. */
function circleSetting(value){
  const s=el('select');for(const [v,w] of CIRCLE_CHOICES){const o=el('option',w);o.value=v;o.selected=v===value;s.append(o)}
  return s;
}
/* Under the choice, what the one that is picked does (hub 1.269.0; docs/going-in-circles.md). */
const CIRCLE_ABOUT={ask:'When it repeats the same step or error and no file changes, it is paused. With no answer for 2 hours it is stopped.',
  tell:'When it repeats the same step or error and no file changes, its card says so. It is never paused.',
  off:'The computers do not look for it, and nothing is paused for it.'};
function circleChoice(field,select,value){
  const box=el('div',undefined,'circle-choice'),about=el('p',CIRCLE_ABOUT[value]||'','muted small-note');about.id='circle-about';select.setAttribute('aria-describedby',about.id);
  select.addEventListener('change',()=>{about.textContent=CIRCLE_ABOUT[select.value]||''});
  box.append(field,about);return box;
}
