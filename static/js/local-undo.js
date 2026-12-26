/* Undo on a computer (hub 1.266.0; hubstore/local_undo.py, hubweb/local_undo_ops.py, docs/undo-on-a-computer.md): the moments of project folders that computers
   keep for themselves. In Computers, a computer's Details: how many, how large, on or off, delete them. In a project, Tools: pick a moment and have the
   computer bring it back, into a folder beside the project's or in place. A person's own page has both for their computers. In place the computer counts
   first what would change, and only a yes to that count goes back to it. The hub knows times and counts and no name of a file; what a computer
   answered is shown as text. While a request is under way the page looks again every few seconds. */
'use strict';
(()=>{
const UNDO_LOOK=3000,FAR=15000,mine=!!$('me-undo-panel'),op=name=>(mine?'me_':'')+name,may=name=>mine||typeof portalMay!=='function'||portalMay(name);
const many=(n,one)=>n===1?'1 '+one:n+' '+one+'s',size=n=>n>=1<<30?(n/(1<<30)).toFixed(1)+' GB':n>=1<<20?Math.round(n/(1<<20))+' MB':Math.max(n?1:0,Math.round(n/1024))+' KB';
const undoSaid=e=>notice(e&&e.message||'That did not work',true),shownNow=x=>{const d=x.closest&&x.closest('dialog');return x.isConnected!==false&&(!d||d.open!==false)},put=(x,t)=>{if(x.textContent!==t)x.textContent=t};
const undoButton=(text,cls,go)=>{const b=el('button',text,cls);b.type='button';b.onclick=go;return b};
const open=x=>x.asks.find(a=>a.state==='asked');
/* What became of a request, in a sentence. */
function undoWords(x,a){
  if(a.state==='asked')return x.awake?`Asked ${x.name}. That can take a minute.`:`Waits for ${x.name}, which is not on now.`+(/^(count|place)$/.test(a.how)?' After an hour it is dropped.':' It is dropped after 7 days.');
  return a.state==='done'?a.note:'Not done: '+(a.note||'no reason given').replace(/([^.!?])$/,'$1.');
}
/* One source of what the hub knows: asked again while a request goes on and somebody looks. A late answer never replaces a newer one. */
function feed(args){
  const f={now:null,draws:[],looks:()=>false,load};let seq=0,timer=0;
  const again=ms=>{clearTimeout(timer);timer=setTimeout(()=>{if(!f.looks())return;if(document.hidden)again(ms);else load()},ms)};
  async function load(){
    const place=++seq;clearTimeout(timer);let g;
    try{g=await api(op('local_undo'),args)}catch(e){if(place!==seq)return;if(!f.now)throw e;again(FAR);return}   // later again: what is shown stays
    if(place!==seq)return;
    f.now=g;for(const d of f.draws)d(g);
    const going=g.computers.filter(open);if(going.length)again(going.some(x=>x.awake)?UNDO_LOOK:FAR);
  }
  return f;
}
/* Ask a computer. What is asked is on its way: the buttons wait for the answer, so nothing pressed is lost. */
async function ask(f,view,args){
  view.busy=true;view.draw(f.now);let a=null;
  try{a=await api(op('local_undo_ask'),args)}catch(e){undoSaid(e)}
  try{await f.load()}catch(e){undoSaid(e)}
  view.busy=false;view.draw(f.now);return a;
}
async function takeBack(f,view,id){
  view.busy=true;view.draw(f.now);
  try{await api(op('local_undo_cancel'),{id})}catch(e){undoSaid(e)}
  try{await f.load()}catch(e){undoSaid(e)}
  view.busy=false;view.draw(f.now);
}
/* A computer's own part: what it keeps, on or off, delete. Made once; a look changes the words, so the focus stays where it is. */
function undoCard(f,device,heading){
  const box=el('div',undefined,'undo-card'),how=el('p','','small-note'),state=el('p','','small-note'),acts=el('div',undefined,'actions start'),view={busy:false};
  state.setAttribute('role','status');
  const at=()=>f.now&&f.now.computers.find(x=>x.device===device);
  const flip=undoButton('','sm',async()=>{
    const x=at(),on=!x.on;
    if(!on&&!await askYesNo({title:`Turn Undo off on ${x.name}?`,text:'It keeps no new moments then. What it kept so far goes after its days.',yes:'Turn off'}))return;
    await ask(f,view,{device,how:on?'on':'off'});
  });
  const clear=undoButton('Delete its moments','sm danger-ghost',async()=>{
    const x=at();if(!await askYesNo({title:`Delete the moments on ${x.name}?`,text:'Files can then not be brought back to how they were before now. The projects themselves stay as they are.',yes:'Delete them',danger:true}))return;
    await ask(f,view,{device,how:'clear'});
  });
  const back=undoButton('Take it back','sm ghost',()=>{const a=open(at());if(a)takeBack(f,view,a.id)});
  if(heading)box.append(el('h3',heading,'computer-detail-head'));
  if(may('local_undo_ask'))acts.append(flip,clear,back);
  box.append(how,acts,state);
  view.draw=g=>{
    const x=g&&g.computers.find(y=>y.device===device);
    if(!x){put(how,'This computer keeps no moments yet. It does with AI Hub client aihub-1.98.0 or newer: press Update all computers.');acts.hidden=true;return}
    const count=x.folders.reduce((n,y)=>n+(y.count??y.moments.length),0),first=Math.min(...x.folders.map(y=>y.first??y.moments.at(-1).at)),kept=count?`${many(count,'moment')}, ${size(x.bytes)}, since ${fmtDateTime(first)}.`:'';
    put(how,(x.stopped==='python'?'It cannot keep any: its Python has no sqlite3.':!x.on?'Off: nothing new is kept.'+(kept?' From before: '+kept:''):
      (kept||'On. No moment yet: it keeps one when an agent starts to work in a project folder there.')+` It keeps ${many(x.days,'day')} and at most ${x.gb} GB, for itself alone.`+(x.stopped==='disk'?' Paused now: its disk is nearly full.':''))
      +(x.remote?'':' It takes no requests from here: its agent.json says "undo_remote": false.'));
    const a=x.asks.find(y=>/^(on|off|clear)$/.test(y.how)),going=open(x);
    acts.hidden=!x.remote;flip.textContent=x.on?'Turn off':'Turn on';flip.setAttribute('aria-label',`${flip.textContent} Undo on ${x.name}`);flip.disabled=clear.disabled=view.busy||!!going;clear.hidden=!count;
    back.hidden=!(going&&a&&going.id===a.id);back.disabled=view.busy;
    put(state,a&&(a.state==='asked'||g.now-(a.done||0)<3600)?undoWords(x,a):'');state.className='small-note '+(a&&a.state==='failed'?'warn-text':'muted');
  };
  f.draws.push(g=>{if(!view.busy)view.draw(g)});box.draw=view.draw;return box;
}
/* Pick a computer and a moment, and bring it back. named: with the project's name, where there are several. */
function bring(f,out,named){
  const id='undo-'+Math.random().toString(36).slice(2,8),none=el('p','','muted'),form=el('div',undefined,'undo-bring'),where=el('select'),when=el('select'),wl=el('label','Computer'),ml=el('label','As it was'),
    acts=el('div',undefined,'actions start'),state=el('p','','small-note'),next=el('div',undefined,'actions start'),before=el('ul',undefined,'undo-before small-note'),view={busy:false,mine:new Set()};
  let places=[],keys='',times='';
  where.id=id+'-c';when.id=id+'-m';wl.htmlFor=where.id;ml.htmlFor=when.id;state.setAttribute('role','status');
  const here=()=>places[Math.max(0,places.findIndex(p=>p.key===where.value))],moment=()=>{const p=here();return p&&(p.y.moments.find(m=>String(m.n)===when.value)||p.y.moments[0])};
  const go=how=>async()=>{
    const p=here(),m=moment();if(!p||!m)return;
    const a=await ask(f,view,{device:p.x.device,how,folder:p.y.id,moment:m.n});
    if(a&&how==='count'){view.mine.add(a.id);view.draw(f.now)}
  };
  const beside=undoButton('Bring back into a folder beside it','primary',go('beside')),place=undoButton('Bring back in place','',go('count'));
  const sure=async a=>{   // the question names what this computer counted, and the yes carries that count
    const p=places.find(q=>q.x.device===a.device&&q.y.id===a.folder);if(!p)return;
    if(!await askYesNo({title:'Bring back in place?',text:`${p.x.name}, as it was ${fmtDateTime(a.moment_at)}: ${a.note} The computer keeps the folder as it is now first, so this can be undone. The next save from there sends these files to the hub, also over work that was fetched since then.`,yes:'Bring back'}))return;
    await ask(f,view,{device:a.device,how:'place',folder:a.folder,moment:a.moment,count:a.id});
  };
  acts.append(beside,place);
  form.append(wl,where,ml,when,el('p','Into a folder beside it: a new folder next to the project\'s own on that computer, and nothing there is changed. In place: the computer counts first what would change, and you say yes to that.','muted small-note'),...(may('local_undo_ask')?[acts]:[]),state,next,before);
  out.append(none,form);
  const options=(sel,list)=>{const was=sel.value;sel.replaceChildren(...list.map(([v,t])=>{const o=el('option',t);o.value=v;return o}));sel.value=list.some(([v])=>v===was)?was:list.length?list[0][0]:''};
  view.draw=g=>{
    if(!g)return;
    places=[];
    for(const x of g.computers)for(const y of x.folders){
      const same=x.folders.filter(z=>z.project===y.project);
      places.push({key:x.device+'/'+y.id,x,y,name:(named?y.name+' on ':'')+x.name+(x.person?` (${x.person})`:'')+(same.length>1?`, folder ${same.indexOf(y)+1}`:'')});
    }
    form.hidden=!places.length;none.hidden=!!places.length;
    put(none,'No computer keeps moments of '+(named?'your projects':'this project')+' yet. A computer with AI Hub client aihub-1.98.0 or newer keeps one by itself each time an agent starts to work in the project\'s folder there.');
    if(!places.length)return;
    const k=JSON.stringify(places.map(p=>[p.key,p.name]));if(k!==keys){keys=k;options(where,places.map(p=>[p.key,p.name]))}
    const p=here(),t=JSON.stringify([p.key,p.y.moments]);
    if(t!==times){times=t;options(when,p.y.moments.map(m=>[String(m.n),`${fmtDateTime(m.at)}, ${many(m.files,'file')}`+(m.seen-m.at>600?`, unchanged until ${fmtDateTime(m.seen)}`:'')+(m.whole?'':', not complete')]))}
    const x=p.x,own=x.asks.filter(a=>/^(count|beside|place)$/.test(a.how)&&a.folder===p.y.id).map(a=>({...a,device:x.device})),last=own[0],going=open(x);
    beside.disabled=place.disabled=view.busy||!x.remote||!!going;
    const waits=going&&going.id===(last||{}).id;
    put(state,view.busy?'Asking '+x.name+'.':!x.remote?`${x.name} takes no requests from here: its agent.json says "undo_remote": false. On that computer: aihub.py undo`:waits?undoWords(x,going):going?`${x.name} has another request to answer first.`:last?undoWords(x,last):'');
    state.className='small-note '+(last&&last.state==='failed'&&!going?'warn-text':'muted');
    const can=last&&last.how==='count'&&last.state==='done'&&!going&&g.now-last.done<g.yes&&(last.result.change||last.result.back);
    const want=waits?'back'+last.id:can?'sure'+last.id:'';
    if(next.dataset.is!==want){next.dataset.is=want;next.replaceChildren(...(waits?[undoButton('Take it back','sm ghost',()=>takeBack(f,view,last.id))]:can?[undoButton('Bring back these files in place','sm',()=>sure(last))]:[]))}
    for(const b of next.children)b.disabled=view.busy;
    before.replaceChildren(...own.slice(1,4).filter(a=>a.how!=='count').map(a=>el('li',`${ago(a.done||a.made)}: ${undoWords(x,a)}`)));
    if(can&&view.mine.delete(last.id)&&shownNow(out))sure(last);
  };
  where.onchange=()=>{times='';view.draw(f.now)};
  f.draws.push(g=>{if(!view.busy)view.draw(g)});return view;
}
if(mine){
  const f=feed({}),list=$('me-undo'),cards=new Map();let first=true;
  f.looks=()=>true;
  f.draws.push(g=>{
    $('me-undo-panel').hidden=!g.computers.length;if(!g.computers.length)return;
    if(first){first=false;bring(f,$('me-undo-bring'),true).draw(g)}
    for(const x of g.computers)if(!cards.has(x.device)){const c=undoCard(f,x.device,x.name);cards.set(x.device,c);list.append(c);c.draw(g)}
    for(const [d,c] of cards)if(!g.computers.some(x=>x.device===d)){c.remove();cards.delete(d)}
  });
  const look=()=>f.load().catch(()=>{});   // an older hub: the panel stays away
  look();setInterval(()=>{if(!document.hidden&&f.now&&f.now.computers.length)look()},60000);
  return;
}
let all=null;
window.localUndo={
  /* In a computer's Details (static/js/connections.js). */
  into(device,box){
    if(!may('local_undo'))return;
    if(!all){const f=all=feed({});f.boxes=[];f.looks=()=>f.boxes.some(shownNow)}
    const c=undoCard(all,device,'Undo on this computer');all.boxes.push(c);if(all.now)c.draw(all.now);box.append(c);
  },
  fresh(){all=null},   // Computers draws its list anew: the old cards go with it
  load(){if(all)all.load().catch(()=>{})},
  /* A project's tool (static/js/project-tools.js). */
  async tool(out,project){const f=feed({project_id:project});f.looks=()=>shownNow(out);const v=bring(f,out,false);await f.load();v.draw(f.now)},
};
})();
