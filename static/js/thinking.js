/* How hard agents think, by kind of work (hub 1.268.0; hubstore/thinking.py, docs/how-hard-agents-think.md): the rules in Settings, General, Thinking
   (a panel of its own since hub 1.269.0) with Suggest, the choice on a sub agent, in Add to the board and in a task's pop-up, a line on the card, and
   what each step cost. Nothing is said about a task nobody chose a step for. A choice no computer can keep is greyed, with the reason beside it. A cost that is not known is said so, never shown as $0. Used by board.js
   and settings-page.js. Every top-level name here starts with think or THINK. */
const THINK_SET='As set on the computer';
const THINK_WORDS={set:THINK_SET,low:'Low',medium:'Medium',high:'High',highest:'Highest',unknown:'Not known'};
const THINK_STEPS=['low','medium','high','highest'];
const THINK_SUGGEST={planning:'high',small:'low',big:'medium',fix:'',review:'high',readme:'low',routine:''};   // fix: as for its size
const THINK_OPEN=['todo','underway','review','needs_you'];
function thinkMay(op){return typeof portalMay!=='function'||portalMay(op)}
function thinkWord(level){return THINK_WORDS[level]||level||THINK_SET}
/* What the hub knows: the rules, and which agent on which computer can. null on a hub that has no such thing, or for someone who may not read it. */
function thinkState(){return thinkMay('thinking_get')?api('thinking_get').catch(()=>null):Promise.resolve(null)}
function thinkSelect(first,value,name){
  const s=document.createElement('select');s.setAttribute('aria-label',name);
  for(const [v,t] of first.concat(THINK_STEPS.map(x=>[x,THINK_WORDS[x]]))){const o=document.createElement('option');o.value=v;o.textContent=t;s.append(o)}
  s.value=value||'';return s;
}
/* Grey the steps when nothing could keep them, and say why beside the choice. "As set" and what is chosen now stay. */
function thinkGrey(select,why,note){
  for(const o of [...(select.options||select.children)])if(THINK_STEPS.includes(o.value))o.disabled=!!why&&o.value!==select.value;
  note.textContent=why?why[0].toUpperCase()+why.slice(1)+'.':'';note.hidden=!why;
}
function thinkCannot(st){return st&&!st.can?(st.where.length?'no computer can do this yet: it needs '+st.needs+' there':'no computer has said yet that it can: it needs '+st.needs):''}
let thinkIds=0;
function thinkNote(select){const n=el('p','','muted small-note think-note');n.id='think-note-'+(++thinkIds);n.hidden=true;select.setAttribute('aria-describedby',n.id);return n}

/* ---- Add to the board ---- */
function thinkField(){
  if(!thinkMay('thinking_task_set'))return null;
  const box=el('div',undefined,'think-add'),select=thinkSelect([['','By your rules'],['set',THINK_SET]],'','Thinking'),label=el('label','Thinking'),note=thinkNote(select);
  label.append(select);box.append(label,el('p','How hard agents think on it, its planning and reviews too. More thinking uses more of your plan.','muted small-note'),note);
  thinkState().then(st=>{if(st)thinkGrey(select,thinkCannot(st),note);else box.hidden=true});
  return {box,keep:()=>select.value,put:v=>{select.value=v||''},get:()=>select.value?{thinking:select.value}:{}};
}

/* ---- the card and the pop-up ---- */
function thinkCard(t){
  const v=t.thinking;if(!v)return null;
  const level=v.now?(v.now.used==='unknown'?v.now.level:v.now.used):v.next?.level||v.own||v.item;
  return level&&level!=='set'?el('small','Thinking: '+thinkWord(level).toLowerCase(),'muted think-card'):null;
}
/* What became of the step the last run was to have. */
function thinkRan(now){
  const want=thinkWord(now.level).toLowerCase(),why=now.why?' ('+now.why+')':'';
  if(now.state==='ran')return now.used===now.level?`Its last run thinks at ${want}${why}.`:`Its last run was to think at ${want}${why}. Its model does not have that, so it thinks at ${thinkWord(now.used).toLowerCase()}.`;
  if(now.state==='old')return `It was to think at ${want}${why}, but that computer needs aihub-1.98.0 for it. It ran as set there.`;
  if(now.state==='refused'||now.state==='refused_step')return `It was to think at ${want}${why}. The agent there did not take that, so it ran as set on the computer.`;
  if(now.state==='own')return `It was to think at ${want}${why}, but the command that computer runs the agent with says itself how hard. That holds.`;
  if(now.state==='none')return `It was to think at ${want}${why}, but the agent or model there has no such setting. It ran as set.`;
  return `Its last run is to think at ${want}${why}. Its computer has not said yet what came of it.`;
}
function thinkPart(t,after){
  const v=t.thinking,may=thinkMay('thinking_task_set'),open=THINK_OPEN.includes(t.status);
  if(!v||!(v.now||v.next||v.own||v.item||may&&open))return [];
  const out=[el('h3','Thinking')];
  if(v.now)out.push(el('p',thinkRan(v.now),'think-ran'));
  if(v.next&&!v.now)out.push(el('p',`Next time: ${thinkWord(v.next.level).toLowerCase()}${v.next.why?' ('+v.next.why+')':''}.`));
  if(!may||!open)return out;
  const select=thinkSelect([['',v.item?`As its item (${thinkWord(v.item).toLowerCase()})`:'By your rules'],['set',THINK_SET]],v.own,'Thinking'),note=thinkNote(select),row=el('div',undefined,'actions board-group-edit'),label=el('label',t.kind==='product'?'For all its tasks, its planning and reviews':'For this task and its reviews');
  label.append(select);
  row.append(label,bButton('Save thinking','sm',async()=>{
    await api('thinking_task_set',{task:t.id,level:select.value});notice(t.handoff&&['underway','review'].includes(t.status)?'Saved. The run that is out now goes on as it is; it holds from the next one.':'Saved.');await after();
  }));
  out.push(row,note);thinkState().then(st=>{if(st)thinkGrey(select,thinkCannot(st),note)});
  return out;
}

/* ---- a sub agent on the board ---- */
/* Why the agent there cannot, or ''. target '' is any computer that has it: one that can is enough. */
function thinkWhere(st,target,agent){
  if(agent&&st.agents&&!st.agents.includes(agent))return 'this agent has no such setting';   // no update helps
  const rows=st.where.filter(x=>(!target||x.target===target)&&(!agent||x.agent===agent));
  return rows.some(x=>x.ok)?'':rows.length?rows[0].why:'no computer has said yet that this agent can: it needs '+st.needs+' there';
}
function thinkAgentField(a,where){
  if(!thinkMay('thinking_rules_set'))return null;
  const select=thinkSelect([['','By your rules'],['set',THINK_SET]],a?.thinking,'Thinking'),box=el('div',undefined,'think-agent'),label=el('label','Thinking'),note=thinkNote(select);let st=null;
  const look=()=>{if(st){const w=where();thinkGrey(select,thinkWhere(st,w.target,w.agent),note)}};
  label.append(select);box.append(label,note);thinkState().then(got=>{st=got;if(got)look();else box.hidden=true});
  return {box,look,get:()=>({thinking:select.value})};
}

/* ---- the rules (Settings, General, Thinking) ---- */
let thinkSeq=0;
function thinkBuild(){
  if($('settings-thinking')||!$('settings-pane-general')||!thinkMay('thinking_get'))return null;
  const p=settingsPanel('general','settings-thinking','Thinking',
    'Small tasks can run with little thinking and hard ones with much. Your plan lasts longer that way, and How work went shows what each step cost and whether the work passed. Until you choose, everything runs as it is set on its computer.');
  const box=el('div');box.id='thinking-rules';p.append(box);
  if(typeof portalWho==='function'){   // who you are arrives after the page: until then, and for someone who may not read it, there is no panel
    p.hidden=true;document.addEventListener('DOMContentLoaded',()=>{Promise.resolve(portalWho()).then(w=>{p.hidden=!portalMay('thinking_get',w)},()=>{})});
  }
  return p;
}
/* Read anew each time General is opened, but not over choices that are not saved yet, nor by an answer that a later one or a Save has overtaken. */
async function thinkLoad(){
  thinkBuild();const p=$('settings-thinking'),box=$('thinking-rules');if(!p)return;
  const w=typeof portalWho==='function'?await portalWho():null;
  p.hidden=typeof portalMay==='function'&&!portalMay('thinking_get',w);if(p.hidden||box._unsaved?.())return;
  const seq=++thinkSeq,st=await api('thinking_get').catch(e=>({error:e.message}));
  if(seq!==thinkSeq||box._unsaved?.())return;
  if(st.error){box._unsaved=null;box.replaceChildren(el('p','Could not read how hard agents think: '+st.error,'muted small-note'));return}
  await thinkRules(box,st);
}
async function thinkRules(box,seen){
  const st=seen||await thinkState();if(!st){box.hidden=true;return}
  const may=thinkMay('thinking_rules_set'),why=thinkCannot(st),rows=el('div',undefined,'think-rules'),picks={},first={};
  const out=[];
  const head=el('div',undefined,'think-rule think-head');head.setAttribute('aria-hidden','true');head.append(el('span','Kind of work'),el('span','Thinking'));rows.append(head);
  const note=el('p','','muted small-note think-note');note.id='think-rules-note';note.hidden=!why;
  for(const k of st.kinds){
    const row=el('label',undefined,'think-rule'),s=picks[k.id]=thinkSelect(k.id==='fix'?[['','As for its size'],['set',THINK_SET]]:[['',THINK_SET]],k.level,k.title+': thinking');first[k.id]=s.value;
    s.disabled=!may;thinkGrey(s,why,note);if(why)s.setAttribute('aria-describedby',note.id);row.append(el('span',k.title),s);rows.append(row);
  }
  const up=document.createElement('input'),upLabel=el('label',undefined,'inline');up.type='checkbox';up.checked=st.step_up;up.disabled=!may;upLabel.append(up,' One step higher after a failed try');
  out.push(note,rows,upLabel);
  box._unsaved=()=>up.checked!==!!st.step_up||Object.entries(picks).some(([k,s])=>s.value!==first[k]);   // thinkLoad leaves the box alone while it is
  if(may){
    const said=el('p','','small-note');said.setAttribute('role','status');said.hidden=true;
    const suggest=el('button','Suggest','sm'),save=el('button','Save','sm primary'),acts=el('div',undefined,'row-actions');suggest.type=save.type='button';suggest.disabled=!!why;
    suggest.onclick=()=>{for(const [k,s] of Object.entries(picks))if(k in THINK_SUGGEST)s.value=THINK_SUGGEST[k];said.textContent='A suggestion, not saved yet: little for small tasks and READMEs, medium for big tasks, much for planning and reviews. Change what you like, then press Save.';said.hidden=false};
    save.onclick=busyHandler(save,async()=>{
      const got=await api('thinking_rules_set',{levels:Object.fromEntries(Object.entries(picks).map(([k,s])=>[k,s.value])),step_up:up.checked});thinkSeq++;
      notice(got.kinds.some(k=>THINK_STEPS.includes(k.level))?'Saved. It holds from the next work the board hands out.':'Saved: everything runs as it is set on its computer.');await thinkRules(box,got);
    });
    acts.append(suggest,save);out.push(said,acts);
  }
  out.push(el('p','What is more exact wins: a task\'s own choice, then its item\'s, then its agent\'s on the board. If a model does not have a step, the next lower one it has is used. Claude Code, Codex and OpenCode have such steps; work in a provider\'s cloud and quick tasks stay as they are.','muted small-note'));
  box.replaceChildren(...out);
}

/* ---- what each step cost ---- */
/* About what it cost, for how many of them that is known. */
function thinkCost(cost,known,all){return cost==null?'Not known':`About ${fmtMoney(cost,{min:2,max:2})}`+(known<all?` for ${known} of ${all}`:'')}
function thinkLedger(rows){
  if(!rows?.some(g=>g.key!=='set'))return [];
  const table=el('table',undefined,'data'),head=el('tr');for(const h of ['Thinking','Runs','Passed at first look','What they cost']){const th=el('th',h);th.scope='col';head.append(th)}table.append(head);
  for(const g of rows){const tr=el('tr');for(const x of [thinkWord(g.key),String(g.attempts),g.looked?`${g.first} of ${countNoun(g.looked,'task')}`:'Nothing finished yet',thinkCost(g.cost,g.known,g.attempts)])tr.append(el('td',x));table.append(tr)}
  return [el('h4','By thinking'),table];
}
