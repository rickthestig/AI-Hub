/* Tick a box (hub 1.293.0; docs/who-wrote-this.md). In the rendered view of a Markdown file's latest revision, a task-list box can be pressed by somebody whose
   saves go straight in; for anybody else, in an older revision and in an archived project it stays as it was, a picture of a box.
   Presses gather for a moment and go as one ordinary save (patch_files, merged onto the latest), "Ticked in the portal: Buy milk", with Undo, which is
   a save too. A save that did not get through puts the boxes back and says so; one whose answer was lost is asked for again with the same id, so
   nothing is saved twice. mtToggle finds the box's line in the text: it changes one line, reads the file again and takes it only when exactly
   that box changed. Every top-level name starts with mt. */
const MT_WAIT=900,MT_TRIES=60,MT_LINE=/^((?:[ \t]*>)*[ \t]*(?:(?:[-*+]|\d{1,9}[.)])[ \t]+)+\[)([ xX])(?=\][ \t]+)/;
const mtWaiting=new Set();   // what was pressed and is not on its way yet: it goes at once when the tab is left
/** The task boxes of a parsed file in the order they are drawn: [{on, name}]. */
function mtTasks(blocks,out=[]){
  for(const b of blocks||[]){
    if(b.t==='quote'||b.t==='box'||b.t==='more')mtTasks(b.kids,out);
    else if(b.t==='list')for(const it of b.items){
      if(it.task!==null){const p=it.kids.find(k=>k.t==='p'||k.t==='h');out.push({on:it.task,name:p?mdPlain(mdInline(p.text)).replace(/\s+/g,' ').trim():''})}
      mtTasks(it.kids,out);
    }
  }
  return out;
}
/** The text with box k on or off, or null when its line cannot be told for sure. Nothing else in the text changes, line ends included. */
function mtToggle(text,k,on){
  const was=mtTasks(mdParse(text));if(!was[k])return null;if(was[k].on===on)return text;
  const lines=text.split('\n'),at=[];lines.forEach((l,i)=>{if(MT_LINE.test(l))at.push(i)});
  const want=JSON.stringify(was.map((t,i)=>i===k?{...t,on}:t)),order=at.map((line,i)=>[Math.abs(i-k),line]).filter(([,line])=>(MT_LINE.exec(lines[line])[2]!==' ')!==on).sort((a,b)=>a[0]-b[0]).slice(0,MT_TRIES);
  for(const [,i] of order){
    const next=[...lines];next[i]=lines[i].replace(MT_LINE,(m,a)=>a+(on?'x':' '));const t=next.join('\n');
    if(JSON.stringify(mtTasks(mdParse(t)))===want)return t;
  }
  return null;
}
/** now with the boxes that differ between before and after put back, or null when it cannot be told which lines they are: somebody else's words stay. */
function mtBack(before,after,now){
  if(now===after)return before;
  const a=after.split('\n'),b=before.split('\n'),n=now.split('\n'),bare=l=>l.replace(/\r$/,''),out=[...n];
  const at=(ls,l)=>{const r=[];ls.forEach((x,i)=>{if(bare(x)===l)r.push(i)});return r};
  for(let i=0;i<a.length;i++)if(a[i]!==b[i]){
    const l=bare(a[i]),was=at(a,l),is=at(n,l);if(was.length!==is.length)return null;
    const k=is[was.indexOf(i)];out[k]=bare(b[i])+(n[k].endsWith('\r')?'\r':'');
  }
  return out.join('\n');
}
/** What the save says it did, from the text before and after. */
function mtSummary(before,after){
  const a=mtTasks(mdParse(before)),b=mtTasks(mdParse(after)),names=on=>b.filter((t,i)=>a[i]&&a[i].on!==t.on&&t.on===on).map(t=>[...(t.name||'a box')].slice(0,80).join(''));
  const list=x=>x.slice(0,3).join(', ')+(x.length>3?` and ${x.length-3} more`:''),yes=names(true),no=names(false);
  return yes.length?'Ticked in the portal: '+list(yes)+(no.length?'; unticked: '+list(no):''):'Unticked in the portal: '+list(no);
}
function mtId(){const a=new Uint8Array(8);crypto.getRandomValues(a);return 'portal-tick-'+[...a].map(b=>b.toString(16).padStart(2,'0')).join('')}
async function mtSend(file,base,content,summary){
  const args={project_id:file.project_id,base_revision:base,summary,edits:[{path:file.path,content}],merge:true,device:'Portal',event_id:mtId()};
  try{return await api('patch_files',args)}catch(e){if(!e||!e.unreachable)throw e;await new Promise(y=>setTimeout(y,1500));return api('patch_files',args)}
}
function mtMay(a,file){return !!a&&a.may_edit&&!a.archived&&a.review!=='propose'&&a.revision===file.revision}
/** For mdPreview: null, or {start(): the text to draw now, box(node, item): each box as it is drawn}. */
function mtBoxes(box,file,text,words){
  if(typeof edAccess!=='function'||!/\[[ xX]\]/.test(text))return null;
  const st={base:text,now:text,rev:file.revision,boxes:[],may:false,busy:false,timer:0};box._mt=st;
  const here=()=>box._mt===st&&st.boxes.some(c=>box.contains(c));
  const show=()=>{const t=mtTasks(mdParse(st.now));st.boxes.forEach((c,i)=>{if(t[i])c.checked=t[i].on})};
  const enable=()=>{for(const c of st.boxes)c.disabled=!st.may};
  const press=(k,c)=>{
    const next=mtToggle(st.now,k,c.checked);
    if(next===null){c.checked=!c.checked;notice('This box could not be found in the file\'s text. Press Edit to change it.',true);return}
    st.now=next;mtWaiting.add(st);clearTimeout(st.timer);st.timer=setTimeout(save,MT_WAIT);
  };
  const save=async()=>{
    clearTimeout(st.timer);mtWaiting.delete(st);if(st.busy||st.now===st.base)return;
    st.busy=true;const before=st.base,from=st.rev;let after=st.now,summary=mtSummary(before,after),r=null;
    try{
      r=await mtSend(file,from,after,summary);
      while((r.merged_over||[]).length&&st.now!==after){const more=st.now;r=await mtSend(file,from,more,mtSummary(after,more));after=more;summary=mtSummary(before,after)}   // pressed meanwhile: it goes too, before others' words are drawn
      st.base=after;st.rev=r.revision;
      if(box._ww&&box._ww.file===file)box._ww.text=after;
      const mixed=(r.merged_over||[]).length>0;await mtMoved(file,r,mixed,box);
      notice(summary.replace(' in the portal','')+'.',false,{ms:typeof UNDO_MS==='number'?UNDO_MS:10000,action:{label:'Undo',run:()=>undo(before,after,r.revision,mixed)}});
      if(mixed){st.now=st.base;if(here())await renderPreview(box,file,words)}   // others saved meanwhile: draw what is in the project now
    }catch(e){st.now=st.base;show();notice('Not saved, so the box is back as it was. '+(e&&e.message||''),true)}
    finally{st.busy=false}
    if(st.now!==st.base)save();
  };
  const undo=async(before,after,rev,mixed)=>{
    const now=mixed?(await api('read_file',{project_id:file.project_id,path:file.path,revision:rev,include_base64:false})).text:after,text=mtBack(before,after,now);
    if(text===null)throw Error('Others changed the same lines, so this cannot be undone here. Press the boxes again instead.');
    const r=await mtSend(file,rev,text,'Undo: '+mtSummary(before,after));await mtMoved(file,r,(r.merged_over||[]).length>0,box);
    const o=box._ww;if(o&&o.file.project_id===file.project_id&&o.file.path===file.path&&!wwOpen(box))await renderPreview(box,file,words);   // drawn again since, perhaps
    notice('Undone.');
  };
  st.save=save;
  return {
    start(){
      st.boxes=[];
      Promise.resolve().then(async()=>{   // once the boxes are drawn
        if(!st.boxes.length)return;
        if(!st.may){let a=await edAccess(file.project_id).catch(()=>null);if(a&&a.may_edit&&a.revision!==st.rev)a=await edAccess(file.project_id,true).catch(()=>null);st.may=mtMay(a,file)}
        enable();
      });
      return st.now;
    },
    box(c,item){const k=st.boxes.push(c)-1,p=item.kids.find(x=>x.t==='p'||x.t==='h');c.setAttribute('aria-label',p?mdPlain(mdInline(p.text)):'Task');c.onchange=()=>press(k,c)}
  };
}
/** The file is at a new revision: the page's own idea of the project goes along, without drawing it again under the person's hand. */
async function mtMoved(file,r,mixed,box){
  const was=file.revision;if(typeof edAccessCache!=='undefined')edAccessCache.delete(file.project_id);
  file.revision=r.revision;if(r.hashes&&r.hashes[file.path])file.hash=r.hashes[file.path];file.size=undefined;
  if(mixed)await edAfterSave(file);   // others saved as well: the list of files is drawn again (static/js/file-editor.js)
  else if(typeof current!=='undefined'&&current&&current.id===file.project_id&&current.selected_revision===was&&current.revision===was){
    const d=await api('get_project',{project_id:file.project_id,history_limit:200,include_context:true}).catch(()=>null);
    if(d&&current&&current.id===d.id&&current.revision===was){current=d;if(d.manifest[file.path]){file.hash=d.manifest[file.path];file.revision=d.revision}if(typeof projectRevisionSaid==='function')projectRevisionSaid();if(typeof renderHistory==='function')renderHistory()}
  }
  if(typeof fxh!=='undefined'&&fxh&&fxh.project&&fxh.project.id===file.project_id&&fxh.project.revision===was){
    const p={...fxh.project,revision:file.revision,manifest:{...fxh.project.manifest,[file.path]:file.hash}};fxh.project=p;fxCache.set(p.id+'@'+p.revision,p);
  }
  if(paneFile===file){$('file-pane-meta').textContent=fileMeta(file);$('file-pane-download').href='api/blob/'+file.hash}
  if(dialogFile===file){$('file-meta').textContent=fileMeta(file);$('download-file').href='api/blob/'+file.hash}
  if(typeof fxh!=='undefined'&&fxh&&fxh.file===file){fxh.pmeta.textContent=fileMeta(file);fxh.dl.href='api/blob/'+file.hash}
  if(typeof wwPlaces!=='undefined')for(const p of wwPlaces){   // the same file in the pane under the dialog, or the other way round
    const o=p.box._ww;if(p.box===box||!o||o.file.project_id!==file.project_id||o.file.path!==file.path||wwOpen(p.box))continue;
    if(o.file!==file)Object.assign(o.file,{revision:file.revision,hash:file.hash,size:undefined});
    await renderPreview(p.box,o.file,o.words).catch(()=>{});
  }
}
if(typeof document!=='undefined'&&document.addEventListener)document.addEventListener('visibilitychange',()=>{if(document.hidden)for(const s of [...mtWaiting])s.save()});
