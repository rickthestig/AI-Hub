/* Project state (Overview): the project's short state page, the notes not merged into its history yet, and its memories nobody touched lately,
   all from one call (project_state, which brief-me style callers read too). Merge the notes now, or let the hub merge them after every save or
   after a home computer deploys; each project can name its own state page, history archive and notes folder. Page text is written by agents:
   shown as Markdown (mdInto in markdown.js), never as HTML. */
const MERGE_MODES=[['off','Only when I press Merge'],['on_save','After every save'],['on_deploy','After a home computer deploys'],['tidy','By themselves, one line each: the docs stay small']];   // tidy: 1.326.0 (hubstore/docs_tidy.py)
function statePanel(){
  let p=$('project-state-panel');if(p)return p;
  p=el('article',undefined,'panel');p.id='project-state-panel';
  const head=el('div',undefined,'panel-heading'),titles=el('div');
  titles.append(el('h3','Current state'),Object.assign(el('p',undefined,'muted'),{id:'state-source'}));
  const merge=el('button','Merge notes now');merge.id='state-merge';merge.type='button';
  head.append(titles,merge);
  const page=el('details');page.id='state-page';
  const pre=el('div',undefined,'resume md-panel');pre.id='state-text';
  page.append(el('summary','Read the state page'),pre);
  const notes=el('p');notes.id='state-notes';
  const offer=el('button','Let them tidy themselves');offer.id='state-tidy-on';offer.type='button';offer.hidden=true;   // 1.326.0: many notes wait and nobody merges them
  offer.onclick=busyHandler(offer,async()=>{const id=current.id;await api('project_state_configure',{project_id:id,merge:'tidy'});notice('From now on the hub folds finished notes into one line each and keeps what they leave open. The project\'s Settings tab says how.');await renderProjectState()});
  const names=el('details',undefined,'again-more');names.id='state-notes-names';names.hidden=true;names.append(el('summary','Show their names'),el('ul',undefined,'again-runs'));
  const mems=el('p');mems.id='state-memories';
  const settings=el('details'),form=el('form');form.id='state-form';
  const field=(label,id,type)=>{const l=el('label',label),i=document.createElement('input');i.id=id;i.type=type||'text';if(type==='number')i.min='0';l.append(i);return l};
  const pair=(...kids)=>{const d=el('div',undefined,'field-pair');d.append(...kids);return d};
  const mode=document.createElement('select');mode.id='state-merge-mode';
  for(const [v,t] of MERGE_MODES){const o=el('option',t);o.value=v;mode.append(o)}
  const modeLabel=el('label','Merge pending notes');modeLabel.append(mode);
  const save=el('button','Save settings','primary');save.type='submit';
  const start=document.createElement('select');start.id='state-start-page';   // 1.123.0: the self-updating start page (static/js/start-page.js)
  if(typeof startModeFill==='function')startModeFill(start);
  const startLabel=el('label','How the hub keeps the start page');startLabel.append(start);
  form.append(pair(field('State page','state-file'),field('History archive','state-archive')),pair(field('Pending notes folder','state-notes-dir'),modeLabel),
    pair(field('Recent lines kept on the state page','state-recent','number'),field('Suggested longest state page (bytes)','state-limit','number')),
    pair(startLabel,field('Quiet minutes before the start page is brought up to date','state-start-quiet','number')),save);
  // What the choice "tidy" uses, shown only with it (1.326.0, docs/tidy-docs.md).
  const tidy=el('div');tidy.id='state-tidy';
  tidy.append(el('p','When 10 finished notes wait, or one has waited a week, and the project is quiet, each becomes one line in the history and what it leaves open goes to the open items page. Sections with a line "State: done" leave the work page. The revision before gets a name, so nothing is lost.','muted small-note'),
    pair(field('Open items page','state-open-file'),field('Work page','state-work-file')),
    pair(field('Longest history (bytes)','state-archive-limit','number'),field('Release pages kept (0 keeps all)','state-releases-keep','number')));
  form.insertBefore(tidy,save);mode.onchange=()=>{tidy.hidden=mode.value!=='tidy'};mode.onchange();
  const intro=el('p','The hub merges each note (a .md or .txt file in the notes folder) into the history archive, newest first, adds a line for it between <!-- aihub:recent --> and <!-- /aihub:recent --> on the state page when the page has them, and removes the note, as one new revision.','muted small-note');
  // The project's Settings tab holds the form (static/index.html #state-settings-home); a page without that tab keeps it here, folded.
  const home=$('state-settings-home');
  if(home){
    home.replaceChildren(intro,form);
    const moved=el('p','State page, archive, notes folder and merging are in this project\'s ','muted small-note moved-note'),go=el('button','Settings','link-button');
    go.type='button';go.dataset.paneLink='settings';moved.append(go,' tab.');
    p.append(head,page,notes,names,offer,mems,moved);
  }else{settings.append(el('summary','Settings for this project'),intro,form);p.append(head,page,notes,names,offer,mems,settings)}
  merge.onclick=busyHandler(merge,async()=>{
    const id=current.id,r=await api('project_notes_merge',{project_id:id});
    if(r.open_file)notice(r.revision?`Tidied: ${r.notes} note(s), ${r.sections} finished section(s) and ${r.releases} release page(s) are one line each now, ${r.open_items} open item(s) went to ${r.open_file}. The full text is in revision ${r.before}.`:'Nothing to tidy.');
    else notice(r.merged.length?`Merged ${r.merged.length} note(s) into ${r.archive} as revision ${r.revision}.`:(r.skipped?'Not merged: '+r.skipped+'.':'No notes to merge.'));
    if(r.revision)await projectReload(id);else await renderProjectState();
  });
  form.onsubmit=busyHandler(save,async()=>{
    const num=id=>parseInt($(id).value||'0',10)||0;
    await api('project_state_configure',{project_id:current.id,state_file:$('state-file').value.trim(),archive_file:$('state-archive').value.trim(),notes_dir:$('state-notes-dir').value.trim(),
      merge:mode.value,recent:num('state-recent'),state_limit:num('state-limit'),...(start.value?{start_page:start.value,start_quiet:num('state-start-quiet')||15}:{}),
      ...(mode.value==='tidy'?{open_file:$('state-open-file').value.trim(),work_file:$('state-work-file').value.trim(),archive_limit:num('state-archive-limit')||100000,releases_keep:num('state-releases-keep')}:{})});
    notice('Saved the state settings for this project.');await renderProjectState();
  });
  $('pane-overview').append(p);
  return p;
}
async function renderProjectState(){
  if(!$('pane-overview'))return;
  const p=statePanel(),id=current.id;
  let s;
  const box=$('project-state-settings');
  try{s=await api('project_state',{project_id:id})}catch(e){if(current&&current.id===id){p.hidden=true;if(box)box.hidden=true}return}
  if(!current||current.id!==id)return;
  p.hidden=false;if(box)box.hidden=false;
  const st=s.state,cfg=s.settings;
  $('state-source').textContent=st.exists?`From ${st.file} · ${fmtBytes(st.bytes)}${st.too_long?` · longer than the suggested ${fmtBytes(st.limit)}: move history into ${cfg.archive_file}`:''}`:`No ${st.file} yet. Agents read it first, so keep what is true now there.`;
  $('state-source').classList.toggle('warn',!!st.too_long);
  $('state-page').hidden=!st.exists;
  mdInto($('state-text'),st.text+(st.truncated?'\n…':''));
  const notes=s.notes;
  const names=$('state-notes-names'),many=notes.length>5;
  names.hidden=!many;if(names.dataset.project!==id){names.dataset.project=id;names.open=false}
  names.querySelector('ul').replaceChildren(...(many?notes.map(n=>el('li',n.title)):[]));
  $('state-notes').textContent=many?`${notes.length} notes in ${cfg.notes_dir} are not merged into ${cfg.archive_file} yet.`:notes.length?`${notes.length} note${notes.length===1?'':'s'} in ${cfg.notes_dir} not merged into ${cfg.archive_file} yet: ${notes.map(n=>n.title).join(', ')}.`:`No notes waiting in ${cfg.notes_dir}.`;
  $('state-merge').textContent=cfg.merge==='tidy'?'Tidy the docs now':'Merge notes now';
  $('state-merge').disabled=!notes.length&&cfg.merge!=='tidy';
  $('state-tidy-on').hidden=cfg.merge!=='off'||notes.length<=10||(typeof portalMay==='function'&&!portalMay('project_state_configure'));
  const stale=s.memories.stale;
  $('state-memories').textContent=!s.memories.stale_days?'Memories are not flagged when nobody touches them.':stale.length?`${stale.length} memor${stale.length===1?'y':'ies'} not touched in ${s.memories.stale_days} days: ${stale.slice(0,5).map(m=>m.name).join(', ')}${stale.length>5?', …':''}. Check them under Memories.`:`Every memory here was touched in the last ${s.memories.stale_days} days.`;
  for(const [id,v] of [['state-file',cfg.state_file],['state-archive',cfg.archive_file],['state-notes-dir',cfg.notes_dir],['state-recent',cfg.recent],['state-limit',cfg.state_limit],
    ['state-open-file',cfg.open_file||''],['state-work-file',cfg.work_file||''],['state-archive-limit',cfg.archive_limit||''],['state-releases-keep',cfg.releases_keep??'']])$(id).value=String(v);
  $('state-merge-mode').value=cfg.merge;$('state-tidy').hidden=cfg.merge!=='tidy';
  if(typeof startModeFill==='function')startModeFill($('state-start-page'));
  if(cfg.start_page){$('state-start-page').value=cfg.start_page;$('state-start-quiet').value=String(cfg.start_quiet||15)}
  if(typeof renderStartPage==='function')renderStartPage(s);   // 1.123.0 (static/js/start-page.js)
}
