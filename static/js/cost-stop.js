/* Stop at a price (hub 1.257.0; hubstore/cost_stops.py, docs/stop-at-a-price.md): a board task or item may use about so many dollars at list prices, then
   its agent stops and it waits for you. The field in Add to the board, the part in a task's pop-up (its limit, what was counted, what is not in that
   figure, and Go on when it stopped), and a line on the card. The hub adds up and stops; this script only says it. Always "about", never "at most",
   and what is not known is never shown as $0. Used by board.js and plans.js. Every top-level name here starts with costStop or COST_STOP. */
const COST_STOP_WHAT='At list prices. On a plan this is not money, but it still limits how much one task uses. It can go a little over: the agent is stopped between two of its answers. What it uses counts toward your spending caps too.';
const COST_STOP_OPEN=['todo','underway','review','needs_you'];
function costStopMay(op){return typeof portalMay!=='function'||portalMay(op)}
function costStopInput(value){
  const i=document.createElement('input');i.type='number';i.min='0.10';i.max='1000';i.step='0.01';i.value=value??'';i.setAttribute('inputmode','decimal');i.placeholder='No limit';return i;
}
/* What a field says as a number: null when it is empty, an Error in words when it is not an amount the hub takes. */
function costStopRead(input){
  const text=String(input.value??'').trim();
  if(!text&&!input.validity?.badInput)return null;
  const n=Number(text);
  if(!text||!(n>=.1&&n<=1000)){input.focus();throw Error('Give an amount from $0.10 to $1,000, or leave it empty for no limit.')}
  return Math.round(n*100)/100;
}
/* The field in Add to the board. */
function costStopField(){
  if(!costStopMay('cost_limit_set'))return null;
  const box=el('div',undefined,'cost-stop-add'),input=costStopInput(),label=el('label','Stop at $ (optional)'),hint=el('p',COST_STOP_WHAT,'muted small-note');
  hint.id='cost-stop-hint';input.id='board-add-stop-at';input.setAttribute('aria-describedby',hint.id);label.append(input);box.append(label,hint);
  return {box,keep:()=>String(input.value??''),put:v=>{input.value=v},get:()=>{const n=costStopRead(input);return n===null?{}:{stop_at:n}}};
}
/* The limit that is nearest to being reached: what a card says. */
function costStopNear(c){return c.limits.reduce((a,b)=>b.spent/b.usd>a.spent/a.usd?b:a)}
function costStopCard(t){
  const c=t.cost;if(!c||!c.limits.length||!COST_STOP_OPEN.includes(t.status)||/^Stopped at/.test(t.note||''))return null;
  const x=costStopNear(c),all=x.whose==='item'&&t.kind!=='product';
  if(c.loose?.length&&!c.counting)return el('small',`Not counted now: from its next run on it stops at about ${usageCostMoney(x.usd)}`,'muted cost-stop-card');
  return el('small',c.at&&(x.spent||!c.bare)?`About ${usageCostMoney(x.spent)} of ${usageCostMoney(x.usd)} used${all?' by its item':''}`:`Stops at about ${usageCostMoney(x.usd)}${all?' for its item':''}`,'muted cost-stop-card');
}
function costStopLine(t,c,x){
  const own=t.kind==='product'?'All its tasks together: ':x.whose==='item'?'All tasks of its item: ':c.own===x.usd?'':'Its task group: ',up=w=>own?own+w:w[0].toUpperCase()+w.slice(1),p=el('p',undefined,'cost-stop-line');
  if(!c.at||c.bare&&!x.spent)p.append(up(`nothing ${c.at?'with a price ':''}was counted yet, of `),el('strong',usageCostMoney(x.usd)),'.');
  else p.append(up('about '),el('strong',usageCostMoney(x.spent)),` of ${usageCostMoney(x.usd)}, counted `,timeEl(c.at),'.');
  return p;
}
/* What is not in the figure, or why the limit cannot be kept. */
function costStopNotes(t,c,after){
  const out=[],say=(...x)=>{const p=el('p',undefined,'muted small-note');p.append(...x);out.push(p)};
  const model=(/(\S+) has no price/.exec(t.note||'')||[])[1]||'';
  if(c.bare)say(`${c.bare} has no price, so what it used is not in this figure and the limit can't be kept. `,...(costStopMay('usage_price_set')&&typeof plansPrice==='function'?[plansPrice(c.bare)]:[]));
  else if(/has no price/.test(t.note||'')&&costStopMay('usage_price_set')&&typeof plansPrice==='function')say('A model without a price can\'t keep a limit. ',plansPrice(model));
  if(c.loose?.length){
    const again=t.kind==='task'&&['underway','review'].includes(t.status)&&costStopMay('board_task_set')?el('button','Start it again','link-button'):null;
    if(again){again.type='button';again.onclick=busyHandler(again,async()=>{
      if(!await askYesNo({title:'Stop the run that is out and start it again?',text:'The next one is counted and keeps the limit. What this run did so far is not kept.',yes:'Start it again',danger:true}))return;
      await api('board_task_set',{id:t.id,restart:true});notice('It goes out again, with its limit.');await after();
    })}
    say(`${c.counting?'A':'The'} run that is out now is not counted: ${c.loose.join('; ')}. The limit holds from the next one. `,...(again?[again]:[]));
  }
  if(c.missed)say(`${countNoun(c.missed,'run')} ${c.missed===1?'is':'are'} not in it: nobody counted ${c.missed===1?'it':'them'}. A leader that works through its API isn't counted.`);
  if(/aihub-1\.97\.0/.test(t.note||''))say('Only a computer with client aihub-1.97.0 or newer can stop a run at a price. Run aihub.py update there, or take the limit off.');
  return out;
}
/* The part in a task's or item's pop-up. after: draws it again. */
function costStopPart(t,after){
  const c=t.cost,may=costStopMay('cost_limit_set'),open=COST_STOP_OPEN.includes(t.status);
  if(!c&&(!may||!open||t.cost===undefined))return [];
  const out=[el('h3','Stop at a price')];
  if(c){out.push(...c.limits.map(x=>costStopLine(t,c,x)),...costStopNotes(t,c,after));if(c.stopped)out.push(...costStopGoOn(t,c,after));for(const id of c.kept||[])out.push(costStopKept(id))}
  if(!may||!open)return out;
  const input=costStopInput(c&&c.own?String(c.own):''),label=el('label',t.kind==='product'?'All its tasks together stop at $':'Stop at $'),row=el('div',undefined,'actions board-group-edit');
  label.append(input);
  row.append(label,bButton('Save limit','sm',async()=>{
    const n=costStopRead(input);
    const got=await api('cost_limit_set',{task:t.id,usd:n||0});notice(!n?'Saved: no limit of its own.':got?.loose?.length?`Saved. The run that is out now is not counted, so it stops at about ${usageCostMoney(n)} from the next one on.`:`Saved: it stops at about ${usageCostMoney(n)}.`);await after();
  }));
  out.push(row,el('p',COST_STOP_WHAT,'muted small-note'));
  return out;
}
function costStopGoOn(t,c,after){
  if(!costStopMay('cost_go_on'))return [];
  const s=c.stopped,box=el('div',undefined,'cost-stop-over'),input=costStopInput(String(Math.min(1000,s.usd))),label=el('label','Go on with $'),row=el('div',undefined,'actions board-group-edit'),out=[box];
  input.placeholder='';label.append(input);
  if(s.bare&&c.bare){box.append(el('p',`It stopped because ${s.bare} has no price. Set one, then let it go on, or take the limit off.`));}
  else if(s.waits)box.append(el('p',`About ${usageCostMoney(s.spent)} of ${usageCostMoney(s.usd)} is used, so nothing more starts. Let it use some more, or leave it here.`));
  else if(s.done)box.append(el('p',`About ${usageCostMoney(s.spent)} was used when ${t.kind==='product'?'some of its work':'its work'} was done. Only the review waits: let it use some more, or decide yourself.`));
  else box.append(el('p',`It stopped at about ${usageCostMoney(s.spent)}. Let it use some more, look at the work first, or leave it here.`));
  const free=!c.limits.length,look=t.kind==='product'||s.waits||s.done?null:[...(t.result?['What it said last is above, under Result.']:[]),'Nothing of it was saved by itself.'].join(' ');
  if(look)box.append(el('p',look,'muted small-note'));
  if(free)box.append(el('p','It has no limit any more.','muted small-note'));else row.append(label);
  row.append(bButton('Go on','sm primary',async()=>{
    const n=free?1:costStopRead(input);if(n===null){input.focus();throw Error('Say how much more it may use.')}
    const got=await api('cost_go_on',{task:t.id,usd:n}),went=(got.went||[]).length;
    const more=got.more===0?'':`, with about ${usageCostMoney(n)} more`;   // the limit was raised, or taken off, before
    notice(went>1?`${went} go on${more}${more?' for all of them':''}.`:`It goes on${more}.`);await after();
  }));
  box.append(row);
  return out;
}
/* A change a stopped run had staged, taken back when the work went on: read when it is opened. */
function costStopKept(id){
  const d=el('details',undefined,'cost-stop-kept'),box=el('div');d.append(el('summary','The unfinished change of the run before'),box);
  d.ontoggle=async()=>{
    if(!d.open||box.children.length)return;
    box.append(el('p','Reading it...','muted small-note'));
    try{
      const got=await api('review_diff',{id});
      box.replaceChildren(...(got.files.length?got.files.flatMap(f=>[el('strong',f.path),el('pre',f.diff+(f.truncated?'\n(cut here)':''))]):[el('p',got.conflicts?.length?'It no longer fits the project as it is now.':'Nothing in it is new any more.','muted small-note')]));
    }catch(e){box.replaceChildren(el('p','It could not be read: '+e.message,'muted small-note'))}
  };
  return d;
}
/* "Count it" beside a plan's "Not counted: board work" (plans.js). */
function costStopCount(after){
  const b=el('button','Count it from now on','link-button');b.type='button';
  b.onclick=busyHandler(b,async()=>{
    if(!await askYesNo({title:'Count what board work uses?',text:'Computers with client aihub-1.97.0 or newer then report what each board run uses while it works, in Usage and cost. Your budgets and the spending caps of the routing rules see it too, so they can be reached sooner, and a cap in dollars holds work back while a model has no price. What ran before is not added.',yes:'Count it'}))return;
    await api('cost_count_set',{on:true});notice('Board work is counted from now on.');await after();
  });
  return b;
}
