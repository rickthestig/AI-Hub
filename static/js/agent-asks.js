/* Answer a waiting agent (hub 1.251.0; hubstore/agent_asks.py, docs/answer-an-agent.md): what an agent on one of your computers waits for, as a card
   at the top of Talk and on a person's own page (static/me.html, where every call is the person's own: me_...), with an Answer button on Agents now
   (agents-now.js NOW_ACTIONS) and a row on Home. Only for computers whose owner ran `aihub.py answers on` there.
   What must hold here: the whole command is on the card above the button that allows it; a card never turns into another one under your finger
   (only a press or an address opens one, and what is new goes below it); what you typed stays while the list refreshes, and a question that closes
   meanwhile says so and keeps your words; every text is an agent's, so it is set as text, never as markup.
   For other scripts: agentAskOpen(id), agentAskGo(id or '') (no focus), agentAskHash(), agentAskTitle(row). */
(()=>{
  const ME=!!document.getElementById('me-asks-panel'),HOST=document.getElementById(ME?'me-asks':'talk-view');
  if(!HOST)return;
  const call=(name,args={})=>api((ME?'me_':'')+name,args);
  const ID=/^aq_[0-9a-f]{16}$/,HASH=/^#talk\/ask\/(aq_[0-9a-f]{16})$/,FAST=3500,SLOW=20000,WORDS=4000;
  const NAMES={claude:'Claude',codex:'Codex',opencode:'OpenCode'};
  const S={open:'',rows:[],on:{},old:[],cards:new Map(),at:0,busy:false,off:false,failed:0};
  const node=(tag,text,cls)=>{const n=document.createElement(tag);if(text!==undefined&&text!==null)n.textContent=text;if(cls)n.className=cls;return n};
  const button=(text,cls,fn)=>{const b=node('button',text,cls);b.type='button';b.onclick=fn;return b};
  const time=t=>typeof timeTag==='function'?timeTag(t,{}):node('span',new Date(t*1000).toLocaleString());
  const who=r=>(NAMES[r.agent]||r.agent)+' on '+r.computer,where=r=>r.project_name||r.folder||'';
  const upper=s=>s.charAt(0).toUpperCase()+s.slice(1);
  const waiting=()=>S.rows.filter(r=>r.mine&&r.state==='open');
  const shown=()=>!document.hidden&&(ME||['home','projects','connections','talk'].includes(currentView));

  /* ---- the parts, made once ---- */
  const ui={};
  function build(){
    if(ui.root)return;
    const root=ui.root=node('section',undefined,'asks');root.hidden=true;
    if(!ME){const h=node('h2','Waiting for your answer','asks-h');h.id='asks-h';root.setAttribute('aria-labelledby','asks-h');root.append(h)}
    ui.card=node('div');ui.list=node('ul',undefined,'asks-list');ui.list.setAttribute('aria-label',ME?'Waiting for your answer':'More that wait for your answer');
    root.append(ui.card,ui.list);HOST.prepend(root);
  }

  /* ---- one question ---- */
  const HEAD={permission:'May I run this?',choice:'A question for you',plan:'Is this plan right?',turn:'It ended with a question'};
  const HID={long:'It is too long to show whole here',secret:'Part of it looks like a secret and is not shown',part:'Not all of it could be shown here'};
  function part(p){
    const box=node('div',undefined,'ask-part');
    if(p.label)box.append(node('div',p.label,'ask-label muted'));
    const text=node(p.code?'pre':'div',p.text,p.code?'ask-code':'ask-text');if(p.code)text.dir='ltr';else text.dir='auto';
    box.append(text);return box;
  }
  function picks(card,q,i){
    const f=node('fieldset',undefined,'ask-choice'),many=q.multi,group='ask-'+card.id+'-'+i,all=[];
    f.append(node('legend',q.question));if(many)f.append(node('p','You can choose more than one.','muted small-note'));
    const line=(label,more)=>{const l=node('label',undefined,'ask-option'),b=node('input'),words=node('span');b.type=many?'checkbox':'radio';b.name=group;b.onchange=()=>said(card);words.append(node('strong',label));if(more)words.append(node('small',more,'muted'));l.append(b,words);all.push(b);return l};
    q.options.forEach((o,n)=>{f.append(line(o.label,o.description));if(o.preview)f.append(node('pre',o.preview,'ask-code'))});
    const own=line('Something else'),text=node('input');text.type='text';text.maxLength=WORDS;text.setAttribute('aria-label','Something else, in your own words');
    text.oninput=()=>{const b=all[all.length-1];if(text.value)b.checked=true;said(card)};all[all.length-1].addEventListener('change',()=>{if(all[all.length-1].checked)text.focus()});
    f.append(own,text);
    return {node:f,all,text,read(){const last=all.length-1,pick=[];all.forEach((b,n)=>{if(b.checked&&n<last)pick.push(n)});return {pick,own:all[last].checked?text.value.trim():''}},done(){const a=this.read();return !!(a.pick.length||a.own)&&!(all[all.length-1].checked&&!a.own)}};
  }
  function make(id){   // the card for one question; its parts stay the same as long as it is open, only its state is drawn again
    const card={id,got:null,row:null,busy:false,err:'',asks:[],node:node('article',undefined,'ask-card')};
    const h=card.head=node('h3','Opening the question...');h.id='ask-h-'+id;h.tabIndex=-1;card.node.setAttribute('aria-labelledby',h.id);
    card.meta=node('p','','muted small-note ask-meta');card.body=node('div',undefined,'ask-body');
    card.say=node('p','','ask-say');card.say.setAttribute('role','status');card.say.tabIndex=-1;card.say.hidden=true;
    card.acts=node('div',undefined,'actions start');card.shut=button('Close','ghost',()=>{place('');const b=ui.list.querySelector('button');if(b)b.focus()});
    card.node.append(h,card.meta,card.body,card.say,card.acts);card.acts.append(card.shut);
    return card;
  }
  function fill(card){
    const g=card.got,name=NAMES[g.agent]||g.agent,out=[];
    card.head.textContent=g.kind==='permission'&&!g.run?upper(g.title):HEAD[g.kind]||'It waits for your answer';   // "run this" is said of the agent's own shell alone; any other tool is named (the hub says which, and gives the tool as the first part)
    card.meta.replaceChildren(document.createTextNode([who(g),where(g)].filter(Boolean).join(' · ')+' · '),time(g.created));
    if(g.caution)out.push(node('p','Look closely. This text has '+g.caution+'. '+name+' may have been told to ask this by something it read.','ask-caution'));
    for(const p of g.parts||[])out.push(part(p));
    (g.questions||[]).forEach((q,i)=>{const a=picks(card,q,i);card.asks.push(a);out.push(a.node)});
    const words=card.words=g.kind==='choice'?null:node('textarea');
    if(words){
      const l=node('label',{permission:'Tell it what to do instead',plan:'What should be different',turn:'Your answer'}[g.kind],'ask-words');words.rows=g.kind==='turn'?3:2;words.maxLength=WORDS;words.oninput=()=>said(card);l.append(words);
      if(g.kind!=='turn')l.append(node('small',`Optional. It goes with "${g.kind==='plan'?'Not yet':"Don't allow"}".`,'muted'));
      out.push(l);
    }
    const cannot=g.kind!=='permission'&&g.kind!=='plan'?'':g.stopped||(g.whole?'':(HID[g.hid]||HID.part)+', so it can only be allowed on '+g.computer+'. You can still say no from here.');
    if(cannot)out.push(node('p',cannot,'ask-cannot'));
    if(g.kind==='turn')out.push(node('p','Go on with it starts a copy of that session on '+g.computer+'. The copy works on by itself in the project\'s folder there, with nobody asked again, and may change files. The session on the screen stays as it is.','small-note'));
    card.body.replaceChildren(...out);
    const yes=(text,fn)=>button(text,'primary',()=>send(card,fn)),no=(text,fn)=>button(text,'',()=>send(card,fn)),answer=(action,more)=>()=>call('agent_ask_answer',{id:card.id,fp:g.fp,action,...more});
    const allow=()=>{   // the words would be lost: they go with a no
      if(words.value.trim()){words.focus();throw Error(`What you wrote goes only with "${g.kind==='plan'?'Not yet':"Don't allow"}". Clear it first to ${g.kind==='plan'?'go ahead':'allow this'}.`)}
      return call('agent_ask_allow',{id:card.id,fp:g.fp});
    };
    const deny=()=>answer('deny',{words:words.value})();
    card.buttons={permission:()=>[...(cannot?[]:[yes('Allow once',allow)]),no("Don't allow",deny)],plan:()=>[...(cannot?[]:[yes('Go ahead',allow)]),no('Not yet',deny)],
      choice:()=>[yes('Send answer',()=>{const bad=card.asks.find(a=>!a.done());if(bad){(bad.read().pick.length||!bad.all[bad.all.length-1].checked?bad.all[0]:bad.text).focus();throw Error('Answer every question first.')}return answer('answer',{choices:card.asks.map(a=>a.read())})()})],
      turn:()=>[yes('Go on with it',()=>{if(!words.value.trim()){words.focus();throw Error('Write your answer first.')}return answer('go_on',{words:words.value})()}),no('Not now',answer('dismiss'))]}[g.kind]();
    card.acts.replaceChildren(...card.buttons,card.shut);
  }
  const typed=card=>!!(card.words&&card.words.value.trim())||card.asks.some(a=>a.text.value.trim()||a.all.some(b=>b.checked));
  function said(card){if(card.err){card.err='';state(card)}}
  /* What to say of a question that does not wait any more, or whose answer is on its way. */
  function news(card){
    const r=card.row,pc=r.computer;
    if(r.state==='sent')return 'Sent. Waiting for '+pc;
    if(r.state==='taken')return {ran:r.kind==='plan'?'It went ahead all the same: somebody had said yes at the computer before your no got there':'It ran all the same: somebody had allowed it at the computer before your no got there',
      here:'It was answered on the computer before your answer got there, so yours does not count',gone:'The agent ended before it could use your answer',left:pc+' could not use your answer, so it does not count. The question may still be on its screen'}[r.why]||
      {allow:r.kind==='plan'?pc+' has your go-ahead. If somebody had already said not yet there, that counts':pc+' has your yes, for this one time. If somebody had already said no there, it does not run',
       deny:pc+' has your no. If somebody had already '+(r.kind==='plan'?'said yes there, it goes ahead':'allowed it there, it still runs'),go_on:'Sent to '+pc}[r.how]||pc+' has your answer. If somebody had already answered there, that one counts';
    if(r.state==='away')return pc+' stopped waiting, so nothing can be sent to it now. The question may still be on its screen';
    if(r.state==='expired')return {gone:pc+' did not take your answer within a minute, so it does not count. The question may still be on its screen',time:'Nobody answered in time'}[r.why]||'This question is no longer open';
    return {here:'Answered on the computer',gone:'The agent ended, so nothing waits for this any more',time:'Nobody answered in time',off:'Answers from here were switched off on '+pc+', or agents are stopped'}[r.why]||'This question is no longer open';
  }
  function state(card){
    const r=card.row,open=!r||r.state==='open',had=card.node.contains(document.activeElement)&&document.activeElement!==card.shut&&document.activeElement.tagName==='BUTTON';
    let text=card.err;
    if(r&&!open){text=news(card)+'.'+(['closed','expired','away'].includes(r.state)&&typed(card)&&!card.sent?' What you wrote was not sent.':'')}
    else if(!text&&S.failed>1)text='The hub does not answer now, so this may be out of date.';
    if(card.say.textContent!==text)card.say.textContent=text;
    card.say.hidden=!text;card.say.classList.toggle('warn-text',!!(open&&text));card.node.dataset.state=r?r.state:'';
    for(const b of card.buttons||[]){b.hidden=!open;b.disabled=card.busy}
    if(card.words)card.words.readOnly=!open;for(const a of card.asks){a.text.readOnly=!open;for(const b of a.all)b.disabled=!open}
    if(had&&!open)card.say.focus();   // the button you were on is gone: the reason is where you are
  }
  async function send(card,fn){
    if(card.busy)return;
    card.busy=true;card.err='';state(card);
    try{
      const got=await fn();card.sent=true;card.row={...card.row,state:got.status==='dismiss'?'closed':got.status==='go_on'?'taken':'sent',how:got.status,why:got.status==='dismiss'?'left':''};S.at=0;
      if(got.warning||(got.warnings||[]).length)notice(got.warning||got.warnings.join(' '),true);
      if(got.talk&&typeof talkOpen==='function'){place('');talkOpen(got.talk)}
    }catch(e){card.err=e.message;S.at=0}
    finally{card.busy=false;state(card)}
  }
  async function read(card){
    try{
      const g=await call('agent_ask_get',{id:card.id});
      if(!card.got){card.got=g;card.row=g;fill(card);if(card.focus){card.focus=false;reach(card)}}else card.row={...card.row,state:g.state,why:g.why,how:g.how};
      card.err='';
    }catch(e){if(!card.got)card.head.textContent='The question cannot be shown';card.err=e.message;card.lost=/no longer here|not yours/i.test(e.message)}
    state(card);
  }
  const reach=card=>{card.node.scrollIntoView({block:'start'});card.head.focus({preventScroll:true})};

  /* ---- the section: the open card, then the others as rows ---- */
  function paint(){
    build();
    const card=S.open?S.cards.get(S.open):null,rows=waiting().filter(r=>r.id!==S.open);
    if(ui.card.firstChild!==(card?card.node:null))ui.card.replaceChildren(...(card?[card.node]:[]));
    if(card)state(card);
    const had=ui.list.contains(document.activeElement)?document.activeElement.dataset.id:'',old=new Map([...ui.list.children].map(n=>[n.dataset.id,n]));
    const items=rows.map(r=>{
      if(old.has(r.id))return old.get(r.id);
      const li=node('li',undefined,'ask-row'),words=node('div',undefined,'ask-row-words'),sub=node('small',who(r)+(where(r)?' · '+where(r):'')+' · ','muted');li.dataset.id=r.id;sub.append(time(r.created));
      words.append(node('strong',upper(r.title)),sub);const b=button('Answer','sm',()=>openOne(r.id));b.dataset.id=r.id;b.setAttribute('aria-label','Answer: '+r.title);li.append(words,b);return li;
    });
    if(items.length!==ui.list.children.length||items.some((n,i)=>ui.list.children[i]!==n))ui.list.replaceChildren(...items);
    if(had){const b=[...ui.list.querySelectorAll('button')].find(x=>x.dataset.id===had);if(b&&b!==document.activeElement)b.focus({preventScroll:true})}
    ui.list.hidden=!items.length;ui.root.hidden=!card&&!items.length;
    if(ME)$('me-asks-panel').hidden=ui.root.hidden;
  }
  async function look(){
    if(S.busy||S.off)return;
    S.busy=true;S.at=Date.now();
    try{
      const got=await call('agent_asks_list'),was=JSON.stringify([waiting().map(r=>r.id),S.on]);
      S.rows=got.rows;S.on=got.on||{};S.old=got.old||[];S.failed=0;
      const card=S.open?S.cards.get(S.open):null;
      if(card&&!card.busy&&!card.lost){
        const r=S.rows.find(x=>x.id===card.id);
        if(!card.got||(!r&&card.row.state!=='closed'&&card.row.state!=='expired'&&card.row.state!=='taken'))await read(card);
        else if(r&&!(card.sent&&r.state==='open')){if(r.state!==card.row.state)card.err='';card.row=r}   // an answer read just before yours got there does not take yours back
      }
      for(const [id,c] of S.cards)if(id!==S.open&&!typed(c)&&!c.busy)S.cards.delete(id);
      paint();
      if(!ME&&was!==JSON.stringify([waiting().map(r=>r.id),S.on])&&typeof nowPanels==='object')for(const k of Object.keys(nowPanels)){const p=nowPanels[k];if(p.last.length)nowRender(p,p.last,k==='now-front')}
    }catch(e){
      if(/unknown operation/i.test(e.message))S.off=true;   // an older hub: nothing of this shows
      S.failed++;if(S.open&&S.cards.get(S.open))state(S.cards.get(S.open));
    }finally{S.busy=false}
  }
  function place(id){
    id=ID.test(id||'')?id:'';
    if(S.open===id)return;
    S.open=id;build();
    if(id){if(!S.cards.has(id))S.cards.set(id,make(id));const card=S.cards.get(id);if(!card.got)read(card);S.at=0}
    paint();
    if(!ME){if(typeof routeWrite==='function'&&currentView==='talk')routeWrite()}
    else if(id||HASH.test(location.hash))try{history.replaceState(history.state,'',location.pathname+location.search+(id?'#talk/ask/'+id:''))}catch(e){}   // a sign-in for Allow comes back here
  }
  function openOne(id){
    if(!ID.test(id||''))return false;
    place(id);if(!ME&&currentView!=='talk')view('talk');
    const card=S.cards.get(id);if(card.got)reach(card);else card.focus=true;
    return true;
  }
  window.agentAskGo=place;window.agentAskOpen=openOne;
  window.agentAskHash=()=>S.open?'#talk/ask/'+S.open:'';
  window.agentAskTitle=r=>(NAMES[r.agent]||r.agent)+' asks: '+r.title;

  /* ---- Agents now ---- */
  const hints=new Map();
  function hint(r){   // no answer from here for this one: where to give it, and how to switch it on for the next
    const pc=r.computer_name||r.client_label,on=S.on[r.client],key=[r.client,r.agent,r.session].join('|'),can=on&&(r.agent==='claude'||r.agent==='opencode')&&!on.includes(r.agent),old=S.old.includes(r.client),sig=pc+can+old;
    const have=hints.get(key);if(have&&have._sig===sig)return have;
    let n;
    if(!can)n=node('span','Answer it on '+pc,'muted ask-hint');
    else{
      const line=(old?'aihub.py update\n':'')+'aihub.py answers on',row=node('div',undefined,'ask-hint-line'),copy=button('Copy','sm ghost',async()=>{try{await navigator.clipboard.writeText(line);notice('Copied.')}catch(e){notice('Copying did not work here: select the line instead.',true)}});
      n=node('details',undefined,'ask-hint');copy.setAttribute('aria-label','Copy the command');row.append(node('code',line),copy);
      n.append(node('summary','Answer it on '+pc),node('p',`To answer from here next time, run this on ${pc}. The commands its agents want to run then come here too, and you allow them one at a time.`,'small-note'),row);
    }
    n._sig=sig;if(hints.size>200)hints.clear();hints.set(key,n);return n;
  }
  if(!ME&&typeof NOW_ACTIONS==='object')NOW_ACTIONS.unshift(r=>{
    if(r.person||S.off||!S.at)return null;
    const a=waiting().find(x=>x.client===r.client&&x.agent===r.agent&&x.session===r.session);
    if(a){const b=button('Answer','sm primary',()=>openOne(a.id));b.setAttribute('aria-label','Answer '+(NAMES[r.agent]||r.agent)+': '+a.title);return b}
    return r.state==='asking'&&!r.stale?hint(r):null;
  });

  /* ---- refreshing ---- */
  function tick(){
    if(S.off||!shown()||(!ME&&typeof portalMay==='function'&&!portalMay('agent_asks_list')))return;
    const card=S.open&&(ME||currentView==='talk')?S.cards.get(S.open):null,live=card&&!card.lost&&(!card.row||['open','away','sent'].includes(card.row.state));
    if(Date.now()-S.at>=(live?FAST:SLOW))look();
  }
  setInterval(tick,1000);
  document.addEventListener('visibilitychange',()=>{if(!document.hidden){S.at=0;tick()}});
  if(ME){
    const from=()=>{const m=HASH.exec(location.hash);if(m)openOne(m[1])};
    addEventListener('hashchange',from);from();tick();
  }else new MutationObserver(()=>{if(currentView==='talk')paint();tick()}).observe(document.body,{attributes:true,attributeFilter:['data-view']});
})();
