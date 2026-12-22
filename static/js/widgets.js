/* Widgets (hub 1.92.0; hubstore/widgets.py, docs/widgets.md): a section of panels at the top of Projects and Status in the portal, and of a
   person's own page, that each person arranges for themselves, with widgets they build.

   - The section holds the page's built-in panels (Right now, Approvals and Agents now on Projects; Checks on Status; Your usage and Waiting
     for your yes on a person's own page) and the widgets placed there. Customize (under the section) reorders it, makes a widget small or
     wide, takes a built-in panel off or puts it back, adds a widget and resets the page. Every change is saved at once, for this person only.
   - Build a widget: live data (a read the hub already offers, with a few filters, shown as a number, list, bars, table, text or a chart), a
     list of links (https only) or a note. 1.97.0: a data widget keeps only the rows where a column has a value (Only rows where), and a chart
     counts the rows (or adds up their numbers) by day or by a column, as bars, a line over days or a donut.
   - 1.97.0: Right now's four tiles each come off on their own (Customize, the chips under Right now); AIHubWidgets.hidden(id) says which,
     and AIHubWidgets.watch(fn) tells a panel when the layout changed, so it draws again. The browser reads a widget's data with the viewer's own rights when it shows, so a widget never shows anyone
     more than they could read anyway; one they may not read says why instead.
   - On a hub for more than one person, the hub's owners also get For everyone: whether people build widgets, what people may build on on
     their own page, the layout people start with (for everyone or a group), locks (a locked widget stays on everyone's page) and sharing.
   - The panels that were already on these pages place themselves through window.AIHubWidgets.place(id, box) and skip their reads while a
     person has taken them off (AIHubWidgets.off(id)). A page without this script, or a hub that refuses the read, keeps them as they were.
   - Both looks and a person's own page load this script. Everything people wrote is set as text, never as HTML, and links open with
     rel=noopener. Every name it adds is under window.AIHubWidgets. */
(function(){
'use strict';
const ME=document.body.classList.contains('me-page');
const OP=ME?{get:'me_widgets_get',save:'me_widget_save',del:'me_widget_delete',set:'me_widget_layout_set',reset:'me_widget_layout_reset'}
  :{get:'widgets_get',save:'widget_save',del:'widget_delete',set:'widget_layout_set',reset:'widget_layout_reset'};
const ALL_BUILT_IN={projects:['right-now','approvals','agents-now'],status:['checks'],me:['me-usage','me-approvals']};
const BUILT_IN=ME?{me:ALL_BUILT_IN.me}:{projects:ALL_BUILT_IN.projects,status:ALL_BUILT_IN.status};
const BUILT_IN_NAMES={'right-now':'Right now',approvals:'Approvals','agents-now':'Agents now',checks:'Checks','me-usage':'Their usage','me-approvals':'Waiting for their yes'};
const STATIC_BOX=ME?{'me-usage':'me-usage-panel','me-approvals':'me-approvals-panel'}:{};   // panels written in the page itself
const NAMES={projects:'Home',status:'Status',me:'Your page'};
const REFRESH=[[0,'Never'],[30,'Every 30 seconds'],[60,'Every minute'],[300,'Every 5 minutes'],[900,'Every 15 minutes'],[3600,'Every hour']];
const DISPLAY_NAMES={number:'A number',list:'A list',bars:'Bars per day',table:'A table',text:'Text',chart:'A chart'};
const CHART_NAMES={bars:'Bars',line:'A line over days',donut:'A donut'};
const HOW_NAMES={has:'contains',is:'is',not:'is not',lacks:'does not contain'};
const DAYS_SHOWN=14,WIDE_READ=200;
const CACHE_FOR=25000,STALE_AFTER=60000,ONLINE_FOR=600;
const SVG='http://www.w3.org/2000/svg';
let state=null,loading=null,projectNames=null,hubPick={who:'',page:''},listN=0;
const watchers=[];
const areas={},cards=new Map(),cache=new Map();   // cards: page+' '+id, so one widget may sit on two pages

/* ---- small helpers of its own (the portal and a person's page have different globals) ---- */
function h(tag,text,cls){const n=document.createElement(tag);if(text!==undefined&&text!==null)n.textContent=String(text);if(cls)n.className=cls;return n}
function btn(text,cls,fn){const b=h('button',text,'sm'+(cls?' '+cls:''));b.type='button';if(fn)b.onclick=async e=>{e.preventDefault();b.disabled=true;try{await fn()}catch(x){say(x.message,true)}finally{b.disabled=false}};return b}
function say(text,bad){if(typeof notice==='function')notice(text,bad);else if(bad)console.warn('[widgets]',text)}
function call(op,args){return api(op,args||{})}
/* 1.214.0: 'Deleted "title".' with Undo for ten seconds (hubstore/undo.py). The portal shows it with its shared message helper
   (static/js/undo.js). A person's own page has no such helper, so the message is built here, in its message area. */
function deleted(title,got){
  const text='Deleted "'+title+'".',token=got&&typeof got.undo==='string'?got.undo:'';
  const back=async()=>{take(await call(OP.get))};
  if(!token){say(text);return}
  if(!ME&&typeof undoOffer==='function'){undoOffer(text,got,back);return}
  const host=$('me-notice')||$('notice');if(!host){say(text);return}
  const t=h('div',undefined,'toast has-action');t.setAttribute('role','status');
  const undo=h('button','Undo','toast-action');undo.type='button';
  let timer=0;const arm=()=>{clearTimeout(timer);timer=setTimeout(()=>t.remove(),10000)};
  undo.onclick=async()=>{
    clearTimeout(timer);t.remove();
    try{await call(ME?'me_undo_restore':'undo_restore',{id:token});await back();say('Brought back "'+title+'".')}catch(x){say(x.message,true)}
  };
  t.addEventListener('focusin',()=>clearTimeout(timer));t.addEventListener('focusout',arm);
  t.onmouseenter=()=>clearTimeout(timer);t.onmouseleave=arm;
  t.append(h('span',text,'toast-text'),undo);host.append(t);arm();
}
function ago(t){
  if(typeof fmtWhen==='function')return fmtWhen(t,{never:'never'});   // hub 1.217.0: static/js/display.js formats, with the person's choices
  if(!t)return 'never';const s=Math.max(0,Date.now()/1000-t);
  if(s<60)return 'just now';if(s<3600)return Math.round(s/60)+' min ago';if(s<86400)return Math.round(s/3600)+' h ago';return Math.round(s/86400)+' d ago';
}
function plural(n,one,many){return n+' '+(n===1?one:(many||one+'s'))}
function shown(page){return ME||document.body.dataset.view===page}
function field(label,input,note){const l=h('label',label,'widget-field');l.append(input);if(note)l.append(h('small',note,'muted'));return l}
function choose(options,value){const s=h('select');for(const [v,t] of options){const o=h('option',t);o.value=v;s.append(o)}s.value=value;return s}
function safeUrl(u){try{const p=new URL(u);return p.protocol==='https:'&&p.hostname?p.href:''}catch(e){return ''}}

/* ---- the section on each page ---- */
function anchorFor(page){
  if(page==='projects'){const r=$('home-overview')||$('search-results');return r?['after',r]:null}
  if(page==='status'){const g=$('status-grid');return g?['after',g]:null}
  if(page==='me'){const a=$('me-allow-panel')||$('me-notice');return a?['after',a]:null}
  return null;
}
function area(page){
  if(areas[page])return areas[page];
  const at=anchorFor(page);if(!at)return null;
  const box=h('section',undefined,'widgets-area');box.id='widgets-'+page;box.dataset.page=page;box.setAttribute('aria-label',NAMES[page]+' widgets');
  const grid=h('div',undefined,'widgets-grid');
  const bar=h('div',undefined,'widgets-bar');bar.hidden=true;
  const custom=h('button','Customize','chip widgets-customize');custom.type='button';custom.setAttribute('aria-haspopup','dialog');
  custom.title='Arrange '+NAMES[page]+': reorder, resize, take a panel off or add a widget. Only you see your layout.';
  custom.onclick=()=>openCustomize(page);
  bar.append(custom);box.append(grid,bar);
  at[1][at[0]](box);
  return areas[page]={box,grid,bar,slots:new Map()};
}
function slot(page,id){
  const a=area(page);if(!a)return null;
  let s=a.slots.get(id);
  if(!s){
    s=h('div',undefined,'widget-slot');s.dataset.widgetId=id;a.slots.set(id,s);
    const builtIn=BUILT_IN[page]||[],at=builtIn.indexOf(id);
    if(at<0)a.grid.append(s);
    else{const after=[...a.grid.children].find(n=>{const i=builtIn.indexOf(n.dataset.widgetId);return i>at});after?after.before(s):a.grid.append(s)}
    if(at>=0&&!state)s.classList.add('is-wide');
  }
  return s;
}
function pageOf(id){for(const [p,ids] of Object.entries(BUILT_IN))if(ids.includes(id))return p;
  if(state)for(const [p,l] of Object.entries(state.layouts||{}))if(l.order.includes(id))return p;return ''}
/* A built-in panel asks for its place. True: it is in the section (where it goes and whether it shows is the person's layout). */
function place(id,box){
  const page=pageOf(id);if(!page||!box)return false;
  const s=slot(page,id);if(!s)return false;
  if(box.parentNode!==s)s.append(box);
  return true;
}
function off(id){
  if(!state)return false;
  for(const l of Object.values(state.layouts||{}))if(l.removed.includes(id))return true;
  return false;
}
/* The parts of a built-in panel this person took off (Right now's tiles), [] when none or before the layout is known. */
function hidden(id){
  if(!state)return [];
  for(const l of Object.values(state.layouts||{}))if(l.hidden&&Array.isArray(l.hidden[id]))return l.hidden[id].slice();
  return [];
}
/* A panel asks to hear when the layout changes (taken off, put back, a part hidden): fn() runs after every new layout. */
function watch(fn){if(typeof fn==='function')watchers.push(fn)}

/* ---- arranging a page from the layout the hub sent ---- */
function widgetOf(id){return (state&&state.widgets||[]).find(w=>w.id===id)||null}
function defaultOf(page,id){return ((state&&state.defaults||{})[page]||[]).find(d=>d.id===id)||null}
function titleOf(page,id){const d=defaultOf(page,id);if(d)return d.title;const w=widgetOf(id);return w?w.spec.title:'A widget'}
function arrange(page){
  const a=area(page),lay=state&&state.layouts&&state.layouts[page];if(!a||!lay)return;
  const keep=new Set(lay.order);
  for(const id of lay.order){
    const s=slot(page,id),d=defaultOf(page,id);
    s.classList.toggle('is-wide',(lay.size[id]||(d?'wide':(widgetOf(id)||{spec:{}}).spec.size||'small'))==='wide');
    delete s.dataset.widgetOff;a.grid.append(s);
    if(!d)card(page,id,s);
  }
  for(const [id,s] of a.slots){
    if(keep.has(id))continue;
    if((BUILT_IN[page]||[]).includes(id)){s.dataset.widgetOff='';a.grid.append(s)}
    else{s.remove();a.slots.delete(id);cards.delete(page+' '+id)}
  }
  a.bar.hidden=false;
}
function placeStatic(){for(const [id,boxId] of Object.entries(STATIC_BOX)){const b=$(boxId);if(b)place(id,b)}}
async function load(fresh){
  if(loading&&!fresh)return loading;
  loading=(async()=>{
    try{state=await call(OP.get)}
    catch(e){state=null;return null}   // an older hub, or one that refuses: the page stays as it was
    paint();return state;
  })();
  return loading;
}
function paint(){
  if(!state)return;
  for(const p of state.pages||[])arrange(p.id);
  for(const [key,c] of cards)if(!widgetOf(key.slice(c.page.length+1)))cards.delete(key);
  for(const fn of watchers){try{fn()}catch(e){console.warn('[widgets]',e)}}
}
function take(answer){if(answer&&answer.layouts){state=answer;paint()}return answer}

/* ---- a built widget on the page ---- */
function card(page,id,s){
  const w=widgetOf(id);if(!w)return;
  let c=cards.get(page+' '+id);
  if(!c||c.updated!==w.updated){
    const box=h('article',undefined,'panel widget-card');box.setAttribute('aria-label',w.spec.title);
    const head=h('div',undefined,'widget-head');head.append(h('h2',w.spec.title));
    if(w.plugin)head.append(h('span','from '+w.by,'muted widget-meta'));   // 1.100.0: a plugin's widget
    else if(!w.mine&&state.mode==='multi')head.append(h('span','shared by '+w.by,'muted widget-meta'));
    const body=h('div',undefined,'widget-body');
    box.append(head,body);s.replaceChildren(box);
    c={page,id,box,body,updated:w.updated,loaded:0,busy:false};cards.set(page+' '+id,c);
    fill(c,w).catch(()=>{});
  }else if(c.box.parentNode!==s)s.replaceChildren(c.box);
}
async function fill(c,w,quiet){
  if(c.busy)return;c.busy=true;
  try{
    const spec=w.spec;
    if(!w.usable){c.body.replaceChildren(h('p',w.why||'You may not read what this widget shows','muted small-note'));return}
    if(spec.kind==='links'){c.body.replaceChildren(linksView(spec.links||[]));return}
    if(spec.kind==='note'){c.body.replaceChildren(noteView(spec.text||''));return}
    if(!quiet&&!c.loaded)c.body.replaceChildren(h('p','Reading…','muted small-note'));
    const view=await dataView(spec);
    c.body.replaceChildren(view);c.loaded=Date.now();
  }catch(e){c.body.replaceChildren(h('p','Could not read it: '+e.message,'muted small-note'))}
  finally{c.busy=false}
}
function linksView(links){
  const ul=h('ul',undefined,'widget-links');
  for(const l of links){
    const url=safeUrl(l.url);if(!url)continue;
    const li=h('li'),a=h('a',l.label||new URL(url).hostname);a.href=url;a.target='_blank';a.rel='noopener noreferrer';
    li.append(a);ul.append(li);
  }
  return ul;
}
function noteView(text){
  const box=h('div',undefined,'widget-note');
  for(const para of text.split(/\n\s*\n/))box.append(h('p',para));
  return box;
}

/* ---- reading a source with the viewer's own rights ---- */
function sourceOf(id){return (state&&state.sources||[]).find(s=>s.id===id)||null}
async function read(op,args){
  const key=op+' '+JSON.stringify(args||{}),hit=cache.get(key);
  if(hit&&Date.now()-hit.at<CACHE_FOR)return hit.data;
  const data=await call(op,args);cache.set(key,{at:Date.now(),data});
  if(cache.size>60)cache.delete(cache.keys().next().value);
  return data;
}
async function names(){
  if(projectNames&&Date.now()-projectNames.at<CACHE_FOR*4)return projectNames.map;
  const map=new Map();
  try{for(const p of await read('list_projects'))map.set(p.id,p.name)}catch(e){}
  projectNames={at:Date.now(),map};return map;
}
function has(text,words){if(!words)return true;const t=String(text||'').toLowerCase();return words.toLowerCase().split(/\s+/).filter(Boolean).every(w=>t.includes(w))}
function dayKey(t){const d=new Date(t*1000);return d.getFullYear()+'-'+String(d.getMonth()+1).padStart(2,'0')+'-'+String(d.getDate()).padStart(2,'0')}
function lastDays(n){const out=[],d=new Date();d.setHours(12,0,0,0);for(let i=n-1;i>=0;i--){const x=new Date(d);x.setDate(d.getDate()-i);out.push(dayKey(x.getTime()/1000))}return out}
/* What a source answers, as one shape every display draws: rows [{label, detail, cells (in the order of the source's columns, which the hub
   sends), at (a time) or times, perDay (with dayKeys), value (a number a chart adds up; otherwise a row counts 1)}], number(rows) {value,
   caption}, noun [one, many], text, note, empty. A reader gets opts.wide when the widget filters or charts, and then reads more rows. */
function total(rows){return rows.reduce((a,r)=>a+(typeof r.value==='number'?r.value:1),0)}
const READERS={
  async saves(f,op){
    const days=f.days||14,got=await read(op,{days}),map=await names(),since=Date.now()/1000-days*86400,rows=[];
    for(const [pid,times] of Object.entries(got||{})){
      if(f.project&&pid!==f.project)continue;
      const mine=(times||[]).filter(t=>t>=since);if(!mine.length)continue;
      const name=map.get(pid)||pid;
      rows.push({label:name,detail:plural(mine.length,'save'),cells:[name,String(mine.length)],value:mine.length,times:mine});
    }
    rows.sort((a,b)=>b.value-a.value);
    return {rows,span:days,noun:['save','saves'],number:r=>{const n=total(r);return {value:n,caption:(n===1?'save':'saves')+' in the last '+plural(days,'day')}}};
  },
  async projects(f,op){
    const list=(await read(op)).filter(p=>!p.archived&&has(p.name+' '+(p.description||''),f.words));
    list.sort((a,b)=>(b.updated||0)-(a.updated||0));
    return {rows:list.map(p=>({label:p.name,detail:'r'+p.revision+' · '+ago(p.updated)+(p.last&&p.last.summary?' · '+p.last.summary:''),cells:[p.name,'r'+p.revision,ago(p.updated)],at:p.updated})),
      noun:['project','projects'],number:r=>({value:r.length,caption:r.length===1?'project':'projects'})};
  },
  async computers(f,op){
    const now=Date.now()/1000,list=(await read(op)).filter(p=>has(p.name,f.words));
    const rows=list.map(p=>{const on=!!(p.last_seen&&now-p.last_seen<ONLINE_FOR);
      return {label:p.name,detail:(on?'online':'seen '+ago(p.last_seen))+' · '+plural((p.clients||[]).length,'client'),cells:[p.name,on?'online':'offline',ago(p.last_seen)],on}});
    return {rows,noun:['computer','computers'],number:r=>({value:r.filter(x=>x.on).length,caption:'of '+plural(r.length,'computer')+' online'})};
  },
  async agents(f,op){
    const states={working:'working',asking:'needs you',stopped:'stopped'};
    const list=(await read(op)).filter(r=>(!f.project||r.project===f.project)&&has(r.computer_name+' '+r.computer,f.computer)&&has(r.person||'',f.person)
      &&has([r.agent,r.task,r.project_name,r.folder].join(' '),f.words));
    const rows=list.map(r=>{const st=r.stale?'no news':states[r.state]||r.state;
      return {label:r.agent+' on '+r.computer_name,detail:st+(r.task?' · '+r.task:'')+' · '+ago(r.updated),cells:[r.agent,r.computer_name||'',st,r.project_name||r.folder||'',r.task||''],
        at:r.updated,busy:r.state!=='stopped'&&!r.stale}});
    return {rows,noun:['agent','agents'],number:r=>{const busy=r.filter(x=>x.busy).length;return {value:busy,caption:busy===1?'agent working or asking':'agents working or asking'}}};
  },
  async waiting(f,op){
    const got=await read(op);const list=(Array.isArray(got&&got.waiting)?got.waiting:[]).filter(i=>!f.project||i.project===f.project);
    return {rows:list.map(i=>({label:i.what||i.kind,detail:[i.project_name,i.asked_by?'asked by '+i.asked_by:'',ago(i.at)].filter(Boolean).join(' · '),
      cells:[i.what||i.kind||'',i.project_name||'',i.asked_by||'',ago(i.at)],at:i.at})),
      noun:['item waiting','items waiting'],number:r=>({value:r.length,caption:'waiting for a yes'}),empty:got&&got.allowed===false?got.why:''};
  },
  async handoffs(f,op,o){
    const list=(await read(op,{limit:o&&o.wide?WIDE_READ:50})).filter(r=>has(r.prompt,f.words));
    return {rows:list.map(r=>({label:r.prompt||'(no prompt)',detail:[r.status,r.to_label?'to '+r.to_label:'',ago(r.created)].filter(Boolean).join(' · '),
      cells:[r.prompt||'(no prompt)',r.status||'',r.to_label||'',ago(r.created)],at:r.created,open:r.status==='pending'||r.status==='claimed'})),
      noun:['quick task','quick tasks'],number:r=>{const open=r.filter(x=>x.open).length;return {value:open,caption:open===1?'quick task waiting':'quick tasks waiting'}}};
  },
  async activity(f,op){
    const days=f.days||14,got=await read(op,{days,tz_minutes:-new Date().getTimezoneOffset()});
    const sum=d=>Object.values(d||{}).reduce((a,b)=>a+(typeof b==='number'?b:0),0);
    const rows=(got.rows||[]).filter(r=>has(r.who,f.person)).map(r=>{const perDay=(r.per_day||[]).map(sum),n=perDay.reduce((a,b)=>a+b,0);
      return {label:r.who,detail:plural(n,'thing')+' done',cells:[r.who,String(n)],value:n,perDay}});
    return {rows,dayKeys:got.days||[],noun:['thing done','things done'],
      number:r=>({value:total(r),caption:'saves, handoffs, tasks and skill uses in '+plural(days,'day')})};
  },
  async memories(f,op){
    const list=await read(op,{project_id:f.project||'',query:f.words||'',limit:20});
    return {rows:list.map(m=>{const text=String(m.body||'').slice(0,160);return {label:m.name,detail:(m.hub_wide?'hub-wide · ':'')+text,cells:[m.name,m.hub_wide?'hub-wide':'project',text]}}),
      noun:['memory','memories']};
  },
  async skills(f,op){
    const list=await read(op,{query:f.words||'',limit:20});
    return {rows:list.map(s=>({label:s.name,detail:s.description||'',cells:[s.name,s.description||'']})),noun:['skill','skills']};
  },
  async state(f,op){
    const s=await read(op,{project_id:f.project});
    const text=s.state&&s.state.text?s.state.text:'This project has no state page yet ('+((s.state&&s.state.file)||'AI_CONTEXT.md')+').'+(s.latest?'\n\nLatest save r'+s.latest.revision+': '+(s.latest.summary||''):'');
    return {text};
  },
  async file(f,op){
    const r=await read(op,{project_id:f.project,path:f.path,include_base64:false,line_count:80});
    return {text:(r.text||'')+(r.total_lines>80?'\n… '+(r.total_lines-80)+' more lines':''),note:f.path+' · r'+r.revision};
  },
  async deploy(f,op){const d=await read(op,{project_id:f.project});return {text:'r'+d.revision+': '+(d.message||d.state)}},
  async board(f,op){
    const b=await read(op,{project_id:f.project||''}),cols={todo:'to do',underway:'underway',review:'in review',needs_you:'needs you'};
    const list=[];for(const k of Object.keys(cols))for(const t of (b.columns||{})[k]||[])list.push([t,k]);
    return {rows:list.map(([t,k])=>({label:t.title||t.id,detail:cols[k]+(t.updated?' · '+ago(t.updated):''),cells:[t.title||t.id,cols[k],t.updated?ago(t.updated):''],at:t.updated})),
      noun:['open task','open tasks'],number:r=>({value:r.length,caption:r.length===1?'open task':'open tasks'})};
  },
  async audit(f,op,o){
    // A condition on Outcome that names one outcome is asked of the hub too, so the newest matching entries come back, not the newest of all.
    const args={project:f.project||'',who:f.person||'',q:f.words||'',limit:o&&o.wide?WIDE_READ:20};
    for(const w of (o&&o.where)||[]){
      if(w.column!=='outcome')continue;
      const v=String(w.value).trim().toLowerCase(),how=w.how||'has',all=['ok','refused','failed'];
      const fit=all.filter(x=>how==='is'?x===v:how==='has'?x.includes(v):how==='not'?x!==v:!x.includes(v));
      if(fit.length===1)args.outcome=fit[0];
      else if(fit.length===2&&!fit.includes('ok'))args.outcome='problems';   // refused or failed: the hub's own word for both
    }
    const got=await read(op,args);
    const list=got.entries||[];
    return {rows:list.map(e=>({label:e.op+(e.target?' '+e.target:''),detail:[e.outcome,e.person||e.key_label||'',ago(e.at)].filter(Boolean).join(' · '),
      cells:[e.op+(e.target?' '+e.target:''),e.outcome||'',e.person||e.key_label||'',ago(e.at)],at:e.at})),noun:['entry','entries']};
  }
};
/* Keep the rows where every condition holds: has (contains), is, not (is not), lacks (does not contain); case does not matter. */
function matching(rows,cols,where){
  if(!where.length)return rows;
  const tests=where.map(w=>[cols.findIndex(c=>c.id===w.column),w.how||'has',String(w.value).trim().toLowerCase()]);
  return rows.filter(r=>tests.every(([i,how,v])=>{
    if(i<0)return false;
    const x=(r.cells||[])[i],cell=String(x==null?'':x).trim().toLowerCase();
    return how==='is'?cell===v:how==='not'?cell!==v:how==='lacks'?!cell.includes(v):cell.includes(v);
  }));
}
/* Per day, oldest first: from rows' times (or their one time), or from per-day counts the source gave with its own day names. */
function daySeries(got,rows){
  if(got.dayKeys)return got.dayKeys.map((d,i)=>[d,rows.reduce((a,r)=>a+((r.perDay||[])[i]||0),0)]);
  const m=new Map(lastDays(got.span||DAYS_SHOWN).map(k=>[k,0]));
  for(const r of rows)for(const t of (r.times||(r.at?[r.at]:[]))){const k=dayKey(t);if(m.has(k))m.set(k,m.get(k)+1)}
  return [...m];
}
function whereText(where,cols){
  return 'Only where '+where.map(w=>{const c=cols.find(x=>x.id===w.column);return (c?c.label:w.column)+' '+(HOW_NAMES[w.how]||w.how)+' "'+w.value+'"'}).join(' and ');
}
async function dataView(spec,seen){
  const src=sourceOf(spec.source);
  if(!src||!READERS[spec.source])throw Error('This hub does not offer that here');
  const cols=src.columns||[],where=(spec.where||[]).filter(w=>w&&w.column&&String(w.value||'').trim());
  const got=await READERS[spec.source](spec.filters||{},src.op,{wide:!!where.length||spec.display==='chart',where});
  const rows=matching(got.rows||[],cols,where),show=spec.rows||5;
  if(seen)seen(got.rows||[]);
  const wrap=h('div',undefined,'widget-data');
  if(spec.display==='number'){
    const noun=got.noun||['item','items'],n=where.length?(t=>({value:t,caption:(t===1?noun[0]:noun[1])+' that match'}))(total(rows))
      :got.number?got.number(rows):{value:rows.length,caption:rows.length===1?noun[0]:noun[1]};
    const big=h('p',undefined,'widget-number');big.append(h('strong',n.value),' ',h('span',n.caption,'muted'));wrap.append(big);
  }else if(spec.display==='bars')wrap.append(bars(daySeries(got,rows)));
  else if(spec.display==='chart')wrap.append(chartView(spec,got,rows,cols));
  else if(spec.display==='table'){
    const list=rows.slice(0,show);
    if(!list.length)wrap.append(h('p',got.empty||(where.length?'No rows match.':'Nothing to show.'),'muted small-note'));
    else{
      const t=h('table',undefined,'widget-table'),head=h('tr');for(const c of cols.length?cols.map(x=>x.label):['Name','Detail'])head.append(h('th',c));
      const th=h('thead');th.append(head);const tb=h('tbody');
      for(const r of list){const tr=h('tr');for(const c of r.cells||[r.label,r.detail])tr.append(h('td',c));tb.append(tr)}
      t.append(th,tb);wrap.append(t);if(rows.length>list.length)wrap.append(h('p','+'+(rows.length-list.length)+' more','muted small-note'));
    }
  }else if(spec.display==='text'){const pre=h('pre',got.text||'','widget-text');wrap.append(pre)}
  else{
    const list=rows.slice(0,show);
    if(!list.length)wrap.append(h('p',got.empty||(where.length?'No rows match.':'Nothing to show.'),'muted small-note'));
    else{
      const ul=h('ul',undefined,'widget-list');
      for(const r of list){const li=h('li');li.append(h('strong',r.label));if(r.detail)li.append(h('small',r.detail,'muted'));ul.append(li)}
      wrap.append(ul);if(rows.length>list.length)wrap.append(h('p','+'+(rows.length-list.length)+' more','muted small-note'));
    }
  }
  if(where.length)wrap.append(h('p',whereText(where,cols),'muted small-note widget-where'));
  if(got.note)wrap.append(h('p',got.note,'muted small-note'));
  return wrap;
}
function svgEl(tag,attrs){const n=document.createElementNS(SVG,tag);for(const [k,v] of Object.entries(attrs||{}))n.setAttribute(k,v);return n}
function bars(days){
  const box=h('div',undefined,'widget-bars');
  if(!days.length){box.append(h('p','Nothing to show.','muted small-note'));return box}
  const most=Math.max(1,...days.map(d=>d[1])),w=8,gap=3,hgt=56;
  const svg=svgEl('svg',{viewBox:`0 0 ${days.length*(w+gap)} ${hgt}`,class:'widget-bars-svg',role:'img','aria-label':days.map(([d,n])=>d+': '+n).join(', ')});
  days.forEach(([d,n],i)=>{
    const bh=n?Math.max(2,Math.round(n/most*(hgt-2))):1;
    const r=svgEl('rect',{x:i*(w+gap),y:hgt-bh,width:w,height:bh,rx:2});
    if(!n)r.setAttribute('class','is-zero');
    const t=svgEl('title');t.textContent=d+': '+n;r.append(t);svg.append(r);
  });
  const sum=days.reduce((a,d)=>a+d[1],0);
  box.append(svg,h('p',sum+' in '+plural(days.length,'day')+' · busiest '+most,'muted small-note'));
  return box;
}
/* A chart: by day (bars or a line) or by a column's values (bars across, or a donut), the biggest first, the rest as Other. */
function chartView(spec,got,rows,cols){
  const by=spec.by||'day',type=spec.chart||'bars';
  if(by==='day'){const days=daySeries(got,rows);return type==='line'?lineChart(days):bars(days)}
  const i=cols.findIndex(c=>c.id===by),groups=new Map();
  for(const r of rows){const x=(r.cells||[])[i],k=String(x==null||x===''?'(none)':x);groups.set(k,(groups.get(k)||0)+(typeof r.value==='number'?r.value:1))}
  let list=[...groups].sort((a,b)=>b[1]-a[1]||a[0].localeCompare(b[0]));
  const most=type==='donut'?6:8;
  if(list.length>most){const rest=list.slice(most-1).reduce((a,x)=>a+x[1],0);list=[...list.slice(0,most-1),['Other',rest]]}
  const what=i<0?by:cols[i].label;
  if(!list.length){const box=h('div',undefined,'widget-chart');box.append(h('p','Nothing to show.','muted small-note'));return box}
  return type==='donut'?donut(list,what):acrossBars(list,what);
}
function acrossBars(list,what){
  const box=h('div',undefined,'widget-chart'),ul=h('ul',undefined,'widget-hbars'),most=Math.max(1,...list.map(x=>x[1]));
  ul.setAttribute('aria-label','By '+what);
  for(const [k,n] of list){
    const li=h('li',undefined,'widget-hbar'),track=h('span',undefined,'widget-hbar-track'),fill=h('span',undefined,'widget-hbar-fill');
    if(fill.style)fill.style.width=Math.max(2,Math.round(n/most*100))+'%';
    track.append(fill);li.append(h('span',k,'widget-hbar-label'),track,h('span',String(n),'widget-hbar-n'));ul.append(li);
  }
  box.append(ul,h('p','By '+what.toLowerCase()+' · '+list.reduce((a,x)=>a+x[1],0)+' in all','muted small-note'));
  return box;
}
function donut(list,what){
  const box=h('div',undefined,'widget-chart widget-donut'),sum=list.reduce((a,x)=>a+x[1],0)||1;
  const svg=svgEl('svg',{viewBox:'0 0 42 42',class:'widget-donut-svg',role:'img','aria-label':'By '+what+': '+list.map(([k,n])=>k+' '+n).join(', ')});
  svg.append(svgEl('circle',{cx:21,cy:21,r:15.9155,class:'widget-donut-hole'}));
  let at=0;
  list.forEach(([k,n],i)=>{
    const part=n/sum*100,c=svgEl('circle',{cx:21,cy:21,r:15.9155,class:'widget-donut-part '+(k==='Other'?'wc-other':'wc-'+i),'stroke-dasharray':part.toFixed(2)+' '+(100-part).toFixed(2),'stroke-dashoffset':(25-at).toFixed(2)});
    const t=svgEl('title');t.textContent=k+': '+n;c.append(t);svg.append(c);at+=part;
  });
  const legend=h('ul',undefined,'widget-legend');
  list.forEach(([k,n],i)=>{const li=h('li');li.append(h('i',undefined,'widget-swatch '+(k==='Other'?'wc-other':'wc-'+i)),h('span',k,'widget-legend-name'),h('span',n+' · '+Math.round(n/sum*100)+'%','muted'));legend.append(li)});
  box.append(svg,legend);
  return box;
}
function lineChart(days){
  const box=h('div',undefined,'widget-chart widget-line');
  if(!days.length){box.append(h('p','Nothing to show.','muted small-note'));return box}
  const W=Math.max(60,days.length*10),H=56,most=Math.max(1,...days.map(d=>d[1])),n=days.length;
  const x=i=>n===1?W/2:2+i/(n-1)*(W-4),y=v=>H-3-v/most*(H-8);
  const line='M'+days.map(([,v],i)=>x(i).toFixed(1)+','+y(v).toFixed(1)).join('L');
  const svg=svgEl('svg',{viewBox:`0 0 ${W} ${H}`,preserveAspectRatio:'none',class:'widget-line-svg',role:'img','aria-label':days.map(([d,v])=>d+': '+v).join(', ')});
  svg.append(svgEl('path',{d:line+`L${x(n-1).toFixed(1)},${H}L${x(0).toFixed(1)},${H}Z`,class:'widget-line-area'}),svgEl('path',{d:line,class:'widget-line-stroke'}));
  const sum=days.reduce((a,d)=>a+d[1],0);
  box.append(svg,h('p',sum+' in '+plural(n,'day')+' · busiest '+most,'muted small-note'));
  return box;
}

/* ---- keeping widgets fresh: only while their page shows and the tab is visible ---- */
function tick(force){
  if(!state||document.hidden)return;
  for(const c of cards.values()){
    const w=widgetOf(c.id);if(!w||!shown(c.page)||w.spec.kind!=='data'||!w.usable)continue;
    const every=(w.spec.refresh||0)*1000,old=Date.now()-c.loaded;
    if((every&&old>=every)||(force&&old>=STALE_AFTER))fill(c,w,true);
  }
}
setInterval(()=>tick(false),15000);
document.addEventListener('visibilitychange',()=>tick(true));
if(!ME)new MutationObserver(()=>tick(true)).observe(document.body,{attributes:true,attributeFilter:['data-view']});

/* ---- Customize: one page's layout, for this person ---- */
let dialog=null;
function dlg(){
  if(dialog)return dialog;
  dialog=h('dialog',undefined,'wide widgets-dialog');dialog.setAttribute('aria-labelledby','widgets-dialog-title');
  dialog.addEventListener('close',()=>{dialog.replaceChildren()});
  document.body.append(dialog);return dialog;
}
function frame(title,sub){
  const d=dlg(),head=h('div',undefined,'dialog-head'),t=h('h2',title);t.id='widgets-dialog-title';head.append(t);if(sub)head.append(h('p',sub,'muted'));
  const body=h('div',undefined,'dialog-body widgets-dialog-body'),actions=h('div',undefined,'actions');
  const close=btn('Close','ghost',()=>d.close());actions.append(close);
  d.replaceChildren(head,body,actions);if(!d.open)d.showModal();
  return {d,body,actions};
}
const CAME={yours:'This is your own layout.',group:"This is the layout the hub's owners set for your group: your first change makes it yours.",
  everyone:"This is the layout the hub's owners set for everyone: your first change makes it yours.",'built-in':'This is the built-in layout.'};
async function setLayout(page,lay){return take(await call(OP.set,{page,layout:{order:lay.order,size:lay.size,removed:lay.removed,hidden:lay.hidden||{}}}))}
async function openCustomize(page,keepTab){
  if(!state)await load(true);
  if(!state){say('This hub does not keep widget layouts yet',true);return}
  const lay=state.layouts[page];
  const {body,actions}=frame('Customize '+NAMES[page],CAME[lay.came]||'');
  const tabs=h('div',undefined,'widgets-tabs'),mine=h('div'),hub=h('div');
  const pick=(which)=>{mine.hidden=which!=='mine';hub.hidden=which!=='hub';for(const b of tabs.children)b.setAttribute('aria-pressed',String(b.dataset.tab===which))};
  if(state.may&&state.may.hub){
    for(const [k,t] of [['mine','Your layout'],['hub','For everyone']]){const b=h('button',t,'chip');b.type='button';b.dataset.tab=k;b.onclick=()=>pick(k);tabs.append(b)}
    body.append(tabs);
  }
  body.append(mine,hub);
  customizeMine(page,mine);
  if(state.may&&state.may.hub)hubPane(page,hub);
  pick(keepTab||'mine');
  if(state.may&&state.may.build&&state.count.mine<state.count.max)actions.prepend(btn('Build a widget','',()=>openBuilder(page,null)));
  actions.prepend(btn(state.mode==='multi'?'Reset to the hub\'s layout':'Reset to the built-in layout','ghost',async()=>{
    take(await call(OP.reset,{page}));say('Reset '+NAMES[page]);openCustomize(page);
  }));
}
function customizeMine(page,box){
  const lay=state.layouts[page],locked=new Set([...(state.defaults[page]||[]).filter(d=>d.locked).map(d=>d.id),...state.widgets.filter(w=>w.locked).map(w=>w.id)]);
  const list=h('ol',undefined,'widgets-order');list.setAttribute('aria-label','On this page, top first');
  const redo=async next=>{await setLayout(page,next);openCustomize(page)};
  lay.order.forEach((id,i)=>{
    const li=h('li',undefined,'widgets-order-row'),d=defaultOf(page,id),w=widgetOf(id);
    const info=h('span',undefined,'row-info');info.append(h('strong',titleOf(page,id)));
    info.append(h('small',d?'Built in'+(d.locked||locked.has(id)?' · locked by the hub\'s owners':''):w?(w.mine?'Yours':w.plugin?'From '+w.by:'Shared by '+w.by)+(w.usable?'':' · '+w.why)+(locked.has(id)?' · locked by the hub\'s owners':''):'','muted'));
    const size=lay.size[id]||(d?'wide':(w&&w.spec.size)||'small');
    const acts=h('span',undefined,'row-actions');
    const up=btn('Up','ghost',()=>{const o=[...lay.order];[o[i-1],o[i]]=[o[i],o[i-1]];return redo({...lay,order:o})});up.disabled=i===0;up.setAttribute('aria-label','Move '+titleOf(page,id)+' up');
    const down=btn('Down','ghost',()=>{const o=[...lay.order];[o[i+1],o[i]]=[o[i],o[i+1]];return redo({...lay,order:o})});down.disabled=i===lay.order.length-1;down.setAttribute('aria-label','Move '+titleOf(page,id)+' down');
    const grow=btn(size==='wide'?'Make small':'Make wide','ghost',()=>redo({...lay,size:{...lay.size,[id]:size==='wide'?'small':'wide'}}));
    const drop=btn(d?'Take off':'Remove','ghost',()=>redo({...lay,order:lay.order.filter(x=>x!==id),removed:d?[...lay.removed,id]:lay.removed}));
    if(locked.has(id)){drop.disabled=true;drop.title="Locked by the hub's owners"}
    acts.append(up,down,grow);
    if(w&&w.mine)acts.append(btn('Edit','ghost',()=>openBuilder(page,w)));
    acts.append(drop);li.append(info,acts);
    if(d&&(d.parts||[]).length)li.append(partChips(d,lay,redo));
    list.append(li);
  });
  box.append(h('h3','On this page'),list);
  const addable=[...lay.removed.map(id=>[id,'Put back: '+titleOf(page,id)]),...state.widgets.filter(w=>!lay.order.includes(w.id)).map(w=>[w.id,w.spec.title+(w.mine?'':w.plugin?' (from '+w.by+')':' (shared by '+w.by+')')])];
  if(addable.length){
    const sel=choose([['','Choose a widget'],...addable],''),row=h('div',undefined,'actions start');
    row.append(field('Add to this page',sel),btn('Add','',async()=>{if(!sel.value)return;await redo({...lay,order:[sel.value,...lay.order],removed:lay.removed.filter(x=>x!==sel.value)})}));
    box.append(row);
  }
  if(!state.may.build)box.append(h('p',"The hub's owners have turned off building widgets for people.",'muted small-note'));
  else if(state.count.mine>=state.count.max)box.append(h('p','You keep up to '+state.count.max+' widgets: delete one to build another.','muted small-note'));
  else box.append(h('p','Only you see your layout and the widgets you build'+(state.mode==='multi'?", unless an owner shares one":'')+'. A widget reads with your own rights.','muted small-note'));
}

/* The tiles of a built-in panel (Right now): each chip shows or hides one; the last one shown stays (take the panel off to hide it all). */
function partChips(d,lay,redo){
  const off=new Set((lay.hidden||{})[d.id]||[]),row=h('div',undefined,'widget-parts');
  row.setAttribute('role','group');row.setAttribute('aria-label',d.title+': its parts');
  row.append(h('small','Shows:','muted'));
  for(const part of d.parts){
    const on=!off.has(part.id),b=btn(part.title,'chip widget-part',()=>{
      const next=new Set(off);if(on)next.add(part.id);else next.delete(part.id);
      const hid=Object.assign({},lay.hidden||{});if(next.size)hid[d.id]=d.parts.map(x=>x.id).filter(x=>next.has(x));else delete hid[d.id];
      return redo({...lay,hidden:hid});
    });
    b.setAttribute('aria-pressed',String(on));b.title=(on?'Take ':'Put back ')+part.title+(on?' off ':' on ')+d.title;
    if(on&&d.parts.length-off.size<=1){b.disabled=true;b.title='The last part shown stays: take '+d.title+' off to hide it all'}
    row.append(b);
  }
  return row;
}

/* ---- the builder ---- */
function emptySpec(){const first=(state.sources||[])[0];return {kind:first?'data':'note',title:'',size:'small',source:first?first.id:'',filters:{},display:'',refresh:0,rows:5,links:[{label:'',url:''}],text:'',where:[],chart:'bars',by:''}}
/* What a chart may count by on a source: day (its rows carry a time) and its columns, but not one that only says how long ago. */
function countsBy(src){return [...(src.days?[['day','Day']]:[]),...(src.columns||[]).filter(c=>c.id!=='when').map(c=>[c.id,c.label])]}
async function openBuilder(page,w){
  const spec=Object.assign(emptySpec(),w?JSON.parse(JSON.stringify(w.spec)):{});
  if(!Array.isArray(spec.links)||!spec.links.length)spec.links=[{label:'',url:''}];
  if(!Array.isArray(spec.where))spec.where=[];
  let seenRows=[],fillers=[],wait=null;
  const later=()=>{clearTimeout(wait);wait=setTimeout(()=>show(),450)};   // the preview follows what you change
  const {body,actions}=frame(w?'Edit '+w.spec.title:'Build a widget',w?'':'It goes at the top of '+NAMES[page]+'. Only you see it'+(state.mode==='multi'?', unless an owner shares it':'')+'.');
  const form=h('form',undefined,'widget-builder'),preview=h('div',undefined,'widget-preview panel');
  const kinds=[['data','Live data from this hub'],['links','A list of links'],['note','A note']].filter(k=>k[0]!=='data'||(state.sources||[]).length);
  const kind=choose(kinds,spec.kind),title=h('input');title.maxLength=80;title.required=true;title.value=spec.title;title.placeholder='Saves this week';
  const size=choose([['small','Small'],['wide','Wide']],spec.size);
  const parts=h('div',undefined,'widget-builder-parts');
  form.append(field('What it shows',kind),field('Title',title),field('Size',size),parts);
  const projects=await names().catch(()=>new Map());
  const draw=()=>{
    parts.replaceChildren();
    if(kind.value==='data'){
      const src=choose(state.sources.map(s=>[s.id,s.label]),sourceOf(spec.source)?spec.source:state.sources[0].id);
      const about=h('small','','muted'),filters=h('div',undefined,'widget-builder-filters'),display=h('select'),rows=h('input'),refresh=choose(REFRESH.map(([v,t])=>[String(v),t]),String(spec.refresh||0));
      const where=h('fieldset',undefined,'widget-where-box'),chartBox=h('div',undefined,'widget-builder-chart');
      rows.type='number';rows.min=1;rows.max=20;rows.value=spec.rows||5;
      const drawChart=()=>{
        chartBox.replaceChildren();const s=sourceOf(spec.source);
        if(spec.display!=='chart'||!s)return;
        const can=countsBy(s),kinds=Object.keys(CHART_NAMES).filter(k=>k==='line'?s.days:k==='donut'?can.some(c=>c[0]!=='day'):true);
        if(!kinds.includes(spec.chart))spec.chart=kinds[0];
        const pickChart=choose(kinds.map(k=>[k,CHART_NAMES[k]]),spec.chart);
        const allowed=can.filter(([k])=>spec.chart==='line'?k==='day':spec.chart==='donut'?k!=='day':true);
        if(!allowed.some(([k])=>k===spec.by))spec.by=allowed.some(([k])=>k===s.by)?s.by:(allowed[0]||[''])[0];
        const pickBy=choose(allowed,spec.by);pickBy.disabled=allowed.length<2;
        pickChart.onchange=()=>{spec.chart=pickChart.value;drawChart();later()};pickBy.onchange=()=>{spec.by=pickBy.value;later()};
        chartBox.append(field('Chart',pickChart),field('Count by',pickBy,spec.by==='day'?'Rows per day over the last '+((spec.filters.days)||DAYS_SHOWN)+' days.':'Rows per value'+(s.id==='saves'||s.id==='activity'?', adding up their numbers.':'.')));
      };
      const drawWhere=()=>{
        where.replaceChildren(h('legend','Only rows where (optional)'));fillers=[];const s=sourceOf(spec.source),cols=(s&&s.columns)||[];
        if(!cols.length){where.hidden=true;spec.where=[];return}
        where.hidden=false;
        spec.where.forEach((w,i)=>{
          const row=h('div',undefined,'widget-where-row'),col=choose(cols.map(c=>[c.id,c.label]),cols.some(c=>c.id===w.column)?w.column:cols[0].id),how=choose(Object.entries(HOW_NAMES),w.how||'has'),val=h('input'),list=h('datalist');
          w.column=col.value;w.how=how.value;
          list.id='widget-values-'+(++listN);val.setAttribute('list',list.id);val.maxLength=120;val.value=w.value||'';val.placeholder='failed';
          const fillList=()=>{const at=cols.findIndex(c=>c.id===col.value),seen=new Set();list.replaceChildren();
            for(const r of seenRows){const x=(r.cells||[])[at];if(x!=null&&x!==''&&!seen.has(String(x))&&seen.size<30){seen.add(String(x));const o=h('option');o.value=String(x);list.append(o)}}};
          fillList();fillers.push(fillList);
          col.setAttribute('aria-label','Column '+(i+1));how.setAttribute('aria-label','How it matches '+(i+1));val.setAttribute('aria-label','Value '+(i+1));
          col.onchange=()=>{w.column=col.value;fillList();later()};how.onchange=()=>{w.how=how.value;later()};val.oninput=()=>{w.value=val.value;later()};
          row.append(col,how,val,list,btn('Remove','ghost',()=>{spec.where.splice(i,1);drawWhere();later()}));where.append(row);
        });
        if(spec.where.length<3)where.append(btn(spec.where.length?'Add another condition':'Add a condition','ghost',()=>{spec.where.push({column:cols[0].id,how:'has',value:''});drawWhere()}));
        where.append(h('small',spec.where.length?'A row stays when every condition holds. Case does not matter.':'Keep only some rows, such as Outcome contains failed.','muted'));
      };
      const redo=()=>{
        const s=sourceOf(src.value);spec.source=s.id;about.textContent=s.text;filters.replaceChildren();
        for(const k of s.filters){
          let input;const need=s.needs.includes(k);
          if(k==='project'){input=choose([['',need?'Choose a project':'Any project'],...[...projects].sort((a,b)=>a[1].localeCompare(b[1]))],spec.filters[k]||'');}
          else{input=h('input');input.value=spec.filters[k]||'';if(k==='days'){input.type='number';input.min=1;input.max=90;input.placeholder='14'}else input.maxLength=k==='path'?300:120}
          input.dataset.filter=k;input.required=need;
          input.oninput=input.onchange=()=>{const v=input.value.trim();if(v)spec.filters[k]=k==='days'?Number(v):v;else delete spec.filters[k];later()};
          const label={project:'Project',computer:'Computer (part of its name)',person:'Person (part of their name)',
            words:s.id==='audit'?'Words anywhere in an entry, its details too':'Words to look for',days:'Days',path:'File path, such as docs/notes.md'}[k]||k;
          filters.append(field(label+(need?'':' (optional)'),input));
        }
        for(const k of Object.keys(spec.filters))if(!s.filters.includes(k))delete spec.filters[k];
        display.replaceChildren();for(const v of s.displays){const o=h('option',DISPLAY_NAMES[v]||v);o.value=v;display.append(o)}
        display.value=s.displays.includes(spec.display)?spec.display:s.displays[0];spec.display=display.value;
        const ids=new Set((s.columns||[]).map(c=>c.id));spec.where=spec.where.filter(w=>ids.has(w.column));
        seenRows=[];drawWhere();drawChart();
      };
      src.onchange=()=>{redo();later()};display.onchange=()=>{spec.display=display.value;drawChart();later()};rows.onchange=()=>{spec.rows=Number(rows.value)||5;later()};refresh.onchange=()=>{spec.refresh=Number(refresh.value)};
      parts.append(field('From',src,''),about,filters,field('Shown as',display),chartBox,where,field('Rows',rows),field('Read it again',refresh));
      redo();
    }else if(kind.value==='links'){
      const list=h('div',undefined,'widget-builder-links');
      const paint=()=>{list.replaceChildren();spec.links.forEach((l,i)=>{
        const row=h('div',undefined,'widget-builder-link'),label=h('input'),url=h('input');
        label.placeholder='Label';label.maxLength=80;label.value=l.label||'';label.oninput=()=>{l.label=label.value};label.setAttribute('aria-label','Link '+(i+1)+' label');
        url.placeholder='https://…';url.type='url';url.maxLength=500;url.value=l.url||'';url.oninput=()=>{l.url=url.value};url.setAttribute('aria-label','Link '+(i+1)+' address');
        const drop=btn('Remove','ghost',()=>{spec.links.splice(i,1);if(!spec.links.length)spec.links.push({label:'',url:''});paint()});
        row.append(label,url,drop);list.append(row);
      })};
      paint();
      const more=btn('Add a link','ghost',()=>{if(spec.links.length<20){spec.links.push({label:'',url:''});paint()}});
      parts.append(h('p','Links open in a new tab. Only https:// addresses.','muted small-note'),list,more);
    }else{
      const text=h('textarea');text.rows=6;text.maxLength=4000;text.value=spec.text||'';text.oninput=()=>{spec.text=text.value};
      parts.append(field('Note',text,'Plain text. The hub checks it for secrets like any memory.'));
    }
  };
  kind.onchange=()=>{spec.kind=kind.value;draw();later()};title.oninput=()=>{spec.title=title.value;later()};size.onchange=()=>{spec.size=size.value};
  draw();
  const clean=()=>{
    const out={kind:spec.kind,title:spec.title.trim(),size:spec.size};
    if(spec.kind==='data'){
      Object.assign(out,{source:spec.source,filters:spec.filters,display:spec.display,refresh:spec.refresh||0,rows:spec.rows||5});
      const where=spec.where.filter(w=>w.column&&String(w.value||'').trim()).map(w=>({column:w.column,how:w.how||'has',value:String(w.value).trim()}));
      if(where.length)out.where=where;
      if(spec.display==='chart')Object.assign(out,{chart:spec.chart||'bars',by:spec.by||'day'});
    }
    else if(spec.kind==='links')out.links=spec.links.filter(l=>(l.url||'').trim()).map(l=>({label:(l.label||'').trim(),url:l.url.trim()}));
    else out.text=spec.text;
    return out;
  };
  let previewSeq=0;
  const show=async()=>{
    const mine=++previewSeq,s=clean(),body_=h('div',undefined,'widget-body');let view;
    try{view=s.kind==='data'?await dataView(s,r=>{if(mine===previewSeq){seenRows=r;for(const f of fillers)f()}}):s.kind==='links'?linksView(s.links):noteView(s.text||'')}
    catch(e){view=h('p','Could not read it: '+e.message,'muted small-note')}
    if(mine!==previewSeq)return;   // a newer preview is on its way
    body_.append(view);preview.replaceChildren(h('h2',s.title||'Preview'),body_);
  };
  body.append(form,h('h3','Preview'),preview);
  show();
  actions.prepend(btn('Preview','ghost',show));
  if(w&&w.mine){
    actions.prepend(btn('Delete','danger',async()=>{   // 1.214.0: your own widget goes at once, with Undo; a shared one still asks, since it leaves everyone's pages
      if(w.shared&&!await askYesNo({title:'Delete '+w.spec.title+'?',text:'It leaves every page it is on, including everyone\'s. You can undo this for a few seconds.',yes:'Delete widget',danger:true}))return;
      const got=take(await call(OP.del,{id:w.id,undo:true}));deleted(w.spec.title,got);openCustomize(page);
    }));
    if(state.may.share)actions.prepend(btn(w.shared?'Stop sharing':'Share with everyone','ghost',async()=>{
      take(await call('widget_share',{id:w.id,shared:!w.shared}));say(w.shared?'No longer shared':'Shared: everyone may add it to their pages');openCustomize(page);
    }));
  }
  const save=btn(w?'Save':'Save and add','primary',async()=>{
    if(!form.reportValidity())return;
    const args={spec:clean()};if(w)args.id=w.id;else args.page=page;
    const got=take(await call(OP.save,args));
    say(w?'Saved '+args.spec.title:'Added '+args.spec.title+' to '+NAMES[page]);openCustomize(page);
  });
  actions.append(save);
}

/* ---- For everyone (owners, multi-user hubs) ---- */
function hubPane(page,box){
  const s=state.settings;if(!s)return;
  const set=async(args,done)=>{take(await call('widgets_hub_set',args));if(done)say(done);openCustomize(page,'hub')};
  const build=h('input');build.type='checkbox';build.checked=!!s.members_build;
  const bl=h('label',undefined,'inline');bl.append(build,' People build their own widgets');
  build.onchange=()=>set({members_build:build.checked},build.checked?'People may build widgets':'Only owners build widgets now').catch(e=>say(e.message,true));
  box.append(h('h3','Building'),bl,h('p','Off: only owners build. Widgets people already built stay, and they still arrange their pages.','muted small-note'));
  const offer=h('fieldset',undefined,'widgets-offer');offer.append(h('legend',"What people may build on on their own page"));
  const ticks=[];
  for(const o of s.offerable){const c=h('input');c.type='checkbox';c.value=o.id;c.checked=s.member_sources.includes(o.id);ticks.push(c);const l=h('label',undefined,'inline');l.append(c,' '+o.label);offer.append(l)}
  offer.append(btn('Save','',()=>{const on=ticks.filter(c=>c.checked).map(c=>c.value);return set({member_sources:on.length===ticks.length?'all':on},'Saved what people build on')}));
  box.append(offer,h('p','Each reads with the person\'s own rights: their projects, their computers.','muted small-note'));
  // The layout people start with: for everyone or a group, on any page (people's own page too).
  box.append(h('h3','The layout people start with'),h('p',"Someone's own layout always wins. Only built-in and shared widgets go in it. A locked widget stays on everyone's page, whatever their layout.",'muted small-note'));
  const who=choose([['','Everyone'],...s.groups.map(g=>[g.id,'Group: '+g.name])],hubPick.who),where=choose(s.pages.map(p=>[p.id,p.id==='me'?"People's own page":p.name]),hubPick.page||page);
  if(!s.groups.some(g=>g.id===who.value))who.value='';
  const pickRow=h('div',undefined,'actions start');pickRow.append(field('For',who),field('Page',where));box.append(pickRow);
  const editor=h('div');box.append(editor);
  const drawEditor=()=>{
    hubPick.who=who.value;hubPick.page=where.value;
    const p=where.value,g=who.value,saved=g?((s.group_layouts[g]||{})[p]):s.default_layouts[p];
    const builtIn=ALL_BUILT_IN[p]||[],cand=[...builtIn,...s.shared.map(w=>w.id)];
    const order=saved?saved.order.filter(i=>cand.includes(i)):[...builtIn],size=saved&&saved.size||{},removed=new Set(saved?saved.removed||[]:[]);
    const rows=[...order,...cand.filter(i=>!order.includes(i))];
    const title=id=>{const w=s.shared.find(x=>x.id===id);return w?w.title+(w.plugin?' (from '+w.by+')':' (shared by '+w.by+')'):BUILT_IN_NAMES[id]||id};
    const on={},wide={},partOn={},list=h('ol',undefined,'widgets-order'),hid=saved&&saved.hidden||{};
    const saveStart=async(ordered)=>{
      const o=ordered.filter(i=>on[i].checked);
      const sizes={};for(const i of o)sizes[i]=wide[i].checked?'wide':'small';
      const hidden={};for(const [i,boxes] of Object.entries(partOn)){const offParts=boxes.filter(([,c])=>!c.checked).map(([k])=>k);if(offParts.length)hidden[i]=offParts}
      take(await call('widgets_hub_set',{page:p,group:g,layout:{order:o,size:sizes,removed:builtIn.filter(i=>!on[i].checked),hidden}}));
      say('Saved the layout people start with');openCustomize(page,'hub');
    };
    rows.forEach((id,i)=>{
      const li=h('li',undefined,'widgets-order-row'),show=h('input'),big=h('input'),lock=h('input');
      show.type=big.type=lock.type='checkbox';
      show.checked=order.includes(id)||(builtIn.includes(id)&&!removed.has(id));   // a built-in one neither placed nor taken off joins the end
      big.checked=(size[id]||(builtIn.includes(id)?'wide':'small'))==='wide';lock.checked=s.locked.includes(id);
      on[id]=show;wide[id]=big;
      const l1=h('label',undefined,'inline'),l2=h('label',undefined,'inline'),l3=h('label',undefined,'inline');
      l1.append(show,' '+title(id));l2.append(big,' Wide');l3.append(lock,' Locked');
      lock.onchange=()=>set({locked:lock.checked?[...s.locked,id]:s.locked.filter(x=>x!==id)},lock.checked?'Locked: it stays on everyone\'s page':'Unlocked').catch(e=>say(e.message,true));
      const acts=h('span',undefined,'row-actions');
      const up=btn('Up','ghost',()=>{const r=[...rows];[r[i-1],r[i]]=[r[i],r[i-1]];return saveStart(r)});up.disabled=i===0;up.setAttribute('aria-label','Move '+title(id)+' up');
      const down=btn('Down','ghost',()=>{const r=[...rows];[r[i+1],r[i]]=[r[i],r[i+1]];return saveStart(r)});down.disabled=i===rows.length-1;down.setAttribute('aria-label','Move '+title(id)+' down');
      acts.append(up,down,l2,l3);li.append(l1,acts);
      const parts=(state.parts||{})[id];
      if(builtIn.includes(id)&&parts&&parts.length){
        const row=h('div',undefined,'widget-parts');row.append(h('small','Shows:','muted'));partOn[id]=[];
        for(const part of parts){const c=h('input');c.type='checkbox';c.checked=!(hid[id]||[]).includes(part.id);partOn[id].push([part.id,c]);
          const l=h('label',undefined,'inline');l.append(c,' '+part.title);row.append(l)}
        li.append(row);
      }
      list.append(li);
    });
    const acts=h('div',undefined,'actions start');
    acts.append(btn('Save this start layout','',()=>saveStart(rows)));
    if(saved)acts.append(btn('Clear it','ghost',()=>set({page:p,group:g,clear:true},'Cleared: '+(g?"that group starts with everyone's layout":'people start with the built-in layout'))));
    editor.replaceChildren(list,acts,h('p',saved?'Saved for '+(g?'this group':'everyone')+'. Ticked widgets show, top first; Locked applies on every page and for everyone.':'Not set: '+(g?"this group starts with everyone's layout.":'people start with the built-in layout.'),'muted small-note'));
  };
  who.onchange=drawEditor;where.onchange=drawEditor;drawEditor();
  // Shared widgets: any owner stops sharing any of them.
  box.append(h('h3','Shared widgets'));
  if(!s.shared.length)box.append(h('p','None yet. Share one of yours from its Edit.','muted small-note'));
  else{const l=h('div',undefined,'rows');for(const w of s.shared){const r=h('div',undefined,'token-row'),i=h('span',undefined,'row-info');i.append(h('strong',w.title),h('small','by '+w.by,'muted'));
    const a=h('span',undefined,'row-actions');a.append(btn('Stop sharing','ghost',async()=>{take(await call('widget_share',{id:w.id,shared:false}));say('No longer shared');openCustomize(page,'hub')}));r.append(i,a);l.append(r)}box.append(l)}
}

/* ---- start ---- */
window.AIHubWidgets=Object.freeze({place,off,hidden,watch,load:()=>load(true),get ready(){return loading||load()}});
for(const p of Object.keys(BUILT_IN))area(p);
placeStatic();
const begin=()=>load().then(placeStatic);
if(document.readyState==='complete')setTimeout(begin,0);else addEventListener('load',()=>setTimeout(begin,0));
})();
