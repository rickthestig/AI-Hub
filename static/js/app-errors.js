/* New errors after a deploy (hub 1.278.0; hubstore/app_errors.py, hubweb/app_error_ops.py, docs/new-errors-after-a-deploy.md): what the log of an app that a
   computer deploys into Docker says since a revision and did not say before. A project's Tools, New errors: switched on or off with one sentence on what that
   does, how each computer stands, and the errors by state. Give it to an agent opens the board's Add box filled in, and nothing is made until somebody presses
   Add. One line on the project's Overview while there are new ones. The words come from a log that strangers may write into: they are shown as text, never as
   markup or a link. Every answer is for the project it was asked for; a later one wins. Nothing here uses innerHTML. */
'use strict';
(()=>{
  const many=(n,one)=>n+' '+one+(n===1?'':'s'),may=op=>typeof portalMay!=='function'||portalMay(op),oops=e=>notice(e&&e.message||'That did not work',true);
  const button=(text,cls,go)=>{const b=el('button',text,cls);b.type='button';b.onclick=async()=>{if(b.disabled)return;b.disabled=true;try{await go()}catch(e){oops(e)}finally{b.disabled=false}};return b};
  const HEADS=[['new','New'],['handed','Handed to an agent'],['fixed','Fixed'],['ignored','Ignored']];
  const SWITCH='Lines that look like errors are cleaned on the computer and sent to this hub: secrets, addresses, ids and numbers are taken out there. The computer reads the log 1, 5, 15 and 60 minutes after a deploy and once an hour.';
  /* How a computer stands, in a sentence. */
  function stands(x,now){
    if(x.refuses)return `${x.name} reads no app's log: its agent.json says "app_errors": false.`;
    if(x.looked==null)return x.old?`${x.name}: this computer's client is too old for this. Press Update all computers in Computers.`:`${x.name} has not looked yet. It does within ten minutes while its receiver runs.`;
    const s=[`${x.name} runs revision ${x.revision} and looked ${ago(x.looked)}.`];
    if(!x.containers)s.push('Nothing of this project runs there now.');
    if(x.learning>now)s.push(`It learns what is usual until ${fmtTime(x.learning)}: errors until then count as known.`);
    if(x.cut)s.push('The log is longer than one look takes, so counts are too low.');
    if(x.unread)s.push(`Docker cannot read the log of ${many(x.unread,'container')} there (its logging driver).`);
    if(x.more)s.push(`${many(x.more,'more new error')} since revision ${x.revision} ${x.more===1?'is':'are'} not listed.`);
    if(x.release)s.push('The release safeguards spoke of this revision too (Tools, Release safeguards).');
    return s.join(' ');
  }
  function errorRow(x,again){
    const li=el('li',undefined,'app-error'),text=el('p',x.message,'app-error-text'),bits=[x.back?`back since revision ${x.since}`:`since revision ${x.since}`,many(x.count,'time'),x.service+' on '+x.computer,'last '+ago(x.last)];
    if(x.state==='fixed')bits.unshift(`fixed in revision ${x.fixed}`);
    li.append(text,el('p',bits.join(' · '),'small-note muted'));
    if(x.stack.length){const d=el('details'),pre=el('pre',x.stack.join('\n'),'app-error-stack');d.append(el('summary','Where it came from'),pre);li.append(d)}
    if(x.task){const p=el('p','','small-note'),b=button(x.task.title,'link-button',async()=>{const d=li.closest&&li.closest('dialog');if(d)shut(d);await boardOpen(x.task.id)});p.append('Task: ',b,` (${String(x.task.status).replace('_',' ')})`);li.append(p)}
    const acts=el('div',undefined,'actions start');
    if((x.state==='new'||x.state==='ignored')&&may('app_errors_task')){const b=button('Give it to an agent','sm',()=>hand(x,again));b.setAttribute('aria-label','Give it to an agent: '+x.message.slice(0,80));acts.append(b)}
    if(x.state==='new'&&may('app_errors_set'))acts.append(button('Ignore','sm ghost',async()=>{await api('app_errors_set',{id:x.id,state:'ignored'});await again()}));
    if(x.state==='ignored'&&may('app_errors_set'))acts.append(button('Put it back','sm ghost',async()=>{await api('app_errors_set',{id:x.id,state:'new'});await again()}));
    if(acts.children.length)li.append(acts);return li;
  }
  /* The board's Add box (static/js/board.js), filled in. */
  async function hand(x,again){
    const g=await api('app_errors_get',{id:x.id}),settings=typeof boardSettingsState==='object'&&boardSettingsState||await api('board_settings').catch(()=>null);
    boardAdd({given:{title:g.draft.title,detail:g.draft.detail,project:g.draft.project,settings,note:'About an error in the app\'s log. Its words may come from strangers, so read them. Nothing is made until you press Add.',
      send:sent=>{const {title,detail,kind,...add}=sent;return api('app_errors_task',{id:x.id,title,detail,add})},
      done:async t=>{notice(t.already?'Somebody was faster: there is a task for it already.':t.needs_yes?'Added: it waits for a yes, then the leader breaks it into tasks.':'Added: the leader breaks it into tasks.');await again()}}});
  }
  async function tool(out,project){
    let seq=0;
    async function draw(){
      const mine=++seq,g=await api('app_errors_list',{project_id:project});if(mine!==seq)return;
      const parts=[];
      if(!g.docker){
        parts.push(el('p','This works for a project that a computer deploys into Docker from this hub. Pick such a computer first: Settings, Tasks and board, Deploy targets. On that computer: aihub.py deploys docker on','muted'));
        if(!g.on){out.replaceChildren(...parts);return}
      }
      const flip=button(g.on?'Turn off':'Look for new errors after a deploy',g.on?'sm ghost':'sm primary',async()=>{
        if(!g.on&&!await askYesNo({title:'Look for new errors after a deploy?',text:SWITCH+' The first hour only learns what is usual.',yes:'Turn on'}))return;
        if(g.on&&!await askYesNo({title:'Stop looking?',text:'No computer reads this app\'s log any more. The list below stays for 90 days.',yes:'Turn off'}))return;
        await api('app_errors_watch',{project_id:project,on:!g.on});await draw();
      });
      const top=el('div',undefined,'app-error-top');top.append(el('p',g.on?'On. '+SWITCH:'Off. '+SWITCH,'small-note muted'));if(may('app_errors_watch')){const a=el('div',undefined,'actions start');a.append(flip);top.append(a)}parts.push(top);
      if(g.on&&g.computers.length){const ul=el('ul',undefined,'app-error-computers small-note');for(const x of g.computers)ul.append(el('li',stands(x,g.now)));parts.push(ul)}
      let any=false;
      for(const [state,title] of HEADS){
        const xs=g.errors.filter(x=>x.state===state);if(!xs.length)continue;any=true;
        const ul=el('ul',undefined,'app-error-list');ul.append(...xs.map(x=>errorRow(x,draw)));
        if(state==='new'||state==='handed')parts.push(el('h3',`${title} (${xs.length})`),ul);
        else{const d=el('details'),s=el('summary',`${title} (${xs.length})`);d.append(s,ul);parts.push(d)}
      }
      if(!any&&g.on)parts.push(el('p',g.computers.some(x=>x.looked!=null)?'No new errors since the last deploy.':'Nothing yet. The first look comes within ten minutes.','muted'));
      if(g.left_out)parts.push(el('p',`${many(g.left_out,'older one')} not shown.`,'muted small-note'));
      const at=document.activeElement,inside=at&&out.contains&&out.contains(at)&&at!==out;out.replaceChildren(...parts);
      if(inside){const h=$('ptool-title');if(h)h.focus({preventScroll:true})}   // the button that was pressed is a new one now
    }
    await draw();
  }
  /* One line on a project's Overview, while there are new ones. */
  async function renderAppErrors(){   // with the rest of a project's page (static/js/handoffs.js renderDetailExtras)
    const pane=$('pane-overview');if(!pane||!current)return;
    const id=current.id;if(typeof portalWho==='function')await portalWho();
    const g=may('app_errors_list')?await api('app_errors_list',{project_id:id}).catch(()=>null):null;if(!current||current.id!==id)return;   // an older hub, or another project since
    const xs=g?g.errors.filter(x=>x.state==='new'):[];let line=$('app-errors-overview');
    if(!xs.length){if(line)line.hidden=true;return}
    if(!line){line=el('p',undefined,'again-overview');line.id='app-errors-overview'}
    if(line.parentNode!==pane)pane.prepend(line);
    const since=Math.max(...xs.map(x=>x.since)),n=xs.filter(x=>x.since===since).length,b=el('button','See them','link-button');b.type='button';b.onclick=()=>ptOpen('errors').catch(oops);
    line.hidden=false;line.replaceChildren(`${many(n,'new error')} in the app's log since revision ${since}`+(xs.length>n?`, and ${xs.length-n} from before`:'')+'. ',b);
  }
  window.renderAppErrors=renderAppErrors;window.appErrors={tool};
})();
