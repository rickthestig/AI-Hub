/* Day by day (hub 1.296.0; hubstore/day_by_day.py, docs/day-by-day.md): what happened across the projects, by day. One view in three places: Days beside List and Explorer on Projects,
   Calendar in a project's History (that project alone), and the widget Day by day for Home.
   - On top a small square for each day of a year, or of as many weeks as fit, darker for more. The squares are one tab stop: the arrows go by day and by week, Page Up and Page Down by
     four weeks, Home and End to the first and the last. What a day had is in words under them, and is each square's name for a screen reader.
   - Under it the picked day or week, by project. Previous, Next and the date field do the same as the squares, for a finger or without looking at them.
   - Copy as text makes Markdown of what shows, short or full, in this page: no model is asked.
   - Days are days in the time zone you read times in (static/js/display.js); the hub counts. A late answer to an earlier pick is dropped.
   Loaded after project-groups.js and home.js. Every top-level name starts with dd. What agents wrote is shown only as text; nothing here uses innerHTML. */
const DD_CELL=15,DD_CELL_TOUCH=19,DD_SHOWN=6,DD_FRESH=300000;
const ddViews={};   // 'hub', 'project', 'home' -> the view
let ddOnHub=false;
function ddMay(){return typeof portalMay!=='function'||portalMay('days_look')}
function ddZone(){return {tz:typeof laterZone==='function'?laterZone():'',utc_offset:-new Date().getTimezoneOffset()}}
/* ---- days as text: 2027-01-08 ---- */
const ddUtc=d=>new Date(d+'T12:00:00Z');
function ddAdd(d,n){const x=ddUtc(d);x.setUTCDate(x.getUTCDate()+n);return x.toISOString().slice(0,10)}
function ddName(d,o){return ddUtc(d).toLocaleDateString([],{timeZone:'UTC',weekday:'long',day:'numeric',month:'long',year:'numeric',...o})}
function ddWeekFrom(d,start){return ddAdd(d,-((ddUtc(d).getUTCDay()-start+7)%7))}
function ddWords(n){   // [saves, tasks, deploys] in words
  const [a,b,c]=n||[0,0,0],out=[];if(a)out.push(countNoun(a,'save'));if(b)out.push(countNoun(b,'task')+' finished');if(c)out.push(countNoun(c,'deploy'));return out.join(', ')||'nothing';
}
/* 0 for nothing, 1 to 4 for how much. One very busy day does not make the rest look empty: the busiest twentieth all count as most. */
function ddLevels(days){const all=Object.values(days).map(n=>n[0]+n[1]+n[2]).sort((a,b)=>a-b),top=all[Math.floor((all.length-1)*.95)]||1;return n=>{const x=n?n[0]+n[1]+n[2]:0;return x?Math.max(1,Math.min(4,Math.ceil(4*x/top))):0}}
/* ---- one view ---- */
function ddView(kind,project){
  const v={kind,project:project||'',pick:'',span:1,what:'',who:'',counts:null,got:null,seqA:0,seqB:0,at:0,weeks:0,cursor:''},root=el('div',undefined,'dd dd-at-'+kind),bar=el('div',undefined,'dd-bar'),map=el('div',undefined,'dd-map'),say=el('p','Loading…','dd-say muted small-note'),
    head=el('div',undefined,'dd-head'),body=el('div',undefined,'dd-body');
  Object.assign(v,{root,bar,map,say,head,body});body.setAttribute('aria-live','off');
  if(kind!=='home'){
    if(kind==='hub'){v.whatPick=ddSelect('Show',[]);v.whatPick.onchange=()=>{v.what=v.whatPick.value;ddLoad(v)};bar.append(v.whatPick)}
    v.whoPick=ddSelect('By whom',[['','By everyone'],['people','By people'],['agents','By agents and computers']]);v.whoPick.onchange=()=>{v.who=v.whoPick.value;ddLoad(v)};bar.append(v.whoPick);
    v.title=el('h3',undefined,'dd-title');v.title.tabIndex=-1;v.title.setAttribute('aria-live','polite');v.prev=ddButton('‹','Previous day',()=>ddStep(v,-1));v.next=ddButton('›','Next day',()=>ddStep(v,1));v.date=el('input');v.date.type='date';v.date.setAttribute('aria-label','Go to a day');v.date.onchange=()=>{if(/^\d{4}-\d\d-\d\d$/.test(v.date.value))ddPick(v,v.date.value)};
    const seg=el('div',undefined,'seg dd-span');seg.setAttribute('role','group');seg.setAttribute('aria-label','How much at once');v.spans=[[1,'Day'],[7,'Week']].map(([n,t])=>{const b=el('button',t,'sm');b.type='button';b.setAttribute('aria-pressed',String(v.span===n));b.onclick=()=>{v.span=n;for(const x of v.spans)x.setAttribute('aria-pressed',String(x===b));ddPick(v,v.pick)};return b});seg.append(...v.spans);
    const more=moreMenu('dd-copy-'+kind,'Copy as text');more.button.className='sm';for(const [full,t] of [[false,'Short, for a stand-up'],[true,'Everything']]){const b=el('button',t);b.type='button';b.onclick=run(()=>ddCopy(v,full));more.menu.append(b)}v.copy=more.wrap;
    const go=el('div',undefined,'dd-go');go.append(v.prev,v.date,v.next,seg,v.copy);head.append(v.title,go);root.append(bar,map,say,head,body);
  }else root.append(map,say);
  map.addEventListener('mouseover',e=>{const b=e.target.closest?.('.dd-day');if(b)ddSay(v,b.dataset.day)});map.addEventListener('mouseleave',()=>ddSay(v));
  map.addEventListener('focusin',e=>{const b=e.target.closest?.('.dd-day');if(b){ddCursor(v,b.dataset.day);ddSay(v,b.dataset.day)}});map.addEventListener('focusout',()=>ddSay(v));
  map.addEventListener('click',e=>{const b=e.target.closest?.('.dd-day');if(b)v.kind==='home'?ddOpen(b.dataset.day):ddPick(v,b.dataset.day)});map.addEventListener('keydown',e=>ddKey(v,e));
  if(typeof ResizeObserver==='function')new ResizeObserver(()=>requestAnimationFrame(()=>{if(v.counts&&ddFit(v)!==v.weeks)ddMap(v)})).observe(map);
  return v;
}
function ddSelect(label,rows){const s=el('select');s.setAttribute('aria-label',label);s.append(...rows.map(([k,t])=>new Option(t,k)));return s}
function ddButton(text,label,fn){const b=el('button',text,'sm dd-step');b.type='button';b.setAttribute('aria-label',label);b.title=label;b.onclick=fn;return b}
function ddChoices(v){   // what may be shown: everything, a group, one project
  if(!v.whatPick)return;
  const at=v.what,s=v.whatPick,groups=typeof pgNames==='function'?pgNames():[],rows=[...projects].sort((a,b)=>(!!a.archived-!!b.archived)||String(a.name).localeCompare(String(b.name),undefined,{sensitivity:'base',numeric:true}));
  const part=(label,list)=>{const g=el('optgroup');g.label=label;g.append(...list.map(([k,t])=>new Option(t,k)));return g};
  s.replaceChildren(new Option('All projects',''),...(groups.length?[part('Groups',groups.map(n=>['g:'+n,n]))]:[]),part('Projects',rows.map(p=>['p:'+p.id,p.name+(p.archived?' (archived)':'')])));
  s.value=at;if(s.value!==at){s.value='';v.what=''}
}
function ddAsk(v){return {...ddZone(),who:v.who,project_id:v.project||(v.what.startsWith('p:')?v.what.slice(2):''),group:v.what.startsWith('g:')?v.what.slice(2):''}}
/* The year, then the day: the picked one stays, else today, or the last day that had anything. */
async function ddLoad(v){
  const seq=++v.seqA;ddChoices(v);v.at=Date.now();
  if(!v.counts)v.say.textContent='Loading…';
  let got;try{got=await api('days_counts',{...ddAsk(v),week_start:typeof weekStart==='function'?weekStart():1})}
  catch(e){if(seq===v.seqA){v.at=0;ddWrong(v,v.say,'the days',e,()=>ddLoad(v))}return}
  if(seq!==v.seqA)return;
  v.counts=got;v.level=ddLevels(got.days);const busy=Object.keys(got.days);
  if(!v.pick||v.pick>got.today&&!busy.includes(v.pick))v.pick=got.days[got.today]||!busy.length?got.today:busy[busy.length-1];
  v.cursor=v.pick;ddMap(v);ddSay(v);
  if(v.kind!=='home')await ddPick(v,v.pick,true);
}
function ddWrong(v,at,name,e,again){const b=el('button','Retry','sm');b.type='button';b.onclick=run(again);at.replaceChildren(`Couldn't load ${name}: ${String(e&&e.message||'no answer').replace(/\.$/,'')}. `,b)}
/* ---- the squares ---- */
function ddFit(v){const cell=typeof matchMedia==='function'&&matchMedia('(pointer:coarse)').matches?DD_CELL_TOUCH:DD_CELL,w=v.map.clientWidth||0;return w?Math.max(6,Math.min(53,Math.floor((w-3)/cell))):53}
function ddRange(v){const c=v.counts,last=ddWeekFrom(c.today,ddUtc(c.first).getUTCDay()),from=ddAdd(last,-7*(v.weeks-1));return [from<c.first?c.first:from,c.today]}
function ddMap(v){
  const had=v.map.contains(document.activeElement);v.weeks=ddFit(v);const [from,to]=ddRange(v),grid=el('div',undefined,'dd-grid'),months=el('div',undefined,'dd-months');months.setAttribute('aria-hidden','true');
  grid.setAttribute('role','group');grid.setAttribute('aria-label',`The last ${v.weeks} weeks. Arrow keys go from day to day.`);
  if(v.cursor<from||v.cursor>to)v.cursor=v.pick>=from&&v.pick<=to?v.pick:to;
  let col=0,was='';const all=[];
  for(let d=from,i=0;d<=to;d=ddAdd(d,1),i++){
    if(i%7===0){col++;const m=d.slice(0,7);if(m!==was&&(was||+d.slice(8)<=14)){const n=el('span',ddUtc(d).toLocaleDateString([],{timeZone:'UTC',month:'short'}));n.style.gridColumn=col+' / span '+Math.min(3,v.weeks-col+1);if(col<=v.weeks-1)months.append(n)}was=m}
    const n=v.counts.days[d],b=el('button',undefined,'dd-day dd-l'+v.level(n));b.type='button';b.dataset.day=d;b.tabIndex=d===v.cursor?0:-1;b.setAttribute('aria-label',ddName(d)+': '+ddWords(n));ddMarked(v,b);all.push(b);
  }
  grid.append(...all);months.style.gridTemplateColumns=grid.style.gridTemplateColumns=`repeat(${col},var(--dd-cell))`;v.map.replaceChildren(months,grid);
  if(had)v.map.querySelector('[tabindex="0"]')?.focus({preventScroll:true});
}
function ddIn(v,d){return v.kind!=='home'&&(v.span===7?d>=ddFrom(v)&&d<ddAdd(ddFrom(v),7):d===v.pick)}
function ddMarked(v,b){if(ddIn(v,b.dataset.day)){b.classList.add('dd-picked');b.setAttribute('aria-pressed','true')}else{b.classList.remove('dd-picked');b.removeAttribute('aria-pressed')}}
function ddCursor(v,d){const all=[...v.map.querySelectorAll('.dd-day')];if(d===v.cursor||!all.some(b=>b.dataset.day===d))return;   // a day before the squares: they keep their tab stop
  for(const b of all)if(b.dataset.day===d||b.dataset.day===v.cursor)b.tabIndex=b.dataset.day===d?0:-1;v.cursor=d}
function ddSay(v,d){
  const c=v.counts;if(!c)return;
  if(d){v.say.textContent=ddName(d)+': '+ddWords(c.days[d])+'.';return}
  const [a,b,n]=c.totals;v.say.textContent=a+b+n?`${ddWords(c.totals)} in a year. Pick a day.`:v.who||v.what?'Nothing like that in a year.':'Nothing was saved in the last year. Save a project, and its day shows here.';
}
function ddKey(v,e){
  if(e.ctrlKey||e.metaKey||e.altKey)return;
  const by={ArrowUp:-1,ArrowDown:1,ArrowLeft:-7,ArrowRight:7,PageUp:-28,PageDown:28}[e.key];if(!by&&e.key!=='Home'&&e.key!=='End'||!v.counts)return;
  e.preventDefault();const [from,to]=ddRange(v);let d=e.key==='Home'?from:e.key==='End'?to:ddAdd(v.cursor,by);if(d<from)d=from;if(d>to)d=to;
  [...v.map.querySelectorAll('.dd-day')].find(b=>b.dataset.day===d)?.focus({preventScroll:true});
}
/* ---- the picked day or week ---- */
function ddFrom(v){return v.span===7?ddWeekFrom(v.pick,typeof weekStart==='function'?weekStart():1):v.pick}
function ddTitle(v){
  if(v.span===1){const n=v.counts&&v.pick===v.counts.today?'Today, ':'';return n+ddName(v.pick)}
  const a=ddFrom(v),b=ddAdd(a,6);return 'Week of '+new Intl.DateTimeFormat([],{timeZone:'UTC',day:'numeric',month:'long',year:'numeric'}).formatRange(ddUtc(a),ddUtc(b));   // 1.298.0: in the order the language has
}
function ddStep(v,n){return ddPick(v,ddAdd(v.pick,n*v.span))}
async function ddPick(v,day,quiet){
  if(!v.counts)return;
  const today=v.counts.today;if(day>today)day=today;v.pick=day;const seq=++v.seqB,week=v.span===7;
  v.title.textContent=ddTitle(v);v.date.value=day;v.date.max=today;v.next.disabled=ddAdd(ddFrom(v),v.span)>today;for(const [b,w] of [[v.prev,'Previous '],[v.next,'Next ']]){b.title=w+(week?'week':'day');b.setAttribute('aria-label',b.title)}
  for(const b of v.map.querySelectorAll('.dd-day'))ddMarked(v,b);ddCursor(v,day);v.got=null;v.copy.hidden=true;v.body.setAttribute('aria-busy','true');
  if(!v.body.children.length||!quiet)v.body.classList.add('dd-wait');
  let got;try{got=await api('days_look',{...ddAsk(v),date:ddFrom(v),days:v.span})}
  catch(e){if(seq===v.seqB){v.body.removeAttribute('aria-busy');v.body.classList.remove('dd-wait');const p=el('p',undefined,'note');ddWrong(v,p,week?'this week':'this day',e,()=>ddPick(v,v.pick));v.body.replaceChildren(p)}return}
  if(seq!==v.seqB)return;
  v.got=got;v.body.removeAttribute('aria-busy');v.body.classList.remove('dd-wait');v.copy.hidden=!got.projects.length;ddBody(v);
}
function ddBody(v){
  const got=v.got;
  if(!got.projects.length){
    const p=el('p',v.span===7?'Nothing happened in this week.':'Nothing happened on this day.','muted'),before=Object.keys(v.counts.days).filter(d=>d<got.date).pop();
    if(before){const b=el('button','Go to '+ddName(before,{weekday:undefined,year:undefined}),'link-button');b.type='button';b.onclick=()=>{ddPick(v,before);v.title.focus()};p.append(' ',b)}
    v.body.replaceChildren(p);return;
  }
  const note=got.deploys_from&&v.who!=='people'?[el('p','Finished deploys are kept for some days only, so older ones are missing here.','muted small-note')]:[];
  v.body.replaceChildren(...got.projects.map(p=>ddProject(v,p)),...note);
}
const ddMoney=x=>typeof fmtMoney==='function'?fmtMoney(x,{under:true}):'$'+x.toFixed(2);
function ddCost(c){if(!c)return '';const none=c.unpriced>=c.tokens&&!c.cost;return none?(c.tokens?c.tokens.toLocaleString()+' tokens, no price known':''):'About '+ddMoney(c.cost)+(c.unpriced?`, and ${c.unpriced.toLocaleString()} tokens without a price`:'')}
function ddItself(p){const out=[];if(p.own_n)out.push(countNoun(p.own_n,'save')+' by the hub');if(p.runs_n)out.push(countNoun(p.runs_n,'run')+' of repeating jobs');if(p.run_saves_n)out.push(countNoun(p.run_saves_n,'save')+' by repeating jobs');return out.join(', ')}
function ddSums(p){const out=[];if(p.saves_n)out.push(countNoun(p.saves_n,'save'));if(p.tasks_n)out.push(countNoun(p.tasks_n,'task')+' finished');if(p.deploys_n)out.push(countNoun(p.deploys_n,'deploy')+' live');if(p.sessions_n)out.push(countNoun(p.sessions_n,'session')+' ended');return out.join(', ')}
const ddBy=s=>[s.kind==='person'?s.by||'in the portal':s.by,s.on&&'on '+s.on].filter(Boolean).join(' ');
function ddWhen(at,span){return (span>1?(typeof displayFormat==='function'?displayFormat(new Date(at*1000),{weekday:'short'}):'')+' ':'')+(typeof fmtTime==='function'?fmtTime(at):'')}
const ddListed=p=>p.saves.reduce((n,s)=>n+(s.parts?s.parts.length:1),0);   // saves, where a line may stand for several
function ddParts(s,got){return partsWords(s.parts,s.of,s.over||!!got.end&&got.end*1000<=Date.now())}   // a day that is over gets no more parts
function ddProject(v,p){
  const box=el('section',undefined,'dd-project'),h=el('h4'),shut=[];
  if(p.project){const b=el('button',p.name,'link-button dd-open');b.type='button';b.onclick=run(()=>openProject(p.project));if(typeof pgBefore==='function')pgBefore(h,p.project);if(v.project)h.append(p.name);else h.append(b)}else h.append('No project');
  box.append(h,el('p',ddSums(p),'muted small-note dd-sums'));
  const part=(name,n,rows,listed=rows.length)=>{   // a list with its first lines, and the rest at a press
    if(!rows.length)return;
    const d=el('div',undefined,'dd-part'),ul=el('ul'),most=v.span>1?DD_SHOWN+4:DD_SHOWN;ul.append(...rows);d.append(el('h5',name),ul);
    if(rows.length>most+1){for(const r of rows.slice(most))r.hidden=true;const b=el('button',`Show all ${rows.length}`,'link-button');b.type='button';b.onclick=()=>{for(const r of rows)r.hidden=false;b.remove();rows[most].querySelector('button,summary')?.focus({preventScroll:true})};d.append(b)}
    if(n>listed)d.append(el('p',`${n-listed} more are not listed.`,'muted small-note'));shut.push(d);
  };
  const line=(text,small,go,label)=>{const li=el('li'),t=go?el('button',text,'link-button'):el('span',text);if(go){t.type='button';t.onclick=run(go);if(label)t.setAttribute('aria-label',label)}li.append(t);if(small)li.append(' ',el('small',small,'muted'));return li};
  part('Finished',p.tasks_n,p.tasks.map(t=>line(t.text||'A task',[t.by,ddWhen(t.at,v.span)].filter(Boolean).join(' · '),t.person?(typeof pplOpen==='function'?()=>pplOpen(t.id):null):typeof workLogTask==='function'&&(typeof portalMay!=='function'||portalMay('work_log_task'))?()=>workLogTask(t.id):null)));
  part('Went live',p.deploys.length,p.deploys.map(d=>line(`Revision ${d.revision} on ${d.on}`,[d.times>1&&d.times+' deploys',ddWhen(d.at,v.span)].filter(Boolean).join(' · '))));
  const saved=s=>line(s.text||'No summary',[ddBy(s),`revision ${s.revision}`,ddWhen(s.at,v.span)].filter(Boolean).join(' · '),s.pruned?null:()=>openProject(p.project,s.revision),s.pruned?'':(s.text||'No summary')+', revision '+s.revision);
  const inParts=s=>{   // one save made in parts: its title, and the parts at a press
    const li=el('li'),d=el('details',undefined,'again-more'),sum=el('summary'),t=el('span',s.title),ul=el('ul');
    t.append(' ',el('small',[ddBy(s),ddParts(s,v.got),ddWhen(s.at,v.span)].filter(Boolean).join(' · '),'muted'));sum.append(t);ul.append(...s.parts.map(x=>saved({...s,...x})));d.append(sum,ul);li.append(d);return li;
  };
  part('Saved',p.saves_n,p.saves.map(s=>s.parts?inParts(s):saved(s)),ddListed(p));
  part('Sessions that ended',p.sessions_n,p.sessions.map(s=>line(s.text||'No title',[s.agent,'on '+s.on,ddWhen(s.at,v.span)].join(' · '))));
  part('Kept to remember',p.memories_n+p.lessons_n,[...p.lessons.map(t=>line(t,'lesson')),...p.memories.map(t=>line(t,'memory'))]);
  box.append(...shut);const rest=[ddItself(p),ddCost(p.cost)].filter(Boolean).join('. ');if(rest)box.append(el('p',rest+'.','muted small-note dd-rest'));return box;
}
/* ---- Copy as text: Markdown of the day or the week. Words of agents are one line each, and cannot make a link or a tag of their own. ---- */
function ddPlain(s){return String(s||'').split(/\s+/).filter(Boolean).join(' ').replace(/\]\(/g,'] (').replace(/<(?=[a-z/!])/gi,'< ')}
function ddText(title,got,full){
  const out=['# '+title],day=s=>ddWhen(s.at,got.days).trim();
  for(const p of got.projects){
    out.push('','## '+(p.project?ddPlain(p.name):'No project'),'');const sums=ddSums(p),itself=ddItself(p),live=p.deploys.map(d=>`Revision ${d.revision} live on ${ddPlain(d.on)}`),more=(n,k)=>n>k?[`- and ${n-k} more`]:[];
    if(!full){
      if(sums)out.push('- '+sums);
      out.push(...p.tasks.slice(0,8).map(t=>'- Finished: '+ddPlain(t.text)),...more(p.tasks_n,8),...live.map(t=>'- '+t));
      if(!p.tasks.length)out.push(...p.saves.slice(0,3).map(s=>'- '+ddPlain(s.parts?s.title:s.text||'No summary')));
      if(!sums&&!p.tasks.length&&itself)out.push('- '+itself);if(p.memories_n+p.lessons_n)out.push('- '+countNoun(p.memories_n+p.lessons_n,'memory or lesson','memories and lessons')+' kept');
      continue;
    }
    const part=(name,rows,n,listed=rows.length)=>{if(rows.length)out.push('**'+name+'**','',...rows.map(r=>'- '+r),...more(n,listed),'')};
    part('Finished',p.tasks.map(t=>`${day(t)} ${ddPlain(t.text)}${t.by?' ('+ddPlain(t.by)+')':''}`),p.tasks_n);part('Went live',live,live.length);
    part('Saved',p.saves.map(s=>`${day(s)} ${ddPlain(s.parts?s.title:s.text||'No summary')} (${[ddPlain(ddBy(s)),s.parts?ddParts(s,got):'revision '+s.revision].filter(Boolean).join(', ')})`),p.saves_n,ddListed(p));
    part('Sessions that ended',p.sessions.map(s=>`${day(s)} ${ddPlain(s.text||'No title')} (${ddPlain(s.agent)} on ${ddPlain(s.on)})`),p.sessions_n);
    part('Kept to remember',[...p.lessons,...p.memories].map(ddPlain),p.memories_n+p.lessons_n);
    const rest=[itself,ddCost(p.cost)].filter(Boolean).join('. ');if(rest)out.push(rest+'.');while(out[out.length-1]==='')out.pop();
  }
  return out.join('\n')+'\n';
}
async function ddCopy(v,full){
  if(!v.got)return;
  const ok=await copyText(ddText(ddTitle(v).replace(/^Today, /,''),v.got,full));notice(ok?'Copied as text.':'The browser did not let this page copy.',!ok);
}
/* ---- on Projects ---- */
function ddChip(modes){   // static/js/file-explorer.js made List and Explorer
  if(!ddMay()||modes.querySelector('.dd-chip'))return;
  const b=el('button','Days','sm dd-chip');b.type='button';b.setAttribute('aria-pressed','false');b.title='What happened, day by day';modes.append(b);b.onclick=()=>ddHub(true);
  for(const x of [...modes.children])if(x!==b)x.addEventListener('click',()=>ddHub(false));
}
function ddHub(on,day){
  const modes=document.querySelector('#projects-view .fx-modes'),view=$('projects-view');if(!modes||!view)return;
  const chip=modes.querySelector('.dd-chip');ddOnHub=on;view.classList.toggle('dd-on',on);chip?.setAttribute('aria-pressed',String(on));if(!on){if(ddViews.hub)ddViews.hub.root.hidden=true;return}
  for(const x of modes.children)if(x!==chip)x.setAttribute('aria-pressed','false');
  if(!ddViews.hub){const v=ddViews.hub=ddView('hub');v.root.classList.add('panel');$('project-list').before(v.root)}
  const v=ddViews.hub;v.root.hidden=false;if(day)v.pick=day;return ddLoad(v);
}
/* From the widget, from Jump to: the page, and the day when one is named. */
async function ddOpen(day){view('projects');if(!projects.length)await refresh();if(typeof fxHubInit==='function')fxHubInit();await ddHub(true,day)}
/* ---- in a project's History ---- */
function ddProjectButton(){
  const note=$('history-note');if(!note||!ddMay())return;
  let b=$('dd-calendar');
  if(!b){b=el('button','Calendar','sm');b.type='button';b.id='dd-calendar';b.setAttribute('aria-expanded','false');b.title='What happened in this project, day by day';b.onclick=run(()=>ddProjectShow(!ddViews.project));note.before(b)}
  if(ddViews.project&&(!current||ddViews.project.project!==current.id))ddProjectShow(false);
}
function ddProjectShow(on){
  const b=$('dd-calendar');b.setAttribute('aria-expanded',String(on));
  if(!on){ddViews.project?.root.remove();delete ddViews.project;return}
  const v=ddViews.project=ddView('project',current.id);b.after(v.root);return ddLoad(v);
}
/* ---- the widget (home-days in static/js/home.js) ---- */
function ddWidget(){
  let v=ddViews.home;
  if(!v){v=ddViews.home=ddView('home');v.panel=homePanel('Day by day',()=>ddOpen(),'Open');v.panel.append(v.root)}
  if(!ddMay())v.say.textContent='Your admin role does not read this.';else if(Date.now()-v.at>DD_FRESH)ddLoad(v);
  return v.panel;
}
function ddStart(){
  const f=window.renderDetail;if(typeof f==='function')window.renderDetail=function(...a){const r=f.apply(this,a);try{ddProjectButton()}catch(e){}return r};
  if(typeof portalWho==='function')portalWho().then(()=>{const m=document.querySelector('#projects-view .fx-modes');if(m){if(ddMay())ddChip(m);else m.querySelector('.dd-chip')?.remove()}}).catch(()=>{});
  $('refresh')?.addEventListener('click',()=>{if(ddOnHub)ddLoad(ddViews.hub)});
  addEventListener('aihub-display',()=>{for(const v of Object.values(ddViews))if(v.counts&&!v.root.hidden)ddLoad(v)});   // another time zone or first day of the week
  window.jumpToExtras=window.jumpToExtras||[];
  window.jumpToExtras.push(()=>ddMay()?[{label:'Day by day: what happened',hint:'Projects',words:'days calendar yesterday last week stand-up standup timesheet lab journal activity heatmap diary report what did i do history',run:run(()=>ddOpen())}]:[]);
}
if(typeof document!=='undefined'&&typeof window!=='undefined'&&!window.ddNoStart)ddStart();
