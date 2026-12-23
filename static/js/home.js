/* Home reads the same permission-scoped data as Board, Projects and Approvals. */
let homeBusy=false,homeGeneration=0,homeFocusListener,homeDraw=null,homeFree=null;
/* 1.236.0: on a Home someone arranged (static/js/widgets-arrange.js) each panel marked data-part is a widget of its own: homeShow hands them to
   the widget section and keeps the rest. When the layout changes from one to the other, Home is drawn again from what it last read. */
function homeArranged(){const w=window.AIHubWidgets;return !!(w&&w.arranged&&w.arranged('projects'))}
function homeShow(box,content){
  if(homeArranged()){const map={};for(const n of [...content.querySelectorAll('[data-part]')]){map[n.dataset.part]=n;n.remove()}AIHubWidgets.panels('projects',map)}
  box.replaceChildren(content);
}
function homeKnown(){   // the layout first, so an arranged Home is not drawn twice; a slow answer holds nothing up
  const w=window.AIHubWidgets;if(!w||!w.arranged)return Promise.resolve();
  if(homeFree===null){homeFree=false;w.watch(()=>{const f=homeArranged();if(f!==homeFree){homeFree=f;if(homeDraw&&currentView==='home')homeDraw()}})}
  return Promise.race([Promise.resolve(w.ready).catch(()=>{}),new Promise(r=>setTimeout(r,1500))]);
}
function homeFocused(){const a=document.activeElement,box=$('home-overview');return !!(a&&(box.contains(a)||(a.closest&&a.closest('#home-view [data-part]'))))}
function groupHome(board){
  const rows=[...Object.values(board.columns).flat(),...(board.repeating?.open||[]),...(board.items||[]).filter(t=>t.status==='needs_you')];
  const group=states=>{
    const filtered=rows.filter(t=>states.includes(t.status)).sort((a,b)=>Number(!!b.pickup?.alert)-Number(!!a.pickup?.alert));
    return {total:filtered.length,items:filtered.filter((t,i)=>i<5||t.status==='needs_you'||t.pickup?.alert)};
  };
  return {attention:group(['needs_you']),active:group(['underway','review']),queued:group(['todo'])};
}
function homeButton(label,action,cls='ghost sm'){
  const b=el('button',label,cls);
  b.type='button';b.onclick=run(action);
  return b;
}
function homePanel(title,action,label){
  const panel=el('article',undefined,'panel'),head=el('div',undefined,'panel-heading');
  head.append(el('h2',title));
  if(action)head.append(homeButton(label,action));
  panel.append(head);
  return panel;
}
function homeRow(title,detail,badge,action){
  const row=homeButton('',action,'home-row ghost'),copy=el('span');
  copy.append(el('strong',title),el('small',detail));
  row.append(copy,badge);
  return row;
}
async function homeContinueProject(project=''){
  const who=await portalWho();
  if(!who||!portalMay('board_task_add',who))throw Error('Task creation is unavailable.');
  const signal=portalDeadline();
  const [choices,queue,settings]=await Promise.all([api('list_projects',{},signal),api('board_list',{done:0},signal),portalMay('board_settings',who)?api('board_settings',{},signal):null]);
  const available=choices.filter(p=>!p.archived).map(p=>[p.id,p.name]);
  if(!available.length)throw Error('Create a project first.');
  if(project&&!available.some(([id])=>id===project))throw Error('Project unavailable. Refresh Home.');
  boardAdd({available,queue,settings,project});
}
async function homeRefresh(){
  if(typeof wpShowing==='function'&&wpShowing())return;   // 1.244.0: a page of widgets is open over Home (static/js/widget-pages.js)
  if(typeof hcMode==='function'&&hcMode()==='simple')return hcRefresh();   // 1.196.0: Simpler Home (static/js/home-calm.js)
  if(homeBusy||currentView!=='home'||document.hidden)return;
  const box=$('home-overview'),state=$('home-state'),reload=$('home-refresh');
  if(!box)return;
  const generation=++homeGeneration;
  homeBusy=reload.disabled=true;
  try{
    const who=await portalWho();
    if(!who){if($('home-task'))$('home-task').hidden=true;box.replaceChildren();state.textContent='Could not verify your session. Refresh to reconnect.';return}
    const add=$('home-task');
    const canAdd=portalMay('board_task_add',who);
    if(add&&currentView==='home'){
      add.hidden=!canAdd;
      add.onclick=busyHandler(add,()=>homeContinueProject());
    }
    const data={},failed=new Set();
    const sources=[
      ['board','board_list','Tasks',{done:0}],['inbox','approvals_inbox','Approvals'],['incidents','decision_inbox','Decisions'],
      ['insights','board_insights','Workers and runs'],['list','list_projects','Projects'],
      ['deploys','deploy_pipelines','Deployments'],...(typeof agentAskOpen==='function'?[['asks','agent_asks_list','Waiting agents']]:[]),   // 1.251.0 (static/js/agent-asks.js)
      ...(typeof pplRow==='function'?[['people','people_tasks_list','Tasks for people',{done:0}]]:[])   // 1.259.0 (static/js/people-tasks.js)
    ].filter(([,op])=>portalMay(op,who));
    let pending=sources.length;
    state.textContent='Updating Home...';
    const first=!box.childElementCount;
    const known=homeKnown();
    const refresh=async source=>{
      const [key,op,,args={}]=source;
      try{data[key]=await api(op,args,portalDeadline());failed.delete(key)}
      catch{failed.add(key)}
      await known;
      pending--;
      if(currentView!=='home'||document.hidden)return;
      if(first||!pending)paint();
    };
    function paint(){
      if(generation!==homeGeneration||currentView!=='home'||document.hidden)return;
      const {board,inbox,insights,list,deploys,incidents,asks,people}=data;
      const content=document.createDocumentFragment(),grid=el('div',undefined,'home-grid');
      const openBoard=()=>view('board'),openProjects=()=>$('projects-tab').click();
      const main=el('div',undefined,'home-stack'),seen=$('home-view')||box;   // what was open before, in Home or in the widgets
      const sections=new Map();
      function decision(group,row){
        if(!sections.has(group))sections.set(group,[]);
        sections.get(group).push(row);
      }
      for(const r of (asks?.rows||[]).filter(r=>r.mine&&r.state==='open'))   // 1.251.0: an agent waits for an answer that can be given here
        decision('Agents',homeRow(agentAskTitle(r),[r.computer,r.project_name||r.folder].filter(Boolean).join(' / '),pill('Answer','warn'),()=>agentAskOpen(r.id)));
      if(people)for(const t of pplDue(people.tasks))decision('For you',pplRow(t,'group'));   // 1.259.0: your own tasks that are due or late, with their tick, and what came back to you
      // 1.174.0: one entry per incident (hubstore/decision_inbox.py), opening its review page; the plain list when it cannot be read
      if(incidents&&typeof approvalsDecisionOpen==='function'){
        for(const e of incidents.incidents){
          const detail=[e.project_name!==e.what&&e.project_name,e.asked_by,e.repeats?`came ${e.repeats+1} times`:'',e.invalidated?'changed since you looked':''].filter(Boolean).join(' / ');
          const many=e.kind==='lesson'&&e.waiting>1;   // 1.261.2: sixteen different lessons read as one that "came 33 times"
          decision('Approvals',homeRow(many?`${e.waiting} lessons to keep or drop`:e.what||'Approval requested',many?[e.project_name,'from board reviews'].filter(Boolean).join(' / '):detail,pill(e.kind,e.invalidated?'danger':'warn'),()=>approvalsDecisionOpen(e.key)));
        }
        for(const e of incidents.deferred)
          decision('Deferred',homeRow(e.what||'Deferred decision',`until ${new Date(e.deferred_until*1000).toLocaleString()}`,pill(e.kind),()=>approvalsDecisionOpen(e.key)));
      }
      else for(const item of inbox?.waiting||[]){
        const title=item.what||item.title||item.project_name||'Approval requested';
        const detail=[item.project_name!==title&&item.project_name,item.asked_by].filter(Boolean).join(' / ');
        decision('Approvals',homeRow(title,detail,pill(item.kind,'warn'),()=>{
          if(item.id&&typeof approvalsFocusOn==='function')approvalsFocusOn(item.id);
          approvalsOpen();
        }));
      }
      if(board){
        const groups=groupHome(board),strip=el('div',undefined,'home-totals');
        for(const [label,n,kind,action] of [
          ['Needs you',groups.attention.total,'warn',openBoard],
          ['In progress',groups.active.total,'info',openBoard],
          ['Queued',groups.queued.total,'neutral',openBoard],
          ...(inbox?[['Approvals',inbox.waiting.length,'success',approvalsOpen]]:[])
        ]){
          const b=homeButton('',action,'home-total ghost');
          b.append(el('span',label),el('strong',String(n),n?'home-'+kind:''));
          strip.append(b);
        }
        strip.dataset.part='home-totals';content.append(strip);
        const panel=homePanel('Work queue',openBoard,'Open board');panel.dataset.part='home-queue';

        const running=new Set((insights?.runs||[]).map(r=>r.id));
        const rows=Object.values(groups).flatMap(g=>g.items)
          .filter(t=>t.status==='needs_you'||t.pickup?.alert||!running.has(t.id));
        let shown=0;
  
        for(const task of rows){
          const status=BOARD_COLS.find(([k])=>k===task.status)?.[1]||task.status;
          const alert=task.pickup?.alert;
          const urgent=alert||task.status==='needs_you';
          if(!urgent&&shown++>=7)continue;
          const reason=alert==='unclaimed'?'Waiting for pickup':alert==='stalled'?'Worker check-in overdue':'';
          const row=homeRow(task.title,reason||task.note||task.assignee_label||task.project||'Unassigned',
            pill(status,alert?'warn':BOARD_PILL[task.status]),async()=>{openBoard();await boardOpen(task.id)});
          if(urgent)decision('Tasks',row);else panel.append(row);
        }
        if(!rows.length&&!running.size)panel.append(el('p','No open tasks. Continue a project to get started.','muted'));
        if(insights?.runs?.length){
          const live=homePanel('Running now',openBoard,'All tasks');live.dataset.part='home-running';
          for(const r of insights.runs){
            const bits=[r.phase,r.model,r.limit&&r.used+'/'+r.limit+' requests',r.retries&&r.retries+' retries',r.fixes&&r.fixes+' fixes',r.checkpoint_at&&'Draft saved '+ago(r.checkpoint_at)];
            const timer=pill('',r.limit&&r.used>=r.limit?'warn':'info');
            timer.dataset.started=String(Date.now()-1000*r.elapsed);
            live.append(homeRow(r.title,bits.filter(Boolean).join(' · '),timer,async()=>{openBoard();await boardOpen(r.id)}));
          }
          main.append(live);
        }
        if(panel.childElementCount>1)main.append(panel);

      }
      const side=el('div',undefined,'home-stack');
      if(insights?.checks?.length&&inbox){
        const panel=homePanel('Integration checks',approvalsOpen,'Approvals');panel.dataset.part='home-checks';
        for(const check of insights.checks){
          const row=homeRow(check.project,'Revision '+check.revision+' / '+check.count+' staged / '+ago(check.checked),
            pill(check.stale?'Retest':'Worker passed',check.stale?'warn':'success'),approvalsOpen);
          if(check.stale)decision('Checks to rerun',row);else panel.append(row);
        }
        if(panel.childElementCount>1)side.append(panel);
      }
      const systems=el('details',undefined,'home-systems');systems.dataset.part='home-systems';
      const previous=seen.querySelector('.home-systems');
      systems.open=previous?previous.open:insights?.control?.running===false;
      systems.append(el('summary','Workers and orchestration'+(insights?.workers?' ('+insights.workers.length+')':'')));
      if(insights?.control){
        const c=insights.control,configure=()=>openHubSettings('tasks','board-settings');
        const controller=homePanel('Orchestration',configure,'Configure');
        const describe=entry=>entry.backend==='none'?'Unconfigured':entry.backend+' · '+(entry.model||'Default model');
        controller.append(homeRow('Board',c.parallel+' slots · '+c.review+' review · '+c.max_fixes+' fix rounds',
          pill(c.running?'Enabled':'Paused',c.running?'success':'warn'),configure));
        controller.append(homeRow('Controller',describe(c.controller),pill(c.controller.backend==='none'?'Set up':'Configured','info'),configure));
        controller.append(el('p','Fallback · '+describe(c.fallback)+' · '+(c.lease_minutes?c.lease_minutes+' min lease':'Lease recovery off'),'muted small-note'));
        systems.append(controller);
      }
      if(insights){
        const panel=homePanel('Workers',()=>openHubSettings('infrastructure'),'Infrastructure');
        for(const w of insights.workers.slice(0,4))panel.append(boardWorkerRow(w));
        if(!insights.workers.length)panel.append(el('p','No worker reports yet.','muted'));
        systems.append(panel);
      }
      if(deploys?.projects?.length){   // 1.159.0: saved, pulled, tested and live, and the step that failed (hubstore/deploy_steps.py)
        const panel=homePanel('Deploys',openProjects,'All projects');panel.dataset.part='home-deploys';
        const word={done:'done',passed:'passed',skipped:'skipped',failed:'failed',running:'running',waiting:'waiting'};
        for(const p of deploys.projects){
          for(const h of p.homes){
            const coming=h.state==='approval'&&h.parts;   // 1.241.1: a save still coming in parts asks nothing of anybody
            const steps=coming?coming.words:(h.steps||[]).map(x=>x.step+' '+(word[x.state]||x.state)).join(' · ');
            const detail=(h.failed_step?'Failed at '+h.failed_step+' · ':'')+'Revision '+p.revision+(p.homes.length>1?' on '+h.label:'')+(steps?' · '+steps:'');
            const kind=h.state==='live'?'success':h.state==='failed'?'warn':'info';
            const row=homeRow(p.name,detail,pill(coming?'saving':h.state,kind),()=>openProject(p.project));
            if(h.state==='failed')decision('Failed deployments',row);
            else if(panel.childElementCount<=5)panel.append(row);
          }
        }
        if(panel.childElementCount>1)side.append(panel);
      }
      let attention=null;
      if(sections.size){
        const decisions=homePanel('Needs your attention');decisions.dataset.part='home-attention';
        decisions.classList.add('home-attention');
        for(const [group,rows] of sections){
          const part=el('details',undefined,'home-decisions');
          const key=group.split(' ')[0];
          part.dataset.group=key;
          const previous=seen.querySelector('.home-decisions[data-group="'+key+'"]');
          part.open=previous?previous.open:true;
          part.append(el('summary',group+' ('+rows.length+')'),...rows.slice(0,4));
          if(rows.length>4){
            const more=el('details',undefined,'home-more');
            more.open=!!previous?.querySelector('.home-more[open]');
            more.append(el('summary','Another '+(rows.length-4)),...rows.slice(4));
            part.append(more);
          }
          decisions.append(part);
        }
        attention=decisions;
      }
      // 1.194.1: Needs your attention runs across the whole of Home; the other panels sit in two columns only when Home is wide enough
      // (style.css, Home), and with nothing for the left column the right one's panels share the width.
      if(attention){attention.classList.add('home-wide');grid.append(attention)}
      if(main.childElementCount)grid.append(main);
      if(list){
        const panel=homePanel('Recent projects',openProjects,'All projects');panel.dataset.part='home-recent';
        for(const p of [...list].sort((a,b)=>b.updated-a.updated).slice(0,4)){
          const entry=el('div',undefined,'home-project');
          entry.append(homeRow(p.name,'Revision '+p.revision,timeEl(p.updated),()=>openProject(p.id)));
          if(canAdd&&!p.archived){
            const start=el('button','New task','ghost sm');
            start.type='button';
            start.setAttribute('aria-label','New task for '+p.name);
            start.onclick=busyHandler(start,()=>homeContinueProject(p.id));
            entry.append(start);
          }
          panel.append(entry);
        }
        if(!list.length)panel.append(el('p','Create a project to start sharing work.','muted'));
        side.append(panel);
      }
      if(systems.childElementCount>1)side.append(systems);
      if(side.childElementCount){
        if(!main.childElementCount)side.classList.add('home-wide','home-flow');
        grid.append(side);
      }
      for(const source of sources){
        const [key,,name]=source;
        if(!failed.has(key))continue;
        const notice=el('div',undefined,'home-retry');
        const retry=homeButton('Retry',async()=>{
          if(homeBusy)return;
          if(generation!==homeGeneration)return homeRefresh();
          homeBusy=reload.disabled=retry.disabled=true;
          retry.blur();
          pending++;
          try{await refresh(source)}finally{homeBusy=reload.disabled=retry.disabled=false}
        });
        retry.disabled=pending>0;
        notice.append(el('span',name+' unavailable'),retry);
        content.append(notice);
      }
      content.append(grid);
      homeFocusListener?.abort();
      if(homeFocused()){
        homeFocusListener=new AbortController();
        const active=document.activeElement;
        state.textContent='Updates paused while using Home controls.';
        active.addEventListener('blur',()=>queueMicrotask(()=>{
          if((box.contains(active)||active.isConnected)&&currentView==='home')paint();
        }),{once:true,signal:homeFocusListener.signal});
        return;
      }
      const any=grid.childElementCount;
      homeShow(box,content);
      homeClock();
      state.textContent=pending?'Updating Home...':failed.size?'Some sections could not load.':any?'Updated '+(typeof fmtTime==='function'?fmtTime(new Date()):new Date().toLocaleTimeString()):'No workspace data available for this account.';
    }
    homeDraw=paint;
    if(!pending)paint();
    // Avoid moving existing rows on each response. Surface partial results on a slow refresh.
    const slow=first?null:setTimeout(()=>{if(pending)paint()},1500);
    try{await Promise.all(sources.map(refresh))}finally{clearTimeout(slow)}
  }catch(e){state.textContent='Home could not load. Refresh to retry.'}
  finally{homeBusy=reload.disabled=false}
}
function homeClock(){
  if(currentView!=='home'||document.hidden)return;
  for(const el of document.querySelectorAll('#home-view [data-started]')){
    const s=Math.max(0,Math.floor((Date.now()-Number(el.dataset.started))/1000));
    el.textContent=Math.floor(s/60)+'m '+String(s%60).padStart(2,'0')+'s';
  }
}
if($('home-tab')){
  setInterval(homeClock,1000);
  $('home-tab').onclick=()=>view('home');
  $('home-refresh').onclick=homeRefresh;
  setInterval(()=>{if(currentView==='home'&&!document.hidden)homeRefresh()},15000);
  document.addEventListener('visibilitychange',homeRefresh);
}
