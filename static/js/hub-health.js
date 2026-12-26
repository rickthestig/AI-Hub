/* What is wrong, at the top of Status (hub 1.248.0; hubweb/health_ops.py, hubstore/hub_health.py, docs/hub-health.md): one line for each problem,
   worst first, with one button that fixes it or the steps only you can do; what it means and since when open under Why (hub 1.287.0), and what can lose
   work says what it means at once. Leave it hides a line for a while.
   Below, folded: what was left, and every check that found nothing. The menu shows how many of them can lose work (level error).
   - The hub decides everything: the page sends the id of a problem and never an operation, and says Fixed only when the hub has seen it work.
   - Two answers can be on their way at once: hubHealth.seq drops an older one, so a slow look never brings back a line that was just fixed.
   - A redraw keeps the keyboard's place: the same button when it is still there, else the next line, else the heading.
   Address: #status/wrong (static/js/route.js). Every top-level name starts with hubHealth. Texts of the hub are shown as text, never as HTML. */
const hubHealth={seq:0,last:null,busy:new Set(),timer:0,since:0,asked:0};
const HUB_HEALTH_EVERY=300000,HUB_HEALTH_WAIT=5000,HUB_HEALTH_SLOW=30000;   // the number in the menu; while a fix is waited for, and after its first minute
const HUB_HEALTH_DAYS=[{value:1,label:'For a day'},{value:7,label:'For a week'},{value:30,label:'For 30 days'}];
function hubHealthBox(){return $('hub-health')}
function hubHealthMay(op){return typeof portalMay!=='function'||portalMay(op)}
/* Ask the hub. again: a new look now, not one of the last half minute. The page keeps what it shows when the answer does not come. */
async function hubHealthRefresh(again){
  const mine=++hubHealth.seq;hubHealth.asked=Date.now();
  let v;
  try{v=await api('hub_health',again?{again:true}:{})}
  catch(e){if(mine===hubHealth.seq)hubHealthFailed(e);return null}
  if(mine!==hubHealth.seq)return null;   // a newer look, or a fix, was faster
  hubHealthTake(v);return v;
}
function hubHealthTake(v){hubHealth.last=v;hubHealthBadge();hubHealthDraw();hubHealthPoll()}
function hubHealthFailed(e){
  const box=hubHealthBox();if(!box||box.hidden&&hubHealth.last||typeof reauthQuiet==='function'&&reauthQuiet(e.message))return;
  if(hubHealth.last){const s=$('hub-health-said');if(s)s.textContent='This is what the hub said earlier. It cannot be asked now: '+e.message;return}
  const again=el('button','Try again','sm');again.type='button';again.onclick=busyHandler(again,()=>hubHealthRefresh(true));
  box.hidden=false;box.replaceChildren(hubHealthHead(),el('p','The hub could not say what is wrong: '+e.message,'warn-text'),again);
}
/* While something was asked of a computer, or a test runs: look again until it is known, only while the page is on screen. */
function hubHealthPoll(){
  clearTimeout(hubHealth.timer);hubHealth.timer=0;
  const v=hubHealth.last,waits=v&&[...v.asked,...v.problems.map(p=>p.asked)].some(a=>a&&!a.wrong&&Date.now()/1000-a.at<86400);
  if(!waits){hubHealth.since=0;return}
  if(!hubHealth.since)hubHealth.since=Date.now();
  hubHealth.timer=setTimeout(()=>{if(currentView==='status'&&!document.hidden)hubHealthRefresh();else hubHealthPoll()},Date.now()-hubHealth.since<60000?HUB_HEALTH_WAIT:HUB_HEALTH_SLOW);
}
function hubHealthHead(){
  const head=el('div',undefined,'panel-heading'),h=el('h3','What is wrong');h.id='hub-health-h';h.tabIndex=-1;
  const again=el('button','Look again','ghost sm');again.type='button';again.dataset.hh='again';again.onclick=busyHandler(again,()=>hubHealthRefresh(true));
  head.append(h,again);return head;
}
function hubHealthSaid(v){
  const n=v.problems.length,looked=`${countNoun(v.count,'thing')} checked ${ago(v.checked)}`;
  return n?`${countNoun(n,'thing')} ${n===1?'needs':'need'} a look. ${looked}.`:`Everything looks fine. ${looked}.`;
}
function hubHealthDraw(){
  const box=hubHealthBox(),v=hubHealth.last;if(!box||!v)return;
  const at=document.activeElement,inside=at&&box.contains(at),key=inside?at.dataset.hh||'':'',rows=[...box.querySelectorAll('[data-hh-line]')],was=inside?rows.findIndex(r=>r.contains(at)):-1;
  const open=new Set([...box.querySelectorAll('details')].filter(d=>d.open).map(d=>d.dataset.hhFold));
  box.hidden=false;
  const said=el('p',hubHealthSaid(v),'muted hh-said');said.id='hub-health-said';said.setAttribute('role','status');
  const list=el('ul',undefined,'hh-list');list.setAttribute('aria-labelledby','hub-health-h');
  for(const p of v.problems)list.append(hubHealthLine(p,open));
  for(const a of v.asked)list.append(hubHealthNote(a,a.wrong?'warn':'wait',a.text));
  for(const f of v.fixed)list.append(hubHealthNote(f,'ok','Fixed '+ago(f.at)+'.'));
  const old=$('hub-health-said'),same=old&&old.textContent===said.textContent;   // the same words again are not read out again
  box.replaceChildren(hubHealthHead(),same?old:said);
  if(list.children.length)box.append(list);
  if(v.left.length)box.append(hubHealthFold('left',`Left for now (${v.left.length})`,open,v.left.map(l=>{
    const li=el('li'),back=hubHealthMay('hub_health_leave')?el('button','Bring it back','sm ghost'):null,words=el('span',undefined,'hh-words');
    words.append(el('span',l.title),el('small',`Until ${fmtDateTime(l.until)}`+(l.by?`, by ${l.by}`:''),'muted'));li.append(words);
    if(back){back.type='button';back.dataset.hh='back:'+l.id;back.setAttribute('aria-label','Bring it back: '+l.title);back.onclick=busyHandler(back,()=>hubHealthLeave(l.id,0));li.append(back)}
    return li})));
  box.append(hubHealthFold('fine',`Checked, and fine (${v.fine.length})`,open,v.fine.map(f=>{const li=el('li');li.append(el('span',f.name),el('small',ago(f.checked),'muted'));return li})));
  if(!inside)return;
  const now=[...box.querySelectorAll('[data-hh-line]')],to=(key&&[...box.querySelectorAll('[data-hh]')].find(n=>n.dataset.hh===key&&!n.disabled))||(was>=0&&(now[was]||now[now.length-1]))||$('hub-health-h');
  if(to&&typeof to.focus==='function')to.focus({preventScroll:true});
}
function hubHealthFold(key,title,open,items){
  const d=el('details',undefined,'hh-fold'),ul=el('ul');d.dataset.hhFold=key;d.open=open.has(key);d.append(el('summary',title),ul);ul.append(...items);return d;
}
function hubHealthRow(id,kind,title){
  const li=el('li',undefined,'hh-line hh-'+kind),dot=el('i',undefined,'hh-dot'),words=el('div',undefined,'hh-words'),name=el('strong',title);
  li.dataset.hhLine=id;li.tabIndex=-1;dot.setAttribute('aria-hidden','true');
  const said=el('span',{error:'Can lose work: ',warn:'Worth a look: ',wait:'Under way: ',ok:'Fixed: '}[kind],'sr-only'),head=el('span',undefined,'hh-title');head.append(said,name);
  words.append(head);li.append(dot,words);
  return {li,words};
}
function hubHealthNote(a,kind,text){const {li,words}=hubHealthRow(a.id,kind,a.title);words.append(el('p',text,kind==='warn'?'warn-text':'muted'));return li}
function hubHealthLine(p,open){
  const {li,words}=hubHealthRow(p.id,p.level,p.title),acts=el('div',undefined,'hh-acts'),waits=p.asked&&!p.asked.wrong,busy=hubHealth.busy.has(p.id);
  const means=el('p',p.means);if(p.since){means.append((p.means?' ':'')+'It began ');means.append(timeEl(p.since));means.append('.')}
  const short=p.level!=='error'&&p.steps,detail=p.detail?el('small',p.detail,'muted hh-detail'):null;
  if(short)words.append(el('p',p.steps));
  else{words.append(means);if(detail)words.append(detail);if(p.steps)words.append(el('p',p.steps,'hh-steps'))}
  if(short){
    const d=el('details',undefined,'again-more'),s=el('summary','Why'),in_=el('div');
    d.dataset.hhFold='why:'+p.id;d.open=!!open&&open.has('why:'+p.id);s.dataset.hh='why:'+p.id;s.setAttribute('aria-label','Why: '+p.title);in_.append(means,...detail?[detail]:[]);d.append(s,in_);words.append(d);
  }
  if(p.asked)words.append(el('p',p.asked.text,p.asked.wrong?'warn-text':'hh-wait'));
  if(p.fix&&!waits&&hubHealthMay('hub_health_fix')){
    const b=el('button',busy?'Working on it':p.fix.label,'sm primary');b.type='button';b.disabled=busy;b.dataset.hh='fix:'+p.id;b.title=p.fix.does+(p.fix.fresh?' You may be asked to sign in again first.':'');b.setAttribute('aria-label',`${b.textContent}: ${p.title}`);
    b.onclick=run(()=>hubHealthFix(p));acts.append(b);
  }
  if(p.open){const a=el('a',p.open.label,'button sm');a.href=p.open.to;a.dataset.hh='open:'+p.id;a.setAttribute('aria-label',`${p.open.label}: ${p.title}`);acts.append(a)}
  if(hubHealthMay('hub_health_leave')){
    const l=el('button','Leave it','sm ghost');l.type='button';l.dataset.hh='leave:'+p.id;l.setAttribute('aria-label','Leave it: '+p.title);
    l.onclick=run(async()=>{
      const days=await askChoice({title:'Leave it for how long?',text:p.title+'. It comes back sooner if it gets worse.',options:HUB_HEALTH_DAYS,value:7,yes:'Leave it'});
      if(days!==null)await hubHealthLeave(p.id,days)});
    acts.append(l);
  }
  li.append(acts);return li;
}
async function hubHealthFix(p){
  if(hubHealth.busy.has(p.id))return;
  hubHealth.busy.add(p.id);hubHealthDraw();
  let got;
  try{got=await api('hub_health_fix',{id:p.id})}
  finally{hubHealth.busy.delete(p.id);if(!got)hubHealthDraw()}
  ++hubHealth.seq;   // whatever look was on its way is older than this
  hubHealthTake(got.health);notice(got.state==='fixed'?'Fixed: '+p.title:got.text,got.state==='wrong');
  if(got.state!=='asked'&&typeof statusAgain==='function')await statusAgain(true);
}
async function hubHealthLeave(id,days){
  const v=await api('hub_health_leave',{id,days});++hubHealth.seq;hubHealthTake(v);
  if(days)notice(`Left for ${countNoun(days,'day')}. It is under Left for now.`);
}
/* The number beside Status: what can lose work, never what is only worth a look. */
function hubHealthBadge(){
  const n=hubHealth.last?hubHealth.last.red:0,words=n?`, ${countNoun(n,'problem')} that can lose work`:'';
  for(const id of ['status-tab','more-tab']){   // More: the menu keeps Status inside it (static/js/views.js)
    const tab=$(id);if(!tab)continue;
    let b=[...tab.children].find(x=>x.classList.contains('nav-count'));
    if(!n){if(b)b.remove();continue}
    if(!b){b=el('span',undefined,'nav-count');tab.append(b)}
    b.replaceChildren(el('span',String(n)));b.children[0].setAttribute('aria-hidden','true');b.append(el('span',words,'sr-only'));
  }
}
function hubHealthShow(){   // #status/wrong: the section under the menu, and the keyboard on it
  const box=hubHealthBox();if(!box||box.hidden)return;
  box.scrollIntoView({block:'start'});const h=$('hub-health-h');if(h)h.focus({preventScroll:true});
}
/* Now and then, while the page is open somewhere: only the number. */
async function hubHealthTick(){
  if(document.hidden||Date.now()-hubHealth.asked<HUB_HEALTH_EVERY||hubHealth.busy.size)return;
  if(typeof ofb==='object'&&ofb&&ofb.down)return;
  const who=typeof portalWho==='function'?await portalWho():null;
  if(!who||typeof portalMay==='function'&&!portalMay('hub_health',who))return;
  await hubHealthRefresh();
}
if(typeof window!=='undefined'&&!window.hubHealthNoStart){setTimeout(hubHealthTick,6000);setInterval(hubHealthTick,60000)}
