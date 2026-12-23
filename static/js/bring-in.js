/* Bring in (hub 1.250.0; docs/bring-in.md, hubstore/bring_in.py): the rules and chats you already have, looked through one by one and saved as
   memories. The same pop-up in the portal (beside Import on Memories, and on the empty page) and on a person's own page (static/me.html), where
   every call is the person's own: me_….
   1. From where: files you choose, drop or paste, the rule files of a project on this hub, or a chat app's export.
   2. Check: one card per piece, whole, with where it would go. The clear rules are ticked; the others say why they are not. Nothing is saved by
      itself, and one that looks planted or like a password is never ticked for you.
   3. Saved, with one Undo for all of them. The files stay as they are.
   What must hold: the files are read here (static/js/bring-in-read.js, in a worker) and stay here. Only the pieces on the cards go to the hub to be
   compared, with what looks like a password taken out, and only ticked ones are saved. Text and file names are other people's: only ever set as text. An
   answer about a piece that was changed meanwhile is dropped (rev). What you were checking stays in this browser for 7 days, under your account.
   For other scripts: bringInShow(from) opens it; bringInButton(words) is a button that does. */
(()=>{
  const ME=!!document.getElementById('me-bring-in'),call=(name,args={})=>api((ME?'me_':'')+name,args);
  const KEY='aihub.bring.in',DAYS=7,STEP=40,CHAT_STEP=80,BATCH=100,MOST=500;
  const node=(tag,text,cls)=>{const n=document.createElement(tag);if(text!==undefined&&text!==null)n.textContent=text;if(cls)n.className=cls;return n};
  const many=(n,one,more)=>n+' '+(n===1?one:more||one+'s');
  const S={step:'from',info:null,pieces:[],chats:[],ticked:new Set(),opened:false,notes:[],shown:STEP,chatShown:CHAT_STEP,q:'',busy:false,ids:0,last:null,done:null,who:'',run:0};
  const ui={};

  /* ---- buttons, and what is said: inside the pop-up, where a message is seen while it is open ---- */
  function say(text,bad){if(!ui.status)return;ui.status.textContent=text||'';ui.status.className='small-note bring-in-status'+(bad?' warn-text':'');}
  function press(text,cls,fn){
    const b=node('button',text,cls);b.type='button';
    b.onclick=async()=>{
      if(b.disabled)return;
      if(S.busy){say('One moment: the last press is still on its way.');return}
      S.busy=b.disabled=true;b.setAttribute('aria-busy','true');say('');
      try{await fn(b)}catch(e){say(e.message,true)}finally{S.busy=b.disabled=false;b.removeAttribute('aria-busy');foot()}
    };
    return b;
  }
  function quick(text,cls,fn){const b=node('button',text,cls||'sm ghost');b.type='button';b.onclick=()=>{try{fn(b)}catch(e){say(e.message,true)}};return b}   // only changes this page

  /* ---- reading chats: in a worker, so the page stays alive; in the page when there is none ---- */
  const work={w:null,off:false,n:0,asks:new Map(),held:{chats:[]}};
  function here(ask,y,n){bringInAnswer(work.held,ask).then(y,n)}
  function read(ask){
    return new Promise((y,n)=>{
      if(!work.w&&!work.off&&typeof Worker==='function')try{
        work.w=new Worker('static/js/bring-in-read.js');
        work.w.onmessage=e=>{const a=work.asks.get(e.data.id);if(!a)return;work.asks.delete(e.data.id);if(e.data.error)a.n(Error(e.data.error));else a.y(e.data.ok)};
        work.w.onerror=()=>{work.off=true;work.w=null;const all=[...work.asks.values()];work.asks.clear();for(const a of all)if(a.ask.do==='open')here(a.ask,a.y,a.n);else a.n(Error('The chats could not be read. Choose the export again.'))};
      }catch(e){work.off=true;work.w=null}
      if(!work.w)return here(ask,y,n);
      const id=++work.n;work.asks.set(id,{ask,y,n});work.w.postMessage({...ask,id});
    });
  }
  function letGo(){const all=[...work.asks.values()];if(work.w)work.w.terminate();work.w=null;work.asks.clear();for(const a of all)a.n(Error('Stopped.'));work.held={chats:[]};S.chats=[];S.ticked.clear();S.kept=[]}   // the chats leave this page's memory

  /* ---- what you were checking, kept in this browser ---- */
  async function whoIs(){
    if(S.who)return S.who;
    const w=ME?(typeof me==='undefined'?null:me):typeof portalWho==='function'?await portalWho():null;
    return S.who=w?(w.hub_account?'hub-account':String(w.user||w.name||'')):'';
  }
  const place=()=>KEY+'|'+location.pathname.replace(/[^/]*$/,'')+'|'+encodeURIComponent(S.who);
  let keepTimer=0;
  function keep(now){
    clearTimeout(keepTimer);
    if(!now){keepTimer=setTimeout(()=>keep(true),500);return}
    if(!S.who)return;
    try{
      const rows=S.pieces.filter(p=>!p.secret).map(({name,body,heading,file,project,project_name,place,tick,touched,left,commands,chat,times})=>({name,body,heading,file,project,project_name,place,tick,touched,left,commands,chat,times}));
      if(!rows.length)localStorage.removeItem(place());else localStorage.setItem(place(),JSON.stringify({at:Date.now(),rows}));   // one that looks like a password is not written down here
    }catch(e){}   // more than a browser keeps: it is then lost with the tab, as before
  }
  function kept(){
    if(!S.who)return null;
    try{
      const v=JSON.parse(localStorage.getItem(place())||'null');
      if(!v||!Array.isArray(v.rows)||!(Date.now()-v.at<DAYS*86400000)){localStorage.removeItem(place());return null}
      v.rows=v.rows.filter(r=>r&&typeof r.name==='string'&&typeof r.body==='string');return v.rows.length?v:null;
    }catch(e){return null}
  }
  const since=at=>{const d=Math.round((new Date().setHours(0,0,0,0)-new Date(at).setHours(0,0,0,0))/86400000);return d<=0?'today':d===1?'yesterday':d+' days ago'};

  /* ---- the pieces ---- */
  const placeName=v=>v==='*'?'Hub-wide':((S.info&&S.info.places.find(p=>p.id===v))||{}).name||v;
  const item=(p,clean)=>({name:clean?bringInBlank(p.name):p.name,body:clean?bringInBlank(p.body):p.body,project_id:p.place==='*'?'':p.place,hub_wide:p.place==='*'});
  function look(p){p.secret=bringInBlank(p.name)!==p.name||bringInBlank(p.body)!==p.body;p.hidden=bringInSeen(p.name+p.body)!==p.name+p.body;return p}
  /** Why a piece is not ticked for you: [words, bad]. */
  function reasons(p){
    const out=[],g=p.got||{};
    if(p.why)out.push([p.why,true]);
    if(g.plan==='refused')out.push([g.why||'The hub does not take it.',true]);
    if(g.plan==='same')out.push(['You have this already.']);
    if(g.plan==='replace')out.push(['A memory with this name is there with other text. Tick this to put it in its place, or edit the name to keep both.']);
    if(g.alike)out.push([g.alike.how==='same text'?`You have this already, as "${g.alike.name}"${g.alike.hub_wide&&p.place!=='*'?' (hub-wide)':''}.`:`Nearly the same as "${g.alike.name}"${g.alike.hub_wide&&p.place!=='*'?' (hub-wide)':''}.`]);
    if(p.secret||(g.warnings&&g.warnings.length))out.push(['Looks like a password or a key. A memory is read by every agent, so take it out first.',true]);
    const signs=(g.caution||[]).filter(f=>!f.unread);
    if(signs.length)out.push(['Looks like planted instructions: '+signs.map(f=>f.why+(f.line?` (line ${f.line})`:' (in the name)')).join('; ')+'. Read it well before you tick it.',true]);
    if(signs.length<(g.caution||[]).length)out.push(['The hub could not look through all of it for planted instructions. Read it well before you tick it.',true]);
    if(!signs.length&&p.hidden)out.push(['It holds characters nobody sees. They are written out below, as [U+200B].',true]);
    if(g.not_compared&&!g.alike)out.push(['Not compared with every memory you have: that took too long. Look whether it is there already before you tick it.']);
    if(p.commands)out.push(['A list of commands or files, better kept in the file.']);
    if(g.twice)out.push(['Another piece here has the same name in the same place. Edit one of the names.',true]);
    return out;
  }
  const clear=p=>!!p.got&&!!p.place&&p.got.plan==='add'&&!p.chat&&!p.left&&!reasons(p).length;
  const risky=p=>p.secret||p.hidden||!!(p.got&&((p.got.warnings||[]).length||(p.got.caution||[]).length));
  function add(rows){
    const had=new Set(S.pieces.map(p=>p.name+'\n'+p.body)),fresh=rows.filter(r=>r.body.trim()&&!had.has(r.name+'\n'+r.body));
    for(const r of fresh)S.pieces.push(look({place:'',tick:false,rev:0,...r,id:++S.ids}));
    bringInUnlike(S.pieces);return fresh.length;
  }
  /** Ask the hub about the pieces that have a place and no answer yet, 100 at a time. An answer for a piece that changed meanwhile is dropped. */
  const asked=new Set();   // the questions on their way
  async function check(){
    const mine=S.run;
    for(;;){
      const some=S.pieces.filter(p=>p.place&&!p.got&&!p.asking).slice(0,BATCH);if(!some.length)break;
      const revs=some.map(p=>p.rev);for(const p of some){p.asking=true;p.missed=false}
      let got;const going=call('bring_in_check',{items:some.map(p=>item(p,true))});asked.add(going);   // what looks like a password stays here
      try{got=await going}catch(e){for(const p of some){p.asking=false;p.missed=true}throw e}finally{asked.delete(going)}
      some.forEach((p,i)=>{
        p.asking=false;if(p.rev!==revs[i])return;
        const was=p.tick;p.got=got.items[i]||{plan:'refused',why:'The hub did not answer about this one.'};
        if(!p.touched)p.tick=clear(p);else if(risky(p)||(p.got.plan!=='add'&&!(p.sure&&p.got.plan==='replace')))p.tick=false;   // what you ticked yourself stays, unless the answer says something you had not seen when you ticked it
        p.sure=false;if(mine===S.run)card(p,was!==p.tick);
      });
      foot();
    }
    keep();
  }
  function checkSoon(){check().catch(e=>{say(e.message+' What is not checked yet says so on its card.',true);for(const p of S.pieces)if(p.place&&!p.got)card(p)})}
  function changed(p){p.rev++;p.got=null;p.why='';p.missed=false;look(p)}
  function put(p,to){if(p.place===to)return;p.place=to;changed(p)}

  /* ---- taking files in ---- */
  async function take(files,name){
    const run=++S.run,notes=S.notes=[];let rules=0,chats=0;
    say('Reading…');
    for(const f of [...files]){
      const title=f.name||name||'Pasted text';
      try{
        const head=new Uint8Array(await f.slice(0,4).arrayBuffer()),zip=head[0]===0x50&&head[1]===0x4B;let text='',kind='chats';
        if(!zip&&f.size<=BRING_IN_FILE_MAX){text=await f.text();kind=/\0/.test(text.slice(0,4000))?'':bringInKind(text)}
        if(run!==S.run)return;
        if(!kind){notes.push(`${title} is not a text file, so it was left out.`);continue}
        if(kind==='memories'){
          if(!ME&&typeof memoryKeepImport==='function'){close();await memoryKeepImport(text,title,ui.opener);return}
          notes.push(`${title} was exported from the Memories page of a hub. The hub's owner imports it there.`);continue;
        }
        if(kind==='rules'){rules+=fileIn(text,title,'','',notes);continue}
        const got=await read({do:'open',file:f,more:chats>0||S.chats.length>0});if(run!==S.run)return;
        chats++;S.chats=got.chats;S.kept=[...(S.kept||[]),...got.kept.map(k=>({...k,file:title}))];
      }catch(e){if(run!==S.run)return;notes.push(`${title}: ${e.message}`)}
    }
    say('');
    if(chats)go('chats');else if(rules)go('check');else{draw();say(notes.join(' ')||'There was nothing to bring in.',true)}
  }
  function fileIn(text,file,project,projectName,notes){
    const got=bringInPieces(text),n=add(got.pieces.map(p=>({...p,file,project,project_name:projectName,place:project})));
    if(got.kit)notes.push(`${file}: the hub's own block was left out. Every agent has it already.`);
    if(got.imports.length)notes.push(`${file} names other files, which were not followed: ${got.imports.slice(0,8).join(', ')}. Choose them as well if you want what they say.`);
    if(got.more)notes.push(`${file}: only its first ${got.pieces.length} pieces are here, ${got.more} are not.`);
    if(!got.pieces.length)notes.push(`${file} has no text to bring in.`);else if(!n)notes.push(`${file} is in the list already.`);
    return n;
  }
  async function fromProject(rows){
    const run=++S.run,notes=S.notes=[];let n=0;say('Reading…');
    for(const f of rows){
      try{
        const got=await api('read_file',{project_id:f.project,path:f.path,revision:f.revision,include_base64:false});if(run!==S.run)return;
        if(typeof got.text!=='string'){notes.push(`${f.path} is not a text file.`);continue}
        n+=fileIn(got.text,f.path,f.project,f.project_name,notes);
      }catch(e){if(run!==S.run)return;notes.push(`${f.path}: ${e.message}`)}
    }
    say('');if(n)go('check');else{draw();say(notes.join(' '),true)}
  }

  /* ---- the pop-up ---- */
  function build(){
    const d=ui.dialog=node('dialog',undefined,'wide popup bring-in-dialog');d.id='bring-in-dialog';d.setAttribute('aria-labelledby','bring-in-title');
    const head=node('div',undefined,'dialog-head');ui.title=node('h2','Bring in what you have');ui.title.id='bring-in-title';ui.title.tabIndex=-1;ui.lead=node('p','','muted');head.append(ui.title,ui.lead);
    ui.body=node('div',undefined,'dialog-body bring-in');ui.status=node('p','','small-note bring-in-status');ui.status.setAttribute('role','status');ui.foot=node('div',undefined,'actions bring-in-foot');
    d.append(head,ui.body,ui.status,ui.foot);
    d.addEventListener('cancel',e=>{e.preventDefault();close()});
    d.addEventListener('close',()=>{keep(true);const o=ui.opener;if(o&&o.isConnected&&typeof o.focus==='function')o.focus()});
    const files=e=>e.dataTransfer&&[...(e.dataTransfer.types||[])].includes('Files');
    d.addEventListener('dragover',e=>{if(files(e)){e.preventDefault();e.dataTransfer.dropEffect=S.step==='from'?'copy':'none'}});
    d.addEventListener('drop',e=>{if(!files(e))return;e.preventDefault();if(S.step==='from'&&!S.busy)taking([...e.dataTransfer.files])});
    d.addEventListener('paste',e=>{const f=e.clipboardData&&[...(e.clipboardData.files||[])];if(S.step==='from'&&f&&f.length&&!S.busy){e.preventDefault();taking(f)}});
    document.body.append(d);
  }
  async function taking(files,name){if(!files.length)return;S.busy=true;foot();try{await take(files,name)}catch(e){say(e.message,true)}finally{S.busy=false;foot()}}
  function close(){if(typeof shut==='function')shut(ui.dialog);else ui.dialog.close()}
  async function show(from){
    if(!ui.dialog)build();
    ui.opener=from||document.activeElement;
    if(!ui.dialog.open){if(typeof openDialog==='function')openDialog(ui.dialog);else ui.dialog.showModal()}
    if(S.step==='done'&&!S.pieces.length)S.step='from';
    draw();
    try{await whoIs();S.info=await call('bring_in_files')}catch(e){say(/Unknown operation/.test(e.message)?'This hub does not have Bring in yet.':e.message,true);return}
    if(S.step==='from')draw();
  }
  function go(step){S.step=step;S.shown=STEP;S.chatShown=CHAT_STEP;S.q='';draw();ui.body.scrollTop=0;ui.title.focus();if(step==='check'){keep();checkSoon()}}
  function draw(){
    const heads={from:['Bring in what you have','You have rules and chats already. Bring them in and pick what to keep. Nothing is saved until you say so.'],chats:['Which conversations?','Tick the ones where you said how you work. They are read in this browser and stay in it.'],
      check:['Check what to keep','One card is one memory. Untick what agents need not know, and change what is not quite right.'],done:['Brought in','']};
    ui.title.textContent=heads[S.step][0];ui.lead.textContent=heads[S.step][1];ui.lead.hidden=!heads[S.step][1];
    ui.body.replaceChildren(...({from:drawFrom,chats:drawChats,check:drawCheck,done:drawDone}[S.step]()));foot();
  }

  /* ---- 1. from where ---- */
  function part(title,note){const s=node('section',undefined,'bring-in-part');s.append(node('h3',title));if(note)s.append(node('p',note,'muted small-note'));return s}
  function chooser(words,accept){
    const pick=node('input');pick.type='file';pick.multiple=true;pick.className='pick-file';pick.accept=accept;pick.tabIndex=-1;pick.setAttribute('aria-hidden','true');
    const b=quick(words,'primary',()=>{if(S.busy)return;pick.value='';pick.click()});pick.onchange=()=>taking([...pick.files]);
    const row=node('div',undefined,'actions start');row.append(b,pick);return row;
  }
  function drawFrom(){
    const out=[],old=S.pieces.length?null:kept();
    if(old||S.pieces.length){
      const n=old?old.rows.length:S.pieces.length,box=node('div',undefined,'banner bring-in-go-on'),acts=node('div',undefined,'actions start');
      acts.append(quick('Go on','primary sm',()=>{if(old){S.run++;for(const r of old.rows)S.pieces.push(look({...r,place:r.place||'',rev:0,got:null,id:++S.ids}))}go('check')}),
        quick('Forget them','sm ghost',()=>{S.pieces=[];S.run++;keep(true);draw();say('Forgotten. Nothing of them was saved.')}));
      box.append(node('span',`You were checking ${many(n,'piece')}${old?' from '+since(old.at):''}.`),acts);out.push(box);
    }
    const f=part('Files','CLAUDE.md, AGENTS.md, GEMINI.md, .cursorrules, .mdc, copilot-instructions.md, .windsurfrules, or any other Markdown or text file. Choose them, drop them here, or paste the text.');
    f.classList.add('bring-in-drop');f.append(chooser('Choose files','.md,.mdc,.markdown,.txt,.cursorrules,.windsurfrules,.clinerules,text/markdown,text/plain'));
    const paste=node('details'),area=node('textarea'),label=node('label','The text');area.rows=6;label.append(area);paste.append(node('summary','Paste the text instead'),label,
      quick('Look at this text','sm',()=>{const t=area.value;if(!t.trim())throw Error('Paste some text first.');taking([new Blob([t])],'Pasted text')}));
    f.append(paste);out.push(f);
    const pr=part('A project on this hub','The rule files that are saved in your projects.');
    if(!S.info)pr.append(node('p','Looking…','muted small-note'));
    else{
      const by=new Map();for(const x of S.info.files){if(!by.has(x.project))by.set(x.project,[]);by.get(x.project).push(x)}
      if(!by.size)pr.append(node('p','None of your projects has a rule file yet.','muted small-note'));
      const list=node('ul',undefined,'bring-in-projects');
      for(const rows of by.values()){
        const li=node('li'),w=node('span');w.append(node('strong',`${many(rows.length,'rule file')} in ${rows[0].project_name}`),node('small',rows.map(r=>r.path).slice(0,6).join(', ')+(rows.length>6?` and ${rows.length-6} more`:''),'muted'));
        const b=press('Look at them','sm',()=>fromProject(rows));b.setAttribute('aria-label',`Look at the rule files in ${rows[0].project_name}`);li.append(w,b);list.append(li);
      }
      if(by.size)pr.append(list);
      if(S.info.more)pr.append(node('p',`${S.info.more} more are not listed.`,'muted small-note'));
    }
    out.push(pr);
    const ch=part('Chats','The .zip or .json file that ChatGPT or Claude gave you, or a session file (.jsonl) of Claude Code or Codex. It is read in this browser and never sent to the hub. Only what you tick at the end is saved.');
    ch.append(chooser('Choose an export','.zip,.json,.jsonl,application/zip,application/json'));out.push(ch);
    const where=node('details'),ul=node('ul');where.append(node('summary','Where do I find these?'),ul);
    for(const [tool,text] of [['Claude Code','CLAUDE.md in your project, and .claude/CLAUDE.md in your home folder. Sessions are in .claude/projects in your home folder.'],['Codex','AGENTS.md in your project, and .codex/AGENTS.md in your home folder. Sessions are in .codex/sessions.'],
      ['Gemini CLI','GEMINI.md in your project, and .gemini/GEMINI.md in your home folder.'],['Cursor','.cursorrules, or the files in .cursor/rules, in your project.'],['GitHub Copilot','.github/copilot-instructions.md in your project.'],['Windsurf','.windsurfrules, or the files in .windsurf/rules, in your project.'],
      ['ChatGPT','Settings, Data controls, Export data. A mail with a link to the .zip follows.'],['Claude','Settings, Privacy, Export data. A mail with a link to the .zip follows.']]){const li=node('li');li.append(node('strong',tool),': '+text);ul.append(li)}
    ul.append(node('li','A name that begins with a dot is hidden on most computers. Turn on hidden files in the window where you choose, or paste the text.'));
    out.push(where);return out;
  }

  /* ---- 1b. which conversations ---- */
  const chatRows=()=>{const q=S.q.trim().toLowerCase();return S.chats.filter(c=>c.said&&(!q||c.title.toLowerCase().includes(q)))};
  function drawChats(){
    const out=notes(),tools=node('div',undefined,'bring-in-tools'),find=node('input'),label=node('label','Find a conversation');find.type='search';find.value=S.q;label.append(find);
    const list=node('ul',undefined,'bring-in-chats'),more=node('div',undefined,'actions start'),all=quick('','sm',()=>{const rows=chatRows(),on=rows.every(c=>S.ticked.has(c.id));for(const c of rows)if(on)S.ticked.delete(c.id);else S.ticked.add(c.id);fill();foot()});
    const fill=()=>{
      const rows=chatRows();all.textContent=rows.length&&rows.every(c=>S.ticked.has(c.id))?'Untick these':`Tick ${rows.length===S.chats.length?'all':'these'} (${rows.length})`;all.disabled=!rows.length;
      list.replaceChildren(...rows.slice(0,S.chatShown).map(c=>{
        const li=node('li'),l=node('label',undefined,'inline'),b=node('input');b.type='checkbox';b.checked=S.ticked.has(c.id);b.onchange=()=>{if(b.checked)S.ticked.add(c.id);else S.ticked.delete(c.id);foot();all.textContent=chatRows().every(x=>S.ticked.has(x.id))?'Untick these':all.textContent};
        const w=node('span');w.append(node('span',c.title),node('small',[c.at&&(typeof fmtDate==='function'?fmtDate(c.at):new Date(c.at*1000).toLocaleDateString()),`you wrote ${many(c.said,'message')}`].filter(Boolean).join(' · '),'muted'));l.append(b,w);li.append(l);return li}));
      if(!rows.length)list.append(node('li',S.chats.length?'No conversation has that in its title.':'There are no conversations in it.','muted'));
      more.replaceChildren(...(rows.length>S.chatShown?[quick(`Show ${Math.min(CHAT_STEP,rows.length-S.chatShown)} more`,'sm ghost',()=>{S.chatShown+=CHAT_STEP;fill()})]:[]));
    };
    find.oninput=()=>{S.q=find.value;S.chatShown=CHAT_STEP;fill()};
    tools.append(label,all);fill();out.push(tools,list,more);
    const ways=node('div',undefined,'bring-in-ways');ways.append(node('p','Find what I said about how I work looks for sentences with words such as always, never, I prefer or from now on. No model runs and it costs nothing. It knows English only for now.','muted small-note'));
    out.push(ways);return out;
  }
  async function wishes(){
    const ids=[...S.ticked],got=ids.length?await read({do:'wishes',ids}):[],file=S.chats.length===1?S.chats[0].title:'your chats';
    const told=(S.kept||[]).flatMap(k=>bringInPieces(k.text).pieces.map(p=>({...p,name:k.name&&p.name===bringInName(k.text)?k.name:p.name,file:k.file,chat:true,commands:false})));
    const n=add([...told,...got.map(w=>({name:bringInName(w.text),body:w.text,heading:'',file:w.from.length===1?w.from[0]:`${w.from[0]} and ${many(w.from.length-1,'other')}`,chat:true,times:w.times}))]);
    S.notes=[];if(!n)throw Error(`Nothing in ${file} reads like something that always holds. Tick other conversations, or bring in a file.`);
    go('check');
  }

  /* ---- 2. check ---- */
  function notes(){
    if(!S.notes.length)return [];
    const box=node('div',undefined,'banner bring-in-notes'),ul=node('ul');for(const n of S.notes)ul.append(node('li',n));box.append(ul);return [box];
  }
  function places(select,value,first){
    const add=(v,t)=>{const o=node('option',t);o.value=v;select.append(o)},i=S.info||{places:[],hub_wide:'no'};
    if(first)add('',first);
    if(i.hub_wide!=='no')add('*',i.team?`Hub-wide: every agent of everyone here reads it${i.hub_wide==='waits'?' (waits for a yes)':''}`:'Hub-wide: every agent reads it, in every project');
    for(const p of [...i.places].sort((a,b)=>a.name.localeCompare(b.name)))add(p.id,p.name);
    if(value&&![...select.options].some(o=>o.value===value))add(value,placeName(value));
    select.value=value||'';return select;
  }
  function drawCheck(){
    const out=notes(),tools=node('div',undefined,'bring-in-tools'),same=S.pieces.every(p=>p.place===S.pieces[0].place)?S.pieces[0]?.place||'':'';
    const sel=places(node('select'),same,S.pieces.some(p=>!p.place)?'Choose a place':'Each its own place'),label=node('label','Where do they go?');sel.id='bring-in-all';label.append(sel);
    sel.onchange=()=>{if(!sel.value)return;S.run++;for(const p of S.pieces)put(p,sel.value);draw();checkSoon()};
    tools.append(label,quick('Tick the clear ones','sm',()=>{for(const p of S.pieces){p.left=false;p.touched=false;p.tick=clear(p)}redraw()}),quick('Untick all','sm',()=>{for(const p of S.pieces){p.tick=false;p.touched=true}redraw()}));
    out.push(tools);
    const own=S.pieces.filter(p=>p.project&&p.project===p.place);
    if(own.length){
      const box=node('p',undefined,'small-note bring-in-own'),b=quick('Leave these to the file','sm ghost',()=>{for(const p of S.pieces)if(p.project&&p.project===p.place){p.tick=false;p.left=true;p.touched=true}redraw();say(`${many(own.length,'piece')} unticked. They stay in the file, where the agents of that project read them.`)});
      box.append(`${many(own.length,'piece')} came from a project's own rule file. Most agents that work there read that file by themselves, so they would see these twice. `,b);out.push(box);
    }
    ui.list=node('div',undefined,'bring-in-list');ui.more=node('div',undefined,'actions start');out.push(ui.list,ui.more);fillList();return out;
  }
  function fillList(){
    ui.cards=new Map();ui.list.replaceChildren(...S.pieces.slice(0,S.shown).map(p=>{const c=cardOf(p);ui.cards.set(p.id,c);return c}));
    const left=S.pieces.length-S.shown;
    ui.more.replaceChildren(...(left>0?[quick(`Show ${Math.min(STEP,left)} more`,'sm ghost',()=>{const at=S.shown;S.shown+=STEP;fillList();focusTick(S.pieces[at])}),node('span',`${S.shown} of ${S.pieces.length} shown`,'muted small-note')]:[]));
    if(!S.pieces.length)ui.list.append(node('p','Nothing is left to check.','muted'));
  }
  function redraw(){if(S.step!=='check')return;for(const p of S.pieces.slice(0,S.shown))card(p);foot();keep()}
  /** Draw one card again, unless it is being edited: then its answer waits until that is done. */
  function card(p){
    const old=S.step==='check'&&ui.cards&&ui.cards.get(p.id);if(!old||p.editing)return;
    const had=old.contains(document.activeElement)&&document.activeElement.type==='checkbox',c=cardOf(p);old.replaceWith(c);ui.cards.set(p.id,c);if(had)focusTick(p);
  }
  function focusTick(p){   // 1.258.1: its tick, or its first button when the tick rests, or the title when no piece is left
    const c=p&&ui.cards.get(p.id),b=c&&[...c.querySelectorAll('input'),...c.querySelectorAll('button')].find(n=>!n.disabled);
    if(b)b.focus();else if(!S.pieces.length)ui.title.focus();
  }
  function shownText(text,cls){
    const pre=node('pre',undefined,cls||'bring-in-text');pre.textContent=bringInSeen(text);if(text.length>1200){pre.tabIndex=0;pre.setAttribute('aria-label','The text, whole')}return pre;
  }
  function cardOf(p){
    const box=node('article',undefined,'bring-in-card'+(p.tick?' picked':'')),head=node('div',undefined,'bring-in-head'),label=node('label',undefined,'inline'),tick=node('input'),why=reasons(p),g=p.got||{};
    tick.type='checkbox';tick.checked=!!p.tick;tick.id='bring-in-tick-'+p.id;tick.disabled=g.plan==='same'||g.plan==='refused';
    tick.onchange=()=>{p.tick=tick.checked;p.touched=true;box.classList.toggle('picked',p.tick);foot();keep()};
    tick.onkeydown=e=>{   // up and down go from piece to piece, so a hundred cards need no hundred Tabs
      if(e.key!=='ArrowDown'&&e.key!=='ArrowUp')return;
      e.preventDefault();const ticks=[...ui.list.querySelectorAll('input')].filter(n=>n.type==='checkbox'&&!n.disabled),to=ticks[ticks.indexOf(tick)+(e.key==='ArrowDown'?1:-1)];if(to)to.focus();
    };
    label.append(tick,node('strong',bringInSeen(p.name)));head.append(label,node('span',p.place?placeName(p.place):'No place yet','badge'+(p.place==='*'?' info':'')));box.append(head);
    const from=[p.file&&'From '+p.file,p.project_name&&'in '+p.project_name,p.heading&&'under '+p.heading,p.times>1&&`said ${p.times} times`].filter(Boolean).join(', ');
    if(from)box.append(node('small',from,'muted bring-in-from'));
    if(p.editing){box.append(editor(p));return box}
    if(why.length||(p.place&&!p.got)){
      const ul=node('ul',undefined,'bring-in-why');ul.id='bring-in-why-'+p.id;tick.setAttribute('aria-describedby',ul.id);
      if(p.place&&!p.got)ul.append(node('li',p.missed?'Not compared yet.':'Comparing with what you have…','muted'));
      for(const [text,bad] of why)ul.append(node('li',text,bad?'warn-text':''));box.append(ul);
    }
    const there=g.plan==='replace'?g.there:g.alike&&g.alike.how!=='same text'?g.alike.body:'';
    if(there){
      const cols=node('div',undefined,'columns bring-in-both'),side=(t,text)=>{const d=node('div');d.append(node('small',t,'muted'),shownText(text));return d};
      cols.append(side(g.plan==='replace'?'There now':`"${g.alike.name}", there now`,there),side('This piece',p.body));box.append(cols);
    }else box.append(shownText(p.body));
    const acts=node('div',undefined,'actions start bring-in-acts'),at=S.pieces.indexOf(p),name=bringInSeen(p.name),b=(text,hint,fn)=>{const x=quick(text,'sm ghost',fn);x.setAttribute('aria-label',hint);acts.append(x)};
    b('Edit','Edit '+name,()=>{p.editing=true;const c=cardOf(p);ui.cards.get(p.id).replaceWith(c);ui.cards.set(p.id,c);const i=c.querySelector('.bring-in-name');if(i)i.focus()});
    if(at>0)b('Join with the one above',`Join ${name} with the one above`,()=>join(at));
    if(p.hidden)b('Take out what nobody sees','Take out what nobody sees from '+name,()=>{p.name=bringInBare(p.name);p.body=bringInBare(p.body);changed(p);card(p);checkSoon()});
    if(g.alike&&g.alike.how!=='same text'&&g.plan==='add')b(`Change "${g.alike.name}" instead`,`Put ${name} in place of ${g.alike.name}`,()=>{p.name=g.alike.name;put(p,g.alike.hub_wide?'*':g.alike.project_id);changed(p);p.touched=p.sure=true;p.tick=!p.secret;card(p);foot();checkSoon()});
    b('Leave out','Leave out '+name,()=>{S.pieces.splice(S.pieces.indexOf(p),1);fillList();foot();keep();focusTick(S.pieces[Math.min(at,S.pieces.length-1)])});
    box.append(acts);return box;
  }
  function editor(p){
    const form=node('form',undefined,'bring-in-edit'),name=node('input'),text=node('textarea'),where=places(node('select'),p.place,p.place?'':'Choose a place'),ln=node('label','Name'),lw=node('label','Where it goes'),lt=node('label','Text'),acts=node('div',undefined,'actions start'),ok=node('button','Keep this text','sm primary');
    name.className='bring-in-name';name.maxLength=160;name.required=true;name.value=p.name;text.value=p.body;text.maxLength=BRING_IN_TEXT_MAX;text.required=true;text.rows=Math.min(16,Math.max(4,p.body.split('\n').length+1));ok.type='submit';
    ln.append(name);lw.append(where);lt.append(text);
    const end=()=>{p.editing=false;card(p);focusTick(p);foot()};
    acts.append(ok,quick('Cancel','sm ghost',end));form.append(ln,lw,lt,acts);
    form.onkeydown=e=>{if(e.key==='Escape'){e.preventDefault();e.stopPropagation();end()}};
    form.onsubmit=e=>{
      e.preventDefault();const n=name.value.trim(),t=text.value;if(!n||!t.trim()){say('It needs a name and a text.',true);return}
      if(n!==p.name||t!==p.body||where.value!==p.place){p.name=n;p.body=t;p.place=where.value;changed(p);p.touched=true;p.tick=!p.secret&&!p.hidden}
      end();keep();checkSoon();
    };
    return form;
  }
  function join(at){
    const a=S.pieces[at-1],b=S.pieces[at],body=a.body+'\n\n'+b.body;
    if(body.length>BRING_IN_TEXT_MAX)throw Error(`Together they are over ${BRING_IN_TEXT_MAX.toLocaleString()} characters, more than one memory holds.`);
    a.body=body;a.chat=a.chat||b.chat;a.commands=false;a.touched=true;a.editing=false;S.pieces.splice(at,1);changed(a);a.tick=(a.tick||b.tick)&&!a.secret&&!a.hidden;fillList();foot();keep();focusTick(a);checkSoon();
  }

  /* ---- 3. saved ---- */
  const picked=()=>S.pieces.filter(p=>p.tick&&!p.editing);
  async function save(){
    const some=picked();
    if(some.some(p=>!p.place))throw Error('Choose where they go first.');
    if(some.length>MOST)throw Error(`One save takes ${MOST}. Untick some, save, then go on with the rest.`);
    while(picked().some(p=>!p.got)){await check();await Promise.all([...asked])}   // one ticked before its answer came
    const send=picked().filter(p=>p.got&&p.got.plan!=='refused');if(!send.length)throw Error('Nothing that can be saved is ticked.');
    const revs=send.map(p=>p.rev);
    const got=await call('bring_in_save',{items:send.map(p=>item(p)),replace:send.filter(p=>p.got.plan==='replace').map(p=>({project_id:p.place==='*'?'':p.place,name:p.name,hub_wide:p.place==='*',base:p.got.base}))});
    const done=new Set(),out={saved:0,waiting:[],left:[],undo:got.undo||'',noUndo:!!got.no_undo,files:new Set()};
    got.items.forEach((r,i)=>{
      const p=send[i];
      if(['added','replaced','same','waiting'].includes(r.outcome)){
        if(p.rev===revs[i])done.add(p);if(p.file&&!p.chat)out.files.add(p.file);
        if(r.outcome==='waiting')out.waiting.push(p.name);else out.saved++;
      }else{changed(p);p.why=r.why||'It was not saved.';p.tick=false;p.touched=true;out.left.push([p.name,p.why])}
    });
    S.last=send.filter(p=>done.has(p)).map(p=>({...p,got:null,rev:p.rev+1}));S.pieces=S.pieces.filter(p=>!done.has(p));S.done=out;
    go('done');keep(true);if(!ME&&typeof memoriesAgain==='function')memoriesAgain().catch(()=>{});
  }
  function drawDone(){
    const d=S.done||{saved:0,waiting:[],left:[],files:new Set()},out=[],line=node('p',undefined,'bring-in-saved');line.append(node('strong',`${d.saved} saved.`));
    if(d.undo)line.append(' ',press('Undo','sm',undo));
    if(d.noUndo)line.append(' The hub could not keep an Undo for them, so take out what you do not want one by one.');
    out.push(line);
    if(d.waiting.length)out.push(node('p',`${d.waiting.length===1?'1 waits':d.waiting.length+' wait'} for a yes, since every agent on the hub reads hub-wide memories: ${d.waiting.slice(0,10).map(bringInSeen).join(', ')}${d.waiting.length>10?' and more':''}.`,'small-note'));
    if(d.left.length){const ul=node('ul');for(const [n,w] of d.left)ul.append(node('li',`${bringInSeen(n)}: ${w}`));out.push(node('p',`${many(d.left.length,'was','were')} not saved:`,'warn-text small-note'),ul)}
    if(d.files.size)out.push(node('p',`${d.files.size===1?`The file ${[...d.files][0]} stays as it is`:'The files stay as they are'}. An agent that reads ${d.files.size===1?'it':'one'} by itself now sees these twice: there, and as a memory. Take them out of the file if you want them in one place.`,'muted small-note'));
    const acts=node('div',undefined,'actions start');
    if(S.pieces.length)acts.append(quick(`Go on with the other ${S.pieces.length}`,'primary',()=>go('check')),quick('Forget the others','ghost',()=>{S.pieces=[];keep(true);draw()}));
    acts.append(quick('Bring in something else','ghost',()=>{letGo();go('from')}));out.push(acts);return out;
  }
  async function undo(){
    const got=await api(ME?'me_undo_restore':'undo_restore',{id:S.done.undo}),stays=new Set((got.left||[]).map(l=>l.name));
    S.pieces=[...(S.last||[]).filter(p=>!stays.has(p.name)),...S.pieces];S.last=null;S.done=null;go('check');
    say(`Taken back: ${many(got.count,'memory','memories')}.`+(stays.size?` ${got.left.slice(0,3).map(l=>`"${l.name}" stays: ${l.why}`).join('. ')}.`:''));
    if(!ME&&typeof memoriesAgain==='function')memoriesAgain().catch(()=>{});
  }

  /* ---- the row at the bottom ---- */
  function foot(){
    if(!ui.foot)return;
    const kids=[],at=document.activeElement&&ui.foot.contains(document.activeElement)?document.activeElement.dataset.do:'';
    const go1=(name,b)=>{b.dataset.do=name;kids.push(b);return b};
    if(S.step==='check'||S.step==='chats')go1('back',quick('Back','ghost',()=>{S.run++;if(S.step==='chats')letGo();S.step='from';S.notes=[];draw();ui.title.focus()}));
    kids.push(node('span',undefined,'spacer'));go1('close',quick('Close','',close));
    if(S.step==='chats'){const n=S.ticked.size,b=go1('wishes',press(n?`Find what I said about how I work (${n})`:(S.kept||[]).length?'Look at what it remembered':'Find what I said about how I work','primary',wishes));b.disabled=S.busy||(!n&&!(S.kept||[]).length)}
    if(S.step==='check'){const n=picked().length,b=go1('save',press(`Save ${n} of ${S.pieces.length}`,'primary',save));b.disabled=S.busy||!n;b.setAttribute('aria-live','polite')}
    ui.foot.replaceChildren(...kids);const back=at&&kids.find(k=>k.dataset&&k.dataset.do===at);if(back&&!back.disabled)back.focus();
  }

  window.bringInShow=from=>show(from).catch(e=>notice(e.message,true));
  window.bringInButton=(words,cls)=>{const b=node('button',words||'Bring in',cls||'sm');b.type='button';b.setAttribute('aria-haspopup','dialog');b.title='Turn the rules and chats you already have into memories. You pick what to keep.';b.onclick=()=>bringInShow(b);return b};
  addEventListener('pagehide',()=>{if(S.pieces.length)keep(true)});
  if(ME)document.getElementById('me-bring-in').append(bringInButton('Bring in','primary'));
})();
