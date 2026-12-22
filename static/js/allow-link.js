/* Allow from the alert (hub 1.72.0, hubstore/allow_links.py): a removal alert's Allow button (static/sw.js) or the Allow link in a Slack, Teams
   or Discord alert opens the portal at #allow/<token>. This opens Settings, Approvals with a panel on top showing that one removal: what was
   asked, by whom, in which project, with Allow, Dismiss and Not now. Opening it changes nothing. Allow asks you to confirm, and to confirm your
   sign-in, like Allow in the list below; the link works once and for a day. route.js sends #allow/<token> here and keeps it in the address
   while the panel is open, so a sign-in comes back to it. Every top-level name here starts with allowLink. */
let allowLinkToken='';
const ALLOW_LINK_RE=/^[A-Za-z0-9_-]{16,64}$/;
const ALLOW_LINK_TITLE='From your alert';
// The address while the panel is open on Settings, Approvals (route.js routeHash), else ''.
function allowLinkHash(){
  const p=$('allow-link-panel');
  return allowLinkToken&&p&&p.isConnected&&currentView==='settings'&&typeof settingsTabs==='object'&&settingsTabs&&settingsTabs.current==='approvals'?'#allow/'+allowLinkToken:'';
}
function allowLinkPanel(){
  let p=$('allow-link-panel');
  if(!p){
    p=el('article',undefined,'panel allow-link');p.id='allow-link-panel';p.setAttribute('aria-labelledby','allow-link-h');p.tabIndex=-1;
    const pane=$('settings-pane-approvals');if(pane)pane.prepend(p);
  }
  return p;
}
function allowLinkHead(p,title,text){
  const h=el('h3',title);h.id='allow-link-h';p.replaceChildren(h);
  if(text)p.append(el('p',text,'muted small-note'));
}
function allowLinkClose(){
  allowLinkToken='';const p=$('allow-link-panel');if(p)p.remove();
  if(typeof routeWrite==='function')routeWrite();
}
function allowLinkCloseButton(p,label){
  const b=el('button',label||'Close','ghost sm');b.type='button';b.onclick=allowLinkClose;
  const bar=el('div',undefined,'actions start');bar.append(b);p.append(bar);
}
function allowLinkWhat(v){return v.what?v.what.charAt(0).toUpperCase()+v.what.slice(1):'A removal'}
function allowLinkSpan(v){
  const m=v.allow_minutes||60,span=typeof approvalsMinutes==='function'?approvalsMinutes(m):m+' minutes';
  return v.for_everyone?'a yes allows removals here for everyone for '+span:'a yes lets this key remove files and restore revisions here for '+span;
}
function allowLinkDecided(v){
  const how=v.decision==='approved'?'allowed':v.decision==='declined'?'dismissed':'';
  return (v.decided_by?' by '+v.decided_by:'')+(how?' ('+how+')':'');
}
// One removal, as the link names it, or why the link can no longer decide.
function allowLinkShow(p,v){
  if(v.state!=='waiting'){
    allowLinkToken='';
    const said={allowed:'Removals are already allowed there, so the agent can simply try again.',
      answered:'This removal was already answered'+allowLinkDecided(v)+'. Nothing waits for your yes here now.',
      used:'This Allow link was already used'+allowLinkDecided(v)+'. Each link works once.',
      expired:'This Allow link ran out: it works for a day after the alert. If the agent still needs to remove files, it asks again.'}[v.state]||'Nothing waits for your yes here now.';
    allowLinkHead(p,ALLOW_LINK_TITLE,said);
    if(v.project_name)p.append(el('p',(v.what?allowLinkWhat(v)+' in ':'In ')+v.project_name+'.','small-note'));
    allowLinkCloseButton(p);
    return;
  }
  allowLinkHead(p,ALLOW_LINK_TITLE+': a removal waits for your yes','Nothing changes until you press Allow. Allow asks you to confirm your sign-in, like Allow in the list below.');
  const row=el('div',undefined,'token-row'),info=el('span',undefined,'row-info'),head=el('span',undefined,'row-title'),actions=el('span',undefined,'row-actions');
  head.append(pill('Removal','danger'),' ',el('strong',allowLinkWhat(v)));
  info.append(head,el('small',[v.project_name,v.asked_by?'asked by '+v.asked_by:'',v.at?ago(v.at):'',allowLinkSpan(v)].filter(Boolean).join(' · '),'muted'));
  const ok=el('button','Allow','primary sm'),no=el('button','Dismiss','danger-ghost sm'),later=el('button','Not now','ghost sm');ok.type=no.type=later.type='button';
  ok.onclick=busyHandler(ok,async()=>{
    const span=typeof approvalsMinutes==='function'?approvalsMinutes(v.allow_minutes||60):(v.allow_minutes||60)+' minutes',asked=allowLinkToken;
    if(!await askYesNo({title:'Allow removals?',text:v.for_everyone?`Allow removals in ${v.project_name} for everyone for ${span}?`:`Let ${v.asked_by} remove files and restore revisions in ${v.project_name} for ${span}?`,yes:'Allow removals'}))return;
    // hub 1.226.0: the question no longer blocks the page, so another link may have opened meanwhile; a yes is only for the one it asked about
    if(asked!==allowLinkToken)throw Error('This Allow link is no longer the one on the page, so nothing was allowed. Open it again and press Allow.');
    const r=await api('approval_link_allow',{token:asked});
    allowLinkFinished(p,`Allowed: ${r.asked_by||v.asked_by} may remove files and restore revisions in ${v.project_name}`+(r.allowed_until?' until '+new Date(r.allowed_until*1000).toLocaleTimeString([],{hour:'numeric',minute:'2-digit'}):'')+'. The agent can try again now.');
  });
  no.onclick=busyHandler(no,async()=>{
    await api('approval_link_dismiss',{token:allowLinkToken});
    allowLinkFinished(p,'Dismissed. The agent stays refused; if it asks again, a new alert comes.');
  });
  later.onclick=allowLinkClose;
  actions.append(ok,no,later);row.append(info,actions);
  const list=el('div',undefined,'rows');list.append(row);p.append(list);
}
function allowLinkFinished(p,said){
  allowLinkToken='';allowLinkHead(p,ALLOW_LINK_TITLE,said);allowLinkCloseButton(p);notice(said);
  if(typeof approvalsLoad==='function')approvalsLoad().catch(e=>notice(e.message,true));
  if(typeof routeWrite==='function')routeWrite();
}
// route.js: #allow/<token>. Opens Settings, Approvals and shows the link's removal on top.
async function allowLinkOpen(token){
  if(typeof openHubSettings!=='function')return;
  openHubSettings();
  if(typeof routeTab==='function')await routeTab(settingsTabs,'approvals');
  if(settingsTabs.current!=='approvals'){notice('Only an owner or a security admin decides removals on this hub.',true);return}
  allowLinkToken=ALLOW_LINK_RE.test(token||'')?token:'';
  const p=allowLinkPanel();
  if(!allowLinkToken){allowLinkHead(p,ALLOW_LINK_TITLE,'That Allow link is not complete. Everything waiting for your yes is listed below.');allowLinkCloseButton(p);return}
  allowLinkHead(p,ALLOW_LINK_TITLE,'Looking up what it asks...');
  let v;
  try{v=await api('approval_link',{token:allowLinkToken})}
  catch(e){allowLinkToken='';allowLinkHead(p,ALLOW_LINK_TITLE,e.message.replace(/\.?$/,'.'));allowLinkCloseButton(p);return}
  allowLinkShow(p,v);
  try{p.focus({preventScroll:true});p.scrollIntoView({block:'start'})}catch(e){}
}
// An alert tapped while the portal is open: static/sw.js sends the page to open here.
if('serviceWorker' in navigator)navigator.serviceWorker.addEventListener('message',e=>{
  const a=e.data&&e.data.allow;
  if(typeof a!=='string'||!/^#allow\/[A-Za-z0-9_-]{16,64}$/.test(a))return;
  if(location.hash===a)allowLinkOpen(a.slice(7)).catch(x=>notice(x.message,true));else location.hash=a;
});
