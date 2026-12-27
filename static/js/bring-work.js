/* Bring your work over (hub 1.331.0; docs/bring-your-work.md, hubstore/bring_work.py, hubweb/bring_work_ops.py): a Notion or Trello export, a table or a pasted list
   becomes quick notes and paused tasks, picked one by one. One pop-up with three steps.
   1. From where: a file you choose or drop, or pasted text. Under it what you brought in before, each with Take out.
   2. Pick: every thing with its words, grouped as it was there, and what each group becomes. What was done, brought in before or reads like planted instructions is not
      ticked, and says why. The button says exactly what it makes. Nothing is made before it is pressed.
   3. What was made, and one Undo for all of it.
   What must hold here: the file is read in this browser (static/js/bring-work-read.js) and never sent; only the things on the page go to the hub, to be compared, and
   only ticked ones are kept. All of it is other people's text: only ever set as text. What is shown is what is made. The parts of one import share one id, so going
   on after a lost connection makes nothing twice. Every top-level name starts with bw or BW. */
const BW_ROWS=60,BW_CUT=220;
const bw={seq:0,step:'',look:null,got:null,id:'',project:'',ticks:new Set(),kinds:[],marks:new Map(),shown:[],checked:false,done:null,busy:false,reading:false,paste:''};
function bwMay(who){return typeof portalMay!=='function'||(who===undefined?portalMay('bring_work_save'):portalMay('bring_work_save',who))}
function bwButton(text,cls,fn){const b=el('button',text,cls===undefined?'sm':cls);b.type='button';b.onclick=busyHandler(b,fn);return b}
function bwNewId(){const a=new Uint8Array(12);crypto.getRandomValues(a);return 'bw_'+[...a].map(b=>b.toString(16).padStart(2,'0')).join('')}
function bwBox(){
  let d=$('bw-dialog');if(d)return d;
  d=el('dialog',undefined,'wide bw-dialog');d.id='bw-dialog';d.setAttribute('aria-labelledby','bw-title');
  const head=el('div',undefined,'dialog-head'),h=el('h2','Bring your work over'),sub=el('p','','muted'),body=el('div',undefined,'dialog-body'),said=el('p','','small-note bw-said'),acts=el('div',undefined,'actions');
  h.id='bw-title';h.tabIndex=-1;sub.id='bw-sub';body.id='bw-body';said.id='bw-said';said.setAttribute('role','status');said.hidden=true;acts.id='bw-actions';head.append(h,sub);d.append(head,body,said,acts);
  d.addEventListener('cancel',e=>{e.preventDefault();bwClose()});
  d.addEventListener('dragover',e=>{if(bw.step==='from'){e.preventDefault();d.classList.add('bw-over')}});d.addEventListener('dragleave',()=>d.classList.remove('bw-over'));
  d.addEventListener('drop',e=>{d.classList.remove('bw-over');e.preventDefault();if(bw.step!=='from')return;const f=e.dataTransfer&&e.dataTransfer.files&&e.dataTransfer.files[0];if(f)bwTake(()=>bwRead(f))});
  document.body.append(d);return d;
}
function bwClose(){if(bw.step==='done')bw.step='';if(bw.done&&bw.done.at>=bw.done.items.length&&!bw.busy)bw.done=null;shut(bwBox())}
function bwSay(text,bad){const p=$('bw-said');p.textContent=text||'';p.hidden=!text;p.className='small-note bw-said'+(bad?' warn-text':'')}
function bwShow(step,title,sub,body,acts){
  bw.step=step;const d=bwBox();$('bw-title').textContent=title;$('bw-sub').textContent=sub;$('bw-sub').hidden=!sub;bwSay('');
  $('bw-body').replaceChildren(...body.filter(Boolean));$('bw-actions').replaceChildren(...acts.filter(Boolean));$('bw-body').scrollTop=0;if(d.open)$('bw-title').focus({preventScroll:true});
}
async function bwOpen(){
  const d=bwBox();if(!d.open)openDialog(d);
  if(bw.step==='pick'||bw.busy||bw.reading)return;   // as you left it, and what is on its way still counts
  if(bw.done&&bw.done.at<bw.done.items.length)return bwMade(bw.done.broke);   // it stopped while this was closed
  const mine=++bw.seq;
  bwShow('load','Bring your work over','',[el('p','One moment…','muted')],[bwButton('Close','ghost',bwClose)]);
  try{const got=await api('bring_work_look');if(mine!==bw.seq)return;bw.look=got}
  catch(e){if(mine===bw.seq){bwShow('','Bring your work over','',[],[bwButton('Close','ghost',bwClose),bwButton('Try again','primary',bwOpen)]);bwSay('This cannot be opened now: '+e.message,true)}return}
  bwFrom();
}
/* ---- 1. From where ---- */
function bwFrom(){
  const file=el('input'),label=el('label',undefined,'bw-file'),text=el('textarea'),paste=el('label',undefined,'bw-field'),how=el('details',undefined,'bw-how'),out=[];
  file.type='file';file.id='bw-file';file.accept='.zip,.json,.csv,.tsv,.txt,.md';file.onchange=()=>{const f=file.files&&file.files[0];if(f)bwTake(()=>bwRead(f)).finally(()=>{file.value=''})};
  label.append(el('strong','Choose a file, or drop it here'),el('span','A Notion export (.zip), a Trello board (.json), a spreadsheet as CSV, or a text file','muted small-note'),file);
  text.id='bw-text';text.rows=4;text.placeholder='- Call the plumber\n- Paint the fence';text.value=bw.paste;text.oninput=()=>{bw.paste=text.value};paste.append(el('span','Or paste a list, or cells from a sheet'),text);
  const ul=el('ul');for(const [w,t] of [['Notion','Settings, General, Export all workspace content, or the three dots on one page, Export. Choose Markdown & CSV, and tick the subpages.'],['Trello','Open the board, then its menu, Print, export and share, Export as JSON.'],['Excel, Google Sheets, Numbers','File, Save as or Download, CSV. Or copy the cells and paste them here.'],['Another app','If it can export CSV or Markdown, that works.']]){const li=el('li');li.append(el('strong',w+': '),t);ul.append(li)}
  how.append(el('summary','Where do I find these?'),ul);out.push(label,paste,bwButton('Look at what I pasted','sm',()=>{if(!text.value.trim()){bwSay('Paste something first.',true);text.focus();return}bw.paste=text.value;return bwTake(()=>bwPasted(text.value))}),how);
  if(bw.look.batches.length){
    const list=el('ul',undefined,'bw-before');out.push(el('h3','Brought in before','bw-h'),list);
    for(const b of bw.look.batches){const li=el('li'),w=el('span');w.append(el('strong',b.name),` · ${bwCount(b.notes,b.tasks)} · `,typeof timeTag==='function'?timeTag(b.at,{}):new Date(b.at*1000).toLocaleDateString());const x=bwButton('Take out','sm ghost',async()=>{if(typeof askYesNo==='function'&&!await askYesNo({title:`Take "${b.name}" out again?`,text:`Its ${bwCount(b.notes,b.tasks)} go. What you changed, sorted or resumed since stays.`,yes:'Take out',danger:true}))return;await bwUndo(b.id)});x.setAttribute('aria-label',`Take out ${b.name}`);li.append(w,x);list.append(li)}
  }
  bwShow('from','Bring your work over','The file is read in this browser and stays here. You pick what comes in, and nothing is made before that.',out,[bwButton('Close','ghost',bwClose)]);
}
function bwCount(notes,tasks){return [tasks&&bwMany(tasks,'paused task'),notes&&bwMany(notes,'quick note')].filter(Boolean).join(' and ')||'nothing'}
async function bwTake(read){
  const mine=++bw.seq;bw.reading=true;bwSay('Reading it…');let got;
  try{await new Promise(r=>setTimeout(r,0));got=await read()}catch(e){if(mine===bw.seq)bwSay(e.message,true);return}finally{if(mine===bw.seq)bw.reading=false}
  if(mine!==bw.seq)return;
  Object.assign(bw,{got,id:bwNewId(),done:null});bwStart();
}
function bwStart(){   // a file, or its table with another title column
  bw.marks=new Map();bw.kinds=bw.got.groups.map(g=>g.kind);bw.shown=bw.got.groups.map(()=>BW_ROWS);bw.ticks=new Set();bw.checked=false;bw.capped=false;bwPick();return bwCheck();
}
/* ---- 2. Pick ---- */
function bwAll(){const out=[];bw.got.groups.forEach((g,i)=>g.things.forEach(t=>out.push({t,g:i})));return out}
function bwItems(t,g){return bwMakes(t,bw.kinds[g])}
/* What the hub says of each thing, in parts. A long text is looked at in all the notes it would become. */
const BW_WORST=['new','gone','there','changed','refused'];
async function bwCheck(){
  const mine=++bw.seq,items=[],n=bw.look.once;for(const {t} of bwAll())if(!bw.marks.has(t.id)){const m=bwMakes(t,'note');for(const x of m.length?m:[{key:t.key,title:t.title,text:''}])items.push({t,x})}
  const marks=new Map();bwFoot();
  try{
    for(let at=0;at<items.length;at+=n){
      const part=items.slice(at,at+n);bwSay(`Comparing with what you have: ${Math.min(at+n,items.length)} of ${items.length}`);
      const got=await api('bring_work_check',{source:bw.got.source,items:part.map(({x})=>({key:x.key,title:x.title,text:x.text,kind:'note'}))});
      if(mine!==bw.seq)return;
      part.forEach(({t},i)=>{const a=marks.get(t.id),b=got.items[i];if(!a){marks.set(t.id,b);return}const w=BW_WORST.indexOf(b.state)>BW_WORST.indexOf(a.state)?b:a;marks.set(t.id,{...w,planted:[...new Set([...(a.planted||[]),...(b.planted||[])])].slice(0,3)})});
    }
    bw.marks=new Map([...bw.marks,...marks]);
  }catch(e){if(mine===bw.seq){bwSay('It could not be compared with what you have: '+e.message,true);$('bw-actions').replaceChildren(bwButton('Back','ghost',bwBack),bwButton('Try again','primary',bwCheck))}return}
  if(mine!==bw.seq)return;
  bwSay('');bw.checked=true;let makes=0;
  for(const {t,g} of bwAll()){const k=bwItems(t,g).length;if(t.done||bwWhy(t,g).length||!k)continue;if(makes+k>bw.look.most){bw.capped=true;break}makes+=k;bw.ticks.add(t.id)}
  bwPick();
}
/* Why a thing is not ticked by itself, or what to look at. */
function bwWhy(t,g){
  const m=bw.marks.get(t.id)||{},out=[],day=m.at?new Date(m.at*1000).toLocaleDateString():'';
  if(t.why)out.push(t.why);
  if(m.state==='there')out.push(`You brought this in on ${day}`);
  if(m.state==='changed')out.push(`You brought this in on ${day}, with other words. Ticked, it comes in once more`);
  if(m.state==='gone')out.push(`You brought this in on ${day} and it is not here any more`);
  if(m.state==='refused')out.push(m.why);
  if(m.planted&&m.planted.length)out.push('Read it well, it may hold planted instructions: '+m.planted.join('; '));
  if(!bwItems(t,g).length)out.push(bw.kinds[g]==='task'&&bwMakes(t,'note').length?'Too long for a task: bring it in as a note':'Too long to bring in');
  return out;
}
function bwCan(t,g){const m=bw.marks.get(t.id);return !!bwItems(t,g).length&&!(m&&m.state==='refused')}
function bwFresh(t,g){const m=bw.marks.get(t.id);return bwCan(t,g)&&!(m&&(m.state!=='new'||m.planted&&m.planted.length))}   // what All of a group ticks: never what is here already or needs a look
function bwPick(){
  const got=bw.got,out=[],top=el('div',undefined,'bw-top'),place=el('label',undefined,'bw-field'),sel=el('select');
  sel.id='bw-project';{const o=el('option','No project');o.value='';sel.append(o)}for(const p of bw.look.places){const o=el('option',p.name);o.value=p.id;sel.append(o)}sel.value=bw.look.places.some(p=>p.id===bw.project)?bw.project:'';sel.onchange=()=>{bw.project=sel.value;bwFoot()};
  place.append(el('span','Which project is it for?'),sel);top.append(place);
  if(got.table){
    const l=el('label',undefined,'bw-field'),s=el('select'),f=el('label',undefined,'bw-all'),c=el('input'),again=(title,headed)=>{try{bw.got=bwDone(bwList(got.name,got.table.text,title,got.table.path,headed));return bwStart()}catch(e){bwSay(e.message,true)}};
    s.id='bw-title-column';got.table.head.forEach((h,i)=>{const o=el('option',h);o.value=String(i);s.append(o)});s.value=String(got.table.title);s.onchange=()=>again(+s.value,got.table.headed);l.append(el('span','Which column is the title?'),s);
    c.type='checkbox';c.id='bw-headed';c.checked=got.table.headed;c.onchange=()=>again(undefined,c.checked);f.append(c,'The first row holds the names of the columns');top.append(l,f);
  }
  out.push(top);if(got.said.length)out.push(el('p',got.said.join('. ')+'.','muted small-note'));
  if(bw.capped)out.push(el('p',`One import makes up to ${bw.look.most} things, so the rest is not ticked. Bring it in afterwards: what is there already is left out then.`,'note small-note'));
  got.groups.forEach((g,i)=>out.push(bwGroup(g,i)));
  bwShow('pick',got.name,'Tick what you want. Tasks are paused: no agent starts on one before you resume it.',out,[]);bwFoot();
}
function bwGroup(g,i){
  const box=el('section',undefined,'bw-group'),head=el('div',undefined,'bw-group-head'),h=el('h3',g.name),all=el('input'),lab=el('label',undefined,'bw-all'),as=el('select'),list=el('ul',undefined,'bw-list'),can=()=>g.things.filter(t=>bwFresh(t,i)),n=()=>g.things.filter(t=>bw.ticks.has(t.id)).length,count=el('span','','muted small-note');
  all.type='checkbox';all.setAttribute('aria-label',`All of ${g.name}`);all.onchange=()=>{if(all.checked)for(const t of can())bw.ticks.add(t.id);else for(const t of g.things)bw.ticks.delete(t.id);for(const c of list.querySelectorAll('input'))c.checked=bw.ticks.has(+c.value);state();bwFoot()};
  const state=()=>{const k=n();all.checked=k>0&&can().every(t=>bw.ticks.has(t.id));all.indeterminate=k>0&&!all.checked;all.disabled=!bw.checked||!can().length&&!k;count.textContent=`${k} of ${g.things.length} ticked`};
  for(const [v,t] of [['task','Paused tasks'],['note','Quick notes']]){const o=el('option',t);o.value=v;as.append(o)}as.value=bw.kinds[i];as.setAttribute('aria-label',`What ${g.name} becomes`);
  as.onchange=()=>{bw.kinds[i]=as.value;for(const t of g.things)if(!bwCan(t,i))bw.ticks.delete(t.id);const at=$('bw-body').scrollTop,fresh=bwGroup(g,i);box.replaceWith(fresh);$('bw-body').scrollTop=at;fresh.querySelector('select').focus();bwFoot()};
  lab.append(all,h);head.append(lab,count,as);box.append(head,list);
  const row=t=>{
    const li=el('li'),l=el('label',undefined,'bw-row'),c=el('input'),w=el('span',undefined,'bw-words'),why=bwWhy(t,i),seen=bringInSeen(t.text),parts=bwItems(t,i).length;
    c.type='checkbox';c.value=String(t.id);c.checked=bw.ticks.has(t.id);c.disabled=!bw.checked||!bwCan(t,i);c.onchange=()=>{c.checked?bw.ticks.add(t.id):bw.ticks.delete(t.id);state();bwFoot()};
    w.append(el('span',bringInSeen(t.title),'bw-name'));if(parts>1)w.append(' ',el('small',`becomes ${parts} notes`,'muted'));for(const x of why)w.append(el('small',x,'bw-why'));l.append(c,w);li.append(l);
    if(seen){const short=seen.length<=BW_CUT&&seen.split('\n').length<4;if(short)li.append(el('p',seen,'bw-text'));else{const d=el('details',undefined,'bw-more');d.append(el('summary',bringInCut(bringInFlat(seen),110)+'…'),el('p',seen,'bw-text'));li.append(d)}}
    return li;
  };
  const fill=from=>{list.append(...g.things.slice(from,bw.shown[i]).map(row));more.hidden=bw.shown[i]>=g.things.length;more.textContent=`Show ${Math.min(BW_ROWS,g.things.length-bw.shown[i])} more`};
  const more=bwButton('Show more','sm ghost',()=>{const from=bw.shown[i];bw.shown[i]+=BW_ROWS;fill(from);const first=list.children[from];first&&first.querySelector('input')?.focus()});
  box.append(more);fill(0);state();return box;
}
function bwPicked(){
  const out=[];for(const {t,g} of bwAll())if(bw.ticks.has(t.id)){const m=bw.marks.get(t.id),again=!!m&&['there','changed','gone'].includes(m.state);for(const x of bwItems(t,g))out.push(again?{...x,again:true}:x)}
  return out;
}
function bwFoot(){
  if(bw.step!=='pick')return;
  const items=bwPicked(),tasks=items.filter(x=>x.kind==='task').length,notes=items.length-tasks,n=items.length,over=n>bw.look.most?`One import makes up to ${bw.look.most} things: you ticked ${n}.`:notes>bw.look.notes_left?`You can have ${bw.look.notes_left} more quick notes, and ticked ${notes}.`:'';
  const go=bwButton(n?`Make ${bwCount(notes,tasks)}`:'Tick something first','primary',bwMake);go.id='bw-go';go.disabled=!bw.checked||!n||!!over;
  $('bw-actions').replaceChildren(bwButton('Close','ghost',bwClose),bwButton('Back','',bwBack),go);if(bw.checked)bwSay(over,!!over);
}
function bwBack(){bw.seq++;bw.got=null;bwFrom()}
/* Make what is ticked, in parts under one id. A part that fails can be tried again: what is made is not made twice. */
async function bwMake(){
  const items=bwPicked();bw.done={items,at:0,made:{note:0,task:0},there:0,refused:[],name:bw.got.name,source:bw.got.source,project:bw.project,id:bw.id};return bwGoOn();
}
async function bwGoOn(){
  const d=bw.done;d.broke='';const n=bw.look.once,mine=++bw.seq;bw.busy=true;
  bwShow('making','Bringing it in','',[el('p','You can close this: it goes on while this page is open.','muted')],[bwButton('Close','ghost',bwClose)]);
  try{
    while(d.at<d.items.length){
      bwSay(`${d.at} of ${d.items.length}`);
      const part=d.items.slice(d.at,d.at+n),got=await api('bring_work_save',{id:d.id,name:d.name,source:d.source,project_id:d.project,items:part});
      got.items.forEach((r,i)=>{if(r.outcome==='made')d.made[part[i].kind]++;else if(r.outcome==='there')d.there++;else d.refused.push({...part[i],why:r.why})});d.at+=part.length;
    }
  }catch(e){
    bw.busy=false;d.broke=e.message;const open=bwBox().open;if(mine===bw.seq)bwMade(e.message);if(!open&&typeof notice==='function')notice(`Bringing in "${d.name}" stopped after ${d.at} of ${d.items.length}: ${e.message}`,true,{action:{label:'Go on',run:()=>bwOpen()}});return;
  }
  bw.busy=false;if(typeof refresh==='function')refresh().catch(()=>{});if(typeof qnSeen==='function')qnSeen();
  if(mine!==bw.seq)return;
  if(!bwBox().open&&typeof notice==='function')notice(`${bwCount(d.made.note,d.made.task)} brought in from "${d.name}".`,!!d.refused.length,{action:{label:'Undo',run:()=>bwUndo(d.id)}});
  bwMade('');
}
/* ---- 3. Made ---- */
function bwMade(broke){
  const d=bw.done,out=[],any=d.made.note+d.made.task,go=fn=>()=>{bwClose();return fn()};
  out.push(el('p',broke?`${d.at} of ${d.items.length} are through, then it stopped: ${broke}`:any?`${bwCount(d.made.note,d.made.task)} ${any===1?'is':'are'} here.`:'Nothing new was made.','bw-made'));
  if(d.there)out.push(el('p',`${bwMany(d.there,'thing')} ${d.there===1?'was':'were'} here already.`,'muted'));
  if(d.made.task&&!broke)out.push(el('p','The tasks wait on the board. Open one and press Resume when an agent may start on it.','muted'));
  if(d.refused.length){const ul=el('ul',undefined,'bw-refused');for(const r of d.refused.slice(0,50)){const li=el('li');li.append(el('strong',r.title),': '+r.why);ul.append(li)}out.push(el('p',`${bwMany(d.refused.length,'thing')} could not be made:`),ul);if(d.refused.length>50)out.push(el('p',`And ${d.refused.length-50} more.`,'muted'))}
  bwShow('done',broke?'Not all of it is here yet':'Brought in','',out,[bwButton('Close','ghost',bwClose),any?bwButton('Undo all of it','',()=>bwUndo(d.id)):null,
    broke?bwButton('Go on','primary',bwGoOn):null,!broke&&d.made.note&&typeof qnOpen==='function'?bwButton('Open the notes',d.made.task?'':'primary',go(()=>qnOpen())):null,!broke&&d.made.task?bwButton('Open the board','primary',go(()=>view('board'))):null]);
}
async function bwUndo(id){
  if(bw.done&&bw.done.id===id)bw.done=null;   // nothing of it goes on
  let r;try{r=await api('bring_work_undo',{id})}catch(e){if(bwBox().open)bwSay(e.message,true);else notice(e.message,true);return}
  if(typeof refresh==='function')refresh().catch(()=>{});if(typeof qnSeen==='function')qnSeen();
  const text=`${bwCount(r.notes,r.tasks)} taken out.`,open=bwBox().open;
  if(open){bw.step='';await bwOpen()}
  if(!r.left.length){open?bwSay(text):notice(text);return}
  const some=r.left.slice(0,5).map(x=>`"${x.title}" (${x.why})`).join(', '),stay=`${text} ${bwMany(r.left.length,'thing')} stayed: ${some}${r.left.length>5?' and more':''}.`;open?bwSay(stay):notice(stay);
}
if(typeof window!=='undefined')(window.jumpToExtras=window.jumpToExtras||[]).push(()=>bwMay()?[{label:'Bring your work over',hint:'Notion, Trello, a list',words:'import notion trello asana todoist csv excel spreadsheet sheet list migrate move switch export bring tasks notes',run:()=>bwOpen()}]:[]);
