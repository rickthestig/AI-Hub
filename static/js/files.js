/* File previews and the file pane / file dialog; device bundle and key forms. */
/* ---- File previews (1.12.0) ----
   Project files are untrusted: any device key can push one and the portal is an admin page. So: text is shown only through text nodes (HTML, XML and SVG
   source stay text; CSV tables and notebooks are built from text nodes too, static/js/file-views.js, hub 1.243.0; Markdown is built from text nodes by static/js/markdown.js, hub 1.103.0); images only through <img> with a data: URL whose MIME type comes from this extension allowlist (scripts in an
   SVG never run inside <img>, and the proxy's CSP allows only 'self' and data: images); nothing is put in a frame or opened as a blob: URL.
   Everything else gets its size and a plain download link to api/blob/<hash>. Sizes are checked before anything is fetched. */
const IMAGE_TYPES={png:'image/png',jpg:'image/jpeg',jpeg:'image/jpeg',gif:'image/gif',webp:'image/webp',bmp:'image/bmp',ico:'image/x-icon',avif:'image/avif',svg:'image/svg+xml'};
const PREVIEW_IMAGE_MAX=10*1024*1024,PREVIEW_TEXT_MAX=2*1024*1024,HIGHLIGHT_MAX=300000;
let fileInfo={sizes:{},parts:new Set()},paneFile=null;
function fileExt(name){const m=/\.([A-Za-z0-9]+)$/.exec(name);return m?m[1].toLowerCase():''}
function codeInto(pre,name,text){
  const lang=text.length<=HIGHLIGHT_MAX&&syntaxFor(name,text);
  pre.dataset.lang=lang||'';
  if(!lang){pre.textContent=text;return}
  const fragment=document.createDocumentFragment();synInto(fragment,text,SYN[lang]);
  pre.replaceChildren(fragment);
}
function searchWords(q){return[...new Set(String(q).toLowerCase().split(/\s+/).map(w=>w.replace(/^["'(]+|["')]+$/g,'')).filter(w=>w.length>1))].slice(0,32)}
function markWords(root,words){
  // Wrap matches of the search words in <mark> by splitting text nodes; never touches HTML. Returns the first mark.
  if(!words.length)return null;
  const re=new RegExp(words.map(w=>{const x=w.replace(/[.*+?^${}()|[\]\\]/g,'\\$&');return words.length>1&&/^[\p{L}\p{N}]{1,3}$/u.test(w)?`(?<![\\p{L}\\p{N}_])${x}(?![\\p{L}\\p{N}_])`:x}).join('|'),'giu');   // 1.312.6: among other words, "on" is marked as a word of its own only, not inside "version"
  const walker=document.createTreeWalker(root,NodeFilter.SHOW_TEXT),nodes=[];let first=null,n;
  while((n=walker.nextNode()))if(!n.parentNode?.closest?.('svg'))nodes.push(n);   // 1.303.0: a drawing takes no <mark>
  for(const node of nodes){
    const text=node.nodeValue;re.lastIndex=0;if(!re.test(text))continue;re.lastIndex=0;
    const frag=document.createDocumentFragment();let end=0;
    for(const m of text.matchAll(re)){frag.append(text.slice(end,m.index));const mk=el('mark',m[0],'hl');first??=mk;frag.append(mk);end=m.index+m[0].length}
    frag.append(text.slice(end));node.replaceWith(frag);
  }
  return first;
}
function previewInfo(box,file,why){
  const n=el('div',undefined,'preview-info');n.append(icon('file','preview-info-ico'));
  const t=el('div');t.append(el('strong',why),el('p',file.size==null?'Size unknown.':fmtBytes(file.size)+' · download to open it.','muted'));
  const a=el('a','Download','button sm');a.href='api/blob/'+file.hash;a.download=file.path.split('/').pop();t.append(a);
  n.append(t);box.replaceChildren(n);
}
async function renderPreview(box,file,words=[]){
  // file: {project_id, revision, path, hash, size, parts}
  const seq=(box._seq=(box._seq||0)+1);
  if(typeof pluginTabsFile==='function')pluginTabsFile(box,file);   // 1.310.0: Open in a plugin (static/js/plugin-tabs.js)
  box.replaceChildren(...skelRows(3));if(typeof wwText==='function')wwText(box,null);if(typeof rdHas==='function')rdHas(box,null);
  const type=IMAGE_TYPES[fileExt(file.path)];
  if(file.parts)return previewInfo(box,file,'Stored in parts: too large to preview.');
  const most=type?PREVIEW_IMAGE_MAX:typeof fvMax==='function'&&fvMax(file.path)||PREVIEW_TEXT_MAX;   // 1.243.0: tables and notebooks have room of their own (static/js/file-views.js)
  if(typeof fvKind==='function'&&fvKind(file.path)==='pdf')return fvPdf(box,file);
  if(typeof offKind==='function'&&offKind(file.path))return offShow(box,file,words);   // 1.334.0: Word, Excel and PowerPoint (static/js/office-files.js)
  if(file.size>PREVIEW_TEXT_MAX&&typeof rdLong==='function'&&await rdLong(box,file,words)||box._seq!==seq)return;   // 1.302.0: long text opens in parts (static/js/long-text.js)
  if(file.size!=null&&file.size>most)return previewInfo(box,file,`Too large to preview here: this kind of file shows up to ${fmtBytes(most)}.`);
  if(file.size!=null&&file.size>PREVIEW_TEXT_MAX&&typeof fvKind==='function'&&fvKind(file.path)==='table')return fvShow(box,file,null,words);   // a large table: its first rows only
  const r=await api('read_file',{project_id:file.project_id,path:file.path,revision:file.revision,...(type?{include_text:false}:{include_base64:false})});
  if(box._seq!==seq)return;
  if(type){
    const img=el('img',undefined,'preview-img');img.alt=file.path;img.decoding='async';
    img.onerror=()=>{if(box._seq===seq)previewInfo(box,file,'This image could not be shown.')};
    img.src=`data:${type};base64,${r.content_base64}`;
    box.replaceChildren(img);if(typeof fmPicture==='function')fmPicture(img);return;   // 1.299.0: its real size on a press (static/js/file-manage.js)
  }
  if(r.text==null)return previewInfo(box,{...file,size:r.size},'Binary file: no preview.');
  if(typeof wwText==='function')wwText(box,file,r.text,words);   // 1.293.0: who wrote each line, and notes on lines (static/js/who-wrote.js)
  if(typeof rdHas==='function')rdHas(box,file);   // 1.302.0: Print, under More (static/js/print-one.js)
  if(typeof fvShow==='function'&&await fvShow(box,file,r.text,words))return;
  if(typeof mdIs==='function'&&mdIs(file.path))return mdPreview(box,file,r.text,words);   // Rendered or Source (static/js/markdown.js)
  const pre=el('pre',undefined,'preview-text');codeInto(pre,file.path,r.text);box.replaceChildren(pre);
  const hit=markWords(pre,words);if(hit)requestAnimationFrame(()=>paneShow(hit));
}
function fileMeta(file){return[file.size==null?'':fmtBytes(file.size),'revision '+file.revision,file.parts?'stored in parts':''].filter(Boolean).join(' · ')}
async function loadFileSizes(){
  const id=current.id,rev=current.selected_revision;
  if(typeof locksRender==='function')locksRender();   // lock badges and the Settings tab's Locks panel (static/js/locks.js, hub 1.30.0)
  if(typeof scratchRender==='function')scratchRender();   // the Settings tab's agent scratchpad (static/js/scratchpad.js, hub 1.31.0)
  if(typeof peopleMembersRender==='function')peopleMembersRender();   // the Settings tab's Members on a multi-user hub (static/js/people.js, hub 1.32.0)
  try{
    const r=await api('file_sizes',{project_id:id,revision:rev});
    if(!current||current.id!==id||current.selected_revision!==rev)return;
    fileInfo={sizes:r.sizes||{},parts:new Set(r.parts_only||[])};
    for(const s of $('files').querySelectorAll('.file-size'))s.textContent=fileInfo.sizes[s.dataset.path]==null?'':fmtBytes(fileInfo.sizes[s.dataset.path]);
    if(paneFile&&paneFile.size==null){paneFile.size=fileInfo.sizes[paneFile.path];$('file-pane-meta').textContent=fileMeta(paneFile)}
    if(typeof explorerSizesReady==='function')explorerSizesReady();   // the Files tab's Explorer (static/js/file-explorer.js, hub 1.103.0)
  }catch{if(current&&current.id===id&&current.selected_revision===rev)fileInfo={sizes:{},parts:new Set()}}  // 1.231.0: another project's sizes stay; an older hub without file_sizes: previews still work, sizes are checked by read_file
}
function resetFilePane(hasFiles){
  paneFile=null;fileInfo={sizes:{},parts:new Set()};
  $('file-pane').hidden=!hasFiles;$('file-pane-name').textContent='No file selected';$('file-pane-meta').textContent='';
  $('file-pane-download').hidden=true;$('file-pane-expand').hidden=true;if($('file-pane-history'))$('file-pane-history').hidden=true;
  $('file-pane-body')._seq=($('file-pane-body')._seq||0)+1;if(typeof pluginTabsFile==='function')pluginTabsFile($('file-pane-body'),null);
  $('file-pane-body').replaceChildren(el('p','Select a file to preview it here.','muted preview-hint'));
}
function projectFile(path){return{project_id:current.id,revision:current.selected_revision,path,hash:current.manifest[path],size:fileInfo.sizes[path],parts:fileInfo.parts.has(path)}}
/* No room for a preview beside the files: they open in the dialog. Goes by the width the files have, not the window's (a phone in desktop mode with the
   whole menu open is 980 px wide with 690 px for the files); the same 820 px as "@container files" in style.css. */
const FILES_SPLIT=820;
function narrowFiles(){
  const at=[...document.querySelectorAll('.files-split')].find(n=>n.offsetWidth>0);
  return at?at.offsetWidth<FILES_SPLIT:matchMedia('(max-width:900px)').matches;
}
async function selectFile(path,button){
  const file=projectFile(path);
  for(const x of $('files').querySelectorAll('.file'))x.classList.toggle('selected',x===button);
  if(narrowFiles())return openFileDialog(file);
  paneFile=file;if(typeof fmFileOpened==='function')fmFileOpened(path);   // 1.299.0: open again when you come back (static/js/file-manage.js)
  $('file-pane-name').textContent=path;$('file-pane-meta').textContent=fileMeta(file);
  const d=$('file-pane-download');d.href='api/blob/'+file.hash;d.download=path.split('/').pop();d.hidden=false;$('file-pane-expand').hidden=false;if($('file-pane-history'))$('file-pane-history').hidden=false;
  await renderPreview($('file-pane-body'),file);
}
async function openFileDialog(file,words=[],fromSearch=false){
  dialogFile=file;$('file-title').textContent=file.path;$('file-meta').textContent=fileMeta(file);
  const d=$('download-file');d.href='api/blob/'+file.hash;d.download=file.path.split('/').pop();
  const open=$('file-open-project');open.hidden=!fromSearch;open.onclick=run(async()=>{shut($('file-dialog'));await openProject(file.project_id,file.revision);showPane('files')});
  openDialog($('file-dialog'));if(typeof fileLinkShown==='function')fileLinkShown(file);   // 1.298.0: its address, and Copy link (static/js/file-link.js)
  if(typeof fmWalkShown==='function')fmWalkShown(file);   // 1.299.0: Previous and Next (static/js/file-manage.js)
  await renderPreview($('file-dialog-body'),file,words);
}
$('file-pane-expand').onclick=run(()=>paneFile&&openFileDialog(paneFile));
$('close-file').onclick=()=>shut($('file-dialog'));
/* ---- A file's history (hub 1.29.0): the revisions that changed it (file_history), who saved each, and a View button that previews that version.
   The History buttons are made here, next to Download, so both portal pages get them without new markup. ---- */
let dialogFile=null;
function fileHistoryButton(anchor,id,box,get){
  if(!anchor||$(id))return null;
  const b=el('button','History','sm');b.id=id;b.type='button';
  anchor.before(b);
  b.onclick=run(()=>{const f=get();if(f)return showFileHistory($(box),f)});
  return b;
}
function fileHistoryLine(v){
  const op=v.op==='add'?'added':v.op==='delete'?'deleted':'changed';
  return[`Revision ${v.revision}`,op,date(v.created),v.by,v.pruned?'history thinned':''].filter(Boolean).join(' · ');
}
const FILE_HISTORY_MAX=500;   // the most versions the hub lists for one file
async function showFileHistory(box,file,n=50){
  const seq=(box._seq=(box._seq||0)+1);
  box.replaceChildren(...skelRows(3));
  let h;
  try{h=await api('file_history',{project_id:file.project_id,path:file.path,limit:Math.min(n+1,FILE_HISTORY_MAX)})}catch{h=null}
  if(box._seq!==seq)return;
  const head=el('div',undefined,'actions start'),back=el('button','Back to the file','sm'),list=el('button','Back to history','sm'),which=el('strong','','file-version');
  back.type=list.type='button';list.hidden=which.hidden=true;which.setAttribute('role','status');head.append(back,list,which);   // which: the version you look at (1.307.0)
  back.onclick=run(()=>renderPreview(box,file.now||file));if(file.now)head.append(el('strong',file.path,'fm-old'));   // now: the file whose older path this is (1.299.0)
  if(!h){box.replaceChildren(head,el('p','This hub keeps no file history.','muted small-note'));return}
  const rows=el('div',undefined,'rows file-history'),version=el('div',undefined,'preview-box');version.hidden=true;
  list.onclick=()=>{version.hidden=true;version._seq=(version._seq||0)+1;rows.hidden=false;list.hidden=which.hidden=true};
  for(const v of h.versions.slice(0,n)){
    const row=el('div',undefined,'token-row');const text=el('div');
    const line=el('p',fileHistoryLine(v));
    if(v.provenance&&typeof provenancePill==='function'){const mark=provenancePill(v.provenance);if(mark)line.append(' ',mark)}   // hub 1.128.0: whether this save is signed (static/js/provenance.js)
    text.append(line);if(v.summary)text.append(el('p',v.summary,'muted small-note'));if(typeof fmMovedHere==='function')text.append(...fmMovedHere(v,box,file));   // 1.299.0
    row.append(text);
    if(v.op!=='delete'&&!v.pruned){
      const view=el('button','View','sm');view.type='button';
      view.onclick=run(async()=>{rows.hidden=true;list.hidden=false;version.hidden=which.hidden=false;which.textContent=`Revision ${v.revision}, ${date(v.created)}`;await renderPreview(version,{...file,revision:v.revision,hash:v.hash,size:v.size,parts:false})});
      row.append(view);
    }
    rows.append(row);
  }
  if(!h.versions.length)rows.append(el('p','No recorded changes to this file yet.','muted small-note'));
  if(h.versions.length>n){   // 1.231.0: the list says when it stops
    const more=el('button','Show older versions','sm');more.type='button';more.onclick=busyHandler(more,()=>showFileHistory(box,file,Math.min(n+100,FILE_HISTORY_MAX)));
    const end=el('div',undefined,'actions start list-end');end.append(more,el('span',`Newest ${n} versions shown.`,'muted small-note'));rows.append(end);
  }else if(n>=FILE_HISTORY_MAX&&h.versions.length>=FILE_HISTORY_MAX)rows.append(el('p',`Newest ${n} versions shown. Older ones are in the project's History.`,'muted small-note list-end'));
  box.replaceChildren(head,...(h.complete?[]:[el('p','Older history is still being filled in.','muted small-note')]),rows,version);
}
fileHistoryButton($('file-pane-download'),'file-pane-history','file-pane-body',()=>paneFile);
fileHistoryButton($('download-file'),'file-dialog-history','file-dialog-body',()=>dialogFile);
// File and section locks (static/js/locks.js), the agent scratchpad (static/js/scratchpad.js) and people (static/js/people.js), loaded from here so the
// portal pages need no change (skipped when static/bundle-core.js already carries them).
if(!window.__AIHUB_BUNDLED){
{const s=document.createElement('script');s.src=new URL('locks.js',document.currentScript.src).href;s.async=false;document.head.append(s)}
{const s=document.createElement('script');s.src=new URL('scratchpad.js',document.currentScript.src).href;s.async=false;document.head.append(s)}
{const s=document.createElement('script');s.src=new URL('people.js',document.currentScript.src).href;s.async=false;document.head.append(s)}
}
function downloadBundle(){if(!deviceBundle)return;const bytes=Uint8Array.from(atob(deviceBundle.zip_base64),c=>c.charCodeAt(0));const url=URL.createObjectURL(new Blob([bytes],{type:'application/zip'}));const a=el('a');a.href=url;a.download=deviceBundle.filename;document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),60000)}
$('download-bundle').onclick=downloadBundle;
$('token-form').onsubmit=run(async()=>{const button=$('token-form').querySelector('button');button.disabled=true;try{const t=await api('create_device_bundle',{label:$('device-name').value,user:($('device-person')||{}).value||''});deviceBundle=t;$('token-value').value=t.token;$('new-token').hidden=false;downloadBundle();await connectionsAgain();notice('Device created. Your ZIP contains the client, instructions, and key. If the download did not start, use Download device ZIP again.')}finally{button.disabled=false}});
$('copy-token').onclick=run(async()=>{await navigator.clipboard.writeText($('token-value').value);notice('Token copied.')});
$('copy-resume').onclick=run(async()=>{await navigator.clipboard.writeText(resumeText());notice('Resume prompt copied.')});
