/* The impact map (hub 1.124.0, hubstore/impact.py, docs/impact-map.md): on a project's Overview, what this project uses from other projects on
   the hub and what uses it, and the changes in other projects to check here (a package it uses, a file it shares, an outside library both use,
   or an API someone said it uses). Mark each checked or dropped, or put a check on the agent board. Say that this project uses another one, for
   all its files or only some (such as api/). The owner also sets the hub-wide settings here. Texts come from saves: shown only as text. */
const IMPACT_KIND_WORDS={package:'package',copy:'shared file',library:'outside library',declared:'declared use'};
let impactClosed=false;
function impactPanel(){
  let p=$('impact-panel');if(p)return p;
  p=el('article',undefined,'panel');p.id='impact-panel';
  const head=el('div',undefined,'panel-heading'),titles=el('div');
  const sub=el('p',undefined,'muted');sub.id='impact-status';
  titles.append(el('h3','Impact map'),sub);head.append(titles);
  const box=el('div');box.id='impact';
  p.append(head,box);
  $('pane-overview').append(p);
  return p;
}
async function renderImpact(){
  if(!$('pane-overview')||!current)return;
  const id=current.id,w=typeof portalWho==='function'?await portalWho():null;
  if(typeof portalMay==='function'&&!portalMay('impact_map',w)){const old=$('impact-panel');if(old)old.hidden=true;return}
  const m=await api('impact_map',{project_id:id,closed:impactClosed}).catch(()=>null);
  if(!current||current.id!==id)return;
  const p=impactPanel();
  if(!m){p.hidden=true;return}
  p.hidden=false;
  const edit=typeof portalMay!=='function'||portalMay('impact_flag_set',w);
  const admin=typeof portalMay!=='function'||portalMay('impact_settings',w);
  const facts=[m.open?`${m.open} change${m.open===1?'':'s'} in other projects to check`:'Nothing to check from other projects',
    `uses ${m.uses.length} project${m.uses.length===1?'':'s'}`,`used by ${m.used_by.length}`];
  if(!m.settings.on)facts.push('off for the whole hub');
  $('impact-status').textContent=facts.join(' · ');
  const out=[impactChecks(m,id,edit),impactEdges('Uses',m.uses,id,edit,true),impactEdges('Used by',m.used_by,id,edit,false)];
  if(m.raised.length)out.push(impactRaised(m.raised));
  if(edit)out.push(await impactDeclare(id));
  if(admin)out.push(impactSettings(m.settings));
  const keep=[...$('impact').querySelectorAll('details[open]')].map(d=>d.id);
  $('impact').replaceChildren(...out.filter(Boolean));
  for(const k of keep){const d=$(k);if(d)d.open=true}
}
function impactChecks(m,id,edit){
  const wrap=el('div');
  const head=el('div',undefined,'update-row');
  head.append(el('h4','Changes in other projects to check'));
  const toggle=el('button',impactClosed?'Hide checked and dropped':'Show checked and dropped');toggle.type='button';toggle.className='ghost sm';
  toggle.onclick=()=>{impactClosed=!impactClosed;renderImpact()};
  head.append(toggle);wrap.append(head);
  const list=el('div',undefined,'rows');list.id='impact-checks';
  if(!m.to_check.length)list.append(el('p',impactClosed?'Nothing flagged here lately.':'Nothing waits here. When a project this one uses changes, it shows here.','muted small-note'));
  for(const f of m.to_check){
    const row=el('div',undefined,'row');
    const main=el('div');
    const line=el('p');line.append(pill(IMPACT_KIND_WORDS[f.kind]||f.kind,f.kind==='package'&&f.detail&&f.detail.version&&f.detail.version.kind==='major'?'warn':'info'),' ',document.createTextNode(f.text));
    const when=el('p',`From ${f.source_name}, revision ${f.source_revision} · ${typeof ago==='function'?ago(f.updated):''}${f.state!=='open'?` · ${f.state} by ${f.closed_by||'someone'}`:''}${f.board_task?' · a check is on the board':''}`,'muted small-note');
    main.append(line,when);row.append(main);
    if(edit){
      const acts=el('div',undefined,'actions');
      const act=(label,fn,cls)=>{const b=el('button',label);b.type='button';if(cls)b.className=cls;b.onclick=busyHandler(b,fn);acts.append(b)};
      if(f.state==='open'){
        act('Checked',async()=>{await api('impact_flag_set',{project_id:id,flag_id:f.id,state:'checked'});notice('Marked checked.');await renderImpact()});
        if(!f.board_task)act('Check on the board',async()=>{await api('impact_flag_board',{project_id:id,flag_id:f.id});notice('Put a check on the agent board. The flag is marked checked when that task is done.');await renderImpact()});
        act('Drop',async()=>{await api('impact_flag_set',{project_id:id,flag_id:f.id,state:'dropped'});notice('Dropped.');await renderImpact()},'ghost');
      }else act('Open again',async()=>{await api('impact_flag_set',{project_id:id,flag_id:f.id,state:'open'});await renderImpact()},'ghost');
      row.append(acts);
    }
    list.append(row);
  }
  wrap.append(list);
  if(typeof fold==='function'&&m.to_check.length>4)fold(list,{keep:4,noun:'changes',key:'impact-checks'});
  return wrap;
}
function impactEdges(title,rows,id,edit,mine){
  const wrap=el('div');wrap.append(el('h4',title));
  if(!rows.length){wrap.append(el('p',mine?'No other project on this hub that it uses, from its own files or a declared use.':'No other project on this hub uses it, as far as their files and declared uses say.','muted small-note'));return wrap}
  const list=el('div',undefined,'rows');
  for(const r of rows){
    const row=el('div',undefined,'row');
    const what=r.how==='package'?`its package ${r.what}${r.version?` (${r.version} in ${r.where})`:` (in ${r.where})`}`:`${r.what||'the project'}, declared${r.paths&&r.paths.length?`: ${r.paths.join(', ')}`:': any change'}${r.note?` · ${r.note}`:''}`;
    const p=el('p');const b=el('strong',r.name);p.append(b,document.createTextNode(': '+what));row.append(p);
    if(edit&&mine&&r.how==='declared'){
      const rm=el('button','Remove');rm.type='button';rm.className='ghost sm';
      rm.onclick=busyHandler(rm,async()=>{await api('impact_use_remove',{project_id:id,use_id:r.use});notice('Removed.');await renderImpact()});
      row.append(rm);
    }
    list.append(row);
  }
  wrap.append(list);return wrap;
}
function impactRaised(rows){
  const d=el('details');d.id='impact-raised';
  d.append(el('summary',`This project's changes flagged ${rows.length} other project${rows.length===1?'':'s'}`));
  const list=el('div',undefined,'rows');
  for(const f of rows)list.append(el('p',`${f.target_name}: ${f.text}`,'small-note'));
  d.append(list);return d;
}
async function impactDeclare(id){
  const d=el('details');d.id='impact-declare';
  d.append(el('summary','Say this project uses another one'));
  d.append(el('p','For an API, a service or code that its files do not name: the hub flags this project when a save there changes the paths you give (or any file when you give none).','muted small-note'));
  const form=el('form');
  const pick=document.createElement('select');pick.id='impact-source';
  const list=(typeof projects!=='undefined'&&projects.length)?projects:await api('list_projects').catch(()=>[]);
  for(const p of list){if(p.id===id)continue;const o=el('option',p.name);o.value=p.id;pick.append(o)}
  const label=(text,input)=>{const l=el('label',text);l.append(input);return l};
  const what=document.createElement('input');what.id='impact-what';what.maxLength=120;what.placeholder='the REST API';
  const paths=document.createElement('input');paths.id='impact-paths';paths.placeholder='api/, openapi.yaml';
  const go=el('button','Add','primary');go.type='submit';
  form.append(label('The project it uses',pick),label('What it uses (optional)',what),label('Only these paths there (optional, comma between)',paths),go);
  form.onsubmit=busyHandler(go,async()=>{
    if(!pick.value){notice('Pick a project.');return}
    const ps=paths.value.split(',').map(s=>s.trim()).filter(Boolean);
    await api('impact_use_set',{project_id:id,source_project_id:pick.value,what:what.value.trim(),paths:ps});
    notice('Added. A save there that changes those paths flags this project.');await renderImpact();
  });
  d.append(form);return d;
}
function impactSettings(s){
  const d=el('details');d.id='impact-settings';
  d.append(el('summary','Settings for the whole hub'));
  const form=el('form');
  const box=(text,on,id)=>{const l=el('label',undefined,'inline'),i=document.createElement('input');i.type='checkbox';i.checked=!!on;i.id=id;l.append(i,document.createTextNode(text));return l};
  const quiet=document.createElement('input');quiet.type='number';quiet.min='0';quiet.max='120';quiet.value=String(s.quiet);quiet.id='impact-quiet';
  const libs=document.createElement('select');libs.id='impact-libraries';
  for(const [v,t] of [['major','A new major version of an outside library both use'],['any','Any version change of an outside library both use'],['off','Never for outside libraries']]){const o=el('option',t);o.value=v;libs.append(o)}
  libs.value=s.libraries;
  const ql=el('label','Minutes a project must be quiet after a save');ql.append(quiet);
  const ll=el('label','Flag other projects for');ll.append(libs);
  const save=el('button','Save settings','primary');save.type='submit';
  form.append(box('Look at new saves and flag the projects they affect',s.on,'impact-on'),box('Count files copied into other projects',s.copies,'impact-copies'),box('Send the impact alert for each new flag',s.alert,'impact-alert'),ql,ll,save);
  form.onsubmit=busyHandler(save,async()=>{
    await api('impact_settings',{settings:{on:$('impact-on').checked,copies:$('impact-copies').checked,alert:$('impact-alert').checked,quiet:parseInt(quiet.value||'0',10)||0,libraries:libs.value}});
    notice('Saved the impact map settings.');await renderImpact();
  });
  d.append(form);return d;
}
