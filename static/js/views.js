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
/* 1.307.0: Settings, Approvals is the page that Review in the menu opens: it says so, and the menu shows where you are. Called when the view or the Settings tab changes. */
function viewReview(){
  const b=$('review-tab'),on=!!b&&currentView==='settings'&&typeof settingsTabs==='object'&&!!settingsTabs&&settingsTabs.current==='approvals';
  if(currentView==='settings'){
    $('title').textContent=on?'Review':HEAD.settings[1];
    $('settings-tab')?.classList.toggle('active',!on);
    for(const id of ['settings-toggle','settings-tab']){const s=$(id);if(s)if(on)s.removeAttribute('aria-current');else s.setAttribute('aria-current','page')}   // 1.312.6: the button of the menu too
  }
  if(b){b.classList.toggle('active',on);if(on)b.setAttribute('aria-current','page');else b.removeAttribute('aria-current')}
  moveNavIndicator();if(typeof polishTitle==='function')polishTitle();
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
  if(typeof pluginTabsView==='function')pluginTabsView(name);   // 1.310.0: a plugin's screen closes when you leave its project (static/js/plugin-tabs.js)
  const h=HEAD[name];
  if(h){$('eyebrow').textContent=h[0];$('title').textContent=h[1];$('subtitle').textContent=h[2]}
  viewReview();
  if(prev!==name&&typeof glossHide==='function')glossHide();   // 1.307.0: a word's tip does not stay over the next page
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
/* ---- One button for what is needed now and then (hub 1.286.0): the project header's and the board's More ----
   It holds ordinary buttons and fields, so Tab goes through them; the arrows do too, and Escape or a press beside it closes it. */
function moreMenu(id,label,name){
  const wrap=el('div',undefined,'hc-new more-menu'),b=el('button',label),menu=el('div',undefined,'hc-menu');
  b.id=id;b.type='button';b.setAttribute('aria-expanded','false');b.setAttribute('aria-controls',id+'-menu');if(name)b.setAttribute('aria-label',name);
  menu.id=id+'-menu';menu.hidden=true;menu.setAttribute('role','group');menu.setAttribute('aria-label',name||label);
  const items=()=>[...menu.querySelectorAll('button,a,select')].filter(x=>!x.hidden);
  const away=e=>{if(!wrap.contains(e.target))close(false)};   // listens only while open: a list may draw many of these again and again
  const close=focus=>{if(!menu.hidden&&document.removeEventListener)document.removeEventListener('click',away);menu.hidden=true;b.setAttribute('aria-expanded','false');if(focus)b.focus()};
  b.onclick=()=>{
    if(!menu.hidden)return close(false);
    document.addEventListener('click',away);menu.classList.remove('from-left');menu.hidden=false;b.setAttribute('aria-expanded','true');
    const main=$('main');if(main&&menu.getBoundingClientRect&&menu.getBoundingClientRect().left<main.getBoundingClientRect().left)menu.classList.add('from-left');
    items()[0]?.focus();
  };
  menu.addEventListener('click',e=>{if(e.target.closest('button,a'))close(true)},true);   // closed before the item acts, so its pop-up gives the focus back to More
  menu.addEventListener('keydown',e=>{
    const all=items(),i=all.indexOf(document.activeElement);
    if(e.key==='Escape'){e.preventDefault();e.stopPropagation();close(true)}
    else if(e.target.tagName==='SELECT')return;
    else if(e.key==='ArrowDown'){e.preventDefault();all[(i+1)%all.length]?.focus()}
    else if(e.key==='ArrowUp'){e.preventDefault();all[(i-1+all.length)%all.length]?.focus()}
  });
  wrap.append(b,menu);return {wrap,menu,button:b,close};
}
/* ---- Status pills ---- */
const PILL={pending:'warn',running:'info',claimed:'info',ready:'info',done:'success',added:'success',updated:'success',failed:'danger',error:'danger',superseded:'neutral',cancelled:'neutral',canceled:'neutral',skipped:'neutral',pruned:'neutral',archived:'neutral',unchanged:'neutral'};
/* The same for one row of a list (hub 1.291.0). Without this script (an older page) its buttons stay in the row. */
function rowMore(acts,id,name,...buttons){
  const more=moreMenu(id,'More','More for '+name);more.button.className='sm';
  for(const b of buttons){b.classList.remove('sm','danger-ghost');if(b.dataset.danger)b.classList.add('danger');more.menu.append(b)}
  acts.append(more.wrap);return more;
}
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
/* hub 1.307.0: the hub's own saves (start page, merged notes, a README refresh) are passed over, and the last prompt and next steps anyone named stay until there are newer ones:
   current.work (hubstore/real_work.py) is there where the selected revision does not say it all itself. Each part then names the revision it is from. */
function resumeParts(){
  const c=current.checkpoint||{},w=current.work;if(!w)return {done:c.summary,prompt:c.prompt,next:c.next_steps,from:()=>''};
  return {done:w.done&&w.done.text,prompt:w.prompt&&w.prompt.text,next:w.next&&w.next.text,from:k=>w[k]?` (from revision ${w[k].revision})`:''};
}
function resumeText(){const c=resumeParts();return `Continue project "${current.name}" (${current.id}), revision ${current.selected_revision}.\nFirst pull the latest project files with the AI Workspace client.\nRead the shared checkpoint and inspect the files before changing them.\n\nLast prompt${c.from('prompt')}:\n${c.prompt||'No prompt saved yet.'}\n\nCompleted${c.from('done')}:\n${c.done||'No checkpoint yet.'}\n\nNext steps${c.from('next')}:\n${c.next||'Review the project and ask what to do next.'}\n\nSave an updated checkpoint when finished.`}

// The main menu, kept in this browser only: a few pages, and the rest under More. Routes and authorization remain with the existing views.
function setupHubNavigation(){
  const nav=document.querySelector('.nav-list');
  if(!nav||$('nav-customize'))return;
  const presets={
    simple:['home','projects','board','review','talk'],
    developer:['home','projects','board','review','talk','skills','memories','connections','status','work-log'],
    administrator:['home','status','connections','board','review','talk','projects','skills','memories']
  };
  const entry=(id,label)=>{const b=el('button',undefined,'nav nav-extra');b.type='button';b.id=id;b.append(el('span',label));return b};
  // Review (the decisions that wait for you: Settings, Approvals) and the Work Log are entries like the others: 1.307.0
  for(const [id,label,open] of [['review-tab','Review',typeof approvalsOpen==='function'&&(()=>approvalsOpen())],['work-log-tab','Work Log',typeof workLogOpen==='function'&&(()=>workLogOpen())]])
    if(open&&!$(id)){const b=entry(id,label);b.onclick=open;nav.insertBefore(b,$('settings-tab'))}
  const tabs=presets.developer.filter(k=>$(k+'-tab'));
  // hub 1.286.0: one menu, the short one, and the rest under More. What somebody had picked themselves before (v1) is kept; the old full menu is not.
  const key='aihub.navigation.v2';
  let saved={};
  try{
    const now=localStorage.getItem(key),was=now?null:JSON.parse(localStorage.getItem('aihub.navigation.v1')||'null');
    saved=now?JSON.parse(now)||{}:was&&was.mode!=='developer'&&Array.isArray(was.picks)?was:{};
  }catch{}
  let mode=Object.hasOwn(presets,saved.mode)?saved.mode:'simple';
  // a choice kept before 1.307.0 could not name Review, which always showed
  let picks=Array.isArray(saved.picks)?tabs.filter(k=>saved.picks.includes(k)||k==='review'&&!saved.whole):presets[mode];
  const button=(label,cls='ghost sm')=>{
    const b=el('button',label,cls);b.type='button';return b;
  };
  const more=entry('more-tab','More'),edit=entry('nav-customize','Edit this menu');
  nav.insertBefore(more,$('settings-tab'));
  nav.insertBefore(edit,$('settings-tab'));
  let expanded=false;
  function apply(){
    const order=[...new Set([...presets[mode],...tabs])];
    for(const k of order){
      const tab=$(k+'-tab');if(!tab)continue;
      const secondary=k!=='home'&&!picks.includes(k);
      tab.classList.toggle('nav-secondary',secondary&&!expanded);
      nav.insertBefore(tab,secondary?edit:more);   // the rest comes after More, which opens and closes it
    }
    edit.hidden=!expanded;
    more.children[0].textContent=expanded?'Less':'More';
    more.setAttribute('aria-expanded',String(expanded));
    moveNavIndicator();
  }
  more.onclick=()=>{expanded=!expanded;apply()};
  edit.onclick=()=>{
    const dialog=el('dialog',undefined,'nav-preferences');
    dialog.setAttribute('aria-labelledby','nav-preferences-title');
    const title=el('h2','Edit this menu');title.id='nav-preferences-title';
    const select=el('select');select.setAttribute('aria-label','Navigation preset');
    for(const [value,label] of Object.entries({simple:'Short',developer:'Every page',administrator:'Administrator'})){
      const option=el('option',label);option.value=value;select.append(option);
    }
    select.value=mode;
    const list=el('fieldset'),legend=el('legend','Keep visible');list.append(legend);
    const boxes=new Map();
    for(const k of tabs){
      const label=el('label'),box=el('input');box.type='checkbox';
      box.checked=k==='home'||picks.includes(k);box.disabled=k==='home';
      label.append(box,k==='review'?'Review':k==='work-log'?'Work Log':HEAD[k][1]);list.append(label);boxes.set(k,box);
    }
    select.onchange=()=>{for(const [k,box] of boxes)box.checked=presets[select.value].includes(k)};
    const actions=el('div',undefined,'actions'),cancel=button('Cancel'),save=button('Apply','primary sm');
    cancel.onclick=()=>shut(dialog);
    save.onclick=()=>{
      mode=select.value;picks=tabs.filter(k=>boxes.get(k).checked);
      try{localStorage.setItem(key,JSON.stringify({mode,picks,whole:true}))}catch{notice('Navigation changed for this session only.')}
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
