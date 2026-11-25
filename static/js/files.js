/* File previews and the file pane / file dialog; device bundle and key forms. */
/* ---- File previews (1.12.0) ----
   Project files are untrusted: any device key can push one and the portal is an admin page. So: text is shown only through text nodes (HTML, XML,
   Markdown and SVG source stay text); images only through <img> with a data: URL whose MIME type comes from this extension allowlist (scripts in an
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
  const re=new RegExp(words.map(w=>w.replace(/[.*+?^${}()|[\]\\]/g,'\\$&')).join('|'),'gi');
  const walker=document.createTreeWalker(root,NodeFilter.SHOW_TEXT),nodes=[];let first=null,n;
  while((n=walker.nextNode()))nodes.push(n);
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
  box.replaceChildren(...skelRows(3));
  const type=IMAGE_TYPES[fileExt(file.path)];
  if(file.parts)return previewInfo(box,file,'Stored in parts: too large to preview.');
  if(file.size!=null&&file.size>(type?PREVIEW_IMAGE_MAX:PREVIEW_TEXT_MAX))return previewInfo(box,file,'Too large to preview here.');
  const r=await api('read_file',{project_id:file.project_id,path:file.path,revision:file.revision,...(type?{include_text:false}:{include_base64:false})});
  if(box._seq!==seq)return;
  if(type){
    const img=el('img',undefined,'preview-img');img.alt=file.path;img.decoding='async';
    img.onerror=()=>{if(box._seq===seq)previewInfo(box,file,'This image could not be shown.')};
    img.src=`data:${type};base64,${r.content_base64}`;
    box.replaceChildren(img);return;
  }
  if(r.text==null)return previewInfo(box,{...file,size:r.size},'Binary file: no preview.');
  const pre=el('pre',undefined,'preview-text');codeInto(pre,file.path,r.text);box.replaceChildren(pre);
  const hit=markWords(pre,words);if(hit)requestAnimationFrame(()=>hit.scrollIntoView({block:'center'}));
}
function fileMeta(file){return[file.size==null?'':fmtBytes(file.size),'revision '+file.revision,file.parts?'stored in parts':''].filter(Boolean).join(' · ')}
async function loadFileSizes(){
  const id=current.id,rev=current.selected_revision;
  try{
    const r=await api('file_sizes',{project_id:id,revision:rev});
    if(!current||current.id!==id||current.selected_revision!==rev)return;
    fileInfo={sizes:r.sizes||{},parts:new Set(r.parts_only||[])};
    for(const s of $('files').querySelectorAll('.file-size'))s.textContent=fileInfo.sizes[s.dataset.path]==null?'':fmtBytes(fileInfo.sizes[s.dataset.path]);
    if(paneFile&&paneFile.size==null){paneFile.size=fileInfo.sizes[paneFile.path];$('file-pane-meta').textContent=fileMeta(paneFile)}
  }catch{fileInfo={sizes:{},parts:new Set()}}  // an older hub without file_sizes: previews still work, sizes are checked by read_file
}
function resetFilePane(hasFiles){
  paneFile=null;fileInfo={sizes:{},parts:new Set()};
  $('file-pane').hidden=!hasFiles;$('file-pane-name').textContent='No file selected';$('file-pane-meta').textContent='';
  $('file-pane-download').hidden=true;$('file-pane-expand').hidden=true;
  $('file-pane-body')._seq=($('file-pane-body')._seq||0)+1;
  $('file-pane-body').replaceChildren(el('p','Select a file to preview it here.','muted preview-hint'));
}
function projectFile(path){return{project_id:current.id,revision:current.selected_revision,path,hash:current.manifest[path],size:fileInfo.sizes[path],parts:fileInfo.parts.has(path)}}
const narrowFiles=()=>matchMedia('(max-width:900px)').matches;
async function selectFile(path,button){
  const file=projectFile(path);
  for(const x of $('files').querySelectorAll('.file'))x.classList.toggle('selected',x===button);
  if(narrowFiles())return openFileDialog(file);
  paneFile=file;
  $('file-pane-name').textContent=path;$('file-pane-meta').textContent=fileMeta(file);
  const d=$('file-pane-download');d.href='api/blob/'+file.hash;d.download=path.split('/').pop();d.hidden=false;$('file-pane-expand').hidden=false;
  await renderPreview($('file-pane-body'),file);
}
async function openFileDialog(file,words=[],fromSearch=false){
  $('file-title').textContent=file.path;$('file-meta').textContent=fileMeta(file);
  const d=$('download-file');d.href='api/blob/'+file.hash;d.download=file.path.split('/').pop();
  const open=$('file-open-project');open.hidden=!fromSearch;open.onclick=run(async()=>{shut($('file-dialog'));await openProject(file.project_id,file.revision);showPane('files')});
  openDialog($('file-dialog'));
  await renderPreview($('file-dialog-body'),file,words);
}
$('file-pane-expand').onclick=run(()=>paneFile&&openFileDialog(paneFile));
$('close-file').onclick=()=>shut($('file-dialog'));
function downloadBundle(){if(!deviceBundle)return;const bytes=Uint8Array.from(atob(deviceBundle.zip_base64),c=>c.charCodeAt(0));const url=URL.createObjectURL(new Blob([bytes],{type:'application/zip'}));const a=el('a');a.href=url;a.download=deviceBundle.filename;document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),60000)}
$('download-bundle').onclick=downloadBundle;
$('token-form').onsubmit=run(async()=>{const button=$('token-form').querySelector('button');button.disabled=true;try{const t=await api('create_device_bundle',{label:$('device-name').value});deviceBundle=t;$('token-value').value=t.token;$('new-token').hidden=false;downloadBundle();await connections();notice('Device created. Your ZIP contains the client, instructions, and key. If the download did not start, use Download device ZIP again.')}finally{button.disabled=false}});
$('copy-token').onclick=run(async()=>{await navigator.clipboard.writeText($('token-value').value);notice('Token copied.')});
$('copy-resume').onclick=run(async()=>{await navigator.clipboard.writeText(resumeText());notice('Resume prompt copied.')});
