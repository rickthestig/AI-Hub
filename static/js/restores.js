/* Restore one project or one person from a backup (hubstore/restores.py, hub 1.56.0): a panel on the Settings page's Data tab, for owners.
   Pick a copy (one of the hub's backups or an off-disk copy), open it to see its projects and, on a hub for more than one person, its people
   against the hub now, then preview one and restore it. A project the hub has gets the copy's files back as a new revision on top of its
   history, so the restore can be undone from its History tab; a deleted project comes back whole. Every top-level name here starts with
   restores or RESTORES. Project names, people's names and copy names are shown only as text. */
const RESTORES_STATE={same:['same as now','neutral'],changed:['changed since','warn'],gone:['not on the hub now','info']};
let restoresSources=null,restoresCopy=null,restoresPick=null;
function restoresOwner(){   // static/js/admins.js (hub 1.45.0): the hub account and co-owners are owners
  return typeof adminsWho==='undefined'||!adminsWho||adminsWho.hub_account||!adminsWho.role||adminsWho.role==='owner';
}
function restoresWhen(t){return t?fmtDateTime(t):'an unknown time'}   // hub 1.217.0: static/js/display.js
function restoresSize(n){return n>=1048576?(n/1048576).toFixed(1)+' MiB':n>=1024?Math.round(n/1024)+' KiB':n+' bytes'}
function restoresPlural(n,one,many){return n.toLocaleString()+' '+(n===1?one:many)}
function restoresBuild(){
  if($('settings-data-restore')||!$('settings-pane-data'))return false;
  const p=settingsPanel('data','settings-data-restore','Restore from a backup','Bring back one project, or on a hub for more than one person one person\'s access, as a backup or an off-disk copy had it, without rolling back the rest of the hub. A project gets the copy\'s files as a new revision on top of its history, so you can undo it from its History tab. Restores only add, so a legal hold keeps everything.');
  const row=el('div',undefined,'actions start data-rules-row');row.id='restore-source-row';
  const pick=document.createElement('select');pick.id='restore-source';pick.setAttribute('aria-label','Copy to restore from');
  const open=el('button','Open copy','sm');open.type='button';open.id='restore-open';
  open.onclick=busyHandler(open,async()=>{
    if(!pick.value)throw Error('Choose a copy.');
    restoresPick=null;$('restore-preview').replaceChildren();
    restoresShow(await api('restore_open',{source:pick.value}));
  });
  row.append(settingsField('Copy',pick),open);
  const note=el('p','','muted small-note');note.id='restore-sources-note';
  const copy=el('div');copy.id='restore-copy';
  const preview=el('div');preview.id='restore-preview';
  p.append(row,note,copy,preview);
  return true;
}
function restoresFill(s){
  if(!s||!$('restore-source'))return;
  restoresSources=s;
  const pick=$('restore-source'),keep=pick.value;
  pick.replaceChildren(...s.sources.map(c=>new Option(`${restoresWhen(c.made)}: ${c.where} (${restoresSize(c.bytes)})`,c.source)));
  if([...pick.options].some(o=>o.value===keep))pick.value=keep;
  $('restore-open').disabled=!s.sources.length;
  $('restore-source-row').hidden=!s.sources.length;
  const lines=[];
  if(!s.sources.length)lines.push('No copies yet: the hub makes a backup every day (Status, Backups), and off-disk copies go where Status, Off-disk copies says.');
  for(const pl of s.places)if(pl.error)lines.push(`${pl.where}: could not list its copies (${pl.error}).`);
  if(s.places.length&&!s.key)lines.push('This hub has no key for its off-disk copies, so only its own backups can be opened here.');
  if(s.sources.length)lines.push(`An off-disk copy is fetched and opened on the hub the first time; it stays there ${s.keep_minutes} minutes after you last use it.`);
  $('restore-sources-note').textContent=lines.join(' ');
}
function restoresShow(o){
  restoresCopy=o;
  const box=$('restore-copy');
  const head=el('p','','small-note');head.append(el('strong',o.copy.name),` (${o.copy.where.toLowerCase()}, made ${restoresWhen(o.copy.made)})`);
  const projects=el('div',undefined,'rows');projects.id='restore-projects';
  projects.append(...o.projects.map(x=>restoresRow('project',x)));
  if(!o.projects.length)projects.append(el('p','This copy has no projects.','muted small-note'));
  box.replaceChildren(head,el('h4','Projects'),projects);
  if(o.projects.length>3)fold(projects,{keep:3,noun:'projects',key:'restore-projects'});
  if(o.mode==='multi'){
    const people=el('div',undefined,'rows');people.id='restore-people';
    people.append(...o.people.map(x=>restoresRow('person',x)));
    if(!o.people.length)people.append(el('p','This copy has no people.','muted small-note'));
    box.append(el('h4','People'),people);
    if(o.people.length>3)fold(people,{keep:3,noun:'people',key:'restore-people'});
  }
}
function restoresRow(kind,x){
  const row=el('div',undefined,'token-row restore-row'),info=el('span',undefined,'row-info'),title=el('span',undefined,'row-title'),actions=el('span',undefined,'row-actions');
  const st=RESTORES_STATE[x.state]||[x.state,'neutral'];
  title.append(el('strong',x.name),' ',pill(st[0],st[1]));
  if(x.held)title.append(' ',pill('on hold','warn'));
  const meta=[];
  if(kind==='project'){
    meta.push('revision '+x.revision+' in the copy'+(x.live_revision!=null?', '+x.live_revision+' now':''));
    if(x.live_name&&x.live_name!==x.name)meta.push('called '+x.live_name+' now');
  }else{
    meta.push('role '+x.role+' in the copy');
    if(x.disabled_now)meta.push('switched off now');
  }
  info.append(title,el('small',meta.join(' · '),'muted'));
  row.append(info);
  if(x.state!=='same'){
    const b=el('button','Preview','sm');b.type='button';b.dataset.restore=kind+':'+x.id;
    b.onclick=busyHandler(b,()=>kind==='project'?restoresProject(x.id,{}):restoresPerson(x.id));
    actions.append(b);row.append(actions);
  }
  return row;
}
function restoresList(label,part){
  if(!part||!part.count)return null;
  const p=el('p','','small-note');
  const more=part.count-part.names.length;
  p.append(el('strong',label+' ('+part.count.toLocaleString()+'): '),part.names.join(', ')+(more>0?` and ${more.toLocaleString()} more`:''));
  return p;
}
function restoresWarnings(list){return (list||[]).map(w=>el('p',w,'muted small-note restore-warning'))}
async function restoresProject(id,opts){
  const args={source:restoresCopy.copy.source,project_id:id,...opts};
  const v=await api('project_restore',args);
  restoresPick={kind:'project',id,args,v};
  const box=$('restore-preview'),panel=el('div',undefined,'restore-plan');panel.id='restore-plan';
  panel.append(el('h4',(v.live?'Restore ':'Bring back ')+v.name));
  if(v.live){
    const f=v.files,m=v.memories;
    const lists=[restoresList('Files added back',f.add),restoresList('Files changed back',f.change),restoresList('Files removed',f.remove),
      restoresList('Memories added back',m.add),restoresList('Memories put back',m.replace)].filter(Boolean);
    panel.append(...(lists.length?lists:[el('p','Nothing to restore with these choices: the project already matches the copy.','muted small-note')]));
    const opts=el('div',undefined,'actions start restore-options');opts.id='restore-options';
    const box2=(key,label,on)=>{const i=document.createElement('input');i.type='checkbox';i.id='restore-opt-'+key;i.checked=on;const l=el('label');l.append(i,' '+label);return l};
    opts.append(box2('files','Files',args.files!==false),box2('memories','Memories',args.memories!==false),box2('keep_new','Keep files made since the copy',!!args.keep_new));
    const who=document.createElement('select');who.id='restore-opt-only-by';who.setAttribute('aria-label','Whose changes to undo');
    who.append(new Option('Everyone\'s changes',''),...v.changed_by.filter(c=>c.by).map(c=>new Option(`Only ${c.label}'s (${restoresPlural(c.files,'file','files')})`,c.by)));
    if([...who.options].some(o=>o.value===(args.only_by||'')))who.value=args.only_by||'';
    const wl=settingsField('Undo',who);wl.hidden=who.options.length<2;
    opts.append(wl);
    for(const i of opts.querySelectorAll('input,select'))i.onchange=busyHandler(i,()=>restoresProject(id,{files:$('restore-opt-files').checked,memories:$('restore-opt-memories').checked,keep_new:$('restore-opt-keep_new').checked,only_by:$('restore-opt-only-by').value}));
    panel.append(opts);
    if(v.changed_by.length){
      const who2=el('p','','muted small-note');who2.append('Changed since the copy by: '+v.changed_by.map(c=>`${c.label} (${restoresPlural(c.files,'file','files')})`).join(', ')+'.');
      panel.append(who2);
    }
  }else{
    panel.append(el('p',`The hub no longer has this project. It comes back with ${restoresCounts(v.counts)}${v.settings.length?', and its own settings':''}.`,'small-note'));
  }
  if(v.bring_bytes)panel.append(el('p',`${restoresSize(v.bring_bytes)} of stored files are copied in from the copy.`,'muted small-note'));
  panel.append(...restoresWarnings(v.warnings));
  const acts=el('div',undefined,'actions start');
  const go=el('button',v.live?'Restore':'Bring back','primary');go.type='button';go.id='restore-go';
  go.disabled=v.live&&!(v.files.add.count+v.files.change.count+v.files.remove.count+v.memories.add.count+v.memories.replace.count);
  go.onclick=busyHandler(go,restoresGo);
  const cancel=el('button','Close','sm');cancel.type='button';cancel.id='restore-cancel';
  cancel.onclick=()=>{restoresPick=null;box.replaceChildren()};
  acts.append(go,cancel);panel.append(acts);
  box.replaceChildren(panel);
  panel.scrollIntoView({block:'nearest'});
}
function restoresCounts(c){   // a project brought back: what it comes back with
  return [restoresPlural(c.revisions,'revision','revisions'),restoresPlural(c.files,'file','files'),restoresPlural(c.memories,'memory','memories'),
    c.members?restoresPlural(c.members,'member','members'):'',c.groups?restoresPlural(c.groups,'group','groups'):''].filter(Boolean).join(', ');
}
async function restoresPerson(id){
  const args={source:restoresCopy.copy.source,user:id};
  const v=await api('person_restore',args);
  restoresPick={kind:'person',id,args,v};
  const box=$('restore-preview'),panel=el('div',undefined,'restore-plan');panel.id='restore-plan';
  panel.append(el('h4','Restore '+v.name));
  const lines=[];
  if(v.role.now!==v.role.copy)lines.push(`Hub role: ${v.role.copy}`+(v.role.now?` (${v.role.now} now)`:''));
  if(v.memberships.add.length)lines.push('Projects added back: '+v.memberships.add.map(m=>`${m.name} (${m.role})`).join(', '));
  if(v.memberships.change.length)lines.push('Project roles changed back: '+v.memberships.change.map(m=>`${m.name} (${m.role}, ${m.was} now)`).join(', '));
  if(v.groups.length)lines.push('Groups added back: '+v.groups.map(g=>g.name).join(', '));
  if(v.guardrail)lines.push('Their guardrail rule comes back.');
  panel.append(...(lines.length||!v.live?lines.map(l=>el('p',l,'small-note')):[el('p','Nothing to restore: their access already matches the copy.','muted small-note')]));
  panel.append(...v.blocked.map(b=>el('p',b,'small-note warn-text')),...restoresWarnings(v.warnings));
  const acts=el('div',undefined,'actions start');
  const go=el('button','Restore','primary');go.type='button';go.id='restore-go';go.disabled=!!v.blocked.length||(v.live&&!lines.length);
  go.onclick=busyHandler(go,restoresGo);
  const cancel=el('button','Close','sm');cancel.type='button';cancel.id='restore-cancel';
  cancel.onclick=()=>{restoresPick=null;box.replaceChildren()};
  acts.append(go,cancel);panel.append(acts);
  box.replaceChildren(panel);
  panel.scrollIntoView({block:'nearest'});
}
async function restoresGo(){
  const p=restoresPick;if(!p)return;
  const v=p.v,copy=restoresCopy.copy;
  const from=`${copy.where.toLowerCase()} made ${restoresWhen(copy.made)}`;
  const ask=p.kind==='person'?`Restore ${v.name}'s account and access from ${from}?`+(v.live?'':' They come back switched off.'):
    v.live?`Restore ${v.name} from ${from}? It is saved as a new revision on top of its history, so you can undo it from its History tab.`:
    `Bring back the deleted project ${v.name} from ${from}?`;
  if(!await askYesNo({title:p.kind==='person'?'Restore this account?':v.live?'Restore this project?':'Bring back this project?',text:ask,yes:p.kind==='person'?'Restore account':v.live?'Restore project':'Bring it back',danger:!!v.live}))return;
  const r=await api(p.kind==='person'?'person_restore':'project_restore',{...p.args,confirm:true});
  if(r.state==='unchanged')notice('Nothing changed: it already matches the copy.');
  else if(p.kind==='person')notice(`Restored ${r.name}'s access`+(r.live?'.':'. They are switched off until you switch them on in Settings, People.'));
  else if(r.live)notice(`Restored ${r.name}: ${[r.files_restored?restoresPlural(r.files_restored,'file','files'):'',r.memories_restored?restoresPlural(r.memories_restored,'memory','memories'):''].filter(Boolean).join(' and ')}`+(r.revision?` as revision ${r.revision}.`:'.'));
  else notice(`Brought back ${r.name}.`);
  restoresPick=null;$('restore-preview').replaceChildren();
  if(p.kind==='project'&&typeof refresh==='function')await refresh().catch(()=>{});
  restoresShow(await api('restore_open',{source:copy.source}));
}
async function restoresLoad(){
  if(!restoresBuild()&&!$('settings-data-restore'))return;
  const owner=restoresOwner();
  $('settings-data-restore').hidden=!owner;
  if(!owner)return;
  restoresFill(await api('restore_sources'));
}
