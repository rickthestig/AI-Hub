/* Not saved yet (hub 1.277.0; hubstore/unsaved.py, hubweb/unsaved_ops.py, docs/not-saved-yet.md): how many files of a project's folder on a computer are not on
   the hub, since when and at which revision. A fold at the top of a project's Overview, a computer's Details, a row in Home's Needs attention when
   something has waited long (static/js/home.js reads it), and a person's own page. Save it now asks that computer to save as at the end of an agent's turn, after a yes that says what happens; while
   an agent is at work there it asks whether to save anyway. The hub knows counts and no name of a file; what a computer answered is shown as text. While a
   request is under way the page looks again every few seconds, and a late answer never replaces a newer one. */
'use strict';
(()=>{
  const SOON=3000,FAR=15000,mine=!!$('me-unsaved-panel'),op=n=>mine?{unsaved_list:'me_unsaved'}[n]||'me_'+n:n,may=n=>mine||typeof portalMay!=='function'||portalMay(n);
  const many=(n,one)=>n+' '+one+(n===1?'':'s'),unsavedOops=e=>notice(e&&e.message||'That did not work',true),put=(x,t)=>{if(x.textContent!==t)x.textContent=t};
  const button=(text,cls,go)=>{const b=el('button',text,cls);b.type='button';b.onclick=go;return b},shownNow=x=>{const d=x.closest&&x.closest('dialog');return x.isConnected!==false&&(!d||d.open!==false)};
  /* "yesterday 18:20", "today 09:05", else the date and time, by the person's own clock. */
  function dayTime(t,now){
    const day=x=>typeof fmtDate==='function'?fmtDate(x):String(Math.floor(x/86400));
    return day(t)===day(now)?'today '+fmtTime(t):day(t)===day(now-86400)?'yesterday '+fmtTime(t):fmtDateTime(t);
  }
  const waits=x=>x.changed+x.added+x.deleted;
  function files(x){
    const kinds=[[x.changed,'changed'],[x.added,'new'],[x.deleted,'deleted']].filter(k=>k[0]),n=waits(x),least=x.part?'at least ':'';
    return kinds.length===1?`${least}${kinds[0][0]} ${kinds[0][1]} ${n===1?'file':'files'}`:`${least}${n} files (${kinds.map(k=>k.join(' ')).join(', ')})`;
  }
  /* One folder in a sentence, without its computer's name. */
  function said(x,now){
    const at=`at revision ${x.revision}${x.behind?` (${x.behind} behind)`:''}`,n=waits(x);
    let t=n?`${files(x)} not saved since ${dayTime(x.since,now)}, ${at}`:x.part?`nothing found so far, but not all looked at, ${at}`:x.clash?at:x.behind?`nothing unsaved, ${at}`:'in step';
    if(x.clash)t+=`. ${many(x.clash,'file')} changed there and on the hub, and ${x.clash===1?'waits':'wait'} for a choice on that computer`;
    if(!x.awake)t+=`. That is as of ${dayTime(x.seen,now)}: the computer is off`;
    else if(x.busy)t+='. An agent is at work there now';
    return t;
  }
  const who=(x,all)=>x.name+(x.person?` (${x.person})`:'')+(all&&all.filter(y=>y.device===x.device&&y.project===x.project).length>1&&x.folder_name?`, folder ${x.folder_name}`:'');
  const QUIET={old:"This computer's client is too old to say. Press Update all computers in Computers.",off:'It is switched off for this computer (Computers, Details).',refuses:'It says nothing: its agent.json says "report_unsaved": false.',waits:'It has not said anything yet. It does within half an hour while its receiver runs.'};
  /* A save that did not go through because an agent was at work there; once that agent is done it is an ordinary folder again. */
  const held=(x,now)=>!!x.ask&&x.ask.state==='working'&&(x.busy||now-x.ask.done<120);
  function askSaid(x,now){
    const a=x.ask;if(!a||a.state==='working'&&!held(x,now))return '';
    if(a.state==='asked')return x.awake?`Asked ${x.name} to save. That can take a minute.`:`Waits until ${x.name} is back. It is dropped after 7 days.`;
    return a.state==='done'?a.note:a.state==='working'?a.note:'Not saved: '+(a.note||'no reason given').replace(/([^.!?])$/,'$1.');
  }
  /* What the hub knows, for whoever shows it. args: a project, or none. */
  function feed(args){
    const f={now:null,draws:[],looks:()=>false,load};let seq=0,timer=0;
    const again=ms=>{clearTimeout(timer);timer=setTimeout(()=>{if(!f.looks())return;if(document.hidden)again(ms);else load().catch(()=>{})},ms)};
    async function load(){
      const place=++seq;clearTimeout(timer);let g;
      try{g=await api(op('unsaved_list'),args)}catch(e){if(place!==seq)return;if(!f.now)throw e;again(FAR);return}   // later again: what is shown stays
      if(place!==seq)return;
      f.now=g;for(const d of f.draws)d(g);
      const going=g.folders.filter(x=>x.ask&&x.ask.state==='asked');if(going.length)again(going.some(x=>x.awake)?SOON:FAR);
    }
    return f;
  }
  async function saveNow(f,row,anyway){
    const x=row.x;
    const more=`It saves ${files(x)} of the folder ${x.folder_name||x.project_name} as a new revision, as at the end of an agent's turn. What others saved meanwhile is fetched into that folder and put together with them. Nothing is written over. If the project goes live after a save, it does after this one.`;
    const busy=anyway||x.busy;
    if(!await askYesNo(busy?{title:'An agent is still working there: save anyway?',text:`On ${x.name}. What the agent is in the middle of is saved half done. `+more,yes:'Save anyway'}
      :{title:`Save it now on ${x.name}?`,text:more+(x.awake?'':' The computer is off, so this waits until it is back.'),yes:'Save it now'}))return;
    row.busy=true;row.draw();
    try{await api(op('unsaved_save'),{device:x.device,folder:x.folder,anyway:!!busy})}catch(e){unsavedOops(e)}
    try{await f.load()}catch(e){unsavedOops(e)}
    row.busy=false;row.draw();
  }
  async function takeBack(f,row){
    row.busy=true;row.draw();
    try{await api(op('unsaved_cancel'),{id:row.x.ask.id})}catch(e){unsavedOops(e)}
    try{await f.load()}catch(e){unsavedOops(e)}
    row.busy=false;row.draw();
  }
  /* A folder's line with its button. Made once and changed in place, so the focus stays where it is. */
  function line(f,title){
    const li=el('li',undefined,'unsaved-row'),text=el('p'),strong=el('strong'),rest=el('span'),acts=el('div',undefined,'actions start'),state=el('p','','small-note'),row={li,busy:false,x:null,all:[]};
    state.setAttribute('role','status');text.append(strong,rest);
    const save=button('Save it now','sm',()=>saveNow(f,row,false)),anyway=button('Save anyway','sm',()=>saveNow(f,row,true)),back=button('Take it back','sm ghost',()=>takeBack(f,row));
    acts.append(save,anyway,back);li.append(text,acts,state);
    row.draw=()=>{
      const x=row.x,a=x.ask,going=a&&a.state==='asked',stuck=held(x,f.now.now);
      put(strong,title(x,row.all));put(rest,': '+said(x,f.now.now)+'.');
      save.setAttribute('aria-label',`Save it now: ${x.project_name} on ${x.name}`);
      const can=waits(x)>0&&may('unsaved_save');
      save.hidden=!can||!x.saves||going||stuck;anyway.hidden=!can||!x.saves||!stuck;back.hidden=!going||!may('unsaved_cancel');
      save.disabled=anyway.disabled=back.disabled=row.busy;acts.hidden=save.hidden&&anyway.hidden&&back.hidden;
      put(state,can&&!x.saves?`${x.name} saves only by itself: its agent.json says "remote_save": false.`:askSaid(x,f.now.now));state.className='small-note '+(a&&a.state==='failed'?'warn-text':'muted');
    };
    return row;
  }
  /* A list of folders kept in place. pick: which of the answer's folders are its own. */
  function list(f,ul,pick,title){
    const rows=new Map();
    return g=>{
      const xs=pick(g),keys=new Set();
      for(const x of xs){
        const k=x.device+'/'+x.folder;keys.add(k);let r=rows.get(k);
        if(!r){r=line(f,title);rows.set(k,r)}
        r.x=x;r.all=g.folders;if(!r.busy)r.draw();
        if(r.li.parentNode!==ul)ul.append(r.li);
      }
      for(const [k,r] of rows)if(!keys.has(k)){r.li.remove();rows.delete(k)}
      ul.hidden=!xs.length;
    };
  }
  const HOURS={0:'never',12:'12 hours',24:'a day',72:'3 days',168:'a week'};
  function hoursField(f){
    const box=el('div',undefined,'unsaved-hours'),s=el('select'),l=el('label','Home says so after');s.id='unsaved-hours';l.htmlFor=s.id;
    for(const h of f.now.choices){const o=el('option',HOURS[h]||h+' hours');o.value=String(h);s.append(o)}
    s.value=String(f.now.hours);
    s.onchange=async()=>{
      const to=Number(s.value);s.disabled=true;
      try{await api('unsaved_hours_set',{hours:to});notice(to?`Home says so when something has waited for ${HOURS[to]}.`:'Home says nothing of it any more.')}catch(e){s.value=String(f.now.hours);unsavedOops(e);return}finally{s.disabled=false}
      f.load().catch(()=>{});
    };
    f.draws.push(g=>{if(document.activeElement!==s)s.value=String(g.hours)});
    box.append(l,s);return box;
  }

  if(mine){
    const f=feed({}),ul=$('me-unsaved'),draw=list(f,ul,g=>g.folders,(x,all)=>x.project_name+' on '+who(x,all)),switches=el('div',undefined,'unsaved-switches');ul.after(switches);
    const cards=new Map();f.looks=()=>true;
    f.draws.push(g=>{
      $('me-unsaved-panel').hidden=!g.computers.length;draw(g);
      for(const c of g.computers){if(!cards.has(c.device)){const s=flip(f,c.device);cards.set(c.device,s);switches.append(s.node)}cards.get(c.device).draw(g)}
    });
    const look=()=>f.load().catch(()=>{});   // an older hub: the panel stays away
    look();setInterval(()=>{if(!document.hidden&&f.now&&f.now.computers.length)look()},60000);
  }
  /* Whether a computer says it at all. */
  function flip(f,device){
    const node=el('div',undefined,'unsaved-switch'),text=el('p','','small-note muted'),b=button('','sm',async()=>{
      const c=at(),on=!c.on;
      if(!on&&!await askYesNo({title:`Say nothing more of ${c.name}?`,text:'The hub then forgets what is not saved there, and you no longer see it from here.',yes:'Turn off'}))return;
      b.disabled=true;
      try{await api(op('unsaved_switch'),{device,on});await f.load()}catch(e){unsavedOops(e)}finally{b.disabled=false}
    });
    const at=()=>f.now&&f.now.computers.find(c=>c.device===device);
    node.append(text,b);
    return {node,draw:()=>{
      const c=at();if(!c){put(text,QUIET.old);b.hidden=true;return}
      put(text,c.refuses?QUIET.refuses:c.on?`${mine?c.name+' says':'It says'} how many files are not saved, without their names.`:`${mine?c.name+' is':'It is'} switched off.`);
      b.hidden=c.refuses||!may('unsaved_switch');put(b,c.on?'Turn off':'Turn on');b.setAttribute('aria-label',`${b.textContent}: not saved yet, on ${c.name}`);
    }};
  }
  if(mine)return;

  /* A project's Overview. */
  let shown=null;
  async function renderUnsaved(){   // with the rest of a project's page (static/js/handoffs.js renderDetailExtras)
    const pane=$('pane-overview');if(!pane||!current||!may('unsaved_list'))return;
    const id=current.id;if(typeof portalWho==='function'){await portalWho();if(!current||current.id!==id||!may('unsaved_list'))return}
    if(!shown||shown.id!==id){
      if(shown)shown.box.remove();
      const f=feed({project_id:id}),box=el('details',undefined,'unsaved-overview'),sum=el('summary'),ul=el('ul',undefined,'unsaved-list'),quiet=el('ul',undefined,'unsaved-list muted small-note'),foot=el('div');
      box.id='unsaved-overview';box.hidden=true;box.append(sum,ul,quiet,foot);
      f.looks=()=>shown&&shown.f===f&&shownNow(box)&&current&&current.id===id;
      const draw=list(f,ul,g=>g.folders,(x,all)=>who(x,all));let first=true;
      f.draws.push(g=>{
        box.hidden=!g.folders.length&&!g.quiet.length;put(sum,headline(g));box.classList.toggle('is-waiting',g.folders.some(waits));draw(g);
        quiet.hidden=!g.quiet.length;quiet.replaceChildren(...g.quiet.map(q=>{const li=el('li');li.append(el('strong',who(q)),': '+QUIET[q.why]);return li}));
        if(first&&may('unsaved_hours_set')){first=false;foot.append(hoursField(f))}
      });
      shown={id,f,box};
    }
    const s=shown,again=$('again-overview');s.box.hidden=!s.f.now||!s.f.now.folders.length&&!s.f.now.quiet.length;
    if(s.box.parentNode!==pane){if(again&&again.parentNode===pane)again.after(s.box);else pane.prepend(s.box)}
    try{await s.f.load()}catch(e){if(shown===s)s.box.hidden=true}   // an older hub, or no right to it: nothing stands there
  }
  window.renderUnsaved=renderUnsaved;
  function headline(g){
    const w=g.folders.filter(waits),names=[...new Set(w.map(x=>x.name))],n=w.reduce((a,x)=>a+waits(x),0);
    if(w.length)return `Not saved yet: ${many(n,'file')} on ${names.slice(0,2).join(' and ')}${names.length>2?` and ${many(names.length-2,'other computer')}`:''}`;
    const clash=g.folders.filter(x=>x.clash);if(clash.length)return `Not saved yet: ${many(clash.reduce((a,x)=>a+x.clash,0),'file')} waiting for a choice on ${clash[0].name}`;
    return g.folders.length?'Not saved yet: nothing':'Not saved yet: no computer says';
  }
  window.unsavedOpen=async project=>{   // from Home
    await (typeof wdOverview==='function'?wdOverview(project):openProject(project));if(!current||current.id!==project)return;
    await renderUnsaved();const d=$('unsaved-overview');if(!d||d.hidden)return;
    d.open=true;const s=d.querySelector('summary');s.focus({preventScroll:true});d.scrollIntoView({block:'start'});
  };

  /* A computer's Details (static/js/connections.js). */
  let all=null;
  window.unsavedWork={
    into(device,box){
      if(!may('unsaved_list'))return;
      if(!all){const f=all=feed({});f.boxes=[];f.looks=()=>f.boxes.some(shownNow)}
      const f=all,part=el('div',undefined,'unsaved-card'),ul=el('ul',undefined,'unsaved-list'),none=el('p','Everything in its project folders is on the hub.','small-note muted'),s=flip(f,device),draw=list(f,ul,g=>g.folders.filter(x=>x.device===device),(x,xs)=>x.project_name+(xs.filter(y=>y.device===x.device&&y.project===x.project).length>1?`, folder ${x.folder_name}`:''));
      ul.hidden=none.hidden=true;part.append(el('h3','Not saved yet','computer-detail-head'),ul,none,s.node);
      f.draws.push(g=>{draw(g);const c=g.computers.find(y=>y.device===device);none.hidden=!c||!c.on||!ul.hidden;s.draw()});
      f.boxes.push(part);if(f.now)for(const d of f.draws.slice(-1))d(f.now);box.append(part);
    },
    fresh(){all=null},   // Computers draws its list anew: the old cards go with it
    load(){if(all)all.load().catch(()=>{})}
  };
})();
