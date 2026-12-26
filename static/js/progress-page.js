/* Show progress to someone (hub 1.260.0; hubstore/progress_pages.py, hubweb/progress_ops.py, hubweb/progress_web.py, docs/progress-page.md): a read-only page
   for someone without an account, with words an owner writes and steps whose state keeps itself up to date. In a project's Settings tab under Share links,
   in the project's Tools, and as rows in Settings, Security, Pages people outside can open. None until an owner makes one; the hub tells nobody about it.
   Every top-level name starts with progress, PROGRESS or renderProgress. Nothing here uses innerHTML. */
const PROGRESS_DAYS=[[30,'30 days'],[90,'90 days'],[365,'1 year'],[0,'Never']];
const PROGRESS_HAND=[['todo','Not started'],['doing','In progress'],['you','Waits for whoever reads it'],['other','Waits for somebody else'],['done','Done']];
const PROGRESS_WAITS=[['you','Waits for whoever reads it'],['other','Waits for somebody else']];
const PROGRESS_SHOWS={todo:'Not started',doing:'In progress',done:'Done',you:'Waits for whoever reads it',other:'Waits for somebody else'};
let progressN=0;
function progressMay(op,w){return typeof portalMay!=='function'||portalMay(op,w)}
function progressButton(text,cls,fn){const b=el('button',text,(cls?cls+' ':'')+'sm');b.type='button';b.onclick=busyHandler(b,fn);return b}
function progressSelect(list,value,label){const s=el('select',undefined,'sm');for(const [v,t] of list){const o=el('option',t);o.value=String(v);o.selected=String(v)===String(value);s.append(o)}s.value=String(value);if(label)s.setAttribute('aria-label',label);return s}
function progressField(text,control,hint){
  const l=el('label',text);l.append(control);if(!hint)return l;
  const h=el('small',hint,'muted');h.id='progress-hint-'+ ++progressN;control.setAttribute('aria-describedby',h.id);l.append(h);return l;
}
function progressArea(rows,max,value=''){const t=document.createElement('textarea');t.rows=rows;t.maxLength=max;t.value=value;return t}
function progressLine(max,value=''){const i=document.createElement('input');i.type='text';i.autocomplete='off';i.maxLength=max;i.value=value;return i}
function progressState(p){
  if(p.state==='off')return 'turned off'+(p.off_by?' by '+p.off_by:'');
  if(p.state==='ended')return 'ended '+fmtDate(p.expires);
  return p.expires?'on until '+fmtDate(p.expires):'on, no end date';
}
function progressShown(path,note){
  const url=location.origin+location.pathname.replace(/\/[^/]*$/,'')+'/'+path,box=el('div',undefined,'key-hygiene-shown'),pre=el('pre',url,'admins-code'),copy=el('button','Copy','sm');
  pre.tabIndex=0;pre.setAttribute('aria-label','The address of the page');copy.type='button';
  copy.onclick=run(async()=>{if(await copyText(url))notice('Address copied.');else{pre.focus();notice('This browser does not let the portal copy. Mark the address and copy it by hand.',true)}});
  box.append(el('p',note||'Anyone who has the address can read the page. The hub can\'t tell who did. It sends the address to nobody: that is up to you.','small-note'),pre,copy);return box;
}
/* Words that name something of this hub are asked about before anybody outside can read them. null: no, don't. Else whether they may stay. */
async function progressAsk(args){
  const {asks}=await api('progress_preview',args);if(!asks.length)return false;
  return await askYesNo({title:'Leave these names on the page?',lines:asks,text:'Everybody with the address reads them.',yes:'Leave them'})?true:null;
}
/* What the visitor gets, with the page's own style, apart from the portal's (a shadow root; the style is handed over as an object, never as markup). */
async function progressLook(args,about){
  const {html}=await api('progress_preview',args),doc=new DOMParser().parseFromString(html,'text/html'),css=doc.querySelector('style').textContent;
  let d=$('progress-look');
  if(!d){
    d=el('dialog',undefined,'wide');d.id='progress-look';d.setAttribute('aria-labelledby','progress-look-title');
    const head=el('div',undefined,'dialog-head'),t=el('h2','What they see'),acts=el('div',undefined,'actions'),x=el('button','Close','sm');t.id='progress-look-title';x.type='button';x.onclick=()=>shut(d);
    head.append(t,el('p','','muted'));const body=el('div',undefined,'dialog-body');acts.append(x);d.append(head,body,acts);d.addEventListener('cancel',e=>{e.preventDefault();shut(d)});document.body.append(d);
  }
  d.querySelector('.dialog-head p').textContent=about;
  const host=el('div',undefined,'progress-look'),main=document.importNode(doc.querySelector('main'),true);
  if(host.attachShadow&&typeof CSSStyleSheet==='function'&&'adoptedStyleSheets' in document){
    const sheet=new CSSStyleSheet(),root=host.attachShadow({mode:'open'});sheet.replaceSync(css.replace(/:root/g,':host').replace(/(^|[}\s])body\{/g,'$1:host{'));root.adoptedStyleSheets=[sheet];root.append(main);
  }else host.append(main);
  d.querySelector('.dialog-body').replaceChildren(host);openDialog(d);
}
/* ---- one page's row ---- */
function progressRow(p,g,w,box,again,place){
  const row=el('div',undefined,'token-row'),info=el('span',undefined,'row-info'),acts=el('span',undefined,'row-actions'),shown=el('div'),wrap=el('div',undefined,'progress-row'),name=p.label?p.title+', for '+p.label:p.title;
  const bits=[progressState(p),p.total?`${p.done} of ${countNoun(p.total,'step')} done`:'no steps',p.views?`opened ${countNoun(p.views,'time')}, last ${ago(p.last_view)}`:'not opened yet','made '+ago(p.made)+(p.by?' by '+p.by:'')];
  info.append(el('strong',(place&&p.project_name?p.project_name+': ':'')+name),el('small',' '+bits.join(' · '),'muted'));
  const act=(op,text,cls,fn)=>{if(progressMay(op,w)){const b=progressButton(text,cls,fn);b.setAttribute('aria-label',text+': '+name);acts.append(b)}};
  const mine=progressMay('progress_set',w)&&!!p.steps,notes=!place&&mine&&box._pg?.notes;   // notes: the half-written ones, kept while the rows are drawn anew
  if(p.can_copy&&p.state!=='ended')act('progress_copy','Copy link','',async()=>{const r=await api('progress_copy',{id:p.id});shown.replaceChildren(progressShown(r.path,r.state==='on'?'':'This page is turned off: it opens nothing until it is turned on again.'))});
  if(mine&&!place){
    act('progress_note','Write a note','',async()=>{shown.replaceChildren(progressNotes(p,g,again,notes));shown.querySelector('textarea').focus()});
    act('progress_set','Change','',async()=>progressFormOpen(box,g,p));
    act('progress_preview','Look at it','',()=>progressLook({id:p.id},'What anybody with the address reads now.'));
    act('progress_renew','New address','',async()=>{
      if(!await askYesNo({title:'Make a new address?',text:'The old one opens nothing from then on. Whoever should still read the page needs the new one from you.',yes:'Make a new address'}))return;
      const r=await api('progress_renew',{id:p.id});progressKeep(box,p.project,r.path,'The new address. The old one opens nothing now. Anyone who has this one can read the page.');await again();
    });
  }
  if(p.state==='on')act('progress_off','Turn off','',async()=>{await api('progress_off',{id:p.id});await again();notice('The page is off. Its address opens nothing now.')});
  if(p.state==='off')act('progress_set','Turn on','',async()=>{await api('progress_set',{id:p.id,on:true});await again();notice('The page is on again.')});
  if(p.state==='ended'&&progressMay('progress_set',w)){
    const days=progressSelect(PROGRESS_DAYS.filter(d=>d[0]).map(([v,t])=>[v,'For '+t]),90,'New end');acts.append(days);
    act('progress_set','Start again','',async()=>{await api('progress_set',{id:p.id,expires_days:Number(days.value),on:true});await again();notice('The page works again.')});
  }
  act('progress_remove','Remove','danger-ghost',async()=>{
    if(!await askYesNo({title:`Remove the page "${p.title}"?`,text:'Its address stops for good, and its steps and notes go too.',yes:'Remove page',danger:true}))return;
    await api('progress_remove',{id:p.id});await again();notice('Page removed.');
  });
  row.append(info,acts);wrap.append(row);
  if(mine&&!place){
    if(p.new){const n=el('p',`${countNoun(p.new,'new item')} on the board since you chose the steps. `,'small-note'),b=el('button','Add some?','link-button');b.type='button';b.onclick=()=>progressFormOpen(box,g,p);n.append(b);wrap.append(n)}
    if(p.left_out)wrap.append(el('p',`${p.left_out===1?'One step was':p.left_out+' steps were'} cancelled or removed since, so the page left ${p.left_out===1?'it':'them'} out.`,'small-note'));
    if(p.stale&&p.state==='on')wrap.append(el('p','The page last changed on '+fmtDate(p.updated)+'.','small-note'));
    if(p.archived)wrap.append(el('p','This project is archived. The page still opens.','small-note'));
  }
  if(notes&&notes[p.id]){if(notes[p.id].text.value.trim())shown.append(progressNotes(p,g,again,notes));else delete notes[p.id]}
  wrap.append(shown);return wrap;
}
/* ---- notes ---- */
function progressNotes(p,g,again,kept={}){   // kept: by page, the box somebody writes in and the note it changes ('' a new one)
  const draft=kept[p.id]||(kept[p.id]={text:progressArea(4,g.limits.note),old:''}),box=el('div',undefined,'progress-notes'),text=draft.text,list=el('div',undefined,'rows');
  if(draft.old&&!p.notes.some(n=>n.id===draft.old))draft.old='';
  const send=async()=>{
    const words=text.value.trim();if(!words){text.focus();throw Error('Write a few sentences first.')}
    if(!p.notes.length&&!await askYesNo({title:'Put this on the page?',text:'Everybody with the address reads this.',yes:'Put it on the page'}))return;
    const ok=await progressAsk({id:p.id,note:words});if(ok===null)return;
    const old=draft.old;await api('progress_note',{id:p.id,words,note:old,names_ok:ok});if(text.value.trim()===words)delete kept[p.id];await again();notice(old?'The note is changed.':'The note is on the page.');
  };
  const put=progressButton(draft.old?'Save the note':'Put it on the page','primary',send);
  for(const n of p.notes){
    const r=el('div',undefined,'token-row'),i=el('span',undefined,'row-info'),a=el('span',undefined,'row-actions');i.append(el('small',fmtDate(n.at),'muted'),el('div',n.words,'progress-said'));
    a.append(progressButton('Change','',async()=>{draft.old=n.id;text.value=n.words;put.textContent='Save the note';text.focus()}),progressButton('Take away','danger-ghost',async()=>{
      if(!await askYesNo({title:'Take this note off the page?',text:'Whoever read it already has read it.',yes:'Take it off',danger:true}))return;
      await api('progress_note',{id:p.id,note:n.id});await again();notice('The note is off the page.');
    }));r.append(i,a);list.append(r);
  }
  box.append(progressField('Where it stands',text,'A few sentences. The newest note stands on top, with its day.'),put,progressButton('Look at it','',()=>progressLook({id:p.id,...(draft.old||!text.value.trim()?{}:{note:text.value})},draft.old?'The page now. Your change is not on it yet.':'The page with this note. Nothing is kept yet.')),list);
  return box;
}
/* ---- the form: a new page, or one that is changed ---- */
function progressSteps(g,page){
  const lim=g.limits,all=[],list=el('ol',undefined,'progress-steps'),said=el('p','','sr-only'),empty=el('p','No steps yet. Tick what this page should show, or add one of your own.','muted small-note'),picks=new Map();said.setAttribute('role','status');
  const same=(a,b)=>a.kind===b.kind&&a.ref===b.ref,name=s=>s.words.value.trim()||s.title||'this step';
  const drawn=()=>{empty.hidden=!!all.length;all.forEach((s,i)=>{s.up.disabled=!i;s.down.disabled=i===all.length-1})};
  const place=(s,to,tell)=>{const at=all.indexOf(s);if(to<0||to>=all.length||at===to)return;all.splice(at,1);all.splice(to,0,s);list.insertBefore(s.row,all[to+1]?all[to+1].row:null);drawn();if(tell)said.textContent=`${name(s)}: place ${to+1} of ${all.length}`};
  const drop=(s,back)=>{const at=all.indexOf(s);if(at<0)return;all.splice(at,1);s.row.remove();const t=picks.get(s.kind+':'+s.ref);if(t)t.checked=false;drawn();if(back)(all[Math.min(at,all.length-1)]?.words||own).focus()};
  const add=(o,focus)=>{
    if(all.length>=lim.steps){notice(`At most ${lim.steps} steps on a page.`,true);return null}
    const s={id:o.id,kind:o.kind,ref:o.ref||'',title:o.title||'',words:progressLine(lim.words,[...(o.words||'')].slice(0,lim.words).join('')),row:el('li',undefined,'progress-step')},grip=el('span','⠿','progress-grip'),tools=el('span',undefined,'progress-step-tools');
    s.words.setAttribute('aria-label','What people outside read');s.words.placeholder='What people outside read';grip.setAttribute('aria-hidden','true');grip.title='Drag to move';
    if(s.kind==='hand')s.how=progressSelect(PROGRESS_HAND,o.state==='done'?'done':o.waits||o.state||'todo','How it stands');
    if(s.kind==='person')s.how=progressSelect(PROGRESS_WAITS,o.waits||'you','Who it waits for');
    s.up=progressButton('Up','ghost',async()=>{place(s,all.indexOf(s)-1,true);(s.up.disabled?s.down:s.up).focus()});s.down=progressButton('Down','ghost',async()=>{place(s,all.indexOf(s)+1,true);(s.down.disabled?s.up:s.down).focus()});
    const off=progressButton('Take off','ghost',async()=>drop(s,true));for(const b of [s.up,s.down,off])b.setAttribute('aria-label',b.textContent+': '+(s.words.value||s.title||'step'));
    if(s.how)tools.append(s.how);tools.append(s.up,s.down,off);s.row.append(grip,s.words,tools);
    const from=o.gone?'Cancelled or removed since: the page leaves it out.':s.kind==='board'?(s.title&&s.title!==s.words.value?'On the board: '+s.title:'')+(o.shows?(s.title&&s.title!==s.words.value?' · ':'')+PROGRESS_SHOWS[o.shows]:''):s.kind==='person'?'A task for a person'+(s.title?': '+s.title:''):'';
    if(from)s.row.append(el('small',from,'muted progress-from'));
    grip.addEventListener('pointerdown',e=>{   // by the pointer: the row follows as soon as it is past the middle of another
      if(e.button)return;e.preventDefault();s.row.classList.add('is-moving');
      const go=m=>{const y=m.clientY;let to=all.findIndex(x=>{const r=x.row.getBoundingClientRect();return y<r.top+r.height/2});if(to<0)to=all.length;const at=all.indexOf(s);if(to>at)to--;place(s,to)};
      const stop=()=>{s.row.classList.remove('is-moving');for(const t of ['pointerup','pointercancel'])document.removeEventListener(t,stop);document.removeEventListener('pointermove',go)};
      document.addEventListener('pointermove',go);for(const t of ['pointerup','pointercancel'])document.addEventListener(t,stop);   // the page's, since the row that moves leaves the list for a moment
    });
    all.push(s);list.append(s.row);const t=picks.get(s.kind+':'+s.ref);if(t)t.checked=true;drawn();if(focus)s.words.focus();return s;
  };
  const own=progressButton('Add a step of your own','',async()=>{add({kind:'hand'},true)});
  const ticks=(title,kind,items,word)=>{
    const f=el('fieldset',undefined,'progress-pick'),rows=el('div',undefined,'progress-pick-rows');f.append(el('legend',title));
    if(items.length>12){const q=progressLine(80);q.type='search';q.placeholder='Search';q.setAttribute('aria-label','Search: '+title);q.oninput=()=>{const x=q.value.trim().toLowerCase();for(const r of rows.children)r.hidden=!!x&&!r.textContent.toLowerCase().includes(x)};f.append(q)}
    for(const i of items){
      const l=el('label',undefined,'inline'),t=document.createElement('input');t.type='checkbox';l.append(t,' '+i.title+(i.done?' · done':''));picks.set(kind+':'+i.id,t);
      t.onchange=()=>{const have=all.find(s=>same(s,{kind,ref:i.id}));if(t.checked&&!have){if(!add({kind,ref:i.id,title:i.title,words:word(i)},kind==='person'))t.checked=false}else if(!t.checked&&have)drop(have)};rows.append(l);
    }
    f.append(rows);return f;
  };
  const box=el('div',undefined,'progress-steps-box'),p=g.pick;
  const heads=[el('h4','Steps'),el('p','People outside read the words you leave here, never the board\'s own later on. Whether a step is not started, in progress or done follows the board by itself.','muted small-note')];
  box.append(...heads,empty,list,said,own);
  if(p.board.length)box.append(ticks('From the board','board',p.board,i=>i.title));
  if(p.more)box.append(el('p',`The newest and ${p.more} more: only the first ${p.board.length} are listed here.`,'muted small-note'));
  if(p.people.length)box.append(ticks('Open tasks for people','person',p.people.map(x=>({id:x.id,title:x.words})),()=>''));   // personal words: written anew
  if(page)for(const s of page.steps){const b=s.kind==='board'?p.board.find(x=>x.id===s.ref):s.kind==='person'&&p.people.find(x=>x.id===s.ref);add({...s,title:b?b.title||b.words:''})}
  drawn();
  return {box,args:()=>all.map(s=>{
    const o={kind:s.kind,ref:s.ref,words:s.words.value};if(s.id)o.id=s.id;
    if(s.kind==='person')o.waits=s.how.value;if(s.kind==='hand'){const v=s.how.value;o.state=v==='you'||v==='other'?'doing':v;o.waits=v==='you'||v==='other'?v:''}
    return o;
  }),missing:()=>all.find(s=>!s.words.value.trim())};
}
function progressForm(box,g,page){
  const lim=g.limits,project=box._pg.project,f=el('div',undefined,'peer-form progress-form'),title=progressLine(lim.title,page?page.title:[...g.pick.name].slice(0,lim.title).join('')),about=progressArea(2,lim.about,page?page.about:''),steps=progressSteps(g,page);
  const note=page?null:progressArea(3,lim.note),label=progressLine(lim.label,page?page.label:''),days=progressSelect(page?[['','Leave it: '+(page.expires?fmtDate(page.expires):'no end date')],...PROGRESS_DAYS]:PROGRESS_DAYS,page?'':g.default_days);
  label.placeholder='Like Ada at the garden club';
  const what=()=>({...(page?{id:page.id}:{project_id:project}),title:title.value,about:about.value,steps:steps.args(),...(note?{note:note.value}:{}),...(days.value===''?{}:{expires_days:Number(days.value)})});
  const ready=()=>{const s=steps.missing();if(!title.value.trim()){title.focus();throw Error('Give the page a title.')}if(s){s.words.focus();throw Error('Write what people outside read for each step, or take it off.')}};
  const make=progressButton(page?'Save':'Make the page','primary',async()=>{
    ready();const a=what(),ok=await progressAsk(a);if(ok===null)return;
    const r=await api(page?'progress_set':'progress_make',{...a,label:label.value,names_ok:ok,...(page?{version:page.version}:{})});
    progressFormShut(box);progressKeep(box,project,r.path);await progressAgain(box);notice(page?'The page is changed.':'The page is on. Its address is above the list of pages.');
  });
  const acts=el('div',undefined,'actions start');acts.append(progressButton('Look at it','',async()=>{ready();await progressLook(what(),'What they would read. Nothing is kept yet.')}),make,progressButton('Cancel','ghost',async()=>{progressFormShut(box);await progressAgain(box)}));
  f.append(el('h4',page?'Change the page':'New page'),progressField('Title',title),progressField('What it is',about,'A sentence for whoever opens it.'),steps.box);
  if(note)f.append(progressField('Where it stands',note,'A few sentences. You can write more notes later.'));
  f.append(progressField('Who it is for',label,'Only the owners of this hub see this.'),progressField('Ends',days),el('p','Anyone who has the address can read the page, without signing in. New words go on it only when you put them there.'+(page?' A new step or another end asks you to sign in again.':' Making it asks you to sign in again.'),'muted small-note'),acts);
  return f;
}
function progressFormOpen(box,g,page){
  if(box._pg.form){notice('Save or cancel the page you are writing first.',true);return}
  const f=box._pg.form=progressForm(box,g,page);box._pg.slot.replaceChildren(f);f.querySelector('input').focus();if(f.scrollIntoView)f.scrollIntoView({block:'nearest'});
}
function progressFormShut(box){box._pg.form=null;box._pg.slot.replaceChildren()}
/* An address that was just made stays on show until this place is left, whatever is drawn again meanwhile. */
function progressKeep(box,project,path,note){
  if(!path)return;
  if(box._pg.project!==project||box.isConnected===false){notice('The page was made. Its address is in its project\'s Settings, under Copy link.');return}
  box._pg.made=progressShown(path,note);
}
/* ---- the place it is drawn in: the panel of the Settings tab, or the pop-up of the project's Tools ---- */
function progressDraw(box,g,w){
  const out=[],again=()=>progressAgain(box),at=document.activeElement,writing=Object.values(box._pg.notes).some(n=>n.text===at);
  if(!g.on){
    const p=el('p','Pages people outside can open are off on this hub, so no page opens. An owner turns them on in '+(typeof openHubSettings==='function'?'':'Settings, Security.'),'muted small-note');
    if(typeof openHubSettings==='function'){const go=el('button','Settings, Security','link-button');go.type='button';go.onclick=()=>openHubSettings('security');p.append(go,'.')}
    out.push(p);
  }
  if(box._pg.made)out.push(box._pg.made);
  const rows=el('div',undefined,'rows');for(const p of g.pages)rows.append(progressRow(p,g,w,box,again,false));
  if(g.pages.length)out.push(rows);
  else out.push(el('p',g.on?"Someone wants to know how it's going? Make a page they can open without an account. It shows only what you write and which steps are done.":'No pages for this project yet.','small-note'));
  if(g.on&&g.may_make&&g.pick&&!box._pg.form&&progressMay('progress_make',w)){const b=progressButton('Make a page',g.pages.length?'':'primary',async()=>progressFormOpen(box,g,null));out.push(b)}
  box._pg.top.replaceChildren(...out);   // the form has a place of its own: what somebody is writing is never drawn over
  if(writing&&at.isConnected&&document.activeElement!==at)at.focus({preventScroll:true});
}
async function progressInto(box,project){
  if(!box._pg||box._pg.project!==project||!box.contains(box._pg.top)){box._pg={project,seq:0,form:null,made:null,notes:{},top:el('div'),slot:el('div')};box.replaceChildren(box._pg.top,box._pg.slot)}
  const s=box._pg,seq=++s.seq,w=typeof portalWho==='function'?await portalWho():null;
  if(!progressMay('progress_pages_get',w))return false;
  const g=await api('progress_pages_get',{project_id:project});
  if(box._pg!==s||seq!==s.seq)return true;   // another project, or a newer answer
  progressDraw(box,g,w);return true;
}
async function progressAgain(box){
  const other=$('progress-pages');await progressInto(box,box._pg.project);
  if(other&&other!==box&&other._pg&&other._pg.project===box._pg.project)await progressInto(other,box._pg.project).catch(()=>{});
}
async function renderProgressPages(){
  const box=$('progress-pages'),panel=$('progress-pages-panel');if(!box||!panel||!current)return;
  const project=current.id,ok=await progressInto(box,project).catch(()=>false);
  if(!current||current.id!==project)return;
  if(!ok)box.replaceChildren();panel.hidden=!ok;
}
/* Rows for Settings, Security (static/js/share-links.js): every page of the hub, to turn off or remove. */
async function progressHubRows(w,again){
  if(!progressMay('progress_pages_get',w))return null;
  const g=await api('progress_pages_get',{}).catch(()=>null);if(!g)return null;
  const rows=el('div',undefined,'rows');for(const p of g.pages)rows.append(progressRow(p,g,w,rows,again,true));
  if(!g.pages.length)rows.append(el('p','No progress pages yet.','muted small-note'));
  return rows;
}
