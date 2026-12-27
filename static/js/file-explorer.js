/* File explorer (hub 1.103.0): folders you can open, beside the plain file list.
   - Projects page: List keeps the project cards; Explorer shows every project as a folder, then that project's folders and files, with a
     preview beside them. Home has a File explorer button that opens it.
   - A project's Files tab: List keeps the flat list (static/js/detail.js builds it, and file-map.js clicks its rows); Explorer shows the same
     files as folders. Both use selectFile() and the preview in files.js.
   - Ask to trim files sends an item to the board (board_task_add) asking the leader to propose which files to merge or remove, for the
     whole project or the folder you are in. Nothing is removed by the request itself.
   The choice of List or Explorer is kept in this browser; a project's Files tab opens as folders until someone chooses the list.
   Redesigned in 1.285.0: one frame with the folder on the left and its preview on the right. The folder has the path and its actions on top,
   columns with headings that sort (Name, Type, Size; for projects Name, Revision, Updated) and a line under it with what is in it. Each kind of
   file has its own mark and colour. With no file chosen the preview tells about the folder: how much is in it, of which kinds, and its README.
   Names come from project files and are shown only as text. */
const FX_PROJECT_KEY='aihub.files.mode',FX_HUB_KEY='aihub.projects.mode',FX_FILTER_MAX=500;
function fxGet(key){try{return localStorage.getItem(key)||(key===FX_PROJECT_KEY?'explorer':'list')}catch{return key===FX_PROJECT_KEY?'explorer':'list'}}
function fxSet(key,v){try{localStorage.setItem(key,v)}catch{}}
/* The kinds of file: what the Type column says, and the mark and colour of the icon. */
const FX_KINDS={code:['js JavaScript','mjs JavaScript','cjs JavaScript','ts TypeScript','jsx React','tsx React','py Python','sh Shell script','ps1 PowerShell','bat Batch file','rb Ruby','go Go','rs Rust','c C','h C header','cpp C++','cs C#','java Java','kt Kotlin','swift Swift','php PHP','sql SQL','lua Lua','r R'],
  web:['html Web page','htm Web page','css Stylesheet','scss Stylesheet','vue Vue','svelte Svelte'],doc:['md Markdown','txt Text','pdf PDF','doc Word','docx Word','docm Word','pptx PowerPoint','ppt PowerPoint','rst Text','tex LaTeX','odt Document','rtf Document','ipynb Notebook'],
  data:['json JSON','jsonl JSON lines','yml YAML','yaml YAML','toml Settings','ini Settings','cfg Settings','conf Settings','env Settings','csv Table','tsv Table','xlsx Excel','xlsm Excel','xls Excel','xml XML','lock Lock file','db Database','sqlite Database'],
  media:['png Image','jpg Image','jpeg Image','gif Image','webp Image','avif Image','bmp Image','ico Icon','svg Drawing','mp4 Video','webm Video','mp3 Audio','wav Audio','woff Font','woff2 Font','ttf Font'],
  pack:['zip Archive','gz Archive','tar Archive','7z Archive','rar Archive','whl Package','exe Program','dll Library','so Library']};
const FX_KIND=new Map(Object.entries(FX_KINDS).flatMap(([tone,list])=>list.map(x=>{const at=x.indexOf(' ');return [x.slice(0,at),{tone,label:x.slice(at+1)}]})));
function fxKind(name){
  const m=/\.([^.]+)$/.exec(name),ext=m?m[1].toLowerCase():'';
  if(/^(dockerfile|makefile|license|notice|readme)/i.test(name)&&!FX_KIND.has(ext))return {tone:/^(dockerfile|makefile)/i.test(name)?'data':'doc',label:/^dockerfile/i.test(name)?'Dockerfile':/^makefile/i.test(name)?'Makefile':'Text'};
  return FX_KIND.get(ext)||{tone:'other',label:ext&&ext.length<=8?ext.toUpperCase()+' file':'File'};
}
const FX_SHEET='M6.5 3.5h7L18 8v12a.5.5 0 0 1-.5.5h-11A.5.5 0 0 1 6 20V4a.5.5 0 0 1 .5-.5zM13.5 3.5V8H18';
const FX_MARKS={doc:'M9 12h6M9 15.5h6',code:'m10.5 11.5-2 2.5 2 2.5M13.5 11.5l2 2.5-2 2.5',web:'m10.5 11.5-2 2.5 2 2.5M13.5 11.5l2 2.5-2 2.5',data:'M9 12h1M12.5 12H15M9 15.5h1M12.5 15.5H15',media:'m8.5 17 2.5-3.5 1.8 2.2 1.2-1.4 1.5 2.7z',pack:'M12 10v2M12 13.5v1M10.5 16.5h3',other:''};
function fxDraw(cls,...paths){
  const ns='http://www.w3.org/2000/svg',svg=document.createElementNS(ns,'svg');
  svg.setAttribute('viewBox','0 0 24 24');svg.setAttribute('aria-hidden','true');svg.setAttribute('class','ico file-ico '+cls);
  for(const d of paths)if(d){const p=document.createElementNS(ns,'path');p.setAttribute('d',d);svg.append(p)}
  return svg;
}
function fxFolderIcon(){return fxDraw('fx-folder-ico','M3.5 7.5a2 2 0 0 1 2-2h3.6l2 2h7.4a2 2 0 0 1 2 2v7a2 2 0 0 1-2 2h-13a2 2 0 0 1-2-2z')}
function fxFileIcon(kind){return fxDraw('fk-'+kind.tone,FX_SHEET,FX_MARKS[kind.tone])}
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
function fxSort(items,by,flip){   // size, count, revision and updated start with the most; name and type with a
  const type=n=>n.dirs?'':fxKind(n.name).label,most=k=>(a,b)=>((b[k]??-1)-(a[k]??-1))||fxCollator.compare(a.name,b.name);
  const cmp=by==='size'?(a,b)=>((b.bytes??b.size??-1)-(a.bytes??a.size??-1))||fxCollator.compare(a.name,b.name)
    :by==='type'?(a,b)=>fxCollator.compare(type(a),type(b))||fxCollator.compare(a.name,b.name)
    :by==='count'||by==='revision'||by==='updated'?most(by)
    :(a,b)=>fxCollator.compare(a.name,b.name);
  return items.slice().sort(flip?(a,b)=>cmp(b,a):cmp);
}
function fxRow({folder,name,dir,meta,size,last,title,onclick,selected}){
  const b=el('button',undefined,'fx-row'+(folder?' fx-dir':'')+(selected?' selected':'')),kind=folder?null:fxKind(name);b.type='button';
  const label=el('span',undefined,'fx-name');
  if(dir)label.append(el('span',dir,'file-dir'));
  label.append(el('span',name,'file-base'));
  const end=el('span',undefined,'file-size');if(last)end.append(last);else end.textContent=size==null?'':fmtBytes(size);
  b.append(folder?fxFolderIcon():fxFileIcon(kind),label,el('span',meta??(kind?kind.label:''),'fx-meta'),end);
  if(title)b.title=title;
  b.onclick=onclick;
  return b;
}
const fxCount=n=>n===1?'1 file':n.toLocaleString()+' files';
/* One explorer: breadcrumbs, a filter, headings that sort and the rows of the folder you are in.
   opts: {crumbs: () => [{label, go}] before the tree's own folders, onFile(path), selected() -> path, extra: node for the bar's right side,
   onDir(dir, node) when the folder changes, rootRows: state => rows to show instead of a tree (the hub's list of projects) with rootCols, empty: () => node}. */
function fxView(opts){
  const wrap=el('div',undefined,'fx'),bar=el('div',undefined,'fx-bar'),crumbs=el('nav',undefined,'fx-crumbs'),tools=el('div',undefined,'fx-tools');
  const filter=el('input');filter.type='search';filter.placeholder='Find in this folder';filter.setAttribute('aria-label','Filter files in this folder');
  const sortBox=el('div',undefined,'fx-cols');sortBox.setAttribute('role','group');sortBox.setAttribute('aria-label','Sort by');
  const list=el('div',undefined,'fx-list');list.setAttribute('role','list');
  const note=el('p',undefined,'muted small-note fx-note');
  crumbs.setAttribute('aria-label','Folder');
  const state={tree:null,dir:'',sort:'name',flip:false,root:{sort:'name',flip:false},q:''},dress=(b,path)=>opts.row?opts.row(b,path):b;   // 1.299.0: a row's More (static/js/file-manage.js)
  const cols=[['name','Name'],['type','Type'],['size','Size']];
  function headings(){
    const at=state.tree?state:state.root,list=state.tree?cols:opts.rootCols||cols;
    sortBox.replaceChildren(...list.map(([key,label])=>{
      const on=at.sort===key,down=['size','revision','updated'].includes(key)!==(on&&at.flip),b=el('button',label,'fx-col fx-col-'+key);b.type='button';b.dataset.sort=key;
      b.setAttribute('aria-pressed',String(on));b.title='Sort by '+label.toLowerCase();if(on){b.append(el('span',down?'↓':'↑','fx-arrow'));b.setAttribute('aria-label',label+(down?', most first':', least first'))}
      b.onclick=()=>{if(at.sort===key)at.flip=!at.flip;else{at.sort=key;at.flip=false}render();sortBox.querySelector('[data-sort="'+key+'"]')?.focus({preventScroll:true})};
      return b;
    }));
  }
  // 1.307.0: the second half of a double-click landed on whatever stands there once the folder is open (".." above all, and out you went again).
  let pressed='';
  list.addEventListener('click',e=>{
    const row=e.target.closest&&e.target.closest('.fx-row');if(!row)return;
    const key=state.dir+'\n'+(row.title||'')+'\n'+(row.querySelector('.fx-name')?.textContent||'');
    if(!(e.detail>1))pressed=key;else if(key!==pressed&&!(row.classList.contains('fx-up')&&pressed.endsWith('\n..'))){e.preventDefault();e.stopPropagation()}
  },true);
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
  tools.append(filter);if(opts.extra)tools.append(opts.extra);
  bar.append(crumbs,tools);wrap.append(bar,sortBox,list,note);
  function go(dir,focus=true){
    state.dir=dir;state.q='';filter.value='';render();opts.onDir?.(dir,state.tree&&fxFind(state.tree,dir));
    if(focus)requestAnimationFrame(()=>list.querySelector('.fx-row')?.focus({preventScroll:true}));
  }
  function crumb(label,fn,last){
    const b=el('button',label,'fx-crumb');b.type='button';
    if(last){b.setAttribute('aria-current','location');b.disabled=true}else b.onclick=fn;
    return b;
  }
  function render(){
    headings();
    const pre=opts.crumbs?opts.crumbs():[],parts=state.dir.split('/').filter(Boolean),path=[];
    crumbs.replaceChildren();
    pre.forEach((c,i)=>{crumbs.append(crumb(c.label,c.go,!state.tree&&i===pre.length-1));if(state.tree||i<pre.length-1)crumbs.append(el('span','/','fx-sep'))});
    if(state.tree){
      crumbs.append(crumb(opts.rootLabel?opts.rootLabel():'Files',()=>go(''),!parts.length));
      parts.forEach((p,i)=>{path.push(p);const d=path.join('/')+'/';crumbs.append(el('span','/','fx-sep'),crumb(p,()=>go(d),i===parts.length-1))});
    }
    filter.placeholder=state.tree?'Find in this folder':'Find a project';filter.setAttribute('aria-label',state.tree?'Find files in this folder':'Find a project');
    if(!state.tree){const rows=opts.rootRows?opts.rootRows(state):[];list.replaceChildren(...rows);note.textContent=opts.rootNote?opts.rootNote():'';return}
    const node=fxFind(state.tree,state.dir);
    if(!node){state.dir='';return render()}
    const rows=[],sel=opts.selected?.();
    if(state.q){
      const hits=fxAllFiles(node).filter(f=>f.path.slice(state.dir.length).toLowerCase().includes(state.q));
      for(const f of fxSort(hits,state.sort,state.flip).slice(0,FX_FILTER_MAX)){
        const rel=f.path.slice(state.dir.length),cut=rel.lastIndexOf('/');
        rows.push(dress(fxRow({name:rel.slice(cut+1),dir:cut>=0?rel.slice(0,cut+1):'',size:f.size,title:f.path,selected:f.path===sel,onclick:run(()=>pick(f.path))}),f.path));
      }
      note.textContent=hits.length?(hits.length>FX_FILTER_MAX?`Showing ${FX_FILTER_MAX} of ${hits.length.toLocaleString()} matches.`:(hits.length===1?'1 file matches.':hits.length.toLocaleString()+' files match.')):'';
      if(!hits.length)rows.push(el('p','No file in this folder has that in its name.','muted fx-empty'));
    }else{
      if(state.dir){
        const up=fxRow({folder:true,name:'..',meta:'Up a folder',onclick:()=>go(state.dir.split('/').slice(0,-2).join('/')+(parts.length>1?'/':''))});
        up.classList.add('fx-up');up.setAttribute('aria-label','Up a folder');rows.push(up);
      }
      for(const d of fxSort([...node.dirs.values()],state.sort==='type'?'name':state.sort,state.sort==='type'?false:state.flip))
        rows.push(dress(fxRow({folder:true,name:d.name,meta:fxCount(d.count),size:d.bytes||null,title:d.path,onclick:()=>go(d.path)}),d.path));
      for(const f of fxSort(node.files,state.sort,state.flip))
        rows.push(dress(fxRow({name:f.name,size:f.size,title:f.path,selected:f.path===sel,onclick:run(()=>pick(f.path))}),f.path));
      if(!node.count)rows.push(opts.empty?opts.empty():el('p','No files yet.','muted fx-empty'));
      note.textContent=node.count?`${fxCount(node.count)}${node.bytes?' · '+fmtBytes(node.bytes):''}${node.dirs.size?' · '+node.dirs.size+' folder'+(node.dirs.size===1?'':'s')+' here':''}`:'';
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
    setTree(tree,keepDir){state.tree=tree;if(!keepDir||!tree)state.dir='';else if(!fxFind(tree,state.dir))state.dir=typeof fmNear==='function'?fmNear(tree,state.dir):'';render()},
    mark(path){for(const r of list.querySelectorAll('.fx-row'))r.classList.toggle('selected',!r.classList.contains('fx-dir')&&r.title===path)}
  };
}
/* ---- What the preview says while no file is chosen: how much is in the folder, of which kinds, and its README ---- */
function fxAbout(at,project,node){   // at: {name, meta, body}; project: {id, name, revision, manifest, sizes, parts}
  const files=fxAllFiles(node),kinds=new Map(),body=at.body,readme=node.files.find(f=>/^readme(\.(md|txt|rst))?$/i.test(f.name))||null;
  at.name.textContent=node.path?node.path.slice(0,-1):project.name;
  at.meta.textContent=[fxCount(node.count),node.bytes?fmtBytes(node.bytes):'','revision '+project.revision].filter(Boolean).join(' · ');
  body._seq=(body._seq||0)+1;
  for(const f of files){const k=fxKind(f.name).label;kinds.set(k,(kinds.get(k)||0)+1)}
  const top=[...kinds].sort((a,b)=>b[1]-a[1]),chips=el('p',undefined,'fx-kinds');
  for(const [k,n] of top.slice(0,6))chips.append(el('span',k+' '+n.toLocaleString(),'fx-kind'));
  if(top.length>6)chips.append(el('span','and '+(top.length-6)+' more kinds','muted small-note'));
  const out=[chips];
  if(readme){
    const box=el('div',undefined,'preview-box fx-readme');out.push(box);
    renderPreview(box,{project_id:project.id,revision:project.revision,path:readme.path,hash:project.manifest[readme.path],size:project.sizes[readme.path],parts:project.parts.has(readme.path)}).catch(()=>box.remove());
  }else out.push(el('p',node.count?'Choose a file to preview it here.':'This folder is empty.','muted preview-hint'));
  body.replaceChildren(...out);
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
  const box=el('div',undefined,'fx-modes seg');box.setAttribute('role','group');box.setAttribute('aria-label','How to show the files');
  const list=el('button','List','sm'),tree=el('button','Explorer','sm');list.type=tree.type='button';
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
  fxProjectAbout();
}
function fxProjectAbout(){
  if(!fxp||!current||paneFile||!fxp.state.tree||!fxp.state.tree.count||fxp.node.classList.contains('fx-off')||narrowFiles())return;
  const node=fxFind(fxp.state.tree,fxp.state.dir);if(!node)return;
  const key=[current.id,current.selected_revision,node.path,node.bytes].join('@');if(fxp.about===key&&$('file-pane-body').querySelector('.fx-kinds'))return;
  fxp.about=key;fxAbout({name:$('file-pane-name'),meta:$('file-pane-meta'),body:$('file-pane-body')},{id:current.id,name:current.name,revision:current.selected_revision,manifest:current.manifest,sizes:fileInfo.sizes,parts:fileInfo.parts},node);
}
function fxProjectInit(){
  if(fxp||!$('pane-files'))return;
  fxp=fxView({
    rootLabel:()=>current?current.name:'Files',
    onFile:async path=>{const row=[...$('files').querySelectorAll('.file')].find(x=>x.dataset.path===path);await selectFile(path,row)},
    selected:()=>paneFile&&paneFile.path,
    onDir:dir=>{fxProjectAbout();if(typeof fmKeep==='function')fmKeep({dir})},row:(b,path)=>typeof fmRow==='function'?fmRow(b,path,'project'):b,   // 1.299.0: static/js/file-manage.js
    empty:()=>emptyState('ill-projects','No files yet.','Upload here or sync from an enrolled device.',true)
  });
  fxp.node.classList.add('fx-project','fx-off');
  $('files').before(fxp.node);fxp.node.parentNode.classList.add('fx-split');
  const heading=$('pane-files').querySelector('.panel-heading');
  const modes=fxModeSwitch(FX_PROJECT_KEY,fxProjectMode);
  const trim=fxTrimButton(()=>current&&fxp.state.tree&&{project:{id:current.id,name:current.name},revision:current.selected_revision,tree:fxp.state.tree,dir:fxp.state.dir});
  trim.id='files-trim';
  const map=el('button','Size map','ghost sm');map.type='button';map.id='files-map';map.title='Show the files as a map of what takes the room';
  const mapOn=on=>{map.setAttribute('aria-pressed',String(on));$('pane-files').classList.toggle('has-map',on)};map.onclick=()=>{const on=map.getAttribute('aria-pressed')!=='true';fxSet('aihub.files.map',on?'on':'');mapOn(on)};
  try{mapOn(localStorage.getItem('aihub.files.map')==='on')}catch{mapOn(false)}
  const tools=el('div',undefined,'fx-head-tools');tools.append(modes,map,trim);
  const zip=$('revision-zip');if(zip)zip.before(tools);else heading.append(tools);
  fxp._modes=modes;
}
function explorerProjectRender(){
  fxProjectInit();if(!fxp||!current)return;
  const key=current.id+'@'+current.selected_revision,same=key.split('@')[0]===fxpKey.split('@')[0];
  fxpKey=key;const dir=typeof fmDrawn==='function'?fmDrawn(!same):'';if(!same)fxp.state.dir=dir;   // 1.299.0: the folder you had open here
  fxp.setTree(fxTree(Object.keys(current.manifest),fileInfo.sizes),same||!!dir);
  if(typeof fdFiles==='function')fdFiles();   // 1.300.0: In the files, and Replace (static/js/find-replace.js)
  $('files-trim').hidden=!fxMayTrim()||!Object.keys(current.manifest).length;
  fxp._modes._set(fxGet(FX_PROJECT_KEY),false);
}
function explorerSizesReady(){
  if(!fxp||!current||fxpKey!==current.id+'@'+current.selected_revision)return;
  fxp.setTree(fxTree(Object.keys(current.manifest),fileInfo.sizes),true);fxProjectAbout();if(typeof fmSizes==='function')fmSizes();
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
  const pact=el('div',undefined,'row-actions'),openIn=el('button','Open in project','ghost sm'),expand=el('button','Enlarge','ghost sm'),dl=el('a','Download','button ghost sm');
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
    rootCols:[['name','Name'],['revision','Revision'],['updated','Updated']],
    rootNote:()=>countNoun(fxHubShown().length,'project'),
    onDir:()=>fxHubAbout(),row:(b,path)=>typeof fmRow==='function'?fmRow(b,path,'hub'):b,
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
  fxh.modes=modes;if(typeof ddChip==='function')ddChip(modes);   // 1.296.0: Days, beside them (static/js/day-by-day.js)
  new MutationObserver(()=>{if(!fxh.project&&!panel.classList.contains('fx-off')){fxh.view.render();if(!fxh.file)fxHubResetPane()}}).observe($('project-list'),{childList:true});
  modes._set(fxGet(FX_HUB_KEY),false);
}
function fxHubMode(mode){
  if(!fxh)return;
  $('project-list').classList.toggle('fx-off',mode==='explorer');fxh.panel.classList.toggle('fx-off',mode!=='explorer');$('project-list-tools')?.classList.toggle('fx-off',mode==='explorer');
  if(mode==='explorer'){if(!fxh.project&&!fxh.file)fxHubResetPane();fxh.view.render()}
}
/* A column of dates reads best short: how long ago in the last week, else the day; the exact time is on hover. */
function fxDay(t){
  if(Date.now()/1000-t<604800)return timeEl(t);
  const d=new Date(t*1000),n=el('time',d.toLocaleDateString([],{month:'short',day:'numeric',...(d.getFullYear()===new Date().getFullYear()?{}:{year:'numeric'})}));n.dateTime=d.toISOString();n.title=d.toLocaleString();return n;
}
function fxHubShown(){return (typeof projects!=='undefined'?projects:[]).filter(p=>!p.archived||(typeof showArchived!=='undefined'&&showArchived))}
function fxHubRows(state){
  const shown=fxHubShown().map(p=>({...p,name:p.name||p.id})).filter(p=>!state.q||(p.name+' '+(p.description||'')).toLowerCase().includes(state.q));
  fxh.extra.hidden=true;
  if(!shown.length)return[state.q?el('p','No project has that in its name or description.','muted fx-empty'):emptyState('ill-projects','No projects yet.','Create one or sync from an enrolled device.',true)];
  const sorted=fxSort(shown,state.root.sort,state.root.flip),row=p=>{const n=fxRow({folder:true,name:p.name,meta:p.archived?'archived':p.revision!=null?String(p.revision):'',last:p.updated?fxDay(p.updated):null,title:p.description||p.id,onclick:run(()=>fxHubEnter(p.id))});if(typeof pgBefore==='function')pgBefore(n.querySelector('.fx-name'),p.id);return n};
  return typeof pgExplorer==='function'&&pgExplorer(sorted,row,()=>fxh.view.render(),!!state.q)||sorted.map(row);   // 1.295.0: in groups, once there is one (static/js/project-groups.js)
}
function fxHubResetPane(){
  fxh.file=null;fxh.seq++;fxh.about='';fxh.pname.textContent=fxh.project?fxh.project.name:'Your projects';fxh.pmeta.textContent='';
  fxh.openIn.hidden=fxh.expand.hidden=fxh.dl.hidden=true;fxh.pbody._seq=(fxh.pbody._seq||0)+1;if(typeof pluginTabsFile==='function')pluginTabsFile(fxh.pbody,null);
  const latest=fxh.project?[]:fxSort(fxHubShown().filter(p=>p.updated),'updated').slice(0,6);
  fxh.pbody.replaceChildren(el('p',fxh.project?'Choose a file to preview it here.':'Open a project to see its folders and files.','muted preview-hint'));
  if(latest.length)fxh.pbody.append(el('h4','Saved last','fx-latest'),...latest.map(p=>{const b=fxRow({folder:true,name:p.name||p.id,meta:p.revision!=null?'revision '+p.revision:'',last:fxDay(p.updated),onclick:run(()=>fxHubEnter(p.id))});b.classList.remove('fx-dir');return b}));
}
function fxHubAbout(){
  const p=fxh.project;if(!p||fxh.file||narrowFiles())return;
  const node=fxFind(p.tree,fxh.view.state.dir);if(!node||fxh.about===p.id+'@'+p.revision+node.path)return;
  fxh.about=p.id+'@'+p.revision+node.path;fxAbout({name:fxh.pname,meta:fxh.pmeta,body:fxh.pbody},p,node);
}
function fxHubRoot(){fxh.project=null;fxh.extra.hidden=true;fxh.view.state.q='';fxh.view.node.querySelector('input').value='';fxh.view.setTree(null);fxHubResetPane()}
async function fxHubEnter(id,dir=''){
  const seq=++fxh.seq;
  fxh.view.node.querySelector('.fx-list').replaceChildren(...skelRows(4,'skel-row slim'));
  const p=await fxLoadProject(id);
  if(seq!==fxh.seq)return;
  fxh.project=p;if(typeof fmGate==='function')fmGate(fxh.panel,p.id,true);fxh.extra.hidden=false;fxh.trim.hidden=!fxMayTrim()||!p.tree.count;
  fxHubResetPane();fxh.view.setTree(p.tree);if(dir)fxh.view.go(dir,false);fxHubAbout();
}
async function fxHubPick(path){
  const p=fxh.project;if(!p||!p.manifest[path])return;
  const file={project_id:p.id,revision:p.revision,path,hash:p.manifest[path],size:p.sizes[path],parts:p.parts.has(path)};
  fxh.view.mark(path);
  if(narrowFiles())return openFileDialog(file);
  fxh.file=file;fxh.about='';fxh.pname.textContent=path;fxh.pmeta.textContent=fileMeta(file);
  fxh.dl.href='api/blob/'+file.hash;fxh.dl.download=path.split('/').pop();fxh.openIn.hidden=fxh.expand.hidden=fxh.dl.hidden=false;
  await renderPreview(fxh.pbody,file);
}
/* Home's button and a way in from elsewhere: open the Projects page in Explorer mode, optionally inside one project. */
async function fileExplorerOpen(projectId){
  view('projects');
  if(!projects.length&&typeof refresh==='function')await refresh();
  fxHubInit();if(typeof ddHub==='function')ddHub(false);fxh.modes._set('explorer',true);
  if(projectId)await fxHubEnter(projectId);
}
function fxHomeButton(){
  const anchor=$('home-refresh');if(!anchor||$('home-explorer'))return;
  const b=el('button','File explorer','chip');b.id='home-explorer';b.type='button';
  b.title='Browse every project\'s folders and files';
  b.onclick=run(()=>fileExplorerOpen());
  const bar=$('home-view').querySelector('.widgets-bar');if(bar)bar.prepend(b);else anchor.after(b);   // beside Add widget, Arrange and Customize
}
fxHubInit();fxHomeButton();
