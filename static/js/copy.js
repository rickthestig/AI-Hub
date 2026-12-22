/* Copy buttons (hub 1.223.0; Q-21 in docs/audits/qol-2026-12-21/usability.md). Loaded after recent-messages.js and before app.js. It needs
   nothing from the other portal scripts, so another page can load it alone. Every top-level name starts with copy or COPY.
   - copyText(text) puts text on the clipboard: navigator.clipboard where the browser allows it, else the older copy command through a
     hidden box (a hub opened over plain http, an older browser).
   - Any element marked data-copy gets a small Copy button: after it when it is a word in a line (an id, an address), in its top right
     corner when it is a block of commands (<pre>). data-copy-label names the thing for a screen reader ("Copy project id"), and
     data-copy-text gives other text to copy than what is shown. The button reads "Copied" for a moment and a status line says "Copied
     project id." so a screen reader hears it. Elements drawn later get theirs too: the page is watched.
   - COPY_KNOWN marks the places the portal already has (project id, the connector address, setup commands, the pickup
     command, webhook, provisioning and admin API addresses, hashes and fingerprints), so their scripts did not have to change.
   - Never a secret that is not shown in full: nothing with dots, bullets or stars standing in for part of it, no password box, and none of
     the boxes that show a new key or code once (.admins-code, .key-hygiene-shown): those have their own Copy beside them. */
const COPY_KNOWN=[
  ['#project-id','project id'],
  ['#connector-url','address'],
  ['#add-computer pre','commands'],
  ['#pane-handoff p.muted code','command'],
  ['#status-warnings pre','command'],
  ['#admin-api-body p.small-note code','address'],
  ['#scim-panel p.small-note code','address'],
  ['#sso-callback code','address'],
  ['.integrations-app>p.small-note>code','address'],
  ['#trackers-body small.muted>code','address'],
  ['#flight-body>p.muted.small-note>code','hash'],
  ['#compliance-shown p.small-note>code','digest'],
  ['#provenance-body p.muted.small-note>code','fingerprint'],
  ['#git-sign-public','public key'],
];
const copyMade=[];
async function copyText(text){
  text=String(text==null?'':text);
  if(!text)return false;
  try{if(typeof navigator==='object'&&navigator.clipboard&&typeof navigator.clipboard.writeText==='function'){await navigator.clipboard.writeText(text);return true}}catch(e){}
  try{
    const at=document.activeElement,ta=document.createElement('textarea');
    ta.value=text;ta.setAttribute('readonly','');ta.setAttribute('aria-hidden','true');ta.tabIndex=-1;ta.className='sr-only';
    (at&&at.closest&&at.closest('dialog[open]')||document.body).append(ta);   // inside an open pop-up, where the page outside it cannot be selected
    ta.select();
    const ok=!!document.execCommand('copy');
    ta.remove();
    if(at&&typeof at.focus==='function')try{at.focus({preventScroll:true})}catch(e){}
    return ok;
  }catch(e){return false}
}
function copyValue(node){
  if(node.dataset&&node.dataset.copyText)return node.dataset.copyText;
  if(/^(INPUT|TEXTAREA)$/.test(node.tagName||''))return String(node.value||'');
  return String(node.textContent||'').trim();
}
/* Places that never get a Copy button from here, whatever they show: a password box, and the boxes that show a new key or code once. */
function copyNever(node){
  if(!node||!node.tagName)return true;
  if(node.tagName==='INPUT'&&/^password$/i.test(node.type||''))return true;
  if(node.classList&&node.classList.contains('admins-code'))return true;
  return !!(node.closest&&node.closest('.key-hygiene-shown'));
}
/* May this element's text be copied now? Not when part of it is hidden behind dots, bullets or stars. */
function copyAllowed(node){
  if(copyNever(node))return false;
  return !/…|\.{3}|[•●∙]|\*{3,}/.test(copyValue(node));
}
function copySaid(host){
  let said=[...host.children].find(n=>n.classList&&n.classList.contains('copy-said'));
  if(!said){said=document.createElement('p');said.className='copy-said sr-only';said.setAttribute('role','status');said.setAttribute('aria-live','polite');host.append(said)}
  return said;
}
/* A Copy button for source (an element, or a function that returns the text). what: the thing's name, for "Copy project id". */
function copyButton(source,what,label){
  const b=document.createElement('button');
  b.type='button';b.className='copy-btn ghost sm';b.textContent=label||'Copy';
  b.setAttribute('aria-label',(label||'Copy')+(what&&!label?' '+what:''));
  b.addEventListener('click',async e=>{
    e.preventDefault();e.stopPropagation();
    const text=typeof source==='function'?source():copyAllowed(source)?copyValue(source):'';
    const ok=await copyText(text);
    clearTimeout(b.copyTimer);
    b.textContent=ok?'Copied':'Not copied';b.classList.toggle('is-copied',ok);
    const host=b.closest&&b.closest('dialog[open]')||document.body;
    const said=copySaid(host);said.textContent='';
    setTimeout(()=>{said.textContent=ok?'Copied'+(what?' '+what:'')+'.':'Could not copy. Select the text and copy it yourself.'},30);
    b.copyTimer=setTimeout(()=>{b.textContent=label||'Copy';b.classList.remove('is-copied')},1800);
  });
  return b;
}
/* Give every marked element under root its button, once; take away buttons whose element has gone. Returns how many were added. */
function copyDecorate(root){
  for(let i=copyMade.length-1;i>=0;i--){const [b,node]=copyMade[i];if(node.isConnected===false){b.remove();copyMade.splice(i,1)}}
  let n=0;
  for(const node of (root||document).querySelectorAll('[data-copy]')){
    if(node.dataset.copyDone)continue;
    if(copyNever(node)){node.dataset.copyDone='never';continue}
    if(!copyAllowed(node))continue;   // part of it is hidden: looked at again on the next sweep, in case the whole value is shown later
    node.dataset.copyDone='1';
    const what=node.dataset.copyLabel||'',b=copyButton(node,what);
    const block=node.tagName==='PRE'?node:node.parentNode&&node.parentNode.tagName==='PRE'?node.parentNode:null;
    if(block&&block.parentNode){
      const wrap=document.createElement('div');wrap.className='copy-block';
      block.parentNode.insertBefore(wrap,block);wrap.append(block,b);
    }else if(node.parentNode)node.parentNode.insertBefore(b,node.nextSibling);
    else continue;
    copySaid(b.closest&&b.closest('dialog')||document.body);   // there before it is first needed
    copyMade.push([b,node]);n++;
  }
  return n;
}
/* Mark the places the portal already has. */
function copyKnown(root){
  let n=0;
  for(const [sel,label] of COPY_KNOWN){
    let found=[];
    try{found=(root||document).querySelectorAll(sel)}catch(e){}
    for(const node of found){
      if(node.dataset.copy!==undefined)continue;
      node.dataset.copy='';node.dataset.copyLabel=label;n++;
    }
  }
  return n;
}
function copyStart(){
  let timer=0;
  const sweep=()=>{timer=0;try{copyKnown(document);copyDecorate(document)}catch(e){}};
  sweep();
  if(typeof MutationObserver==='function'&&document.body)new MutationObserver(()=>{if(!timer)timer=setTimeout(sweep,300)}).observe(document.body,{childList:true,subtree:true});
}
if(typeof document!=='undefined'&&typeof window!=='undefined'&&!window.copyNoStart){
  if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',copyStart,{once:true});else copyStart();
}
