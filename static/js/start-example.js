/* Try an example (hub 1.197.0; the first vertical slice and UX-ONBOARD in docs/orchestration-roadmap.md, START-01 to START-05): a practice
   project that lives only in this page's memory. Someone who has never used an agent sees a one-line task ("The Getting started link points
   to a page that doesn't exist"), the files with the broken line, the proposed one-line fix, a check that runs over the sample files only and
   fails before and passes after, Accept in example with Undo, and a finish that says nothing was published. Start my project opens the
   ordinary New project form with an empty name; Finish throws the sample away; Try again starts over.
   It makes no request to the hub at all: no project, no task, no agent, no provider, no deploy, nothing stored but the explicit choice to skip
   the welcome card (localStorage aihub.example.skip). Reloading starts the example over.
   The welcome card shows on Home only after the hub said this account has no projects and no board work (a failed or empty read of something
   else never counts as a new hub), and never again once skipped or once there is real work.
   Every top-level name here starts with example. Nothing here uses innerHTML; the sample text is shown as text. */
const EXAMPLE_SKIP='aihub.example.skip';
const EXAMPLE_FILES=Object.freeze({
  'README.md':'# Sample notes\n\nA small sample to practise on.\n\n- [Getting started](docs/getting-start.md)\n- [Install](docs/install.md)\n',
  'docs/getting-started.md':'# Getting started\n\nOpen the README, then follow Install.\n',
  'docs/install.md':'# Install\n\nCopy the folder and open README.md.\n'});
const EXAMPLE_FIX={path:'README.md',from:'- [Getting started](docs/getting-start.md)',to:'- [Getting started](docs/getting-started.md)'};
let exampleState=null;
function exampleReset(){exampleState={files:{...EXAMPLE_FILES},step:'task',fixShown:false,checked:null,accepted:false}}
// The sample check: every Markdown link in a file points at a file of the sample. Deterministic, over the given files only.
function exampleCheck(files){
  const broken=[],seen=[];
  for(const [path,text] of Object.entries(files)){
    if(!path.endsWith('.md'))continue;
    const dir=path.includes('/')?path.slice(0,path.lastIndexOf('/')+1):'';
    for(const m of text.matchAll(/\[([^\]]+)\]\(([^)\s]+)\)/g)){
      const target=m[2];
      if(/^[a-z]+:/i.test(target)||target.startsWith('#'))continue;
      const full=(target.startsWith('/')?target.slice(1):dir+target).split('/').reduce((a,p)=>{if(p==='..')a.pop();else if(p&&p!=='.')a.push(p);return a},[]).join('/');
      seen.push(full);
      if(!Object.hasOwn(files,full))broken.push({file:path,label:m[1],target});
    }
  }
  return {passed:!broken.length,broken,links:seen.length};
}
function exampleApply(files,fix){
  const text=files[fix.path];
  if(typeof text!=='string'||!text.includes(fix.from))return null;
  return {...files,[fix.path]:text.replace(fix.from,fix.to)};
}
function exampleDialog(){
  let d=$('example-dialog');if(d)return d;
  d=el('dialog',undefined,'wide');d.id='example-dialog';d.setAttribute('aria-labelledby','example-title');
  const head=el('div',undefined,'dialog-head'),t=el('h2','Try an example');t.id='example-title';
  const label=el('p',undefined,'muted');label.append(el('span','Practice project','pill pill-info'),' Nothing here is saved, sent or spent. Closing it is harmless.');
  head.append(t,label);
  const body=el('div',undefined,'dialog-body example-body');body.id='example-body';body.setAttribute('aria-live','polite');
  const acts=el('div',undefined,'actions');acts.id='example-actions';
  d.append(head,body,acts);
  d.addEventListener('cancel',e=>{e.preventDefault();shut(d)});
  document.body.append(d);
  return d;
}
function exampleButton(label,cls,fn){const b=el('button',label,cls||'sm');b.type='button';b.onclick=()=>{fn();exampleDraw()};return b}
function exampleDraw(){
  const s=exampleState,body=$('example-body'),acts=$('example-actions');if(!s||!body)return;
  body.replaceChildren();acts.replaceChildren();
  const step=(n,title)=>{const h=el('h3',n+'. '+title,'example-step');body.append(h);return h};
  step(1,'The task');
  body.append(el('p',"The Getting started link points to a page that doesn't exist.",'example-task'));
  const files=el('ul',undefined,'example-files');
  for(const p of Object.keys(s.files))files.append(el('li',p));
  body.append(el('p','The sample has three files:','muted small-note'),files);
  const line=s.files['README.md'].split('\n').find(l=>l.includes('Getting started'));
  const show=el('pre',line,'example-line'+(s.accepted?'':' example-bad'));show.setAttribute('aria-label','README.md, the Getting started line');
  body.append(el('p','README.md, the line with the link:','muted small-note'),show);
  if(!s.fixShown){acts.append(exampleButton('See proposed fix','sm primary',()=>{s.fixShown=true}));exampleClose(acts);return}
  step(2,'The proposed fix');
  const diff=el('pre',undefined,'diff example-diff');
  diff.append(el('span','- '+EXAMPLE_FIX.from+'\n','del'),el('span','+ '+EXAMPLE_FIX.to,'add'));
  body.append(diff,el('p','One line changes. On a real project this would become a new saved version (a revision) that you can compare with the one before and restore.','muted small-note'));
  step(3,'Check the change');
  if(s.checked){
    const r=s.checked;
    const res=el('p',undefined,'example-result '+(r.passed?'ok':'bad'));res.setAttribute('role','status');
    res.append(el('strong',r.passed?'Sample check passed: ':'Sample check failed: '),
      r.passed?`all ${r.links} links point at files that exist.`:r.broken.map(b=>`${b.file} links "${b.label}" to ${b.target}, which is not in the sample`).join('; ')+'.');
    body.append(res,el('p','This check reads the sample files in this page only. It says nothing about a live agent or a real project.','muted small-note'));
  }else body.append(el('p','The check reads every link in the sample files and looks for the file it points at.','muted small-note'));
  if(!s.accepted){
    acts.append(exampleButton(s.checked?'Check again':'Check the change','sm',()=>{s.checked=exampleCheck(exampleApply(s.files,EXAMPLE_FIX)||s.files)}));
    if(s.checked?.passed)acts.append(exampleButton('Accept in example','sm primary',()=>{const next=exampleApply(s.files,EXAMPLE_FIX);if(next){s.before=s.files;s.files=next;s.accepted=true}}));
    exampleClose(acts);return;
  }
  step(4,'Done');
  const fin=el('p',undefined,'example-result ok');fin.setAttribute('role','status');
  fin.append(el('strong','You reviewed a change and checked the result. '),'Nothing was published.');
  body.append(fin,el('p','On a real project, accepting a change and deploying it are separate steps: an accepted change is saved, and it goes live only where the project deploys and someone approves that.','muted small-note'));
  acts.append(exampleButton('Undo','sm ghost',()=>{s.files=s.before;s.accepted=false}),
    exampleButton('Try again','sm ghost',()=>exampleReset()),
    exampleButton('Start my project','sm primary',()=>{shut($('example-dialog'));exampleState=null;exampleStartProject()}),
    exampleButton('Finish','sm',()=>{shut($('example-dialog'));exampleState=null}));
}
function exampleClose(acts){acts.append(exampleButton('Close','sm ghost',()=>{shut($('example-dialog'));exampleState=null}))}
function exampleStartProject(){
  const f=$('create-form');if(f&&f.reset)f.reset();
  if($('name'))$('name').value='';
  $('new-project').click();
}
function exampleOpen(){
  exampleReset();
  const d=exampleDialog();
  exampleDraw();openDialog(d);
  $('example-actions')?.querySelector('button')?.focus();
}
/* ---- the welcome card on Home ---- */
function exampleSkipped(){if(typeof prefGet==='function')return String(prefGet(EXAMPLE_SKIP,''))==='1';try{return localStorage.getItem(EXAMPLE_SKIP)==='1'}catch(e){return false}}
async function exampleWelcome(){
  let card=$('home-welcome');
  if(exampleSkipped()||currentView!=='home'||(typeof hcMode==='function'&&hcMode()==='simple')){card?.remove();return}   // Simpler Home has its own first-use part
  const who=typeof portalWho==='function'?await portalWho():null;
  if(!who||typeof portalMay!=='function'||!portalMay('list_projects',who))return;
  let list,board;
  try{list=await api('list_projects');board=portalMay('board_list',who)?await api('board_list',{done:1}):{columns:{}}}catch(e){return}   // a failed read is never a new hub
  const work=Object.values(board?.columns||{}).flat().length+(board?.items||[]).length;
  if(list.length||work){card?.remove();return}
  if(card)return;
  card=el('section',undefined,'panel home-welcome');card.id='home-welcome';card.setAttribute('aria-labelledby','home-welcome-title');
  const h=el('h2','What would you like to do?');h.id='home-welcome-title';
  const acts=el('div',undefined,'actions start');
  const b=(label,cls,fn)=>{const x=el('button',label,cls);x.type='button';x.onclick=run(fn);return x};
  acts.append(b('Try an example','primary',()=>exampleOpen()),b('Start a project','',()=>exampleStartProject()));
  if($('connections-tab')&&!$('connections-tab').hidden)acts.append(b('Open existing work','ghost',()=>connections()));   // work on a computer: Connect devices says how to bring it in
  const skip=b('Skip for now','link-button',()=>{if(typeof prefSet==='function')prefSet(EXAMPLE_SKIP,'1');else try{localStorage.setItem(EXAMPLE_SKIP,'1')}catch(e){}card.remove()});
  card.append(h,el('p','Try a practice project in this browser first (no agent, no cost, nothing saved), start your own, or connect a computer that already has work.','muted'),acts,skip);
  const box=$('home-overview');box?.parentNode?.insertBefore(card,box);
}
{
  const g=window.openProject;   // a project's Retry starter files belongs to that project only (static/js/projects.js)
  if(typeof g==='function')window.openProject=async function(id,...a){const r=await g.call(this,id,...a);if(typeof projectStarterRetry!=='undefined'&&projectStarterRetry&&current?.id!==projectStarterRetry.id)$('starter-retry')?.remove();return r};
  const f=window.view;
  if(typeof f==='function')window.view=function(name,...a){const r=f.call(this,name,...a);if(name==='home')exampleWelcome().catch(()=>{});else $('home-welcome')?.remove();return r};
}
