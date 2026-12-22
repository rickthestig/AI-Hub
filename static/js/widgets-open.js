/* What a widget opens (hub 1.240.0, docs/widgets.md): press a row, a number, a bar or a part of a chart and get to what is behind it.
   widgets.js calls AIHubOpens(kit) once and asks it for three things:

   - places(names): where a row opens, for its reader: a project, a board task, something waiting for a yes, a computer, an audit entry, a memory,
     a skill, a file or a quick task. Each gives {href} (a place with an address of its own, static/js/route.js), {run} (a step the page takes) or
     null, and then the row stays plain text. A place is always one of the hub's own, made from the id the hub sent, never from a name or a text
     someone wrote. A project opens only when it is in the list the viewer may read, and a page only when its tab is there for this role.
     On a person's own page the places are the parts of that page.
   - link(go,label,cls): that place as a real link or button. While a page is being arranged none of them reacts.
   - rows(...): the rows behind a number, a bar or a part, in a pop-up, with what they have in common said above them and a button to the page
     they belong to.
   Everything people wrote is set as text. Its one global is window.AIHubOpens. */
(function(){
'use strict';
window.AIHubOpens=function(kit){
  const {h,btn,frame,say,ME}=kit,SHOWN=200,e=encodeURIComponent;
  const has=name=>typeof window[name]==='function',may=op=>typeof portalMay!=='function'||portalMay(op);
  const tab=name=>{const t=$(name+'-tab');return has('routeGo')&&!(t&&t.hidden)};

  /* ---- the places ---- */
  function places(names){
    if(ME)return {project:id=>names.has(id)&&has('openProject')?{run:()=>openProject({id,name:names.get(id)})}:null,
      file:f=>names.has(f.project)&&has('openProject')?{run:()=>openProject({id:f.project,name:names.get(f.project)})}:null,
      approval:()=>kit.off('me-approvals')?null:part('me-approvals-h'),computer:()=>part('me-keys-h')};
    return {
      project:id=>id&&names.has(id)&&tab('projects')?{href:'#project/'+e(id)}:null,
      task:id=>id&&tab('board')?{href:'#board/task/'+e(id)}:null,
      approval:id=>id&&tab('settings')&&has('approvalsWidgetGo')?{run:()=>approvalsWidgetGo(id)}:null,
      computer:(id,keys)=>(id||keys.length)&&tab('connections')&&has('connections')?{run:()=>openComputer(id,keys)}:null,
      audit:entry=>has('auditTrailEntry')?{here:true,run:()=>audit(entry,names)}:null,   // here: it shows in the same pop-up
      memory:m=>m.name&&tab('memories')&&has('openSearchHit')?{run:()=>openSearchHit('memories',m)}:null,
      skill:name=>name&&tab('skills')&&has('openSearchHit')?{run:()=>openSearchHit('skills',{name})}:null,
      file:f=>names.has(f.project)&&tab('projects')&&has('openFoundFile')?{run:()=>openFoundFile(f,[])}:null,
      handoff:id=>id&&may('prompt_handoff_read')&&has('showFoundTask')?{run:()=>showFoundTask(id)}:null
    };
  }
  /* A part of a person's own page, by its heading. */
  function part(id){
    const n=$(id);if(!n)return null;
    return {run(){
      if(!n.getClientRects().length){say('That part is not on your page now.');return}
      n.tabIndex=-1;n.scrollIntoView({block:'start'});n.focus({preventScroll:true});
    }};
  }
  /* Connect devices at one computer: its heading, or the details of a key that is on no computer yet. */
  async function openComputer(id,keys){
    await connections();
    if(typeof viewTabSets==='object'&&viewTabSets.connections)viewTabSets.connections.select('computers');
    const head=id?[...$('tokens').querySelectorAll('.computer-head')].find(n=>{const small=n.querySelector('.computer-id small');return small&&small.textContent===id}):null;
    if(head){head.tabIndex=-1;head.scrollIntoView({block:'center'});head.focus({preventScroll:true});return}
    const key=typeof connDetails==='object'?keys.find(k=>connDetails.has(k)):'';
    if(key)connShow(key);
  }
  function audit(entry,names){
    if(typeof auditTrailNow==='object'&&!auditTrailNow.built)auditTrailNow.names=Object.fromEntries(names);   // the entry says its project by name
    const {body,actions}=frame('Audit trail entry');
    body.append(auditTrailEntry(entry));
    const more=pageOf('audit'),project=names.has(entry.project)&&tab('projects')?link({href:'#project/'+e(entry.project)},'Open the project','button sm ghost'):null;
    if(more)actions.prepend(link(more.go,'Open '+more.name,'button sm ghost'));
    if(project)actions.prepend(project);
  }

  /* ---- the page a source belongs to ---- */
  const PAGES={projects:['projects','Projects'],saves:['projects','Projects'],computers:['connections','Connect devices'],agents:['connections','Connect devices'],
    handoffs:['connections/tasks','Connect devices'],memories:['memories','Memories'],skills:['skills','Skills'],board:['board','the Board']};
  const MINE={projects:['me-projects-h','Your projects'],saves:['me-projects-h','Your projects'],computers:['me-keys-h','Your computers and apps'],
    waiting:['me-approvals-h','Waiting for your yes','me-approvals'],cost:['me-usage-h','Your usage','me-usage']};
  function pageOf(source){
    if(ME){const m=MINE[source],go=m&&!(m[2]&&kit.off(m[2]))?part(m[0]):null;return go?{go,name:m[1]}:null}
    const p=PAGES[source];
    if(p)return tab(p[0].split('/')[0])?{go:{href:'#'+p[0]},name:p[1]}:null;
    if(source==='waiting')return tab('settings')&&has('openHubSettings')?{go:{run:()=>openHubSettings('approvals')},name:'Approvals'}:null;
    if(source==='audit')return tab('settings')&&has('openHubSettings')?{go:{run:()=>openHubSettings('security','settings-audit')},name:'the audit trail'}:null;
    const usagePop={activity:['usage-days','Usage by day'],cost:['usage-cost','Usage and cost']}[source];
    if(!usagePop||!tab('status')||!has('statusPage')||!has('popupOpen'))return null;
    return {go:{run:async()=>{await statusPage();if(currentView==='status')popupOpen(usagePop[0])}},name:usagePop[1]};
  }

  /* ---- a link or a button ---- */
  function link(go,label,cls){
    const n=h(go.href?'a':'button',label,cls||'widget-go');
    if(go.href)n.href=go.href;else n.type='button';
    n.onclick=ev=>{
      if(kit.resting()){ev.preventDefault();return}
      if(go.href){if(!(ev.ctrlKey||ev.metaKey||ev.shiftKey||ev.altKey))kit.close();return}   // the browser goes to the address; a new tab leaves this page alone
      ev.preventDefault();
      if(!go.here)kit.close();
      Promise.resolve().then(go.run).catch(x=>say(x.message,true));
    };
    return n;
  }

  /* ---- the rows behind something, in a pop-up ---- */
  function table(cols,list){
    const t=h('table',undefined,'widget-table'),head=h('tr'),th=h('thead'),tb=h('tbody');
    for(const c of cols.length?cols.map(x=>x.label):['Name','Detail'])head.append(h('th',c));
    th.append(head);
    for(const r of list)tb.append(line(r));
    t.append(th,tb);return t;
  }
  function line(r){
    const tr=h('tr');
    (r.cells||[r.label,r.detail]).forEach((c,i)=>{const td=h('td',i||!r.go?c:undefined);if(!i&&r.go)td.append(link(r.go,c));tr.append(td)});
    return tr;
  }
  function rows({title,says,list,cols,source,noun,more}){
    const {body,actions}=frame(title,says),box=h('div',undefined,'widget-rows'),page=pageOf(source),n=list.length;
    if(n)box.append(table(cols,list.slice(0,SHOWN)));
    body.append(n?box:h('p','Nothing to show.','muted small-note'),
      h('p',(n>SHOWN?'The first '+SHOWN+' of ':'')+n+' '+(n===1?noun[0]:noun[1])+(more?', the newest: there are more'+(page?' on '+page.name:'')+'.':'.'),'muted small-note'));
    if(page)actions.prepend(link(page.go,'Open '+page.name,'button sm ghost'));
  }
  return {places,link,line,rows,pageOf};
};
})();
