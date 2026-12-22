/* Settings by area, as a pilot (hub 1.210.0; UI-04 in docs/orchestration-roadmap.md).
   "Show settings by area" above Settings' search swaps the row of tabs for a list of seven areas, each naming the pages it holds: My
   workspace, Projects and automation, Computers and AI, Usage and limits, People and access, Storage and recovery, Hub administration.
   Choosing a page opens the same tab as before, under a trail (Settings › area › page) with Back to areas, which brings back what you had
   typed in the search. Every tab, link and route stays as it was; the areas only group them. Pages you may not open are left out of their
   area. The choice is kept per account (static/js/prefs.js). Every top-level name here starts with sg. Nothing here uses innerHTML. */
const SG_KEY='aihub.settings.layout';
const SG_AREAS=[
  ['My workspace','Appearance, your account and how you are told about things',['general','account']],
  ['Projects and automation','Project defaults, approvals, the board and how work is shared',['projects','approvals','tasks','teamwork','skills']],
  ['Computers and AI','Computers, agents, routing, environments and models',['infrastructure']],
  ['Usage and limits','Spending, budgets, alerts and when usage is flagged',['usage']],
  ['People and access','Who can sign in, keys, roles and security',['people','security']],
  ['Storage and recovery','Data use, retention, backups and restores',['data']],
  ['Hub administration','Updates, integrations and plugins',['updates','integrations','plugins']]];
let sgSearch='',sgArea='';
function sgMode(){const v=typeof prefGet==='function'?prefGet(SG_KEY,''):'';return v==='areas'?'areas':'tabs'}
// The areas with the pages shown to you (pure: exported for the node test).
function sgAreas(isShown,names){
  return SG_AREAS.map(([title,about,keys])=>({title,about,pages:keys.filter(isShown).map(k=>({key:k,label:names[k]||k}))})).filter(a=>a.pages.length);
}
function sgNames(){const o={};if(typeof SETTINGS_TABS!=='undefined')for(const [k,l] of SETTINGS_TABS)o[k]=l;return o}
function sgShown(k){const t=$('settings-tabs-'+k);return !!t&&!t.hidden}
function sgDraw(){
  const view=$('settings-view');if(!view)return;
  let box=$('sg-areas');
  const mode=sgMode();view.dataset.layout=mode;
  let sw=$('sg-switch');
  if(!sw){sw=el('button',undefined,'chip sg-switch');sw.id='sg-switch';sw.type='button';sw.onclick=()=>{if(typeof prefSet==='function')prefSet(SG_KEY,sgMode()==='areas'?'tabs':'areas');sgArea='';sgDraw()};
    const s=$('settings-search');s&&s.parentNode?s.parentNode.insertBefore(sw,s):view.prepend(sw)}
  sw.textContent=mode==='areas'?'Show the tabs':'Show settings by area';
  if(mode!=='areas'){box?.remove();$('sg-trail')?.remove();return}
  if(!box){box=el('div',undefined,'sg-areas');box.id='sg-areas';box.setAttribute('role','navigation');box.setAttribute('aria-label','Settings areas');sw.parentNode.insertBefore(box,sw.nextSibling)}
  let trail=$('sg-trail');
  if(sgArea){
    box.hidden=true;
    if(!trail){trail=el('nav',undefined,'sg-trail');trail.id='sg-trail';trail.setAttribute('aria-label','Where you are');box.parentNode.insertBefore(trail,box.nextSibling)}
    const back=el('button','Back to areas','link-button');back.type='button';
    back.onclick=()=>{sgArea='';const s=$('settings-search');if(s&&sgSearch){s.value=sgSearch;s.oninput&&s.oninput()}sgDraw();box.querySelector('button')?.focus?.()};
    const cur=typeof settingsTabs!=='undefined'&&settingsTabs?settingsTabs.current:'';
    trail.replaceChildren(el('span','Settings › '+sgArea+(cur?' › '+(sgNames()[cur]||cur):''),'small-note'),' ',back);
    return;
  }
  trail?.remove();box.hidden=false;
  const names=sgNames();
  box.replaceChildren(...sgAreas(sgShown,names).map(a=>{
    const sec=el('section',undefined,'sg-area');sec.append(el('h3',a.title),el('p',a.about,'muted small-note'));
    const row=el('div',undefined,'actions start');
    for(const p of a.pages){const b=el('button',p.label,'sm');b.type='button';b.onclick=()=>{const s=$('settings-search');sgSearch=s?s.value:'';sgArea=a.title;
      if(typeof openHubSettings==='function')openHubSettings(p.key);sgDraw()};row.append(b)}
    sec.append(row);return sec;
  }));
}
{
  const f=typeof window!=='undefined'?window.openHubSettings:null;
  if(typeof f==='function')window.openHubSettings=function(...a){const r=f.apply(this,a);try{sgDraw()}catch(e){}return r};
  if(typeof window!=='undefined'&&window.addEventListener)window.addEventListener('DOMContentLoaded',()=>{try{sgDraw()}catch(e){}});
}
