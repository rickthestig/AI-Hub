/* Wake a sleeping computer (hub 1.258.0; hubstore/wake_up.py, hubweb/wake_ops.py, docs/other-computers.md). In Computers, under a computer's name, and on a
   person's own page: Wake it, what became of the press, and whether the hub may do it by itself when work waits. A computer shows here only when somebody
   ran `aihub.py wake on` on it. While a try is under way the page looks every few seconds. The hub's texts are shown as text. */
'use strict';
(()=>{
const LOOK=3000,mine=!!$('me-wake-panel'),op=name=>(mine?'me_':'')+name,slots=new Map();   // computer: its place on the page
let seq=0,saves=0,now=null,timer=0;   // saves goes up when a choice is sent and when it is through: a look from before says nothing about the choice, and all the rest
const may=name=>mine||typeof portalMay!=='function'||portalMay(name);
const zone=()=>typeof displayZone==='function'&&displayZone()||Intl.DateTimeFormat().resolvedOptions().timeZone||'UTC';
const took=s=>s<90?`${s} second${s===1?'':'s'}`:`${Math.round(s/60)} minutes`;
const said=e=>notice(e&&e.message||'That did not work',true);
/* What became of the last try, in one line, or ''. One that ended is said for an hour. */
function line(x,at){
  const t=x.last;if(!t)return '';
  if(t.state==='asked')return `${t.via} is asked to send the signal.`;
  if(t.state==='sent')return `Signal sent from ${t.via}. Waiting for ${x.name}.`;
  if(at-(t.woke_at||t.at)>3600)return '';
  if(t.state==='awake')return `Awake, it took ${took(t.took)}.`+(t.by_itself?' The hub woke it for work that waited.':'');
  return t.state==='no_answer'?`No answer after 3 minutes. ${t.via} sent the signal.`:`Not sent: ${t.note||'no reason given'}.`.replace(/\.\.$/,'.');
}
function ruleWords(r){return 'When work waits: '+(r.by_itself?'wake it by itself'+(r.quiet_from&&r.quiet_from!==r.quiet_to?`, not between ${r.quiet_from} and ${r.quiet_to}`:''):'ask me')}
function words(x){return x.asks?'By itself: for scheduled tests, actions and deploy steps that came while it slept. Quick tasks do not count: this computer asks before it runs one. ':'By itself: for scheduled tests, actions, deploy steps and the quick tasks it runs without asking, when they came while it slept. '}
/* When work waits: the choice and the hours. One change is sent at a time, the newest after the one under way, so the last one counts. The boxes show what
   the hub answered. take(x): what a look found, but never over what somebody is typing or what is on its way. */
function rule(x){
  const d=el('details',undefined,'wake-rule'),sum=el('summary'),name=`wake-by-${x.pc}`,box=el('div',undefined,'wake-form'),hours=el('span',undefined,'wake-hours'),from=el('input'),to=el('input'),picks=[],half=el('span','','warn-text'),why=el('p',words(x)+'At most three signals, five minutes apart, and six tries a day.','muted small-note');
  let want=null,busy=false,kept=x.rule;
  box.setAttribute('role','group');box.setAttribute('aria-label',`When work waits for ${x.name}`);half.setAttribute('role','status');
  for(const [value,text] of [[false,'Ask me'],[true,'Wake it by itself']]){
    const l=el('label',undefined,'inline'),i=el('input');i.type='radio';i.name=name;i.dataset.by=String(value);picks.push(i);l.append(i,' '+text);box.append(l);
  }
  for(const [i,label] of [[from,'Quiet from'],[to,'Quiet until']]){i.type='time';i.setAttribute('aria-label',`${label}, ${x.name}`)}
  const open=()=>picks[1].checked&&!!from.value!==!!to.value,put=(i,v)=>{if(i.value!==v)i.value=v};
  const show=r=>{sum.textContent=ruleWords(r);picks[0].checked=!r.by_itself;picks[1].checked=!!r.by_itself;put(from,r.quiet_from);put(to,r.quiet_to);hours.hidden=!r.by_itself;half.textContent=''};
  hours.append('Not between ',from,' and ',to);
  const save=async()=>{
    const by=picks[1].checked;hours.hidden=!by;half.textContent=open()?'Give both hours, or neither. Not saved yet.':'';
    if(open())return;
    const both=from.value&&to.value;want={id:x.pc,by_itself:by,quiet_from:both?from.value:'',quiet_to:both?to.value:'',tz:zone()};
    if(busy)return;
    busy=true;saves++;
    while(want){
      const sent=want;want=null;
      try{const r=kept=await api(op('computer_wake_set'),sent);if(want)continue;if(!open())show(r);else sum.textContent=ruleWords(r);notice(`${x.name}: `+(r.by_itself?'the hub wakes it when work has waited two minutes.':'the hub wakes it only when you press.'))}
      catch(e){said(e);if(!want){busy=false;saves++;show(kept);await load();return}}   // it was not kept: the boxes do not say it was
    }
    busy=false;saves++;
  };
  for(const i of [...picks,from,to])i.onchange=save;
  box.append(hours,half,why);d.append(sum,box);show(x.rule);
  d.sum=sum;d.take=(y,fresh)=>{if(fresh&&!busy)kept=y.rule;if(fresh&&!busy&&!open()&&!(box.contains(document.activeElement)&&/^INPUT$/i.test(document.activeElement.tagName||'')))show(y.rule);const t=words(y)+'At most three signals, five minutes apart, and six tries a day.';if(why.textContent!==t)why.textContent=t};
  return d;
}
/* A computer's part of the page is made once, and a look changes only its words: the focus stays where it is, and a screen reader says what is new. */
function make(s,x,reasons){
  const top=el('div',undefined,'wake-top'),state=el('span'),b=el('button','','sm'),help=el('details'),ul=el('ul',undefined,'small-note'),r=may('computer_wake_set')?rule(x):null,m={press:false};
  state.setAttribute('role','status');b.type='button';for(const t of reasons)ul.append(el('li',t));help.append(el('summary','What it can be'),ul);top.append(state);
  b.onclick=async()=>{m.press=b.disabled=true;try{await api(op('computer_wake'),{id:x.pc})}catch(e){said(e);b.disabled=false}m.press=false;await load();if(document.activeElement===b||document.activeElement===document.body||!document.activeElement)[...s.querySelectorAll('button,summary')].find(n=>!n.disabled)?.focus()};
  s.replaceChildren(top,...(r?[r]:[]));
  m.take=(x,at,fresh)=>{
    const said=line(x,at),going=x.last&&(x.last.state==='asked'||x.last.state==='sent'),text=said||(x.awake?'Awake.':x.via.length?`Asleep or off. ${x.via[0]} can wake it.`:'Asleep or off. '+x.why);
    if(state.textContent!==text)state.textContent=text;state.className=said&&!going&&x.last.state!=='awake'?'warn-text':'muted';
    if(!x.awake&&x.via.length&&may('computer_wake')){
      const t=going?'Waking it':'Wake it';if(b.textContent!==t)b.textContent=t;b.setAttribute('aria-label',`${t}: ${x.name}`);b.disabled=!!going||m.press;if(b.parentNode!==top)top.insertBefore(b,state);
    }else if(b.parentNode){const had=document.activeElement===b;b.remove();if(had&&r)r.sum.focus()}
    if(said&&x.last.state==='no_answer'&&!x.awake){if(!help.parentNode)top.after(help)}else help.remove();
    if(r)r.take(x,fresh);
  };
  return m;
}
function fill(s,x,at,reasons,fresh){
  if(!x.can_be_woken){s.made=null;s.replaceChildren(el('small','May wake your other computers on its network.','muted'));return}
  if(!s.made)s.made=make(s,x,reasons);
  s.made.take(x,at,fresh);
}
function draw(fresh){
  for(const [pc,s] of slots)if(s.isConnected===false)slots.delete(pc);
  const by=new Map(now.computers.map(x=>[x.pc,x]));
  for(const [pc,s] of slots){const x=by.get(pc);if(x)fill(s,x,now.now,now.reasons,fresh);else{s.made=null;s.replaceChildren()}}
  const how=$('wake-how');if(how)how.hidden=now.computers.some(x=>x.can_be_woken);
}
async function load(){
  if(!may('computer_wakes'))return;
  const place=++seq,then=saves;let g;clearTimeout(timer);
  try{g=await api(op('computer_wakes'))}catch(e){if(place===seq&&now&&now.computers.some(x=>x.last&&/^(asked|sent)$/.test(x.last.state)))timer=setTimeout(load,LOOK*5);return}   // an older hub, or signed out: the page stays as it is
  if(place!==seq)return;
  now=g;
  if(mine){
    const list=$('me-wake'),shown=g.computers.filter(x=>x.can_be_woken||x.sends),same=shown.length===slots.size&&shown.every(x=>slots.has(x.pc));$('me-wake-panel').hidden=!shown.length;
    if(!same){slots.clear();list.replaceChildren(...shown.map(x=>{const row=el('div',undefined,'wake-row');row.append(el('strong',x.name),slot(x.pc));return row}))}
  }
  draw(then===saves);
  if(g.computers.some(x=>x.last&&/^(asked|sent)$/.test(x.last.state))&&slots.size)timer=setTimeout(()=>{if(document.hidden)timer=setTimeout(load,LOOK);else load()},LOOK);
}
function slot(pc){const s=el('div',undefined,'wake-up');s.dataset.wake=pc;slots.set(pc,s);return s}
window.wakeUp={slot,load};
if(mine){load();setInterval(()=>{if(!document.hidden&&slots.size)load()},60000)}
})();
