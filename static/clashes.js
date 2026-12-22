/* Clash screen (static/clashes.html, hub 1.96.0; the server side is hubstore/clashes.py, docs/clashes.md). Lists the clashes waiting to be
   settled, and opens one (#<id>) file by file: a region both sides changed shows the project's version and the incoming one side by side, with
   the base before either behind a fold. Each region is kept as the project's side, the incoming side, both (either order) or your own text;
   a binary or deleted file is kept whole. Land it calls approval_approve (a fresh sign-in, like every approval) and lands it under the name of
   the agent that made it; Drop it calls approval_decline. Classic script, no inline code (strict CSP); every text from the server goes in with
   textContent. With ?me=1 (from a project maintainer's own page, /me, when the owner lets maintainers decide) it uses the me_ operations: the
   clashes in the projects they maintain, never their own. */
(()=>{
const ME=new URLSearchParams(location.search).get('me')==='1';
const $=id=>document.getElementById(id);
const el=(tag,text,cls)=>{const n=document.createElement(tag);if(text!=null)n.textContent=text;if(cls)n.className=cls;return n};
const note=(t,bad)=>{const n=$('note');n.textContent=t;n.className=t?(bad?'err':'ok'):''};
const pill=(t,tone)=>el('span',t,'pill pill-'+(tone||'neutral'));
const ago=t=>{if(!t)return '';const s=Math.max(0,Date.now()/1000-t);return s<90?'just now':s<5400?Math.round(s/60)+' minutes ago':s<129600?Math.round(s/3600)+' hours ago':Math.round(s/86400)+' days ago'};
const plural=(n,w)=>n+' '+w+(n===1?'':'s');
const current=()=>{const h=location.hash.slice(1);return /^[0-9a-f]{6,40}$/.test(h)?h:''};
const back=()=>encodeURIComponent(location.pathname+location.hash);
const safeUrl=u=>{
 if(typeof u!=='string'||!u)return '';
 try{const p=new URL(u,location.href);if(p.origin===location.origin&&(p.protocol==='http:'||p.protocol==='https:'))return p.pathname+p.search}catch(e){}
 return '';
};
const signinUrl=(stepup,url)=>{
 const u=stepup?safeUrl(url):'';
 if(u)return u+(u.includes('?')?'&':'?')+'next='+back();
 return '../oauth/portal?'+(stepup?'stepup=1&':'')+'next='+back();
};
function stepupBanner(on,url){$('stepup-link').href=signinUrl(true,url);$('stepup').hidden=!on;if(on)$('stepup').scrollIntoView({block:'nearest'})}
async function api(op,args={}){
 const r=await fetch('../api/rpc',{method:'POST',headers:{'Content-Type':'application/json','X-AI-Request':'1'},body:JSON.stringify({op,args})});
 const d=await r.json().catch(()=>({}));
 if(r.status===401&&d.error==='Authentication required'){location.assign(signinUrl(false));throw Error('Signing in again...')}
 if(r.status===403&&d.stepup){stepupBanner(true,d.url);throw Error('Confirm it is you first (the button at the top), then press Land it again.')}
 if(!r.ok)throw Error(d.error||'Request failed');
 return d;
}
const run=f=>async e=>{
 const btn=e&&e.currentTarget&&e.currentTarget.tagName==='BUTTON'?e.currentTarget:null;
 if(btn){btn.disabled=true;btn.setAttribute('aria-busy','true')}
 try{note('');await f()}catch(x){note(x.message||String(x),true)}
 finally{if(btn){btn.disabled=false;btn.removeAttribute('aria-busy')}}
};
const OP=ME?{get:'me_clash_get',pick:'me_clash_pick'}:{get:'clash_get',pick:'clash_pick'};
const decide=(id,yes)=>ME?api('me_approval_decide',{id:'clash:'+id,decision:yes?'approve':'decline'}):api(yes?'approval_approve':'approval_decline',{id:'clash:'+id});
async function listOpen(){
 if(!ME)return api('clashes_list',{state:'open'});
 const d=await api('me_approvals');
 if(d.allowed===false)return {clashes:[],why:d.why||'You decide nothing on this hub.'};
 return {clashes:(d.waiting||[]).filter(i=>i.kind==='clash').map(i=>({id:i.id,summary:i.title,files:i.files,project_name:i.project_name,asked_by:i.asked_by,source:i.source,created:i.at}))};
}
const button=(text,cls,onclick)=>{const b=el('button',text,cls||'sm');b.type='button';if(onclick)b.onclick=run(onclick);return b};

// ---- the list ------------------------------------------------------------------------------------------------------------------------
async function showList(){
 $('cl-detail').hidden=true;$('cl-list').hidden=false;$('cl-all').hidden=true;
 const d=await listOpen();
 const rows=$('cl-rows');rows.replaceChildren();
 $('cl-list-text').textContent=d.why?d.why:d.settings&&d.settings.clashes==='off'?'Keeping clashes is off on this hub (Settings, Teamwork): a save that clashes is refused and not kept.':
  d.clashes.length?`Oldest first. A clash waits ${d.settings?d.settings.clash_days:14} days, then expires; an agent that redoes its change itself drops its own.`:'Nothing waits: no save has clashed, or every clash was settled.';
 for(const x of d.clashes){
  const row=el('div',undefined,'token-row'),info=el('span',undefined,'row-info'),head=el('span',undefined,'row-title'),act=el('span',undefined,'row-actions');
  head.append(pill(plural(x.files,'file'),'warn'),' ',el('strong',x.summary||'A save'));
  info.append(head,el('small',[x.project_name,x.asked_by?'saved by '+x.asked_by:'',x.source==='change'?'an approved proposed change':'',ago(x.created)].filter(Boolean).join(' · '),'muted'));
  const open=el('a','Open','button sm');open.href='#'+x.id.slice(6);act.append(open);
  row.append(info,act);rows.append(row);
 }
}

// ---- one clash ---------------------------------------------------------------------------------------------------------------------
const SIDE={text:'',deleted:'Deleted on this side',binary:'Binary file',large:'Too large to show here'};
function codeBox(title,text,picked,kind){
 const box=el('div',undefined,'cl-side'+(picked?' picked':'')),head=el('header');
 head.append(el('span',title));if(picked)head.append(pill('Kept','success'));
 const pre=el('pre',undefined,'cl-code');
 if(kind&&kind!=='text'){pre.textContent=SIDE[kind]||kind;pre.classList.add('empty')}
 else if(text===''){pre.textContent='(nothing: these lines are removed on this side)';pre.classList.add('empty')}
 else pre.textContent=text;
 box.append(head,pre);return box;
}
function choice(id,path,region,keep,label,pickedNow){
 const b=button(label,'sm'+(pickedNow?'':' ghost'),async()=>{await pickAndShow(id,{path,keep,...(region==null?{}:{region})})});
 b.setAttribute('aria-pressed',pickedNow?'true':'false');return b;
}
async function pickAndShow(id,args){const d=await api(OP.pick,{id:'clash:'+id,...args});paint(id,d)}
const KEEP_WORD={project:"The project's side",incoming:'The incoming side',both:"Both, the project's first",both_incoming_first:'Both, the incoming first'};
function regionBox(id,f,reg){
 const box=el('div',undefined,'cl-region'),head=el('div',undefined,'cl-region-head');
 const [a,b]=reg.lines;head.append(el('strong',b<a?`New lines after line ${a-1}`:a===b?`Line ${a}`:`Lines ${a} to ${b}`),el('span',' of the base','muted'));
 const p=reg.pick;
 if(p)head.append(pill('Kept: '+(typeof p==='object'?'your own text':KEEP_WORD[p]),'success'));else head.append(pill('Pick one','warn'));
 const sides=el('div',undefined,'cl-sides');
 sides.append(codeBox("The project's version now",reg.project,p==='project'||p==='both'||p==='both_incoming_first'),codeBox('Incoming: '+(f.who||'the kept save'),reg.incoming,p==='incoming'||p==='both'||p==='both_incoming_first'));
 const base=el('details',undefined,'cl-base');base.append(el('summary','What it was before either change'),codeBox('Base',reg.base,false));
 const row=el('div',undefined,'cl-choices');
 for(const k of ['project','incoming','both','both_incoming_first'])row.append(choice(id,f.path,reg.region,k,KEEP_WORD[k],p===k));
 const own=el('div',undefined,'cl-own');own.hidden=!(p&&typeof p==='object');
 const area=el('textarea');area.setAttribute('aria-label','Your own text for these lines');area.value=p&&typeof p==='object'?p.text:reg.project;
 const save=button('Keep my text','sm primary',async()=>{await pickAndShow(id,{path:f.path,region:reg.region,keep:'text',text:area.value})});
 own.append(area,el('div',undefined,'actions start'));own.lastChild.append(save);
 const write=button('Write my own','sm'+(p&&typeof p==='object'?'':' ghost'));write.setAttribute('aria-pressed',p&&typeof p==='object'?'true':'false');
 write.onclick=()=>{own.hidden=!own.hidden;if(!own.hidden)area.focus()};
 row.append(write);
 box.append(head,sides,base,row,own);return box;
}
const STATUS={clean:['Goes in as kept','success','Nobody else changed this file since the agent read it.'],same:['Same on both sides','neutral','Both made the same change.'],
 merges:['Merges by itself','info','Both changed it, on different lines: both changes are kept.'],clash:['Clash','danger',''],whole:['Pick a side','warn','One side is binary, deleted or too large to merge line by line: keep one of them whole.']};
function fileBox(id,f){
 const box=el('section',undefined,'panel'),head=el('div',undefined,'cl-file-head'),[word,tone,text]=STATUS[f.status]||[f.status,'neutral',''];
 head.append(el('h3',f.path),pill(word,tone));box.append(head);
 if(text)box.append(el('p',text,'muted'));
 if(f.picks_dropped)box.append(el('p','The project changed this file again since your picks, so pick again.','muted'));
 if(f.status==='clash'){
  const all=el('div',undefined,'cl-choices');all.append(el('span','Every part of this file:','muted'));
  for(const k of ['project','incoming'])all.append(choice(id,f.path,null,k,KEEP_WORD[k],false));
  box.append(all);
  for(const reg of f.regions)box.append(regionBox(id,f,reg));
 }
 if(f.status==='whole'){
  const sides=el('div',undefined,'cl-sides');
  sides.append(codeBox("The project's version now",f.project_text,f.pick==='project',f.project_side),codeBox('Incoming',f.incoming_text,f.pick==='incoming',f.incoming_side));
  const row=el('div',undefined,'cl-choices');
  for(const k of ['project','incoming'])row.append(choice(id,f.path,null,k,KEEP_WORD[k],f.pick===k));
  box.append(sides,row);
 }
 return box;
}
function paint(id,d){
 $('cl-project').textContent=(d.project_name||d.project).toUpperCase();
 $('cl-title').textContent=d.summary||'A save';
 $('cl-facts').textContent=[d.asked_by?'Saved by '+d.asked_by+(d.session?' (session '+d.session+')':''):'',d.source==='change'?'an approved proposed change':'',
  `made on revision ${d.base_revision}; the project is at revision ${d.latest} now`,ago(d.created)].filter(Boolean).join(' · ')+'.';
 $('cl-why').textContent=d.prompt||'';$('cl-why-box').hidden=!d.prompt;
 const total=d.files.reduce((n,f)=>n+(f.status==='clash'?f.regions.length:f.status==='whole'?1:0),0),done=total-d.open;
 $('cl-bar').className='w'+(total?Math.round(done/total*10)*10:100);
 $('cl-left').textContent=d.ready?'Every choice is made. Land it to save the result as a new revision.':`${plural(d.open,'choice')} still to make, of ${total}.`;
 $('cl-land').disabled=!d.ready;
 for(const f of d.files)f.who=d.asked_by;
 $('cl-files').replaceChildren(...d.files.map(f=>fileBox(id,f)));
}
async function showOne(id){
 $('cl-list').hidden=true;$('cl-detail').hidden=false;$('cl-all').hidden=false;
 const d=await api(OP.get,{id:'clash:'+id});
 if(!['open','landing'].includes(d.state)){$('cl-files').replaceChildren();$('cl-title').textContent=d.summary||'A save';$('cl-left').textContent='';
  $('cl-facts').textContent=`This clash is ${d.state}`+(d.revision?` (revision ${d.revision})`:'')+(d.decided_by?` by ${d.decided_by}`:'')+'.';$('cl-land').disabled=true;$('cl-drop').disabled=true;return}
 $('cl-drop').disabled=false;paint(id,d);
}
$('cl-land').onclick=run(async()=>{
 const id=current();if(!id)return;
 if(!await askYesNo({title:'Land the result as a new revision?',text:'It is saved under the name of the agent that made the clash, and the project\'s deploy rules apply.',yes:'Land it'}))return;
 const d=await decide(id,true),said=d.revision?`Landed as revision ${d.revision}.`:'Landed: the project already had it, so nothing changed.';stepupBanner(false);
 if(ME){flash=said;location.hash='';return}   // a maintainer reads only clashes that still wait
 note(said);await showOne(id);
});
$('cl-drop').onclick=run(async()=>{
 const id=current();if(!id)return;
 if(!await askYesNo({title:'Drop this clash?',text:'The incoming change is not saved, and the agent sees it was dropped.',yes:'Drop clash',danger:true}))return;
 await decide(id,false);flash='Dropped.';location.hash='';
});
$('cl-all').onclick=e=>{e.preventDefault();location.hash=''};
async function route(){try{const id=current();if(id)await showOne(id);else await showList()}catch(x){note(x.message||String(x),true)}}
let flash='';   // what to say once the page moved back to the list
addEventListener('hashchange',()=>{note(flash);flash='';route()});
if(ME){$('cl-back').href='../me';$('cl-back').textContent='← Back to your page'}
if(new URLSearchParams(location.search).get('stepup')==='done')note('Signed in again: press Land it once more.');
route();
})();
