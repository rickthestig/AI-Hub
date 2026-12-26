/* A link to one file (hub 1.298.0, docs/file-editor.md "A link to one file"): #file/<project id>/<path, encoded as one part>.
   static/js/route.js keeps this address while the large file pop-up (files.js) or the large canvas (canvas-edit.js) shows a file as it is now, and opens it again:
   over the project's Files, or over the page it was opened from when that is still there. An older revision, a file opened from inside another pop-up and a canvas
   that was never saved have no address. Every top-level name starts with fileLink. */
let fileLinkAt=null,fileLinkButton=null;   // what the file pop-up shows, {id, path}, when that has an address
function fileLinkHash(id,path,at){   // at: a heading of a Markdown file (1.302.0), as a last part that starts with ~
  try{return '#file/'+[id,path,...(at?['~'+at]:[])].map(s=>encodeURIComponent(s).replace(/[!'()*]/g,c=>'%'+c.charCodeAt(0).toString(16).toUpperCase())).join('/')}catch(e){return ''}   // a bracket at the end would be cut off where a link is pasted into a text
}
function fileLinkCovers(d){return typeof document.querySelectorAll==='function'&&[...document.querySelectorAll('dialog[open]')].some(x=>x!==d&&!x._closing&&!(typeof bsHeld==='function'&&bsHeld(x)))}
/* The newest as far as this page knows: a project's page says which revision it shows; for the rest the list of projects does. */
function fileLinkNewest(file){
  if(current&&current.id===file.project_id&&current.selected_revision===file.revision)return current.selected_revision===current.revision;
  const p=[current,...(typeof projects==='object'&&projects||[])].filter(x=>x&&x.id===file.project_id);
  return p.every(x=>!x.revision||file.revision>=x.revision);
}
/** The file that is open large and has an address: {id, path, canvas}, or null. */
function fileLinkOpen(){
  const c=typeof cvE==='object'?cvE:null;
  if(c&&c.dialog.open&&!c.dialog._closing)return c.linked&&!c.old&&!c.fresh?{id:c.project.id,path:c.path,canvas:true}:null;
  const d=$('file-dialog');return d&&d.open&&!d._closing?fileLinkAt:null;
}
function fileLinkNow(){const f=fileLinkOpen();return f?fileLinkHash(f.id,f.path,f.at):''}
function fileLinkUrl(){const h=fileLinkNow();return h?location.origin+location.pathname+(location.search||'')+h:''}
function fileLinkWrite(){if(typeof routeWrite==='function')routeWrite(typeof fmStepping==='function'&&fmStepping()?'replace':'')}   // 1.299.0: Next file takes the address over, so Back closes the pop-up
/* The file pop-up opened, or shows another file (files.js). */
function fileLinkShown(file){
  const d=$('file-dialog');fileLinkAt=!fileLinkCovers(d)&&fileLinkNewest(file)?{id:file.project_id,path:file.path,...(file.anchor?{at:file.anchor}:{})}:null;$('file-dialog-body')._rdAnchor=file.anchor||'';   // read-view.js goes to it
  if(!d.fileLinkWatched){d.fileLinkWatched=true;d.addEventListener('close',()=>{if(!d.open)fileLinkWrite()})}
  if(!fileLinkButton&&typeof copyButton==='function'&&$('file-open-project')){fileLinkButton=copyButton(fileLinkUrl,'link to this file','Copy link');fileLinkButton.id='file-dialog-link';$('file-open-project').after(fileLinkButton)}
  if(fileLinkButton)fileLinkButton.hidden=!fileLinkAt;
  fileLinkWrite();
}
/* A canvas opened large (canvas-edit.js). */
function fileLinkCanvas(st){st.linked=!fileLinkCovers(st.dialog);if(typeof cvState==='function')cvState(st);fileLinkWrite()}
/* Going to an address closes what is open over the page, but not what it names: another file comes into the same pop-up. */
function fileLinkKeeps(d,hash){
  if(!/^#file\//.test(hash||''))return false;
  const now=fileLinkOpen();
  if(d.id==='cv-dialog')return !!now&&!!now.canvas&&routePlace(hash)===routePlace(fileLinkNow());
  return d.id==='file-dialog'&&!!now&&!now.canvas;
}
function fileLinkWhy(e){   // the hub's no in plain words; anything else, a hub that cannot be asked too, says itself what it is
  return /not found|no such|access|member|allowed/i.test(e&&e.message||'')?Error('This file cannot be opened: its project is not here any more, or you have no access to it.'):e;
}
/** Open what an address names. What goes wrong is thrown, once the project (or the page before) shows. */
async function fileLinkGo(id,path){
  const mine=routeSeq,late=()=>mine!==routeSeq,now=fileLinkOpen(),at=routeEntry();
  if(now&&now.id===id&&now.path===path&&!now.at)return;
  if(!(routeReady&&at&&at.base!==undefined&&at.base===routePlace(routeViewHash()||''))){   // Forward, where it was opened from is still the page under it
    if(!(currentView==='detail'&&current&&current.id===id&&current.selected_revision===current.revision)){
      try{await routeGo('#project/'+encodeURIComponent(id)+'/files')}catch(e){throw fileLinkWhy(e)}
      if(late()||!current||current.id!==id)return;
    }
    if(at&&at.base!==undefined){const e={...at,base:routePlace(routeViewHash()||'')};delete e.bi;routeKeep(e,location.hash)}   // the page under it is another one now
  }
  let p;try{p=await fxLoadProject(id)}catch(e){throw fileLinkWhy(e)}
  if(late())return;
  const has=x=>Object.prototype.hasOwnProperty.call(p.manifest,x),cut=has(path)?-1:path.lastIndexOf('/~'),anchor=cut>0&&has(path.slice(0,cut))?path.slice(cut+2):'';if(anchor)path=path.slice(0,cut);   // a heading in it
  if(!path)throw Error('This address does not name a file.');
  if(!has(path))throw Error(`${path} is not in ${p.name} any more. It was moved, renamed or deleted.`);
  if(typeof cvOpen==='function'&&cvIs(path)){
    const d=$('file-dialog');if(d&&d.open){d._closing=false;d.close()}
    const st=await cvOpen({project_id:id,path},{look:true,still:()=>!late()});
    if(!st&&!late()&&!fileLinkOpen())routePut(routeViewHash()||'');   // not a canvas that can be read: it was opened as text, or not at all
    return;
  }
  openFileDialog({project_id:id,revision:p.revision,path,hash:p.manifest[path],size:p.sizes[path],parts:p.parts.has(path),...(anchor?{anchor}:{})}).catch(e=>notice(e.message,true));   // what is in it may still be loading
}
