/* Conversations that began at a computer, in Talk (hub 1.337.0; hubweb/session_ops.py, docs/talk-with-an-agent.md): the pieces static/js/talk.js puts in its list and its log. A
   turn is what you said, what the agent answered, what it said on the way (folded) and the files of the saves it made. The files come from the hub's own record of each save,
   never from the agent's words; a save nobody can tie to one conversation says so. Every text from a computer or an agent is shown as text or through mdBuild, which builds nodes. */
(()=>{
  const node=(tag,text,cls)=>{const n=document.createElement(tag);if(text!==undefined&&text!==null)n.textContent=text;if(cls)n.className=cls;return n};
  const OPS={add:'Added',change:'Changed',delete:'Removed'},many=(n,one,more)=>n+' '+(n===1?one:more||one+'s');
  const time=t=>typeof timeTag==='function'?timeTag(t,{}):node('span',new Date(t*1000).toLocaleString());
  function file(s,f){
    const li=node('li'),op=node('span',OPS[f.op]||f.op,'talk-op talk-op-'+f.op);li.append(op,' ');
    if(typeof openFileDialog==='function'&&f.hash&&typeof api==='function'){
      const b=node('button',f.path,'link-button');b.type='button';b.setAttribute('aria-label',(OPS[f.op]||f.op)+': '+f.path+(f.op==='delete'?', as it was in revision ':', revision ')+f.revision);
      b.title=f.op==='delete'?'As it was before, in revision '+f.revision:'Open it as it was saved, in revision '+f.revision;
      b.onclick=()=>Promise.resolve(openFileDialog({project_id:s.project,revision:f.revision,path:f.path,hash:f.hash,size:f.size})).catch(e=>notice(e.message,true));li.append(b);
    }else li.append(node('span',f.path));
    return li;
  }
  function save(s){
    const box=node('details',undefined,'talk-save'),head=node('summary'),n=s.files.length+s.more,ul=node('ul');
    head.append(node('span',(s.name||s.project)+', revision '+s.revision+': '),node('span',n?many(n,'file'):'no file changed','muted'));box.open=n>0&&n<=8;
    for(const f of s.files)ul.append(file(s,f));if(s.more)ul.append(node('li','and '+many(s.more,'more file'),'muted'));
    box.append(head);if(n)box.append(ul);return box;
  }
  /** What was saved to the hub, or null. unsure: saves of that computer meanwhile that may be another conversation's. */
  function saves(list,unsure){
    if(!(list||[]).length&&!(unsure||[]).length)return null;
    const box=node('div',undefined,'talk-saves');
    if((list||[]).length){box.append(node('p','Saved to the hub','talk-saves-top'));for(const s of list)box.append(save(s))}
    if((unsure||[]).length){box.append(node('p',"Also saved from this computer meanwhile. The hub can't tell whether it was this conversation or something else there.",'muted small-note'));for(const s of unsure)box.append(save(s))}
    return box;
  }
  function steps(t){
    if(!(t.steps||[]).length)return null;
    const box=node('details',undefined,'talk-steps');box.append(node('summary',many(t.steps.length+(t.earlier||0),'message')+' on the way'));
    if(t.earlier)box.append(node('p',many(t.earlier,'earlier one is','earlier ones are')+' not shown.','muted small-note'));
    for(const x of t.steps)box.append(node('div',x,'talk-plain talk-step'));return box;
  }
  /** One turn as the computer has it. who: the agent's name; rich(text) draws an answer. */
  function turn(t,who,rich,working){
    const box=node('div',undefined,'talk-turn');
    if(t.said){const me=node('div',undefined,'talk-me'),when=node('small',undefined,'muted');me.append(node('span','You wrote: ','sr-only'),node('div',t.said,'talk-plain'));when.append(time(t.at));me.append(when);box.append(me)}
    const it=node('div',undefined,'talk-it'),way=steps(t),kept=saves(t.saves,t.unsure);if(way)it.append(way);
    if(t.answer){it.append(node('span',who+' answered: ','sr-only'),rich(t.answer));if(!working){const f=node('div',undefined,'talk-foot'),at=node('small',undefined,'muted');at.append(time(t.end));f.append(at);it.append(f)}}
    if(working){const p=node('p',undefined,'talk-now'),d=node('span',undefined,'talk-dot');d.setAttribute('aria-hidden','true');p.append(d,node('span',who+' is working on it at that computer'));it.append(p)}
    else if(!t.answer)it.append(node('p','No answer in words.','muted'));
    if(kept)it.append(kept);box.append(it);return box;
  }
  /** What the hub has of one it cannot read: the last task and the last report. */
  function report(r,who,rich){
    const p=r.report,box=turn({said:'',answer:p.text,at:p.at,end:p.at,saves:p.saves},who,rich,!!p.busy);
    if(p.task)box.prepend(node('p','Its last task: '+p.task,'talk-mark muted small-note'));return box;
  }
  /** Turns of a computer beside the messages sent from Talk: each message that ran there takes the turn it became (more), so that nothing shows twice. */
  function merge(sent,said){
    const left=[...said],out=[];
    for(const t of sent){
      const from=(t.claimed||t.at)-10,to=(t.finished||Date.now()/1000)+10,i=t.claimed?left.findIndex(x=>x.at>=from&&x.at<=to):-1;
      out.push({at:t.claimed||t.at,t,more:i>=0?left.splice(i,1)[0]:null});
    }
    for(const s of left)out.push({at:s.at,s});
    return out.sort((a,b)=>a.at-b.at);
  }
  /** The two lists of Talk as one, newest first. on: what is new at the computer in a conversation of Talk. */
  function rows(talks,ses,on){
    return [...talks.map(r=>{const o=(on||{})[r.id];return o&&o.updated>r.updated+30?{...r,updated:o.updated,text:o.text||r.text,state:r.state==='working'||r.state==='waiting'?r.state:o.state||r.state}:r}),
      ...ses.map(s=>({id:s.id,title:s.title,agent:s.agent,computer:s.computer,folder:s.project_name||s.folder,updated:s.updated,created:s.updated,text:s.text,state:s.state,archived:s.closed,new:false,ses:true}))].sort((a,b)=>b.updated-a.updated);
  }
  const both=(a,b)=>{const seen=new Set((a||[]).map(s=>s.project+'/'+s.revision));return [...(a||[]),...(b||[]).filter(s=>!seen.has(s.project+'/'+s.revision))]};
  window.talkSes={turn,report,saves,steps,merge,rows,both,is:id=>/^cs_/.test(id||''),good:id=>/^cs_[\w.:-]{1,80}_[0-9a-f]{12}$/.test(id||'')};
})();
