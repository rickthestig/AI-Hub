const $=id=>document.getElementById(id);let projects=[],current=null,selectedFile=null,deviceBundle=null;

/* ---- Motion and DOM helpers ---- */
const reduceMotion=matchMedia('(prefers-reduced-motion: reduce)');
const motionOK=()=>!reduceMotion.matches;
const EASE='cubic-bezier(.22,1,.36,1)';          // ease-out-quint: fast start, soft landing
const SPRING='cubic-bezier(.34,1.45,.64,1)';     // slight overshoot, a CSS stand-in for a stiff spring
function anim(node,frames,opts={}){
  if(!node||!motionOK()||!node.animate)return null;
  try{return node.animate(frames,{duration:220,easing:EASE,...opts})}catch(e){return null}
}
function el(tag,text,cls){const n=document.createElement(tag);if(text!==undefined)n.textContent=text;if(cls)n.className=cls;return n}
function icon(name,cls){
  const src=$('icons').content.querySelector(`[data-i="${name}"]`);
  const n=src?src.cloneNode(true):el('span');
  n.removeAttribute('data-i');
  if(cls)n.classList.add(...cls.split(' '));
  return n;
}
function skel(cls){const n=el('span',undefined,'skel'+(cls?' '+cls:''));n.setAttribute('aria-hidden','true');return n}
function skelRows(n,cls='skel-row'){const out=[];for(let i=0;i<n;i++){const r=el('div',undefined,cls);r.append(skel('w30'),skel('w70'),skel('w45 thin'));out.push(r)}return out}
function skelStats(n){const out=[];for(let i=0;i<n;i++){const s=el('div',undefined,'stat');s.append(skel('w45 tall'),skel('w70 thin'));out.push(s)}return out}
function emptyState(ill,title,text,compact){
  const n=el('div',undefined,'empty'+(compact?' compact':''));
  n.append(icon(ill));
  const t=el('div');t.append(el(compact?'strong':'h3',title));if(text)t.append(el('p',text,'muted'));
  n.append(t);
  return n;
}

/* ---- Toast notices (the #notice element is the toast region) ---- */
const TOAST_MS=5200;
function dismissToast(t){
  if(!t||t.classList.contains('leaving'))return;
  t.classList.add('leaving');clearTimeout(t._timer);
  const a=anim(t,[{opacity:1,transform:'none'},{opacity:0,transform:'translateX(16px) scale(.98)'}],{duration:180,easing:'ease-in',fill:'forwards'});
  if(a){a.onfinish=()=>t.remove();setTimeout(()=>t.remove(),400)}else t.remove();
}
function scheduleToast(t){clearTimeout(t._timer);t._timer=setTimeout(()=>dismissToast(t),TOAST_MS)}
const notice=(text,error=false)=>{
  const box=$('notice');
  // One slot for informational messages (progress updates replace each other); errors stack and stay.
  let t=error?null:box.querySelector('.toast:not(.error):not(.leaving)');
  if(t){
    t.querySelector('.toast-text').textContent=text;
    anim(t,[{transform:'scale(1.02)'},{transform:'none'}],{duration:260,easing:SPRING});
  }else{
    t=el('div',undefined,'toast'+(error?' error':''));
    t.setAttribute('role',error?'alert':'status');
    const x=el('button',undefined,'toast-close');x.type='button';x.setAttribute('aria-label','Dismiss notification');x.append(icon('x'));
    x.onclick=()=>dismissToast(t);
    t.append(icon(error?'alert':'check','toast-ico'),el('span',text,'toast-text'),x);
    if(!error){
      t.onmouseenter=()=>clearTimeout(t._timer);t.onmouseleave=()=>scheduleToast(t);
      t.addEventListener('focusin',()=>clearTimeout(t._timer));t.addEventListener('focusout',()=>scheduleToast(t));
    }
    box.append(t);
    anim(t,[{opacity:0,transform:'translateY(12px) scale(.96)'},{opacity:1,transform:'none'}],{duration:320,easing:SPRING});
  }
  if(!error)scheduleToast(t);
  const live=box.querySelectorAll('.toast:not(.leaving)');
  if(live.length>4)dismissToast(live[0]);
};

async function api(op,args={}){const r=await fetch('api/rpc',{method:'POST',headers:{'Content-Type':'application/json','X-AI-Request':'1'},body:JSON.stringify({op,args})});const data=await r.json();if(!r.ok)throw Error(data.error||'Request failed');return data}
function run(fn){return async e=>{if(e)e.preventDefault();try{await fn(e)}catch(err){notice(err.message,true)}}}

/* ---- Dialogs: animated open/close, Esc animates, light dismiss for read-only dialogs ---- */
function openDialog(d){
  if(d.open)return;
  d._closing=false;
  d.showModal();
  anim(d,[{opacity:0,transform:'translateY(14px) scale(.97)'},{opacity:1,transform:'none'}],{duration:300,easing:SPRING});
}
function shut(d){
  if(!d.open||d._closing)return;
  d._closing=true;
  const a=anim(d,[{opacity:1,transform:'none'},{opacity:0,transform:'translateY(8px) scale(.98)'}],{duration:150,easing:'ease-in'});
  const done=()=>{if(!d._closing)return;d._closing=false;if(d.open)d.close()};
  if(a){a.onfinish=done;setTimeout(done,300)}else done();
}
for(const d of document.querySelectorAll('dialog')){
  d.addEventListener('cancel',e=>{e.preventDefault();shut(d)});
  if(d.classList.contains('wide'))d.addEventListener('click',e=>{
    if(e.target!==d)return;
    const r=d.getBoundingClientRect();
    if(e.clientX<r.left||e.clientX>r.right||e.clientY<r.top||e.clientY>r.bottom)shut(d);
  });
}

/* ---- Views ---- */
const HEAD={  // [eyebrow, title, subtitle]: a plain view name only; empty parts are hidden
  projects:['','Projects',''],
  connections:['','Connect devices',''],
  skills:['','Skills',''],
  status:['','Hub status','']
};
let currentView='projects';
function moveNavIndicator(){
  const side=$('sidebar');document.documentElement.style.setProperty('--topbar',(getComputedStyle(side).position==='sticky'?side.offsetHeight:0)+'px');
  const list=document.querySelector('.nav-list'),ind=list.querySelector('.nav-indicator'),b=list.querySelector('.nav.active');
  if(!b||!b.offsetHeight){ind.style.opacity='0';return}
  if(list.scrollWidth>list.clientWidth){const l=b.offsetLeft-12,r=b.offsetLeft+b.offsetWidth-list.clientWidth+12;if(list.scrollLeft>l)list.scrollLeft=l;else if(list.scrollLeft<r)list.scrollLeft=r}
  ind.style.opacity='1';ind.style.height=b.offsetHeight+'px';ind.style.width=b.offsetWidth+'px';
  ind.style.transform=`translate(${b.offsetLeft}px,${b.offsetTop}px)`;
  list.classList.add('has-indicator');
  requestAnimationFrame(()=>list.classList.add('ready'));
}
function view(name){
  const prev=currentView;currentView=name;
  for(const v of ['projects','detail','connections','skills','status'])$(v+'-view').hidden=v!==name;
  $('projects-tab').classList.toggle('active',name==='projects'||name==='detail');$('connections-tab').classList.toggle('active',name==='connections');$('skills-tab').classList.toggle('active',name==='skills');$('status-tab').classList.toggle('active',name==='status');
  for(const id of ['projects-tab','connections-tab','skills-tab','status-tab']){const b=$(id);if(b.classList.contains('active'))b.setAttribute('aria-current','page');else b.removeAttribute('aria-current')}
  $('new-project').hidden=name==='connections'||name==='skills'||name==='status';
  document.body.dataset.view=name;
  const h=HEAD[name];
  if(h){$('eyebrow').textContent=h[0];$('title').textContent=h[1];$('subtitle').textContent=h[2]}
  moveNavIndicator();
  if(prev!==name){
    window.scrollTo(0,0);
    anim($(name+'-view'),[{opacity:0,transform:'translateY(10px)'},{opacity:1,transform:'none'}],{duration:300});
    if(h)anim($('page-header'),[{opacity:.2},{opacity:1}],{duration:260});
    if(name==='detail')requestAnimationFrame(moveTabIndicator);
  }
}
addEventListener('resize',()=>{moveNavIndicator();moveTabIndicator()});

/* ---- Time ---- */
function date(t){return new Date(t*1000).toLocaleString()}
function shortDate(t){return new Date(t*1000).toLocaleString(undefined,{dateStyle:'medium',timeStyle:'short'})}
function ago(t){
  if(!t)return '—';
  const s=Math.round(Date.now()/1000-t);
  if(s<0||s>7*86400)return date(t);
  if(s<60)return 'just now';
  if(s<3600)return Math.floor(s/60)+' min ago';
  if(s<86400)return Math.floor(s/3600)+' h ago';
  return Math.floor(s/86400)+' d ago';
}
// <time> that keeps its relative text fresh; mode 'both' also shows the absolute date.
function timeEl(t,mode,prefix=''){
  const n=el('time');
  if(!t){n.textContent=prefix+'—';return n}
  n.dateTime=new Date(t*1000).toISOString();n.title=date(t);
  n.dataset.t=t;n.dataset.mode=mode||'';n.dataset.prefix=prefix;
  paintTime(n);
  return n;
}
function paintTime(n){
  const t=+n.dataset.t,rel=ago(t);
  n.textContent=n.dataset.prefix+(n.dataset.mode==='both'&&rel!==date(t)?rel+' · '+shortDate(t):rel);
}
setInterval(()=>{if(!document.hidden)for(const n of document.querySelectorAll('time[data-t]'))paintTime(n)},30000);

/* ---- Status pills ---- */
const PILL={pending:'warn',running:'info',claimed:'info',ready:'info',done:'success',added:'success',updated:'success',failed:'danger',error:'danger',superseded:'neutral',cancelled:'neutral',canceled:'neutral',skipped:'neutral',pruned:'neutral',archived:'neutral',unchanged:'neutral'};
function pill(text,kind){const n=el('span',text,'pill pill-'+(kind||PILL[text]||'neutral'));return n}

/* ---- Stagger and reveal-on-scroll (IntersectionObserver) ---- */
const revealIO='IntersectionObserver' in window?new IntersectionObserver(entries=>{
  let k=0;
  for(const e of entries){
    if(!e.isIntersecting)continue;
    const n=e.target;revealIO.unobserve(n);
    n.style.setProperty('--i',Math.min(k++,10));
    n.classList.remove('pre');n.classList.add('enter');
  }
}):null;
// Items already on screen stagger in at once; items further down are only hidden until they scroll into view.
function reveal(nodes){
  if(!motionOK()||!nodes.length)return;
  const h=innerHeight,tops=nodes.map(n=>n.getBoundingClientRect().top);
  let k=0;
  nodes.forEach((n,i)=>{
    if(tops[i]<h||!revealIO){n.style.setProperty('--i',Math.min(k++,12));n.classList.add('enter')}
    else{n.classList.add('pre');revealIO.observe(n)}
  });
}

async function refresh(){if(!projects.length)$('project-list').replaceChildren(...skelCards(6));projects=await api('list_projects');$('project-list').removeAttribute('aria-busy');renderProjects(true)}
function skelCards(n){const out=[];for(let i=0;i<n;i++){const c=el('div',undefined,'card skel-card');c.append(skel('sq'),skel('w60 tall'),skel('w90'),skel('w70'),skel('w40 thin'));out.push(c)}return out}
function resumeText(){const c=current.checkpoint;return `Continue project "${current.name}" (${current.id}), revision ${current.selected_revision}.\nFirst pull the latest project files with the AI Workspace client.\nRead the shared checkpoint and inspect the files before changing them.\n\nLast prompt:\n${c.prompt||'No prompt saved yet.'}\n\nCompleted:\n${c.summary||'No checkpoint yet.'}\n\nNext steps:\n${c.next_steps||'Review the project and ask what to do next.'}\n\nSave an updated checkpoint when finished.`}

/* ---- Project detail: sub-navigation ---- */
let detailPane='overview';
function moveTabIndicator(){
  const bar=$('detail-tabs'),ind=bar.querySelector('.subnav-indicator'),b=bar.querySelector('[aria-selected="true"]');
  if(!b||!b.offsetWidth)return;
  ind.style.transform=`translateX(${b.offsetLeft}px) scaleX(${b.offsetWidth/100})`;
  requestAnimationFrame(()=>bar.classList.add('ready'));
}
function showPane(name,focus){
  const changed=name!==detailPane;detailPane=name;
  for(const b of $('detail-tabs').querySelectorAll('[role=tab]')){
    const on=b.dataset.pane===name;
    b.setAttribute('aria-selected',String(on));b.tabIndex=on?0:-1;
    $('pane-'+b.dataset.pane).hidden=!on;
    if(on&&focus)b.focus();
    if(on&&b.scrollIntoView&&$('detail-tabs').scrollWidth>$('detail-tabs').clientWidth)b.scrollIntoView({block:'nearest',inline:'nearest'});
  }
  moveTabIndicator();
  if(changed)anim($('pane-'+name),[{opacity:0,transform:'translateY(6px)'},{opacity:1,transform:'none'}],{duration:240});
}
{
  const tabs=[...$('detail-tabs').querySelectorAll('[role=tab]')];
  for(const b of tabs){
    b.onclick=()=>showPane(b.dataset.pane);
    b.onkeydown=e=>{
      const i=tabs.indexOf(b);let j=null;
      if(e.key==='ArrowRight')j=(i+1)%tabs.length;else if(e.key==='ArrowLeft')j=(i-1+tabs.length)%tabs.length;else if(e.key==='Home')j=0;else if(e.key==='End')j=tabs.length-1;
      if(j!==null){e.preventDefault();showPane(tabs[j].dataset.pane,true)}
    };
  }
}
function setCount(id,n,hot){const c=$(id);c.textContent=n?String(n):'';c.classList.toggle('hot',!!hot)}
function lockDetail(on){for(const n of document.querySelectorAll('#detail-view .ph-side,#detail-view .pane'))n.inert=on}
function detailSkeleton(){
  lockDetail(true);
  $('project-name').replaceChildren(skel('w40 xl'));$('project-description').replaceChildren(skel('w60'));
  $('project-id').textContent='';$('project-meta').textContent='';
  $('revision').textContent='';$('revision').classList.add('is-empty');
  $('historical-banner').hidden=true;
  const lines=[];for(const w of ['w90','w70','w80','w30','w60','w45','w70'])lines.push(skel(w),el('br'));
  $('resume').replaceChildren(...lines);
  $('files').replaceChildren(...skelRows(3,'skel-row slim'));$('history').replaceChildren(...skelRows(4));
  $('stats').replaceChildren(...skelStats(6));$('handoff-list').replaceChildren(...skelRows(2));
  for(const id of ['count-files','count-history','count-handoff'])setCount(id,0);
}
let openSeq=0;
async function openProject(id,revision){
  const seq=++openSeq,prevView=currentView,same=current&&current.id===id&&currentView==='detail';
  if(!same){
    if(!current||current.id!==id)showPane('overview');
    view('detail');detailSkeleton();
  }
  $('detail-view').setAttribute('aria-busy','true');
  let data;
  try{data=await api('get_project',{project_id:id,history_limit:200,...(revision===undefined?{}:{revision})})}
  catch(err){if(!same&&seq===openSeq){lockDetail(false);view(prevView==='detail'?'projects':prevView)}throw err}
  finally{if(seq===openSeq)$('detail-view').removeAttribute('aria-busy')}
  if(seq!==openSeq)return;
  current=data;
  renderDetail();
  lockDetail(false);
  await renderDetailExtras();
}
function renderDetail(){
  const id=current.id;
  $('project-name').textContent=current.name;$('project-description').textContent=current.description;$('project-id').textContent=current.id;
  $('revision').textContent='Revision '+current.selected_revision+(current.selected_revision!==current.revision?' · historical':' · latest');
  $('revision').classList.remove('is-empty');$('revision').classList.toggle('badge-warn',current.selected_revision!==current.revision);
  const c=current.checkpoint||{},who=[c.model,c.device].filter(Boolean).join(' · ');
  $('project-meta').replaceChildren(timeEl(current.updated,'','Updated '));if(who)$('project-meta').append(' · '+who);
  $('resume').textContent=resumeText();
  $('files').replaceChildren();
  const names=Object.keys(current.manifest).sort();
  for(const name of names){
    const b=el('button',undefined,'file');b.type='button';
    const cut=name.lastIndexOf('/');
    const label=el('span',undefined,'file-name');
    if(cut>=0)label.append(el('span',name.slice(0,cut+1),'file-dir'));
    label.append(el('span',name.slice(cut+1),'file-base'));
    b.append(icon('file','file-ico'),label);
    b.onclick=run(async()=>{selectedFile=await api('read_file',{project_id:id,path:name,revision:current.selected_revision});$('file-title').textContent=name;$('file-preview').textContent=selectedFile.text??'Binary file — download to open.';openDialog($('file-dialog'))});
    $('files').append(b);
  }
  if(!names.length)$('files').append(emptyState('ill-projects','No files yet.','Upload here or sync from an enrolled device.',true));
  $('files-note').textContent=names.length?`${names.length} file(s) in revision ${current.selected_revision}`:'';
  setCount('count-files',names.length);setCount('count-history',current.history_total);
  renderHistory();
  $('checkpoint-form').querySelector('button').disabled=current.selected_revision!==current.revision;$('upload').disabled=current.selected_revision!==current.revision;
}

/* ---- Connections ---- */
async function connections(){
  view('connections');
  if(!$('tokens').children.length||$('tokens').querySelector('.skel'))$('tokens').replaceChildren(...skelRows(2));
  const [all,computers]=await Promise.all([api('tokens_list'),api('computers_list')]);
  $('tokens').replaceChildren();
  // Clients are listed under their computer: keys that presented the same signature belong to one computer.
  const byId=Object.fromEntries(all.map(t=>[t.id,t])),list=[];
  for(const pc of computers){
    const members=pc.clients.map(c=>byId[c.id]).filter(Boolean);
    if(pc.id){const head=el('div',undefined,'computer-head');head.append(el('strong',pc.name),' ',el('small',`${pc.id} · ${members.length} client${members.length===1?'':'s'}`,'muted'));members[0].groupHead=head}
    list.push(...members);
  }
  for(const t of all)if(!list.includes(t))list.push(t);
  for(const t of list){
    if(t.groupHead)$('tokens').append(t.groupHead);
    const row=el('div',undefined,'token-row');
    const b=el('button','Revoke','danger-ghost sm');b.type='button';
    b.onclick=run(async()=>{if(!confirm('Revoke access for '+t.label+'?'))return;await api('tokens_revoke',{id:t.id});await connections()});
    const info=el('span',undefined,'row-info');
    const head=el('span',undefined,'row-title');head.append(el('strong',t.label),' ',pill(t.enrolled?'enrolled':t.bound?'needs enrollment':'not bound',t.enrolled?'success':t.bound?'warn':'neutral'));
    if(t.bound&&!t.enrolled)head.title='This client predates computer enrollment. Update its aihub.py and run: python aihub.py enroll';
    const agents=[...new Set([t.info.agent,t.info.agents].filter(Boolean).join(',').split(',').filter(Boolean))];
    info.append(head,el('small',[t.info.hostname||'not yet connected',agents.length?'agents: '+agents.join(', '):'',t.info.client||'',t.last_seen?'seen '+ago(t.last_seen):'never seen',t.bound?'fingerprint '+t.fingerprint:'not bound to a computer yet',t.homes.length?'home of '+t.homes.length+' project(s)':''].filter(Boolean).join(' · '),'muted'));
    const actions=el('span',undefined,'row-actions');
    if(t.bound){const u=el('button','Unbind','sm');u.type='button';u.title='Let this key pair with a replacement computer';u.onclick=run(async()=>{if(!confirm('Unbind '+t.label+'? The next computer to use its key becomes its device.'))return;await api('device_unbind',{id:t.id});await connections()});actions.append(u)}
    const restrict=el('button',t.restricted?'Allow all projects':'Limit to granted projects','sm');
    restrict.onclick=run(async()=>{await api('device_restrict',{id:t.id,restricted:!t.restricted});await connections()});
    // Mode per client, chosen here and applied by the client at its next check-in (about every ten minutes). "computer decides" sends nothing.
    const modes=t.modes||{},wish=(key,label,options,actual)=>{
      const s=el('select',undefined,'sm mode-select');s.title=label+(actual?' (now on that computer: '+actual+')':'');
      for(const [value,text] of options){const o=el('option',text);o.value=value;if((modes[key]||'')===value)o.selected=true;s.append(o)}
      s.onchange=run(async()=>{await api('device_mode_set',{id:t.id,handoffs:key==='handoffs'?s.value:modes.handoffs||'',launch:key==='launch'?s.value:modes.launch||''});await connections()});
      return s;
    };
    actions.append(
      wish('handoffs','Incoming handoffs',[['','Handoffs: computer decides'],['notify','Handoffs: ask first'],['auto','Handoffs: open automatically'],['off','Handoffs: off']],t.info.handoff_mode),
      wish('launch','How agents open',[['','Agents: computer decides'],['auto','Agents: app, else terminal'],['desktop','Agents: desktop app only'],['terminal','Agents: terminal only']],t.info.launch_mode));
    actions.append(restrict,b);
    row.append(icon('device','row-ico'),info,actions);
    $('tokens').append(row);
  }
  if(!list.length)$('tokens').append(emptyState('ill-inbox','No devices yet.','Create one above to download its ZIP.',true));
}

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
$('skills-tab').onclick=run(skills);$('skill-filter').oninput=()=>renderSkills(false);$('close-skill').onclick=()=>shut($('skill-dialog'));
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

/* ---- Create project, navigation ---- */
$('new-project').onclick=()=>openDialog($('project-dialog'));$('cancel-project').onclick=()=>shut($('project-dialog'));
$('create-form').onsubmit=run(async()=>{const p=await api('create_project',{name:$('name').value,description:$('description').value});shut($('project-dialog'));$('create-form').reset();await refresh();await openProject(p.id)});
$('projects-tab').onclick=run(async()=>{view('projects');await refresh()});$('back').onclick=$('projects-tab').onclick;$('refresh').onclick=run(refresh);$('connections-tab').onclick=run(connections);
$('checkpoint-form').onsubmit=run(()=>withBusy($('checkpoint-form').querySelector('button'),async()=>{await api('checkpoint',{project_id:current.id,base_revision:current.selected_revision,summary:$('summary').value,prompt:$('prompt').value,next_steps:$('next-steps').value,device:'Web browser',model:'Manual'});$('checkpoint-form').reset();await openProject(current.id);notice('Checkpoint saved.')}));
async function sha256(buffer){return[...new Uint8Array(await crypto.subtle.digest('SHA-256',buffer))].map(b=>b.toString(16).padStart(2,'0')).join('')}
$('upload').onchange=run(async()=>{const hashes={};let total=0;const picked=[...$('upload').files];try{for(const f of picked){total+=f.size;if(f.size>20*1024*1024||total>50*1024*1024)throw Error('Limit: 20 MiB per file, 50 MiB per upload.')}let n=0;for(const f of picked){notice(`Uploading ${++n} of ${picked.length}: ${f.name}`);const bytes=await f.arrayBuffer(),h=await sha256(bytes);const r=await fetch('api/blob/'+h,{method:'PUT',headers:{'Content-Type':'application/octet-stream','X-AI-Request':'1'},body:bytes});if(!r.ok)throw Error((await r.json().catch(()=>({}))).error||'Upload failed for '+f.name);hashes[f.name]=h}if(picked.length){await api('checkpoint',{project_id:current.id,base_revision:current.selected_revision,summary:'Uploaded '+Object.keys(hashes).join(', '),hashes,device:'Web browser'});await openProject(current.id);notice('Files uploaded and versioned.')}}finally{$('upload').value=''}});
function downloadBundle(){if(!deviceBundle)return;const bytes=Uint8Array.from(atob(deviceBundle.zip_base64),c=>c.charCodeAt(0));const url=URL.createObjectURL(new Blob([bytes],{type:'application/zip'}));const a=el('a');a.href=url;a.download=deviceBundle.filename;document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),60000)}
$('download-bundle').onclick=downloadBundle;
$('token-form').onsubmit=run(async()=>{const button=$('token-form').querySelector('button');button.disabled=true;try{const t=await api('create_device_bundle',{label:$('device-name').value});deviceBundle=t;$('token-value').value=t.token;$('new-token').hidden=false;downloadBundle();await connections();notice('Device created. Your ZIP contains the client, instructions, and key. If the download did not start, use Download device ZIP again.')}finally{button.disabled=false}});$('copy-token').onclick=run(async()=>{await navigator.clipboard.writeText($('token-value').value);notice('Token copied.')});$('copy-resume').onclick=run(async()=>{await navigator.clipboard.writeText(resumeText());notice('Resume prompt copied.')});$('close-file').onclick=()=>shut($('file-dialog'));$('download-file').onclick=run(async()=>{const r=await fetch('api/blob/'+selectedFile.hash);if(!r.ok)throw Error('Download failed');const url=URL.createObjectURL(await r.blob());const a=el('a');a.href=url;a.download=selectedFile.path.split('/').pop();a.click();setTimeout(()=>URL.revokeObjectURL(url),1000)});

/* ---- Helpers ---- */
function fmtBytes(n){
  if(typeof n!=='number'||!isFinite(n))return '—';
  const units=['B','KiB','MiB','GiB','TiB'];
  let i=0;
  while(n>=1024&&i<units.length-1){n/=1024;i++}
  return (i===0?String(n):n.toFixed(n>=100?0:1))+' '+units[i];
}
function dur(s){
  if(s<3600)return Math.floor(s/60)+' min';
  if(s<86400)return Math.floor(s/3600)+' h';
  return Math.floor(s/86400)+' d '+Math.floor(s%86400/3600)+' h';
}
async function withBusy(btn,fn){
  const was=btn.disabled;
  btn.disabled=true;btn.setAttribute('aria-busy','true');
  try{await fn()}finally{btn.disabled=was;btn.removeAttribute('aria-busy')}
}
function busyHandler(btn,fn){return run(()=>withBusy(btn,fn))}
// Figures count up from their previous value (or 0) the first time they are shown or when they change.
const shownStats=new Map();
function countUp(node,key,value){
  const text=String(value),m=/^(\d+(?:\.\d+)?)(.*)$/s.exec(text),prev=shownStats.get(key);
  shownStats.set(key,text);
  node.textContent=text;
  if(!m||prev===text||!motionOK())return;
  const to=parseFloat(m[1]),dec=(m[1].split('.')[1]||'').length,pm=prev&&/^(\d+(?:\.\d+)?)/.exec(prev);
  const from=pm&&prev.slice(pm[1].length)===m[2]?parseFloat(pm[1]):0;
  if(from===to)return;
  const t0=performance.now(),D=700;let done=false;
  const finish=()=>{done=true;node.textContent=text};
  const step=now=>{
    if(done)return;
    const p=Math.max(0,Math.min(1,(now-t0)/D)),e=1-Math.pow(1-p,3);
    if(p>=1)return finish();
    node.textContent=(from+(to-from)*e).toFixed(dec)+m[2];
    requestAnimationFrame(step);
  };
  node.textContent=from.toFixed(dec)+m[2];
  requestAnimationFrame(step);
  setTimeout(finish,D+150); // the final value never depends on frames being rendered (background tabs, headless)
}
function stat(label,value,cls,opts={}){
  const box=el('div',undefined,'stat'+(cls?' '+cls:''));
  const strong=el('strong');
  if(opts.count===false)strong.textContent=String(value);else countUp(strong,(opts.scope||'')+label,value);
  box.append(strong,el('small',label,'muted'));
  if(opts.sub)box.append(el('span',opts.sub,'stat-sub'));
  return box;
}

/* ---- Projects list ---- */
let showArchived=false;
function renderProjects(animate){
  const list=$('project-list');
  list.replaceChildren();
  const archivedCount=projects.filter(p=>p.archived).length;
  const toggle=$('toggle-archived');
  toggle.hidden=!archivedCount;
  toggle.textContent=(showArchived?'Hide archived (':'Show archived (')+archivedCount+')';
  toggle.setAttribute('aria-pressed',String(showArchived));
  const shown=projects.filter(p=>showArchived||!p.archived);
  const cards=[];
  for(const p of shown){
    const card=el('button',undefined,'card'+(p.archived?' is-archived':''));card.type='button';
    const top=el('div',undefined,'card-top');
    const badges=el('span',undefined,'badges');
    if(p.archived)badges.append(pill('archived'));
    badges.append(el('span','Revision '+p.revision,'badge'));
    top.append(icon('project','card-ico'),badges);
    card.append(top,el('h2',p.name),el('p',p.description||'Ready for files, prompts, and your next idea.'));
    const last=p.last||{};
    if(last.summary){
      const who=[last.model,last.device].filter(Boolean).join(' · ');
      card.append(el('small','Latest: '+last.summary+(who?' ('+who+')':''),'latest'));
    }
    const foot=el('small',undefined,'card-foot');foot.append(timeEl(p.updated,'','Updated '));
    card.append(foot);
    card.onclick=run(()=>openProject(p.id));
    cards.push(card);
  }
  list.append(...cards);
  if(animate)reveal(cards);
  if(!shown.length){
    if(projects.length)list.append(emptyState('ill-projects','Everything is archived.','Use "Show archived" to see archived projects.'));
    else list.append(emptyState('ill-projects','Your next session starts here.','Create a project, connect a device, and keep your progress between assistants.'));
  }
}
$('toggle-archived').onclick=()=>{showArchived=!showArchived;renderProjects(true)};

/* ---- Search ---- */
$('search-button').onclick=busyHandler($('search-button'),async()=>{
  const q=$('search').value.trim();
  const results=$('search-results');
  results.replaceChildren();
  if(!q)return;
  results.append(...skelRows(2,'skel-row slim'));
  let rows;
  try{rows=await api('search_context',{query:q})}catch(e){results.replaceChildren();throw e}
  results.replaceChildren();
  const hits=[];
  for(const r of rows){
    const name=projects.find(p=>p.id===r.project)?.name||r.project;
    const b=el('button',undefined,'file hit');b.type='button';
    const line=el('span',undefined,'hit-title');line.append(el('strong',name),el('span',` · Revision ${r.revision} · ${(r.metadata.summary||'').slice(0,120)}`));
    b.append(line);
    if(r.snippet)b.append(el('small',r.snippet,'muted'));
    b.onclick=run(()=>openProject(r.project,r.revision));
    hits.push(b);
  }
  if(hits.length){results.append(el('p',`${hits.length} matching checkpoint(s)`,'results-note'),...hits);reveal(hits)}
  if(!rows.length)results.append(emptyState('ill-search','No matching checkpoints.','Try another word from a summary, prompt or file.',true));
});
$('search').onkeydown=e=>{if(e.key==='Enter')$('search-button').click()};

/* ---- Keyboard shortcuts: "/" focuses the visible search or filter field ---- */
document.addEventListener('keydown',e=>{
  if(e.key!=='/'||e.ctrlKey||e.metaKey||e.altKey)return;
  const t=e.target;
  if(t&&(t.isContentEditable||/^(INPUT|TEXTAREA|SELECT)$/.test(t.tagName)))return;
  if(document.querySelector('dialog[open]'))return;
  const field=currentView==='projects'?$('search'):currentView==='skills'?$('skill-filter'):null;
  if(field){e.preventDefault();field.focus();field.select()}
});

/* ---- Project detail: history ---- */
function historyRows(){
  return [...current.history].sort((a,b)=>b.revision-a.revision);
}
function previousKept(rows,h){
  const next=rows.find(x=>x.revision<h.revision&&!x.pruned);
  if(next)return next.revision;
  const shownAll=current.history.length>=current.history_total+current.pruned_total;
  return shownAll?0:h.revision-1;
}
function renderHistory(){
  const box=$('history');
  box.replaceChildren();
  const rows=historyRows();
  const note=$('history-note');
  note.textContent=`${current.history_total} revision(s) kept`+(current.pruned_total?`, ${current.pruned_total} pruned`:'')+(current.history.length<current.history_total+current.pruned_total?` · showing the newest ${current.history.length}`:'');
  for(const h of rows){
    const m=h.metadata||{};
    const n=el('div',undefined,'history-item'+(h.pruned?' pruned':'')+(h.revision===current.selected_revision?' selected':''));
    const head=el('div',undefined,'history-head');
    const b=el('button','Revision '+h.revision,'rev-link');b.type='button';
    if(h.pruned){
      b.disabled=true;
      b.title='Pruned: only the summary is kept';
    }else{
      b.onclick=run(()=>openProject(current.id,h.revision));
    }
    head.append(b);
    if(h.revision===current.revision)head.append(pill('latest','success'));
    if(h.revision===current.selected_revision&&h.revision!==current.revision)head.append(pill('viewing','warn'));
    if(h.pruned)head.append(pill('pruned'));
    if(m.restored_from)head.append(pill('restored from '+m.restored_from,'info'));
    if(!h.pruned){
      const c=el('button','Changes','sm ghost changes');c.type='button';
      c.title='What changed compared with the previous kept revision';
      c.onclick=busyHandler(c,()=>showDiff(previousKept(rows,h),h.revision));
      head.append(c);
    }
    n.append(head,el('p',m.summary||''));
    const meta=el('small');meta.append(timeEl(h.created,'both'));
    const bits=[m.model||(h.pruned?'':'Web'),m.device||(h.pruned?'':'Browser')];
    if(m.auth&&!h.pruned)bits.push('written by '+m.auth);
    const rest=bits.filter(Boolean).join(' · ');
    if(rest)meta.append(' · '+rest);
    n.append(meta);
    box.append(n);
  }
}

/* ---- Diff dialog ---- */
let diffState=null;
function diffRow(cls,o,n,text){const r=el('span',text||' ','dl '+cls);r.dataset.o=o;r.dataset.n=n;return r}
async function showDiff(a,b){
  const d=await api('diff_revisions',{project_id:current.id,a,b});
  diffState={a:d.a,b:d.b};
  $('diff-title').textContent=`Changes: revision ${d.a} → ${d.b}`;
  $('diff-summary').replaceChildren(pill(d.added.length+' added','success'),pill(d.removed.length+' removed','danger'),pill(d.changed.length+' changed','info'),pill(d.unchanged+' unchanged'));
  const box=$('diff-paths');
  box.replaceChildren();
  const groups=[['added','added',d.added],['removed','removed',d.removed],['changed','changed',d.changed]];
  for(const [kind,label,paths] of groups){
    for(const path of paths){
      const btn=el('button',undefined,'file diff-'+kind);btn.type='button';
      btn.append(el('span',label,'diff-kind'),el('span',path,'file-name'));
      btn.onclick=busyHandler(btn,async()=>{for(const x of box.children)x.classList.toggle('selected',x===btn);await loadFileDiff(path)});
      box.append(btn);
    }
  }
  if(!d.added.length&&!d.removed.length&&!d.changed.length)box.append(emptyState('ill-search','No file differences between these revisions.','',true));
  $('diff-file').hidden=true;
  $('diff-file').replaceChildren();
  if(!$('diff-dialog').open)openDialog($('diff-dialog'));
}
async function loadFileDiff(path){
  const d=await api('diff_revisions',{project_id:current.id,a:diffState.a,b:diffState.b,path});
  const pre=$('diff-file');
  pre.replaceChildren();
  pre.hidden=false;
  pre.classList.remove('plain');
  const f=d.file||{};
  if(f.binary){
    pre.classList.add('plain');
    pre.textContent=path+': binary or too large to show as text.';
    return;
  }
  if(!f.diff){
    pre.classList.add('plain');
    pre.textContent=path+': no textual difference.';
    return;
  }
  const lines=f.diff.split('\n'),rows=[];
  let o=0,n=0,adds=0,dels=0;
  for(let i=0;i<lines.length;i++){
    const line=lines[i];
    if(line===''&&i===lines.length-1)break;
    if(line.startsWith('+++')||line.startsWith('---'))rows.push(diffRow('dl-head','','',line));
    else if(line.startsWith('@@')){const m=/^@@ -(\d+)(?:,\d+)? \+(\d+)/.exec(line);if(m){o=+m[1];n=+m[2]}rows.push(diffRow('dl-hunk','…','…',line))}
    else if(line.startsWith('+')){rows.push(diffRow('dl-add','',n++,line));adds++}
    else if(line.startsWith('-')){rows.push(diffRow('dl-del',o++,'',line));dels++}
    else if(line.startsWith('\\'))rows.push(diffRow('dl-meta','','',line));
    else rows.push(diffRow('dl-ctx',o++,n++,line));
  }
  const head=el('span',undefined,'diff-head');
  head.append(icon('file','file-ico'),el('span',path,'diff-path'),el('span','+'+adds,'diff-adds'),el('span','−'+dels,'diff-dels'));
  pre.append(head,...rows);
  if(f.truncated)pre.append(diffRow('dl-hunk','','','… diff truncated'));
  pre.scrollTop=0;
  anim(pre,[{opacity:0},{opacity:1}],{duration:180});
}
$('close-diff').onclick=()=>shut($('diff-dialog'));

/* ---- Project detail: actions ---- */
function renderProjectActions(){
  const historical=current.selected_revision!==current.revision;
  $('restore-revision').hidden=!historical;
  $('compare-latest').hidden=!historical;
  $('archive-project').textContent=current.archived?'Unarchive':'Archive';
  $('archived-badge').hidden=!current.archived;
  const banner=$('historical-banner');
  banner.hidden=!historical;
  if(historical)banner.textContent=`You are viewing revision ${current.selected_revision}; the latest is ${current.revision}. Files and the resume prompt are from this revision, and saving or uploading is turned off until you return to the latest.`;
}
$('restore-revision').onclick=busyHandler($('restore-revision'),async()=>{
  const from=current.selected_revision;
  if(from===current.revision)return;
  if(!confirm(`Restore the files of revision ${from} as a NEW checkpoint on top of revision ${current.revision}? Nothing is deleted; the revisions in between stay in the history.`))return;
  const r=await api('restore_revision',{project_id:current.id,revision:from,base_revision:current.revision});
  await openProject(current.id);
  notice(r.unchanged?`Revision ${from} already matches the latest files; nothing to restore.`:`Restored revision ${from} as new revision ${r.revision}.`);
});
$('compare-latest').onclick=busyHandler($('compare-latest'),()=>showDiff(current.selected_revision,current.revision));
$('archive-project').onclick=busyHandler($('archive-project'),async()=>{
  const archive=!current.archived;
  if(archive&&!confirm(`Archive "${current.name}"? It is hidden from the default list but everything is kept and it still syncs.`))return;
  await api('project_archive',{project_id:current.id,archived:archive});
  await openProject(current.id);
  notice(archive?'Project archived.':'Project unarchived.');
});
$('delete-project').onclick=busyHandler($('delete-project'),async()=>{
  const id=current.id;
  if(!confirm(`Permanently delete "${current.name}" with its whole history? This cannot be undone.`))return;
  const typed=prompt(`Type the project id to confirm deletion:\n${id}`);
  if(typed===null)return;
  if(typed.trim()!==id)throw Error('The typed id did not match; nothing was deleted.');
  await api('project_delete',{project_id:id,confirm:id});
  current=null;
  view('projects');
  await refresh();
  notice('Project deleted.');
});

/* ---- Project detail: storage and history ---- */
let prunePreview=null;
async function renderStats(){
  const s=await api('project_stats',{project_id:current.id});
  const k='p:'+current.id+':';
  $('stats').replaceChildren(
    stat('files (latest)',s.files,'',{scope:k}),
    stat('size (latest)',fmtBytes(s.bytes_current),'',{scope:k}),
    stat('size incl. history',fmtBytes(s.bytes_history),'',{scope:k}),
    stat('revisions kept',s.revisions,'',{scope:k}),
    stat('revisions pruned',s.pruned,'',{scope:k}),
    stat('oldest kept',s.oldest?date(s.oldest):'—','text',{count:false})
  );
}
function resetPrune(){
  prunePreview=null;
  $('prune-run').hidden=true;
  $('prune-result').textContent='';
}
$('keep-last').oninput=resetPrune;
function keepLastValue(){
  const n=parseInt($('keep-last').value,10);
  if(!(n>=1))throw Error('Keep at least 1 revision.');
  return n;
}
$('prune-preview').onclick=busyHandler($('prune-preview'),async()=>{
  const keep=keepLastValue();
  const r=await api('checkpoints_prune',{project_id:current.id,keep_last:keep,keep_days:0,dry_run:true});
  prunePreview={keep,revisions:r.revisions};
  $('prune-result').textContent=r.revisions
    ?`Would prune ${r.revisions} revision(s) (${r.first} to ${r.last}) and free about ${fmtBytes(r.bytes)}.`
    :'Nothing to prune with that setting.';
  $('prune-run').hidden=!r.revisions;
  anim($('prune-result'),[{opacity:0,transform:'translateY(-4px)'},{opacity:1,transform:'none'}]);
});
$('prune-run').onclick=busyHandler($('prune-run'),async()=>{
  if(!prunePreview||!prunePreview.revisions)return;
  const keep=keepLastValue();
  if(keep!==prunePreview.keep){resetPrune();throw Error('Preview again after changing the number.')}
  if(!confirm(`Prune ${prunePreview.revisions} old revision(s)? Pruned revisions keep only a one-line summary and can no longer be opened, compared or restored. The newest ${keep} revisions are kept.`))return;
  const r=await api('checkpoints_prune',{project_id:current.id,keep_last:keep,keep_days:0,dry_run:false});
  await openProject(current.id);
  notice(`Pruned ${r.revisions} revision(s), freed about ${fmtBytes(r.bytes)}.`);
});

/* ---- Project detail: handoffs ---- */
function handoffRow(h,showProject){
  const row=el('div',undefined,'token-row');
  const info=el('span',undefined,'row-info');
  const title=(showProject?h.project_name+' · ':'')+`revision ${h.revision} → ${h.to_label}`;
  const head=el('span',undefined,'row-title');head.append(el('strong',title),' ',pill(h.status));
  info.append(head);
  const meta=el('small',undefined,'muted');
  meta.append(`from ${h.from_label} · `,timeEl(h.created));
  const bits=[];
  if(h.agent)bits.push('agent '+h.agent);
  if(h.claimed_label)bits.push('picked up by '+h.claimed_label);
  if(bits.length)meta.append(' · '+bits.join(' · '));
  info.append(meta);
  for(const report of h.reports||[]){
    info.append(el('small',[report.label,report.state,report.detail].filter(Boolean).join(' · '),'muted'));
  }
  if(h.note)info.append(el('small',h.note,'note'));
  row.append(icon('handoff','row-ico'),info);
  if(h.status==='pending'){
    const c=el('button','Cancel','sm');c.type='button';
    c.onclick=busyHandler(c,async()=>{
      if(!confirm('Cancel this pending handoff?'))return;
      await api('handoff_cancel',{handoff_id:h.id});
      if(!$('status-view').hidden)await statusPage();
      else await refreshHandoffs();
    });
    const a=el('span',undefined,'row-actions');a.append(c);
    row.append(a);
  }
  return row;
}
async function refreshHandoffs(){
  const rows=await api('handoffs_list',{project_id:current.id,limit:10});
  const box=$('handoff-list');
  box.replaceChildren();
  for(const h of rows)box.append(handoffRow(h,false));
  if(!rows.length)box.append(emptyState('ill-inbox','No handoffs for this project yet.','Send one to continue on another computer.',true));
  const pending=rows.filter(h=>h.status==='pending').length;
  setCount('count-handoff',pending,pending>0);
}
async function renderHandoffForm(){
  const sel=$('handoff-device');
  const keep=sel.value;
  const [computers,access]=await Promise.all([api('computers_list'),api('access_list',{project_id:current.id})]);
  const box=$('project-access');
  box.replaceChildren();
  function toggle(label,checked,save){
    const input=document.createElement('input');input.type='checkbox';input.checked=checked;
    input.onchange=run(async()=>{input.disabled=true;try{await save(input.checked)}catch(e){input.checked=!input.checked;throw e}finally{input.disabled=false}});
    const row=el('label');row.append(input,' '+label);box.append(row);
  }
  const project=current.id;
  toggle('Protect this project',access.protected.includes(project),protectedValue=>api('project_protect',{project_id:project,protected:protectedValue}));
  for(const pc of computers)for(const c of pc.clients){
    toggle('Grant access to '+c.label,access.grants.some(g=>g.device===c.id),granted=>api('access_grant',{project_id:project,device_id:c.id,granted}));
  }
  sel.replaceChildren(new Option('Any device',''));
  // A computer reaches every client enrolled under its signature; a single client can still be picked beneath it.
  for(const pc of computers){
    if(!pc.id){for(const c of pc.clients)sel.append(new Option(c.label+' (not bound to a computer yet)',c.id));continue}
    const group=document.createElement('optgroup');group.label=pc.name;
    group.append(new Option(`${pc.name} — whole computer (${pc.clients.length} client${pc.clients.length===1?'':'s'})`,pc.id));
    for(const c of pc.clients)group.append(new Option('only '+c.label+(c.agents.length?' ('+c.agents.map(a=>c.launch?.[a]?a+' ('+c.launch[a]+')':a).join(', ')+')':''),c.id));
    sel.append(group);
  }
  if([...sel.options].some(o=>o.value===keep))sel.value=keep;
  await refreshHandoffs();
}
$('handoff-send').onclick=busyHandler($('handoff-send'),async()=>{
  if(!current.revision)throw Error('Nothing to hand off yet: save a checkpoint first.');
  const sent=await api('handoff_send',{project_id:current.id,to:$('handoff-device').value,note:$('handoff-note').value,agent:$('handoff-agent').value.trim()});
  $('handoff-note').value='';
  await refreshHandoffs();
  notice(sent.warning||'Handoff sent. On the receiving computer run: python modelswitch.py pickup');
});

async function renderDetailExtras(){
  renderHistory();
  renderProjectActions();
  resetPrune();
  await Promise.all([renderStats(),renderHandoffForm()]);
}

/* ---- Status tab ---- */
async function statusPage(){
  view('status');
  if(!$('status-grid').children.length){
    $('status-grid').replaceChildren(...skelStats(12));
    $('status-handoffs').replaceChildren(...skelRows(2));$('task-list').replaceChildren(...skelRows(3));
  }
  const [s,tasks,devices,handoffs]=await Promise.all([
    api('hub_status'),
    api('tasks_list',{limit:100}),
    api('devices_list'),
    api('handoffs_list',{limit:30}),
    projects.length?null:api('list_projects').then(p=>{projects=p})
  ]);
  $('status-grid').replaceChildren(
    stat('version',s.version,'',{count:false}),
    stat('uptime',dur(s.uptime),'',{count:false}),
    stat('database size',fmtBytes(s.db_bytes)),
    stat('free disk',fmtBytes(s.free_bytes)),
    stat('projects',s.projects,'',{sub:s.archived?`${s.archived} archived`:''}),
    stat('checkpoints kept / pruned',`${s.checkpoints} / ${s.pruned}`),
    stat('stored files',s.blobs),
    stat('devices seen in 24 h',`${s.devices_seen_24h} of ${s.devices}`),
    stat('pending tasks',s.tasks_pending,s.tasks_pending?'warn':''),
    stat('failed tasks (7 d)',s.tasks_failed_7d,s.tasks_failed_7d?'bad':''),
    stat('pending handoffs',s.handoffs_pending,s.handoffs_pending?'info':''),
    stat('skills',s.skills)
  );
  const bk=s.backup;
  if(bk)$('status-grid').append(stat('last backup',bk.last_ok?ago(bk.last_ok):'never',bk.last_error?'bad':bk.last_ok?'':'warn',{count:false,sub:bk.enabled?`${bk.count} kept · ${fmtBytes(bk.bytes)} · every ${bk.hours} h`:`${bk.count} kept · schedule off`}));
  const warn=$('status-warnings');
  warn.replaceChildren();
  for(const w of s.warnings||[]){const b=el('div',undefined,'warn banner banner-warn');b.append(icon('alert'),el('span',w));warn.append(b)}
  if(bk){
    // Backups: a verified copy of the database, made on a schedule; this makes one now.
    const now=el('button','Back up now','sm');now.type='button';now.title='Copy the database now and check that the copy can be restored';
    now.onclick=run(async()=>{await api('backup_now');await statusPage()});
    const line=el('div',undefined,'backup-line');line.append(now,el('small',bk.last_error?'Last attempt failed: '+bk.last_error:'Backups stay on the server and are never downloadable here.','muted'));warn.append(line);
  }
  warn.hidden=!(bk||(s.warnings&&s.warnings.length));
  renderTasks(tasks,devices);
  const hb=$('status-handoffs');
  hb.replaceChildren();
  for(const h of handoffs)hb.append(handoffRow(h,true));
  if(!handoffs.length)hb.append(emptyState('ill-inbox','No handoffs yet.','',true));
}
function renderTasks(tasks,devices){
  const labels=Object.fromEntries(devices.map(d=>[d.id,d.label]));
  const names=Object.fromEntries(projects.map(p=>[p.id,p.name]));
  const box=$('task-list');
  box.replaceChildren();
  if(!tasks.length){box.append(emptyState('ill-inbox','No device tasks yet.','Sync and other requests sent to your computers appear here.',true));return}
  const wrap=el('div',undefined,'table-wrap');
  const table=el('table',undefined,'tasks');
  const thead=el('thead'),head=el('tr');
  for(const h of ['Project','Device','Task','Status','When','Result'])head.append(el('th',h));
  thead.append(head);
  const body=el('tbody');
  for(const t of tasks){
    const tr=el('tr',undefined,t.status==='failed'?'bad':'');
    const at=t.finished||t.claimed||t.created;
    const result=typeof t.result==='string'?t.result:(t.result==null?'':JSON.stringify(t.result));
    const cell=el('td');
    if(result){
      const d=el('details');
      const tail=result.length>300?'…'+result.slice(-300):result;
      d.append(el('summary',tail.split('\n').filter(Boolean).pop()?.slice(0,60)||'result'),el('pre',tail));
      cell.append(d);
    }
    const st=el('td');st.append(pill(t.status));
    const when=el('td');when.append(timeEl(at));
    tr.append(el('td',names[t.project]||t.project),el('td',labels[t.target]||t.target),el('td',`${t.kind}${t.name?' · '+t.name:''}`),st,when,cell);
    body.append(tr);
  }
  table.append(thead,body);
  wrap.append(table);
  box.append(wrap);
}
let gcPreview=null;
$('gc-preview').onclick=busyHandler($('gc-preview'),async()=>{
  const r=await api('gc_blobs',{dry_run:true,min_age_days:7});
  gcPreview=r;
  $('gc-result').textContent=r.orphans?`${r.orphans} unreferenced file(s) older than 7 days could be removed, freeing ${fmtBytes(r.bytes)}.`:'Nothing to clean up.';
  $('gc-run').hidden=!r.orphans;
  anim($('gc-result'),[{opacity:0,transform:'translateY(-4px)'},{opacity:1,transform:'none'}]);
});
$('gc-run').onclick=busyHandler($('gc-run'),async()=>{
  if(!gcPreview||!gcPreview.orphans)return;
  if(!confirm(`Permanently delete ${gcPreview.orphans} unreferenced stored file(s) (${fmtBytes(gcPreview.bytes)})? No checkpoint uses them.`))return;
  const r=await api('gc_blobs',{dry_run:false,min_age_days:7});
  gcPreview=null;
  $('gc-run').hidden=true;
  $('gc-result').textContent=`Removed ${r.orphans} file(s), freed ${fmtBytes(r.bytes)}.`;
  await statusPage();
});
$('status-tab').onclick=run(statusPage);
$('status-refresh').onclick=busyHandler($('status-refresh'),statusPage);

/* ---- Theme: follows the system unless the viewer picks one (kept in this browser only) ---- */
{
  const modes=['auto','dark','light'],names={auto:'Auto',dark:'Dark',light:'Light'};
  let mode='auto';
  try{mode=localStorage.getItem('aihub-theme')||'auto'}catch(e){}
  if(!modes.includes(mode))mode='auto';
  const apply=()=>{
    if(mode==='auto')delete document.documentElement.dataset.theme;else document.documentElement.dataset.theme=mode;
    $('theme-toggle').textContent='Theme · '+names[mode];
    $('theme-toggle').setAttribute('aria-label','Colour theme: '+(mode==='auto'?'follow system':names[mode])+'. Activate to change.');
  };
  $('theme-toggle').onclick=()=>{mode=modes[(modes.indexOf(mode)+1)%modes.length];try{localStorage.setItem('aihub-theme',mode)}catch(e){}apply()};
  apply();
}

moveNavIndicator();
run(refresh)();
