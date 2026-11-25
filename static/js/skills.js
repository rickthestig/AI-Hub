/* Skills: list, view, delete, and adding skills from git, a folder, files or a pasted SKILL.md. */
/* ---- Skills ---- */
let skillList=[],openSkill=null;
function skillKb(n){return n<1024?n+' B':(n/1024).toFixed(1)+' KiB'}
function renderSkills(animate){
  const q=$('skill-filter').value.trim().toLowerCase(),list=$('skill-list');list.replaceChildren();
  const shown=skillList.filter(s=>!q||(s.name+' '+s.description).toLowerCase().includes(q));
  $('skill-count').textContent=shown.length===skillList.length?skillList.length+' skills':shown.length+' of '+skillList.length;
  const cards=[];
  for(const s of shown){
    const card=el('button',undefined,'card');card.type='button';
    const top=el('div',undefined,'card-top');top.append(icon('skill','card-ico'),el('span','v'+s.version,'badge'));
    const meta=el('small',undefined,'card-foot');meta.append(s.author+' · ',timeEl(s.updated),' · '+skillKb(s.bytes));
    card.append(top,el('h2',s.name),el('p',s.description.length>220?s.description.slice(0,220)+'…':s.description),meta);
    card.onclick=run(()=>showSkill(s.name));
    cards.push(card);
  }
  list.append(...cards);
  if(animate)reveal(cards);
  if(!shown.length)list.append(skillList.length?emptyState('ill-search','No skills match that filter.','Try a shorter word or clear the filter.'):emptyState('ill-skills','No skills yet.','Import some above from a git repository, a folder or a pasted SKILL.md.'));
}
async function skills(){view('skills');if(!skillList.length)$('skill-list').replaceChildren(...skelCards(4));skillList=await api('skill_catalog');renderSkills(true)}
async function showSkill(name){
  openSkill=await api('skill_get',{name});
  $('skill-title').textContent=openSkill.name+' · v'+openSkill.version;
  $('skill-meta').textContent=`${openSkill.author} · ${date(openSkill.created)}${openSkill.changelog?' · '+openSkill.changelog:''}`;
  $('skill-md').textContent=openSkill.skill_md;
  const files=$('skill-files-list');files.replaceChildren();
  for(const f of openSkill.files){
    const b=el('button',undefined,'file');b.type='button';
    b.append(icon('file','file-ico'),el('span',f.path,'file-name'),el('span',skillKb(f.bytes),'file-size'));
    b.onclick=run(async()=>{const r=await api('skill_read_file',{name:openSkill.name,path:f.path});$('skill-md').textContent=r.text;for(const x of files.children)x.classList.toggle('selected',x===b)});
    files.append(b);
  }
  const vs=$('skill-versions');vs.replaceChildren(el('h3','Versions'));
  for(const v of openSkill.versions)vs.append(el('p',`v${v.version} · ${v.author} · ${date(v.created)}${v.changelog?' · '+v.changelog:''}`,'muted'));
  openDialog($('skill-dialog'));
}
$('skills-tab').onclick=run(skills);
$('skill-filter').oninput=()=>renderSkills(false);
$('close-skill').onclick=()=>shut($('skill-dialog'));
$('delete-skill').onclick=run(async()=>{if(!openSkill||!confirm('Delete skill '+openSkill.name+' and all its versions? Agents on every site lose it.'))return;await api('skill_delete',{name:openSkill.name});shut($('skill-dialog'));notice('Deleted '+openSkill.name+'.');await skills()});
let gitScan=null;
function gitArgs(extra={}){return{url:$('git-url').value.trim(),ref:$('git-ref').value.trim(),subpath:$('git-path').value.trim(),...extra}}
function renderGit(res,scan){
  const box=$('git-results');box.replaceChildren(el('p','Source: '+res.source,'muted'));
  for(const s of res.skills){
    const row=el('label',undefined,'token-row');const info=el('span',undefined,'row-info');
    const head=el('span',undefined,'row-title');
    if(scan&&s.status==='ready'){const c=document.createElement('input');c.type='checkbox';c.checked=true;c.value=s.name;c.className='git-pick';head.append(c)}
    head.append(el('strong',s.name||s.folder),' ',pill(s.status));
    info.append(head,el('small',s.status==='error'?s.error:`${s.description} · ${s.files} file(s)${s.exists?' · will add a new version':''}${scan?'':' · '+s.status}`,'muted'));
    row.append(info);box.append(row);
  }
  if(res.skipped.length)box.append(el('p','Skipped (not text or too large): '+res.skipped.slice(0,10).join(', ')+(res.skipped.length>10?' …':''),'muted'));
  if(scan&&res.skills.some(s=>s.status==='ready')){
    const b=el('button','Import selected','primary');b.type='button';
    b.onclick=run(async()=>{const names=[...box.querySelectorAll('.git-pick:checked')].map(x=>x.value);if(!names.length)throw Error('Select at least one skill.');b.disabled=true;try{const done=await api('skill_import_git',gitArgs({names}));renderGit(done,false);await skills();notice('Imported '+done.skills.filter(s=>['added','updated'].includes(s.status)).length+' skill(s).')}finally{b.disabled=false}});
    box.append(b);
  }
}
$('git-form').onsubmit=run(async()=>{const b=$('git-form').querySelector('button');b.disabled=true;notice('Scanning repository…');try{gitScan=await api('skill_import_git',gitArgs({dry_run:true}));renderGit(gitScan,true);notice('Found '+gitScan.skills.length+' skill folder(s).')}finally{b.disabled=false}});
async function addFiles(entries,label){const files={};let skippedFiles=[];for(const[path,f]of entries){if(f.size>512*1024){skippedFiles.push(path);continue}const t=await f.text();if(t.includes('\0')||t.includes('�')){skippedFiles.push(path);continue}files[path]=t}if(!files['SKILL.md'])throw Error('No SKILL.md at the top of that selection.');const r=await api('skill_add',{files,changelog:'Added from the web UI ('+label+')'});await skills();notice(`${r.unchanged?'Unchanged':'Saved'} ${r.name} v${r.version}.`+(skippedFiles.length?' Skipped: '+skippedFiles.join(', '):''))}
$('skill-folder').onchange=run(async()=>{try{const picked=[...$('skill-folder').files];const entries=picked.map(f=>[f.webkitRelativePath.split('/').slice(1).join('/'),f]);await addFiles(entries,'folder')}finally{$('skill-folder').value=''}});
$('skill-files').onchange=run(async()=>{try{await addFiles([...$('skill-files').files].map(f=>[f.name,f]),'files')}finally{$('skill-files').value=''}});
$('paste-form').onsubmit=run(async()=>{const t=$('paste-skill').value;if(!t.trim())throw Error('Paste a SKILL.md first.');await addFiles([['SKILL.md',new Blob([t])]],'pasted');$('paste-form').reset()});
