/* File explorer (hub 1.103.0): folders you can open, beside the plain file list.
   - Projects page: List keeps the project cards; Explorer shows every project as a folder, then that project's folders and files, with a
     preview beside them. Home has a File explorer button that opens it.
   - A project's Files tab: List keeps the flat list (static/js/detail.js builds it, and file-map.js clicks its rows); Explorer shows the same
     files as folders. Both use selectFile() and the preview in files.js.
   - Ask to trim files sends an item to the board (board_task_add) asking the leader to propose which files to merge or remove, for the
     whole project or the folder you are in. Nothing is removed by the request itself.
   The choice of List or Explorer is kept in this browser. Names come from project files and are shown only as text. */
const FX_PROJECT_KEY='aihub.files.mode',FX_HUB_KEY='aihub.projects.mode',FX_FILTER_MAX=500;
function fxGet(key){try{return localStorage.getItem(key)==='explorer'?'explorer':'list'}catch{return 'list'}}
function fxSet(key,v){try{localStorage.setItem(key,v)}catch{}}
function fxFolderIcon(){
  const ns='http://www.w3.org/2000/svg',svg=document.createElementNS(ns,'svg'),p=document.createElementNS(ns,'path');
  svg.setAttribute('viewBox','0 0 24 24');svg.setAttribute('aria-hidden','true');svg.setAttribute('class','ico file-ico fx-folder-ico');
  p.setAttribute('d','M3.5 7.5a2 2 0 0 1 2-2h3.6l2 2h7.4a2 2 0 0 1 2 2v7a2 2 0 0 1-2 2h-13a2 2 0 0 1-2-2z');
  svg.append(p);return svg;
}
/* A tree of folders from a manifest: {name, path, dirs: Map, files: [{name, path, size}], count, bytes}. */
function fxTree(paths,sizes={}){
  const root={name:'',path:'',dirs:new Map(),files:[],count:0,bytes:0};
  for(const path of paths){
    const parts=path.split('/'),size=sizes[path];let node=root;
    node.count++;if(size!=null)node.bytes+=size;
    for(let i=0;i<parts.length-1;i++){
      let next=node.dirs.get(parts[i]);
      if(!next){next={name:parts[i],path:parts.slice(0,i+1).join('/')+'/',dirs:new Map(),files:[],count:0,bytes:0};node.dirs.set(parts[i],next)}
      node=next;node.count++;if(size!=null)node.bytes+=size;
    }
    node.files.push({name:parts[parts.length-1],path,size});
  }
  return root;
}
function fxFind(tree,dir){
  let node=tree;
  for(const part of dir.split('/').filter(Boolean)){node=node.dirs.get(part);if(!node)return null}
  return node;
}
function fxAllFiles(node,out=[]){out.push(...node.files);for(const d of node.dirs.values())fxAllFiles(d,out);return out}
const fxCollator=new Intl.Collator(undefined,{numeric:true,sensitivity:'base'});
function fxSort(items,by){
  const ext=n=>{const m=/\.([^.]+)$/.exec(n.name);return m?m[1].toLowerCase():''};
  const cmp=by==='size'?(a,b)=>((b.bytes??b.size??-1)-(a.bytes??a.size??-1))||fxCollator.compare(a.name,b.name)
    :by==='type'?(a,b)=>fxCollator.compare(ext(a),ext(b))||fxCollator.compare(a.name,b.name)
    :by==='count'?(a,b)=>(b.count-a.count)||fxCollator.compare(a.name,b.name)
    :(a,b)=>fxCollator.compare(a.name,b.name);
  return items.slice().sort(cmp);
}
function fxRow({folder,name,dir,meta,size,title,onclick,selected}){
  const b=el('button',undefined,'fx-row'+(folder?' fx-dir':'')+(selected?' selected':''));b.type='button';
  const label=el('span',undefined,'fx-name');
  if(dir)label.append(el('span',dir,'file-dir'));
  label.append(el('span',name,'file-base'));
  b.append(folder?fxFolderIcon():icon('file','file-ico'),label,el('span',meta||'','fx-meta'),el('span',size==null?'':fmtBytes(size),'file-size'));
  if(title)b.title=title;
  b.onclick=onclick;
  return b;
}
const fxCount=n=>n===1?'1 file':n.toLocaleString()+' files';
/* One explorer: breadcrumbs, a filter, sort buttons and the rows of the folder you are in.
   opts: {crumbs: () => [{label, go}] before the tree's own folders, onFile(path), selected() -> path, extra: node for the bar's right side,
   onDir(dir) when the folder changes, rootRows: () => rows to show instead of a tree (the hub's list of projects), empty: () => node}. */
function fxView(opts){
  const wrap=el('div',undefined,'fx'),bar=el('div',undefined,'fx-bar'),crumbs=el('nav',undefined,'fx-crumbs'),tools=el('div',undefined,'fx-tools');
  const filter=el('input');filter.type='search';filter.placeholder='Filter in this folder';filter.setAttribute('aria-label','Filter files in this folder');
  const sortBox=el('div',undefined,'fx-sort');sortBox.setAttribute('role','group');sortBox.setAttribute('aria-label','Sort by');
  const list=el('div',undefined,'fx-list');list.setAttribute('role','list');
  const note=el('p',undefined,'muted small-note fx-note');
  crumbs.setAttribute('aria-label','Folder');
  const state={tree:null,dir:'',sort:'name',q:''};
  const sorts=[['name','Name'],['size','Size'],['type','Type']].map(([key,label])=>{
    const b=el('button',label,'chip sm');b.type='button';b.dataset.sort=key;
    b.onclick=()=>{state.sort=key;render()};sortBox.append(b);return b;
  });
  let timer=0;
  filter.oninput=()=>{clearTimeout(timer);timer=setTimeout(()=>{state.q=filter.value.trim().toLowerCase();render()},120)};
  filter.onkeydown=e=>{if(e.key==='Escape'&&filter.value){e.stopPropagation();filter.value='';state.q='';render()}};
  list.onkeydown=e=>{
    if(e.key==='Backspace'&&!e.target.matches('input')&&state.tree&&state.dir){e.preventDefault();go(state.dir.split('/').slice(0,-2).join('/')+(state.dir.split('/').length>2?'/':''))}
    if(e.key==='ArrowDown'||e.key==='ArrowUp'){
      const rows=[...list.querySelectorAll('.fx-row')],i=rows.indexOf(document.activeElement);
      if(i<0)return;e.preventDefault();rows[Math.max(0,Math.min(rows.length-1,i+(e.key==='ArrowDown'?1:-1)))].focus();
    }
  };
  tools.append(filter,sortBox);if(opts.extra)tools.append(opts.extra);
  bar.append(crumbs,tools);wrap.append(bar,list,note);
  function go(dir,focus=true){
    state.dir=dir;state.q='';filter.value='';render();opts.onDir?.(dir);
    if(focus)requestAnimationFrame(()=>list.querySelector('.fx-row')?.focus({preventScroll:true}));
  }
  function crumb(label,fn,last){
    const b=el('button',label,'fx-crumb');b.type='button';
    if(last){b.setAttribute('aria-current','location');b.disabled=true}else b.onclick=fn;
    return b;
  }
  function render(){
    for(const b of sorts)b.setAttribute('aria-pressed',String(b.dataset.sort===state.sort));
    const pre=opts.crumbs?opts.crumbs():[],parts=state.dir.split('/').filter(Boolean),path=[];
    crumbs.replaceChildren();
    pre.forEach((c,i)=>{crumbs.append(crumb(c.label,c.go,!state.tree&&i===pre.length-1));if(state.tree||i<pre.length-1)crumbs.append(el('span','/','fx-sep'))});
    if(state.tree){
      crumbs.append(crumb(opts.rootLabel?opts.rootLabel():'Files',()=>go(''),!parts.length));
      parts.forEach((p,i)=>{path.push(p);const d=path.join('/')+'/';crumbs.append(el('span','/','fx-sep'),crumb(p,()=>go(d),i===parts.length-1))});
    }
    filter.hidden=sortBox.hidden=!state.tree;
    if(!state.tree){list.replaceChildren(...(opts.rootRows?opts.rootRows(state):[]));note.textContent='';return}
    const node=fxFind(state.tree,state.dir);
    if(!node){state.dir='';return render()}
    const rows=[],sel=opts.selected?.();
    if(state.q){
      const hits=fxAllFiles(node).filter(f=>f.path.slice(state.dir.length).toLowerCase().includes(state.q));
      for(const f of fxSort(hits,state.sort).slice(0,FX_FILTER_MAX)){
        const rel=f.path.slice(state.dir.length),cut=rel.lastIndexOf('/');
        rows.push(fxRow({name:rel.slice(cut+1),dir:cut>=0?rel.slice(0,cut+1):'',size:f.size,title:f.path,selected:f.path===sel,onclick:run(()=>pick(f.path))}));
      }
      note.textContent=hits.length?(hits.length>FX_FILTER_MAX?`Showing ${FX_FILTER_MAX} of ${hits.length.toLocaleString()} matches.`:(hits.length===1?'1 file matches.':hits.length.toLocaleString()+' files match.')):'';
      if(!hits.length)rows.push(el('p','No files here match that filter.','muted fx-empty'));
    }else{
      if(state.dir){
        const up=fxRow({folder:true,name:'..',meta:'Up a folder',onclick:()=>go(state.dir.split('/').slice(0,-2).join('/')+(parts.length>1?'/':''))});
        up.classList.add('fx-up');up.setAttribute('aria-label','Up a folder');rows.push(up);
      }
      for(const d of fxSort([...node.dirs.values()],state.sort))
        rows.push(fxRow({folder:true,name:d.name+'/',meta:fxCount(d.count),size:d.bytes||null,title:d.path,onclick:()=>go(d.path)}));
      for(const f of fxSort(node.files,state.sort))
        rows.push(fxRow({name:f.name,size:f.size,title:f.path,selected:f.path===sel,onclick:run(()=>pick(f.path))}));
      if(!node.count)rows.push(opts.empty?opts.empty():el('p','No files yet.','muted fx-empty'));
      note.textContent=node.count?`${fxCount(node.count)}${node.bytes?' · '+fmtBytes(node.bytes):''} in ${state.dir?'this folder':'all'}${node.dirs.size?', '+node.dirs.size+' folder'+(node.dirs.size===1?'':'s')+' here':''}.`:'';
    }
    list.replaceChildren(...rows);
  }
  async function pick(path){
    for(const r of list.querySelectorAll('.fx-row.selected'))r.classList.remove('selected');
    const row=[...list.querySelectorAll('.fx-row')].find(r=>r.title===path);row?.classList.add('selected');
    await opts.onFile(path);
  }
  return{
    node:wrap,state,go,render,
    setTree(tree,keepDir){state.tree=tree;if(!keepDir||!tree||!fxFind(tree,state.dir))state.dir='';render()},
    mark(path){for(const r of list.querySelectorAll('.fx-row'))r.classList.toggle('selected',!r.classList.contains('fx-dir')&&r.title===path)}
  };
}
/* ---- Ask to trim files: a board item that asks the leader to propose merges and removals first ---- */
function fxTrimDetail(project,revision,tree,dir,note){
  const node=fxFind(tree,dir)||tree,files=fxAllFiles(node);
  const dirs=[];(function walk(n){for(const d of n.dirs.values()){dirs.push(d);walk(d)}})(node);
  const topCount=fxSort(dirs,'count').slice(0,15).map(d=>`- ${d.path} (${fxCount(d.count)}${d.bytes?', '+fmtBytes(d.bytes):''})`);
  const big=files.filter(f=>f.size!=null).sort((a,b)=>b.size-a.size).slice(0,15).map(f=>`- ${f.path} (${fmtBytes(f.size)})`);
  return[
    `Trim the files of project "${project.name}" (${project.id}), revision ${revision}${dir?', in the folder '+dir:''}.`,
    `Asked from the portal's file explorer. It now has ${fxCount(node.count)}${node.bytes?' ('+fmtBytes(node.bytes)+')':''}${dir?' in that folder':''}.`,
    note?'\nWhat the person asked for:\n'+note:'',
    topCount.length?'\nFolders with the most files:\n'+topCount.join('\n'):'',
    big.length?'\nLargest files:\n'+big.join('\n'):'',
    '\nWhat to do:',
    '1. Read the project\'s start page first (AI_CONTEXT.md or README) and follow its tracking rules, if it has them.',
    '2. Find files that look unused, duplicated, generated, outdated or small enough to merge with a neighbour, and check each by searching for references.',
    '3. Before removing or merging anything, list the proposal with a reason for each file and wait for the person\'s OK on the board.',
    '4. Keep LICENSE, NOTICE.md, SECURITY.md, every file a build, deploy, test or docs index reads, and anything you cannot prove is unused.',
    '5. After the OK: prefer merging related small files over deleting; update every reference to a moved or merged file; run the project\'s tests.',
    '6. Respect the removal guard; save in parts with merge=true, and write what changed in a dated note (docs/pending in the AI Hub project).'
  ].filter(Boolean).join('\n');
}
function fxTrimButton(get){
  const b=el('button','Ask to trim files','ghost sm fx-trim');b.type='button';
  b.title='Send a request to the board to propose which files to merge or remove';
  b.onclick=run(()=>{const g=get();if(g)fxTrimDialog(g.project,g.revision,g.tree,g.dir)});
  return b;
}
function fxTrimDialog(project,revision,tree,dir){
  $('fx-trim-dialog')?.remove();
  const d=el('dialog');d.id='fx-trim-dialog';d.setAttribute('aria-labelledby','fx-trim-title');
  const head=el('div',undefined,'dialog-head'),title=el('h2','Ask to trim files');title.id='fx-trim-title';
  const node=fxFind(tree,dir)||tree;
  head.append(title,el('p',`${project.name}${dir?' · '+dir:''} · ${fxCount(node.count)}${node.bytes?' · '+fmtBytes(node.bytes):''}`,'muted'));
  const body=el('div',undefined,'dialog-body'),form=el('form');
  const label=el('label','Anything the board should know (optional)'),note=el('textarea');note.rows=4;note.maxLength=4000;
  note.placeholder='For example: keep the docs folder, merge the small test files.';label.append(note);
  const scope=el('label',undefined,'inline');
  const whole=el('input');whole.type='checkbox';whole.checked=!dir;whole.disabled=!dir;
  scope.append(whole,dir?' The whole project, not only this folder':' The whole project');
  body.append(el('p','The board\'s leader looks for files to merge or remove and proposes them first. Nothing is removed until you agree to its plan.','muted'),label,scope);
  const actions=el('div',undefined,'actions'),cancel=el('button','Cancel','ghost'),send=el('button','Send to the board','primary');
  cancel.type='button';send.type='submit';actions.append(cancel,send);
  form.append(body,actions);d.append(head,form);document.body.append(d);
  d.addEventListener('cancel',e=>{e.preventDefault();shut(d)});
  d.addEventListener('close',()=>setTimeout(()=>d.remove(),400));
  cancel.onclick=()=>shut(d);
  form.onsubmit=busyHandler(send,async()=>{
    const at=whole.checked?'':dir;
    const detail=fxTrimDetail(project,revision,tree,at,note.value.trim());
    await api('board_task_add',{title:('Trim files in '+project.name+(at?' / '+at:'')).slice(0,160),detail,project_id:project.id,kind:'item'});
    shut(d);notice('Trim request sent to the board. Its plan waits for your OK before anything is removed.');
  });
  openDialog(d);note.focus();
}
const fxMayTrim=()=>typeof portalMay!=='function'||portalMay('board_task_add');
/* ---- A project's Files tab ---- */
let fxp=null,fxpKey='';
function fxModeSwitch(key,apply){
  const box=el('div',undefined,'fx-modes');box.setAttribute('role','group');box.setAttribute('aria-label','How to show the files');
  const list=el('button','List','chip sm'),tree=el('button','Explorer','chip sm');list.type=tree.type='button';
  function set(mode,save){
    list.setAttribute('aria-pressed',String(mode==='list'));tree.setAttribute('aria-pressed',String(mode==='explorer'));
    if(save)fxSet(key,mode);apply(mode);
  }
  list.onclick=()=>set('list',true);tree.onclick=()=>set('explorer',true);
  box.append(list,tree);box._set=set;return box;
}
function fxProjectMode(mode){
  if(!fxp)return;
  $('files').classList.toggle('fx-off',mode==='explorer');fxp.node.classList.toggle('fx-off',mode!=='explorer');
  if(mode==='explorer'&&paneFile)fxp.mark(paneFile.path);
}
function fxProjectInit(){
  if(fxp||!$('pane-files'))return;
  fxp=fxView({
    rootLabel:()=>current?current.name:'Files',
    onFile:async path=>{const row=[...$('files').querySelectorAll('.file')].find(x=>x.dataset.path===path);await selectFile(path,row)},
    selected:()=>paneFile&&paneFile.path,
    empty:()=>emptyState('ill-projects','No files yet.','Upload here or sync from an enrolled device.',true)
  });
  fxp.node.classList.add('fx-project','fx-off');
  $('files').before(fxp.node);
  const heading=$('pane-files').querySelector('.panel-heading');
  const modes=fxModeSwitch(FX_PROJECT_KEY,fxProjectMode);
  const trim=fxTrimButton(()=>current&&fxp.state.tree&&{project:{id:current.id,name:current.name},revision:current.selected_revision,tree:fxp.state.tree,dir:fxp.state.dir});
  trim.id='files-trim';
  const tools=el('div',undefined,'fx-head-tools');tools.append(modes,trim);
  const zip=$('revision-zip');if(zip)zip.before(tools);else heading.append(tools);
  fxp._modes=modes;
}
function explorerProjectRender(){
  fxProjectInit();if(!fxp||!current)return;
  const key=current.id+'@'+current.selected_revision,same=key.split('@')[0]===fxpKey.split('@')[0];
  fxpKey=key;
  fxp.setTree(fxTree(Object.keys(current.manifest),fileInfo.sizes),same);
  $('files-trim').hidden=!fxMayTrim()||!Object.keys(current.manifest).length;
  fxp._modes._set(fxGet(FX_PROJECT_KEY),false);
}
function explorerSizesReady(){
  if(!fxp||!current||fxpKey!==current.id+'@'+current.selected_revision)return;
  fxp.setTree(fxTree(Object.keys(current.manifest),fileInfo.sizes),true);
}
function fxProjectMark(path){fxp?.mark(path)}
/* ---- The hub explorer on the Projects page ---- */
const fxCache=new Map();
function fxCached(id,revision){return fxCache.get(id+'@'+revision)||null}
async function fxLoadProject(id){
  const p=await api('get_project',{project_id:id,history:false});
  const key=p.id+'@'+p.revision;
  if(!fxCache.has(key)){
    let sizes={},parts=new Set();
    try{const r=await api('file_sizes',{project_id:p.id,revision:p.revision});sizes=r.sizes||{};parts=new Set(r.parts_only||[])}catch{}
    fxCache.set(key,{id:p.id,name:p.name,revision:p.revision,manifest:p.manifest||{},sizes,parts,tree:fxTree(Object.keys(p.manifest||{}),sizes)});
    if(fxCache.size>12)fxCache.delete(fxCache.keys().next().value);
  }
  return fxCache.get(key);
}
let fxh=null;
function fxHubInit(){
  if(fxh||!$('projects-view'))return;
  const panel=el('section',undefined,'panel fx-hub fx-off');panel.id='hub-explorer';panel.setAttribute('aria-label','File explorer');
  const split=el('div',undefined,'files-split fx-split');
  const pane=el('section',undefined,'file-pane fx-pane');pane.setAttribute('aria-label','File preview');
  const phead=el('div',undefined,'file-pane-head'),ptitle=el('div',undefined,'file-pane-title'),pname=el('strong','No file selected'),pmeta=el('small','','muted');
  const pact=el('div',undefined,'row-actions'),openIn=el('button','Open in project','sm'),expand=el('button','Enlarge','sm'),dl=el('a','Download','button sm');
  openIn.type=expand.type='button';dl.setAttribute('download','');openIn.hidden=expand.hidden=dl.hidden=true;
  const pbody=el('div',undefined,'file-pane-body preview-box');
  ptitle.append(pname,pmeta);pact.append(openIn,expand,dl);phead.append(ptitle,pact);pane.append(phead,pbody);
  const trim=fxTrimButton(()=>{const p=fxh.project;return p&&{project:{id:p.id,name:p.name},revision:p.revision,tree:p.tree,dir:fxh.view.state.dir}});
  const openProj=el('button','Open project','ghost sm');openProj.type='button';
  const extra=el('div',undefined,'fx-extra');extra.append(openProj,trim);
  fxh={panel,pane,pbody,pname,pmeta,openIn,expand,dl,trim,openProj,extra,project:null,file:null,seq:0};
  fxh.view=fxView({
    crumbs:()=>[{label:'All projects',go:()=>fxHubRoot()}],
    rootLabel:()=>fxh.project?fxh.project.name:'',
    rootRows:fxHubRows,
    onFile:path=>fxHubPick(path),
    selected:()=>fxh.file&&fxh.file.path,
    extra
  });
  pbody._open=path=>fxHubPick(path);
  openProj.onclick=run(()=>fxh.project&&openProject(fxh.project.id));
  openIn.onclick=run(async()=>{const f=fxh.file;if(!f)return;await openProject(f.project_id);showPane('files');
    const row=[...$('files').querySelectorAll('.file')].find(x=>x.dataset.path===f.path);if(row){row.click();row.scrollIntoView({block:'nearest'})}});
  expand.onclick=run(()=>fxh.file&&openFileDialog(fxh.file));
  split.append(fxh.view.node,pane);panel.append(split);
  $('project-list').after(panel);
  const modes=fxModeSwitch(FX_HUB_KEY,fxHubMode);
  const row=$('projects-view').querySelector('.toggle-row');
  if(row)row.prepend(modes);else $('project-list').before(modes);
  fxh.modes=modes;
  new MutationObserver(()=>{if(!fxh.project&&!panel.classList.contains('fx-off'))fxh.view.render()}).observe($('project-list'),{childList:true});
  modes._set(fxGet(FX_HUB_KEY),false);
}
function fxHubMode(mode){
  if(!fxh)return;
  $('project-list').classList.toggle('fx-off',mode==='explorer');fxh.panel.classList.toggle('fx-off',mode!=='explorer');$('project-list-tools')?.classList.toggle('fx-off',mode==='explorer');
  if(mode==='explorer')fxh.view.render();
}
function fxHubRows(){
  const shown=(typeof projects!=='undefined'?projects:[]).filter(p=>!p.archived||(typeof showArchived!=='undefined'&&showArchived));
  if(!shown.length)return[emptyState('ill-projects','No projects yet.','Create one or sync from an enrolled device.',true)];
  fxh.extra.hidden=true;
  return fxSort(shown.map(p=>({...p,name:p.name||p.id})),'name').map(p=>{
    const meta=[p.revision!=null?'revision '+p.revision:'',p.archived?'archived':''].filter(Boolean).join(' · ');
    return fxRow({folder:true,name:p.name,meta,title:p.description||p.id,onclick:run(()=>fxHubEnter(p.id))});
  });
}
function fxHubResetPane(){
  fxh.file=null;fxh.seq++;fxh.pname.textContent='No file selected';fxh.pmeta.textContent='';
  fxh.openIn.hidden=fxh.expand.hidden=fxh.dl.hidden=true;fxh.pbody._seq=(fxh.pbody._seq||0)+1;
  fxh.pbody.replaceChildren(el('p',fxh.project?'Select a file to preview it here.':'Open a project to see its folders and files.','muted preview-hint'));
}
function fxHubRoot(){fxh.project=null;fxh.extra.hidden=true;fxh.view.setTree(null);fxHubResetPane()}
async function fxHubEnter(id,dir=''){
  const seq=++fxh.seq;
  fxh.view.node.querySelector('.fx-list').replaceChildren(...skelRows(4,'skel-row slim'));
  const p=await fxLoadProject(id);
  if(seq!==fxh.seq)return;
  fxh.project=p;fxh.extra.hidden=false;fxh.trim.hidden=!fxMayTrim()||!p.tree.count;
  fxHubResetPane();fxh.view.setTree(p.tree);if(dir)fxh.view.go(dir,false);
}
async function fxHubPick(path){
  const p=fxh.project;if(!p||!p.manifest[path])return;
  const file={project_id:p.id,revision:p.revision,path,hash:p.manifest[path],size:p.sizes[path],parts:p.parts.has(path)};
  fxh.view.mark(path);
  if(narrowFiles())return openFileDialog(file);
  fxh.file=file;fxh.pname.textContent=path;fxh.pmeta.textContent=fileMeta(file);
  fxh.dl.href='api/blob/'+file.hash;fxh.dl.download=path.split('/').pop();fxh.openIn.hidden=fxh.expand.hidden=fxh.dl.hidden=false;
  await renderPreview(fxh.pbody,file);
}
/* Home's button and a way in from elsewhere: open the Projects page in Explorer mode, optionally inside one project. */
async function fileExplorerOpen(projectId){
  view('projects');
  if(!projects.length&&typeof refresh==='function')await refresh();
  fxHubInit();fxh.modes._set('explorer',true);
  if(projectId)await fxHubEnter(projectId);
}
function fxHomeButton(){
  const anchor=$('home-refresh');if(!anchor||$('home-explorer'))return;
  const b=el('button','File explorer','sm');b.id='home-explorer';b.type='button';
  b.title='Browse every project\'s folders and files';
  b.onclick=run(()=>fileExplorerOpen());
  anchor.before(b);
}
fxHubInit();fxHomeButton();
