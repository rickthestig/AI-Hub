/* A link to this page, and a code to open it on your phone (hub 1.223.0; Q-13 and feature idea 12 in
   docs/audits/qol-2026-12-21/usability.md). Loaded after copy.js and before app.js. Every top-level name starts with viewLink.
   The link is the page's own address with the place static/js/route.js keeps after the #: the page, its tab, the open project with its tab
   and revision, a Settings part, and since this version an open board task (#board/task/<id>). It is an address inside this hub only: it
   lets nobody in. The pop-up says so, shows the address with a Copy link button (static/js/copy.js), and draws it as a QR code with the
   hub's own encoder (static/qr-code.js, window.aihubQRSvg), so nothing is sent anywhere to make it. It opens from the link button in the
   quick tools (every page, phone too) and from Jump to; a board task's pop-up has its own Copy link under its title. */
function viewLinkUrl(){
  const here=typeof routeHash==='function'?routeHash():null;
  return location.origin+location.pathname+(location.search||'')+(here===null||here===undefined?location.hash||'':here);
}
function viewLinkPlace(){
  let place='';
  try{place=typeof polishPlace==='function'?polishPlace():''}catch(e){}
  if(typeof routeHash==='function'&&/^#board\/task\//.test(routeHash()||''))return 'the open task on the Board';
  const file=typeof fileLinkOpen==='function'?fileLinkOpen():null;   // 1.298.0
  if(file)return file.path;
  return place?place:'Home';
}
function viewLinkLocal(){return /^(localhost|127\.|\[?::1\]?$)/i.test(location.hostname||'')}
function viewLinkOpen(){
  if(typeof document.querySelector==='function'&&document.querySelector('dialog[open]:not(.bs-held)')&&!(typeof fileLinkOpen==='function'&&fileLinkOpen()&&!fileLinkCovers($(fileLinkOpen().canvas?'cv-dialog':'file-dialog'))))return false;   // never over another pop-up, but for a file with an address (1.298.0)
  let d=document.getElementById('view-link-dialog');
  if(d&&d.open)return false;
  if(!d){
    d=el('dialog',undefined,'view-link-dialog');d.id='view-link-dialog';d.setAttribute('aria-labelledby','view-link-title');
    const h=el('h2','Link to this page');h.id='view-link-title';
    const what=el('p',undefined,'muted');what.id='view-link-what';
    const row=el('div',undefined,'view-link-row'),box=el('input');
    box.id='view-link-url';box.readOnly=true;box.setAttribute('aria-label','Address of this page');box.spellcheck=false;
    box.onfocus=()=>box.select();
    row.append(box,typeof copyButton==='function'?copyButton(()=>box.value,'link','Copy link'):el('span'));
    const fig=el('figure',undefined,'view-link-qr'),pic=el('div'),cap=el('figcaption',undefined,'muted small-note');
    pic.id='view-link-code';cap.id='view-link-cap';fig.append(pic,cap);
    const note=el('p','The link is an address inside this hub. It gives no access by itself: whoever opens it has to sign in, and sees only what they are allowed to see.','muted small-note');
    const acts=el('div',undefined,'actions'),close=el('button','Close');close.type='button';close.onclick=()=>shut(d);acts.append(close);
    d.append(h,what,row,fig,note,acts);
    d.addEventListener('cancel',e=>{e.preventDefault();shut(d)});
    document.body.append(d);
  }
  const url=viewLinkUrl();
  document.getElementById('view-link-url').value=url;
  document.getElementById('view-link-what').textContent='Opens '+viewLinkPlace()+' in this hub.';
  const pic=document.getElementById('view-link-code'),cap=document.getElementById('view-link-cap');
  pic.replaceChildren();
  let drawn=false;
  try{if(typeof window.aihubQRSvg==='function'){pic.append(window.aihubQRSvg(url,'QR code of this page\'s address'));drawn=true}}catch(e){}
  pic.hidden=!drawn;
  cap.textContent=!drawn?'This address is too long to draw as a code. Copy the link instead.'
    :viewLinkLocal()?'Open on your phone: this hub is opened by this computer\'s own address here, which a phone cannot reach. Open the hub by its network address first.'
    :'Open on your phone: point its camera at this code.';
  openDialog(d);
  return true;
}
/* An open board task cannot reach the quick tools (its pop-up covers the page), so its pop-up carries its own Copy link. */
function viewLinkTask(id){
  const d=document.getElementById('board-task-dialog'),head=d&&d.querySelector('.dialog-head');
  if(!head||!d.open||typeof copyButton!=='function')return null;
  let b=document.getElementById('view-link-task');
  if(!b){b=copyButton(()=>location.origin+location.pathname+(location.search||'')+'#board/task/'+encodeURIComponent(b.dataset.task||''),'link to this task','Copy link');b.id='view-link-task';head.append(b)}
  b.dataset.task=String(id);
  return b;
}
function viewLinkStart(){
  if(typeof window.boardOpen==='function'){
    const f=window.boardOpen;
    window.boardOpen=function(id,...rest){const p=f.call(this,id,...rest);Promise.resolve(p).then(r=>{if(r===false)return;try{viewLinkTask(id)}catch(e){}},()=>{});return p};
  }
  if(typeof hubToolButton==='function')hubToolButton({id:'hub-tool-link',label:'Link to this page',order:40,run:()=>viewLinkOpen(),
    paths:['M10 14a4 4 0 0 0 5.7 0l3-3a4 4 0 0 0-5.7-5.7l-1 1','M14 10a4 4 0 0 0-5.7 0l-3 3a4 4 0 0 0 5.7 5.7l1-1']});
  window.jumpToExtras=window.jumpToExtras||[];
  window.jumpToExtras.push(()=>[{label:'Copy a link to this page, or open it on your phone',hint:'Action',run:()=>viewLinkOpen()}]);
}
if(typeof document!=='undefined'&&typeof window!=='undefined'&&!window.viewLinkNoStart)viewLinkStart();
