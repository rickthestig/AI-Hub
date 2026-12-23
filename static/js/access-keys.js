/* Keyboard and focus across the portal (hub 1.202.0; UX-ACCESS in docs/orchestration-roadmap.md).
   - Escape in a search or filter box that has text clears the text first (and redraws what it filters); a second Escape then closes the
     dialog or menu as before. This covers every type=search box and any input marked data-query, inside a dialog or not.
   - Closing a dialog returns focus to what opened it. When the page redrew that control meanwhile, focus goes to the control with the
     same id, or the same label in the same place, so keyboard users do not land at the top of the page.
   - A status chip, menu or button state never relies on colour alone: the chips already carry a mark and words (board-views.js); this file
     adds nothing visual.
   Every top-level name here starts with acc. Nothing here uses innerHTML. */
function accQueryBox(n){
  if(!n||n.tagName!=='INPUT'||n.disabled||n.readOnly)return false;
  return (n.type==='search'||(n.dataset&&n.dataset.query!==undefined))&&!!n.value;
}
let accClearedAt=0;
// Escape in a query box with text: clear it, tell its page, and keep the dialog open (pure on the event: exported for the node test).
function accEscape(e){
  if(e.key!=='Escape'||e.defaultPrevented||e.isComposing)return false;
  const t=e.target;if(!accQueryBox(t))return false;
  e.preventDefault();
  t.value='';accClearedAt=Date.now();
  try{t.dispatchEvent(new Event('input',{bubbles:true}))}catch(x){if(typeof t.oninput==='function')t.oninput()}
  return true;
}
/* 1.204.0 (UX-14): focus goes back by what the control is, not only by its words. The opener is remembered with the row it sits in (the
   nearest element with data-id, data-pid, data-key or data-task) and its place among controls with the same label there, and with the list
   it sits in. On close: the opener itself if it is still shown; else the same control in the same row (the row may have moved); else the
   same id; else the same label at the same place in the list; else, when the row is gone, the next row's control or the list's heading, and
   a short notice says why. A control hidden by a closed or hidden ancestor never takes focus. */
const ACC_ROW_ATTRS=['id','pid','key','task'];
function accKids(n){return n&&n.children?[...n.children]:[]}
function accAll(root,pred,out=[]){for(const k of accKids(root)){if(pred(k))out.push(k);accAll(k,pred,out)}return out}
function accLabel(n){return ((n.getAttribute&&n.getAttribute('aria-label'))||n.textContent||'').trim().slice(0,120)}
function accControl(n){return !!n&&(n.tag||String(n.tagName||'').toLowerCase())&&/^(button|a|input|select|textarea|summary)$/i.test(n.tagName||n.tag||'')||!!(n&&n.getAttribute&&(n.getAttribute('role')==='menuitem'||n.getAttribute('tabindex')!=null))}
function accShown(n){
  if(!n||n.isConnected===false||n.disabled)return false;
  for(let x=n;x&&x.nodeType===1;x=x.parentNode)if(x.hidden)return false;
  return true;
}
function accRowOf(n){
  for(let x=n&&n.parentNode;x&&x.nodeType===1;x=x.parentNode)for(const a of ACC_ROW_ATTRS)if(x.dataset&&x.dataset[a])return {node:x,attr:a,value:x.dataset[a]};
  return null;
}
function accRemember(node){
  if(!node||node===document.body)return null;
  let p=node.parentNode;while(p&&p!==document&&p.nodeType===1&&!p.id)p=p.parentNode;
  const label=accLabel(node),row=accRowOf(node);
  const same=root=>accAll(root,x=>accControl(x)&&accLabel(x)===label);
  const list=row&&row.node.parentNode;
  return {node,id:node.id||'',label,parentId:p&&p.id?p.id:'',row:row?{attr:row.attr,value:row.value,index:same(row.node).indexOf(node)}:null,
    listId:list&&list.id?list.id:(p&&p.id?p.id:''),index:p&&p.id?same(p).indexOf(node):-1,
    rows:list?accKids(list).filter(x=>x.dataset&&row&&x.dataset[row.attr]).map(x=>x.dataset[row.attr]):[]};
}
function accBackTarget(saved,doc){
  if(!saved)return null;
  if(accShown(saved.node))return saved.node;
  const byLabel=(root,i)=>{const all=accAll(root,x=>accControl(x)&&accLabel(x)===saved.label&&accShown(x));return all[Math.max(0,i)]||null};
  if(saved.row){
    const rowNode=accAll(doc.body||doc.documentElement,x=>!!(x.dataset&&x.dataset[saved.row.attr]===saved.row.value))[0];
    if(rowNode){const n=byLabel(rowNode,saved.row.index);if(n)return n}
  }
  if(saved.id){const n=doc.getElementById(saved.id);if(accShown(n))return n}
  if(!saved.row&&saved.label&&saved.parentId){const p=doc.getElementById(saved.parentId);const n=p&&byLabel(p,saved.index);if(n)return n}
  if(saved.row&&saved.listId){   // the row is gone: the next row that is still there, else the list's heading
    const list=doc.getElementById(saved.listId);if(!accShown(list))return null;   // 1.258.1: you are on another page, so nothing is known about the list
    const at=saved.rows.indexOf(saved.row.value);
    for(const v of saved.rows.slice(at+1).concat(saved.rows.slice(0,Math.max(0,at)).reverse())){
      const r=accKids(list).find(x=>x.dataset&&x.dataset[saved.row.attr]===v);const n=r&&byLabel(r,0);if(n){n.accGone=true;return n}
    }
    let h=list;for(let x=list;x&&x.nodeType===1;x=x.parentNode){const hh=accKids(x).find(k=>/^h[1-4]$/i.test(k.tagName||k.tag||''));if(hh){h=hh;break}}
    if(h.setAttribute&&!accControl(h))h.setAttribute('tabindex','-1');h.accGone=true;return h;
  }
  return null;
}
const accOpeners=new WeakMap();
{
  // Pages with their own handler for a box (the board's query, the file explorer's filter, Settings) run theirs first; this one clears
  // only what is still not cleared. The early look only notes that Escape reached a box with text, so its dialog stays open either way.
  document.addEventListener('keydown',e=>{if(e.key==='Escape')accClearedAt=accQueryBox(e.target)?Date.now():0},true);   // 1.204.0: a second quick Escape closes
  document.addEventListener('keydown',accEscape);
  // Clearing a query must not also close the dialog it sits in.
  document.addEventListener('cancel',e=>{if(Date.now()-accClearedAt<300){e.preventDefault();accClearedAt=0}},true);
  const P=typeof HTMLDialogElement!=='undefined'?HTMLDialogElement.prototype:null;
  if(P&&!P.accWrapped){
    for(const m of ['showModal','show']){
      const f=P[m];if(typeof f!=='function')continue;
      P[m]=function(...a){
        if(!this.open){
          let at=document.activeElement;if((!at||at===document.body)&&typeof busyPressed!=='undefined')at=busyPressed;   // 1.258.1: a busy button is off, so it has no focus (withBusy in helpers.js)
          if(at&&at!==document.body&&!this.contains(at))accOpeners.set(this,accRemember(at));
        }
        return f.apply(this,a);
      };
    }
    P.accWrapped=true;
  }
  document.addEventListener('close',e=>{
    const d=e.target;if(!d||d.tagName!=='DIALOG')return;
    const saved=accOpeners.get(d);accOpeners.delete(d);if(!saved)return;
    setTimeout(()=>{
      const at=document.activeElement;
      if(at&&at!==document.body&&!d.contains(at))return;   // the page already moved focus somewhere on purpose
      if(saved.node.getAttribute&&saved.node.getAttribute('aria-busy')==='true')return;   // 1.258.1: still at work: it takes the focus back itself when it is done
      const back=accBackTarget(saved,document);if(!back)return;
      const gone=back.accGone;delete back.accGone;
      try{back.focus({preventScroll:true})}catch(x){}
      if(gone&&typeof notice==='function')notice('The item you opened is no longer in this list.');
    },0);
  },true);
}
