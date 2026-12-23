/* Ask the hub a real question (hub 1.252.0; hubstore/hub_answers.py, docs/ask-the-hub.md): the second page of Talk (#talk/ask-hub, or #talk/<conversation>),
   and the same on a person's own page (static/me.html, where every call is the person's own: me_...).
   Ask shows at once what the hub holds about a question, numbered, with no model. Write an answer is a press of its own: it names who writes it and
   whose plan that uses, and nothing runs before it. An answer comes back in sentences with the numbers of their sources; one without a number says so.
   What must hold here: an answer that arrives late is drawn only in its own conversation and never over a newer one (S.done); a part of the page that
   did not change is not drawn again, so a selection, an open list and the focus stay (slot); everything shown is set as text; Keep as a memory and Go on
   in Talk only fill in a form, they save and send nothing.
   For other scripts: askHubOpen(question) opens the page and asks at once (finding costs nothing); askHubOpen.may() says whether you may. */
(()=>{
  const HOST=document.getElementById('talk-view')||document.getElementById('me-talk');
  if(!HOST)return;
  const ME=HOST.id==='me-talk',call=(name,args={})=>api((ME?'me_':'')+name,args);
  const MOST=4000,SOON=2500,LATER=15000,LIST=30000,PICK='aihub.ask.writer',H=ME?'h3':'h2',H2=ME?'h4':'h3';
  const media=q=>typeof matchMedia==='function'&&matchMedia(q).matches,FINE=media('(pointer:fine)');
  const S={on:false,open:'',rows:null,more:false,limit:50,got:new Map(),drafts:new Map(),asking:false,sending:'',follow:false,move:0,n:0,done:0,pick:'',error:'',projects:[],projectsAt:0,readAt:0,listAt:0,who:''};
  const node=(tag,text,cls)=>{const n=document.createElement(tag);if(text!==undefined&&text!==null)n.textContent=text;if(cls)n.className=cls;return n};
  const press=(text,cls,fn)=>{const b=node('button',text,cls);b.type='button';b.onclick=async()=>{if(b.disabled)return;b.disabled=true;b.setAttribute('aria-busy','true');try{await fn(b)}catch(e){notice(e.message,true)}finally{b.disabled=false;b.removeAttribute('aria-busy')}};return b};
  const time=t=>typeof timeTag==='function'?timeTag(t,{}):node('span',new Date(t*1000).toLocaleString());
  const cut=(s,n)=>{const c=[...String(s||'').replace(/\s+/g,' ').trim()];return c.length>n?c.slice(0,n-1).join('')+'…':c.join('')};
  const count=(n,one)=>n===1?'1 '+one:n+' '+one+'s';
  const may=()=>ME||typeof portalMay!=='function'||portalMay('ask_sources');
  const here=()=>ME?!document.getElementById('me-talk-panel').hidden:currentView==='talk';
  const shown=()=>!document.hidden&&S.on&&here();
  const route=()=>{if(!ME&&typeof routeWrite==='function')routeWrite()};
  const show=d=>{if(typeof openDialog==='function')openDialog(d);else if(!d.open)d.showModal()},hide=d=>{if(typeof shut==='function')shut(d);else d.close()};

  /* ---- the page's parts, made once ---- */
  const ui={};
  function strip(){   // the two pages of Talk
    if(ui.strip||!may())return;
    ui.strip=node('div',undefined,'askhub-strip');ui.strip.setAttribute('role','group');ui.strip.setAttribute('aria-label','What this page is for');
    ui.toTalk=press('Talk with an agent','sm',()=>{turn(false);route()});ui.toAsk=press('Ask the hub','sm',()=>{turn(true);go(S.open);ui.text.focus({preventScroll:true})});
    ui.strip.append(ui.toTalk,ui.toAsk);HOST.prepend(ui.strip);pressed();
  }
  function pressed(){if(!ui.strip)return;ui.toTalk.setAttribute('aria-pressed',String(!S.on));ui.toAsk.setAttribute('aria-pressed',String(S.on))}
  function turn(on){
    S.on=on;if(on)HOST.dataset.ask='1';else delete HOST.dataset.ask;
    strip();pressed();if(on)build();
  }
  function build(){
    if(ui.root)return;
    const root=ui.root=node('div',undefined,'askhub'),main=ui.main=node('div',undefined,'askhub-main'),side=ui.side=node('div',undefined,'askhub-side');
    ui.said=node('p','','sr-only');ui.said.setAttribute('role','status');
    ui.back=press('All questions','sm ghost askhub-back',()=>{go('');ui.text.focus({preventScroll:true})});
    ui.intro=node('div',undefined,'askhub-intro');
    ui.intro.append(node(H,'Ask the hub'),node('p','Ask in your own words. The hub shows what it holds about it: memories, saves, board tasks, your quick tasks, skills and files you may read. Nothing goes to an agent or a model until you choose who writes an answer.','muted'));
    ui.turns=node('div',undefined,'askhub-turns');
    const form=ui.form=node('form',undefined,'askhub-form'),lab=node('label',undefined,'askhub-q');ui.label=node('span','Your question');ui.text=node('textarea');ui.text.rows=2;ui.text.maxLength=MOST;lab.append(ui.label,ui.text);
    ui.in=node('label','In ','askhub-in');ui.project=node('select');ui.in.append(ui.project);
    ui.send=node('button','Ask','primary');ui.send.type='submit';ui.not=press('Not now','ghost',()=>{S.follow=false;paint();const b=ui.turns.querySelector('.askhub-follow');if(b)b.focus()});
    ui.tell=node('p','','small-note askhub-tell');ui.tell.setAttribute('role','status');
    const row=node('div',undefined,'askhub-row');row.append(ui.in,node('span',undefined,'spacer'),ui.not,ui.send);form.append(lab,row,ui.tell);
    ui.examples=node('div',undefined,'askhub-examples');
    ui.text.oninput=()=>{S.drafts.set(S.open,ui.text.value);problem('');grow()};
    ui.text.onkeydown=e=>{if(e.key==='Enter'&&FINE&&!e.shiftKey&&!e.altKey&&!e.isComposing){e.preventDefault();form.requestSubmit?form.requestSubmit():ask()}};
    form.onsubmit=e=>{e.preventDefault();ask()};
    ui.list=node('ul',undefined,'talk-list');ui.list.setAttribute('aria-label','Your earlier questions');
    ui.fresh=press('New','sm',()=>{go('');ui.text.focus()});ui.fresh.setAttribute('aria-label','New question');
    ui.more=press('Show more','sm ghost',async()=>{S.limit=Math.min(200,S.limit+50);await list()});ui.more.hidden=true;
    const top=node('div',undefined,'talk-side-top');top.append(node(H,'Earlier questions'),ui.fresh);side.append(top,ui.list,ui.more);
    main.append(ui.said,ui.back,ui.intro,ui.turns,form,ui.examples);root.append(main,side);HOST.append(root);
    fillProjects();
  }
  const problem=t=>{if(ui.tell.textContent!==t)ui.tell.textContent=t;ui.tell.hidden=!t};
  const say=t=>{ui.said.textContent='';ui.said.textContent=t};
  function grow(){ui.text.style.height='auto';ui.text.style.height=Math.min(ui.text.scrollHeight+2,Math.max(120,innerHeight*0.4))+'px'}

  /* ---- projects, for "In" and for the examples ---- */
  async function projectsRead(){
    if(Date.now()-S.projectsAt<60000)return;
    S.projectsAt=Date.now();const got=await api('list_projects');
    S.projects=(Array.isArray(got)?got:[]).filter(p=>!p.archived).sort((a,b)=>(b.updated||0)-(a.updated||0));fillProjects();examples();
  }
  function fillProjects(){
    const was=ui.project.value;ui.project.replaceChildren();
    for(const [v,t] of [['','all my projects'],...[...S.projects].sort((a,b)=>String(a.name).localeCompare(String(b.name))).map(p=>[p.id,p.name])]){const o=node('option',t);o.value=v;ui.project.append(o)}
    ui.project.value=S.projects.some(p=>p.id===was)?was:'';
  }
  function examples(){
    const p=S.projects.map(x=>x.name),at=i=>p[i%p.length];ui.examples.replaceChildren();
    ui.examples.hidden=!!S.open||!p.length;if(!p.length)return;
    ui.examples.append(node('p','For example:','muted small-note'));
    for(const q of [`What is left to do in ${at(0)}?`,`What changed lately in ${at(1)}?`,`What did we decide about ${at(2)}?`])ui.examples.append(press(q,'askhub-example',()=>{ui.project.value='';return ask(q)}));
  }

  /* ---- asking ---- */
  async function ask(text,opts={}){
    const typed=text===undefined,q=typed?ui.text.value:text,on=S.open,r=S.got.get(on);
    if(S.asking)return problem('The hub is still looking. One moment.');
    if(!q.trim()&&!opts.again){problem('Write a question first.');ui.text.focus();return}
    const args=opts.again?{again:opts.again}:{question:q.slice(0,MOST),project_id:on||opts.everywhere?'':ui.project.value,...(on&&typed&&r?{after:r.id}:{})};
    const mine=S.move;S.asking=true;problem('');paintForm();
    try{
      const got=await call('ask_sources',args);keep(got);
      if(typed&&(S.drafts.get(on)||'')===q)S.drafts.delete(on);
      const last=got.turns[got.turns.length-1],n=last.sources.length;
      if(mine===S.move&&S.on){S.follow=false;go(got.thread,true);say(n?count(n,'source')+' found.':'Nothing found.');const t=ui.turns.lastElementChild;if(t){t.querySelector('.askhub-question').focus({preventScroll:true});t.scrollIntoView({block:'start'})}}
      list().catch(()=>{});
    }catch(e){if(mine===S.move&&here())problem(e.message);else notice('Your question was not asked: '+e.message,true)}
    finally{S.asking=false;paintForm()}
  }
  function keep(r){S.done=++S.n;S.got.set(r.thread,r)}   // the answer to a press: what was read before it no longer counts
  let reading='';
  async function read(id){
    if(reading===id)return;
    const mine=++S.n,have=S.got.get(id);reading=id;
    try{
      const r=await call('ask_get',{id,...(have?{stamp:have.stamp}:{})});
      if(mine<S.done||S.sending===id)return;
      S.done=mine;if(r.same)return;
      S.got.set(id,r);S.error='';
      if(S.open===id){
        paint();
        if(have&&have.busy&&!r.busy){const t=r.turns[r.turns.length-1];say(t.state==='answered'?'The answer is here.':t.state==='failed'?'There is no answer: '+t.why:'')}
      }
      if(have&&have.busy&&!r.busy)list().catch(()=>{});
    }catch(e){if(S.open===id&&!have){S.error=e.message;paint()}}
    finally{if(reading===id)reading='';S.readAt=Date.now()}
  }
  async function write(t,writer){
    const id=S.open,was=S.got.get(id);S.sending=id;
    try{const r=await call('ask_write',{id:t.id,writer:{computer:writer.computer,agent:writer.agent,model:writer.model}});keep(r);if(S.open===id){paint();const a=ui.turns.lastElementChild.querySelector('.askhub-state');if(a){a.focus({preventScroll:true});a.scrollIntoView({block:'nearest'})}}list().catch(()=>{})}
    catch(e){S.sending='';if(was)was.stamp='';read(id);throw e}   // the writers may have changed: show those there are
    finally{if(S.sending===id)S.sending=''}
  }

  /* ---- who writes ---- */
  const pickKey=()=>PICK+'|'+location.pathname.replace(/[^/]*$/,'')+'|'+encodeURIComponent(S.who);
  async function whoIs(){
    if(S.who)return;
    const w=ME?(typeof me==='undefined'?null:me):typeof portalWho==='function'?await portalWho():null;S.who=w?(w.hub_account?'hub-account':String(w.user||w.name||'')):'';
    if(S.who&&!S.pick)try{S.pick=localStorage.getItem(pickKey())||''}catch(e){}
  }
  function picked(id){S.pick=id;if(S.who)try{localStorage.setItem(pickKey(),id)}catch(e){}}

  /* ---- one question and its answer ---- */
  function marks(text,hits){   // the text with the words that match marked, as nodes
    const out=node('span'),words=(hits||[]).filter(Boolean).map(w=>w.replace(/[.*+?^${}()|[\]\\]/g,'\\$&'));
    if(!words.length){out.textContent=text;return out}
    let re;try{re=new RegExp(`(?<![\\p{L}\\p{N}])(?:${words.join('|')})[\\p{L}\\p{N}]*|(?:${words.filter(w=>/[\p{Script=Han}\p{Script=Hiragana}\p{Script=Katakana}\p{Script=Hangul}]/u.test(w)).join('|')||'(?!)'})`,'giu')}catch(e){out.textContent=text;return out}
    let at=0;for(const m of text.matchAll(re)){if(!m[0])continue;if(m.index>at)out.append(node('span',text.slice(at,m.index)));out.append(node('mark',m[0],'hl'));at=m.index+m[0].length}
    if(at<text.length)out.append(node('span',text.slice(at)));return out;
  }
  function slot(box,key,sig,make){   // one part of a question, drawn again only when what it shows changed
    const s=box._slots||(box._slots={}),was=s[key];
    if(was&&was._sig===sig)return;
    const n=node('div',undefined,'askhub-'+key);n._sig=sig;make(n);
    if(was)was.replaceWith(n);else box.append(n);s[key]=n;
  }
  function light(box,n,on){for(const x of box.querySelectorAll('[data-n]'))x.classList.toggle('is-lit',on&&String(x.dataset.n)===String(n))}
  function refs(box,t,s){
    return s.n.map(n=>{
      const src=t.sources.find(x=>x.n===n),b=node('button',String(n),'askhub-ref');b.type='button';b.dataset.n=n;b.setAttribute('aria-label','Source '+n+(src&&src.title?': '+src.title:''));
      b.onclick=()=>open(t,n);b.onmouseenter=b.onfocus=()=>light(box,n,true);b.onmouseleave=b.onblur=()=>light(box,n,false);return b;
    });
  }
  function answer(n,box,t,last){
    const w=t.writer||{},by=[w.model||w.agent,w.name].filter(Boolean).join(' on ');
    if(t.state==='waiting'||t.state==='working'){
      const line=node('p',undefined,'talk-now askhub-state');line.tabIndex=-1;const dot=node('span',undefined,'talk-dot');dot.setAttribute('aria-hidden','true');
      line.append(dot,node('span',t.state==='working'?by+' is writing the answer':'Waiting for '+(w.name||'the computer')+' to take it'));n.append(line);
      if(last)n.append(press('Stop','sm',async()=>{const id=S.open,r=await call('ask_stop',{id:t.id});if(r.stopping)notice('Stopping. It ends as soon as the computer hears of it.');keep(r);if(S.open===id)paint()}));
      return;
    }
    if(t.state==='failed'||t.state==='stopped'){n.append(node('p',t.state==='stopped'?'Stopped. No answer was written.':'There is no answer: '+(t.why||'the computer did not say why'),'askhub-state '+(t.state==='failed'?'warn-text':'muted')));return}
    if(t.state!=='answered')return;
    n.append(node(H2,'Answer','sr-only'));
    const none=t.parts.length&&t.parts.every(p=>p.says.every(s=>s.plain));
    if(none)n.append(node('p','No sentence of this answer names a source. Check it before you use it.','small-note warn-text'));
    let ul=null;
    for(const p of t.parts){
      const line=node(p.item?'li':'p');if(p.item){if(!ul)n.append(ul=node('ul'));ul.append(line)}else{ul=null;n.append(line)}
      p.says.forEach((s,i)=>{
        const one=node('span',undefined,'askhub-say'+(s.plain?' is-plain':''));one.append(node('span',(i?' ':'')+s.text),...refs(box,t,s));
        if(s.plain&&!none)one.append(node('small','not from a source','askhub-mark'));line.append(one);
      });
    }
    n.append(node('p',`Written by ${by||'an agent'}${w.local?', which stays on that computer':''}, from the sources below.`+(t.left?` ${count(t.left,'source')} ${t.left===1?'was':'were'} left out: the rules of ${t.left===1?'its project keep it':'their projects keep them'} from this writer.`:''),'muted small-note'));
    const acts=node('div',undefined,'actions start');
    if(last)acts.append(follow());
    if(!ME&&document.getElementById('memory-form')&&(typeof portalMay!=='function'||portalMay('memory_save')))acts.append(press('Keep as a memory','sm ghost',b=>keepMemory(t,b)));
    if(navigator.clipboard)acts.append(press('Copy','sm ghost',async()=>{await navigator.clipboard.writeText(t.text);notice('Copied.')}));
    if(typeof talkNew==='function')acts.append(press('Go on in Talk','sm ghost',()=>talkNew({text:`I asked the hub: ${t.question}\n\nIt answered:\n${t.text.split('\n').map(x=>'> '+x).join('\n')}\n\n`})));
    n.append(acts);
  }
  const follow=()=>press('Ask a follow-up','sm askhub-follow',()=>{S.follow=true;paint();ui.text.focus();ui.form.scrollIntoView({block:'nearest'})});
  function found(n,box,t){
    if(t.removed&&!t.sources.length){n.append(node('p','What the hub found was removed with it.','muted small-note'));return}
    const d=node('details'),s=node('summary',t.sources.length?'What the hub found: '+count(t.sources.length,'source'):'The hub found nothing about this');d.open=!(t.state==='answered'&&media('(max-width:760px)'));d.append(s);n.append(d);
    if(!t.sources.length){d.append(node('p',t.project?'Nothing you may read in this project has these words. Try other words, or ask in all your projects.':'Nothing you may read has these words. Try other or fewer words.','muted'));return}
    const ol=node('ol',undefined,'askhub-sources');d.append(ol);
    for(const x of t.sources){
      const li=node('li'),b=node('button',undefined,'askhub-source');li.dataset.n=x.n;b.type='button';
      if(x.hidden){li.append(node('span',String(x.n),'askhub-n'),node('p','You can no longer read this source.','muted'));ol.append(li);continue}
      const top=node('span',undefined,'askhub-source-top'),sub=node('small',undefined,'muted');sub.append(node('span',[x.kind_name,x.project_name].filter(Boolean).join(' · ')+(x.at?' · ':'')));if(x.at)sub.append(time(x.at));
      top.append(node('strong',x.title));for(const f of [x.gone?'Not there any more':'',x.changed?'Changed since':''])if(f)top.append(node('span',f,'pill pill-warning'));
      const text=marks(x.text,x.hits);text.className='askhub-excerpt';b.append(top,sub,text);b.onclick=()=>open(t,x.n);
      li.append(node('span',String(x.n),'askhub-n'),b);ol.append(li);
    }
  }
  function writers(n,box,t,r){
    const ws=r.writers||[],again=t.state==='answered',bar=node('div',undefined,'askhub-write');
    if(ws.length){
      const lab=node('label',again?'Have it written again by ':'Written by '),sel=node('select'),note=node('p','','muted small-note');ui.writer=sel;
      for(const w of ws){const o=node('option',w.label);o.value=w.id;sel.append(o)}
      sel.value=ws.some(w=>w.id===S.pick)?S.pick:ws[0].id;const one=()=>ws.find(w=>w.id===sel.value)||ws[0];
      const about=()=>{const w=one(),k=w.left_out;note.textContent=(k?`Leaves out ${k} of ${count(t.sources.length,'source')}: the rules of ${k===1?'its project keep it':'their projects keep them'} from this writer. `:'')+(w.local?'Your question and the sources stay on that computer.':'Your question and the sources go to that agent\'s model.')};about();
      sel.onchange=()=>{picked(sel.value);about()};lab.append(sel);sel.onblur=()=>setTimeout(paint,400);
      bar.append(lab,press(again?'Write it again':'Write an answer',again?'sm':'primary',async()=>{picked(one().id);await write(t,one())}));n.append(bar,note);
    }else if(t.sources.length&&!again){
      bar.append(node('p','No computer that can write is on. You still have the sources.'));n.append(bar,node('p','A computer can write when its AI Hub client (aihub-1.96.0 or later) is running and it has Claude Code, Codex, OpenCode or a local model service.','muted small-note'));
    }
    const acts=node('div',undefined,'actions start');if(!again)acts.append(follow());
    if(!t.removed)acts.append(Object.assign(press('Ask again','sm ghost',()=>ask('',{again:t.id})),{title:'Look it up afresh. An answer that is there goes'}));
    acts.append(press('Forget','sm ghost',async()=>{
      const id=S.open;if(!await askYesNo({title:'Forget this question?',text:r.turns.length>1?'The questions of this conversation, their sources and their answers are removed.':'The question, its sources and its answer are removed.',yes:'Forget',danger:true}))return;
      await call('ask_forget',{id:t.id});S.got.delete(id);S.drafts.delete(id);notice('Forgotten.');if(S.open===id)go('');await list();
    }));n.append(acts);
  }
  function paintTurn(box,t,r,last){
    slot(box,'head',JSON.stringify([t.question,t.project_name,t.removed]),n=>{
      const h=node(H2,t.removed?"This question was removed after the hub's retention time.":t.question,'askhub-question'+(t.removed?' muted':''));h.tabIndex=-1;
      const sub=node('p',undefined,'muted small-note');sub.append(node('span',(t.project?'In '+(t.project_name||'a project that is gone'):'In all your projects')+' · '),time(t.created));n.append(h,sub);
    });
    slot(box,'fixed',JSON.stringify(t.fixed),n=>{
      if(!t.fixed)return;n.append(node('p',t.fixed.answer));
      const ul=node('ul');for(const e of t.fixed.evidence||[])if(e.kind==='task'&&!ME&&typeof boardOpen==='function'){const li=node('li'),b=press(e.label,'link-button',()=>{view('board');return boardOpen(e.ref)});li.append(b);ul.append(li)}else ul.append(node('li',e.label));
      if(ul.children.length)n.append(ul);n.append(node('p','From the hub\'s own records, with no model.','muted small-note'));
    });
    slot(box,'answer',JSON.stringify([t.state,t.why,t.parts,t.writer,t.left,last,t.state==='answered'&&t.sources.map(s=>s.title)]),n=>answer(n,box,t,last));
    slot(box,'found',JSON.stringify([t.sources,t.state==='answered',t.removed]),n=>found(n,box,t));
    const busy=t.state==='waiting'||t.state==='working';
    if(!(ui.writer&&document.activeElement===ui.writer&&box.contains(ui.writer)&&last&&!busy))   // never from under the hand that chooses: it is drawn when the choice is left
      slot(box,'who',JSON.stringify([last,busy,last&&!busy&&[r.writers,t.state==='answered',t.id,r.turns.length,t.sources.length]]),n=>{if(last&&!busy)writers(n,box,t,r)});
  }
  function paintForm(){
    const r=S.got.get(S.open),busy=!!(r&&r.busy);
    ui.form.hidden=!!S.open&&!(S.follow&&r);ui.in.hidden=!!S.open;ui.not.hidden=!S.open;ui.label.textContent=S.open?'Your follow-up':'Your question';
    ui.send.textContent=S.asking?'Looking…':'Ask';ui.send.disabled=S.asking||(!!S.open&&busy);ui.send.setAttribute('aria-busy',String(S.asking));
    for(const b of ui.examples.querySelectorAll('button'))b.disabled=S.asking;
  }
  function paint(){
    if(!ui.root)return;
    const r=S.got.get(S.open);ui.root.dataset.open=S.open;ui.intro.hidden=!!S.open;ui.examples.hidden=!!S.open||!S.projects.length;ui.back.hidden=!S.open;
    if(!S.open)ui.turns.replaceChildren();
    else if(!r)ui.turns.replaceChildren(node('p',S.error?(/No such question/.test(S.error)?'This question is not there any more.':S.error):'Opening…','muted'));
    else{
      const old=new Map([...ui.turns.children].map(n=>[n._n,n])),out=r.turns.map((t,i)=>{const key=r.thread+'/'+i,box=old.get(key)||Object.assign(node('article',undefined,'askhub-turn'),{_n:key});paintTurn(box,t,r,i===r.turns.length-1);return box});
      if(out.length!==ui.turns.children.length||out.some((n,i)=>ui.turns.children[i]!==n))ui.turns.replaceChildren(...out);
    }
    paintForm();
  }

  /* ---- a source, opened ---- */
  let openSeq=0;
  async function open(t,n){
    const mine=++openSeq;let d=ui.dialog;
    if(!d){
      d=ui.dialog=node('dialog',undefined,'wide askhub-sheet');d.setAttribute('aria-labelledby','askhub-sheet-title');
      const head=node('div',undefined,'dialog-head');ui.sheetTitle=node('h2','');ui.sheetTitle.id='askhub-sheet-title';ui.sheetSub=node('p','','muted');head.append(ui.sheetTitle,ui.sheetSub);
      ui.sheet=node('div',undefined,'dialog-body');ui.sheet.tabIndex=0;ui.sheet.setAttribute('role','region');ui.sheet.setAttribute('aria-label','The source');
      ui.sheetActs=node('div',undefined,'actions');d.append(head,ui.sheet,ui.sheetActs);d.addEventListener('cancel',e=>{e.preventDefault();hide(d)});
      d.addEventListener('click',e=>{if(e.target===d)hide(d)});document.body.append(d);
    }
    const src=t.sources.find(x=>x.n===n)||{},close=node('button','Close');close.type='button';close.onclick=()=>hide(d);
    ui.sheetTitle.textContent=`Source ${n}${src.title?': '+src.title:''}`;ui.sheetSub.textContent='Opening…';ui.sheet.replaceChildren();ui.sheetActs.replaceChildren(close);show(d);
    let s;try{s=await call('ask_source',{id:t.id,n})}catch(e){if(mine===openSeq)ui.sheetSub.textContent=e.message;return}
    if(mine!==openSeq)return;
    ui.sheetSub.replaceChildren();
    if(s.hidden||s.gone){ui.sheetSub.textContent=s.hidden?'You can no longer read this source.':'It is not on the hub any more. This is what was kept of it:';if(s.gone&&src.text)ui.sheet.append(node('p',src.text,'askhub-text'));return}
    ui.sheetSub.append(node('span',[s.kind_name,s.project_name,s.kind==='file'?'revision '+s.revision:''].filter(Boolean).join(' · ')+(s.at?' · ':'')));if(s.at)ui.sheetSub.append(time(s.at));
    if(s.changed)ui.sheet.append(node('p',s.older?'The file changed since. This is the revision the answer was found in.':'It changed since the question was asked. This is how it is now.','small-note warn-text'));
    const text=marks(s.text,s.hits),pre=node(s.kind==='file'?'pre':'div',undefined,'askhub-text');pre.append(text);ui.sheet.append(pre);if(s.cut)ui.sheet.append(node('p','Only the beginning is shown here.','muted small-note'));
    if(!ME&&typeof openSearchHit==='function')ui.sheetActs.prepend(press('Open where it lives','',async()=>{hide(d);await lives(s)}));
    const first=text.querySelector('mark');if(first)first.scrollIntoView({block:'center'});
  }
  function lives(s){
    if(s.kind==='memory')return openSearchHit('memories',{name:s.ref,hub_wide:!s.project,project_id:s.project});
    if(s.kind==='save')return openSearchHit('notes',{project:s.project,revision:+s.ref});
    if(s.kind==='task')return openSearchHit('board',{id:s.ref});
    if(s.kind==='quick')return openSearchHit('handoffs',{kind:'prompt',id:s.ref});
    if(s.kind==='skill')return openSearchHit('skills',{name:s.ref});
    return openSearchHit('files',{project:s.project,revision:s.revision,path:s.ref},s.hits);
  }
  async function keepMemory(t,from){   // fills in the memory form; Save there is yours
    const body=$('memory-new-body');
    if(body.value.trim()&&!await askYesNo({title:'Replace what is in the memory form?',text:'You began a memory there that is not saved yet.',yes:'Replace it',danger:true}))return;
    await memories();const scope=$('memory-new-scope');scope.value=[...scope.options].some(o=>o.value===t.project)?t.project:'';$('memory-new-name').value=cut(t.question,80);body.value=t.text;
    if(typeof popupOpen==='function'&&document.getElementById('popup-memory-add'))popupOpen('memory-add',document.getElementById('memory-add-open')||from);else if(window.revealIn)revealIn(body);
    $('memory-new-name').focus();
  }

  /* ---- earlier questions ---- */
  let listSeq=0;
  async function list(){
    const mine=++listSeq,r=await call('asks_list',{limit:S.limit});if(mine!==listSeq)return;
    S.rows=r.rows;S.more=r.more;S.listAt=Date.now();paintList();
  }
  function paintList(){
    if(!ui.root||!S.rows)return;
    const had=document.activeElement&&ui.list.contains(document.activeElement)?document.activeElement.dataset.id:'',old=new Map([...ui.list.children].map(n=>[n._id,n]));
    ui.list.replaceChildren(...S.rows.map(r=>{
      const sig=JSON.stringify([r,r.thread===S.open]),was=old.get(r.thread);if(was&&was._sig===sig)return was;
      const li=node('li'),b=node('button',undefined,'talk-item'),line=node('span',undefined,'talk-item-top');li._sig=sig;li._id=b.dataset.id=r.thread;b.type='button';line.append(node('strong',r.title));
      const pill={answered:['Answered','success'],waiting:['Waiting','info'],working:['Writing','info']}[r.state];if(pill)line.append(node('span',pill[0],'pill pill-'+pill[1]));
      const sub=node('small',r.count>1?count(r.count,'question')+' · ':'','muted');sub.append(time(r.at));b.append(line,sub);if(r.thread===S.open)b.setAttribute('aria-current','true');b.onclick=()=>go(r.thread);li.append(b);return li;
    }));
    if(!S.rows.length)ui.list.append(node('li','What you ask will be listed here. Only you can see it.','muted small-note talk-none'));
    ui.more.hidden=!S.more;
    if(had){const b=[...ui.list.querySelectorAll('button')].find(x=>x.dataset.id===had);if(b)b.focus({preventScroll:true})}
  }

  /* ---- going to one ---- */
  function go(id,drawn){
    if(!S.on)turn(true);
    build();const other=S.open!==id;S.open=id||'';S.move++;S.error='';if(other)S.follow=false;
    if(other)ui.turns.replaceChildren();
    if(!ME&&currentView!=='talk')view('talk');
    ui.text.value=S.drafts.get(S.open)||'';problem('');examples();paint();grow();route();paintList();
    if(other&&S.open&&!drawn&&ui.root.getBoundingClientRect().top<0)ui.root.scrollIntoView({block:'start'});
    if(S.open&&!drawn)read(S.open);
    begin();
  }
  function begin(){   // what the page needs besides the question, each on its own: a slow one keeps nothing waiting
    whoIs().catch(()=>{});projectsRead().catch(()=>{S.projectsAt=0});if(!S.rows||Date.now()-S.listAt>LIST)list().catch(e=>notice(e.message,true));
  }
  window.askHubOpen=(question='')=>{go('');const q=String(question||'').trim();if(q){ui.text.value=q;S.drafts.set('',q);return ask()}ui.text.focus()};
  window.askHubOpen.may=may;
  {
    const hash=window.talkHash,showPart=window.talkShow,openTalk=window.talkOpen,fresh=window.talkNew;
    window.talkHash=()=>S.on?'#talk/'+(S.open||'ask-hub'):hash();
    window.talkShow=part=>{
      if((part==='ask-hub'||/^aq_[0-9a-f]{16}$/.test(part||''))&&may()){const id=part==='ask-hub'?'':part;if(!S.on||S.open!==id||currentView!=='talk')go(id);return}
      if(S.on)turn(false);return showPart(part);
    };
    window.talkOpen=id=>{if(S.on)turn(false);return openTalk(id)};
    window.talkNew=o=>{if(S.on)turn(false);return fresh(o)};
  }
  function tick(){
    if(!ui.root||!shown())return;
    const r=S.got.get(S.open),t=Date.now();
    if(S.open&&!S.error&&S.sending!==S.open&&t-S.readAt>=(r&&r.busy?SOON:LATER)){S.readAt=t;read(S.open)}
    if(t-S.listAt>=LIST&&S.rows){S.listAt=t;list().catch(()=>{})}
  }
  setInterval(tick,1000);
  document.addEventListener('visibilitychange',()=>{if(shown()){S.readAt=0;tick()}});
  if(ME)call('asks_list',{limit:S.limit}).then(r=>{S.rows=r.rows;S.more=r.more;S.listAt=Date.now();document.getElementById('me-talk-panel').hidden=false;strip()}).catch(()=>{});   // an older hub, or no access: Talk alone
  else{
    const first=async()=>{if(currentView!=='talk'||ui.strip)return;if(typeof portalWho==='function')await portalWho();strip();if(S.on&&!may()){turn(false);route()}};
    new MutationObserver(()=>first().catch(()=>{})).observe(document.body,{attributes:true,attributeFilter:['data-view']});
    (window.jumpToExtras=window.jumpToExtras||[]).push(()=>may()?[{label:'Ask the hub a question',hint:'Action',run:()=>askHubOpen()}]:[]);
    (window.jumpToTyped=window.jumpToTyped||[]).push(q=>may()&&q.length>3&&(/[?？؟]$/.test(q)||q.split(/\s+/).length>=5)?[{group:'Ask the hub',label:'Ask the hub: '+cut(q,90),hint:'Question',run:()=>askHubOpen(q)}]:[]);
  }
})();
