/* Settings pages and tabs (hub 1.27.0). The hub's own Settings page (General, Security, Projects), opened from Settings, then All settings,
   or from Jump to; a Settings tab on every project (static/index.html #pane-settings: access and limits, the state page settings, archive or
   delete); and tabs that split the crowded views, Connect devices (Computers, Add a computer, Apps, Tasks) and Skills (Library, Add skills,
   Who gets which). Every tab bar is built like the project tabs: a tablist, arrow keys, the sliding underline. Panels that other scripts add
   later find their tab by what they hold, so those scripts need not know about the tabs; revealIn(node) shows the tab that holds a node before
   it takes focus. Both looks load this script, after the scripts whose panels it moves and before app.js. */
/* ---- A tab bar like the project tabs ---- */
const tabBars=[];
function tabBar(id,label,tabs,onSelect){
  const wrap=el('div',undefined,'subnav-wrap view-tabs'),bar=el('div',undefined,'subnav'),ind=el('span',undefined,'subnav-indicator');
  bar.id=id;bar.setAttribute('role','tablist');bar.setAttribute('aria-label',label);ind.setAttribute('aria-hidden','true');bar.append(ind);
  const buttons=tabs.map(([key,text],i)=>{
    const b=el('button',text);b.type='button';b.id=id+'-'+key;b.dataset.tab=key;b.setAttribute('role','tab');
    b.setAttribute('aria-selected',String(!i));b.tabIndex=i?-1:0;bar.append(b);return b;
  });
  wrap.append(bar);
  const t={wrap,bar,buttons,current:tabs[0][0]};
  t.move=()=>{
    const b=bar.querySelector('[aria-selected="true"]');if(!b||!b.offsetWidth)return;
    ind.style.transform=`translateX(${b.offsetLeft}px) scaleX(${b.offsetWidth/100})`;
    requestAnimationFrame(()=>bar.classList.add('ready'));
  };
  t.select=(key,focus)=>{
    if(!buttons.some(b=>b.dataset.tab===key))key=tabs[0][0];
    const changed=key!==t.current;t.current=key;
    for(const b of buttons){
      const on=b.dataset.tab===key;b.setAttribute('aria-selected',String(on));b.tabIndex=on?0:-1;
      if(on&&focus)b.focus();
      if(on&&b.scrollIntoView&&bar.scrollWidth>bar.clientWidth)b.scrollIntoView({block:'nearest',inline:'nearest'});
    }
    t.move();onSelect(key,changed);
  };
  buttons.forEach((b,i)=>{
    b.onclick=()=>t.select(b.dataset.tab);
    b.onkeydown=e=>{
      let j=null;
      if(e.key==='ArrowRight')j=(i+1)%buttons.length;else if(e.key==='ArrowLeft')j=(i-1+buttons.length)%buttons.length;else if(e.key==='Home')j=0;else if(e.key==='End')j=buttons.length-1;
      if(j!==null){e.preventDefault();t.select(buttons[j].dataset.tab,true)}
    };
  });
  tabBars.push(t);
  return t;
}
addEventListener('resize',()=>{for(const t of tabBars)t.move()});
// A view that was hidden had no width to measure: place its underline once it shows.
new MutationObserver(()=>requestAnimationFrame(()=>{for(const t of tabBars)t.move()})).observe(document.body,{attributes:true,attributeFilter:['data-view']});

/* ---- Tabs over a crowded view: each panel goes under the tab its contents name (the panels inside a .columns pair one by one) ---- */
const viewTabSets={};
function viewTabs(name,label,tabs,classify){
  const view=$(name+'-view');
  if(!view||viewTabSets[name])return null;
  let queued=false;
  const empty=el('p','Nothing here yet.','muted small-note tab-empty');empty.hidden=true;
  const units=()=>{const out=[];for(const n of view.children){if(n===t.wrap||n===empty)continue;if(n.classList.contains('columns'))out.push(...n.children);else out.push(n)}return out};
  const sort=()=>{
    queued=false;
    let shown=0;
    for(const n of units()){
      if(!n.dataset.viewTab)n.dataset.viewTab=classify(n)||tabs[0][0];
      n.classList.toggle('tab-off',n.dataset.viewTab!==t.current);
      if(n.dataset.viewTab===t.current&&!n.hidden)shown++;
    }
    if(empty.hidden!==!!shown)empty.hidden=!!shown;   // only on a change: setting it is a mutation the observer below sees
    for(const c of view.querySelectorAll(':scope>.columns')){
      const on=[...c.children].filter(k=>!k.classList.contains('tab-off')&&!k.hidden).length;
      c.classList.toggle('tab-off',!on);c.classList.toggle('one-col',on===1);
    }
    let first=true;   // what shows first under the bar needs no gap above it
    for(const n of view.children){
      n.classList.remove('tab-first');
      if(n===t.wrap||n.hidden||n.classList.contains('tab-off'))continue;
      if(first){n.classList.add('tab-first');first=false}
    }
  };
  const later=()=>{if(!queued){queued=true;requestAnimationFrame(sort)}};
  const t=tabBar(name+'-tabs',label,tabs,(key,changed)=>{
    sort();
    if(changed)for(const n of view.children)if(n!==t.wrap&&!n.classList.contains('tab-off')&&!n.hidden)anim(n,[{opacity:0,transform:'translateY(6px)'},{opacity:1,transform:'none'}],{duration:240});
  });
  view.prepend(t.wrap);t.wrap.after(empty);view.classList.add('has-tabs');
  // Panels arrive and show themselves later (task inbox, routines, agents now ...): place them when they do.
  const inColumns=n=>n&&n.parentNode===view&&n.classList.contains('columns');
  new MutationObserver(records=>{
    for(const r of records){
      const n=r.target;   // a panel added to the view or to one of its .columns, or one of them shown or hidden
      if(r.type==='childList'?n===view||inColumns(n):n.parentNode===view||inColumns(n.parentNode)){later();return}
    }
  }).observe(view,{childList:true,subtree:true,attributes:true,attributeFilter:['hidden']});
  sort();
  return viewTabSets[name]=t;
}
/* Show the tab that holds node (before focusing it): a view's tabs, the Settings page or a project's tabs. */
function revealIn(node){
  if(!node||!node.closest)return;
  for(const [name,t] of Object.entries(viewTabSets)){
    const unit=$(name+'-view').contains(node)?node.closest('[data-view-tab]'):null;
    if(unit&&unit.dataset.viewTab!==t.current)t.select(unit.dataset.viewTab);
  }
  const sp=node.closest('#settings-view .pane');
  if(sp&&settingsTabs&&sp.hidden)settingsTabs.select(sp.id.replace('settings-pane-',''));
  const dp=node.closest('#detail-view .pane');
  if(dp&&dp.hidden&&typeof showPane==='function')showPane(dp.id.replace('pane-',''));
}

/* ---- Connect devices: Computers, Add a computer, Apps, Tasks (both looks; the classic look's panels sort the same way) ---- */
viewTabs('connections','Connect devices sections',[['computers','Computers'],['add','Add a computer'],['apps','Apps'],['tasks','Tasks']],n=>{
  if(['prompt-handoffs','task-inbox','routines'].includes(n.id))return 'tasks';
  if(['computers-panel','now-devices','computer-activity'].includes(n.id)||n.querySelector('#tokens'))return 'computers';
  if(n.querySelector('#connector-url,#connectors'))return 'apps';
  if(n.querySelector('#signin-form,#token-form,a[href$="client/aihub.py"]'))return 'add';
  return 'computers';
});
/* ---- Skills: Library, Add skills, Who gets which ---- */
viewTabs('skills','Skills sections',[['library','Library'],['add','Add skills'],['sharing','Who gets which']],n=>{
  if(n.id==='skill-subs-panel')return 'sharing';
  if(n.parentNode&&n.parentNode.classList.contains('columns'))return 'add';
  return 'library';
});
// The access settings moved to Settings, Security: say so where they were, under Your computers.
{
  const where=$('update-note');
  if(where){
    const p=el('p',undefined,'muted small-note moved-note');p.id='access-moved';
    const go=el('button','Settings, Security','link-button');go.type='button';go.onclick=()=>openHubSettings('security');
    p.append('New keys and apps, device signatures, deploy approval and who may send work: ',go,'.');
    where.after(p);
  }
}

/* ---- The hub's Settings page ---- */
const SETTINGS_TABS=[['general','General'],['security','Security'],['projects','Projects']];
const DEFAULT_MERGE=[['off','Only when I press Merge'],['on_save','After every save'],['on_deploy','After a home computer deploys']];
let settingsTabs=null;
function settingsPanel(pane,id,title,text){
  const p=el('article',undefined,'panel');p.id=id;
  p.append(el('h3',title));if(text)p.append(el('p',text,'muted small-note'));
  $('settings-pane-'+pane).append(p);
  return p;
}
function settingsField(label,input){const l=el('label',label);l.append(input);return l}
function settingsBuild(){
  let v=$('settings-view');
  if(!v){v=el('section',undefined,'view');v.id='settings-view';v.hidden=true;$('main').append(v)}   // a page saved before hub 1.27.0
  settingsTabs=tabBar('settings-tabs','Settings sections',SETTINGS_TABS,(key,changed)=>{
    for(const [k] of SETTINGS_TABS)$('settings-pane-'+k).hidden=k!==key;
    if(changed)anim($('settings-pane-'+key),[{opacity:0,transform:'translateY(6px)'},{opacity:1,transform:'none'}],{duration:240});
    run(()=>settingsLoad(key))();
  });
  v.replaceChildren(settingsTabs.wrap);
  for(const [k] of SETTINGS_TABS){
    const p=el('div',undefined,'pane');p.id='settings-pane-'+k;p.setAttribute('role','tabpanel');p.setAttribute('aria-labelledby','settings-tabs-'+k);p.hidden=k!=='general';
    $('settings-tabs-'+k).setAttribute('aria-controls',p.id);v.append(p);
  }
  // General: the hub's name and links (hub-identity.js keeps the dialog), and the switches from the Settings menu.
  const hub=settingsPanel('general','settings-identity','Name and links','For everyone who opens this hub. The name shows in the browser tab, the sidebar and on the sign-in pages; the links show under the sections.');
  const summary=el('div',undefined,'rows');summary.id='settings-identity-summary';
  const change=el('button','Change name and links');change.id='settings-identity-change';change.type='button';
  change.onclick=()=>{const b=$('identity-toggle');if(b)b.click()};
  const row=el('div',undefined,'actions start');row.append(change);hub.append(summary,row);
  const look=settingsPanel('general','settings-appearance','Appearance','Theme, colours and motion are kept in this browser only. The look is one setting for the whole hub, and switching it reloads the page.');
  const mirrors=el('div',undefined,'actions start settings-mirrors');mirrors.id='settings-mirrors';look.append(mirrors);
  // Security: sign-in, the access settings (connections.js builds them in #security-access) and the portal audit log.
  const signin=settingsPanel('security','settings-signin','Sign-in','How you sign in to this portal and approve new computers and apps: passkeys, or a password with an authenticator code.');
  const links=el('div',undefined,'actions start');
  for(const [text,href] of [['Sign-in and passkeys','static/login-setup.html'],['Add a passkey','static/login-setup.html#passkeys'],['Password and authenticator','static/login-setup.html#password']]){
    const a=el('a',text,'button');a.href=href;links.append(a);
  }
  signin.append(links);
  const access=el('div');access.id='security-access';$('settings-pane-security').append(access);
  const audit=settingsPanel('security','settings-audit','Portal audit log','Changes made from this portal, newest first.');
  const list=el('div');list.id='audit-list';audit.append(list);
  // Projects: the state page defaults for every project without its own, and a way into one project's Settings tab.
  const defaults=settingsPanel('projects','settings-state-defaults','Project state defaults','How every project keeps its state page, history archive and pending notes, unless its own Settings tab says otherwise.');
  const form=el('form');form.id='defaults-form';
  const text=id=>{const i=document.createElement('input');i.id=id;i.autocomplete='off';i.spellcheck=false;return i};
  const num=(id,min,max)=>{const i=document.createElement('input');i.id=id;i.type='number';i.min=min;i.max=max;return i};
  const mode=document.createElement('select');mode.id='defaults-merge';
  for(const [val,t] of DEFAULT_MERGE){const o=el('option',t);o.value=val;mode.append(o)}
  const pair=(...kids)=>{const d=el('div',undefined,'field-pair');d.append(...kids);return d};
  const save=el('button','Save defaults','primary');save.type='submit';
  form.append(pair(settingsField('State page',text('defaults-state-file')),settingsField('History archive',text('defaults-archive'))),
    pair(settingsField('Pending notes folder',text('defaults-notes-dir')),settingsField('Merge pending notes',mode)),
    pair(settingsField('Recent lines kept on the state page',num('defaults-recent',0,50)),settingsField('Suggested longest state page (bytes)',num('defaults-limit',500,200000))),save);
  form.onsubmit=busyHandler(save,async()=>{
    const n=id=>parseInt($(id).value||'0',10)||0;
    await api('project_state_defaults',{state_file:$('defaults-state-file').value.trim(),archive_file:$('defaults-archive').value.trim(),notes_dir:$('defaults-notes-dir').value.trim(),
      merge:mode.value,recent:n('defaults-recent'),state_limit:n('defaults-limit')});
    notice('Saved the defaults for every project without settings of its own.');await settingsLoad('projects');
  });
  defaults.append(form);
  const one=settingsPanel('projects','settings-one-project','One project','Access, limits, deploys and the state page of a single project are in that project\'s Settings tab.');
  const pick=document.createElement('select');pick.id='settings-project';
  const open=el('button','Open its settings');open.id='settings-project-open';open.type='button';
  open.onclick=run(async()=>{if(!pick.value)return;await openProject(pick.value);showPane('settings')});
  const line=el('div',undefined,'prune-row');const label=settingsField('Project',pick);const act=el('div',undefined,'actions');act.append(open);line.append(label,act);
  one.append(line);
  return v;
}
function settingsMirror(id){
  const src=$(id);if(!src)return null;
  const b=el('button','','sm');b.type='button';b.dataset.mirror=id;
  const paint=()=>{b.textContent=src.textContent;b.hidden=src.hidden;const a=src.getAttribute('aria-label');if(a)b.setAttribute('aria-label',a);else b.removeAttribute('aria-label')};
  b.onclick=()=>{src.click();paint()};
  new MutationObserver(paint).observe(src,{childList:true,characterData:true,subtree:true,attributes:true,attributeFilter:['hidden','aria-label']});
  paint();
  return b;
}
async function settingsLoad(key){
  if(key==='general'){
    const box=$('settings-mirrors');
    box.replaceChildren(...['theme-toggle','palette-toggle','look-toggle','motion-toggle'].map(settingsMirror).filter(Boolean));
    const s=await api('hub_identity').catch(()=>null),sum=$('settings-identity-summary');
    $('settings-identity-change').disabled=!s||!$('identity-toggle');
    if(!s){sum.replaceChildren(el('p','This hub cannot change its name here.','muted small-note'));return}
    const name=el('p');name.append(el('span','Name: ','muted'),el('strong',s.name));
    const links=el('p');links.append(el('span','Sidebar links: ','muted'),s.links.length?s.links.map(l=>l.label).join(', '):'none');
    sum.replaceChildren(name,links);
  }else if(key==='security'){
    const box=$('audit-list');
    await Promise.all([accessSettings(),api('audit_list').then(rows=>{
      box.replaceChildren(...rows.map(r=>el('p',[new Date(r.at*1000).toLocaleString(),r.actor,r.operation,r.target].filter(Boolean).join(' · '))));
      if(!rows.length)box.append(el('p','Nothing yet.','muted small-note'));
      fold(box,{keep:5,noun:'entries',key:'audit-list'});
    })]);
  }else if(key==='projects'){
    const [d,list]=await Promise.all([api('project_state_defaults_get').catch(()=>null),projects.length?projects:api('list_projects')]);
    if(!projects.length)projects=list;
    const panel=$('settings-state-defaults');panel.hidden=!d;
    if(d){const s=d.settings;for(const [id,val] of [['defaults-state-file',s.state_file],['defaults-archive',s.archive_file],['defaults-notes-dir',s.notes_dir],['defaults-recent',s.recent],['defaults-limit',s.state_limit]])$(id).value=String(val);$('defaults-merge').value=s.merge}
    const pick=$('settings-project'),keep=pick.value;
    pick.replaceChildren(...list.filter(p=>!p.archived).concat(list.filter(p=>p.archived)).map(p=>new Option(p.name+(p.archived?' (archived)':''),p.id)));
    if([...pick.options].some(o=>o.value===keep))pick.value=keep;else if(current&&[...pick.options].some(o=>o.value===current.id))pick.value=current.id;
    $('settings-project-open').disabled=!pick.options.length;
  }
}
function openHubSettings(tab){
  view('settings');
  settingsTabs.select(tab||settingsTabs.current);
}
settingsBuild();
// The identity dialog changed the name or links: show the new ones.
document.addEventListener('close',e=>{if(e.target.id==='identity-dialog'&&currentView==='settings'&&settingsTabs.current==='general')run(()=>settingsLoad('general'))()},true);
// The Settings menu's first item opens this page (app.js orders the menu; the page markup holds the item, made here for an older page).
{
  const menu=$('settings-menu');
  let b=$('settings-all');
  if(menu&&!b){b=el('button','All settings','ghost sm');b.id='settings-all';b.type='button';menu.prepend(b)}
  if(b)b.onclick=()=>{
    const toggle=$('settings-toggle');if(menu){menu.hidden=true}if(toggle)toggle.setAttribute('aria-expanded','false');
    openHubSettings();
  };
}
// Phones hide the sidebar's Settings menu: their section list has a Settings button instead (CSS .nav-phone).
{const b=$('settings-tab');if(b)b.onclick=()=>openHubSettings()}
/* ---- A project's Settings tab: its archive and delete buttons are the ones in the project's heading; a link in Handoff points here ---- */
{
  const archive=$('settings-archive'),del=$('settings-delete');
  if(archive)archive.onclick=()=>$('archive-project').click();
  if(del)del.onclick=()=>$('delete-project').click();
}
// Links to another tab of the project (data-pane-link) or of this page (data-settings-link), also in panels other scripts add later.
document.addEventListener('click',e=>{
  const a=e.target.closest&&e.target.closest('[data-pane-link],[data-settings-link]');if(!a)return;
  e.preventDefault();
  if(a.dataset.paneLink)showPane(a.dataset.paneLink,true);else openHubSettings(a.dataset.settingsLink);
});
