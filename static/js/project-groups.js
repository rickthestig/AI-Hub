/* Projects in groups (hub 1.295.0; hubstore/project_groups.py, docs/projects-in-groups.md): a project's group, colour and mark.
   - pgMark(id) is the one way to show a project's colour and mark, in every list that names one. It helps the eye and says nothing to a screen reader: the name stands beside it.
     It is made empty where nothing is set, and every one on the page follows when a list of projects comes in or a look changes.
   - Projects shows the groups as parts that fold (List and Explorer), the pinned ones first, the rest under Other projects. With no group made it looks as it always did.
     Which parts are closed and the order of the groups are yours (aihub-project-groups, with your account); the groups are the hub's.
   - Sort into groups (Projects, More): suggestions by rules, a list with ticks, and a tick that lists the projects without a save for 90 days, to archive the ones you tick.
   - The group, the colour and the mark of one project are in Edit name and description (static/js/project-rename.js).
   Loaded before projects.js. Every top-level name starts with pg. Names are shown only as text; nothing here uses innerHTML. */
const PG_KEY='aihub-project-groups',PG_COLOURS=[['green','Green'],['teal','Teal'],['blue','Blue'],['purple','Purple'],['pink','Pink'],['red','Red'],['amber','Amber'],['grey','Grey']];
const PG_OFFER_FROM=12,PG_QUIET=90*86400,PG_MAX=40,PG_PINNED=' pinned',PG_KIT='ai hub agent kit';   // a name never starts with a space
const pgLooks=new Map();   // project id -> {group, colour, mark}, from the last list the hub sent
let pgBox=null,pgIdeasSeq=0,pgFieldsBox=null,pgListN=0;
function pgMay(op){return typeof portalMay!=='function'||portalMay(op)}
function pgLook(id){return pgLooks.get(id)||{}}
/* ---- the mark ---- */
function pgDress(n){
  const x=pgLook(n.dataset.pid),on=!!(x.colour||x.mark),cls='pg-mark'+(on?'':' pg-none')+(x.mark?'':' pg-dot')+(x.colour?' pg-c-'+x.colour:'')+(n.dataset.big?' pg-big':'');
  if(n.className!==cls)n.className=cls;
  if(x.mark)n.dataset.mark=x.mark;else delete n.dataset.mark;   // drawn from the attribute (style.css), so a name beside it stays the name alone
  return n;
}
function pgMark(id,big){const n=el('span');n.dataset.pid=id||'';n.setAttribute('aria-hidden','true');if(big)n.dataset.big='1';return pgDress(n)}
/* Put the mark before the text of a node. Gives the node back. */
function pgBefore(node,id){if(node&&id&&node.prepend)node.prepend(pgMark(id));return node}
function pgHeard(list){   // an answer of list_projects, whoever asked
  if(!Array.isArray(list))return false;
  const was=JSON.stringify([...pgLooks]);pgLooks.clear();
  for(const p of list)if(p&&(p.group||p.colour||p.mark))pgLooks.set(p.id,{group:p.group||'',colour:p.colour||'',mark:p.mark||''});
  const changed=was!==JSON.stringify([...pgLooks]);if(changed)pgPaint();return changed;
}
function pgPaint(){for(const n of document.querySelectorAll('.pg-mark[data-pid]'))pgDress(n)}
/* ---- your order and your closed parts ---- */
function pgPrefs(){
  let v=null;try{v=JSON.parse(localStorage.getItem(PG_KEY))}catch(e){}
  const words=x=>Array.isArray(x)?x.filter(s=>typeof s==='string').slice(0,60):[];v=v&&typeof v==='object'?v:{};
  return {order:words(v.order),closed:words(v.closed),no:words(v.no),asked:v.asked===true};
}
function pgKeep(change){
  const v={...pgPrefs(),...change};v.no=v.no.slice(-12);
  for(const k of ['order','closed'])while(JSON.stringify(v).length>1900&&v[k].length)v[k].pop();   // an account keeps up to 2,000 characters for one choice
  try{localStorage.setItem(PG_KEY,JSON.stringify(v))}catch(e){}
}
const pgSame=(a,b)=>String(a).toLowerCase()===String(b).toLowerCase();
function pgNames(){   // every group there is, in your order; those you never moved follow by name
  const all=[...new Set([...pgLooks.values()].map(x=>x.group).filter(Boolean))],order=pgPrefs().order,at=n=>{const i=order.indexOf(n);return i<0?1e9:i};
  return all.sort((a,b)=>at(a)-at(b)||a.localeCompare(b,undefined,{sensitivity:'base',numeric:true}));
}
function pgPins(){if(!$('project-order'))return [];try{const v=JSON.parse(localStorage.getItem('aihub-pins'));return Array.isArray(v)?v:[]}catch(e){return []}}   // the Animated look's pins (static/ui/project-order.js)
/* The parts to show the projects in: [{key, name, rows}], or null while there is no group (then nothing changes). */
function pgParts(rows){
  const names=pgNames();if(!names.length)return null;
  const live=new Set(projects.map(p=>p.id));if(![...pgLooks].some(([id,x])=>x.group&&live.has(id)))return null;
  const pins=pgPins(),pinned=rows.filter(p=>pins.includes(p.id)),rest=rows.filter(p=>!pins.includes(p.id)),of=g=>rest.filter(p=>(pgLook(p.id).group||'')===g);
  return [{key:PG_PINNED,name:'Pinned',rows:pinned},...names.map(n=>({key:n,name:n,rows:of(n)})),{key:'',name:'Other projects',rows:of('')}].filter(x=>x.rows.length);
}
function pgShut(key,on){const c=pgPrefs().closed.filter(k=>k!==key);if(on)c.push(key);pgKeep({closed:c})}
function pgHead(part,open,toggle){   // the button that folds a part
  const b=el('button',undefined,'pg-fold');b.type='button';b.dataset.group=part.key;b.setAttribute('aria-expanded',String(open));
  const n=el('span',String(part.rows.length),'pg-count');n.setAttribute('aria-hidden','true');
  b.append(el('span',part.name,'pg-name'),n,el('span',', '+countNoun(part.rows.length,'project'),'sr-only'));b.onclick=()=>toggle(b);return b;
}
/* Projects as a List: one section for each part. cards: Map project id -> its card. A filter opens every part, and changes nothing you chose. */
function pgDraw(parts,cards,filtering){
  const closed=pgPrefs().closed,groups=parts.filter(p=>p.key&&p.key!==PG_PINNED);
  return parts.map((part,i)=>{
    const s=el('section',undefined,'pg-part'),row=el('div',undefined,'pg-head'),h=el('h2'),grid=el('div',undefined,'grid pg-cards'),open=filtering||!closed.includes(part.key);
    grid.id='pg-cards-'+i;grid.hidden=!open;grid.append(...part.rows.map(p=>cards.get(p.id)));
    const b=pgHead(part,open,x=>{const on=grid.hidden;grid.hidden=!on;x.setAttribute('aria-expanded',String(on));if(!filtering)pgShut(part.key,!on)});b.setAttribute('aria-controls',grid.id);
    h.append(b);row.append(h);const at=groups.indexOf(part);if(at>=0)row.append(pgPartMenu(part,at,groups,i));
    s.append(row,grid);return s;
  });
}
function pgPartMenu(part,at,groups,i){
  const more=moreMenu('pg-more-'+i,'More','More for '+part.name);more.button.className='ghost sm';
  const add=(label,fn)=>{const b=el('button',label);b.type='button';b.onclick=fn;more.menu.append(b)};
  if(at>0)add('Move up',()=>pgMove(part.key,groups[at-1].key,false));
  if(at<groups.length-1)add('Move down',()=>pgMove(part.key,groups[at+1].key,true));
  if(pgMay('project_sort_set'))add('Rename this group',run(()=>pgRename(part.key)));
  if(!more.menu.children.length)more.wrap.hidden=true;
  return more.wrap;
}
function pgMove(name,beside,after){
  const order=pgNames().filter(n=>n!==name);order.splice(order.indexOf(beside)+(after?1:0),0,name);pgKeep({order});pgAgain();
  const b=[...document.querySelectorAll('#project-list .pg-fold')].find(x=>x.dataset.group===name);
  if(b){const m=b.closest('.pg-head')?.querySelector('.more-menu>button');(m||b).focus({preventScroll:true});b.scrollIntoView?.({block:'nearest'})}
}
async function pgRename(name){
  const to=await askText({title:'Rename this group',label:'Name',value:name,maxlength:PG_MAX,required:true,hint:'The name of another group puts the two together.',yes:'Rename'});
  if(to===null||!to.trim()||to.trim()===name)return;
  const ids=[...pgLooks].filter(([,x])=>x.group===name).map(([id])=>id),got=await api('project_sort_set',{groups:Object.fromEntries(ids.map(id=>[id,to.trim()]))});
  const p=pgPrefs(),swap=l=>[...new Set(l.map(n=>n===name?to.trim():n))];pgKeep({order:swap(p.order),closed:swap(p.closed)});
  await refresh();pgSaid(`${name} is now called ${to.trim()}.`,got.was);
}
function pgAgain(){if(typeof renderProjects==='function')renderProjects(false)}
/* What was done, with Undo: the groups as they were. */
function pgSaid(text,was){
  if(!was||!Object.keys(was).length)return notice(text);
  notice(text,false,{action:{label:'Undo',run:async()=>{await api('project_sort_set',{groups:was});await pgFresh();notice('The groups are as they were.')}}});
}
async function pgFresh(){await refresh();if(pgBox&&pgBox.d.open)await pgSortDraw(true)}
/* Projects as folders (static/js/file-explorer.js): a line for each part, then its rows, or null while there is no group. row(p) makes one. */
function pgExplorer(rows,row,again,filtering){
  const parts=pgParts(rows);if(!parts)return null;
  const closed=pgPrefs().closed;
  return parts.flatMap(part=>{
    const open=filtering||!closed.includes(part.key),b=pgHead(part,open,()=>{if(filtering)return;pgShut(part.key,open);again();[...document.querySelectorAll('#hub-explorer .pg-fold')].find(x=>x.dataset.group===part.key)?.focus({preventScroll:true})});
    b.classList.add('fx-row','pg-fx');return open?[b,...part.rows.map(row)]:[b];
  });
}
/* ---- on Projects: More, and the one line that offers it ---- */
function pgTools(){
  const row=document.querySelector('#projects-view>.toggle-row');if(!row)return;
  const may=pgMay('project_sort_set')&&typeof portalWhoData!=='undefined'&&!!portalWhoData,live=projects.filter(p=>!p.archived);
  if(!$('projects-more')){
    const more=moreMenu('projects-more','More','More for Projects'),b=el('button','Sort into groups');b.type='button';b.id='pg-sort-open';b.onclick=run(()=>pgSortOpen());
    more.button.className='chip';more.wrap.classList.add('pg-tools');more.menu.append(b);row.append(more.wrap);
    if(typeof projectBinOpen==='function'){const bin=el('button','Bin');bin.type='button';bin.id='project-bin-open';bin.onclick=run(()=>projectBinOpen());more.menu.append(bin)}   // 1.328.0: deleted projects (static/js/project-bin.js)
  }
  const sort=may&&live.length>1,bin=$('project-bin-open'),binMay=!!bin&&typeof portalWhoData!=='undefined'&&!!portalWhoData&&pgMay('project_bin_list');
  $('pg-sort-open').hidden=!sort;if(bin)bin.hidden=!binMay;$('projects-more').parentNode.hidden=!sort&&!binMay;
  let line=$('pg-offer');const show=may&&live.length>PG_OFFER_FROM&&![...pgLooks.values()].some(x=>x.group)&&!pgPrefs().asked;
  if(!show){line?.remove();return}
  if(!line){
    line=el('div',undefined,'pg-offer');line.id='pg-offer';const yes=el('button','Sort','sm'),no=el('button','No thanks','ghost sm');yes.type=no.type='button';
    yes.onclick=run(()=>pgSortOpen());no.onclick=()=>{pgKeep({asked:true});line.remove();$('projects-more')?.focus()};line.append(el('span'),yes,no);row.after(line);
  }
  line.firstChild.textContent=`Sort ${live.length} projects into groups?`;
}
/* ---- Sort into groups ---- */
function pgQuiet(){const old=Date.now()/1000-PG_QUIET;return projects.filter(p=>!p.archived&&p.updated&&p.updated<old&&!pgSame(String(p.name).trim(),PG_KIT))}   // computers install the Agent Kit while it is live
function pgSortBox(){
  if(pgBox)return pgBox;
  const d=el('dialog',undefined,'wide pg-dialog'),head=el('div',undefined,'dialog-head'),h=el('h2','Sort into groups'),body=el('div',undefined,'dialog-body'),ideas=el('section',undefined,'pg-ideas'),bar=el('div',undefined,'pg-bar'),
    find=el('input'),quietL=el('label',undefined,'inline pg-quiet'),quiet=el('input'),quietT=el('span'),list=el('div',undefined,'pg-list'),count=el('p','','muted small-note pg-said'),form=el('form',undefined,'actions pg-do'),name=el('input'),names=el('datalist'),
    go=el('button','Put in group','primary'),out=el('button','No group'),x=el('button','Close','ghost');
  d.id='pg-dialog';h.id='pg-title';d.setAttribute('aria-labelledby','pg-title');head.append(h,el('p','Tick projects and give them a group. Projects then shows them together.','muted'));
  find.type='search';find.placeholder='Find a project';find.setAttribute('aria-label','Find a project');quiet.type='checkbox';quietL.append(quiet,quietT);bar.append(find,quietL);
  list.setAttribute('role','group');list.setAttribute('aria-label','Projects');count.setAttribute('role','status');names.id='pg-names-sort';name.id='pg-group-sort';name.setAttribute('list',names.id);name.maxLength=PG_MAX;name.placeholder='Group';name.setAttribute('aria-label','Group');name.autocomplete='off';
  go.type='submit';out.type=x.type='button';form.append(x,name,names,out,go);body.append(ideas,bar,list,count);d.append(head,body,form);
  pgBox={d,ideas,find,quiet,quietL,quietT,list,count,form,name,names,go,out,picked:new Set(),busy:false,ideaList:[]};
  find.oninput=()=>pgSortList();quiet.onchange=()=>{pgBox.picked.clear();pgSortList()};name.oninput=()=>pgSortSay();x.onclick=()=>shut(d);out.onclick=run(()=>pgSortPut(''));
  form.onsubmit=run(()=>quiet.checked?pgSortArchive():pgSortPut(name.value.trim()));
  d.addEventListener('cancel',e=>{e.preventDefault();shut(d)});document.body.append(d);return pgBox;
}
async function pgSortOpen(){
  if(!projects.length)await refresh();
  const b=pgSortBox();b.picked.clear();b.find.value='';b.name.value='';b.quiet.checked=false;b.ideaList=[];pgSortList();openDialog(b.d);await pgSortDraw();
}
async function pgSortDraw(quiet){   // the suggestions, and the list again
  const b=pgBox,seq=++pgIdeasSeq;pgSortList();
  let got;try{got=await api('project_sort_ideas')}catch(e){if(!quiet&&seq===pgIdeasSeq)b.ideas.replaceChildren(el('p','The suggestions could not be read. You can sort by hand.','muted small-note'));return}
  if(seq!==pgIdeasSeq)return;
  b.ideaList=got.ideas||[];pgIdeasShow();
}
const pgIdeaKey=i=>i.group.toLowerCase()+'/'+i.projects.length;
function pgIdeasShow(){
  const b=pgBox,no=pgPrefs().no,by=new Map(projects.map(p=>[p.id,p])),shown=b.ideaList.filter(i=>!no.includes(pgIdeaKey(i)));
  if(!shown.length){b.ideas.replaceChildren();return}
  b.ideas.replaceChildren(el('h3','Suggestions'),...shown.map(i=>{
    const row=el('div',undefined,'pg-idea'),info=el('div'),use=el('button',i.there?'Add':'Use','sm'),not=el('button','Not now','ghost sm'),acts=el('div',undefined,'row-actions'),names=i.projects.map(id=>by.get(id)?.name||id);
    info.append(el('strong',i.group),el('span',names.slice(0,6).join(', ')+(names.length>6?` and ${names.length-6} more`:'')),el('small',i.there?i.why:countNoun(names.length,'project')+', '+i.why,'muted'));
    use.type=not.type='button';use.setAttribute('aria-label',(i.there?'Add to ':'Use ')+i.group);not.setAttribute('aria-label','Not now: '+i.group);
    use.onclick=busyHandler(use,()=>pgSortSave(i.projects,i.group));not.onclick=()=>{pgKeep({no:[...pgPrefs().no,pgIdeaKey(i)]});pgIdeasShow();(b.ideas.querySelector('button')||b.find).focus()};
    acts.append(use,not);row.append(info,acts);return row;
  }));
}
function pgSortList(){
  const b=pgBox,quiet=pgQuiet(),on=b.quiet.checked&&quiet.length>0,words=b.find.value.toLowerCase().split(/\s+/).filter(Boolean),old=new Set(quiet.map(p=>p.id));
  b.quietL.hidden=!quiet.length||!pgMay('project_archive');b.quietT.textContent=`Archive the quiet ones (${countNoun(quiet.length,'project')} without a save for 90 days)`;
  const live=projects.filter(p=>!p.archived),ids=new Set(live.map(p=>p.id));for(const id of [...b.picked])if(!ids.has(id))b.picked.delete(id);
  const group=p=>pgLook(p.id).group||'',rows=live.filter(p=>words.every(w=>(p.name+' '+group(p)).toLowerCase().includes(w)))
    .sort((x,y)=>(on?(old.has(y.id)-old.has(x.id))||(old.has(x.id)?x.updated-y.updated:0):0)||(group(x)?1:0)-(group(y)?1:0)||group(x).localeCompare(group(y))||String(x.name).localeCompare(String(y.name),undefined,{sensitivity:'base',numeric:true}));
  b.list.replaceChildren(...rows.map(p=>{
    const l=el('label',undefined,'pg-row'),t=el('input'),name=el('span',undefined,'pg-row-name'),when=el('small',undefined,'muted');t.type='checkbox';t.checked=b.picked.has(p.id);t.dataset.pid=p.id;
    name.append(pgMark(p.id),el('span',p.name));if(group(p))when.append(group(p)+' · ');when.append(timeEl(p.updated));
    t.onchange=()=>{if(t.checked)b.picked.add(p.id);else b.picked.delete(p.id);pgSortSay()};l.append(t,name,when);return l;
  }),...(rows.length?[]:[el('p','No project has that in its name.','muted small-note')]));
  b.names.replaceChildren(...pgNames().map(n=>new Option(n,n)));pgSortSay();
}
function pgSortSay(){
  const b=pgBox,n=b.picked.size,archive=b.quiet.checked&&!b.quietL.hidden,grouped=[...b.picked].some(id=>pgLook(id).group);
  b.name.hidden=archive;b.out.hidden=archive||!grouped;b.go.textContent=archive?(n?`Archive ${n}`:'Archive'):n>1?`Put ${n} in this group`:'Put in this group';b.go.disabled=b.busy||!n||!archive&&!b.name.value.trim();
  b.count.textContent=n?countNoun(n,'project')+' ticked':archive?'Tick the ones to archive. Everything in them is kept.':'Tick the ones that belong together.';
}
function pgSortPut(group){return pgSortSave([...pgBox.picked],group)}
async function pgSortSave(ids,group){
  const b=pgBox;if(b.busy||!ids.length)return;b.busy=true;pgSortSay();
  try{
    const got=await api('project_sort_set',{groups:Object.fromEntries(ids.map(id=>[id,group]))});
    for(const id of ids)b.picked.delete(id);b.name.value='';await refresh();
    const n=ids.length-(got.gone||[]).length;pgSaid(group?`${countNoun(n,'project')} in ${group}.`:`${countNoun(n,'project')} without a group.`,got.was);
  }finally{b.busy=false;pgSortSay()}
  await pgSortDraw(true);if(b.d.open&&(!document.activeElement||document.activeElement===document.body))b.find.focus();
}
async function pgSortArchive(){
  const b=pgBox,ids=[...b.picked];if(b.busy||!ids.length)return;b.busy=true;pgSortSay();const done=[],left=[];
  try{
    for(const id of ids)try{await api('project_archive',{project_id:id,archived:true});done.push(id);b.picked.delete(id)}catch(e){left.push(e)}
    await refresh().catch(()=>{});
  }finally{b.busy=false;pgSortList()}
  if(left.length)notice(`${countNoun(left.length,'project')} not archived: ${left[0].message||'no answer'}`,true);
  if(done.length)notice(`Archived ${countNoun(done.length,'project')}. Everything in them is kept.`,false,{action:{label:'Undo',run:async()=>{for(const id of done)await api('project_archive',{project_id:id,archived:false});await pgFresh();notice('They are back.')}}});
}
/* ---- one project's group, colour and mark, in Edit name and description ---- */
function pgMarkWrong(v){   // the hub checks it again
  v=v.trim();if(!v)return '';
  const parts=typeof Intl==='object'&&Intl.Segmenter?[...new Intl.Segmenter().segment(v)].map(x=>x.segment):[...v];
  return parts.length===1||parts.length===2&&parts.every(x=>/^[\p{L}\p{N}]$/u.test(x))?'':'A mark is one emoji, or one or two letters.';
}
function pgFields(before){
  if(pgFieldsBox)return pgFieldsBox;
  const box=el('div',undefined,'pg-fields'),gl=el('label','Group'),group=el('input'),names=el('datalist'),ml=el('label','Mark'),mark=el('input'),said=el('p','','pr-msg'),set=el('fieldset',undefined,'pg-colours'),radios=[];
  group.id='pg-group';group.maxLength=PG_MAX;group.placeholder='None';group.autocomplete='off';names.id='pg-names';group.setAttribute('list',names.id);gl.append(group,names);
  mark.id='pg-mark';mark.maxLength=32;mark.placeholder='An emoji or two letters';mark.autocomplete='off';said.id='pg-mark-said';said.hidden=true;mark.setAttribute('aria-describedby',said.id);ml.append(mark);
  set.append(el('legend','Colour'));
  for(const [key,label] of [['','No colour'],...PG_COLOURS]){
    const l=el('label',undefined,'pg-swatch'),r=el('input'),s=el('span',undefined,'pg-chip'+(key?' pg-c-'+key:''));r.type='radio';r.name='pg-colour';r.value=key;r.setAttribute('aria-label',label);r.className='sr-only';s.setAttribute('aria-hidden','true');l.title=label;l.append(r,s);set.append(l);radios.push(r);
  }
  const pick=()=>radios.find(r=>r.checked)?.value||'',check=quiet=>{const w=pgMarkWrong(mark.value);said.textContent=quiet?'':w;said.hidden=quiet||!w;if(w&&!quiet)mark.setAttribute('aria-invalid','true');else mark.removeAttribute('aria-invalid');return !w};
  mark.oninput=()=>check(true);
  box.append(gl,ml,said,set);before.parentNode.insertBefore(box,before);let was={};
  return pgFieldsBox={box,mark,
    fill(id){const x=pgLook(id);was={group:x.group||'',colour:x.colour||'',mark:x.mark||''};group.value=was.group;mark.value=was.mark;for(const r of radios)r.checked=r.value===was.colour;names.replaceChildren(...pgNames().map(n=>new Option(n,n)));check(true)},
    ok(){const y=check(false);if(!y)mark.focus();return y},
    changed(){const now={group:group.value.trim(),colour:pick(),mark:mark.value.trim()},out={};for(const k of Object.keys(now))if(now[k]!==was[k])out[k]=now[k];return Object.keys(out).length?out:null}};
}
async function pgFieldsSave(id,change){
  const got=await api('project_look_set',{project_id:id,...change}),x={group:got.group,colour:got.colour,mark:got.mark};
  if(x.group||x.colour||x.mark)pgLooks.set(id,x);else pgLooks.delete(id);
  for(const p of projects)if(p&&p.id===id){for(const k of Object.keys(x))if(x[k])p[k]=x[k];else delete p[k]}
  pgPaint();pgAgain();return got;
}
/* ---- start ---- */
function pgStart(){
  const f=typeof api==='function'?api:null;
  if(f){const wrapped=async function(op,args,signal){const r=await f(op,args,signal);if(op==='list_projects')try{pgHeard(r)}catch(e){}return r};window.api=wrapped}
  window.jumpToExtras=window.jumpToExtras||[];
  window.jumpToExtras.push(()=>pgMay('project_sort_set')?[{label:'Sort projects into groups',hint:'Projects',words:'group groups folder folders category categories organise organize colour color emoji mark tidy archive quiet old projects',run:run(async()=>{view('projects');await refresh();await pgSortOpen()})}]:[]);
  addEventListener('aihub-prefs',e=>{if(!e.detail||!e.detail.changed||e.detail.changed.includes(PG_KEY)){if(typeof currentView!=='undefined'&&currentView==='projects')pgAgain()}});
  if(typeof portalWho==='function')portalWho().then(()=>{if(typeof renderProjects==='function')pgTools()}).catch(()=>{});
}
if(typeof document!=='undefined'&&typeof window!=='undefined'&&!window.pgNoStart)pgStart();
