/* Write it up (hub 1.297.0; hubstore/write_ups.py, hubweb/write_ops.py, docs/write-it-up.md), a tool of the project (static/js/project-tools.js, Look and share).
   Lines for a CV, a page for a portfolio, a status update, a handover, or what to say about it, from the project's real history.
   - First the facts, found by the hub without a model, each with a tick. The page sends the ids of the ticked ones, never words; the fact about agents
     always goes along.
   - Write is a press of its own that names who writes and whose plan that uses. Copy for any chat and the facts as a file need no writer.
   - A draft comes back in sentences with the numbers of their facts; one without a number says so. It can be edited, copied, downloaded and saved into the
     project as docs/write-ups/<kind>.md, an ordinary save.
   What must hold here: an answer that comes late never draws over newer choices or another project (s.seq); a draft that is being written is asked for only
   while this is open. Everything is set as text. Every top-level name starts with wu. */
const WU_SOON=2500,WU_LATER=8000,WU_ROWS=12,wuKept=new Map(),wuTyped=new Map();   // wuTyped: draft id -> your wording that is not kept yet, for as long as the page is open
const WU_SINCE=[['','From the start'],['7','The last 7 days'],['30','The last 30 days'],['90','The last 90 days'],['day','Since a day'],['revision','Since a revision']];
function wuMay(){return typeof portalMay!=='function'||portalMay('write_up_look')}
function wuButton(text,cls,fn){const b=el('button',text,cls||'sm');b.type='button';b.onclick=busyHandler(b,fn);return b}
function wuZone(){return {tz:typeof laterZone==='function'?laterZone():'',utc_offset:-new Date().getTimezoneOffset()}}   // 1.312.6: the days in the facts are your days
function wuDay(t){const d=new Date(t);return `${d.getFullYear()}-${String(d.getMonth()+1).padStart(2,'0')}-${String(d.getDate()).padStart(2,'0')}`}
/** What the hub takes as since: '' , a day or a revision; null while the field beside it is empty. */
function wuSince(s){
  if(s.since==='day')return /^\d{4}-\d{2}-\d{2}$/.test(s.day)?s.day:null;
  if(s.since==='revision')return /^\d{1,9}$/.test(s.revision)?s.revision:null;
  return s.since?wuDay(Date.now()-s.since*864e5):'';
}
async function wuInto(box,project){
  const s={project,seq:0,look:null,open:'',timer:0,picked:new Map(),...(wuKept.get(project)||{kind:'cv',whom:'',length:'short',since:'',day:'',revision:'',writer:''})};box._wu=s;
  s.keep=()=>wuKept.set(project,{kind:s.kind,whom:s.whom,length:s.length,since:s.since,day:s.day,revision:s.revision,writer:s.writer});
  s.box=box;await wuFacts(s);
}
function wuHere(s){return s.box._wu===s&&s.box.isConnected!==false&&(!$('ptool-dialog')||$('ptool-dialog').open)}
/* ---- The choices and the facts ---- */
async function wuFacts(s,focus){
  const seq=++s.seq,since=wuSince(s);clearTimeout(s.timer);s.open='';s.keep();
  if(since===null){if(s.look)wuDraw(s,focus,s.since==='day'?'Pick the day.':'Type the number of the revision.');return}
  let got;
  try{got=await api('write_up_look',{project_id:s.project,kind:s.kind,since,...wuZone()})}
  catch(e){if(seq!==s.seq||!s.look)throw e;wuDraw(s,focus,e.message);return}
  if(seq!==s.seq||s.box._wu!==s)return;
  s.look=got;const was=s.picked.get(s.kind);   // what was ticked by hand for this kind stays, as far as it is still there
  s.on=new Set(got.facts.filter(f=>f.fixed||(was&&was.has(f.id)?was.get(f.id):f.on)).map(f=>f.id));
  wuDraw(s,focus);
}
function wuField(label,input){const l=el('label',undefined,'wu-field');l.append(el('span',label),input);return l}
function wuSelect(rows,value,fn,id){const n=el('select');n.id=id;for(const [v,t] of rows){const o=el('option',t);o.value=v;n.append(o)}n.value=value;n.onchange=run(()=>fn(n.value));return n}
function wuDraw(s,focus,problem){
  const g=s.look,out=[],top=el('div',undefined,'wu-top');
  top.append(wuField('What',wuSelect(g.kinds.map(k=>[k.id,k.title]),s.kind,v=>{s.kind=v;if(v==='status'&&!s.since)s.since='30';return wuFacts(s,'wu-kind')},'wu-kind')));
  const whom=el('input');whom.id='wu-whom';whom.maxLength=200;whom.value=s.whom;whom.placeholder='Optional, such as a small bank';whom.autocomplete='off';whom.oninput=()=>{s.whom=whom.value;s.keep()};top.append(wuField('For whom',whom));
  top.append(wuField('Length',wuSelect([['short','Short'],['full','Full']],s.length,v=>{s.length=v;s.keep()},'wu-length')),wuField('Time',wuSelect(WU_SINCE,s.since,v=>{s.since=v;return wuFacts(s,'wu-since')},'wu-since')));
  if(s.since==='day'||s.since==='revision'){
    const n=el('input'),key=s.since;n.id='wu-from';n.type=key==='day'?'date':'number';if(key==='revision')n.min='1';n.value=s[key];n.onchange=run(()=>{s[key]=n.value;return wuFacts(s,'wu-from')});top.append(wuField(key==='day'?'Day':'Revision',n));
  }
  out.push(top);
  if(problem){const p=el('p',problem,'note small-note');p.setAttribute('role','alert');out.push(p)}
  const count=el('p','','muted small-note');count.setAttribute('role','status');
  const say=()=>{count.textContent=`${s.on.size} of ${g.facts.length} go along.`+(s.on.size>g.most?` At most ${g.most}: untick some.`:'')};
  out.push(el('h3','The facts','wu-h'),el('p','Found by the hub without a model. Untick what should stay out.','muted small-note'),count);
  for(const group of g.groups){
    const facts=g.facts.filter(f=>f.group===group.id);if(!facts.length)continue;
    const d=el('details',undefined,'wu-group'),sum=el('summary'),n=el('span','','muted'),list=el('ul',undefined,'wu-facts');d.open=facts.length<=WU_ROWS;d.dataset.group=group.id;
    const sums=()=>{n.textContent=` ${facts.filter(f=>s.on.has(f.id)).length} of ${facts.length}`;say()};
    sum.append(el('strong',group.title),n);d.append(sum);
    const boxes=[];
    for(const f of facts){
      const li=el('li'),l=el('label'),c=el('input'),t=el('span',f.text);c.type='checkbox';c.checked=s.on.has(f.id);c.disabled=f.fixed;boxes.push([c,f]);
      c.onchange=()=>{s.on[c.checked?'add':'delete'](f.id);if(!s.picked.has(s.kind))s.picked.set(s.kind,new Map());s.picked.get(s.kind).set(f.id,c.checked);sums()};
      if(f.fixed)t.append(el('small',' Always goes along','muted'));else if(f.at)t.append(' ',el('small',typeof fmtDate==='function'?fmtDate(f.at):new Date(f.at*1000).toLocaleDateString(),'muted'));
      l.append(c,t);li.append(l);list.append(li);
    }
    if(facts.filter(f=>!f.fixed).length>3){
      const row=el('div',undefined,'actions start wu-all');
      for(const [label,on] of [['Tick all',true],['Untick all',false]]){const b=el('button',label,'sm ghost');b.type='button';b.setAttribute('aria-label',`${label}: ${group.title}`);b.onclick=()=>{for(const [c,f] of boxes)if(!f.fixed&&c.checked!==on){c.checked=on;c.onchange()}};row.append(b)}
      d.append(row);
    }
    d.append(list);sums();out.push(d);
  }
  const left=[g.left.secret&&`${countNoun(g.left.secret,'text')} ${g.left.secret===1?'looks':'look'} like a secret and ${g.left.secret===1?'is':'are'} left out.`,g.left.saves&&`${countNoun(g.left.saves,'more save')} ${g.left.saves===1?'is':'are'} not listed.`].filter(Boolean).join(' ');
  if(left)out.push(el('p',left,'muted small-note'));
  // Who writes: a press of its own, which says whose plan it uses. Without a writer the text for any chat is the way.
  const acts=el('div',undefined,'wu-go'),ws=g.writers,ask=()=>({project_id:s.project,kind:s.kind,picked:[...s.on],for_whom:s.whom,length:s.length,since:wuSince(s)||'',...wuZone()});
  const can=()=>{if(problem)throw Error(problem);if(s.on.size>g.most)throw Error(`At most ${g.most} facts go along: untick some.`)};
  if(ws.length){
    if(!ws.some(w=>w.id===s.writer))s.writer=ws[0].id;
    acts.append(wuField('Who writes',wuSelect(ws.map(w=>[w.id,w.label]),s.writer,v=>{s.writer=v;s.keep()},'wu-writer')),wuButton('Write','primary',async()=>{
      can();const w=ws.find(x=>x.id===s.writer),seq=++s.seq,d=await api('write_up_write',{...ask(),writer:{computer:w.computer,agent:w.agent,model:w.model}});if(seq!==s.seq||!wuHere(s))return;wuShow(s,d,true)}));
  }
  const copy=wuButton('Copy for any chat',ws.length?'sm':'primary',async()=>{can();const r=await api('write_up_text',ask());await wuCopy(r.text);notice('Copied: the facts and what to make of them. Paste it into any chat.')});
  acts.append(copy,wuButton('Download the facts','sm',async()=>{can();const r=await api('write_up_text',{...ask(),form:'sheet'});wuDownload('facts.md',r.text)}));
  out.push(acts);
  if(!ws.length)out.push(el('p','No computer of yours can write a text now, or the project\'s rules keep it from them. Copy for any chat works without one.','muted small-note'));
  if(g.drafts.length){
    out.push(el('h3','Your drafts','wu-h'));const list=el('div',undefined,'rows');
    for(const d of g.drafts){
      const row=el('div',undefined,'token-row'),t=el('div'),line=el('p'),b=wuButton('Open','sm',()=>wuOpen(s,d.id));line.append(el('strong',d.title),' · ',timeEl(d.at));b.setAttribute('aria-label',`Open the draft ${d.title}`);
      t.append(line,el('p',[d.for_whom&&'For '+d.for_whom,{written:d.edited?'edited by you':'',writing:'being written',stopped:'stopped',failed:'did not work out'}[d.state]].filter(Boolean).join(' · '),'muted small-note'));row.append(t,b);list.append(row);
    }
    out.push(list);
  }
  s.box.replaceChildren(...out);say();if(focus&&$(focus))$(focus).focus({preventScroll:true});
}
async function wuCopy(text){if(!await copyText(text))throw Error('This browser did not let the page copy. Use Download instead.')}   // static/js/copy.js
function wuDownload(name,text){
  const url=URL.createObjectURL(new Blob([text],{type:'text/markdown;charset=utf-8'})),a=el('a');a.href=url;a.download=name;document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),60000);
}
/* ---- One draft ---- */
async function wuOpen(s,id){const seq=++s.seq,d=await api('write_up_get',{id});if(seq===s.seq&&wuHere(s))wuShow(s,d,true)}
function wuAgain(s,d,n){   // ask again while it is being written, slower after a minute, and only while somebody looks
  clearTimeout(s.timer);
  s.timer=setTimeout(async()=>{
    if(!wuHere(s)||s.open!==d.id)return;
    if(document.hidden)return wuAgain(s,d,n);
    const got=await api('write_up_get',{id:d.id}).catch(()=>null);
    if(!wuHere(s)||s.open!==d.id)return;
    if(got&&(got.state!==d.state||got.why!==d.why||!['waiting','working'].includes(got.state)))wuShow(s,got);else wuAgain(s,d,n+1);
  },n<24?WU_SOON:WU_LATER);
}
function wuShow(s,d,focus){
  clearTimeout(s.timer);s.open=d.id;const busy=d.state==='waiting'||d.state==='working',out=[],head=el('h3',d.title+(d.for_whom?`, for ${d.for_whom}`:''),'wu-h');head.tabIndex=-1;
  const back=wuButton('Back to the facts','sm ghost',()=>wuFacts(s,'wu-kind'));out.push(back,head);
  const said=el('p','',d.state==='failed'?'note small-note':'muted small-note');said.setAttribute('role','status');out.push(said);
  const forget=wuButton('Delete','sm danger',async()=>{if(!await askYesNo({title:'Delete this draft?',text:'The project itself stays as it is.',yes:'Delete draft',danger:true}))return;await api('write_up_forget',{id:d.id});wuTyped.delete(d.id);await wuFacts(s,'wu-kind')});
  if(d.state!=='written'){
    said.textContent=d.state==='waiting'?`Waiting for ${d.writer} to take it. ${d.why||''}`.trim():d.state==='working'?`${d.writer} is writing.`:d.state==='stopped'?'Stopped.':'It did not work out: '+(d.why||'no reason was given')+'.';
    const acts=el('div',undefined,'actions start');acts.append(busy?wuButton('Stop','sm',async()=>{wuShow(s,await api('write_up_stop',{id:d.id}))}):forget);out.push(acts);
    s.box.replaceChildren(...out);if(focus)head.focus({preventScroll:true});if(busy)wuAgain(s,d,0);return;
  }
  const bare=d.parts.reduce((n,p)=>n+p.says.filter(x=>x.plain).length,0),facts=el('details',undefined,'wu-group'),list=el('ol',undefined,'wu-sources'),rows=new Map();
  said.textContent=`Written by ${d.writer}${d.edited?', changed by you':''}. Read it before you use it.`+(bare?` ${countNoun(bare,'sentence')} ${bare===1?'names':'name'} no fact: check ${bare===1?'it':'them'}.`:'')+(d.left?` ${countNoun(d.left,'fact')} did not fit.`:'');
  for(const f of d.facts){
    const li=el('li');li.value=f.n;li.tabIndex=-1;li.append(el('span',f.text));rows.set(f.n,li);list.append(li);
    if(f.revision||f.task)li.append(' ',wuButton(f.task?'Open the task':'Open revision','sm ghost',async()=>{shut($('ptool-dialog'));if(f.task)await boardOpen(f.task);else await openProject(d.project,f.revision)}));
  }
  facts.append(el('summary',`The ${countNoun(d.facts.length,'fact')} it was written from`),list);
  const text=el('div',undefined,'wu-text');let ul=null;
  for(const p of d.parts){
    const n=el(p.head?'h4':p.item?'li':'p');
    p.says.forEach((x,i)=>{
      const say=el('span',(i?' ':'')+x.text,x.plain?'wu-plain':'');n.append(say);
      for(const k of x.n){const b=el('button',String(k),'askhub-ref');b.type='button';b.setAttribute('aria-label',`Fact ${k}`);const f=d.facts.find(y=>y.n===k);if(f)b.title=f.text;b.onclick=()=>{facts.open=true;for(const r of rows.values())r.classList.remove('is-lit');const li=rows.get(k);if(li){li.classList.add('is-lit');li.focus();li.scrollIntoView({block:'nearest'})}};n.append(b)}
      if(x.plain)n.append(el('small','no fact','askhub-mark'));
    });
    if(p.item){if(!ul){ul=el('ul');text.append(ul)}ul.append(n)}else{ul=null;text.append(n)}
  }
  const acts=el('div',undefined,'actions start wu-acts'),edit=wuButton('Edit','sm',async()=>wuEdit(s,d,text,acts,facts));
  acts.append(wuButton('Copy','primary sm',async()=>{await wuCopy(d.plain);notice('Copied, without the numbers.')}),edit,wuButton('Download','sm',async()=>wuDownload(d.kind+'.md',d.plain)),wuButton('Save in the project','sm',()=>wuSave(s,d)),forget);
  out.push(text,acts,...(d.facts.length?[facts]:[]));s.box.replaceChildren(...out);if(focus)head.focus({preventScroll:true});
  if(wuTyped.has(d.id))wuEdit(s,d,text,acts,facts);   // you left while changing it: your words are still there
}
function wuEdit(s,d,text,acts,facts){
  const form=el('form',undefined,'wu-edit'),l=el('label'),t=el('textarea'),go=el('button','Keep','primary sm'),no=el('button','Cancel','sm ghost'),row=el('div',undefined,'actions start');
  t.value=wuTyped.has(d.id)?wuTyped.get(d.id):d.text;t.oninput=()=>{if(t.value===d.text)wuTyped.delete(d.id);else wuTyped.set(d.id,t.value)};t.rows=16;t.maxLength=20000;t.spellcheck=true;l.append(el('span','The draft as Markdown. The numbers name the facts; they are left out when you copy, download or save it.','small-note'),t);go.type='submit';no.type='button';no.onclick=()=>{wuTyped.delete(d.id);wuShow(s,d,true)};
  row.append(go,no);form.append(l,row);
  form.onsubmit=e=>{if(e&&e.preventDefault)e.preventDefault();return run(()=>withBusy(go,async()=>{const got=await api('write_up_edit',{id:d.id,text:t.value});wuTyped.delete(d.id);if(wuHere(s)&&s.open===d.id)wuShow(s,got,true)}))()};
  text.hidden=acts.hidden=facts.hidden=true;text.after(form);t.focus();
}
async function wuSave(s,d){
  const path=`docs/write-ups/${d.kind}.md`,a=await edAccess(s.project,true);
  if(!a.may_edit||a.archived)throw Error(a.archived?'This project is archived: bring it back first.':a.why||'You may not save files in this project.');
  const p=await api('get_project',{project_id:s.project,history:false}),there=!!(p.manifest||{})[path];
  if(!await askYesNo({title:there?'Replace the write-up in the project?':'Save it in the project?',text:`It is saved as ${path}. Whoever reads the project reads it.${there?' The one that is there stays in the history.':''}`,yes:there?'Replace':'Save'}))return;
  const edits=[{path,content:d.plain.replace(/\s*$/,'')+'\n'}],summary=`Write-up: ${d.title}`,base=p.revision;
  if(a.review==='propose'){await api('propose_change',{project_id:s.project,base_revision:base,title:summary,edits,body:'From Write it up in the portal.'});notice('Sent for review. It lands when the owner or a maintainer approves it in Approvals.');return}
  const id=new Uint8Array(8);crypto.getRandomValues(id);
  const r=await api('patch_files',{project_id:s.project,base_revision:base,summary,edits,merge:!there,device:'Portal',event_id:'portal-write-up-'+[...id].map(b=>b.toString(16).padStart(2,'0')).join('')});
  notice(`Saved ${path} as revision ${r.revision}.`);if(typeof projectReload==='function')await projectReload(s.project);
}
window.jumpToExtras=window.jumpToExtras||[];
window.jumpToExtras.push(()=>wuMay()?[{label:'Write it up: a CV, a portfolio, a status update, a handover',hint:'Project',words:'resume cv portfolio status report update handover write-up summary interview questions talk about project',run:run(async()=>{
  if(current&&currentView==='detail'&&typeof ptOpen==='function')return ptOpen('writeup');
  view('projects');notice('Open the project, then Tools, Write it up.');
})}]:[]);
