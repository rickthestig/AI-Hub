/* Home reads the same permission-scoped data as Board, Projects and Approvals. */
let homeBusy=false;
function groupHome(board){
  const rows=[...Object.values(board.columns).flat(),...(board.repeating?.open||[]),...(board.items||[]).filter(t=>t.status==='needs_you')];
  const group=states=>{
    const filtered=rows.filter(t=>states.includes(t.status));
    return {total:filtered.length,items:filtered.slice(0,5)};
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
async function homeRefresh(){
  if(homeBusy||currentView!=='home'||document.hidden)return;
  const box=$('home-overview'),state=$('home-state'),reload=$('home-refresh');
  if(!box)return;
  homeBusy=reload.disabled=true;
  try{
    const who=await portalWho();
    if(!who){if($('home-task'))$('home-task').hidden=true;box.replaceChildren();state.textContent='Could not verify your session. Refresh to reconnect.';return}
    const add=$('home-task');
    if(add&&currentView==='home'){
      add.hidden=!portalMay('board_task_add',who);
      add.onclick=busyHandler(add,async()=>{
        const signal=portalDeadline();
        const [choices,queue,settings]=await Promise.all([api('list_projects',{},signal),api('board_list',{done:0},signal),portalMay('board_settings',who)?api('board_settings',{},signal):null]);
        const available=choices.filter(p=>!p.archived).map(p=>[p.id,p.name]);
        if(!available.length)throw Error('Create a project first.');
        boardAdd({available,queue,settings});
      });
    }
    const missing=[];
    const read=(op,args={})=>portalMay(op,who)?api(op,args,portalDeadline()).catch(()=>{missing.push(op);return null}):null;
    const [board,inbox,insights,list]=await Promise.all([read('board_list',{done:0}),read('approvals_inbox'),read('board_insights'),read('list_projects')]);
    if(currentView!=='home')return;
    const content=document.createDocumentFragment(),grid=el('div',undefined,'home-grid');
    const openBoard=()=>view('board'),openProjects=()=>$('projects-tab').click();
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
      content.append(strip);
      const panel=homePanel('Work queue',openBoard,'Open board');
      const rows=Object.values(groups).flatMap(g=>g.items).slice(0,7);
      for(const task of rows){
        const status=BOARD_COLS.find(([k])=>k===task.status)?.[1]||task.status;
        panel.append(homeRow(task.title,task.note||task.assignee_label||task.project||'Unassigned',
          pill(status,BOARD_PILL[task.status]),async()=>{openBoard();await boardOpen(task.id)}));
      }
      if(!rows.length)panel.append(el('p','No open tasks. Add one on the board to get started.','muted'));
      const main=el('div',undefined,'home-stack');
      if(insights?.runs?.length){
        const live=homePanel('Running now',openBoard,'All tasks');
        for(const r of insights.runs){
          const bits=[r.phase,r.model,r.limit&&r.used+'/'+r.limit+' requests',r.retries&&r.retries+' retries',r.fixes&&r.fixes+' fixes',r.checkpoint_at&&'Draft saved '+ago(r.checkpoint_at)];
          const timer=pill('',r.limit&&r.used>=r.limit?'warn':'info');
          timer.dataset.started=String(Date.now()-1000*r.elapsed);
          live.append(homeRow(r.title,bits.filter(Boolean).join(' · '),timer,async()=>{openBoard();await boardOpen(r.id)}));
        }
        main.append(live);
      }
      main.append(panel);
      grid.append(main);
    }
    const side=el('div',undefined,'home-stack');
    if(inbox?.waiting.length&&!window.AIHubWidgets){
      const panel=homePanel('Decisions',approvalsOpen,'Review');
      for(const item of inbox.waiting.slice(0,3))panel.append(homeRow(item.what||item.title||'Approval requested',item.asked_by||'',pill(item.kind,'warn'),approvalsOpen));
      side.append(panel);
    }
    if(insights?.checks?.length&&inbox){
      const panel=homePanel('Integration checks',approvalsOpen,'Approvals');
      for(const check of insights.checks)panel.append(homeRow(check.project,
        'Revision '+check.revision+' · '+check.count+' staged · '+ago(check.checked),
        pill(check.stale?'Retest':'Worker passed',check.stale?'warn':'success'),approvalsOpen));
      side.append(panel);
    }
    if(insights?.control){
      const c=insights.control,configure=()=>openHubSettings('tasks','board-settings');
      const controller=homePanel('Orchestration',configure,'Configure');
      const describe=entry=>entry.backend==='none'?'Unconfigured':entry.backend+' · '+(entry.model||'Default model');
      controller.append(homeRow('Board',c.parallel+' slots · '+c.review+' review · '+c.max_fixes+' fix rounds',
        pill(c.running?'Enabled':'Paused',c.running?'success':'warn'),configure));
      controller.append(homeRow('Controller',describe(c.controller),pill(c.controller.backend==='none'?'Set up':'Configured','info'),configure));
      controller.append(el('p','Fallback · '+describe(c.fallback)+' · '+(c.lease_minutes?c.lease_minutes+' min lease':'Lease recovery off'),'muted small-note'));
      side.append(controller);
    }
    if(insights){
      const panel=homePanel('Workers',()=>openHubSettings('infrastructure'),'Infrastructure');
      for(const w of insights.workers.slice(0,4))panel.append(boardWorkerRow(w));
      if(!insights.workers.length)panel.append(el('p','No worker reports yet.','muted'));
      side.append(panel);
    }
    if(list){
      const panel=homePanel('Recent projects',openProjects,'All projects');
      for(const p of [...list].sort((a,b)=>b.updated-a.updated).slice(0,4)){
        panel.append(homeRow(p.name,'Revision '+p.revision,timeEl(p.updated),()=>openProject(p.id)));
      }
      if(!list.length)panel.append(el('p','Create a project to start sharing work.','muted'));
      side.append(panel);
    }
    if(side.childElementCount)grid.append(side);
    content.append(grid);
    if(missing.length&&box.childElementCount){
      state.textContent='Connection interrupted. Showing the previous snapshot. Refresh to retry.';
      return;
    }
    if(box.contains(document.activeElement))return;
    box.replaceChildren(content);
    homeClock();
    state.textContent=missing.length?'Some sections could not load. Refresh to retry.':grid.childElementCount?'Updated '+new Date().toLocaleTimeString():'No workspace data available for this account.';
  }catch(e){state.textContent='Home could not load. Refresh to retry.'}
  finally{homeBusy=reload.disabled=false}
}
function homeClock(){
  if(currentView!=='home'||document.hidden)return;
  for(const el of document.querySelectorAll('#home-overview [data-started]')){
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
