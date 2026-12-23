/* Project tools on the project page (hub 1.198.0; UX-PROJECT and UX-PERSONAL in docs/orchestration-roadmap.md, the project tools menu of
   UI-03). The tools that only lived in the Work Log's long list open from the project itself, with the same code (board.js wlTests,
   wlMergeQueue, wlGraph, wlControl and the rest): Tools, then the tool, is two actions. The tool opens in its own pop-up headed with the
   project and its revision; Back to project closes it and leaves the project tab, filters and scroll as they were. Viewing an older
   revision, the pop-up says first that the tools read the project as it is now. Each opening gets its own output, so a slow answer for one
   tool or project never lands in another.
   Pin a tool (the pin beside it) and it shows as its own button among the project's shortcuts, on this device only
   (localStorage aihub.project.pins); Restore default unpins all. A tool you may no longer use leaves the menu and the pins, since each is
   shown only when your key may read its data. Every top-level name here starts with pt. Nothing here uses innerHTML. */
const PT_PINS='aihub.project.pins';
const PT_TOOLS=[
  {key:'tests',label:'Tests',about:'Scheduled tests on a pinned revision',op:'maint_tests_get',open:(o,p)=>wlTests(o,p)},
  {key:'changes',label:'Changes',about:'Queued changes tested together',op:'merge_queue_view',open:(o,p)=>wlMergeQueue(o,p)},
  {key:'graph',label:'Graph',about:'Packages, tests, services and releases',op:'graph_view',open:(o,p)=>wlGraph(o,p)},
  {key:'automation',label:'Automation',about:'What may run by itself, when and within which spending',op:'control_get',open:(o,p)=>wlControl(o,p)},
  {key:'bisect',label:'Find the breaking revision',about:'Run a scheduled test on revisions in between',op:'bisect_list',open:(o,p)=>wlBisect(o,p)},
  {key:'release',label:'Release safeguards',about:'Stage, watch and roll back',op:'release_status',open:(o,p)=>wlRelease(o,p)},
  {key:'decisions',label:'Decisions',about:"The project's decisions for agents",op:'decisions_list',open:(o,p)=>wlDecisions(o,p)},
  {key:'fixtures',label:'Fixtures',about:'Private test data and services',op:'fixtures_list',open:(o,p)=>wlFixtures(o,p)},
  {key:'why',label:'Why a setting wins',about:'Spending caps, internet and automation: what holds and why',op:'setting_effective',open:(o,p)=>typeof seTool==='function'&&seTool(o,p)},   // 1.208.0 (UX-21)
  {key:'progress',label:'Show progress to someone',about:'A page they open without an account',op:'progress_preview',open:(o,p)=>progressInto(o,p)}];   // 1.260.0 (static/js/progress-page.js)
let ptGen=0;
function ptPins(){   // 1.205.0 (UX-16): static/js/prefs.js keeps them per account, for this visit when the browser will not
  let v=typeof prefGet==='function'?prefGet(PT_PINS,[]):null;
  if(v===null)try{v=JSON.parse(localStorage.getItem(PT_PINS)||'[]')}catch(e){v=[]}
  return Array.isArray(v)?v.filter(k=>PT_TOOLS.some(t=>t.key===k)):[];
}
function ptSavePins(list){if(typeof prefSet==='function')return prefSet(PT_PINS,list);try{localStorage.setItem(PT_PINS,JSON.stringify(list))}catch(e){notice('Pins changed for this visit only.')}}
// The tools this key may use: a tool is shown only when its first read is allowed (and its code is on this page).
function ptAllowed(who){return PT_TOOLS.filter(t=>typeof t.open==='function'&&(typeof portalMay!=='function'||portalMay(t.op,who)))}
function ptDialog(){
  let d=$('ptool-dialog');if(d)return d;
  d=el('dialog',undefined,'wide');d.id='ptool-dialog';d.setAttribute('aria-labelledby','ptool-title');
  const head=el('div',undefined,'dialog-head'),t=el('h2');t.id='ptool-title';const meta=el('p',undefined,'muted');meta.id='ptool-meta';head.append(t,meta);
  const body=el('div',undefined,'dialog-body');body.id='ptool-body';
  const acts=el('div',undefined,'actions');const back=el('button','Back to project','sm');back.type='button';back.onclick=()=>shut(d);acts.append(back);
  d.append(head,body,acts);d.addEventListener('cancel',e=>{e.preventDefault();shut(d)});d.addEventListener('close',()=>{ptGen++});
  document.body.append(d);return d;
}
async function ptOpen(key){
  const tool=PT_TOOLS.find(t=>t.key===key);if(!tool||!current)return;
  const pid=current.id,name=current.name,rev=current.selected_revision,old=current.selected_revision!==current.revision,gen=++ptGen;
  const d=ptDialog(),body=$('ptool-body');
  $('ptool-title').textContent=tool.label;
  $('ptool-meta').textContent=name+' · revision '+rev+(old?' (an older revision)':' (latest)');
  body.replaceChildren();
  if(old)body.append(el('p','You are viewing revision '+rev+'. This tool reads the project as it is now, at revision '+current.revision+'.','banner banner-warn'));
  const out=el('div'),loading=el('p','Loading…','muted small-note');loading.setAttribute('role','status');
  body.append(loading,out);
  openDialog(d);
  try{await tool.open(out,pid)}
  catch(e){if(gen===ptGen){loading.textContent='Could not open '+tool.label+': '+(e.message||'try again')+'.';const r=el('button','Retry','sm');r.type='button';r.onclick=run(()=>ptOpen(key));loading.after(r)}return}
  if(gen!==ptGen||!current||current.id!==pid){out.remove();return}   // closed, or another tool or project since: drop this answer
  loading.remove();
}
function ptMenu(bar,tools){
  const wrap=el('div',undefined,'hc-new pt-tools'),b=el('button','Tools','ghost sm');b.type='button';b.id='project-tools';
  b.setAttribute('aria-haspopup','menu');b.setAttribute('aria-expanded','false');
  const menu=el('div',undefined,'hc-menu pt-menu');menu.setAttribute('role','menu');menu.hidden=true;menu.id='project-tools-menu';
  const close=focus=>{menu.hidden=true;b.setAttribute('aria-expanded','false');if(focus)b.focus()};
  const draw=()=>{
    const pins=ptPins(),rows=[];
    for(const t of tools){
      const row=el('div',undefined,'pt-row');
      const go=el('button',undefined,'hc-menu-item');go.type='button';go.setAttribute('role','menuitem');go.append(el('strong',t.label),el('small',t.about,'muted'));
      go.onclick=run(async()=>{close(false);await ptOpen(t.key)});
      const on=pins.includes(t.key),pin=el('button',on?'Unpin':'Pin','link-button pt-pin');pin.type='button';
      pin.setAttribute('aria-pressed',String(on));pin.setAttribute('aria-label',(on?'Unpin ':'Pin ')+t.label+' to the project shortcuts');
      pin.onclick=()=>{ptSavePins(on?pins.filter(k=>k!==t.key):[...pins,t.key]);draw();ptPinned(bar,tools)};
      row.append(go,pin);rows.push(row);
    }
    const reset=el('button','Restore default','link-button pt-reset');reset.type='button';reset.hidden=!pins.length;
    if(pins.length&&typeof prefLasts==='function')reset.title='Pins: '+prefLasts();
    reset.onclick=()=>{ptSavePins([]);draw();ptPinned(bar,tools)};
    menu.replaceChildren(...rows,reset);
  };
  b.onclick=()=>{if(!menu.hidden)return close(false);draw();menu.hidden=false;b.setAttribute('aria-expanded','true');menu.querySelector('[role=menuitem]')?.focus()};
  menu.addEventListener('keydown',e=>{
    const all=[...menu.querySelectorAll('[role=menuitem]')],i=all.indexOf(document.activeElement);
    if(e.key==='Escape'){e.preventDefault();close(true)}
    else if(e.key==='ArrowDown'){e.preventDefault();all[(i+1)%all.length]?.focus()}
    else if(e.key==='ArrowUp'){e.preventDefault();all[(i-1+all.length)%all.length]?.focus()}
  });
  document.addEventListener('click',e=>{if(!menu.hidden&&!wrap.contains(e.target))close(false)});
  wrap.append(b,menu);return wrap;
}
function ptPinned(bar,tools){
  for(const x of [...bar.querySelectorAll('.pt-pinned')])x.remove();
  const before=bar.querySelector('.pt-tools');
  for(const k of ptPins()){
    const t=tools.find(x=>x.key===k);if(!t)continue;   // a tool this key may no longer use stays out
    const b=el('button',t.label,'ghost sm pt-pinned');b.type='button';b.onclick=run(()=>ptOpen(k));
    bar.insertBefore(b,before);
  }
}
async function ptAdd(project){
  if(!project||typeof portalWho!=='function')return;
  const who=await portalWho();
  if(!current||current.id!==project.id)return;
  const tools=ptAllowed(who);if(!tools.length)return;
  let bar=$('project-shortcuts');
  if(!bar){bar=el('div',undefined,'actions project-shortcuts');bar.id='project-shortcuts';bar.setAttribute('role','group');bar.setAttribute('aria-label','Project shortcuts');$('historical-banner').before(bar)}
  bar.querySelector('.pt-tools')?.remove();
  bar.append(ptMenu(bar,tools));ptPinned(bar,tools);
}
{
  const f=window.projectShortcuts;
  if(typeof f==='function')window.projectShortcuts=function(project,...a){const r=f.call(this,project,...a);ptAdd(project).catch(()=>{});return r};
}
