/* Suggestions from finished sessions (hub 1.253.0; hubstore/session_lessons.py, docs/lessons.md): Worth keeping? beside what an agent last did, and the list
   of what came of it, to keep, edit or drop. In the portal the list stands on Board, Lessons (static/js/lessons.js makes the place); on a person's own
   page (static/me.html) it is a section of its own, and every call is the person's own: me_….
   What must hold: names and texts came out of a session, so they are only ever set as text, and what nobody sees in them is written out (bringInSeen). Nothing
   is kept without a press on Keep; one marked as planted asks a second time. Words you are typing stay while the list is read again, and when somebody
   changed or decided it meanwhile the card says so. A press while one is on its way says so.
   For other scripts: suggestButton(ref,cls) is a Worth keeping? button for {client, agent, session} or {task}
   (person: the name on the row; client beside a task: whose computer did it), or null where it has no use;
   suggestionsRefresh() reads the list again; suggestionsFocus(id) goes to one. */
(()=>{
  const ME=!!document.getElementById('me-suggestions-panel'),call=(name,args={})=>api((ME?'me_':'')+name,args);
  const node=(tag,text,cls)=>{const n=document.createElement(tag);if(text!==undefined&&text!==null)n.textContent=text;if(cls)n.className=cls;return n};
  const many=(n,one,more)=>n+' '+(n===1?one:more||one+'s'),seen=t=>typeof bringInSeen==='function'?bringInSeen(String(t||'')):String(t||'');
  const AGENTS=['claude','codex','opencode'],NAMES={claude:'Claude Code',codex:'Codex',opencode:'OpenCode'},WRITER='aihub.suggest.writer',SOON=2500,LATER=15000,FAST=120000,ENOUGH=1800000;
  const EMPTY='When a session ends you can ask what is worth keeping from it. Press Worth keeping? beside an agent\'s last result'+(ME?' below, or in a conversation.':' on Agents now, or on Agent results.');
  const S={got:null,looks:new Map(),asked:new Set(),gone:new Map(),edits:new Map(),reading:null,again:false,timer:0,since:0,offer:null,may:true};
  const keyOf=r=>r.task?'task|'+r.task:[r.client,r.agent,r.session].join('|');
  const ui={};

  function press(text,cls,fn){
    const b=node('button',text,cls);b.type='button';
    b.onclick=async()=>{
      if(b._busy){notice('One moment: that press is still on its way.');return}
      b._busy=true;b.setAttribute('aria-busy','true');
      try{await fn(b)}catch(e){notice(e.message,true)}finally{b._busy=false;b.removeAttribute('aria-busy')}
    };
    return b;
  }

  /* ---- reading the list: one read at a time, and a read asked for meanwhile follows it ---- */
  function refresh(){
    if(S.reading){S.again=true;return S.reading}
    return S.reading=(async()=>{
      try{
        do{
          S.again=false;const got=await call('suggestions',{});S.got=got;
          const before=S.looks;S.looks=new Map(got.looks.map(l=>[keyOf(l),l]));
          for(const k of [...S.asked]){const l=S.looks.get(k),was=before.get(k);if(l&&l.state==='looking')continue;S.asked.delete(k);if(l&&(!was||was.state==='looking'))told(l)}
        }while(S.again);
        draw();buttons();
      }finally{S.reading=null}
    })();
  }
  function soon(){
    clearTimeout(S.timer);
    if(![...S.looks.values()].some(l=>l.state==='looking')&&!S.asked.size){S.since=0;return}
    const now=Date.now();S.since=S.since||now;const waited=now-S.since;if(waited>ENOUGH)return;   // the hub gives a look up after 25 minutes: an answer that is not here by then does not come
    S.timer=setTimeout(()=>{if(document.hidden)soon();else refresh().catch(()=>{}).finally(soon)},waited<FAST?SOON:LATER);
  }
  const words=l=>l.state==='failed'?'It could not be looked through: '+(l.why||'it did not come back')+'.':l.made?many(l.made,'suggestion')+' from that session.':'Nothing worth keeping in that session.';
  function told(l){notice(words(l).replace('..','.'),l.state==='failed'&&l.why!=='Stopped')}

  /* ---- Worth keeping? ---- */
  /* A quick task or a message is known by its conversation at the hub, so its looks come back under another name: remember which one a press began. */
  const lookOf=ref=>{const k=keyOf(ref),at=S.gone.get(k);return at?[...S.looks.values()].find(l=>l.id===at)||null:S.looks.get(k)||(ref.task&&[...S.looks.values()].find(l=>l.session==='task:'+ref.task))||null};
  /* On a hub for more than one person the list says which keys are yours (clients): beside anybody else's work the button has no use. Until it is read, a row
     that names a person waits hidden. */
  const theirs=ref=>S.got&&S.got.clients?!!ref.client&&!S.got.clients.includes(ref.client):!!ref.person;
  function worth(ref,cls){
    if(!S.may||!ref||(S.got&&theirs(ref))||(!ref.task&&(!AGENTS.includes(ref.agent)||!ref.session)))return null;
    const b=press('Worth keeping?',cls||'sm ghost',()=>pressed(b._ref));b.classList.add('suggest-ask');b._who=ref;b._ref=ref.task?{task:ref.task}:{client:ref.client,agent:ref.agent,session:ref.session};paint(b);
    if(!S.got&&!S.reading)refresh().catch(e=>{if(!/Unknown operation/.test(e.message))return;S.may=false;for(const x of document.querySelectorAll('.suggest-ask'))x.hidden=true}).finally(soon);   // an older hub
    return b;
  }
  function paint(b){
    b.hidden=theirs(b._who);
    const l=lookOf(b._ref),text=!l||l.state==='failed'?'Worth keeping?':l.state==='looking'?'Looking… Stop':l.made?many(l.made,'suggestion'):'Nothing worth keeping';
    if(b.textContent!==text)b.textContent=text;
    b.title=!l?'Have a model look through this session for something the next one should know':l.state==='failed'?words(l):l.state==='looking'?'Press to stop':l.made?'Show them':'Press to look again';
  }
  function buttons(){for(const b of document.querySelectorAll('.suggest-ask'))if(b._ref)paint(b)}
  async function pressed(ref){
    const l=lookOf(ref);
    if(l&&l.state==='looking'){await call('suggestion_stop',{id:l.id});await refresh();return}
    if(l&&l.state==='done'&&l.made){show();return}
    if(l&&l.state==='done'&&!await askYesNo({title:'Look through it again?',text:'Nothing in it was worth keeping the last time.',yes:'Look again'}))return;
    const got=await call('suggestion_ways',{ref});
    if(!got.ways.length){notice(got.why+'.',true);return}
    const writer=await who(got);if(!writer)return;
    const r=await call('suggestion_look',{ref,writer:{computer:writer.computer,agent:writer.agent,model:writer.model}});
    S.gone.set(keyOf(ref),r.id);S.since=0;await refresh();
    const mine=[...S.looks].find(([,x])=>x.id===r.id);if(mine&&mine[1].state==='looking')S.asked.add(mine[0]);
    soon();
  }
  function kept(){try{const v=JSON.parse(localStorage.getItem(WRITER)||'{}');return v&&typeof v==='object'?v:{}}catch(e){return {}}}
  async function who(got){   // asked the first time for a computer, then remembered in this browser
    const v=w=>w.agent+'|'+w.model,all=kept(),pc=got.ways[0].computer,was=got.ways.find(w=>v(w)===all[pc]);if(was)return was;
    const pick=await askChoice({title:'Who looks through it?',text:`The words of the session stay on ${got.computer}, where it ran. Only what may be worth keeping comes to the hub. Your choice is remembered for ${got.computer}.`,
      options:got.ways.map(w=>({value:v(w),label:w.label})),value:v(got.ways[0]),yes:'Look through it'});
    if(pick===null)return null;
    all[pc]=pick;try{localStorage.setItem(WRITER,JSON.stringify(all))}catch(e){}
    return got.ways.find(w=>v(w)===pick);
  }

  /* ---- the list ---- */
  function place(){
    const box=document.getElementById('suggestions');if(!box)return null;
    if(ui.box===box)return box;
    ui.box=box;ui.status=node('div',undefined,'small-note suggest-status');ui.status.setAttribute('role','status');ui.list=node('div',undefined,'rows suggest-list');ui.list.setAttribute('role','list');ui.none=node('p',EMPTY,'muted small-note');
    ui.others=node('p',undefined,'muted small-note');ui.done=node('details');ui.done.append(node('summary','Kept and dropped suggestions'),node('div'));ui.auto=node('details');ui.auto.id='suggest-settings';ui.auto.append(node('summary','Look at finished sessions by itself'),node('div'));
    ui.mine=node('div');box.replaceChildren(node('h3',ME?'Waiting for you':'From finished sessions'),ui.status,ui.list,ui.none,ui.others,ui.mine,ui.done,ui.auto);return box;
  }
  const PLACE=o=>o.target==='skill'?`the skill ${o.skill}`:o.project?`the memories of ${o.project_name||'its project'}`:'';
  function facts(o){return [o.source==='agent'?'offered by an agent':'from a finished session',o.agent?NAMES[o.agent]||o.agent:'',o.computer,o.project_name,o.seen>1?`came up ${o.seen} times`:''].filter(Boolean).join(' · ')}
  function part(title,text){const d=node('div');d.append(node('strong',title,'small-note'),node('pre',seen(text),'suggest-text'));return d}
  function change(o){
    const box=node('div',undefined,'suggest-change');
    if(o.target==='skill'&&o.old){box.append(node('p',`Changes this in ${PLACE(o)}:`,'small-note'),both(o.old,o.text));return box}
    if(o.there!==undefined){box.append(node('p',`Changes the memory “${seen(o.name)}”${o.project_name?' of '+o.project_name:''}:`,'small-note'),both(o.there,o.text));return box}
    box.append(node('p',o.target==='skill'?`Adds a line to ${PLACE(o)}${o.moved?' (the passage it would change is not there any more)':''}:`:PLACE(o)?`A new memory in ${PLACE(o)}:`:'A new memory. Say where it goes:','small-note'),node('pre',seen(o.text),'suggest-text'));return box;
  }
  function both(a,b){const g=node('div',undefined,'suggest-both');g.append(part('Now',a),part('New',b));return g}
  function warn(o){
    if(!o.caution||!o.caution.length)return null;
    const signs=o.caution.filter(c=>!c.unread),said=[];
    if(signs.length)said.push(`Looks like planted instructions: ${signs.slice(0,3).map(c=>c.why+(c.line?` (line ${c.line})`:'')).join('; ')}. Something in that session may have asked for this. Keep it only when it is what you want.`);
    if(signs.length<o.caution.length)said.push('The hub could not look through all of it for planted instructions. Read it well before you keep it.');
    return node('p',said.join(' '),'note warn-text small-note');
  }
  function card(o){
    const box=node('div',undefined,'suggest-card'),head=node('strong',seen(o.name));box.setAttribute('role','listitem');box.dataset.lesson=o.id;box.tabIndex=-1;box._o=o;
    box.append(head,node('small',facts(o),'muted'));if(o.why)box.append(node('p',seen(o.why),'suggest-why'));
    const c=warn(o),edit=S.edits.get(o.id);
    if(edit){box.append(...(c?[c]:[]),form(o,edit,box));return box}
    box.append(change(o));if(o.wide)box.append(node('p','It may hold for all your work: Edit lets you keep it for every project.','muted small-note'));if(o.skill_gone)box.append(node('p','That skill is not in the store any more.','warn-text small-note'));if(c)box.append(c);
    const acts=node('div',undefined,'actions start'),clear=(o.target==='skill'&&!o.skill_gone)||(o.target==='memory'&&o.project),open=()=>{S.edits.set(o.id,{name:o.name,text:o.text,to:o.target==='skill'?'skill':o.project||'',skill:o.skill,sig:sig(o)});redraw(o.id);find(o.id)?.querySelector('textarea')?.focus()};
    const name=x=>{x.setAttribute('aria-label',x.textContent+': '+seen(o.name));return x};
    acts.append(name(press('Keep','sm primary',clear?()=>keep(o,{}):async()=>open())),name(press('Edit','sm',async()=>open())),name(press('Drop','sm danger-ghost',()=>drop(o))));box.append(acts);return box;
  }
  function field(label,input){const l=node('label',label);l.append(input);return l}
  function select(options,value){const s=node('select');for(const [v,t] of options){const o=node('option',t);o.value=v;s.append(o)}s.value=value;return s}
  function form(o,e,box){
    const f=node('form',undefined,'suggest-edit'),name=node('input'),text=node('textarea'),to=select([['','Choose where it goes'],...S.got.projects.map(p=>[p.id,'Memories of '+p.name]),['*','Every project (a hub-wide memory)'],['skill','A skill']],e.to);
    const skill=select([['','Choose a skill'],...S.got.skills.map(n=>[n,n])],e.skill),skillField=field('Skill',skill),say=node('p',undefined,'note small-note');
    name.value=e.name;name.maxLength=160;text.value=e.text;text.rows=4;text.maxLength=4800;skillField.hidden=to.value!=='skill';say.hidden=true;say.setAttribute('role','status');
    name.oninput=()=>{e.name=name.value};text.oninput=()=>{e.text=text.value};to.onchange=()=>{e.to=to.value;skillField.hidden=to.value!=='skill'};skill.onchange=()=>{e.skill=skill.value};
    const save=press('Keep','sm primary',()=>keep(o,e)),acts=node('div',undefined,'actions start');f.onsubmit=ev=>{ev.preventDefault();save.onclick()};
    acts.append(save,press('Cancel','sm ghost',async()=>{S.edits.delete(o.id);redraw(o.id);find(o.id)?.focus()}));
    if(o.there!==undefined||o.old)f.append(part('Now',o.there!==undefined?o.there:o.old));
    f.append(field('Name',name),field('What to keep',text),field('Keep it in',to),skillField,say,acts);box._say=t=>{say.textContent=t;say.hidden=!t};box._acts=acts;return f;
  }
  const sig=o=>JSON.stringify([o.name,o.text,o.there,o.old,o.version,o.base]);
  const find=id=>[...ui.list.children].find(c=>c.dataset.lesson===id);
  function redraw(id){const was=find(id),o=S.got.suggestions.find(x=>x.id===id);if(was&&o){const n=card(o);n._sig=sigAll(o);was.replaceWith(n)}}
  const sigAll=o=>JSON.stringify([o,S.got.projects,S.got.skills]);
  function draw(){
    if(!place()||!S.got)return;
    const have=new Map([...ui.list.children].map(c=>[c.dataset.lesson,c])),out=[],all=S.got.suggestions;
    for(const o of all){
      const was=have.get(o.id),e=S.edits.get(o.id);have.delete(o.id);
      if(was&&!was._over&&(was._sig===sigAll(o)||(e&&e.sig===sig(o)))){out.push(was);continue}
      const n=card(o),at=was&&was.contains(document.activeElement)?document.activeElement:null;n._sig=sigAll(o);out.push(n);
      if(e&&e.sig!==sig(o)){e.sig=sig(o);n._say('What is there changed since you began. It is shown above; your words are kept.')}   // the words live in S.edits, so the new card has them
      if(at)n._back=()=>{const f=[...n.querySelectorAll(at.tagName.toLowerCase())].find(x=>x.className===at.className)||n;f.focus();if(at.tagName==='TEXTAREA'&&f.setSelectionRange)f.setSelectionRange(at.selectionStart,at.selectionEnd)};
    }
    for(const [id,was] of have){   // decided elsewhere while you were writing: your words stay until you take them
      const e=S.edits.get(id);if(!e)continue;
      if(!was._over){was._over=true;was._say('It no longer waits: it was kept or dropped somewhere else. Your words are still here to copy.');was._acts.replaceChildren(press('Copy my words','sm',async()=>{await navigator.clipboard.writeText(e.name+'\n\n'+e.text);notice('Copied.')}),press('Remove it','sm ghost',async()=>{S.edits.delete(id);draw()}))}
      out.push(was);
    }
    if(out.length!==ui.list.children.length||out.some((n,i)=>ui.list.children[i]!==n)){for(const n of [...ui.list.children])if(!out.includes(n))n.remove();out.forEach((n,i)=>{if(ui.list.children[i]!==n)ui.list.insertBefore(n,ui.list.children[i]||null)});for(const n of out)if(n._back){n._back();n._back=null}}
    ui.none.hidden=out.length>0;const others=S.got.others||0;ui.others.hidden=!others;ui.others.textContent=others?`${many(others,'suggestion waits','suggestions wait')} for other people. Only they see them.`:'';
    const did=S.got.decided||[];ui.done.hidden=!did.length;ui.done.lastElementChild.replaceChildren(...did.map(o=>{const p=node('p',undefined,'small-note');p.append(node('strong',(o.state==='kept'?'Kept: ':'Dropped: ')+seen(o.name)),o.result?' '+o.result:'');return p}));
    settings();mine();
  }
  function mine(){   // a person's page: their last finished sessions, since Agents now is the portal's
    if(!ME)return;
    const rows=S.got.sessions||[],now=JSON.stringify(rows);if(ui.mine._now===now)return;ui.mine._now=now;
    ui.mine.replaceChildren(...(rows.length?[node('h3','Your last finished sessions'),...rows.map(r=>{
      const d=node('div',undefined,'suggest-session'),t=node('span');t.append(node('strong',[NAMES[r.agent]||r.agent,r.project_name].filter(Boolean).join(' · ')),node('small',[r.task,r.computer].filter(Boolean).join(' · '),'muted'));
      const b=worth({client:r.client,agent:r.agent,session:r.session},'sm');if(b)b.setAttribute('aria-describedby',t.id='suggest-s-'+rows.indexOf(r));d.append(t,...(b?[b]:[]));return d})]:[]));
  }

  /* ---- keeping and dropping ---- */
  async function keep(o,e,sure){
    const args={id:o.id,sure:!!sure};
    if(e.to!==undefined){
      if(!e.to)throw Error('Choose where it goes first.');
      if(e.to==='skill'&&!e.skill)throw Error('Choose the skill first.');
      if(!e.text.trim()||!e.name.trim())throw Error('It needs a name and some words.');
      Object.assign(args,{name:e.name,text:e.text,target:e.to==='skill'?'skill':e.to==='*'?'hub_memory':'memory'});if(e.to==='skill')args.skill=e.skill;else if(e.to!=='*')args.project_id=e.to;
    }
    const target=args.target||o.target;
    if(target==='memory'&&o.base!==undefined&&(args.name||o.name).trim()===o.name&&(args.project_id||o.project)===o.project)args.base=o.base;   // what you were shown; anything else there is never replaced
    if(target==='skill'&&(args.skill||o.skill)===o.skill&&o.version)args.version=o.version;
    let got;
    try{got=await call('suggestion_keep',args)}
    catch(x){
      if(/a second time/.test(x.message)&&!sure){if(await askYesNo(/could not look through/.test(x.message)?{title:'Keep it although it was not looked through?',text:'The hub could not look through all of it for planted instructions, and every agent that reads it will see it. Keep it only when you read it and want exactly this.',yes:'Keep it',danger:true}:{title:'Keep it although it looks planted?',text:'It holds words that try to steer an agent. Every agent that reads it will see them. Keep it only when you want exactly this.',yes:'Keep it',danger:true}))await keep(o,e,true);return}
      if(/^Conflict/.test(x.message)){await refresh();notice(S.edits.has(o.id)?x.message+'. Your words are kept.':'It was changed since you looked. What is there now is shown beside it: look again, then keep it.',true);return}
      throw x;
    }
    S.edits.delete(o.id);const at=after(o.id);notice('Kept: '+got.result+(got.secrets&&got.secrets.length?'. The secret checks flagged something in it: look at it again.':'.'));await refresh();at();
  }
  async function drop(o){
    const got=await call('suggestion_drop',{id:o.id}),at=after(o.id);S.edits.delete(o.id);offer(o,got.undo);await refresh();at();
  }
  function offer(o,undo){   // the way back stands above the list until the next one is dropped
    if(!ui.status)return;
    const b=press('Undo','sm',async()=>{await api(ME?'me_undo_restore':'undo_restore',{id:undo});ui.status.replaceChildren('It is back.');await refresh();find(o.id)?.focus()});
    ui.status.replaceChildren(`Dropped “${seen(o.name)}”. One like it is not offered again for 90 days. `,b);
  }
  function after(id){   // the keyboard goes to the next card, not to the top of the page
    const inside=find(id)?.contains(document.activeElement),next=find(id)?.nextElementSibling?.dataset.lesson||find(id)?.previousElementSibling?.dataset.lesson;
    return ()=>{if(!inside)return;const n=next&&find(next);if(n)n.focus();else{ui.status.tabIndex=-1;ui.status.focus()}};
  }

  /* ---- by itself ---- */
  function settings(){
    const s=S.got.settings,box=ui.auto.lastElementChild,from=JSON.stringify([s,S.got.projects]);if(box._now&&(box._from===from||box._now()!==box._drawn))return;   // a choice changed and not saved yet stays
    const may=ME||typeof portalMay!=='function'||portalMay('suggestions_set');if(!may){ui.auto.hidden=true;return}
    const tick=(text,on)=>{const l=node('label',undefined,'inline'),i=node('input');i.type='checkbox';i.checked=on;l.append(i,' '+text);return [l,i]};
    const [onL,on]=tick('Look at my finished sessions by itself',s.on),who=select([['local','Only a model that runs on that computer'],['plan','The agent there, on my plan']],s.who),most=node('input');most.type='number';most.min=s.choices.a_day[0];most.max=s.choices.a_day[1];most.value=s.a_day;
    const set=node('fieldset',undefined,'suggest-projects');set.append(node('legend','In these projects'));const ticks=S.got.projects.map(p=>{const [l,i]=tick(p.name,s.projects.includes(p.id));set.append(l);return [p.id,i]});
    const save=press('Save','sm primary',async()=>{
      const projects=ticks.filter(([,i])=>i.checked).map(([id])=>id);if(on.checked&&!projects.length)throw Error('Tick at least one project.');
      await call('suggestions_set',{on:on.checked,projects,who:who.value,a_day:+most.value});box._now=null;notice('Saved.');await refresh();
    }),again=press('Ask me again who looks','sm ghost',async()=>{try{localStorage.removeItem(WRITER)}catch(e){}notice('Worth keeping? asks again who looks.')});
    const acts=node('div',undefined,'actions start');acts.append(save,again);
    box.replaceChildren(node('p','Off as installed. When it is on, a session of three or more prompts is looked through 20 minutes after it ended. With an agent, each look uses your plan, about as much as one long message; a model on that computer costs nothing. The words of the session stay on its computer. Nothing is kept without you.','muted small-note'),
      onL,set,field('Who looks',who),field('At most how many a day',most),acts);
    box._now=()=>JSON.stringify([on.checked,who.value,String(most.value),ticks.filter(([,i])=>i.checked).map(([id])=>id)]);box._drawn=box._now();box._from=from;
  }

  /* ---- going there ---- */
  async function focus(id){
    if(ME)document.getElementById('me-suggestions-panel').scrollIntoView({block:'start'});
    else{view('board');lessonsPanel();if(typeof viewTabSets==='object'&&viewTabSets.board)viewTabSets.board.select('lessons');lessonsRefresh(true).catch(()=>{})}
    await refresh();if(!ui.list)return;
    const c=id?find(id):ui.list.children[0];if(c){c.scrollIntoView({block:'center'});c.focus()}
  }
  function show(){focus().catch(e=>notice(e.message,true))}
  window.suggestButton=(ref,cls)=>worth(ref,cls);window.suggestionsFocus=focus;
  window.suggestionsRefresh=()=>refresh().then(soon,e=>{if(place()&&S.got)notice(e.message,true);else if(ui.box&&typeof panelNote==='function')panelNote(ui.box.parentNode,e,'the suggestions',()=>suggestionsRefresh())});
  if(ME){
    const start=()=>refresh().then(()=>{document.getElementById('me-suggestions-panel').hidden=false;soon()}).catch(()=>{});
    addEventListener('load',()=>setTimeout(start,600));setInterval(()=>{if(!document.hidden&&!document.getElementById('me-suggestions-panel').hidden)refresh().catch(()=>{}).finally(soon)},60000);
  }else if(typeof NOW_ACTIONS!=='undefined')NOW_ACTIONS.push(r=>r.state==='stopped'&&(typeof portalMay!=='function'||portalMay('suggestion_look'))?worth({client:r.client,agent:r.agent,session:r.session,person:r.person},'sm ghost'):null);
})();
