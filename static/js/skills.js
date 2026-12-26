/* Skills: list, view, delete, and adding skills from git, a folder, files or a pasted SKILL.md. The Purpose chips under the filter box keep
   only skills with one purpose tag (web, security, ...); typing tag:security in the filter box does the same. The sort menu orders the library
   by name, newest or most used, and "Who gets which skills" sets which computers and apps follow which skills (synced by their clients). */
/* ---- Skills ---- */
let skillList=[],openSkill=null,skillTagList=[],skillTag='';
function skillKb(n){return n<1024?n+' B':(n/1024).toFixed(1)+' KiB'}
function tagLabel(id){const t=skillTagList.find(x=>x.id===id);return t?t.label:id}
function tagId(word){const t=skillTagList.find(x=>x.id===word||x.label.toLowerCase()===word);return t?t.id:word}
function skillQuery(){
  const text=[],tags=skillTag?[skillTag]:[];
  for(const w of $('skill-filter').value.trim().toLowerCase().split(/\s+/)){if(w.startsWith('tag:'))tags.push(...w.slice(4).split(',').filter(Boolean).map(tagId));else if(w)text.push(w)}
  return{text:text.join(' '),tags};
}
let skillTagsAll=false;
function renderSkillTags(){
  if(skillTag&&!skillTagList.some(t=>t.id===skillTag))skillTag='';
  let row=$('skill-tags');
  if(!row){
    row=el('div',undefined,'actions start skill-tags');row.id='skill-tags';row.setAttribute('role','group');row.setAttribute('aria-label','Filter skills by purpose');row.style.marginTop='var(--s3)';
    $('skill-filter').closest('.toolbar').append(row);
  }
  const chip=(id,label,n,title)=>{
    const b=el('button',undefined,'chip');b.type='button';b.title=title;b.setAttribute('aria-pressed',String(skillTag===id));
    b.append(el('span',label),el('span',String(n),'chip-n'));
    b.onclick=()=>{skillTag=id;renderSkillTags();renderSkills(false)};
    return b;
  };
  // 1.291.0: the largest six and the chosen one; the others one press away
  const first=skillTagsAll?skillTagList:skillTagList.filter((t,i)=>i<6||t.id===skillTag),left=skillTagList.length-first.length;
  row.replaceChildren(el('span','Purpose','muted'),chip('','All',skillList.length,'Show every skill'),...first.map(t=>chip(t.id,t.label,t.skills,`Show the ${t.skills} skills for ${t.label}`)));
  if(left||skillTagsAll&&skillTagList.length>6){
    const more=el('button',skillTagsAll?'Fewer':`${left} more`,'chip');more.type='button';more.id='skill-tags-all';more.setAttribute('aria-expanded',String(skillTagsAll));
    more.onclick=()=>{skillTagsAll=!skillTagsAll;renderSkillTags();const b=$('skill-tags-all');if(b)b.focus()};row.append(more);
  }
  row.hidden=!skillTagList.length;
}
/* Long libraries are drawn 60 cards at a time (hub 1.231.0), with Show 60 more under them, as Memories does. Another filter, purpose or sort starts
   at the first 60 again. The count beside the filter, and the family chips of the Animated look, still speak of every skill. */
const SKILL_PAGE=60;
let skillLimit=SKILL_PAGE,skillView='',skillFilterTimer=0;
function skillMore(list,total){
  let row=$('skill-more');
  if(total<=skillLimit){row?.remove();return}
  if(!row){row=el('div',undefined,'memory-more');row.id='skill-more';list.after(row)}
  const next=Math.min(SKILL_PAGE,total-skillLimit),b=el('button',`Show ${next} more`);b.type='button';
  b.onclick=()=>{const from=skillLimit;skillLimit+=SKILL_PAGE;renderSkills(false,true);const c=list.children[from];if(c&&c.focus)c.focus()};
  row.replaceChildren(el('span',`Showing ${skillLimit} of ${total}`,'muted small-note'),b);
}
function renderSkills(animate,more){
  const q=skillQuery(),list=$('skill-list');list.replaceChildren();
  const shown=skillList.filter(s=>(!q.text||wmHas(q.text,s.name+' '+s.description))&&q.tags.every(t=>(s.tags||[]).includes(t)));
  const sort=$('skill-sort').value;
  shown.sort(sort==='newest'?(a,b)=>(b.updated||0)-(a.updated||0):sort==='uses'?(a,b)=>(b.uses||0)-(a.uses||0)||(b.last_used||0)-(a.last_used||0)||a.name.localeCompare(b.name):(a,b)=>a.name.localeCompare(b.name));
  $('skill-count').textContent=shown.length===skillList.length?skillList.length+' skills':shown.length+' of '+skillList.length;
  $('skills-view')?.classList.toggle('is-filtered',!!(q.text||q.tags.length));   // 1.307.0: what was searched for is right under the box: Newest skills waits
  const view=JSON.stringify([q,sort]);if(view!==skillView){skillView=view;skillLimit=SKILL_PAGE}
  const cards=shown.slice(0,skillLimit).map(s=>skillCard(s));
  list.append(...cards);
  if(animate)reveal(cards);
  if(!shown.length)list.append(skillList.length?emptyState('ill-search','No skills match that filter.','Try a shorter word or clear the filter.'):emptyState('ill-skills','No skills yet.','Import some above from a git repository, a folder or a pasted SKILL.md.'));
  skillMore(list,shown.length);
  if(more)return;   // the similar ones below are for the same words
  // 1.169.0: similar skills (search by meaning) under the list, leaving out the ones the filter already shows (static/js/search-all.js)
  let box=$('skill-similar');
  if(!box){box=el('div',undefined,'similar-results');box.id='skill-similar';box.setAttribute('aria-live','polite');list.after(box)}
  const names=new Set(shown.map(s=>s.name));
  searchSimilarInto(box,q.text,['skills'],r=>!names.has(r.hit.name),r=>{
    const s=skillList.find(x=>x.name===r.hit.name);
    return s&&q.tags.every(t=>(s.tags||[]).includes(t))?skillCard(s,r.similarity):null;
  },'Similar skills');
}
/** One skill's card in the library; similarity (0 to 1) marks a card found by meaning. */
function skillCard(s,similarity){
  const card=el('button',undefined,'card');card.type='button';
  const top=el('div',undefined,'card-top');top.append(icon('skill','card-ico'),el('span','v'+s.version,'badge'));
  if(similarity)top.append(el('span',searchSimilarWords(similarity),'badge info'));
  if(s.planted&&typeof plantedMark==='function')top.append(plantedMark(s.planted));   // 1.234.0: signs of planted instructions (static/js/planted.js)
  const meta=el('small',undefined,'card-foot');meta.append(s.author+' · ',timeEl(s.updated),' · '+skillKb(s.bytes));
  if(s.uses)meta.append(` · opened ${s.uses} time${s.uses===1?'':'s'}`);
  if(s.installed)meta.append(` · synced to ${s.installed}`);
  card.append(top,el('h2',s.name),el('p',s.description.length>220?s.description.slice(0,220)+'…':s.description));
  if(s.tags&&s.tags.length)card.append(el('small',s.tags.map(tagLabel).join(' · '),'card-tags muted'));
  card.append(meta);
  card.onclick=run(()=>showSkill(s.name),true);
  return card;
}
// 1.231.0: loading and showing are two things: after an import or a delete the list loads again without pulling you back to this page.
async function skills(){view('skills');await skillsLoad()}
async function skillsAgain(){if(currentView==='skills'||skillList.length)await skillsLoad()}
async function skillsLoad(){if(!skillList.length)$('skill-list').replaceChildren(...skelCards(4));[skillList,skillTagList]=await Promise.all([api('skill_catalog'),api('skill_tags_list')]);renderSkillTags();renderSkills(true);await renderSkillSubs()}
{
  const s=document.createElement('select');s.id='skill-sort';s.setAttribute('aria-label','Sort skills');
  for(const [v,t] of [['name','A to Z'],['newest','Newest first'],['uses','Most used']]){const o=el('option',t);o.value=v;s.append(o)}
  s.onchange=()=>renderSkills(false);
  $('skill-count').before(s);
}
/* ---- Who gets which skills: follows by everyone, a computer or one key, of a purpose tag or one skill (optionally held at a version).
   A computer's client installs what it follows into its agents' skill folders when it checks in (aihub.py skills). ---- */
function subsPanel(){
  let p=$('skill-subs-panel');if(p)return p;
  p=el('article',undefined,'panel');p.id='skill-subs-panel';
  const field=(label,ctl)=>{const l=el('label',label);l.append(ctl);return l};
  const select=id=>{const s=document.createElement('select');s.id=id;return s};
  const who=select('sub-who'),kind=select('sub-kind'),which=select('sub-value'),pin=document.createElement('input');
  for(const [v,t] of [['tag','Every skill with a purpose'],['skill','One skill']]){const o=el('option',t);o.value=v;kind.append(o)}
  pin.id='sub-pin';pin.type='number';pin.min='1';pin.placeholder='Latest';
  const pair1=el('div',undefined,'field-pair'),pair2=el('div',undefined,'field-pair');
  pair1.append(field('Who',who),field('Follows',kind));pair2.append(field('Which',which),field('Hold at version (optional)',pin));
  const form=el('form');form.id='skill-sub-form';
  const add=el('button','Add','primary');add.type='submit';
  form.append(pair1,pair2,add);
  const list=el('div',undefined,'rows');list.id='skill-subs';
  const self=document.createElement('input');self.type='checkbox';self.id='skill-subs-self';
  const selfLabel=el('label',undefined,'inline');selfLabel.append(self,' Computers and apps may change what they follow themselves');
  p.append(el('span','SYNC / FOLLOW','eyebrow'),el('h3','Who gets which skills'),
    el('p','A computer\'s client installs the skills it follows into its agents\' skill folders when it checks in, and updates them when a new version is published. Hold a skill at a version to keep it there.','muted small-note'),
    list,form,selfLabel);
  kind.onchange=fillSubWhich;
  form.onsubmit=busyHandler(add,async()=>{
    const k=kind.value,value=which.value,v=parseInt(pin.value||'0',10)||0;
    if(!value)throw Error(k==='tag'?'No skills have a purpose tag yet.':'No skills yet.');
    await api('skill_subscribe',{subscriber:who.value,kind:k,value,pin:v});
    pin.value='';notice('Added. It reaches that computer the next time its client checks in.');await renderSkillSubs();
  });
  self.onchange=run(async()=>{self.disabled=true;try{await api('skill_subscriptions_setting',{self_service:self.checked})}catch(e){self.checked=!self.checked;throw e}finally{self.disabled=false}});
  const slot=typeof settingsSlot==='function'&&settingsSlot('skill-subs-panel');   // 1.74.0: on Settings, Skills and memories
  if(slot){
    slot.append(p);
    const cols=document.querySelector('#skills-view > .columns');
    if(cols&&!$('skill-subs-moved')){
      const n=el('p',undefined,'muted small-note moved-note');n.id='skill-subs-moved';
      const go=el('button','Settings, Skills and memories','link-button');go.type='button';go.dataset.settingsLink='skills';
      n.append('Which computers and apps get which skills: ',go,'.');cols.after(n);
    }
  }else document.querySelector('#skills-view > .columns').after(p);   // under the two Add panels, above Newest skills and the library
  return p;
}
function fillOptions(s,opts){const was=s.value;s.replaceChildren();for(const [v,t] of opts){const o=el('option',t);o.value=v;s.append(o)}if(opts.some(o=>o[0]===was))s.value=was}
function fillSubWhich(){
  const tag=$('sub-kind').value==='tag';
  fillOptions($('sub-value'),tag?skillTagList.map(t=>[t.id,`${t.label} (${t.skills})`]):skillList.map(s=>[s.name,s.name]).sort((a,b)=>a[1].localeCompare(b[1])));
  $('sub-pin').disabled=tag;if(tag)$('sub-pin').value='';
}
function fillSubWho(computers){
  const opts=[['*','Every computer and app']];
  for(const pc of computers){
    if(pc.id)opts.push([pc.id,pc.name+' (every agent on it)']);
    for(const c of pc.clients)opts.push([c.id,pc.id?`${c.label} on ${pc.name}`:c.label+(c.id.startsWith('oc_')?' (app)':'')]);
  }
  fillOptions($('sub-who'),opts);
}
async function renderSkillSubs(){
  subsPanel();
  const [subs,computers]=await Promise.all([api('skill_subscriptions'),api('computers_list')]);
  fillSubWho(computers);fillSubWhich();$('skill-subs-self').checked=subs.self_service;
  const box=$('skill-subs');box.replaceChildren();
  for(const s of subs.subscriptions){
    const row=el('div',undefined,'token-row'),info=el('span',undefined,'row-info'),head=el('span',undefined,'row-title');
    head.append(el('strong',s.who),' follows ',s.kind==='tag'?'every '+tagLabel(s.value)+' skill':el('strong',s.value));
    if(s.pin)head.append(' ',pill('held at v'+s.pin,'info'));
    if(s.missing)head.append(' ',pill('skill deleted','warn'));
    info.append(head,el('small',`added ${ago(s.created)} ${s.by==='web'?'in the portal':'by '+s.by}`,'muted'));
    const actions=el('span',undefined,'row-actions'),stop=el('button','Stop','danger-ghost sm');stop.type='button';
    stop.onclick=busyHandler(stop,async()=>{await api('skill_unsubscribe',{subscriber:s.subscriber,kind:s.kind,value:s.value});notice('Stopped. Synced copies are removed at the next check-in.');await renderSkillSubs()});
    actions.append(stop);row.append(icon('skill','row-ico'),info,actions);box.append(row);
  }
  if(!subs.subscriptions.length)box.append(emptyState('ill-skills','Nothing is followed yet.','Add a follow below: every computer, one computer or one app, by purpose or by skill.',true));
  fold(box,{keep:4,noun:'follows'});
}
/* One file of the open skill, under the list of them and its own name, from its top (hub 1.307.0). Markdown is drawn. A text that may hold what people do not see (marked by static/js/planted.js, or with a comment in it) stays as it is written. */
let skillFileSeq=0;
function skillFileShow(path,text){
  const pre=$('skill-md'),name=$('skill-file-name'),files=$('skill-files-list');text=String(text||'');
  $('skill-md-read')?.remove();if(typeof dgAfter==='function')dgAfter(pre,'');
  let read=null;
  if(mdIs(path)&&!openSkill.planted&&!text.includes('<!--')&&text.length<=MD_MAX)try{read=mdBuild(mdParse(text),{path,has:()=>false})}catch(e){}
  pre.textContent=read?'':text;pre.hidden=!!read;
  if(read){read.id='skill-md-read';pre.after(read)}else if(mdIs(path)&&typeof dgAfter==='function')dgAfter(pre,text);
  name.textContent=path;name.hidden=false;
  for(const x of files.children)x.classList.toggle('selected',x.dataset.path===path);
  const at=pre.closest?.('.dialog-body');if(at)at.scrollTop=0;
}
async function showSkill(name){
  openSkill=await api('skill_get',{name});
  $('skill-title').textContent=openSkill.name+' · v'+openSkill.version;
  $('skill-meta').textContent=`${openSkill.author} · ${date(openSkill.created)}${openSkill.changelog?' · '+openSkill.changelog:''}${openSkill.tags&&openSkill.tags.length?' · Purpose: '+openSkill.tags.map(tagLabel).join(', '):''}`;
  if(typeof plantedNote==='function')plantedBefore($('skill-md'),plantedNote(openSkill.planted,'This skill'));
  const files=$('skill-files-list');files.replaceChildren();
  for(const f of openSkill.files){
    const b=el('button',undefined,'file');b.type='button';
    b.append(icon('file','file-ico'),el('span',f.path,'file-name'),el('span',skillKb(f.bytes),'file-size'));
    b.dataset.path=f.path;b.onclick=run(async()=>{const s=openSkill,seq=++skillFileSeq,r=await api('skill_read_file',{name:s.name,path:f.path});if(openSkill===s&&seq===skillFileSeq)skillFileShow(f.path,r.text)});
    files.append(b);
  }
  skillFileSeq++;skillFileShow('SKILL.md',openSkill.skill_md);
  const vs=$('skill-versions');vs.replaceChildren(el('h3','Versions'));
  for(const v of openSkill.versions)vs.append(el('p',`v${v.version} · ${v.author} · ${date(v.created)}${v.changelog?' · '+v.changelog:''}`,'muted'));
  openDialog($('skill-dialog'));$('skill-dialog').querySelector('.dialog-body')?.scrollTo?.(0,0);
}
$('skills-tab').onclick=run(skills);
$('skill-filter').oninput=()=>{clearTimeout(skillFilterTimer);skillFilterTimer=setTimeout(()=>renderSkills(false),120)};
$('close-skill').onclick=()=>shut($('skill-dialog'));
$('delete-skill').onclick=run(async()=>{const s=openSkill;if(!s||!await askYesNo({title:'Delete skill '+s.name+' and all its versions?',text:'Agents on every site lose it.',yes:'Delete skill',danger:true}))return;await api('skill_delete',{name:s.name});shut($('skill-dialog'));notice('Deleted '+s.name+'.');await skillsAgain()});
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
    b.onclick=run(async()=>{const names=[...box.querySelectorAll('.git-pick:checked')].map(x=>x.value);if(!names.length)throw Error('Select at least one skill.');b.disabled=true;try{const done=await api('skill_import_git',gitArgs({names}));renderGit(done,false);await skillsAgain();notice('Imported '+done.skills.filter(s=>['added','updated'].includes(s.status)).length+' skill(s).')}finally{b.disabled=false}});
    box.append(b);
  }
}
$('git-form').onsubmit=run(async()=>{const b=$('git-form').querySelector('button');b.disabled=true;notice('Scanning repository…');try{gitScan=await api('skill_import_git',gitArgs({dry_run:true}));renderGit(gitScan,true);notice('Found '+gitScan.skills.length+' skill folder(s).')}finally{b.disabled=false}});
async function addFiles(entries,label){const files={};let skippedFiles=[];for(const[path,f]of entries){if(f.size>512*1024){skippedFiles.push(path);continue}const t=await f.text();if(t.includes('\0')||t.includes('�')){skippedFiles.push(path);continue}files[path]=t}if(!files['SKILL.md'])throw Error('No SKILL.md at the top of that selection.');const r=await api('skill_add',{files,changelog:'Added from the web UI ('+label+')'});await skillsAgain();notice(`${r.unchanged?'Unchanged':'Saved'} ${r.name} v${r.version}.`+(skippedFiles.length?' Skipped: '+skippedFiles.join(', '):''))}
$('skill-folder').onchange=run(async()=>{try{const picked=[...$('skill-folder').files];const entries=picked.map(f=>[f.webkitRelativePath.split('/').slice(1).join('/'),f]);await addFiles(entries,'folder')}finally{$('skill-folder').value=''}});
$('skill-files').onchange=run(async()=>{try{await addFiles([...$('skill-files').files].map(f=>[f.name,f]),'files')}finally{$('skill-files').value=''}});
$('paste-form').onsubmit=run(async()=>{const t=$('paste-skill').value;if(!t.trim())throw Error('Paste a SKILL.md first.');await addFiles([['SKILL.md',new Blob([t])]],'pasted');$('paste-form').reset()});
