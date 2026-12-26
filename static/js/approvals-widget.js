/* Approvals on the Projects front page (hub 1.82.0): a small panel that lists what waits for your yes, read from the same approvals inbox as
   Settings, Approvals (hubstore/approvals.py approvals_inbox). It says how many wait and of which kinds, and shows the oldest few with the very
   buttons Settings, Approvals gives them (approvals.js approvalsRow: Approve and Decline, Allow and Dismiss, Enter its code, Show changes,
   Open it), so a yes asks the same question, needs the same fresh sign-in and passes the same role checks on the hub. Pressing an item's name
   opens Settings, Approvals at that item; All approvals opens the tab. Only someone who may read the inbox sees the panel (portalMay
   approvals_inbox: the hub's own account, its owners, and admins whose role includes approvals). It refreshes every 30 seconds while Projects
   shows and the browser tab is visible, when you come back to the tab, and after every decision (approvals.js approvalsLoad paints it). Both
   looks load this script. The panel is a .panel, so the see-through setting (hub 1.77.0) applies to it like the other panels. Every top-level
   name here starts with approvalsWidget or APPROVALS_WIDGET. */
const APPROVALS_WIDGET_FRONT=4,APPROVALS_WIDGET_EVERY=30000;   // rows on the front page; how often it looks again while Projects shows
const APPROVALS_WIDGET_KINDS={deploy:['deploy','deploys'],removal:['removal','removals'],signin:['computer asking to sign in','computers asking to sign in'],
  update:['hub update','hub updates'],skill:['skill version','skill versions'],memory:['memory change','memory changes'],git:['pull request','pull requests'],
  push:['Git push','Git pushes'],tracker:['issue','issues'],change:['proposed change','proposed changes'],clash:['clash to settle','clashes to settle'],
  lesson:['lesson','lessons'],folder:['folder to allow','folders to allow'],tools:['request for tools','requests for tools'],plan:['plan to look at','plans to look at'],peer:['change from another hub','changes from other hubs']};
let approvalsWidgetBox=null,approvalsWidgetBusy=false,approvalsWidgetAllowed=null,approvalsWidgetShown=false;
function approvalsWidgetKind(item){const k=item.kind==='git'&&item.offer===true?'push':item.kind;return [k,APPROVALS_WIDGET_KINDS[k]||[String(k),String(k)]]}
// What waits, by kind, oldest kind first: "1 deploy, 2 removals".
function approvalsWidgetSummary(waiting){
  const counts=new Map();
  for(const i of waiting){const [k,words]=approvalsWidgetKind(i);const c=counts.get(k)||{words,n:0};c.n++;counts.set(k,c)}
  return [...counts.values()].map(({words,n})=>n+' '+(n===1?words[0]:words[1])).join(', ');
}
function approvalsWidgetPanel(){
  if(approvalsWidgetBox)return approvalsWidgetBox;
  const anchor=$('toggle-archived');if(!anchor)return null;
  const box=el('article',undefined,'panel approvals-widget');box.id='approvals-widget';box.hidden=true;box.setAttribute('aria-labelledby','approvals-widget-title');
  const head=el('div',undefined,'panel-heading'),title=el('div'),h=el('h2','Approvals');h.id='approvals-widget-title';
  const sum=el('p','','muted approvals-widget-summary');sum.id='approvals-widget-summary';
  title.append(h,sum);
  const all=el('button','All approvals','sm ghost');all.type='button';all.id='approvals-widget-all';all.onclick=()=>approvalsWidgetGo('');
  head.append(title,all);
  const list=el('div',undefined,'approvals-widget-list');list.id='approvals-widget-list';list.setAttribute('role','list');
  box.append(head,list);
  const now=$('now-front');
  if(!(window.AIHubWidgets&&AIHubWidgets.place('approvals',box)))(now&&now.parentNode===anchor.parentNode.parentNode?now:anchor.parentNode).before(box);   // above Agents now: what needs you first; 1.92.0: in the widget section (static/js/widgets.js)
  return approvalsWidgetBox=box;
}
// One waiting item: its name opens it in Settings, Approvals; its buttons are Settings, Approvals' own.
function approvalsWidgetRow(item){
  const full=approvalsRow(item),title=full.querySelector('.row-title'),actions=full.querySelector('.row-actions');
  const row=el('div',undefined,'approvals-widget-row');row.setAttribute('role','listitem');row.dataset.approvalId=item.id;
  const open=el('button',undefined,'approvals-widget-open');open.type='button';
  const facts=[item.project_name,item.asked_by?'asked by '+item.asked_by:'',ago(item.at)].filter(Boolean).join(' · ');
  if(title)open.append(title);
  open.append(el('small',facts,'muted'));
  open.title='Open it in Settings, Approvals';
  open.onclick=()=>approvalsWidgetGo(item.id);
  row.append(open);if(actions)row.append(actions);
  return row;
}
function approvalsWidgetPaint(inbox){
  if(approvalsWidgetAllowed===false||!inbox||typeof approvalsRow!=='function')return;
  const box=approvalsWidgetPanel();if(!box)return;
  const waiting=Array.isArray(inbox.waiting)?inbox.waiting:[],n=waiting.length,list=$('approvals-widget-list');approvalsWidgetN=n;
  $('approvals-widget-summary').textContent=n?`${n} waiting for your yes: ${approvalsWidgetSummary(waiting)}.`:'Nothing is waiting for your yes.';
  $('approvals-widget-title').textContent=n?`Approvals (${n})`:'Approvals';
  box.classList.toggle('is-clear',!n);box.classList.toggle('is-waiting',!!n);
  const shown=waiting.slice(0,APPROVALS_WIDGET_FRONT),rows=shown.map(approvalsWidgetRow);
  if(typeof approvalsManyBar==='function'){const some=[...shown];some.partial=true;const bar=approvalsManyBar(rows,some,approvalsWidgetLoad);if(bar)rows.unshift(bar)}   // 1.263.0 (static/js/approvals-many.js)
  if(n>shown.length){const more=el('button',`+${n-shown.length} more`,'sm ghost approvals-widget-more');more.type='button';more.onclick=()=>approvalsWidgetGo('');rows.push(more)}
  list.replaceChildren(...rows);list.hidden=!n;
  box.hidden=false;
  if(!approvalsWidgetShown){approvalsWidgetShown=true;if(currentView===($('home-view')?'home':'projects'))anim(box,[{opacity:0,transform:'translateY(6px)'},{opacity:1,transform:'none'}],{duration:260})}
}
/* 1.307.0: another part of Home read a number that this list does not show: look now, not at the next half minute. Once for each new number. */
let approvalsWidgetN=null,approvalsWidgetSaid=null;
function approvalsWidgetHeard(n){
  if(!Number.isFinite(n)||n===approvalsWidgetSaid)return;
  approvalsWidgetSaid=n;if(approvalsWidgetBox&&n!==approvalsWidgetN)setTimeout(approvalsWidgetLoad,0);
}
async function approvalsWidgetLoad(){
  if(approvalsWidgetBusy||document.hidden||currentView!==($('home-view')?'home':'projects')||typeof approvalsRow!=='function')return;
  if(window.AIHubWidgets&&AIHubWidgets.off('approvals'))return;   // 1.92.0: taken off Projects: no reads until it is put back
  approvalsWidgetBusy=true;
  try{
    const w=typeof portalWho==='function'?await portalWho():null;
    approvalsWidgetAllowed=typeof portalMay!=='function'||portalMay('approvals_inbox',w);
    if(!approvalsWidgetAllowed){if(approvalsWidgetBox)approvalsWidgetBox.hidden=true;return}
    const inbox=await api('approvals_inbox');
    if(approvalsWidgetBox&&typeof panelNote==='function')panelNote(approvalsWidgetBox,null);
    approvalsWidgetPaint(inbox);
    if(typeof approvalsCount==='function')approvalsCount(inbox.count);
  }catch(e){panelNote(approvalsWidgetPanel(),e,'what waits for your yes',approvalsWidgetLoad)}   // quiet on an older hub, and for a role that may not read it
  finally{approvalsWidgetBusy=false}
}
// Settings, Approvals at one item (approvals.js shows it once the tab has loaded), or the whole tab.
function approvalsWidgetGo(id){
  if(typeof openHubSettings!=='function')return;
  if(id&&typeof approvalsFocusOn==='function')approvalsFocusOn(id);
  openHubSettings('approvals');
}
setInterval(approvalsWidgetLoad,APPROVALS_WIDGET_EVERY);
document.addEventListener('visibilitychange',approvalsWidgetLoad);
new MutationObserver(()=>approvalsWidgetLoad()).observe(document.body,{attributes:true,attributeFilter:['data-view']});
if(window.AIHubWidgets?.watch)AIHubWidgets.watch(()=>{if(!approvalsWidgetBox)approvalsWidgetLoad()});   // 1.285.0: put on Home just now: read at once
addEventListener('load',()=>setTimeout(approvalsWidgetLoad,200));   // the portal opens on Projects without calling view()
