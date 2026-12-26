/* Files, like on your own computer (hub 1.299.0; docs/file-editor.md "Rename, move, copy and remove", hubstore/file_moves.py, hubweb/manage_ops.py).
   - Each file and folder in a project's Files (List and Explorer) and in the Projects page's Explorer has one quiet More: Rename, Move to, Make a copy, Remove.
     An open file has the same. F2 and Delete do it from the keyboard. Select, in the bar, takes several. They show only where your saves go in and
     the latest revision is open.
   - One question says before anything happens what goes where, how many files, what is in the way and which files name it (never changed by themselves).
   - Every action is ONE ordinary save (patch_files with hash and delete edits: nothing is sent again), on exactly the latest revision. When somebody saved
     meanwhile it is made again on top, unless one of these very files changed: then nothing is saved and the question says which. Undo is a save as well.
   - The explorer comes back to the folder and file you had open, in this browser. The large file pop-up goes on to the next file of the folder, and a picture
     shows at its real size when pressed.
   Names are untrusted: text nodes only. Every top-level name starts with fm. */
const FM_EDITS=500,FM_KEEP='aihub.files.at',FM_KEEP_MAX=60,FM_FOLDERS=300,FM_TEXTS=100,FM_TRIES=4,FM_NAMES=50;
const fmHas=(o,k)=>Object.prototype.hasOwnProperty.call(o,k);
function fmBase(p){const t=p.replace(/\/$/,'');return t.slice(t.lastIndexOf('/')+1)}
function fmDir(p){const t=p.replace(/\/$/,'');return t.slice(0,t.lastIndexOf('/')+1)}
function fmFiles(n){return n===1?'1 file':n.toLocaleString()+' files'}
function fmWhere(dir){return dir||'the top folder'}
/* ---- What an action would do: no page, no hub (portal_tests/file_manage_test.js) ---- */
/** The files that chosen files and folders (ending in /) stand for, in the order of the manifest. */
function fmExpand(paths,manifest){
  const files=new Set(paths.filter(p=>!p.endsWith('/'))),dirs=paths.filter(p=>p.endsWith('/'));
  return Object.keys(manifest).filter(p=>files.has(p)||dirs.some(d=>p.startsWith(d)));
}
/** Where everything goes: [[from, to]]. to: for rename and copy the new path of the one thing chosen, for move the folder ('' or ending in /). */
function fmPairs(kind,paths,to,manifest){
  const out=[],top=paths.filter(p=>!paths.some(d=>d!==p&&d.endsWith('/')&&p.startsWith(d)));
  for(const p of top)for(const f of fmExpand([p],manifest)){
    if(kind==='remove'){out.push([f,null]);continue}
    const base=kind==='move'?to+fmBase(p)+(p.endsWith('/')?'/':''):to;
    out.push([f,p.endsWith('/')?base+f.slice(p.length):base]);
  }
  return out;
}
function fmFold(s){return (s.normalize?s.normalize('NFC'):s).toLowerCase()}
/** What stands in the project by the name a Windows or Mac computer sees: {taken: files, dirs: folders}. */
function fmNames(manifest){
  const taken=new Map(),dirs=new Map();
  for(const p of Object.keys(manifest)){taken.set(fmFold(p),p);const parts=p.split('/');for(let i=1;i<parts.length;i++){const d=parts.slice(0,i).join('/');dirs.set(fmFold(d),d)}}
  return {taken,dirs};
}
/** Why a file cannot be called b there, or ''. Also asked by New file (static/js/file-editor.js, 1.307.0). own: the file's name now, when it has one. */
function fmNameWhy(b,manifest,{taken,dirs}=fmNames(manifest),own=null,next='Choose another name.'){
  const bad=typeof duPathProblem==='function'?duPathProblem(b):'';if(bad)return bad;
  if(/[\x00-\x1f\x7f]/.test(b)||b.split('/').some(x=>x!==x.trim()))return 'A name cannot begin or end with a space.';
  if(fmHas(manifest,b))return `${b} is already there. ${next}`;
  const low=fmFold(b);
  if(own!==null&&low===fmFold(own))return 'Only capital letters would change. Windows and Mac computers take that for the same name, so choose one that differs more.';
  if(taken.has(low))return `${taken.get(low)} is already there, and only its capital letters differ. Windows and Mac computers cannot keep both.`;
  if(dirs.has(low))return `There is a folder with this name already: ${dirs.get(low)}/.`;
  const parts=b.split('/');
  for(let i=1;i<parts.length;i++){
    const d=parts.slice(0,i).join('/'),l=fmFold(d);
    if(taken.has(l))return `${taken.get(l)} is a file, so nothing can go inside it.`;
    if(dirs.has(l)&&dirs.get(l)!==d)return `The folder ${dirs.get(l)}/ is there already, and only its capital letters differ. Write it the same way.`;
  }
  return '';
}
/** The edits of one save, or why it cannot be: {edits, files, problem, same}. same: nothing would change, so the person has not said anything yet. */
function fmPlan(kind,paths,to,o){
  const {manifest,sizes={},limits={}}=o,no=(problem,same)=>({edits:[],files:0,problem,same:!!same}),into=kind==='move';
  let pairs=fmPairs(kind,paths,to,manifest);
  const gone=paths.find(p=>!p.endsWith('/')&&!fmHas(manifest,p))||paths.find(p=>p.endsWith('/')&&!fmExpand([p],manifest).length);
  if(gone||!pairs.length)return no(`${gone||'What you chose'} is not in the project any more.`);
  if(kind==='remove')return {edits:pairs.map(([from])=>({path:from,delete:true})),files:pairs.length,pairs,problem:pairs.length>FM_EDITS?fmMany(pairs.length,FM_EDITS):''};
  const folder=paths.find(p=>p.endsWith('/')&&(into?to.startsWith(p):kind==='rename'?to.startsWith(p)&&to!==p:to.startsWith(p)));
  if(folder)return no('A folder cannot go inside itself.');
  const still=pairs.length;pairs=pairs.filter(([a,b])=>a!==b);
  if(!pairs.length)return no(into?(still===1?'It is':'They are')+' in that folder already.':'That is its name already.',true);
  const names=fmNames(manifest),goes=new Set();
  for(const [from,b] of pairs){
    const bad=fmNameWhy(b,manifest,names,from,into?'Rename one of them first.':undefined),low=fmFold(b);if(bad)return no(bad);
    if(goes.has(low))return no(`Two of these files are called ${fmBase(b)}. Move them one after the other, or rename one first.`);
    goes.add(low);
  }
  const move=kind!=='copy',most=move?FM_EDITS/2:FM_EDITS;
  if(pairs.length>most)return no(fmMany(pairs.length,most));
  const seen=new Set(pairs.map(([a])=>manifest[a])),bytes=[...new Map(pairs.map(([a])=>[manifest[a],sizes[a]||0])).values()].reduce((a,b)=>a+b,0);
  if(limits.file!=null){const big=pairs.find(([a])=>(sizes[a]||0)>limits.file);if(big)return no(`${big[0]} is larger than this hub takes in one save (${fmtBytes(limits.file)}), so it cannot be ${move?'moved':'copied'} from here.`)}
  if(limits.save!=null&&bytes>limits.save)return no(`Together these are ${fmtBytes(bytes)}, and one save holds ${fmtBytes(limits.save)}. Take fewer at a time.`);
  if(!move&&limits.files!=null&&Object.keys(manifest).length+pairs.length>limits.files)return no(`A project holds at most ${limits.files.toLocaleString()} files.`);
  return {edits:[...pairs.map(([a,b])=>({path:b,hash:manifest[a]})),...(move?pairs.map(([a])=>({path:a,delete:true})):[])],files:pairs.length,pairs,problem:'',left:still-pairs.length,blobs:seen.size};
}
function fmMany(n,most){return `These are ${fmFiles(n)}, and one save takes ${most.toLocaleString()} here. Take fewer at a time.`}
/** Undo of a plan: the save the other way, or null when the files are no longer as it left them. manifest: as it is now, was: as it was before. */
function fmBack(kind,pairs,was,manifest){
  const edits=[];
  for(const [a,b] of pairs){
    if(b!==null&&manifest[b]!==was[a])return null;
    if(kind!=='copy'){if(fmHas(manifest,a))return null;edits.push({path:a,hash:was[a]})}
  }
  return [...edits,...pairs.filter(p=>p[1]!==null).map(([,b])=>({path:b,delete:true}))];
}
/** What the save says it did; its first part is what the message says. */
function fmSummary(kind,paths,to,plan){
  const one=paths.length===1,what=one?paths[0]:fmFiles(plan.files),n=one&&paths[0].endsWith('/')?` (${fmFiles(plan.files)})`:'';
  const text=kind==='rename'?`Renamed ${what} to ${to}${n}`:kind==='move'?`Moved ${what} to ${fmWhere(to)}${n}`:kind==='copy'?`Copied ${what} to ${to}${n}`:`Removed ${what}${n}`;
  return [...text].slice(0,300).join('');
}
/** A free name for a copy, beside the original. */
function fmCopyName(path,manifest){
  const dir=path.endsWith('/'),base=fmBase(path),dot=dir?-1:base.lastIndexOf('.'),stem=dot>0?base.slice(0,dot):base,ext=dot>0?base.slice(dot):'',low=new Set(Object.keys(manifest).flatMap(p=>{const parts=p.split('/');return parts.map((x,i)=>fmFold(parts.slice(0,i+1).join('/')))}));
  for(let i=1;;i++){const p=fmDir(path)+stem+'-copy'+(i>1?'-'+i:'')+ext;if(!low.has(fmFold(p)))return p}
}
/** Which of these files are not as the person saw them: seen and now are path -> hash; a folder counts with everything in it. */
function fmChanged(paths,seen,now){
  const all=new Set([...fmExpand(paths,seen),...fmExpand(paths,now)]);
  return [...all].filter(p=>seen[p]!==now[p]);
}
function fmId(){const a=new Uint8Array(8);crypto.getRandomValues(a);return 'portal-files-'+[...a].map(b=>b.toString(16).padStart(2,'0')).join('')}
/* ---- Asking and saving ---- */
async function fmNow(id){   // the project as it is this moment
  const p=await api('get_project',{project_id:id,history:false}),s=await api('file_sizes',{project_id:id,revision:p.revision}).catch(()=>({}));
  return {id,name:p.name,revision:p.revision,manifest:p.manifest||{},sizes:s.sizes||{},limits:p.upload_limits||{}};
}
/** Only the chosen files' part of what the page shows, with the hashes it shows. */
function fmSeen(paths,manifest){return Object.fromEntries(fmExpand(paths,manifest).map(p=>[p,manifest[p]]))}
async function fmPush(id,base,edits,summary,event){
  const args={project_id:id,base_revision:base,summary,edits,device:'Portal',event_id:event};
  try{return await api('patch_files',args)}catch(e){if(!e||!e.unreachable)throw e;await new Promise(y=>setTimeout(y,1500));return api('patch_files',args)}   // the answer was lost, perhaps: the same id is not saved twice
}
async function fmTexts(now,plan){   // a change that waits for a yes takes text, no hashes
  const out=plan.edits.filter(e=>e.delete);const adds=plan.edits.filter(e=>e.hash),from=new Map(plan.pairs.map(([a,b])=>[b,a]));
  if(adds.length>FM_TEXTS)throw Error(`Your changes here wait for a yes, and one of those takes ${FM_TEXTS} files. Take fewer at a time.`);
  for(const e of adds){
    const r=await api('read_file',{project_id:now.id,path:from.get(e.path),revision:now.revision,include_base64:false});
    if(typeof r.text!=='string')throw Error(`Your changes here wait for a yes, and that takes text only. ${from.get(e.path)} is not text, so ask somebody whose saves go straight in.`);
    out.push({path:e.path,content:r.text});
  }
  return out;
}
let fmOpen=null;   // the question that is open
/** kind: rename, move, copy or remove. what: {id, paths, seen (path -> hash as the page shows it), place}. */
async function fmAsk(kind,what){
  if(fmOpen)return;
  const a=document.activeElement,S=fmOpen={kind,...what,busy:false,from:a&&a!==document.body?a:null};
  try{
    const [access,now]=await Promise.all([edAccess(S.id,true),fmNow(S.id)]);
    if(!access.may_edit)throw Error(access.why||'You may not change files in this project.');
    if(access.archived)throw Error('This project is archived. Bring it back on its Overview to change it.');
    S.access=access;S.now=now;
    const other=fmChanged(S.paths,S.seen,now.manifest);
    if(other.length){notice(fmSaid(other)+' It is shown now as it is.',true);fmOpen=null;await fmShow(S,new Map());return}
    fmDialog(S);
  }catch(e){fmOpen=null;throw e}
}
function fmSaid(other){return `Nothing was changed: somebody saved ${other.length===1?other[0]:other[0]+' and '+fmFiles(other.length-1)+' more'} since you opened this page.`}
function fmDialog(S){
  const {kind,paths,now}=S,one=paths.length===1,name=one?fmBase(paths[0])+(paths[0].endsWith('/')?'/':''):fmFiles(fmExpand(paths,now.manifest).length);
  const d=S.dialog=el('dialog',undefined,'fm-dialog'),form=el('form'),title=el('h2',{rename:'Rename ',move:'Move ',copy:'Make a copy of ',remove:'Remove '}[kind]+name),says=el('p','','fm-says'),more=el('div',undefined,'fm-facts');
  title.id='fm-title';says.id='fm-says';says.setAttribute('aria-live','polite');d.setAttribute('aria-labelledby','fm-title');d.setAttribute('aria-describedby','fm-says');form.noValidate=true;
  form.append(title);
  let input=null,folders=null;
  if(kind!=='remove'){
    const label=el('label',{rename:'New name',move:'Folder (empty for the top folder; a new name makes it)',copy:'Name of the copy, with its folder'}[kind]);input=el('input');input.type='text';input.autocomplete='off';input.spellcheck=false;input.maxLength=500;input.setAttribute('autocapitalize','off');
    input.value=kind==='rename'?fmBase(paths[0]):kind==='copy'?fmCopyName(paths[0],now.manifest):one?fmDir(paths[0]):'';
    input.setAttribute('aria-describedby','fm-says');label.append(input);form.append(label);
    if(kind==='move'){folders=el('div',undefined,'fm-folders');folders.setAttribute('role','group');folders.setAttribute('aria-label','Folders');form.append(folders)}
  }
  const actions=el('div',undefined,'actions'),cancel=el('button','Cancel','ghost'),yes=el('button',{rename:'Rename',move:'Move',copy:'Make the copy',remove:'Remove'}[kind],kind==='remove'?'danger':'primary');
  const send=()=>S.access.review==='propose';if(send())yes.textContent='Send for review';
  cancel.type='button';yes.type='submit';actions.append(cancel,yes);form.append(says,more,actions);d.append(form);
  const all=typeof duFolders==='function'&&kind==='move'?['',...duFolders(now.manifest)].filter(f=>!paths.some(p=>p.endsWith('/')&&f.startsWith(p))):[],first=input?input.value:'';
  S.to=()=>{   // {to} or {why}
    if(kind==='remove')return {to:null};
    if(kind==='move'){const f=duFolder(input.value);return f.error?{why:f.error}:{to:f.folder}}
    const v=input.value.trim(),dir=paths[0].endsWith('/');
    if(!v)return {why:kind==='rename'?'Type the new name.':'Type a name for the copy.',quiet:true};
    if(kind==='rename'){if(v.includes('/'))return {why:'A name has no / in it. To put it in another folder, use Move to.'};return {to:fmDir(paths[0])+v+(dir?'/':'')}}
    const p=duSlashes(v).replace(/\/+$/,'');if(!p||duOutside(p))return {why:DU_WHY.outside};return {to:p+(dir?'/':'')};
  };
  S.paint=()=>{
    const at=S.to(),plan=S.plan=at.why?null:fmPlan(kind,paths,at.to,S.now),why=at.why||plan.problem,quiet=at.quiet||plan&&plan.same;S.at=at.to;
    says.textContent=S.said||(why?(plan&&plan.same&&kind==='rename'?'Type the new name.':plan&&plan.same&&one?'Choose another folder.':why):fmSays(S,plan));
    says.classList.toggle('bad',!!S.said||!!why&&!quiet);if(input){if(why&&!quiet)input.setAttribute('aria-invalid','true');else input.removeAttribute('aria-invalid');input.disabled=S.busy}
    yes.disabled=S.busy||!!why||!!S.block;
    if(folders){
      const q=input.value===first?'':fmFold(input.value.trim()),hit=all.filter(f=>!q||fmFold(f).includes(q)||f===duFolder(input.value).folder&&!q);
      folders.hidden=!hit.length;
      folders.replaceChildren(...hit.slice(0,FM_FOLDERS).map(f=>{const b=el('button',f||'Top folder','fm-folder');b.type='button';b.disabled=S.busy;b.setAttribute('aria-pressed',String(S.at===f));b.onclick=()=>{input.value=f;S.said='';d._typed=true;S.paint();yes.focus()};return b}),
        ...(hit.length>FM_FOLDERS?[el('p',`${(hit.length-FM_FOLDERS).toLocaleString()} more folders. Type part of a name to find one.`,'muted small-note')]:[]));
    }
  };
  S.shut=async()=>{if(d.open)shut(d);for(let i=0;i<20&&d.open;i++)await new Promise(y=>setTimeout(y,25))};   // closed: what is under it can take the focus and show the message
  cancel.onclick=()=>{if(!S.busy)S.shut()};
  d.addEventListener('cancel',e=>{e.preventDefault();if(!S.busy)S.shut()});
  d.addEventListener('close',()=>{if(fmOpen===S)fmOpen=null;S.gone=true;if(!S.busy&&S.from&&S.from.isConnected)S.from.focus({preventScroll:true});setTimeout(()=>d.remove(),400)});
  if(input)input.addEventListener('input',()=>{d._typed=true;S.said='';S.paint()});
  form.onsubmit=e=>{e.preventDefault();return fmGo(S)};
  document.body.append(d);S.paint();openDialog(d);try{if(typeof accOpeners!=='undefined')accOpeners.delete(d)}catch(e){}   // the row it was opened from may go: fmFocus finds where it went
  if(kind==='remove')cancel.focus();
  else{input.focus();const end=kind==='move'?input.value.length:input.value.endsWith('/')?input.value.length:(input.value.lastIndexOf('.')>input.value.lastIndexOf('/')+1?input.value.lastIndexOf('.'):input.value.length);try{input.setSelectionRange(kind==='copy'?input.value.lastIndexOf('/')+1:0,end)}catch(e){}}
  fmFacts(S,more);
}
function fmSays(S,plan){
  const {kind,paths}=S,one=paths.length===1,dir=one&&paths[0].endsWith('/'),n=fmFiles(plan.files),wait=S.access.review==='propose'?' Your changes here wait for a yes first.':'';
  const t=kind==='rename'?(dir?`${n} in it move${plan.files===1?'s':''} along to ${S.at}.`:`It becomes ${S.at}.`):kind==='move'?`${one&&!dir?'It goes':n+(plan.files===1?' goes':' go')} to ${fmWhere(S.at)}${fmHasDir(S.now.manifest,S.at)?'':', a new folder'}.${plan.left?` ${plan.left} already there stay${plan.left===1?'s':''}.`:''}`
    :kind==='copy'?(dir?`${n} go into ${S.at}.`:`The copy is ${S.at}.`):`${one&&!dir?paths[0]:n+(dir?' in '+paths[0]:'')} ${plan.files===1?'leaves':'leave'} the project. Older revisions keep ${plan.files===1?'it':'them'}, so you can bring ${plan.files===1?'it':'them'} back.`;
  const to=!dir||kind==='remove'?'':kind==='move'?S.at+fmBase(paths[0])+'/':S.at,mixed=to&&fmHasDir(S.now.manifest,to)?` ${to} is there already, so the two folders become one.`:'';
  return t+mixed+wait;
}
function fmHasDir(manifest,dir){return !dir||Object.keys(manifest).some(p=>p.startsWith(dir))}
/* What else there is to know before pressing: who holds these files, which files name them, and that the project goes live by itself. */
async function fmFacts(S,box){
  const {kind,paths,now,access}=S,slots=[0,1,2].map(()=>{const n=el('div');box.append(n);return n}),names=[...new Set(paths.map(p=>fmBase(p)+(p.endsWith('/')?'/':'')))].slice(0,FM_NAMES);
  const quiet=f=>f.catch(()=>{});
  S.session=edSession();
  const others=async()=>{
    const r=await api('check_interference',{project_id:S.id,base_revision:now.revision,paths:paths.slice(0,100),session:S.session,agent:'portal files'});if(S.gone)return;
    if((typeof edLockRefuses==='function'?edLockRefuses(access):access.locks==='enforce')&&access.review!=='propose'&&(r.locks||[]).length){S.block=true;S.paint()}
    const why=typeof edReasons==='function'?edReasons(r,''):r.reasons||[];if(why.length){const ul=el('ul',undefined,'ed-reasons');for(const x of why.slice(0,8))ul.append(el('li',x));slots[0].append(el('p',S.block?'Somebody holds these files, and this hub waits for them:':'Before you do this:','ed-label'),ul)}
  };
  const live=async()=>{const r=await api('deploy_status',{project_id:S.id});if(!S.gone&&r&&r.state&&r.state!=='no_home')slots[1].append(el('p','This project goes live by itself, so this does too.','ed-note'))};
  const named=async()=>{
    if(kind==='copy')return;
    slots[2].append(el('p','Looking for files that name it…','muted small-note'));
    let r;try{r=await api('file_mentions',{project_id:S.id,names,skip:kind==='remove'?paths.slice(0,1000):paths.length===1&&!paths[0].endsWith('/')?paths:[]})}catch(e){slots[2].replaceChildren();return}
    if(S.gone)return;
    const what=names.length===1?names[0]:'these names',part=r.complete?'':' Only a part of this large project was read.';
    if(!r.count){slots[2].replaceChildren(el('p',`No ${kind==='remove'||paths.length===1?'other ':''}file names ${what}.${part}`,'muted small-note'));return}
    const fold_=el('details',undefined,'fm-names'),ul=el('ul');
    for(const f of r.files.slice(0,60))ul.append(el('li',`${f.path}, line ${f.line}`));
    if(r.count>60)ul.append(el('li',`and ${(r.count-60).toLocaleString()} more`));
    fold_.append(el('summary',`${fmFiles(r.count)} ${r.count===1?'names':'name'} ${what}`),ul);
    slots[2].replaceChildren(fold_,el('p',`${r.count===1?'It is':'They are'} not changed by this.${part}`,'muted small-note'));
  };
  await Promise.all([quiet(others()),quiet(live()),quiet(named())]);
}
async function fmGo(S){
  if(S.busy||!S.plan||S.plan.problem||S.block||S.gone)return;
  const {kind,paths,id}=S,to=S.at,event=S.lost&&S.lost.to===to?S.lost.id:fmId();let sent=false;S.busy=true;S.said='';S.dialog.setAttribute('aria-busy','true');S.paint();
  const stop=text=>{S.busy=false;S.dialog.removeAttribute('aria-busy');S.said=text;S.paint()};
  let r=null,plan=S.plan,held=false;const summary=fmSummary(kind,paths,to,plan);
  try{
    if(S.access.review==='propose'){
      const edits=await fmTexts(S.now,plan);sent=true;
      r=await api('propose_change',{project_id:id,base_revision:S.now.revision,title:summary.split('\n')[0].slice(0,200),edits,body:'Done in the portal\'s Files.',session:S.session||edSession()});
    }else{
      if(S.access.require_lock==='on'){await api('lock_files',{project_id:id,locks:plan.edits.map(e=>({path:e.path,note:summary.slice(0,200)})),minutes:5,session:S.session,agent:'portal files'});held=true}
      for(let i=1;;i++){
        try{sent=true;r=await fmPush(id,S.now.revision,plan.edits,summary,event);break}
        catch(e){
          if(!/^Conflict:/.test(e&&e.message||'')||i>=FM_TRIES)throw e;
          sent=false;const now=await fmNow(id),other=fmChanged(paths,S.seen,now.manifest);
          if(other.length){stop(fmSaid(other)+' Close this and look at it again.');S.block=true;S.paint();return}
          S.now=now;plan=S.plan=fmPlan(kind,paths,to,now);if(plan.problem){stop(plan.problem);return}
        }
      }
    }
  }catch(e){
    if(!sent||!e||!e.unreachable){stop('Nothing was changed. '+(e&&e.message||'The hub did not answer.'));return}
    S.lost={to,id:event};stop(S.access.review==='propose'?'The hub did not answer, so this may be sent or not. Look in Approvals before you press again.':'The hub did not answer, so this may be done or not. Press again to make sure: it is not done twice.');return   // the same id, so the hub knows it
  }
  finally{if(held)api('unlock_files',{project_id:id,session:S.session}).catch(()=>{})}
  const was=S.seen,moved=new Map(plan.pairs);await S.shut();if(S.access.review!=='propose'&&kind!=='copy')await fmDrafts(id,plan.pairs,was,r.revision);
  if(S.access.review==='propose'){notice(`${summary}: sent for review. It happens when somebody says yes in Approvals.`);return}
  const warned=edWarned(r);
  notice(summary+'.'+(warned?' '+warned:''),false,{ms:typeof UNDO_MS==='number'?UNDO_MS:10000,action:{label:'Undo',run:()=>fmUndo({id,kind,pairs:plan.pairs,was,summary,place:S.place})}});
  await fmShow(S,moved);
  if(typeof edDeployNote==='function')edDeployNote(id,r.revision);
}
/** What was typed in the editor and not saved goes along to the new path; it stands in this browser under the old one (1.304.0, static/js/editor-tools.js). */
async function fmDrafts(id,pairs,hashes,revision){
  if(typeof ed2DraftGet!=='function')return;
  try{
    const who=await ed2Who();if(!who)return;
    for(const [a,b] of pairs){
      const d=b===null?null:ed2DraftGet(who,id,a);if(!d||d.fresh||ed2DraftGet(who,id,b))continue;
      const then=await api('get_project',{project_id:id,revision:d.rev,history:false}).catch(()=>null),same=then&&then.manifest&&fmHas(then.manifest,a)&&then.manifest[a]===(hashes[a]||hashes[b]);
      localStorage.setItem(ed2Slot(who,id,b),JSON.stringify(same?{...d,rev:revision}:d));ed2DraftDrop(who,id,a);   // typed on an older version: the editor says that it cannot be put together by itself
    }
  }catch(e){}
}
async function fmUndo(u){
  const event=fmId();let r;
  for(let i=1;;i++){
    const now=await fmNow(u.id),edits=fmBack(u.kind,u.pairs,u.was,now.manifest);
    if(!edits)throw Error('These files changed since, so this cannot be undone here. The history has every version.');
    try{r=await fmPush(u.id,now.revision,edits,[...('Undo: '+u.summary)].slice(0,300).join(''),event);break}catch(e){if(!/^Conflict:/.test(e&&e.message||'')||i>=FM_TRIES)throw e}
  }
  notice('Undone.');if(u.kind!=='copy')await fmDrafts(u.id,u.pairs.filter(p=>p[1]!==null).map(([a,b])=>[b,a]),u.was,r.revision);
  await fmShow({id:u.id,paths:[],place:u.place},new Map(u.pairs.filter(p=>p[1]!==null).map(([a,b])=>[b,u.kind==='copy'?null:a])));
}
/** Draw the project again where it shows. moved: old path -> new path, or null for one that is gone (for a copy: from -> the copy, both there). */
async function fmShow(S,moved){
  if(fmPick)fmPickOff();
  edAccessCache.delete(S.id);
  const copy=S.kind==='copy',where=p=>!copy&&moved.has(p)?moved.get(p):p,d=$('file-dialog'),shown=d&&d.open&&dialogFile&&dialogFile.project_id===S.id?dialogFile:null;
  const next=shown?where(shown.path):null,mark=copy||!S.paths.length?[...moved.values()][0]:where([...moved.keys()][0])||null;
  const page=typeof current!=='undefined'&&current&&current.id===S.id&&currentView==='detail',hub=typeof fxh!=='undefined'&&fxh&&fxh.project&&fxh.project.id===S.id;
  try{
    if(page){
      const open=paneFile&&where(paneFile.path);
      if(shown){d._closing=false;d.close();await new Promise(y=>setTimeout(y,60))}   // its address leaves before the project is drawn again under it
      fmStay=S.id;try{await openProject(S.id)}finally{fmStay=''}
      if(open&&fmHas(current.manifest,open)&&!narrowFiles())await selectFile(open,fmListButton(open)).then(()=>fxp&&fxp.mark(open));
    }
    if(hub){
      const at=fxh.view.state.dir,open=fxh.file&&where(fxh.file.path);await fxHubEnter(S.id,at);
      if(open&&fxh.project&&fmHas(fxh.project.manifest,open)&&!narrowFiles())await fxHubPick(open);
    }
    if(shown){
      const m=page?current.manifest:(await fmNow(S.id)).manifest;
      if(next&&fmHas(m,next)){
        const p=page?{revision:current.revision}:await fxLoadProject(S.id),n={project_id:S.id,revision:p.revision,path:next,hash:m[next],size:shown.size,parts:shown.parts};
        fmStepping_=!page;try{openFileDialog(n).catch(e=>notice(e.message,true))}finally{fmStepping_=false}
        return;
      }
      if(d.open)shut(d);
    }
  }catch(e){notice('That is saved. The page could not be drawn again: '+(e&&e.message||''),true);return}   // the save stands
  if(mark)fmFocus(mark);
}
function fmListButton(path){return [...$('files').querySelectorAll('.file')].find(x=>x.dataset.path===path)||null}
function fmFocus(path){   // where the row went, or what stands around it
  const a=document.activeElement;if(a&&a!==document.body&&a!==document.documentElement&&a.isConnected&&!a.closest('dialog'))return;
  const roots=[currentView==='detail'?fxp&&fxp.node:null,currentView==='detail'?$('files'):null,currentView==='projects'&&fxh?fxh.panel:null].filter(n=>n&&n.offsetParent!==null);
  for(const root of roots){const row=[...root.querySelectorAll('.fm-row')].find(r=>r._fm.path===path||r._fm.path.endsWith('/')&&path.startsWith(r._fm.path));if(row){row._fm.b.focus({preventScroll:true});paneShow(row,'nearest');return}}
}
/* ---- The rows ---- */
let fmCount=0,fmPick=null,fmStay='';   // fmPick: {id, revision, set of paths}; fmStay: the project that is being drawn again after an action
function fmPlaceNow(place){   // what the page shows there
  if(place==='hub')return fxh&&fxh.project?{id:fxh.project.id,revision:fxh.project.revision,manifest:fxh.project.manifest,sizes:fxh.project.sizes,latest:true}:null;
  return current&&current.manifest?{id:current.id,revision:current.selected_revision,manifest:current.manifest,sizes:fileInfo.sizes,latest:current.selected_revision===current.revision}:null;
}
function fmStart(kind,paths,place){const p=fmPlaceNow(place);if(!p||!p.latest||!paths.length)return;return fmAsk(kind,{id:p.id,paths,seen:fmSeen(paths,p.manifest),place})}
function fmItems(menu,get){   // get(): {kind => handler}
  const add=(label,fn,danger)=>{const b=el('button',label,danger?'danger':'');b.type='button';b.onclick=run(fn);menu.append(b);return b};
  add('Rename',()=>get('rename'));add('Move to',()=>get('move'));add('Make a copy',()=>get('copy'));add('Remove',()=>get('remove'),true);
}
function fmRow(b,path,place){
  const row=el('div',undefined,'fm-row'),more=el('button','⋯','fm-more');
  row._fm={b,path,place,open:b.onclick};more.type='button';more.setAttribute('aria-label','More for '+fmBase(path));more.setAttribute('aria-expanded','false');
  more.onclick=e=>{   // the menu is made when it is first asked for: a folder may hold thousands of files
    e.stopPropagation();
    const m=moreMenu('fm-more-'+(++fmCount),'⋯','More for '+fmBase(path));m.button.className='fm-more';fmItems(m.menu,kind=>fmStart(kind,[path],place));
    if(path.endsWith('/')){const z=el('button','Download as ZIP');z.type='button';z.onclick=run(()=>fmZip([path],place));m.menu.insertBefore(z,m.menu.lastChild)}
    const open=m.button.onclick;m.button.onclick=()=>{open();if(!m.menu.hidden)fmRoom(m,row)};
    more.replaceWith(m.wrap);m.button.click();
  };
  row.append(b,more);
  row.addEventListener('keydown',e=>{
    if(e.target!==b||e.ctrlKey||e.metaKey||e.altKey||e.shiftKey||fmPick||!row.closest('.fm-on'))return;
    const kind={F2:'rename',Delete:'remove'}[e.key];if(kind){e.preventDefault();run(()=>fmStart(kind,[path],place))()}
  });
  fmDress(row);return row;
}
function fmListRow(b,path){return fmRow(b,path,'project')}
/* A list that scrolls would cut the menu of its last rows: it opens upwards there, or the list makes room when it is too short for that too. */
function fmRoom(m,row){
  const list=row.closest('.fx-list,.file-list');m.wrap.classList.remove('fm-up','fm-low');if(!list||!list.getBoundingClientRect)return;
  const l=list.getBoundingClientRect(),r=row.getBoundingClientRect(),h=m.menu.getBoundingClientRect().height+12;
  if(r.bottom+h>l.bottom)m.wrap.classList.add(r.top-h>=l.top?'fm-up':'fm-low');
  if(m.menu.scrollIntoView)m.menu.scrollIntoView({block:'nearest'});
}
/** Whether changing files is offered here; asked once for a project, and again after a minute (edAccess keeps the answer that long). */
function fmGate(node,id,latest){
  if(!node)return;
  if(node._fmId!==id){node._fmId=id;node.classList.remove('fm-on')}
  if(!latest){node.classList.remove('fm-on');return}
  edAccess(id).then(a=>{if(node._fmId===id)node.classList.toggle('fm-on',!!a.may_edit&&!a.archived)}).catch(()=>{if(node._fmId===id)node.classList.remove('fm-on')});
}
/* ---- Select ---- */
let fmBar=null,fmSelect=null;
function fmPanel(){const p=$('pane-files');return p&&(p.querySelector('.panel')||p)}
function fmPicking(place){return !!fmPick&&place==='project'&&!!current&&current.id===fmPick.id&&current.selected_revision===fmPick.revision}
function fmUnder(path){return [...fmPick.set].some(d=>d!==path&&d.endsWith('/')&&path.startsWith(d))}
function fmDress(row){
  const f=row._fm,on=fmPicking(f.place);
  if(!on){if(row._tick){row._tick.parentNode.remove();row._tick=null;f.b.onclick=f.open}return}
  if(!row._tick){
    const label=el('label',undefined,'fm-tick'),t=el('input');t.type='checkbox';t.setAttribute('aria-label','Choose '+fmBase(f.path));label.append(t);row.prepend(label);row._tick=t;
    t.onchange=()=>fmToggle(f.path,t.checked);
    if(!f.path.endsWith('/'))f.b.onclick=()=>{if(!t.disabled)fmToggle(f.path,!fmPick.set.has(f.path))};
  }
  const by=fmUnder(f.path);row._tick.checked=by||fmPick.set.has(f.path);row._tick.disabled=by;
}
function fmToggle(path,on){
  if(on){if(path.endsWith('/'))for(const p of [...fmPick.set])if(p.startsWith(path))fmPick.set.delete(p);fmPick.set.add(path)}else fmPick.set.delete(path);
  fmPickSync();
}
function fmRows(){return [...(fmPanel()?fmPanel().querySelectorAll('.fm-row'):[])]}
function fmPickSync(){
  for(const r of fmRows())fmDress(r);
  if(!fmBar)return;
  const files=fmPick?fmExpand([...fmPick.set],current.manifest):[],bytes=files.reduce((n,p)=>n+(fileInfo.sizes[p]||0),0);
  fmBar.hidden=!fmPick;fmSelect.setAttribute('aria-pressed',String(!!fmPick));
  fmBar._said.textContent=files.length?`${fmFiles(files.length)} chosen${bytes?', '+fmtBytes(bytes):''}`:'Tick files and folders.';
  for(const b of fmBar._acts)b.disabled=!files.length;
}
function fmPickOn(){if(!current)return;fmPick={id:current.id,revision:current.selected_revision,set:new Set()};fmPickSync()}
function fmPickOff(){fmPick=null;fmPickSync()}
function fmPickAll(){
  const root=fxp&&!fxp.node.classList.contains('fx-off')?fxp.node:$('files'),here=[...root.querySelectorAll('.fm-row')].map(r=>r._fm.path),all=here.every(p=>fmPick.set.has(p)||fmUnder(p));
  for(const p of here)if(all)fmPick.set.delete(p);else if(!fmUnder(p)){if(p.endsWith('/'))for(const q of [...fmPick.set])if(q.startsWith(p))fmPick.set.delete(q);fmPick.set.add(p)}
  fmPickSync();
}
async function fmZip(paths,place){
  const p=fmPlaceNow(place);if(!p||!paths.length)return;
  const r=await api('zip_pick',{project_id:p.id,revision:p.revision,paths}),a=el('a');
  a.href=`api/project/${encodeURIComponent(p.id)}/${p.revision}/zip?pick=${encodeURIComponent(r.pick)}`;a.setAttribute('download','');document.body.append(a);a.click();a.remove();
}
function fmBarMake(){
  const split=$('files')&&$('files').closest('.files-split'),tools=fxp&&$('files-map');if(!split||!tools||fmBar)return;
  fmSelect=el('button','Select','ghost sm');fmSelect.type='button';fmSelect.id='files-select';fmSelect.title='Choose several files to move, download or remove';fmSelect.setAttribute('aria-pressed','false');
  fmSelect.onclick=()=>{if(fmPick)fmPickOff();else fmPickOn()};tools.before(fmSelect);
  fmBar=el('div',undefined,'fm-bar');fmBar.id='files-chosen';fmBar.hidden=true;fmBar.setAttribute('role','group');fmBar.setAttribute('aria-label','Chosen files');
  const said=el('span','','fm-said'),btn=(label,fn,cls)=>{const b=el('button',label,'sm'+(cls?' '+cls:''));b.type='button';b.onclick=run(fn);return b},chosen=()=>[...fmPick.set];
  said.setAttribute('role','status');
  const move=btn('Move to',()=>fmStart('move',chosen(),'project'),'fm-write'),zip=btn('Download as ZIP',()=>fmZip(chosen(),'project')),remove=btn('Remove',()=>fmStart('remove',chosen(),'project'),'fm-write');
  fmBar._said=said;fmBar._acts=[move,zip,remove];
  fmBar.append(said,btn('All here',()=>fmPickAll(),'ghost'),move,zip,remove,btn('Done',()=>{fmPickOff();fmSelect.focus()},'ghost'));split.before(fmBar);
}
/* ---- The folder and the file you had open, for each project, in this browser ---- */
let fmReturn=null;   // {id, path}: a file to open again once its list shows
function fmKept(){try{const all=JSON.parse(localStorage.getItem(prefKey(FM_KEEP))||'{}');return all&&typeof all==='object'&&!Array.isArray(all)?all:{}}catch(e){return {}}}
function fmKeep(what){   // {dir} or {file}
  if(!current||current.selected_revision!==current.revision)return;
  const all=fmKept(),was=all[current.id]&&typeof all[current.id]==='object'?all[current.id]:{};
  all[current.id]={d:what.dir!==undefined?what.dir:was.d||'',f:what.file!==undefined?what.file:was.f||'',t:Date.now()};
  const old=Object.keys(all).sort((a,b)=>(all[b].t||0)-(all[a].t||0)).slice(FM_KEEP_MAX);for(const k of old)delete all[k];
  try{localStorage.setItem(prefKey(FM_KEEP),JSON.stringify(all))}catch(e){}
}
function fmFileOpened(path){fmReturn=null;fmKeep({file:path})}   // files.js selectFile
/** The folder itself, or the nearest one above it that is still there. */
function fmNear(tree,dir){let d=String(dir||'');while(d&&!fxFind(tree,d))d=fmDir(d);return d}
/** file-explorer.js, once a project's files are known: which folder to begin in. fresh: another project than before. */
function fmDrawn(fresh){
  if(!current)return '';
  fmBarMake();if(fmPick&&!fmPicking('project'))fmPickOff();else fmPickSync();
  fmGate(fmPanel(),current.id,current.selected_revision===current.revision);
  if(fmSelect)fmSelect.hidden=!Object.keys(current.manifest).length||typeof portalMay==='function'&&!portalMay('zip_pick');   // a role that can do nothing with a choice
  if(!fresh)return '';
  const at=fmKept()[current.id];fmReturn=at&&typeof at.f==='string'&&at.f&&current.selected_revision===current.revision?{id:current.id,path:at.f,ready:false}:null;
  return at&&typeof at.d==='string'?at.d:'';
}
function fmSizes(){if(fmReturn&&current&&fmReturn.id===current.id)fmReturn.ready=true;fmPickSync();fmAgain()}
function fmAgain(){   // open the file again: beside the list only, never as a pop-up nobody asked for
  const r=fmReturn;if(!r||!r.ready||fmStay||!current||r.id!==current.id||currentView!=='detail'||$('pane-files').hidden||paneFile)return;
  fmReturn=null;if(!fmHas(current.manifest,r.path)||narrowFiles())return;
  selectFile(r.path,fmListButton(r.path)).then(()=>fxp&&fxp.mark(r.path)).catch(()=>{});
}
/* ---- The large pop-up: the next file, and a picture at its real size ---- */
let fmWalk=null,fmStepping_=false;   // fmWalk: {box, said, prev, next, list, at, make}
function fmStepping(){return fmStepping_}   // file-link.js: another file in the same pop-up takes the place of the address, so Back closes it
/** The files around this one, in the order the page shows them; without its row, those of its folder by name. */
function fmAround(file){
  const page=currentView==='detail'&&!$('pane-files').hidden?'project':currentView==='projects'&&fxh&&!fxh.panel.classList.contains('fx-off')?'hub':'',p=page&&fmPlaceNow(page);
  let m=p&&p.id===file.project_id&&p.revision===file.revision?p:null,list=[];
  if(m){
    const root=page==='hub'?fxh.panel:fxp&&!fxp.node.classList.contains('fx-off')?fxp.node:$('files');
    list=[...root.querySelectorAll('.fm-row')].map(r=>r._fm.path).filter(x=>!x.endsWith('/'));
  }else{const c=typeof fxCached==='function'&&fxCached(file.project_id,file.revision);if(c)m={manifest:c.manifest,sizes:c.sizes,parts:c.parts}}
  if(!m)return null;
  if(!list.includes(file.path)){const dir=fmDir(file.path);list=fxSort(Object.keys(m.manifest).filter(x=>fmDir(x)===dir).map(path=>({name:fmBase(path),path})),'name',false).map(x=>x.path)}
  const parts=page==='project'?fileInfo.parts:page==='hub'?fxh.project.parts:m.parts;
  return {list,at:list.indexOf(file.path),make:path=>({project_id:file.project_id,revision:file.revision,path,hash:m.manifest[path],size:m.sizes&&m.sizes[path],parts:!!(parts&&parts.has(path))})};
}
function fmWalkShown(file){   // files.js openFileDialog
  const d=$('file-dialog');
  if(!fmWalk){
    const box=el('div',undefined,'fm-walk'),b=(label,by)=>{const x=el('button',label,'ghost sm');x.type='button';x.onclick=()=>fmStep(by);return x},said=el('span','','muted small-note');
    said.setAttribute('role','status');fmWalk={box,said,prev:b('Previous',-1),next:b('Next',1)};box.id='file-dialog-walk';box.append(fmWalk.prev,said,fmWalk.next);
    ($('file-meta')||$('file-title')).after(box);d.addEventListener('keydown',fmArrow);
  }
  if(!(fmStepping_&&fmWalk.list&&fmWalk.list[fmWalk.at]===file.path)){let got=null;try{got=fmAround(file)}catch(e){}Object.assign(fmWalk,got||{list:null,at:-1})}
  const n=fmWalk.list?fmWalk.list.length:0,had=document.activeElement;fmWalk.box.hidden=n<2;
  fmWalk.said.textContent=`${(fmWalk.at+1).toLocaleString()} of ${n.toLocaleString()}`;fmWalk.prev.disabled=fmWalk.at<1;fmWalk.next.disabled=fmWalk.at>=n-1;
  if(n>1&&had&&had.disabled&&fmWalk.box.contains(had))(had===fmWalk.next?fmWalk.prev:fmWalk.next).focus();   // at the end: the keyboard stays in the pop-up
  if(fmStepping_&&$('file-dialog-body'))$('file-dialog-body').scrollTop=0;
}
function fmStep(by,sure){
  const w=fmWalk,d=$('file-dialog');if(!w||!w.list||!d.open||d._closing)return;
  const to=w.at+by;if(to<0||to>=w.list.length)return;
  const g=$('file-dialog-body')._ww,note=!sure&&g&&g.mode==='ask'&&g.gv&&g.gv.kept.edit;   // a note on lines that is being written (static/js/file-notes.js)
  if(note&&note.text&&note.text.trim())return askYesNo({title:'Leave the note you are writing?',text:'It is not kept yet.',yes:'Leave it',no:'Go on writing'}).then(ok=>ok?fmStep(by,true):undefined);
  const file=w.make(w.list[to]),from=$('file-open-project');w.at=to;fmStepping_=true;
  try{openFileDialog(file,[],!!from&&!from.hidden).catch(e=>notice(e.message,true))}finally{fmStepping_=false}
  if(currentView==='detail'&&fxp)fxp.mark(file.path);else if(currentView==='projects'&&fxh)fxh.view.mark(file.path);
}
/** Left and Right go to the next file, unless what has the focus uses them: a field, a table, a canvas, lines, something that scrolls sideways. */
function fmArrow(e){
  const by={ArrowLeft:-1,ArrowRight:1}[e.key];
  if(!by||e.defaultPrevented||e.ctrlKey||e.metaKey||e.altKey||e.shiftKey||e.isComposing||!fmWalk||fmWalk.box.hidden)return;
  const d=$('file-dialog');
  for(let n=e.target;n&&n!==d;n=n.parentNode){
    if(n.isContentEditable||n.matches&&n.matches('input,textarea,select,table,video,audio,.cv,.ww-line,.hc-menu,[role=slider],[role=tablist],[role=grid]'))return;
    if(n.scrollWidth>n.clientWidth+1&&n.clientWidth>0&&typeof getComputedStyle==='function'&&/auto|scroll/.test(getComputedStyle(n).overflowX))return;
  }
  if(d.querySelector('.cv-edit,[contenteditable=true]'))return;
  e.preventDefault();fmStep(by);
}
/** files.js: a picture that is larger than its place is a button for its real size and back. */
function fmPicture(img){
  const ready=()=>{
    if(!(img.naturalWidth>img.clientWidth+1||img.naturalHeight>img.clientHeight+1))return;
    img.classList.add('fm-zoom');img.tabIndex=0;img.setAttribute('role','button');img.setAttribute('aria-pressed','false');img.title='Press for its real size';
  };
  const turn=e=>{
    if(!img.classList.contains('fm-zoom'))return;
    const r=img.getBoundingClientRect(),fx=e.clientX!==undefined&&r.width?(e.clientX-r.left)/r.width:.5,fy=e.clientY!==undefined&&r.height?(e.clientY-r.top)/r.height:.5,on=img.classList.toggle('fm-real'),box=img.parentNode;
    img.setAttribute('aria-pressed',String(on));img.title=on?'Press to fit it in again':'Press for its real size';
    if(on&&box){box.scrollLeft=fx*img.clientWidth-box.clientWidth/2;box.scrollTop=fy*img.clientHeight-box.clientHeight/2}   // what was pressed stays in the middle
  };
  img.addEventListener('load',ready);img.addEventListener('click',turn);
  img.addEventListener('keydown',e=>{if((e.key==='Enter'||e.key===' ')&&img.classList.contains('fm-zoom')){e.preventDefault();turn({})}});
}
/* ---- Where a file came from: its History, and the card of Who wrote this ---- */
function fmMovedLine(path,box,file,word){
  const p=el('p',word+' ','small-note'),b=el('button',path,'link-button fm-from');b.type='button';b.title='Show the history of '+path;
  b.onclick=run(()=>showFileHistory(box,{...file,path,now:file.now||file}));p.append(b);return p;
}
/** files.js showFileHistory: the line of a version that moved the file, or nothing. */
function fmMovedHere(v,box,file){return v.moved_from?[fmMovedLine(v.moved_from,box,file,'Moved from')]:v.moved_to?[fmMovedLine(v.moved_to,box,file,'Moved to')]:[]}
/* ---- An open file has the same More ---- */
function fmFileMore(id,anchor,get,before){
  if(!anchor||$(id))return;
  const m=moreMenu(id,'More','More for this file');m.button.className='sm';m.wrap.classList.add('fm-file');m.wrap.hidden=true;
  fmItems(m.menu,kind=>{const f=get();if(f)return fmAsk(kind,{id:f.project_id,paths:[f.path],seen:{[f.path]:f.hash},place:'file'})});
  if(before)before.before(m.wrap);else anchor.after(m.wrap);
  let seq=0;
  const sync=()=>{
    const f=get(),n=++seq;if(!f||anchor.hidden||!fileLinkNewest(f)){m.wrap.hidden=true;return}
    edAccess(f.project_id).then(a=>{if(n===seq)m.wrap.hidden=!a.may_edit||!!a.archived}).catch(()=>{if(n===seq)m.wrap.hidden=true});
  };
  new MutationObserver(sync).observe(anchor,{attributes:true,attributeFilter:['hidden','href']});sync();
}
function fmInit(){
  fmFileMore('file-pane-more',$('file-pane-download'),()=>paneFile);
  fmFileMore('file-dialog-more',$('download-file'),()=>dialogFile);
  if(typeof fxh!=='undefined'&&fxh)fmFileMore('fx-pane-more',fxh.dl,()=>fxh.file);
  const pane=$('pane-files');if(pane)new MutationObserver(fmAgain).observe(pane,{attributes:true,attributeFilter:['hidden']});
  if(current&&typeof explorerProjectRender==='function')explorerProjectRender();   // a project opened before this script loaded
  window.jumpToExtras=window.jumpToExtras||[];
  window.jumpToExtras.push(()=>[{label:'Rename, move, copy or remove files',hint:'Files',words:'delete a file folder duplicate select several download zip change the name put in another folder',run:run(async()=>{
    if(current&&currentView==='detail'){showPane('files');if(fmSelect&&!fmPick)fmPickOn();return}
    view('projects');notice('Open a project and its Files tab: each file and folder has a More button, and Select takes several.');
  })}]);
}
if(typeof window!=='undefined'&&!window.fileManageNoStart)fmInit();
