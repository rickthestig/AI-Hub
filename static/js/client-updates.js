/* Update by themselves (hub 1.265.0; hubstore/client_rounds.py, hubweb/update_ops.py, docs/updates-by-themselves.md): one switch in Computers beside Update all computers, and on
   a person's own page for their own computers. On: which computer goes first, and how the client that this hub carries stands on each of them. The hub's words are shown as text. */
'use strict';
(()=>{
 const box=$('client-updates'),mine=!!$('me-client-updates');if(!box)return;
 const op=n=>(mine?'me_':'')+n,may=n=>mine||typeof portalMay!=='function'||portalMay(n);
 const tab=mine?null:$('connections-view'),shown=()=>!document.hidden&&(mine||!tab||!tab.hidden);
 let turn=0,drawn='';
 const MARK={done:'ok',back:'bad',asked:'busy',trial:'busy',next:'busy'};
 async function send(name,args,said){
   const place=++turn;
   try{const g=await api(op(name),args||{});if(place===turn)draw(g,true);if(said)notice(said)}
   catch(e){notice(e&&e.message||'That did not work',true);await load(true)}
 }
 function draw(g,again){
   const now=JSON.stringify({...g,now:0});if(now===drawn&&!again)return;
   if(!again&&box.contains(document.activeElement)&&document.activeElement!==document.body)return;   // somebody is choosing
   const had=box.contains(document.activeElement)?document.activeElement.id:'';drawn=now;
   const on=el('input'),lab=el('label',undefined,'inline'),hint=el('p','After a hub release with a newer client, one computer goes first. When it works there, the others follow, one at a time.','muted small-note'),out=[];
   const sign=g.unsigned?el('p',`${g.latest} is not signed yet. ${g.unsigned.computers.join(', ')} ${g.unsigned.computers.length===1?'takes':'take'} it only after your signature: ${g.unsigned.how}.`,'small-note'):null;   // hub 1.283.0
   on.type='checkbox';on.id='client-updates-on';on.checked=g.on;on.disabled=!may('client_updates_set');hint.id='client-updates-hint';on.setAttribute('aria-describedby',hint.id);
   on.onchange=()=>send('client_updates_set',{on:on.checked},on.checked?'Computers update by themselves from now on.':'Computers wait for you again.');
   lab.append(on,'Update by themselves');out.push(lab,hint);if(sign)out.push(sign);
   if(g.on){
     if(g.state==='stopped'){
       const p=el('div',undefined,'client-updates-stop');p.setAttribute('role','status');p.append(el('strong',g.words));if(g.note)p.append(el('p',g.note,'small-note'));
       const row=el('div',undefined,'update-row'),again=el('button','Try again','sm'),leave=el('button','Leave it','sm');again.type=leave.type='button';again.id='client-updates-again';leave.id='client-updates-leave';
       again.disabled=!may('client_updates_again');leave.disabled=!may('client_updates_leave');
       again.onclick=busyHandler(again,()=>send('client_updates_again'));leave.onclick=busyHandler(leave,()=>send('client_updates_leave',{},'Left as it is until the next client.'));
       row.append(again,leave);p.append(row);out.push(p);
     }else if(g.state==='left')out.push(el('p',`You left ${g.latest} as it is. The next client starts a new round.`,'small-note'));
     else if(g.note)out.push(el('p',g.note,'small-note'));
     if(g.computers.length){
       const cap=el('h3',g.state==='done'&&!g.computers.some(x=>x.state==='left')?`${g.latest}: nothing left to do`:g.latest),ul=el('ul',undefined,'client-updates-list');cap.id='client-updates-h';ul.setAttribute('aria-labelledby',cap.id);
       for(const x of g.computers){const li=el('li');li.dataset.state=MARK[x.state]||'';li.append(el('strong',x.name),el('span',x.words));ul.append(li)}
       out.push(cap,ul);
       if(g.choices.length>1){
         const row=el('div',undefined,'update-row'),l=el('label','Goes first'),s=el('select',undefined,'sm');s.id=l.htmlFor='client-updates-first';s.disabled=!may('client_updates_set');
         for(const [v,t] of [['','The hub picks one that is always on'],...g.choices.map(x=>[x.pc,x.name])]){const o=el('option',t);o.value=v;s.append(o)}
         s.value=g.choices.some(x=>x.pc===g.first)?g.first:'';s.onchange=()=>send('client_updates_set',{first:s.value});row.append(l,s);out.push(row);
       }
     }else out.push(el('p','No enrolled computer was seen in the last 30 days.','muted small-note'));
     if(g.elsewhere)out.push(el('p',`${g.elsewhere} computer${g.elsewhere===1?'':'s'} of other people: each of them has this switch on their own page.`,'muted small-note'));
   }
   box.hidden=false;box.replaceChildren(...out);if(had&&$(had))$(had).focus();
 }
 async function load(again){
   const place=++turn;let g;
   try{g=await api(op('client_updates'))}catch(e){return}   // an older hub, a role that may not see it, or signed out
   if(place!==turn)return;
   if(mine){$('me-client-updates').hidden=!g.computers.length&&!g.on}
   draw(g,again);
 }
 const look=()=>{if(shown())load()};
 look();window.addEventListener('hashchange',()=>setTimeout(look,50));document.addEventListener('visibilitychange',look);setInterval(look,30000);
 window.clientUpdates={load};
})();
