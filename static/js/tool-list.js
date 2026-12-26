/* Tools and permissions (hub 1.279.0; hubstore/tool_list.py, hubweb/tool_ops.py, docs/tools-and-permissions.md): Settings, Infrastructure. One list of tool servers (MCP) and of
   rules for commands and tools, for the agents on every computer of the hub's own account; where each computer stands, with the command to type there; and which servers and
   rules each computer has now, so that one can be used everywhere. The hub never makes a computer apply it. What a computer or a server said is shown as text only.
   Changes to the list are kept here until Save, so that ten changes are one version. */
'use strict';
(()=>{
 const AGENTS={claude:'Claude Code',codex:'Codex',gemini:'Gemini CLI',opencode:'OpenCode'},DO={never:'Never',ask:'Ask first',allow:'Without asking'},LEFT='(left out)';
 const may=op=>typeof portalMay!=='function'||portalMay(op);
 let turn=0,state=null,draft=null,ids=0,form=null;
 const small=t=>el('p',t,'muted small-note'),button=(t,c,f)=>{const b=el('button',t,('sm '+(c||'')).trim());b.type='button';b.onclick=f;return b};
 const names=xs=>xs.length<2?xs.join(''):xs.slice(0,-1).join(', ')+' and '+xs.at(-1),plain=x=>JSON.stringify([x.servers.map(s=>[s.name,s.url||[s.command,s.args],s.token||'',[...s.keys||[]].sort(),s.agents,[...s.computers||[]].sort()]),x.rules.map(r=>ruleKey(r)+r.do).sort()]);
 const quoted=w=>/^[\w@%+=:,./~-]+$/.test(w)?w:"'"+w.replace(/'/g,"'\\''")+"'";
 const line=s=>s.url||[s.command,...s.args||[]].map(quoted).join(' ');
 const ruleKey=r=>[r.kind,r.text||'',r.server||'',r.tool||''].join('\n'),ruleText=r=>r.kind==='command'?r.text:(r.tool||'every tool')+' of '+r.server;
 /* A command line as words: spaces part them, quotes keep them together. null when a quote is left open. */
 function split(text){
   const out=[];let w='',open='',has=false;
   for(let i=0;i<text.length;i++){
     const c=text[i];
     if(open){if(c===open)open='';else if(c==='\\'&&open==='"'&&'"\\'.includes(text[i+1]||' '))w+=text[++i];else w+=c}
     else if(c==='"'||c==="'"){open=c;has=true}
     else if(c==='\\'&&/["'\\ ]/.test(text[i+1]||''))w+=text[++i];
     else if(/\s/.test(c)){if(w||has)out.push(w);w='';has=false}
     else w+=c;
   }
   if(open)return null;if(w||has)out.push(w);return out;
 }
 function code(text,label){const c=el('code',text);c.dataset.copy='';c.dataset.copyLabel=label||'command';return c}
 function field(label,node,hint){
   const box=el('div',undefined,'tool-field'),l=el('label',label);node.id=l.htmlFor='tool-field-'+(++ids);box.append(l,node);
   if(hint){const p=small(hint);p.id=node.id+'-hint';node.setAttribute('aria-describedby',p.id);box.append(p)}
   return box;
 }
 function input(value,holder){const i=el('input');i.type='text';i.value=value||'';i.placeholder=holder||'';i.spellcheck=false;i.autocomplete='off';return i}
 function ticks(title,rows,on){
   const set=el('fieldset',undefined,'tool-ticks');set.append(el('legend',title));
   const boxes=rows.map(([v,t])=>{const l=el('label',undefined,'inline'),i=el('input');i.type='checkbox';i.checked=on.includes(v);l.append(i,' '+t);set.append(l);return [v,i]});
   return {box:set,get:()=>boxes.filter(([,i])=>i.checked).map(([v])=>v)};
 }

 // ---- where each computer stands ----
 const STATE={in_force:'Has this list',waits:p=>`Has version ${p.version||'?'}. The newer one waits for your yes there`,never:'Has not taken this list yet. It waits for your yes there',empty:'Nothing in the list is for it',old:()=>`Needs a newer AI Hub client (${state.needs}): aihub.py update`};
 function where(){
   const out=[el('h4','On your computers')],pcs=state.computers;
   if(!pcs.length)return [...out,small('No computer of the hub\'s own account is connected yet. Add one under Connect devices.')];
   const ul=el('ul',undefined,'tool-pcs');
   for(const p of pcs){
     const li=el('li'),s=STATE[p.state];li.dataset.state={in_force:'ok',waits:'busy',never:'busy'}[p.state]||'';
     li.append(el('strong',p.name),el('span',typeof s==='function'?s(p):s));
     if(p.tighten)li.append(el('span','Removals and stricter rules come by themselves there','muted'));
     for(const c of p.changed){
       const d=el('div',undefined,'tool-alert');
       d.append(el('strong',`The tools of ${c.server} changed since you allowed them.`),...[['added','New'],['gone','Gone'],['reworded','Worded anew']].filter(([k])=>c[k]?.length).map(([k,t])=>el('p',`${t}: ${c[k].join(', ')}`)),small('Agents use them as they are now. If that is right, type there:'),code('aihub.py tools check --ok'));li.append(d);
     }
     const hard=p.left.filter(x=>x.startsWith('NOT KEPT: ')),soft=p.left.filter(x=>!x.startsWith('NOT KEPT: '));
     if(hard.length){const d=el('div',undefined,'tool-alert');d.append(el('strong','A "never" that does not hold there'),...hard.map(x=>el('p',x.slice(10))));li.append(d)}
     if(soft.length){const d=el('details');d.append(el('summary','Left as it was there: '+soft.length),...soft.map(x=>el('p',x,'small-note')));li.append(d)}
     ul.append(li);
   }
   out.push(ul);const wait=pcs.filter(p=>p.state==='waits'||p.state==='never');
   if(wait.length){const p=el('p',undefined,'tool-command');p.append(`Type this on ${names(wait.map(x=>x.name))}. It shows what would change and asks before it writes: `,code('aihub.py tools apply'));out.push(p)}
   return out;
 }

 // ---- the list ----
 const newer=()=>{draw();panel().querySelector('.tool-save button')?.focus()};
 function change(f){draft=draft||{servers:[...state.servers],rules:[...state.rules]};f(draft);if(plain(draft)===plain(state))draft=null;form=null;newer()}
 function serverRow(s){
   const li=el('li'),pcs=s.computers?.length?names(s.computers.map(id=>state.computers.find(p=>p.computer===id)?.name||id)):'every computer',row=el('div',undefined,'row-actions'),keys=s.token?[s.token]:s.keys||[];
   li.append(el('strong',s.name),el('code',line(s)),el('span',`${s.agents.length===4?'Every agent':names(s.agents.map(a=>AGENTS[a]))} on ${pcs}${keys.length?'. Needs '+names(keys)+', which each computer has for itself':''}`,'muted small-note'));
   if(may('tool_list_set')){const e=button('Edit','',()=>{form={kind:'server',was:s};draw();first()}),x=button('Take out','',()=>change(d=>{d.servers=d.servers.filter(y=>y!==s)}));e.setAttribute('aria-label','Edit '+s.name);x.setAttribute('aria-label','Take out '+s.name);row.append(e,x);li.append(row)}
   return li;
 }
 function list(){
   const now=draft||state,out=[el('h4','The list')],can=may('tool_list_set');
   if(!now.servers.length&&!now.rules.length)out.push(small('Empty. Add a tool server that your agents should have on every computer, or a rule such as "git push: never". You can also take one over from a computer below.'));
   if(now.servers.length){const ul=el('ul',undefined,'tool-rows');ul.setAttribute('aria-label','Tool servers');for(const s of now.servers)ul.append(serverRow(s));out.push(el('h5','Tool servers'),ul)}
   if(now.rules.length){
     out.push(el('h5','Commands and tools'));
     for(const [k,t] of Object.entries(DO)){
       const rows=now.rules.filter(r=>r.do===k);if(!rows.length)continue;
       const ul=el('ul',undefined,'tool-rules');ul.setAttribute('aria-label',t);out.push(el('p',t,'tool-do'),ul);
       for(const r of rows){const li=el('li');li.append(el('code',ruleText(r)));if(can){const x=button('Take out','ghost',()=>change(d=>{d.rules=d.rules.filter(y=>y!==r)}));x.setAttribute('aria-label',`Take out ${t.toLowerCase()}: ${ruleText(r)}`);li.append(x)}ul.append(li)}
     }
   }
   for(const w of draft?[]:state.warn){const p=el('p',w+'.','tool-alert');out.push(p)}
   if(can){
     const add=el('div',undefined,'row-actions');add.append(button('Add a tool server','',()=>{form={kind:'server'};draw();first()}),button('Add a rule','',()=>{form={kind:'rule'};draw();first()}));
     if(form)out.push(form.kind==='server'?serverForm(form.was,form.from):ruleForm());else out.push(add);
     if(draft){
       const box=el('div',undefined,'tool-save'),save=button('Save the list','primary',null);box.setAttribute('role','group');box.setAttribute('aria-label','Changes that are not saved');
       save.onclick=busyHandler(save,async()=>{const place=++turn;await api('tool_list_set',{servers:draft.servers,rules:draft.rules,expect:state.version});draft=null;if(place===turn){await load(true);notice(state.computers.some(p=>p.state==='waits'||p.state==='never')?'Saved. Each computer waits for your yes there.':'Saved.')}});
       box.append(el('span','Not saved yet.'),save,button('Forget these changes','',()=>{draft=null;form=null;draw()}));out.push(box);
     }
   }
   if(state.versions.length>1){
     const d=el('details'),ul=el('ul',undefined,'tool-rules');d.append(el('summary','Earlier versions'),ul);
     for(const v of state.versions){
       const li=el('li');li.append(el('span',`Version ${v.version}, ${fmtDateTime(v.made)}${v.by?', '+v.by:''}: ${countNoun(v.servers,'server')}, ${countNoun(v.rules,'rule')}${v.note?' ('+v.note+')':''}`));
       if(can&&v.version!==state.version&&!draft){const b=button('Use this one again','ghost',null);b.setAttribute('aria-label',`Use version ${v.version} again`);b.onclick=busyHandler(b,async()=>{await api('tool_list_back',{version:v.version});await load(true);notice(`The list is as in version ${v.version} again. Each computer waits for your yes there.`)});li.append(b)}
       ul.append(li);
     }
     out.push(d);
   }
   return out;
 }
 function first(){panel().querySelector('.tool-form input,.tool-form select')?.focus()}
 function shell(title,parts,done){
   const f=el('form',undefined,'tool-form'),said=el('p','','tool-said'),row=el('div',undefined,'row-actions'),ok=el('button',done,'sm primary');said.setAttribute('role','alert');ok.type='submit';f.noValidate=true;
   row.append(ok,button('Cancel','',()=>{form=null;draw()}));f.append(el('h5',title),...parts,said,row);f.say=t=>{said.textContent=t};return f;
 }
 function serverForm(was,from){
   const s=was||from||{agents:Object.keys(AGENTS),computers:[]},kind=el('select'),name=input(s.name,'github'),cmd=input(s.url?'':s.command?line(s):'','npx -y @modelcontextprotocol/server-github'),url=input(s.url,'https://mcp.example.com/mcp'),keys=input((s.keys||[]).join(', '),'GITHUB_TOKEN'),token=input(s.token,'EXAMPLE_TOKEN');
   for(const [v,t] of [['command','A program on the computer'],['url','An https address']]){const o=el('option',t);o.value=v;kind.append(o)}kind.value=s.url?'url':'command';
   const agents=ticks('For which agents',Object.entries(AGENTS),s.agents||Object.keys(AGENTS)),pcs=[...new Map(state.computers.map(p=>[p.computer,p.name])).entries()],all=el('input'),allLabel=el('label',undefined,'inline'),some=ticks('Which computers',pcs,s.computers||[]);
   all.type='checkbox';all.checked=!s.computers?.length;allLabel.append(all,' Every computer');some.box.insertBefore(allLabel,some.box.children[1]||null);
   const a=field('Command',cmd,'What starts it, as you would type it. ~/ is your own folder on each computer.'),b=field('Names of its keys',keys,'Names only, like GITHUB_TOKEN. Each computer asks for the value and keeps it.'),c=field('Address',url,'No key in it.'),d=field('Name of its key',token,'If it wants one. The agent sends it from the variable of that name.');
   const show=()=>{const u=kind.value==='url';a.hidden=b.hidden=u;c.hidden=d.hidden=!u;[...some.box.children].forEach(x=>{if(x!==allLabel&&x.tagName!=='LEGEND'&&x.tag!=='legend')x.hidden=all.checked})};kind.onchange=all.onchange=show;show();
   const more=from?.leftOut?small(`Some of what ${from.leftOut} has was left out because it looked like a secret. Replace "${LEFT}", or take it out and name the key.`):from?.keyed?small(`It is given ${countNoun(from.keyed,'key')} there. Name ${from.keyed===1?'it':'them'}, so that every computer asks for the value.`):null;
   const f=shell(was?'Change '+was.name:'Add a tool server',[field('Name',name,'Letters, digits, - and _.'),field('How it starts',kind),...(more?[more]:[]),a,b,c,d,agents.box,...(pcs.length?[some.box]:[])],was?'Change it':'Put it in the list');
   f.onsubmit=e=>{
     e.preventDefault();const words=split(cmd.value.trim()),u=kind.value==='url',n=name.value.trim(),base={name:n,agents:agents.get(),computers:all.checked?[]:some.get()};
     if(!/^[A-Za-z0-9][A-Za-z0-9_-]{0,39}$/.test(n)){f.say('Give it a name of letters, digits, - and _.');name.focus();return}
     if((draft||state).servers.some(x=>x!==was&&x.name.toLowerCase()===n.toLowerCase())){f.say(n+' is in the list already.');name.focus();return}
     if(u?!url.value.trim():!words?.length){f.say(u?'Which address?':words?'What starts it?':'A quote is open in the command.');(u?url:cmd).focus();return}
     if((u?url:cmd).value.includes(LEFT)){f.say(`Replace "${LEFT}" first: a word was left out there because it looked like a secret.`);(u?url:cmd).focus();return}
     if(!base.agents.length){f.say('Choose at least one agent.');return}
     if(!all.checked&&!base.computers.length){f.say('Choose at least one computer.');return}
     const next=u?{...base,url:url.value.trim(),token:token.value.trim()}:{...base,command:words[0],args:words.slice(1),keys:keys.value.split(/[\s,]+/).filter(Boolean)};
     change(x=>{x.servers=[...x.servers.filter(y=>y!==was),next].sort((p,q)=>p.name<q.name?-1:1)});
   };
   return f;
 }
 function ruleForm(){
   const kind=el('select'),text=input('','git push'),server=input('','github'),tool=input('','delete_repository'),what=el('select');
   for(const [v,t] of [['command','A command'],['tool','A tool of a server']]){const o=el('option',t);o.value=v;kind.append(o)}for(const [v,t] of Object.entries(DO)){const o=el('option',t);o.value=v;what.append(o)}kind.value='command';what.value='never';
   const a=field('It begins with',text,'Plain words, no * needed: "git push" also holds for "git push origin main".'),b=field('Server',server),c=field('Tool',tool,'Leave it empty for every tool of that server.');
   const show=()=>{a.hidden=kind.value!=='command';b.hidden=c.hidden=!a.hidden};kind.onchange=show;show();
   const f=shell('Add a rule',[field('What',kind),a,b,c,field('Agents may use it',what)],'Put it in the list');
   f.onsubmit=e=>{
     e.preventDefault();const r=kind.value==='command'?{kind:'command',text:text.value.trim().split(/\s+/).join(' '),do:what.value}:{kind:'tool',server:server.value.trim(),tool:tool.value.trim(),do:what.value};
     if(r.kind==='command'&&!/^[A-Za-z0-9_./~@+][A-Za-z0-9 _./:=@+,~-]{0,119}$/.test(r.text)){f.say(r.text?'Plain words only: no *, no quotes.':'Which command?');text.focus();return}
     if(r.kind==='tool'&&!r.server){f.say('Which server?');server.focus();return}
     change(x=>{x.rules=[...x.rules.filter(y=>ruleKey(y)!==ruleKey(r)),r]});
   };
   return f;
 }

 // ---- what the computers have now ----
 function found(){
   const out=[el('h4','What your agents have now')],told=state.computers.filter(p=>p.report),seen=new Set(told.map(p=>p.computer)),quiet=state.computers.filter(p=>!p.report&&p.state!=='old'&&!seen.has(p.computer)&&seen.add(p.computer));   // a computer with two keys once (hub 1.280.1)
   if(told.length){
     const rows=new Map();   // name -> how it starts -> where
     for(const p of told)for(const [a,x] of Object.entries(p.agents))for(const s of x.servers){
       const ways=rows.get(s.name)||new Map(),k=line(s),w=ways.get(k)||{s,keys:0,at:new Map()};w.keys=Math.max(w.keys,s.keys);w.at.set(p.device,[...(w.at.get(p.device)||[]),AGENTS[a]+(s.on?'':' (switched off)')]);ways.set(k,w);rows.set(s.name,ways);
     }
     if(!rows.size)out.push(small('No tool server on '+names(told.map(p=>p.name))+' beside the hub\'s own.'));
     else{
       const wrap=el('div',undefined,'tool-table'),t=el('table',undefined,'data'),head=el('tr'),cap=el('caption','Tool servers by computer','sr-only');wrap.tabIndex=0;wrap.setAttribute('role','region');wrap.setAttribute('aria-label','Tool servers by computer');
       for(const h of ['Server',...told.map(p=>p.name)]){const th=el('th',h);th.scope='col';head.append(th)}t.append(cap,head);
       for(const [name,ways] of [...rows].sort((a,b)=>a[0]<b[0]?-1:1)){
         const tr=el('tr'),th=el('th',undefined,'tool-server'),has=told.filter(p=>[...ways.values()].some(w=>w.at.has(p.device)));th.scope='row';th.append(el('strong',name));tr.append(th);
         if(told.length>1&&has.length===1)th.append(el('span','Only on '+has[0].name,'muted small-note'));if(ways.size>1)th.append(el('span','Not the same everywhere','muted small-note'));
         for(const w of ways.values()){
           th.append(el('code',line(w.s)));
           if(may('tool_list_set')&&!(draft||state).servers.some(s=>s.name===name)){
             const from=told.find(p=>w.at.has(p.device)).name,b=button('Use this one everywhere','',()=>{const s=w.s,cut=line(s).includes(LEFT);form={kind:'server',from:{name:/^[A-Za-z0-9][\w-]{0,39}$/.test(name)?name:'',...(s.url?{url:s.url}:{command:s.command,args:s.args}),computers:[],leftOut:cut?from:'',keyed:w.keys}};draw();first()});
             b.setAttribute('aria-label',`Use ${name} as on ${from} everywhere`);th.append(b);
           }
         }
         for(const p of told){const td=el('td'),here=[...ways.values()].flatMap(w=>w.at.get(p.device)||[]);td.append(here.length?el('span',here.join(', ')):el('span','Not there','muted'));tr.append(td)}
         t.append(tr);
       }
       wrap.append(t);out.push(wrap);
     }
     for(const p of told)for(const [a,x] of Object.entries(p.agents)){
       if(x.why)out.push(small(`${AGENTS[a]} on ${p.name}: ${x.why}.`));
       if(!x.rules.length)continue;
       const d=el('details'),ul=el('ul',undefined,'tool-rules');d.append(el('summary',`Rules of ${AGENTS[a]} on ${p.name}: ${x.rules.length+x.more}`),ul);
       for(const [k,t] of x.rules){const li=el('li');li.append(el('span',DO[k]+': '),el('code',t));ul.append(li)}
       if(x.more)ul.append(el('li',`and ${x.more} more`));out.push(d);
     }
   }
   if(quiet.length){const p=el('p',undefined,'tool-command');p.append(`To compare ${names(quiet.map(x=>x.computer_name||x.name))}, type there: `,code('aihub.py tools report on'),' It sends the names of tool servers and rules, never the value of a key.');out.push(p)}
   return out;
 }

 // ---- the panel ----
 const panel=()=>$('settings-tools');
 function draw(){
   const box=$('tool-list-body');if(!box||!state)return;
   const open=[...box.querySelectorAll('details')].filter(d=>d.open).map(d=>d.querySelector('summary').textContent);
   box.replaceChildren(...list(),...where(),...found());
   for(const d of box.querySelectorAll('details'))if(open.includes(d.querySelector('summary').textContent))d.open=true;
 }
 function build(){
   if(panel()||!$('settings-pane-infrastructure'))return;
   const p=settingsPanel('infrastructure','settings-tools','Tools and permissions','One list of the tool servers (MCP) your agents may use, and of the commands and tools they may use without asking, after asking, or never. The hub changes nothing on a computer: each one shows what would change in Claude Code, Codex, Gemini CLI and OpenCode, and waits for your yes there. Docker workers keep their own setup.');
   const b=el('div');b.id='tool-list-body';p.append(b);p.hidden=!may('tool_list');
 }
 async function load(always){
   build();const p=panel();if(!p)return;p.hidden=!may('tool_list');if(p.hidden)return;
   const place=++turn;let got;
   try{got=await api('tool_list')}catch(e){if(place===turn&&!state)$('tool-list-body').replaceChildren(small('Could not read the list: '+e.message));return}
   if(place!==turn)return;
   if(!always&&(draft||form)&&state){if(got.version===state.version)state=got;return}   // somebody is at it: nothing moves under their hands
   state=got;draw();
 }
 window.toolList={build,load,split};
})();
