/* The hub's search that narrows and remembers (hub 1.300.0; hubstore/find_files.py search_narrow, docs/find-and-replace.md), on Projects.
   - More filters, once something is typed: one project, the exact words (punctuation too), a kind of file, changed since. With one of them on, runSearch asks search_narrow.
   - The search is part of the page's address (#projects/find/..., static/js/route.js), so a reload and Back keep it, and the link can be shared.
   - The empty box offers your last five searches, kept in this browser under the account, and those you kept: kept with your account when its choices are synced (bfAccount of
     board-filter.js), else in this browser. */
const FD_KEPT='aihub.search.kept',FD_PAST='aihub.search.past',FD_KEPT_MOST=12,FD_PAST_MOST=5;
const FD_KINDS=[['code','Code'],['web','Web pages and styles'],['doc','Documents'],['data','Data and settings']],FD_DAYS=[['1','Since yesterday'],['7','Last 7 days'],['30','Last 30 days'],['365','Last year']];
const FD_WHERE={search_everything:'',search_context:'notes',search_files:'files'};
let fdFilter={},fdMore=false,fdKept=null,fdKeptAsked=false,fdPastTimer=0,fdDrawn='';
function fdFilterClean(f){
  const out={};
  if(typeof f.project==='string'&&f.project.trim())out.project=f.project.trim().slice(0,100);
  if(f.exact&&f.exact!=='0')out.exact='1';
  if(FD_KINDS.some(([k])=>k===f.kind))out.kind=f.kind;
  if(FD_DAYS.some(([d])=>d===String(f.days)))out.days=String(f.days);
  return out;
}
function fdNarrowMay(){return typeof portalMay!=='function'||portalMay('search_narrow')}
/** The search as it stands, as short text: what the address, the earlier searches and the kept ones hold. */
function fdText(){
  const q=$('search').value.trim().slice(0,200);if([...q].length<2)return '';
  const where=FD_WHERE[$('search-kind').value]||'';
  return new URLSearchParams({q,...(where?{in:where}:{}),...(!where&&$('search-history').checked?{older:'1'}:{}),...fdFilter}).toString();
}
function fdRead(text){const f=Object.fromEntries(new URLSearchParams(String(text||'').slice(0,1500)));return {q:String(f.q||'').slice(0,200),where:Object.keys(FD_WHERE).find(k=>FD_WHERE[k]===(f.in||''))||'search_everything',older:f.older==='1',filter:fdFilterClean(f)}}
function fdHash(){const t=$('search')?fdText():'';return t?'#projects/find/'+encodeURIComponent(t):''}
function fdSet(text){const s=fdRead(text);$('search').value=s.q;$('search-kind').value=s.where;$('search-history').checked=s.older;$('search-history-row').hidden=s.where!=='search_everything';fdFilter=fdNarrowMay()?s.filter:{}}
/** An address (route.js), a kept search or an earlier one. An empty one is Projects before you searched. */
function fdGo(text){
  if(!text&&!fdText())return false;
  view('projects');fdSet(text);if(!text)clearSearch();fdDraw();fdRouteSoon();
  if(text)run(()=>runSearch(true))();
  return true;
}
function fdRouteNow(){if(typeof routeWrite==='function'&&currentView==='projects')routeWrite('replace')}
let fdRouteTimer=0;
function fdRouteSoon(){clearTimeout(fdRouteTimer);fdRouteTimer=setTimeout(fdRouteNow,50)}
/* ---- runSearch of projects.js asks these ---- */
function fdSearching(q,live){   // a search begins: live, while you type, or for Search and Enter
  fdDraw();fdRouteSoon();clearTimeout(fdPastTimer);if(q)fdPastTimer=setTimeout(fdPastAdd,live?3000:0);
}
function fdAsk(kind,q,older){   // null: no filter is on, so the search is the one it always was
  if(!Object.keys(fdFilter).length)return null;
  const f=fdFilter,exts=f.kind?FX_KINDS[f.kind].map(x=>x.split(' ')[0]):[];
  return api('search_narrow',{query:q,project_id:f.project||'',exact:!!f.exact,exts,days:+(f.days||0),top:40,history:!!older,...(kind==='search_everything'?{}:{kinds:[kind==='search_files'?'files':'notes']})});
}
function fdSaid(res){   // how far the files were read, for the line over the results
  const x=res.files;if(!x||!x.full)return '';
  return x.full==='time'?` · Looked through ${x.looked.toLocaleString()} files, then time was up: pick a project to see the rest`:` · The first ${res.counts.files} files: pick a project or add a word`;
}
function fdNone(){   // nothing found while filters are on
  if(!Object.keys(fdFilter).length)return [];
  const p=el('p',undefined,'small-note search-ask'),b=el('button','Search without filters','sm');b.type='button';b.onclick=()=>{fdFilter={};fdDraw();run(()=>runSearch(true))()};
  p.append(b);return [p];
}
/* ---- earlier searches and kept ones ---- */
function fdPast(){const v=prefGet(FD_PAST,[]);return (Array.isArray(v)?v:[]).filter(x=>typeof x==='string'&&fdRead(x).q).slice(0,FD_PAST_MOST)}
function fdPastAdd(){
  clearTimeout(fdPastTimer);const t=fdText();if(!t||!fdKnowWho())return;
  const q=fdRead(t).q.toLowerCase(),rest=x=>{const p=new URLSearchParams(x);p.delete('q');return p.toString()};
  const list=fdPast().filter((x,i)=>x!==t&&!(i===0&&rest(x)===rest(t)&&q.startsWith(fdRead(x).q.toLowerCase())));   // the start of the same words, typed on: one search
  prefSet(FD_PAST,[t,...list].slice(0,FD_PAST_MOST));
}
function fdDescribe(text){
  const s=fdRead(text),f=s.filter,name=f.project?((typeof projects==='object'&&projects||[]).find(p=>p.id===f.project)||{}).name||'one project':'',find=(l,k)=>(l.find(x=>x[0]===k)||[])[1];
  return [s.q,f.exact&&'exact words',name,find(FD_KINDS,f.kind),find(FD_DAYS,f.days),s.where==='search_files'?'files':s.where==='search_context'?'checkpoint notes':'',s.older&&'older revisions'].filter(Boolean).join(' · ');
}
function fdKeptClean(v){
  if(typeof v==='string')try{v=JSON.parse(v)}catch(e){v=[]}
  return (Array.isArray(v)?v:[]).filter(x=>x&&typeof x.n==='string'&&x.n.trim()&&typeof x.f==='string'&&fdRead(x.f).q).slice(0,FD_KEPT_MOST).map(x=>({n:[...x.n.trim()].slice(0,40).join(''),f:x.f.slice(0,600)}));
}
async function fdKeptLoad(){
  fdKept=fdKeptClean(prefGet(FD_KEPT,[]));
  const got=typeof bfAccount==='function'?await bfAccount():null;if(got&&got[FD_KEPT]!==undefined){fdKept=fdKeptClean(got[FD_KEPT]);prefSet(FD_KEPT,fdKept)}
  fdDrawn='';fdDraw();
}
async function fdKeep(change){   // read again first: another device may have kept one
  const got=typeof bfAccount==='function'?await bfAccount():null,next=change(got&&got[FD_KEPT]!==undefined?fdKeptClean(got[FD_KEPT]):fdKept||[]),text=JSON.stringify(next);
  if(next.length>FD_KEPT_MOST)throw Error('You kept '+FD_KEPT_MOST+' searches, which is the most there can be: forget one first.');
  if(text.length>2000)throw Error('Your kept searches take too much room together: forget one, or use a shorter name.');
  if(got)await bfAccount({[FD_KEPT]:text});
  prefSet(FD_KEPT,next);fdKept=next;fdDrawn='';fdDraw();return !!got;
}
async function fdKeepNow(){
  const f=fdText();if(!f)return;
  const name=await askText({title:'Keep this search',label:'Name',value:[...fdDescribe(f)].slice(0,40).join(''),hint:'It waits under the empty search box and in Jump to. A name you already use is replaced.',maxlength:40,required:true,yes:'Keep it'});
  if(name===null||!name.trim())return;
  const n=name.trim(),synced=await fdKeep(l=>[...l.filter(x=>x.n.toLowerCase()!==n.toLowerCase()),{n,f}]);
  notice(`"${n}" is kept${synced?' with your account':' in this browser'}.`);
}
async function fdForget(){
  const f=fdText(),x=(fdKept||[]).find(y=>y.f===f);if(!x)return;
  await fdKeep(l=>l.filter(y=>y.n!==x.n));
  notice(`"${x.n}" is not kept any more.`,false,{ms:10000,action:{label:'Undo',run:()=>fdKeep(l=>[...l.filter(y=>y.n!==x.n),x])}});
}
/* ---- under the box ---- */
function fdBar(){
  let bar=$('fd-bar');if(bar)return bar;
  const box=$('search')&&$('search').closest('.toolbar');if(!box)return null;
  bar=el('div',undefined,'fd-bar');bar.id='fd-bar';bar.hidden=true;
  const more=el('button','More filters','chip'),picks=el('div',undefined,'fd-picks'),keep=el('button','Keep this search','sm ghost');
  more.type=keep.type='button';more.id='fd-more';picks.id='fd-picks';keep.id='fd-keep';more.setAttribute('aria-controls','fd-picks');more.onclick=()=>{fdMore=!fdMore;fdDraw()};
  keep.onclick=busyHandler(keep,()=>(fdKept||[]).some(x=>x.f===fdText())?fdForget():fdKeepNow());
  const turn=(key,v)=>{fdFilter=fdFilterClean({...fdFilter,[key]:v});fdDraw();if($('search').value.trim())return runSearch(true)};
  const pick=(key,any,name,list)=>{const s=el('select');s.id='fd-pick-'+key;s.dataset.key=key;s.setAttribute('aria-label',name);s.append(new Option(any,''),...list.map(([v,t])=>new Option(t,v)));s.onchange=run(()=>turn(key,s.value));return s};
  const exact=el('button','Exact words','chip');exact.type='button';exact.id='fd-exact';exact.title='Find it as it is typed, with punctuation and parts of words';exact.onclick=run(()=>turn('exact',fdFilter.exact?'':'1'));
  picks.append(pick('project','Any project','Project',[]),exact,pick('kind','Any kind of file','Kind of file',FD_KINDS),pick('days','Any time','Changed since',FD_DAYS));
  const past=el('div',undefined,'fd-past');past.id='fd-past';past.hidden=true;past.setAttribute('role','group');past.setAttribute('aria-label','Kept and earlier searches');
  past.addEventListener('pointerdown',e=>e.preventDefault());   // the box keeps the focus, so the list is still there when the press ends
  bar.append(more,keep,picks);box.append(bar);box.querySelector('.search-row').after(past);
  $('search').addEventListener('input',()=>{fdDraw();fdRouteSoon()});
  $('search').addEventListener('focus',fdDraw);box.addEventListener('focusout',()=>setTimeout(fdDraw,150));
  $('search-results').addEventListener('click',e=>{if(e.target.closest&&e.target.closest('button'))fdPastAdd()},true);
  return bar;
}
function fdKnowWho(){return typeof portalWhoData==='undefined'||!!portalWhoData}   // until then nothing is read or kept: it would be under nobody's name
function fdDraw(){
  const bar=fdBar();if(!bar)return;if(!fdKeptAsked&&fdKnowWho()){fdKeptAsked=true;fdKeptLoad().catch(()=>{})}
  const f=fdFilter,q=$('search').value.trim(),on=Object.keys(f).length>0,open=on||fdMore,box=bar.closest('.toolbar'),may=fdNarrowMay(),text=fdText();
  bar.hidden=[...q].length<2;$('fd-more').hidden=!may||on;$('fd-more').setAttribute('aria-expanded',String(open));$('fd-picks').hidden=!may||!open;
  const list=(typeof projects==='object'&&projects||[]).map(p=>[p.id,p.name+(p.archived?' (archived)':'')]).sort((a,b)=>a[1].localeCompare(b[1])),s=$('fd-pick-project');
  if(f.project&&!list.some(p=>p[0]===f.project))list.push([f.project,'Another project']);
  const rows=JSON.stringify(list);if(s._rows!==rows){s._rows=rows;s.replaceChildren(s.children[0],...list.map(([v,t])=>new Option(t,v)))}
  for(const n of $('fd-picks').querySelectorAll('select')){if(n.value!==(f[n.dataset.key]||''))n.value=f[n.dataset.key]||'';n.classList.toggle('fd-set',!!f[n.dataset.key])}
  $('fd-exact').setAttribute('aria-pressed',String(!!f.exact));
  $('fd-keep').hidden=!text||!fdKept;$('fd-keep').textContent=(fdKept||[]).some(x=>x.f===text)?'Forget this search':'Keep this search';
  const past=$('fd-past'),show=!q&&!!document.activeElement&&box.contains(document.activeElement),want=JSON.stringify([fdKept,show&&fdPast()]);
  past.hidden=!show||!((fdKept||[]).length||fdPast().length);if(past.hidden||fdDrawn===want)return;
  fdDrawn=want;
  const group=(name,rows,extra)=>{
    if(!rows.length)return [];
    const n=el('div',undefined,'fd-past-row');n.append(el('span',name,'muted small-note'),...rows.map(([t,go])=>{const b=el('button',t,'chip');b.type='button';b.onclick=()=>{fdGo(go);$('search').focus()};return b}),...(extra?[extra]:[]));return [n];
  };
  const clear=el('button','Clear','sm ghost');clear.type='button';clear.setAttribute('aria-label','Clear earlier searches');clear.onclick=()=>{const was=fdPast();prefSet(FD_PAST,[]);fdDraw();notice('Earlier searches are gone.',false,{ms:10000,action:{label:'Undo',run:()=>{prefSet(FD_PAST,was);fdDraw()}}})};
  past.replaceChildren(...group('Kept',(fdKept||[]).map(x=>[x.n,x.f])),...group('Earlier',fdPast().map(x=>[fdDescribe(x),x]),clear));
}
window.jumpToExtras=window.jumpToExtras||[];
window.jumpToExtras.push(()=>(fdKept||(fdKnowWho()?fdKeptClean(prefGet(FD_KEPT,[])):[])).map(x=>({label:'Search: '+x.n,hint:'Projects',words:'kept saved search '+fdDescribe(x.f),run:()=>fdGo(x.f)})));
if($('search'))fdBar();
if(typeof window.renderProjects==='function'){const was=window.renderProjects;window.renderProjects=function(...a){const r=was.apply(this,a);if($('search').value||Object.keys(fdFilter).length)fdDraw();return r}}   // the names of the projects to pick from are there now
