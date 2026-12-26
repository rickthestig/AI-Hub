/* Where a plugin's screens show in the portal (hub 1.310.0, docs/plugins.md; the screen itself is static/js/plugin-host.js).
   - A project's page: a tab for each screen that works there while there are one or two, else one tab Plugins with a chooser. The hub says which there are
     (plugin_screens). A screen is made when its tab is opened, stays while you move between the tabs of that project, and closes when you leave the project; one
     that holds unsaved changes stays until you come back, or asks before another project opens.
   - The address: #project/<id>/plugin.<plugin>.<screen>[/<revision>][/~<what the screen keeps there>], written and opened by static/js/route.js.
   - The file preview: a button above a file that a plugin can open.   - Jump to: every screen you may open.
   Every top-level name starts with pluginTabs. */
let pluginTabsList=null,pluginTabsDirect=null,pluginTabsPick='',pluginTabsDrawn=Promise.resolve(),pluginTabsStale=false,pluginTabsWrite=0;
const pluginTabsMounts=new Map(),pluginTabsParams=new Map(),pluginTabsKnown=new Map();   // by plugin.<plugin>.<screen>; what the hub said, by project
const PLUGIN_TABS_ID=/^[a-z0-9][a-z0-9-]{0,31}$/,PLUGIN_TABS_KEEP=60000;
/* What the hub offers in a project ('' for the screens of the whole hub), or null when it cannot say. Asked again after a minute, or at once with fresh. */
function pluginTabsRead(project,fresh){
  if(typeof portalMay==='function'&&!portalMay('plugin_screens'))return Promise.resolve(null);
  const had=pluginTabsKnown.get(project);if(had&&!fresh&&Date.now()-had.at<PLUGIN_TABS_KEEP)return had.p;
  const got={at:Date.now(),list:had&&had.list},p=got.p=api('plugin_screens',project?{project_id:project}:{}).then(r=>got.list=pluginTabsClean(r),()=>{if(pluginTabsKnown.get(project)===got)pluginTabsKnown.delete(project);return null});
  pluginTabsKnown.set(project,got);if(pluginTabsKnown.size>30)pluginTabsKnown.delete(pluginTabsKnown.keys().next().value);
  return p;
}
function pluginTabsClean(r){
  const ok=(p,s)=>PLUGIN_TABS_ID.test(p)&&PLUGIN_TABS_ID.test(s),line=(s,n)=>pluginHostLine(s,n);
  return {screens:(r.screens||[]).filter(s=>ok(s.plugin,s.key)).map(s=>({...s,id:`plugin.${s.plugin}.${s.key}`,name:line(s.name,60)||s.plugin,title:line(s.title,40)||s.key})),
    opens:(r.opens||[]).filter(o=>ok(o.plugin,o.screen)).map(o=>({...o,label:line(o.label,60)||'Open in '+(line(o.name,40)||o.plugin)}))};
}
function pluginTabsPage(plugin,screen,project,params){const t=pluginParamsText(params);return 'static/plugin.html#'+plugin+'/'+screen+(project?'/'+encodeURIComponent(project):'')+(t?'/'+t:'')}
/* ---- the tabs of the open project ---- */
function pluginTabsBlank(){   // projectPanelsBlank in detail.js: another project comes
  for(const m of pluginTabsMounts.values())m.host.close();
  pluginTabsMounts.clear();pluginTabsParams.clear();pluginTabsList=pluginTabsDirect=null;pluginTabsPick='';pluginTabsStale=false;
  for(const b of detailTabs().filter(b=>/^plugin/.test(b.dataset.pane))){$('pane-'+b.dataset.pane)?.remove();b.remove()}
}
function pluginTabsRender(){
  const id=current.id;
  return pluginTabsDrawn=pluginTabsRead(id,!pluginTabsList).then(r=>{if(r&&current&&current.id===id)pluginTabsDraw(r)});
}
function pluginTabsDraw(r){
  const list=pluginTabsList=r.screens.filter(s=>s.where==='project'),has=new Set(list.map(s=>s.id));
  if(pluginTabsDirect===null||!pluginTabsMounts.size)pluginTabsDirect=list.length<=2;   // it does not turn round under a screen that is open
  const twice=t=>list.filter(s=>s.title===t).length>1,want=!list.length?[]:pluginTabsDirect?list.map(s=>[s.id,twice(s.title)?`${s.title} (${s.name})`:s.title]):[['plugins','Plugins']],names=want.map(w=>w[0]);
  for(const [k,m] of [...pluginTabsMounts])if(!has.has(k)){m.host.close();m.slot.remove();pluginTabsMounts.delete(k)}
  if(!has.has(pluginTabsPick))pluginTabsPick=list.length?list[0].id:'';
  const on=detailPane,had=detailTabs().filter(b=>/^plugin/.test(b.dataset.pane));
  for(const b of had)if(!names.includes(b.dataset.pane)){$('pane-'+b.dataset.pane).remove();b.remove()}
  for(const [pane,label] of want){
    let b=$('tab-'+pane);
    if(!b){
      b=el('button');b.id='tab-'+pane;b.type='button';b.dataset.pane=pane;b.tabIndex=-1;b.setAttribute('role','tab');b.setAttribute('aria-controls','pane-'+pane);b.setAttribute('aria-selected','false');
      const box=el('div',undefined,'pane plugin-pane');box.id='pane-'+pane;box.hidden=true;box.setAttribute('role','tabpanel');box.setAttribute('aria-labelledby',b.id);
      detailTabWire(b);$('tab-settings').before(b);$('pane-settings').before(box);
    }
    if(b.textContent!==label)b.textContent=label;
  }
  if(!pluginTabsDirect&&list.length)pluginTabsChooser();
  if(/^plugin/.test(on)&&!names.includes(on)){showPane('overview');notice('That plugin\'s screen is not open in this project any more.')}
  else if(/^plugin/.test(on))pluginTabsShown(on);
  moveTabIndicator();
}
function pluginTabsChooser(){
  const pane=$('pane-plugins');let bar=pane.querySelector('.plugin-choose');
  if(!bar){bar=el('div',undefined,'plugin-choose');bar.setAttribute('role','group');bar.setAttribute('aria-label','Screens of plugins');pane.prepend(bar)}
  bar.replaceChildren(...pluginTabsList.map(s=>{
    const b=el('button',undefined,'chip');b.type='button';b.append(el('span',s.title),el('span',' '+s.name,'muted'));b.dataset.screen=s.id;b.setAttribute('aria-pressed',String(s.id===pluginTabsPick));
    b.onclick=()=>{pluginTabsPick=s.id;pluginTabsShown('plugins');if(typeof routeWrite==='function')routeWrite()};return b;
  }));
}
/* A tab of the project was opened (showPane): its screen is made or shown, the others wait. */
function pluginTabsShown(pane){
  const mine=/^plugin/.test(pane),key=pane==='plugins'?pluginTabsPick:mine?pane:'',s=key&&(pluginTabsList||[]).find(x=>x.id===key);
  for(const [k,m] of pluginTabsMounts)if(k!==key){m.host.hide();m.slot.hidden=true}
  if(pane==='plugins')for(const b of $('pane-plugins').querySelectorAll('.plugin-choose button'))b.setAttribute('aria-pressed',String(b.dataset.screen===key));
  if(!mine&&pluginTabsStale&&current&&current.selected_revision===current.revision){pluginTabsStale=false;projectReload(current.id).catch(e=>notice(e.message,true))}   // a screen saved files
  if(!s||currentView!=='detail'||!current)return;
  const m=pluginTabsMounts.get(key);
  if(m){m.slot.hidden=false;m.host.show();pluginTabsFit();return}
  const id=current.id,slot=el('section',undefined,'plugin-slot'),bar=el('div',undefined,'plugin-bar'),own=el('a','Open in its own tab','button ghost sm'),box=el('div');
  slot.setAttribute('aria-label',s.title);own.target='_blank';own.rel='noopener';own.href=pluginTabsPage(s.plugin,s.key,id,pluginTabsParams.get(key));
  bar.append(el('span','From the plugin '+s.name,'muted'),own);slot.append(bar,box);$('pane-'+pane).append(slot);
  const host=pluginMount(box,{plugin:s.plugin,screen:s.key,project:id,params:pluginTabsParams.get(key)||{},
    onParams:p=>{pluginTabsParams.set(key,p);own.href=pluginTabsPage(s.plugin,s.key,id,p);clearTimeout(pluginTabsWrite);pluginTabsWrite=setTimeout(()=>{if(typeof routeWrite==='function')routeWrite('replace')},250)},
    onScreens:r=>{const now=pluginTabsClean(r),names=l=>JSON.stringify(l.map(x=>[x.id,x.title,x.name]));if(current&&current.id===id&&pluginTabsList&&now.screens.some(x=>x.id===key)&&names(now.screens.filter(x=>x.where==='project'))!==names(pluginTabsList))pluginTabsDraw(now)},   // a screen that is gone says so itself, and its tab goes the next time the project is drawn
    onSaved:r=>{pluginTabsStale=true;if(typeof nrHeard==='function')nrHeard('patch_files',{project_id:id},r)},openFile:path=>pluginTabsOpenFile(id,path),openTask:t=>boardOpen(t)});
  pluginTabsMounts.set(key,{host,slot,own});pluginTabsFit();
}
/* A screen is as tall as the window has room below what stands above it, so the foot of its pop-ups is in sight. Where there is little room the page scrolls to it when it is used. */
function pluginTabsFit(){
  for(const m of pluginTabsMounts.values()){const n=m.slot.hidden?null:m.slot.querySelector('.ph');if(n)n.style.setProperty('--ph-top',Math.max(0,Math.round(n.getBoundingClientRect().top+window.scrollY))+'px')}
}
window.addEventListener('resize',()=>pluginTabsFit());
window.addEventListener('blur',()=>setTimeout(()=>{const f=document.activeElement;if(f&&f.className==='ph-frame'&&f.closest('.plugin-slot')){pluginTabsFit();f.closest('.ph').scrollIntoView({block:'nearest'})}},350));   // after the press, so that nothing moves under it
function pluginTabsView(name){   // the project's page was left (views.js)
  if(name==='detail')return;
  for(const [k,m] of [...pluginTabsMounts]){
    if(m.host.dirty()){m.host.hide();notice(m.host.name()+' holds changes that are not saved. It waits for you in the project.');continue}
    m.host.close();m.slot.remove();pluginTabsMounts.delete(k);
  }
}
/* Another project is about to open: false when nothing is lost, else the question. */
function pluginTabsLeave(id){
  const m=current&&current.id!==id&&[...pluginTabsMounts.values()].find(m=>m.host.dirty());
  return m?pluginTabsLose(m.host.name()):false;
}
async function pluginTabsLose(name){return await askYesNo({title:'Leave without saving?',text:name+' holds changes in this project that are not saved.',yes:'Leave without saving',no:'Stay',danger:true})}
async function pluginTabsOpenFile(id,path){
  const p=await fxLoadProject(id);
  if(!Object.prototype.hasOwnProperty.call(p.manifest,path))throw Error('That file is not in the project.');
  openFileDialog({project_id:id,revision:p.revision,path,hash:p.manifest[path],size:p.sizes[path],parts:p.parts.has(path)}).catch(e=>notice(e.message,true));
}
/* ---- the address ---- */
function pluginTabsPlace(){
  if(!/^plugin/.test(detailPane))return null;
  const key=detailPane==='plugins'?pluginTabsPick||'plugins':detailPane;return {pane:key,params:pluginParamsText(pluginTabsParams.get(key))};
}
function pluginTabsOpen(key,params){   // show one screen of the open project; params: what it is to show, when that is said
  const s=(pluginTabsList||[]).find(x=>x.id===key);if(!s)return false;
  if(params){pluginTabsParams.set(key,params);const m=pluginTabsMounts.get(key);if(m){m.host.send('params',params);m.own.href=pluginTabsPage(s.plugin,s.key,current.id,params)}}
  if(!pluginTabsDirect)pluginTabsPick=key;
  const pane=pluginTabsDirect?key:'plugins';if(detailPane!==pane)showPane(pane);else pluginTabsShown(pane);
  return true;
}
async function pluginTabsGo(id,pane,last,move){   // route.js: an address names a screen
  await pluginTabsDrawn;
  if(move!==routeSeq||!current||current.id!==id)return;
  if(pane==='plugins'&&pluginTabsList&&pluginTabsList.length)pane=pluginTabsPick;
  if(pluginTabsOpen(pane,pluginParamsRead(last)))return;
  if(/^plugin/.test(detailPane))showPane('overview');
  notice('That plugin\'s screen is not open in this project. It may be turned off, or not picked for it.');
}
/* From anywhere: open a screen, in its project's page or, for one of the whole hub, on a page of its own. */
async function pluginTabsStart(s,project,params){
  if(s.where==='hub'){window.open(pluginTabsPage(s.plugin,s.key,project,params),'_blank','noopener');return}
  if(!(currentView==='detail'&&current&&current.id===project))await openProject(project);
  await pluginTabsDrawn;
  if(current&&current.id===project&&!pluginTabsOpen(`plugin.${s.plugin}.${s.key}`,params))notice('That plugin\'s screen is not open in this project.');
  if(typeof routeWrite==='function')routeWrite();
}
/* ---- a file that a plugin can open: a button above its preview (renderPreview in files.js) ---- */
async function pluginTabsFile(box,file){
  if(box._pluginRow){box._pluginRow.remove();box._pluginRow=null}
  if(!file||!file.project_id||typeof fileLinkNewest==='function'&&!fileLinkNewest(file))return;   // a plugin opens files as they are now
  const seq=box._seq,r=await pluginTabsRead(file.project_id),ext=fileExt(file.path);if(!r||box._seq!==seq||!box.parentNode)return;
  const hits=r.opens.filter(o=>o.type===ext&&r.screens.some(s=>s.plugin===o.plugin&&s.key===o.screen)).slice(0,3);if(!hits.length)return;
  const row=box._pluginRow=el('div',undefined,'actions start plugin-open');
  row.append(...hits.map((o,i)=>{
    const b=el('button',o.label,i?'':'primary');b.type='button';
    b.onclick=busyHandler(b,async()=>{const d=$('file-dialog');if(d&&d.open&&d.contains(b))shut(d);await pluginTabsStart(r.screens.find(s=>s.plugin===o.plugin&&s.key===o.screen),file.project_id,{file:file.path})});return b;
  }));
  box.before(row);
}
/* ---- Jump to ---- */
if(typeof window==='object'){
  window.jumpToExtras=window.jumpToExtras||[];
  window.jumpToExtras.push(()=>{
    pluginTabsRead('');const hub=(pluginTabsKnown.get('')||{}).list,here=currentView==='detail'&&current&&pluginTabsList;   // what is known now; the rest is there the next time
    return [...(here||[]).map(s=>[s,current.id,current.name]),...(hub?hub.screens.filter(s=>s.where==='hub').map(s=>[s,'','']):[])]
      .map(([s,project,name])=>({label:s.title+(name?' in '+name:''),hint:'Plugin',words:'plugin screen '+s.name,run:run(()=>pluginTabsStart(s,project))}));
  });
  setTimeout(()=>{if(!document.hidden)pluginTabsRead('')},4000);
}
