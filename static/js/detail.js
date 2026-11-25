/* Project detail: sub-navigation, opening a project, the overview. */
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
  $('revision-zip').href='api/project/'+encodeURIComponent(id)+'/'+current.selected_revision+'/zip';
  const names=Object.keys(current.manifest).sort();
  for(const name of names){
    const b=el('button',undefined,'file');b.type='button';
    const cut=name.lastIndexOf('/');
    const label=el('span',undefined,'file-name');
    if(cut>=0)label.append(el('span',name.slice(0,cut+1),'file-dir'));
    label.append(el('span',name.slice(cut+1),'file-base'));
    const size=el('span','','file-size');size.dataset.path=name;
    b.append(icon('file','file-ico'),label,size);b.dataset.path=name;
    b.onclick=run(()=>selectFile(name,b));
    $('files').append(b);
  }
  if(!names.length)$('files').append(emptyState('ill-projects','No files yet.','Upload here or sync from an enrolled device.',true));
  $('files-note').textContent=names.length?`${names.length} file(s) in revision ${current.selected_revision}`:'';
  resetFilePane(names.length>0);loadFileSizes();
  setCount('count-files',names.length);setCount('count-history',current.history_total);
  renderHistory();
  $('checkpoint-form').querySelector('button').disabled=current.selected_revision!==current.revision;$('upload').disabled=current.selected_revision!==current.revision;
}
