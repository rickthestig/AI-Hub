/* The setup guide's offer on the Projects front page (hub 1.94.0; the guide is static/setup-guide.html, its server side hubweb/setup_guide.py).
   A fresh hub offers the guide in one small panel until the owner finishes it or presses "Don't show this again" (setup_guide_finish done);
   a hub that was already in use before 1.94.0 never shows it. The guide stays in Settings, General either way. Only someone who may run the
   guide sees the panel (portalMay setup_guide_offered: the hub's own account and its owners). Both looks load this script. Every top-level name
   here starts with setupGuideNudge. */
let setupGuideNudgeBox=null,setupGuideNudgeDone=false;
function setupGuideNudgePanel(){
  if(setupGuideNudgeBox)return setupGuideNudgeBox;
  const view=$('projects-view'),bar=view&&view.querySelector('.toolbar');if(!bar)return null;
  const box=el('article',undefined,'panel setup-guide-nudge');box.id='setup-guide-nudge';box.hidden=true;box.setAttribute('aria-labelledby','setup-guide-nudge-title');
  const h=el('h2','Set up your hub');h.id='setup-guide-nudge-title';
  const p=el('p','A few choices decide who may change what, whether work runs in the background and how updates install. Nothing changes until you pick.','muted');
  const row=el('div',undefined,'actions start');
  const open=el('a','Open the setup guide','button primary');open.href='static/setup-guide.html';
  const hide=el('button',"Don't show this again",'ghost');hide.type='button';hide.id='setup-guide-nudge-hide';
  hide.onclick=async()=>{hide.disabled=true;try{await api('setup_guide_finish',{state:'done'});setupGuideNudgeDone=true;p.textContent='Hidden. The setup guide stays in Settings, General.';row.remove()}catch(e){hide.disabled=false}};
  row.append(open,hide);box.append(h,p,row);bar.after(box);
  return setupGuideNudgeBox=box;
}
async function setupGuideNudgeLoad(){
  if(setupGuideNudgeDone||typeof currentView==='undefined'||currentView!=='projects')return;
  try{
    const w=typeof portalWho==='function'?await portalWho():null;
    if(typeof portalMay==='function'&&!portalMay('setup_guide_offered',w)){setupGuideNudgeDone=true;return}
    const d=await api('setup_guide_offered');
    if(!d.offered){setupGuideNudgeDone=true;if(setupGuideNudgeBox)setupGuideNudgeBox.hidden=true;return}
    const box=setupGuideNudgePanel();if(box)box.hidden=false;
  }catch(e){setupGuideNudgeDone=true}   /* an older hub, or a read the hub refused: leave the page as it is */
}
new MutationObserver(()=>setupGuideNudgeLoad()).observe(document.body,{attributes:true,attributeFilter:['data-view']});
addEventListener('load',()=>setTimeout(setupGuideNudgeLoad,300));   // the portal opens on Projects without calling view()
