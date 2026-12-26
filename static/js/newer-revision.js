/* A newer revision of the project you have open (hub 1.312.6): saved by somebody else, an agent or another computer. One quiet line says so, with a button that
   shows it. The page is never drawn again by itself, so nothing you read or write moves. It asks for the newest row of the history (project_history), every 30
   seconds and when you come back to the tab, only while the page shows its newest revision. What this page saved itself says nothing: those answers are heard
   (nrHeard, from api() in base.js). Every top-level name starts with nr or NR. */
const NR_EVERY=30000,NR_SAVE=2500;   // NR_SAVE: a save of this page may be in the hub before its answer is here
const NR_SAVES=new Set(['patch_files','checkpoint','restore_revision','start_page_write','project_notes_merge']);   // by name: many reads name the newest revision too
const nrOwn=new Map();   // project -> the newest revision this page made
let nrAsked=0,nrBusy=false;
function nrHeard(op,args,data){
  const id=args&&args.project_id,rev=data&&data.revision;
  if(id&&Number.isInteger(rev)&&!args.dry_run&&NR_SAVES.has(op))nrOwn.set(id,Math.max(rev,nrOwn.get(id)||0));
}
function nrClear(){$('newer-revision')?.remove()}
function nrOn(){return !document.hidden&&currentView==='detail'&&!!current&&current.selected_revision===current.revision&&portalMay('project_history')}
async function nrNewest(id){const r=await api('project_history',{project_id:id,before:0,limit:1});return r.history[0]?.revision||0}
async function nrLook(){
  if(nrBusy||!nrOn())return;
  nrBusy=true;nrAsked=Date.now();
  try{
    const id=current.id,news=n=>nrOn()&&current.id===id&&n>current.revision&&n>(nrOwn.get(id)||0);
    let n=await nrNewest(id);if(!news(n))return;
    await new Promise(r=>setTimeout(r,NR_SAVE));if(news(n))nrSay(n);
  }catch(e){}   // away or signed out: the banner for that says it
  finally{nrBusy=false}
}
function nrSay(n){
  let p=$('newer-revision');const words=`Revision ${n} is there. `;
  if(p){if(p.firstChild.textContent!==words)p.firstChild.textContent=words;return}
  p=el('p',undefined,'muted small-note');p.id='newer-revision';p.setAttribute('role','status');
  const go=el('button','Show it','link-button');go.type='button';go.onclick=busyHandler(go,()=>openProject(current.id));
  p.append(el('span',words),go);$('historical-banner').before(p);
}
if(typeof document.addEventListener==='function'){
  setInterval(nrLook,NR_EVERY);
  document.addEventListener('visibilitychange',()=>{if(Date.now()-nrAsked>NR_EVERY/2)nrLook()});
}
