/* Views and shared display pieces: view switching, relative times, status pills, stagger and reveal-on-scroll. */
/* ---- Views ---- */
const HEAD={  // [eyebrow, title, subtitle]: a plain view name only; empty parts are hidden
  home:['','Home',''],
  projects:['','Projects',''],
  connections:['','Connect devices',''],
  talk:['','Talk',''],   // static/js/talk.js (hub 1.241.0)
  board:['','Board',''],   // static/js/board.js (hub 1.62.0: its own view)
  skills:['','Skills',''],
  memories:['','Memories',''],
  status:['','Status',''],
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
  if((prev!==name||name==='detail')&&typeof noticeSettled==='function')noticeSettled();   // 1.258.1: 'detail' is another project (openProject)
  for(const v of ['home','projects','detail','connections','board','talk','skills','memories','status','settings']){const n=$(v+'-view');if(n)n.hidden=v!==name}
  $('home-tab')?.classList.toggle('active',name==='home');
  if(name==='home'&&typeof homeRefresh==='function')homeRefresh();
  $('projects-tab').classList.toggle('active',name==='projects'||name==='detail');
  $('talk-tab')?.classList.toggle('active',name==='talk');
  for(const v of ['connections','board','skills','memories','status'])$(v+'-tab').classList.toggle('active',name===v);
  for(const id of ['home-tab','projects-tab','connections-tab','board-tab','talk-tab','skills-tab','memories-tab','status-tab']){const b=$(id);if(!b)continue;if(b.classList.contains('active'))b.setAttribute('aria-current','page');else b.removeAttribute('aria-current')}
  for(const id of ['settings-toggle','settings-tab']){const b=$(id);if(!b)continue;b.classList.toggle('active',name==='settings'&&id==='settings-tab');if(name==='settings')b.setAttribute('aria-current','page');else b.removeAttribute('aria-current')}   // the Settings page: the sidebar's menu, or the phone's nav
  if($('home-task'))$('home-task').hidden=name!=='home'||!$('home-task').onclick||!portalMay('board_task_add');
  $('new-project').hidden=['connections','board','talk','skills','memories','status','settings'].includes(name);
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
/* ---- Time (hub 1.217.0: static/js/display.js formats every date and time, with the person's choices from Settings, General) ---- */
function date(t){return fmtDateTime(t)}   // to the minute; the exact time, to the second and with the zone, is on hover (timeEl, fmtExact)
function shortDate(t){return fmtDateTime(t)}
function ago(t){return t?fmtWhen(t):'—'}   // what a list shows: "5 min ago", or the exact time when the person chose that
// <time> that keeps its relative text fresh (display.js repaints them); mode 'both' also shows the absolute date.
function timeEl(t,mode,prefix=''){return timeTag(t,{mode,prefix})}
function paintTime(n){displayPaint(n)}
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

// Browser-local layout only. Routes and authorization remain with the existing views.
function setupHubNavigation(){
  const nav=document.querySelector('.nav-list');
  if(!nav||$('nav-customize'))return;
  const presets={
    simple:['home','projects','board'],
    developer:['home','projects','board','talk','skills','memories','connections','status'],
    administrator:['home','status','connections','board','talk','projects','skills','memories']
  };
  const tabs=presets.developer.filter(k=>$(k+'-tab'));
  const key='aihub.navigation.v1';
  let saved={};
  try{saved=JSON.parse(localStorage.getItem(key)||'{}')||{}}catch{}
  let mode=Object.hasOwn(presets,saved.mode)?saved.mode:'developer';
  let picks=Array.isArray(saved.picks)?tabs.filter(k=>saved.picks.includes(k)):presets[mode];
  const button=(label,cls='ghost sm')=>{
    const b=el('button',label,cls);b.type='button';return b;
  };
  const more=button('More','ghost sm nav-extra'),edit=button('Navigation','ghost sm nav-extra');
  edit.id='nav-customize';edit.setAttribute('aria-label','Customize navigation');
  nav.append(more,edit);
  let expanded=false;
  function apply(){
    const order=[...new Set([...presets[mode],...tabs])];
    let count=0;
    for(const k of order){
      const tab=$(k+'-tab');if(!tab)continue;
      const secondary=k!=='home'&&!picks.includes(k);
      if(secondary)count++;
      tab.classList.toggle('nav-secondary',secondary&&!expanded);
      nav.insertBefore(tab,$('settings-tab')||more);
    }
    more.hidden=!count;
    more.textContent=expanded?'Show fewer':'More ('+count+')';
    more.setAttribute('aria-expanded',String(expanded));
    moveNavIndicator();
  }
  more.onclick=()=>{expanded=!expanded;apply()};
  edit.onclick=()=>{
    const dialog=el('dialog',undefined,'nav-preferences');
    dialog.setAttribute('aria-labelledby','nav-preferences-title');
    const title=el('h2','Customize navigation');title.id='nav-preferences-title';
    const select=el('select');select.setAttribute('aria-label','Navigation preset');
    for(const [value,label] of Object.entries({simple:'Simple',developer:'Developer',administrator:'Administrator'})){
      const option=el('option',label);option.value=value;select.append(option);
    }
    select.value=mode;
    const list=el('fieldset'),legend=el('legend','Keep visible');list.append(legend);
    const boxes=new Map();
    for(const k of tabs){
      const label=el('label'),box=el('input');box.type='checkbox';
      box.checked=k==='home'||picks.includes(k);box.disabled=k==='home';
      label.append(box,HEAD[k][1]);list.append(label);boxes.set(k,box);
    }
    select.onchange=()=>{for(const [k,box] of boxes)box.checked=presets[select.value].includes(k)};
    const actions=el('div',undefined,'actions'),cancel=button('Cancel'),save=button('Apply','primary sm');
    cancel.onclick=()=>shut(dialog);
    save.onclick=()=>{
      mode=select.value;picks=tabs.filter(k=>boxes.get(k).checked);
      try{localStorage.setItem(key,JSON.stringify({mode,picks}))}catch{notice('Navigation changed for this session only.')}
      expanded=false;apply();shut(dialog);
    };
    actions.append(cancel,save);
    dialog.append(title,el('p','Choose a starting layout, then adjust the links. Other pages stay under More. This only changes navigation in this browser.','muted'),select,list,actions);
    dialog.addEventListener('close',()=>{dialog.remove();edit.focus()},{once:true});
    document.body.append(dialog);openDialog(dialog);
  };
  apply();
}
if(document.readyState==='loading')window.addEventListener('DOMContentLoaded',setupHubNavigation,{once:true});
else setupHubNavigation();
