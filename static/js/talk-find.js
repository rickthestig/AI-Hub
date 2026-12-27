/* Find a conversation (hub 1.280.0; hubweb/find_ops.py, hubweb/find_line.py, docs/find-a-conversation.md): a few words, and which old conversation with an agent, on which of your
   computers, had them. Each computer looks through its own; what comes back is a few cleaned lines, kept by the hub in memory until this page has them. Opened from Talk, from
   Computers, from Jump to and by the last row of an Everything search, always by a press: typing alone asks no computer anything. A conversation that Talk knows opens there; for any other
   the page gives the command that goes on with it on its computer. An answer to an older search is dropped. All texts from a computer are shown as text. */
'use strict';
(()=>{
 const AGENTS={claude:'Claude Code',codex:'Codex',opencode:'OpenCode'},SOON=1000;
 const may=()=>typeof portalMay!=='function'||portalMay('find_start');
 const ui={};let turn=0,asked='',timer=0;
 const note=(t,c)=>el('p',t,('small-note '+(c||'')).trim());
 function code(text){const c=el('code',text);c.dataset.copy='';c.dataset.copyLabel='command';return c}
 function forget(){clearTimeout(timer);turn++;if(asked){const id=asked;asked='';api('find_stop',{id}).catch(()=>{})}}
 function build(){
   if(ui.d)return;
   const d=ui.d=el('dialog',undefined,'wide talk-find');d.id='talk-find-dialog';d.setAttribute('aria-labelledby','talk-find-title');
   const head=el('div',undefined,'dialog-head'),h=el('h2','Find a conversation'),body=el('div',undefined,'dialog-body'),form=el('form',undefined,'talk-find-form'),label=el('label','Words that were in it'),acts=el('div',undefined,'actions'),close=el('button','Close');
   h.id='talk-find-title';head.append(h,el('p','With Claude Code, Codex or OpenCode, on any of your computers. All words have to be in one conversation. Your computers search their own; the hub keeps nothing of it.','muted'));
   const i=ui.words=el('input');i.type='search';i.id=label.htmlFor='talk-find-words';i.maxLength=200;i.placeholder='nginx redirect';i.autocomplete='off';
   const go=ui.go=el('button','Search','primary');go.type='submit';const row=el('div',undefined,'talk-find-row');row.append(i,go);form.append(label,row);form.onsubmit=e=>{e.preventDefault();search()};
   ui.said=el('p','','talk-find-said');ui.said.setAttribute('role','status');ui.found=el('div',undefined,'talk-find-found');ui.rest=el('div',undefined,'talk-find-rest');body.append(form,ui.said,ui.found,ui.rest);
   close.type='button';close.onclick=()=>shut(d);acts.append(close);d.append(head,body,acts);d.addEventListener('cancel',e=>{e.preventDefault();shut(d)});
   d.addEventListener('close',()=>{forget();ui.found.replaceChildren();ui.rest.replaceChildren();ui.said.textContent=''});document.body.append(d);
 }
 function open(words){build();if(!ui.d.open)openDialog(ui.d);ui.words.value=String(words||'').trim().slice(0,200);ui.words.focus();if(ui.words.value)search();else places()}

 // ---- the computers that cannot be searched, and why ----
 function rest(list){
   const out=[],of=s=>list.filter(p=>p.state===s),line=(ps,text,cmd)=>{if(!ps.length)return;const p=note(ps.map(x=>x.name).join(', ')+': '+text,'muted');if(cmd)p.append(' ',code(cmd));out.push(p)};
   if(!list.length)out.push(note('No computer of yours is connected yet. Add one under Connect devices.'));
   line(of('not_on'),'not switched on. Type there:','aihub.py find on');const its=s=>of(s).length>1?'their':'its';line(of('off'),`not on now, so ${its('off')} conversations cannot be searched.`);line(of('old'),`${its('old')} AI Hub client is too old. Press Update all computers, under Connect devices.`);
   ui.rest.replaceChildren(...out);
 }
 async function places(){
   const place=turn,got=await api('find_computers').catch(e=>({error:e.message}));if(place!==turn)return;
   if(got.error){ui.said.textContent=got.error;return}
   rest(got.computers);ui.said.textContent=got.computers.some(p=>p.state==='ready')||!got.computers.length?'':'None of your computers can be searched yet.';
 }

 // ---- one search ----
 function hit(h,name,words,pc){
   const li=el('li'),line=el('p',h.line,'talk-find-line'),meta=[AGENTS[h.agent],h.folder&&'in '+h.folder,h.messages&&countNoun(h.messages,'message')+' of yours'].filter(Boolean).join(', '),when=note(meta+(h.at?', '+date(h.at):''),'muted');
   if(typeof markWords==='function')markWords(line,words);
   li.append(el('strong',h.title||'No title'),when,line);if(h.hid)li.append(note('Something that looked like a secret was left out of this line.','muted'));
   if(h.talk){const b=el('button','Open in Talk','sm');b.type='button';b.setAttribute('aria-label','Open in Talk: '+(h.title||'conversation'));b.onclick=()=>{const id=h.talk;shut(ui.d);view('talk');window.talkOpen(id)};li.append(b)}
   else{
     if(pc&&window.talkSes){const b=el('button','Open in Talk','sm');b.type='button';b.setAttribute('aria-label','Open in Talk: '+(h.title||'conversation'));b.onclick=()=>{shut(ui.d);view('talk');window.talkOpen('cs_'+pc+'_'+h.mark)};li.append(b)}   // hub 1.337.0: it says there when that computer does not let it be read
     const p=note(`To go on with it, type on ${name}:`);p.append(' ',code('aihub.py find open '+h.mark));li.append(p)}
   return li;
 }
 function answer(p,words){
   const a=p.answer,box=el('section'),h=el('h3','On '+p.name),out=[h];
   if(p.state==='late')out.push(note(p.name+' did not answer. Is its receiver still running?'));
   else if(a.error)out.push(note(a.error+'.'));
   else{
     if(a.hits.length){const ul=el('ul',undefined,'talk-find-hits');for(const x of a.hits)ul.append(hit(x,p.name,words,p.computer));out.push(ul)}else out.push(note(a.all?'No conversation there has all of these words.':'Nothing found so far back.'));
     if(!a.all&&a.back)out.push(note(`It looked back to ${date(a.back)}, then its time was over. Rarer words are found faster.`,'muted'));
     if(a.left)out.push(note(countNoun(a.left,'more match','more matches')+' in work of the Board or in handed on work: look in Everything for those.','muted'));
   }
   box.append(...out);return box;
 }
 async function search(){
   const text=ui.words.value.trim();if(!text){ui.words.focus();return}
   forget();const place=turn,words=text.split(/\s+/),have=[];ui.found.replaceChildren();ui.said.textContent='Asking your computers';
   let got;try{got=await api('find_start',{words:text})}catch(e){if(place===turn)ui.said.textContent=e.message;return}
   if(place!==turn){if(got.id)api('find_stop',{id:got.id}).catch(()=>{});return}
   rest(got.computers);const ready=got.computers.filter(p=>p.state==='ready');
   if(!got.id){ui.said.textContent='None of your computers can be searched yet.';return}
   asked=got.id;ui.said.textContent='Searching on '+ready.map(p=>p.name).join(', ')+'. That takes up to ten seconds.';let hits=0,bad=0;
   const again=async()=>{
     let r;try{r=await api('find_look',{id:got.id,have:[...have]});bad=0}catch(e){if(place!==turn)return;if(++bad<4&&!/is over/.test(e.message)){timer=setTimeout(again,2*SOON);return}asked='';ui.said.textContent=e.message;return}
     if(place!==turn)return;
     for(const p of r.parts)if(p.state!=='waiting'&&!have.includes(p.computer)){have.push(p.computer);hits+=p.answer?.hits?.length||0;ui.found.append(answer(p,words))}
     if(r.over){asked='';api('find_stop',{id:got.id}).catch(()=>{});ui.said.textContent=hits?countNoun(hits,'conversation')+' found.':'Nothing found.';return}   // from here on only this page has it
     timer=setTimeout(again,SOON);
   };
   timer=setTimeout(again,SOON/2);
 }

 // ---- where it is opened ----
 function row(){
   if(!may()||!$('search')||$('search').value.trim().length<2)return [];
   const p=el('p',undefined,'small-note search-ask'),b=el('button','Look in conversations on your computers','sm');b.type='button';b.onclick=()=>open($('search').value);p.append(b);return [p];
 }
 function here(){
   const box=$('talk-find-here');if(!box)return;const b=el('button','Find a conversation','sm');b.type='button';b.onclick=()=>open('');box.replaceChildren(b,el('span','Search the conversations with agents on your computers.','muted small-note'));
   const show=()=>{box.hidden=!may()};show();if(typeof portalWho==='function')Promise.resolve(portalWho()).then(show,()=>{});
 }
 window.talkFind={open,may,row};here();
 (window.jumpToExtras=window.jumpToExtras||[]).push(()=>may()?[{label:'Find a conversation',hint:'Action',run:()=>open('')}]:[]);
})();
