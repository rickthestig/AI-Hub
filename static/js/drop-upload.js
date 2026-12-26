/* Drop or paste files to upload, with a preview (hub 1.219.0, audit Q-34).
   - Drop files or whole folders on a project's Files tab, paste a file there (a screenshot gets a name), or use Upload files as before.
   - Nothing is sent before a pop-up has listed every file: new, or replacing a file that is there (with that file's size and when it last
     changed), or refused and why, with a total. The folder to upload into is the one open in the file explorer and can be changed there.
   - The hub's own rules are shown before sending: its size limits (get_project's upload_limits) and the paths it keeps out
     (hubstore/formats.py clean_path, written again below; hub_tests/drop_upload_cases.py holds the two together).
   - Files go the way they always went from the portal: each one to /api/blob/<sha256>, then ONE checkpoint that names them by hash, so the
     hub's secret checks, locks and limits still decide. A file that fails leaves nothing saved.
   File names are shown only as text. */
const DU_LIMITS={file:20*1024*1024,save:50*1024*1024,files:5000};   // the hub's defaults, for a hub that does not say (before 1.219.0)
const DU_BROWSER_MAX=512*1024*1024;   // a file is read whole in the browser to take its SHA-256, so even a project with no size limit has one here
const DU_WALK_MAX=5000,DU_SHOW_NEW=200,DU_PRIVATE=['.git','.aihub','.ssh','node_modules'],DU_SHORT=['git','aihub','ssh','node_m','env','creden','id_ed2'];
const DU_WHY={
  path:'This path is not one the hub takes (it is empty, too long, or has "..", a colon or an empty part).',
  outside:'This path points outside the project. Give a path inside it, with no ".." and no / or drive letter at the start.',
  private:'The hub keeps private and generated folders out (.git, .aihub, .ssh, node_modules).',
  secret:'The hub keeps files that look like credentials out (.env files, keys, credentials.json).',
  twice:'Another file in this list lands on the same path.',
  folder:'A folder with this name is already here, so a file cannot take its place.',
  file:'Part of this path is a file in the project, so it cannot also be a folder.'
};
const duChars=s=>[...s].length;
const duWin=x=>x.replace(/[. ]+$/,'').toLowerCase();   // the name Windows would use: trailing dots and spaces dropped
function duShortName(x){const m=/^([^~.]{1,6})~[0-9]{1,6}(?:\.[^.]{0,3})?$/.exec(x);return !!m&&DU_SHORT.some(s=>m[1].toLowerCase().startsWith(s))}
/* Why the hub would refuse this path, in plain words, or '' when it takes it. The same decisions as clean_path. */
function duPathProblem(path){
  if(typeof path!=='string'||!path||duChars(path)>500||/[\\:\0]/.test(path)||path.startsWith('/'))return DU_WHY.path;
  const parts=path.split('/');
  if(parts.some(x=>x===''||x==='.'||x==='..'||!duWin(x)))return DU_WHY.path;
  if(parts.some(x=>DU_PRIVATE.includes(duWin(x))||duShortName(x)))return DU_WHY.private;
  if(parts.some(x=>{const w=duWin(x);return w.startsWith('.env')||['id_rsa','id_ed25519','credentials.json'].includes(w)||w.endsWith('.pem')||w.endsWith('.key')}))return DU_WHY.secret;
  return '';
}
// Separators as the hub writes them: \ becomes /, doubled ones collapse, a leading ./ goes.
function duSlashes(text){let t=String(text==null?'':text).replace(/\\/g,'/').replace(/\/{2,}/g,'/');while(t.startsWith('./'))t=t.slice(2);return t}
const duOutside=t=>t.startsWith('/')||/^[A-Za-z]:/.test(t)||t.split('/').includes('..');
/* The folder a person typed: {folder: '' for the top folder or 'docs/api/', error}. */
function duFolder(text){
  let t=duSlashes(String(text==null?'':text).trim());
  if(duOutside(t))return {folder:'',error:DU_WHY.outside};
  t=t.replace(/\/+$/,'');
  if(t===''||t==='.')return {folder:'',error:''};
  const why=duPathProblem(t);
  return why?{folder:'',error:why}:{folder:t+'/',error:''};
}
/* Where a picked file lands: the folder joined with its own relative path. {path, error}. */
function duJoin(folder,rel){
  const r=duSlashes(rel);
  if(duOutside(r))return {path:'',error:DU_WHY.outside};
  const path=(folder||'')+r;
  return {path,error:duPathProblem(path)};
}
function duLimits(l){
  const v=(x,d)=>x===null?null:(typeof x==='number'&&x>0?x:d),o=l&&typeof l==='object'?l:{};
  return {file:v(o.file,DU_LIMITS.file),save:v(o.save,DU_LIMITS.save),files:v(o.files,DU_LIMITS.files)||DU_LIMITS.files};
}
const duSize=n=>typeof fmtBytes==='function'?fmtBytes(n):n+' B';
/* The preview. items: [{rel, size}] in the order picked. o: {folder, manifest: path -> hash, sizes: path -> bytes, limits, off: Set of rel
   that are unticked}. Answers {rows, counts, bytes, problems, ok}: each row {rel, path, size, state: new | replaces | refused, why, old, take},
   refused rows first, then replacements, then new files, so that what needs reading is read. */
function duPlan(items,o){
  const manifest=o.manifest||{},sizes=o.sizes||{},limits=duLimits(o.limits),off=o.off||new Set(),folder=o.folder||'';
  const dirs=new Set(),seen=new Set(),rows=[];
  for(const p of Object.keys(manifest)){const parts=p.split('/');for(let i=1;i<parts.length;i++)dirs.add(parts.slice(0,i).join('/'))}
  for(const it of items){
    const got=duJoin(folder,it.rel),path=got.path,row={rel:it.rel,path:path||duSlashes(it.rel),size:it.size,state:'new',why:'',old:null,take:false,item:it};
    const parents=path.split('/').slice(0,-1).map((x,i,a)=>a.slice(0,i+1).join('/'));
    if(got.error)row.why=got.error;
    else if(seen.has(path))row.why=DU_WHY.twice;
    else if(dirs.has(path))row.why=DU_WHY.folder;
    else if(parents.some(d=>Object.prototype.hasOwnProperty.call(manifest,d)))row.why=DU_WHY.file;
    else if(limits.file!==null&&it.size>limits.file)row.why=`Over the hub's limit of ${duSize(limits.file)} for one file.`;
    else if(limits.file===null&&it.size>DU_BROWSER_MAX)row.why=`Too large to send from a browser (over ${duSize(DU_BROWSER_MAX)}). Use the AI Hub client on a computer for this one.`;
    else if(it.unreadable)row.why=it.unreadable;
    if(row.why)row.state='refused';
    else{
      seen.add(path);
      if(Object.prototype.hasOwnProperty.call(manifest,path)){row.state='replaces';row.old={hash:manifest[path],size:sizes[path]}}
      row.take=!off.has(it.rel);
    }
    rows.push(row);
  }
  const rank={refused:0,replaces:1,new:2};
  rows.sort((a,b)=>rank[a.state]-rank[b.state]);
  const taken=rows.filter(r=>r.take),bytes=taken.reduce((n,r)=>n+(r.size||0),0);
  const counts={all:rows.length,take:taken.length,new:taken.filter(r=>r.state==='new').length,replaces:taken.filter(r=>r.state==='replaces').length,
    refused:rows.filter(r=>r.state==='refused').length,off:rows.filter(r=>r.state!=='refused'&&!r.take).length};
  const problems=[],after=Object.keys(manifest).length+counts.new;
  if(limits.save!==null&&bytes>limits.save)problems.push(`Together the ticked files are ${duSize(bytes)}. The hub takes at most ${duSize(limits.save)} in one save: untick some, upload, then upload the rest.`);
  if(after>limits.files)problems.push(`A project holds at most ${limits.files.toLocaleString()} files, and this would make ${after.toLocaleString()}. Untick some.`);
  return {rows,counts,bytes,problems,ok:taken.length>0&&!problems.length};
}
const duFiles=n=>n===1?'1 file':n.toLocaleString()+' files';
const duBase=p=>p.slice(p.lastIndexOf('/')+1);
/* The one line that says what the pop-up would do. */
function duSays(plan,folder){
  const c=plan.counts,bits=[];
  if(c.new)bits.push(c.new+' new');
  if(c.replaces)bits.push(c.replaces===1?'1 replaces a file that is there':c.replaces+' replace files that are there');
  const left=[];
  if(c.refused)left.push(c.refused+' refused');
  if(c.off)left.push(c.off+' unticked');
  return (c.take?`${duFiles(c.take)}, ${duSize(plan.bytes)}, into ${folder||'the top folder'}: ${bits.join(', ')}.`:'Nothing is ticked to upload.')+(left.length?' Left out: '+left.join(', ')+'.':'');
}
/* The save's summary, as history shows it: "Uploaded 4 files to docs/". */
function duSummary(rows,folder){
  const n=rows.length,replaced=rows.filter(r=>r.state==='replaces').length,where=folder||'the top folder';
  return 'Uploaded '+(n===1?duBase(rows[0].path):duFiles(n))+' to '+where+(replaced&&n>1?` (${replaced} replaced)`:replaced?' (replaced)':'');
}
/* A name for a pasted file that has none of its own: browsers call every pasted picture image.png. */
function duPasteName(file,when,taken){
  const types={'image/png':'png','image/jpeg':'jpg','image/gif':'gif','image/webp':'webp','image/bmp':'bmp','image/svg+xml':'svg','text/plain':'txt','application/pdf':'pdf'};
  const name=String(file&&file.name||''),type=String(file&&file.type||''),had=new Set(taken||[]);
  let out=name;
  if(!name||/^image\.[a-z0-9]{2,5}$/i.test(name)){
    const d=when instanceof Date?when:new Date(),two=n=>String(n).padStart(2,'0');
    const stamp=`${d.getFullYear()}-${two(d.getMonth()+1)}-${two(d.getDate())}-${two(d.getHours())}${two(d.getMinutes())}${two(d.getSeconds())}`;
    const ext=types[type]||(/\.([a-z0-9]{2,5})$/i.exec(name)||[])[1]||'bin';
    out=(type.startsWith('image/')?'screenshot-':'pasted-')+stamp+'.'+ext.toLowerCase();
  }
  if(!had.has(out))return out;
  const dot=out.lastIndexOf('.'),stem=dot>0?out.slice(0,dot):out,tail=dot>0?out.slice(dot):'';
  for(let i=2;;i++)if(!had.has(`${stem}-${i}${tail}`))return `${stem}-${i}${tail}`;
}
/* The folders a project already has, for the folder box's suggestions. */
function duFolders(manifest){
  const out=new Set();
  for(const p of Object.keys(manifest||{})){const parts=p.split('/');for(let i=1;i<parts.length;i++)out.add(parts.slice(0,i).join('/')+'/')}
  return [...out].sort();
}
/* ---- What was dropped: files and whole folders (the entries API where the browser has it) ---- */
function duDropped(dt){   // inside the drop event: its items are gone once the event is over
  const out=[];
  for(const it of dt&&dt.items?[...dt.items]:[]){
    if(it.kind!=='file')continue;
    const entry=typeof it.webkitGetAsEntry==='function'?it.webkitGetAsEntry():null;
    if(entry)out.push({entry});else{const f=typeof it.getAsFile==='function'?it.getAsFile():null;if(f)out.push({file:f})}
  }
  if(!out.length)for(const f of dt&&dt.files?[...dt.files]:[])out.push({file:f});
  return out;
}
async function duWalk(list){
  const items=[],left=[];let more=false;
  const fileOf=e=>new Promise((yes,no)=>e.file(yes,no));
  const read=r=>new Promise((yes,no)=>r.readEntries(yes,no));
  async function walk(e,rel){
    if(items.length>=DU_WALK_MAX){more=true;return}
    if(e.isFile){
      try{const f=await fileOf(e);items.push({rel,size:f.size,file:f})}
      catch(x){items.push({rel,size:0,file:null,unreadable:'The browser could not read this file.'})}
      return;
    }
    if(!e.isDirectory)return;
    if(DU_PRIVATE.includes(duWin(e.name))){left.push(rel+'/');return}   // never walked: node_modules alone can hold tens of thousands of files
    const reader=e.createReader();
    for(;;){
      let batch=[];
      try{batch=await read(reader)}catch(x){break}
      if(!batch.length)break;   // readEntries answers in batches until an empty one
      for(const c of batch){await walk(c,rel+'/'+c.name);if(more)return}
    }
  }
  for(const x of list){
    if(x.entry)await walk(x.entry,x.entry.name);
    else if(x.file)items.push({rel:x.file.webkitRelativePath||x.file.name,size:x.file.size,file:x.file});
  }
  return {items,left,more};
}
/* ---- The pop-up ---- */
let duBox=null,duNow=null;
function duCanUpload(){return typeof current!=='undefined'&&!!current&&current.selected_revision===current.revision}
function duFolderOpen(){   // the folder open in the Files tab's explorer; the top folder when the plain list is shown
  try{if(typeof fxGet==='function'&&fxGet(FX_PROJECT_KEY)==='explorer'&&typeof fxp!=='undefined'&&fxp&&fxp.state&&fxp.state.tree)return fxp.state.dir||''}catch(e){}
  return '';
}
function duDialog(){
  if(duBox)return duBox;
  const d=el('dialog',undefined,'du-dialog'),form=el('form'),title=el('h2','Upload files');
  title.id='du-title';d.setAttribute('aria-labelledby','du-title');d.setAttribute('aria-describedby','du-says');form.noValidate=true;
  const folder=el('input'),folders=el('datalist'),folderLabel=el('label','Folder to upload into (leave empty for the top folder)'),folderMsg=el('p','','du-msg');
  folder.id='du-folder';folder.type='text';folder.autocomplete='off';folder.spellcheck=false;folder.placeholder='Top folder';folder.setAttribute('list','du-folders');folder.setAttribute('aria-describedby','du-folder-msg');
  folders.id='du-folders';folderMsg.id='du-folder-msg';folderMsg.hidden=true;folderLabel.append(folder);
  const says=el('p','','du-says');says.id='du-says';says.setAttribute('aria-live','polite');
  const notes=el('div',undefined,'du-notes'),list=el('ul',undefined,'du-list');list.setAttribute('aria-label','Files to upload');
  const bar=el('progress');bar.className='du-bar';bar.hidden=true;bar.setAttribute('aria-label','Upload progress');
  const status=el('p','','du-status');status.setAttribute('role','status');
  const cancel=el('button','Cancel','ghost'),go=el('button','Upload','primary');cancel.type='button';go.type='submit';
  const actions=el('div',undefined,'actions');actions.append(cancel,go);
  form.append(title,folderLabel,folderMsg,folders,says,notes,list,bar,status,actions);d.append(form);
  cancel.onclick=()=>duCancel();
  d.oncancel=e=>{if(e&&e.preventDefault)e.preventDefault();duCancel()};
  folder.oninput=()=>{if(!duNow||duNow.busy)return;duNow.folderText=folder.value;duDraw()};
  form.onsubmit=e=>{if(e&&e.preventDefault)e.preventDefault();return duNow&&duNow.done?duClose():duSend()};
  document.body.append(d);
  duBox={d,form,title,folder,folders,folderMsg,says,notes,list,bar,status,cancel,go};
  return duBox;
}
function duClose(){if(!duBox)return;duNow=null;if(typeof shut==='function')shut(duBox.d);else duBox.d.close()}
function duCancel(){
  if(duNow&&duNow.busy){duNow.stop=true;duBox.status.textContent='Stopping after the file being sent. Nothing will be saved.';return}
  duClose();
}
function duPlanNow(){
  const s=duNow,f=duFolder(s.folderText);
  s.folder=f.folder;s.folderError=f.error;
  return duPlan(s.items,{folder:f.folder,manifest:s.manifest,sizes:s.sizes,limits:s.limits,off:s.off});
}
function duOldText(row,s){
  const bits=[];
  if(row.old&&typeof row.old.size==='number')bits.push(duSize(row.old.size));
  const rev=s.changed[row.path],at=rev&&s.when[rev];
  if(at&&typeof ago==='function')bits.push('last changed '+ago(at));
  else if(rev)bits.push('last changed in revision '+rev);
  return duBase(row.path)+(bits.length?' ('+bits.join(', ')+')':'');
}
function duRow(row,s){
  const li=el('li',undefined,'du-row du-'+row.state),label=el('label',undefined,'inline'),box=el('input'),state=el('span',undefined,'du-state');
  box.type='checkbox';box.checked=row.take;box.disabled=row.state==='refused'||s.busy||s.done;
  box.onchange=()=>{if(box.checked)s.off.delete(row.rel);else s.off.add(row.rel);s.focus=row.rel;duDraw()};   // the list is drawn again: keep the keyboard on this box
  li._box=box;li._rel=row.rel;
  label.append(box,el('span',row.path,'du-path'));
  const result=s.results[row.rel];
  if(result)state.append(el('strong',result.word),result.text?' '+result.text:'');
  else if(row.state==='refused')state.append(el('strong','Refused.'),' '+row.why);
  else if(row.state==='replaces')state.append(el('strong','Replaces'),' '+duOldText(row,s)+'.');
  else state.append(el('strong','New.'));
  if(result&&result.bad)li.classList.add('du-failed');
  li.append(label,el('span',duSize(row.size),'du-size'),state);
  return li;
}
function duDraw(){
  const b=duBox,s=duNow;if(!b||!s)return null;
  const plan=duPlanNow();s.plan=plan;
  b.title.textContent='Upload to '+s.name;
  if(b.folder.value!==s.folderText)b.folder.value=s.folderText;
  b.folder.disabled=s.busy||s.done;
  b.folderMsg.textContent=s.folderError;b.folderMsg.hidden=!s.folderError;
  if(s.folderError)b.folder.setAttribute('aria-invalid','true');else b.folder.removeAttribute('aria-invalid');
  b.says.textContent=s.folderError?'Fix the folder above to see where the files would go.':duSays(plan,s.folder);
  const notes=[...s.notes,...plan.problems].map(t=>el('p',t,'du-note'));
  const news=plan.rows.filter(r=>r.state==='new'),hidden=Math.max(0,news.length-DU_SHOW_NEW);
  const shown=plan.rows.filter(r=>r.state!=='new').concat(news.slice(0,DU_SHOW_NEW));
  if(hidden)notes.push(el('p',`${hidden.toLocaleString()} more new files are not listed one by one. Every file that would replace one, and every refused file, is listed.`,'du-note'));
  b.notes.replaceChildren(...notes);
  const drawn=shown.map(r=>duRow(r,s));
  b.list.replaceChildren(...drawn);
  if(s.focus!=null){const at=drawn.find(li=>li._rel===s.focus);s.focus=null;if(at&&!at._box.disabled)at._box.focus()}
  b.go.textContent=s.done?'Close':s.failed?'Try again':plan.counts.take?'Upload '+duFiles(plan.counts.take):'Upload';
  b.go.disabled=!s.done&&(s.busy||!!s.folderError||!plan.ok);
  b.cancel.textContent=s.busy?'Stop':'Cancel';b.cancel.hidden=!!s.done;
  return plan;
}
/* Open the preview for some files. items: [{rel, size, file}]; source: button, drop or paste; notes: lines to show above the list. */
function duOpen(items,source,notes){
  if(typeof current==='undefined'||!current)return null;
  if(!duCanUpload()){notice('You are looking at an older revision. Go back to the latest one to upload.',true);return null}
  if(!items.length){notice((notes&&notes[0])||'There were no files in that to upload.',true);return null}
  const b=duDialog(),folder=duFolderOpen(),sizes=typeof fileInfo!=='undefined'&&fileInfo&&fileInfo.sizes||{},when={};
  for(const h of current.history||[])if(h&&h.revision)when[h.revision]=h.created;
  duNow={id:current.id,name:current.name,base:current.revision,manifest:current.manifest||{},sizes,limits:current.upload_limits,items,source,
    folderText:folder,folder,folderError:'',off:new Set(),sent:new Map(),results:{},changed:{},when,notes:notes||[],busy:false,stop:false,done:false,failed:false};
  b.folders.replaceChildren(...duFolders(duNow.manifest).slice(0,500).map(f=>{const o=el('option');o.value=f;return o}));
  b.folder.value=folder;b.bar.hidden=true;b.status.textContent='';
  const plan=duDraw();
  if(typeof openDialog==='function')openDialog(b.d);else b.d.showModal();
  (b.go.disabled?b.cancel:b.go).focus();
  duLastChanged(duNow,plan);
  return plan;
}
// When each file to be replaced last changed (file_versions names the revision; the history loaded with the project has its time).
async function duLastChanged(s,plan){
  const paths=plan.rows.filter(r=>r.state==='replaces').map(r=>r.path).slice(0,500);
  if(!paths.length)return;
  try{
    const got=await api('file_versions',{project_id:s.id,paths});
    for(const [p,v] of Object.entries(got.files||{}))if(v&&v.changed)s.changed[p]=v.changed;
    if(duNow===s&&!s.busy&&!s.done)duDraw();
  }catch(e){}   // the size alone is still shown
}
async function duPut(id,hash,bytes){
  let r;
  try{r=await fetch('api/blob/'+hash+'?project='+encodeURIComponent(id),{method:'PUT',headers:{'Content-Type':'application/octet-stream','X-AI-Request':'1'},body:bytes})}
  catch(e){throw typeof apiUnreachable==='function'?apiUnreachable(e):e}
  if(!r.ok)throw Error((await r.json().catch(()=>({}))).error||`The hub refused this file (${r.status}).`);
}
/* Send what is ticked: each file, then one save. Anything that fails leaves nothing saved, and the pop-up stays with the reason. */
async function duSend(){
  const b=duBox,s=duNow;if(!s||s.busy)return false;
  let plan=duPlanNow();
  if(s.folderError||!plan.ok)return false;
  const rows=plan.rows.filter(r=>r.take),total=rows.reduce((n,r)=>n+(r.size||0),0)||1;
  s.busy=true;s.stop=false;s.failed=false;s.results={};
  b.bar.hidden=false;b.bar.max=total;b.bar.value=0;
  duDraw();
  const hashes={},same=[];let done=0,failed='';
  for(let i=0;i<rows.length;i++){
    const row=rows[i];
    if(s.stop)break;
    b.status.textContent=`Sending ${i+1} of ${rows.length}: ${duBase(row.path)}`;
    try{
      const bytes=await row.item.file.arrayBuffer(),h=await sha256(bytes);
      if(row.old&&row.old.hash===h){same.push(row);s.results[row.rel]={word:'Left as it is.',text:'The file that is there has the same contents.'}}
      else{
        if(s.sent.get(row.rel)!==h){await duPut(s.id,h,bytes);s.sent.set(row.rel,h)}   // the bytes that were hashed are the bytes that go
        hashes[row.path]=h;s.results[row.rel]={word:'Sent.',text:'Waiting for the others before anything is saved.'};
      }
    }catch(e){
      failed=(e&&e.message)||'It could not be read or sent.';
      s.results[row.rel]={word:'Failed.',text:failed,bad:true};
      break;
    }
    done+=row.size||0;b.bar.value=done;
    if(duNow!==s)return false;
  }
  const end=(text,opts={})=>{s.busy=false;s.stop=false;Object.assign(s,opts);b.bar.hidden=true;b.status.textContent=text;duDraw();(b.go.disabled?b.cancel:b.go).focus();return !!opts.done};
  if(failed)return end('Nothing was saved, because one file failed: '+failed+' The files already sent are kept ready: fix or untick that file, then try again.',{failed:true});
  if(s.stop)return end('Stopped. Nothing was saved.',{failed:true});
  const saved=rows.filter(r=>hashes[r.path]);
  if(!saved.length){
    for(const r of same)s.results[r.rel]={word:'Left as it is.',text:'The file that is there has the same contents.'};
    return end('Nothing was saved: every ticked file is already in the project with the same contents.',{done:true});
  }
  b.status.textContent='Saving '+duFiles(saved.length)+' as one revision.';
  let got;
  try{got=await api('checkpoint',{project_id:s.id,base_revision:s.base,summary:duSummary(saved,s.folder),hashes,device:'Web browser'})}
  catch(e){
    const why=(e&&e.message)||'The hub did not answer.';
    if(/^Conflict:/.test(why)){
      // Someone saved while the list was open: nothing replaces a file that was not listed as replaced, so read the project again and show the list again.
      try{if(typeof openProject==='function')await openProject(s.id)}catch(x){}
      if(typeof current!=='undefined'&&current&&current.id===s.id){s.base=current.revision;s.manifest=current.manifest||{};s.sizes=typeof fileInfo!=='undefined'&&fileInfo&&fileInfo.sizes||{}}
      s.results={};duLastChanged(s,duPlanNow());
      return end('Nothing was saved: the project changed while this list was open. The list below is checked against the newest revision now. Read it again, then press Try again.',{failed:true});
    }
    if(/Blobs not uploaded yet/.test(why))s.sent.clear();
    for(const r of saved)s.results[r.rel]={word:'Not saved.',text:''};
    return end('Nothing was saved. '+why,{failed:true});
  }
  const left=plan.counts.refused+plan.counts.off+same.length;
  const said=`${duSummary(saved,s.folder)} as revision ${got.revision}`+(left?'. '+left+' left out.':'.');
  for(const r of saved)s.results[r.rel]={word:'Saved.',text:r.state==='replaces'?'It replaced the file that was there.':'New in revision '+got.revision+'.'};
  if(left)end(said+' The list says what happened to each file.',{done:true});   // something was left out: the pop-up stays so it can be read
  else{duClose();notice(said)}                                               // everything in the list was saved: nothing more to read here
  try{if(typeof openProject==='function')await openProject(s.id)}catch(e){}
  return true;
}
/* ---- Where files come from: the Upload files button, a drop, a paste ---- */
function duPicked(files,source,notes){
  return duOpen([...files].map(f=>({rel:f.webkitRelativePath||f.name,size:f.size,file:f})),source||'button',notes);
}
let duDepth=0,duZone=null,duSaid=null;
const duHasFiles=e=>!!(e&&e.dataTransfer&&[...(e.dataTransfer.types||[])].includes('Files'));
function duShowZone(on){
  if(!duZone)return;
  duZone.hidden=!on;
  if(!on){duSaid.textContent='';return}
  const can=duCanUpload(),where=duFolderOpen()||'the top folder';
  duZone.classList.toggle('du-no',!can);
  duZone.replaceChildren(el('strong',can?'Drop to upload into '+where:'Uploading is off for an older revision'),
    el('span',can?'You will see what is new and what would be replaced before anything is sent.':'Go back to the latest revision first.'));
  duSaid.textContent=can?`Drop the files to upload them into ${where}. A list is shown before anything is sent.`:'Uploading is off while you look at an older revision.';
}
function duDragEnter(e){if(!duHasFiles(e))return;e.preventDefault();duDepth++;duShowZone(true)}
function duDragOver(e){if(!duHasFiles(e))return;e.preventDefault();try{e.dataTransfer.dropEffect=duCanUpload()?'copy':'none'}catch(x){}}
function duDragLeave(e){if(!duHasFiles(e))return;duDepth=Math.max(0,duDepth-1);if(!duDepth)duShowZone(false)}
async function duDrop(e){
  if(!duHasFiles(e))return null;
  e.preventDefault();duDepth=0;duShowZone(false);
  if(!duCanUpload()){notice('You are looking at an older revision. Go back to the latest one to upload.',true);return null}
  const list=duDropped(e.dataTransfer);   // read now: the drop's items do not outlive the event
  const got=await duWalk(list),notes=[];
  if(got.left.length)notes.push('Left out, because the hub does not take these folders: '+got.left.slice(0,6).join(', ')+(got.left.length>6?' and '+(got.left.length-6)+' more':'')+'.');
  if(got.more)notes.push(`Only the first ${DU_WALK_MAX.toLocaleString()} files are listed. Upload the rest in a second go.`);
  if(!got.items.length&&!notes.length)notes.push('There were no files in what you dropped.');
  return duOpen(got.items,'drop',notes);
}
// Paste: only while a project's Files tab is shown, only when the clipboard holds files, and never while typing in a field or with a pop-up open.
const duTabShown=()=>typeof currentView!=='undefined'&&currentView==='detail'&&!!$('pane-files')&&!$('pane-files').hidden;
function duPasteWanted(e){
  if(!duTabShown())return false;
  const t=e&&e.target;
  if(t&&(t.isContentEditable||(typeof t.closest==='function'&&t.closest('input,textarea,select,[contenteditable],dialog'))))return false;
  if(typeof document.querySelector==='function'&&document.querySelector('dialog[open]:not(.bs-held)'))return false;
  return !!(e&&e.clipboardData&&e.clipboardData.files&&e.clipboardData.files.length);
}
function duPaste(e){
  if(!duPasteWanted(e))return null;
  e.preventDefault();
  const taken=new Set(),now=new Date(),items=[];
  for(const f of [...e.clipboardData.files]){const name=duPasteName(f,now,taken);taken.add(name);items.push({rel:name,size:f.size,file:f})}
  return duOpen(items,'paste');
}
/* A drop anywhere else (1.299.0): the browser would leave the portal to open the file, with whatever was typed. On a project's page, whatever tab shows, the
   upload list opens; elsewhere nothing is taken and a line says where files go. Places that take files themselves (Talk, a new task, a pop-up) come first. */
let duAny=null,duAnyTimer=0;
function duNoPlace(){
  if(typeof document.querySelector==='function'&&document.querySelector('dialog[open]:not(.bs-held)'))return 'Close this first, then drop the files again.';
  return typeof currentView!=='undefined'&&currentView==='detail'&&typeof current!=='undefined'&&current?'':'To upload, open a project first, then drop the files on it.';
}
const duOwnField=e=>!!(e.target&&typeof e.target.matches==='function'&&e.target.matches('input[type=file]'));
function duAnyShow(text){
  clearTimeout(duAnyTimer);
  if(!text){if(duAny)duAny.hidden=true;return}
  if(!duAny){duAny=el('div','','du-any');duAny.setAttribute('aria-hidden','true');document.body.append(duAny)}
  if(duAny.textContent!==text)duAny.textContent=text;
  duAny.hidden=false;duAnyTimer=setTimeout(()=>{duAny.hidden=true},700);   // a drag that left the window says nothing
}
function duDocOver(e){
  if(e.defaultPrevented||!duHasFiles(e)||duOwnField(e))return;
  e.preventDefault();const no=duNoPlace(),can=!no&&duCanUpload();try{e.dataTransfer.dropEffect=can?'copy':'none'}catch(x){}
  duAnyShow(no||(can?`Drop to upload into ${current.name}, ${duFolderOpen()||'the top folder'}. You see a list first.`:'Uploading is off for an older revision.'));
}
function duDocDrop(e){
  if(e.defaultPrevented||!duHasFiles(e)||duOwnField(e))return null;
  e.preventDefault();duAnyShow('');const no=duNoPlace();
  if(no){notice(no);return null}
  return duDrop(e).catch(x=>notice(x.message,true));
}
function duHint(){
  const hint=$('du-hint');if(hint)hint.hidden=!duCanUpload();
}
function duStart(){
  if(typeof document==='undefined'||!$('pane-files')||!$('upload'))return;
  const pane=$('pane-files'),panel=pane.querySelector('.panel')||pane,heading=pane.querySelector('.panel-heading');
  panel.classList.add('du-host');
  duZone=el('div',undefined,'du-zone');duZone.hidden=true;duZone.setAttribute('aria-hidden','true');
  duSaid=el('p','','sr-only');duSaid.id='du-said';duSaid.setAttribute('aria-live','polite');
  const hint=el('p','To upload, drop files or folders here, paste a file, or use Upload files. You see what is new and what would be replaced before anything is sent.','muted small-note du-hint');
  hint.id='du-hint';hint.hidden=true;
  if(heading&&heading.parentNode)heading.parentNode.insertBefore(hint,heading.nextSibling);else panel.append(hint);
  panel.append(duZone,duSaid);
  pane.addEventListener('dragenter',duDragEnter);pane.addEventListener('dragover',duDragOver);pane.addEventListener('dragleave',duDragLeave);
  pane.addEventListener('drop',e=>{duDrop(e).catch(x=>notice(x.message,true))});
  document.addEventListener('paste',e=>{try{duPaste(e)}catch(x){notice(x.message,true)}});
  document.addEventListener('dragover',duDocOver);document.addEventListener('drop',duDocDrop);
  const f=window.renderDetail;
  if(typeof f==='function')window.renderDetail=function(...args){const r=f.apply(this,args);try{duHint()}catch(e){}return r};
}
if(typeof window!=='undefined'&&!window.dropUploadNoStart)duStart();
