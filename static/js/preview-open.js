/* Open a running preview on another device (hub 1.246.0; hubstore/preview_open.py, docs/open-previews.md): the links in a task's pop-up and on a
   decision's page, and Settings, Projects, Open previews on other devices. The page a link leads to (static/preview.html) does the rest: how long, on the
   phone, closing it. Every top-level name starts with previewOpen. */
function previewOpenLink(id){const a=el('a','Open on this device','button sm');a.href='static/preview.html#'+id;a.target='_blank';a.rel='noopener';return a}
function previewOpenLeft(s){return s>=5400?Math.round(s/3600)+' h left':Math.max(1,Math.round(s/60))+' min left'}
/* Under a running preview: the link, and who has it open now. p: a row of board_previews. */
function previewOpenRow(p,reload){
  const box=el('span',undefined,'preview-open');
  if(!['starting','running'].includes(p.state)||!p.addresses.length)return box;
  api('board_preview_openings',{task:p.task}).then(g=>{
    if(!g.on){box.append(el('span',' To open it on your phone or another computer, turn that on in Settings, Projects.','muted small-note'));return}
    box.append(' ',previewOpenLink(p.id));
    for(const o of g.open.filter(o=>o.preview===p.id)){
      const row=el('span',undefined,'small-note'),b=el('button','Close now','sm ghost');b.type='button';b.setAttribute('aria-label','Close the preview open for '+o.by);
      b.onclick=busyHandler(b,async()=>{await api('board_preview_close',{opening:o.id});notice('Closed.');if(reload)await reload();else row.remove()});
      row.append(` Open for ${o.by}, ${previewOpenLeft(o.left_seconds)}. `,b);box.append(row);
    }
  }).catch(()=>{});
  return box;
}
/* A decision's page: the running previews of the task whose change it is. */
function previewOpenPart(task){
  const box=el('div');
  api('board_previews',{task}).then(list=>{
    const on=list.filter(p=>['starting','running'].includes(p.state)&&p.addresses.length);if(!on.length)return;
    box.append(el('h3','Preview'));for(const p of on){const row=el('p','Running: '+p.addresses.join(', '));row.append(previewOpenRow(p));box.append(row)}
  }).catch(()=>{});
  return box;
}
let previewOpenSeq=0;
async function previewOpenHubLoad(){
  const slot=typeof settingsSlot==='function'&&settingsSlot('preview-open-panel');if(!slot)return;
  const seq=++previewOpenSeq,w=typeof portalWho==='function'?await portalWho():null;
  const g=typeof portalMay==='function'&&!portalMay('preview_open_settings',w)?null:await api('preview_open_settings').catch(()=>null);
  if(seq!==previewOpenSeq)return;if(!g){slot.replaceChildren();return}
  const box=el('article',undefined,'panel');box.id='preview-open-panel';
  box.append(el('h3','Open previews on other devices'),el('p','A task\'s preview runs on one computer and answers only there. With this on, you can open it on your phone or any other device for a while, through the hub and after signing in. It is off until you turn it on, and each computer has its own switch too: run aihub.py deploys previews on there.','muted small-note'));
  const on=el('input');on.type='checkbox';on.checked=g.on;on.id='preview-open-on';
  on.onchange=busyHandler(on,async()=>{
    const want=on.checked;
    try{
      if(want&&!await askYesNo({title:'Let previews be opened on other devices?',text:'A preview runs work nobody has reviewed yet. The hub shows it apart from itself, without your sign-in, for the hours you choose, and it is written in the audit trail who opened it. No port is opened anywhere.',yes:'Turn on'})){on.checked=false;return}
      await api('preview_open_set',{on:want});
    }catch(e){on.checked=g.on;throw e}
    notice(want?'On. A running preview now has the link Open on this device.':'Off. Every open preview was closed.');await previewOpenHubLoad();
  });
  const l=el('label',undefined,'inline');l.append(on,' Running previews may be opened on other devices');box.append(l);
  if(g.on){
    const more=el('details'),host=el('input'),save=el('button','Save','sm'),hl=el('label','A host name for previews alone (optional)');
    host.value=g.host;host.placeholder='previews.example.net';host.maxLength=200;host.spellcheck=false;host.autocomplete='off';host.id='preview-open-host';save.type='button';hl.append(host);
    save.onclick=busyHandler(save,async()=>{await api('preview_open_set',{host:host.value});notice(host.value.trim()?'Saved. Previews now open under that name.':'Saved. Previews open inside the hub\'s own page.');await previewOpenHubLoad()});
    more.append(el('summary','For apps that need their own address'),el('p','Without one, a preview is shown in a frame with no cookies or storage of its own. That is enough for most pages, not for apps with their own page addresses or background workers. For those, point a name on another domain, with every name under it, at the hub in your proxy. The guide Open previews has the steps.','muted small-note'),hl,save);
    if(g.host)more.open=true;
    if(g.several){
      const most=el('select');for(let h=1;h<=8;h++){const o=el('option',h===1?'1 hour':h+' hours');o.value=h;o.selected=h===g.longest;most.append(o)}
      most.id='preview-open-longest';most.onchange=busyHandler(most,async()=>{try{await api('preview_open_set',{longest:Number(most.value)})}catch(e){most.value=g.longest;throw e}notice('Saved.');await previewOpenHubLoad()});
      const ml=el('label','The longest one may stay open');ml.append(most);box.append(ml);
      box.append(el('h4','Projects'),el('p','Members of a ticked project may open the previews of its tasks from their own page.','muted small-note'));
      const rows=el('div',undefined,'rows');
      for(const p of g.projects){
        const c=el('input'),pl=el('label',undefined,'inline');c.type='checkbox';c.checked=p.on;
        c.onchange=busyHandler(c,async()=>{try{await api('preview_open_project_set',{project_id:p.id,on:c.checked})}catch(e){c.checked=p.on;throw e}p.on=c.checked;notice(p.on?`Previews of ${p.name} may be opened by its members.`:`Previews of ${p.name} stay on their computer.`)});
        pl.append(c,' '+p.name);rows.append(pl);
      }
      if(!g.projects.length)rows.append(el('p','No projects yet.','muted small-note'));
      box.append(rows);if(typeof fold==='function')fold(rows,{keep:8,noun:'projects',key:'preview-open-projects'});
    }
    box.append(more);
    if(g.open.length){
      box.append(el('h4','Open now'));const rows=el('div',undefined,'rows');
      for(const o of g.open){
        const row=el('div',undefined,'token-row'),info=el('span',undefined,'row-info'),acts=el('span',undefined,'row-actions'),b=el('button','Close now','sm');b.type='button';
        b.onclick=busyHandler(b,async()=>{await api('board_preview_close',{opening:o.id});notice('Closed.');await previewOpenHubLoad()});
        info.append(el('strong',o.title||'A preview'),el('small',` ${o.project_name} · open for ${o.by}, ${previewOpenLeft(o.left_seconds)}`,'muted'));acts.append(b);row.append(info,acts);rows.append(row);
      }
      box.append(rows);
    }
  }
  slot.replaceChildren(box);
}
