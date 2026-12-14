/* Views and shared display pieces: view switching, relative times, status pills, stagger and reveal-on-scroll. */
/* ---- Views ---- */
const HEAD={  // [eyebrow, title, subtitle]: a plain view name only; empty parts are hidden
  home:['','Home',''],
  projects:['','Projects',''],
  connections:['','Connect devices',''],
  board:['','Agent board',''],   // static/js/board.js (hub 1.62.0: its own view)
  skills:['','Skills',''],
  memories:['','Memories',''],
  status:['','Hub status',''],
  settings:['','Settings','']   // static/js/settings-page.js
};
let currentView='home';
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
  for(const v of ['home','projects','detail','connections','board','skills','memories','status','settings']){const n=$(v+'-view');if(n)n.hidden=v!==name}
  $('home-tab')?.classList.toggle('active',name==='home');
  if(name==='home'&&typeof homeRefresh==='function')homeRefresh();
  $('projects-tab').classList.toggle('active',name==='projects'||name==='detail');
  for(const v of ['connections','board','skills','memories','status'])$(v+'-tab').classList.toggle('active',name===v);
  for(const id of ['home-tab','projects-tab','connections-tab','board-tab','skills-tab','memories-tab','status-tab']){const b=$(id);if(!b)continue;if(b.classList.contains('active'))b.setAttribute('aria-current','page');else b.removeAttribute('aria-current')}
  for(const id of ['settings-toggle','settings-tab']){const b=$(id);if(!b)continue;b.classList.toggle('active',name==='settings'&&id==='settings-tab');if(name==='settings')b.setAttribute('aria-current','page');else b.removeAttribute('aria-current')}   // the Settings page: the sidebar's menu, or the phone's nav
  if($('home-task'))$('home-task').hidden=name!=='home'||!$('home-task').onclick||!portalMay('board_task_add');
  $('new-project').hidden=['connections','board','skills','memories','status','settings'].includes(name);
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
