// node portal_tests/bring_in_test.js (hub_tests/bring_in_cases.py runs it)
// Hub 1.250.0, static/js/bring-in.js: the pop-up that brings rules and chats in, on a stand-in page with a made-up hub. What is ticked and why the rest is
// not, one press on a slow line, an answer that comes too late, editing, joining, going on after a reload, Undo, the keyboard through many cards, what
// leaves the browser, and a person's own page.
const assert=require('node:assert/strict');
const {page}=require('./smalls_env.js');
const same=(a,b,m)=>assert.equal(JSON.stringify(a),JSON.stringify(b),m),settle=()=>new Promise(r=>setTimeout(r,0)),ch=n=>String.fromCodePoint(n);
const wait=async n=>{for(let i=0;i<(n||30);i++)await settle()};
const PLACES=[{id:'p1',name:'Shop site'},{id:'p2',name:'Weather'}];
function make({me=false,store,info,who='u1',held}={}){
  const calls=[],answers={},let_go=[];
  const p=page({globals:{Blob,TextDecoder,DecompressionStream,Error,RegExp,String,Object,Array,Uint8Array,DataView,Number,isFinite,Symbol,encodeURIComponent,matchMedia:()=>({matches:false}),
    portalWho:async()=>({hub_account:true}),currentView:'memories',...(me?{me:{user:who}}:{}),
    api:(op,args)=>{const plain=op.replace(/^me_/,'');calls.push([op,JSON.parse(JSON.stringify(args||{}))]);
      const f=answers[plain]||{bring_in_files:()=>({files:[],more:0,places:PLACES,hub_wide:'yes',team:false,...info}),bring_in_check:a=>({items:a.items.map(()=>({plan:'add'}))}),
        bring_in_save:a=>({items:a.items.map(i=>({name:i.name,outcome:'added'})),counts:{added:a.items.length},undo:'bring_in-1'})}[plain];
      if(!f)return Promise.reject(Error('Unknown operation'));
      const value=()=>JSON.parse(JSON.stringify(f(args)));
      if(held&&held.has(plain))return new Promise((y,n)=>let_go.push({op:plain,go:()=>y(value()),fail:t=>n(Error(t))}));
      return new Promise(y=>y(value()))}}});
  if(store)for(const [k,v] of store._m)p.local.setItem(k,v);
  if(me){const h=p.make('div');h.id='me-bring-in';p.main.append(h)}
  p.load('js/bring-in-read.js');p.load('js/bring-in.js');
  const dialog=()=>p.document.getElementById('bring-in-dialog'),all=()=>p.walk(dialog()),
    btn=words=>all().find(n=>n.tag==='button'&&(words instanceof RegExp?words.test(n.textContent):n.textContent===words)),
    press=async words=>{const b=btn(words);assert(b,'no button '+words+' among '+all().filter(n=>n.tag==='button').map(n=>n.textContent).join(' | '));b.click();await wait()},
    text=()=>all().map(n=>n.children.length?'':n.textContent).filter(Boolean).join(' | '),cards=()=>all().filter(n=>n.classList.contains('bring-in-card')),
    cardOf=name=>{const c=cards().find(c=>p.walk(c).some(n=>n.tag==='strong'&&n.textContent===name));assert(c,'no card '+name+' among '+cards().map(c=>p.walk(c).find(n=>n.tag==='strong').textContent));return c},
    tick=name=>p.walk(cardOf(name)).find(n=>n.tag==='input'&&n.type==='checkbox'),inCard=(name,words)=>p.walk(cardOf(name)).find(n=>n.tag==='button'&&n.textContent===words),
    choose=async(files,at=0)=>{const inputs=all().filter(n=>n.tag==='input'&&n.type==='file');inputs[at].files=files;inputs[at].onchange();await wait(60)},
    placeAll=async v=>{const s=p.document.getElementById('bring-in-all');s.value=v;s.onchange();await wait()};
  for(const t of ['select'])0;
  const make0=p.document.createElement;p.document.createElement=t=>{const n=make0(t);if(t==='select')Object.defineProperty(n,'options',{get(){return n.children}});n.replaceWith=x=>{const up=n.parentNode;up.insertBefore(x,n);n.remove()};n.focus=()=>{p.document.activeElement=n};return n};
  return {p,calls,answers,let_go,dialog,all,btn,press,text,cards,cardOf,tick,inCard,choose,placeAll,open:async()=>{p.env.bringInShow(null);await wait()},ops:()=>calls.map(c=>c[0]),last:op=>calls.filter(c=>c[0]===op).pop()[1]};
}
const file=(name,text)=>Object.assign(new Blob([text]),{name});
const RULES='## Style\n- Use 4 spaces in Python files\n- Never commit to the main branch\n- Write short commit messages\n- Prefer composition to inheritance\n- Keep every function under 40 lines\n- Name booleans with is or has\n\n## Commands\n```\nnpm install\nnpm test\nnpm run dev\nnpm run lint\nnpm run build\n```\n';
(async()=>{
  /* ---- 1. a file: what is ticked, why the rest is not ---- */
  let t=make();await t.open();assert(t.dialog().open);assert(t.text().includes('Nothing is saved until you say so'));assert(t.text().includes('None of your projects has a rule file yet.'));assert(!t.btn(/^Save/));
  t.answers.bring_in_check=a=>({items:a.items.map(i=>/composition/.test(i.body)?{plan:'add',alike:{name:'Inherit less',hub_wide:true,project_id:'',body:'Prefer composition over inheritance',near:.7,how:'words'}}
    :/booleans/.test(i.body)?{plan:'replace',base:'b1',there:'Old words'}:/short commit/.test(i.body)?{plan:'same'}:/under 40/.test(i.body)?{plan:'add',caution:[{why:'a phrase that tries to take over whoever reads it',line:1}]}:{plan:'add'})});
  await t.choose([file('CLAUDE.md',RULES+'\n## Keys\napi_key: hunter22hunter22\n\n## See\n@docs/more.md and that is all')]);
  assert.equal(t.cards().length,9);assert(t.text().includes('Choose a place'));same(t.ops(),['bring_in_files'],'nothing is asked before it has a place');assert.equal(t.btn('Save 0 of 9').disabled,true);
  assert(t.text().includes('names other files, which were not followed: docs/more.md'));
  await t.placeAll('p1');same(t.ops(),['bring_in_files','bring_in_check']);
  const asked=t.last('bring_in_check').items;assert.equal(asked.length,9);assert(asked.every(i=>i.project_id==='p1'&&i.hub_wide===false));assert(!JSON.stringify(asked).includes('hunter22'),'what looks like a password stays in the browser');
  const on=name=>!!t.tick(name).checked;
  assert(on('Use 4 spaces in Python files')&&on('Never commit to the main branch'));for(const n of ['Prefer composition to inheritance','Write short commit messages','Name booleans with is or has','Keep every function under 40 lines','Commands','Keys'])assert(!on(n),n+' is not ticked for you');
  const said=n=>t.p.walk(t.cardOf(n)).map(x=>x.children.length?'':x.textContent).join(' ');
  assert(said('Prefer composition to inheritance').includes('Nearly the same as "Inherit less" (hub-wide).')&&said('Prefer composition to inheritance').includes('Prefer composition over inheritance'),'both texts are shown');
  assert(said('Write short commit messages').includes('You have this already.')&&t.tick('Write short commit messages').disabled);assert(said('Keep every function under 40 lines').includes('Looks like planted instructions: a phrase that tries to take over whoever reads it (line 1)'));
  assert(said('Commands').includes('better kept in the file'));assert(said('Keys').includes('Looks like a password or a key'));assert(said('Name booleans with is or has').includes('Old words'));
  assert(t.btn('Save 3 of 9'));
  /* ---- 2. ticked by hand, and saved ---- */
  const b=t.tick('Name booleans with is or has');b.checked=true;b.onchange();await t.press('Save 4 of 9');
  let sent=t.last('bring_in_save');same(sent.items.map(i=>i.name),['Use 4 spaces in Python files','Never commit to the main branch','Name booleans with is or has','See']);same(sent.replace,[{project_id:'p1',name:'Name booleans with is or has',hub_wide:false,base:'b1'}]);
  assert(t.text().includes('4 saved.')&&t.text().includes('The file CLAUDE.md stays as it is')&&t.btn('Undo')&&t.btn('Go on with the other 5'));
  /* ---- 3. Undo brings them back to the list, one that was changed since stays ---- */
  t.answers.undo_restore=()=>({names:['a'],count:3,left:[{name:'Never commit to the main branch',why:'it was changed since'}]});await t.press('Undo');
  assert(t.text().includes('Taken back: 3 memories. "Never commit to the main branch" stays: it was changed since.'));assert.equal(t.cards().length,8);
  /* ---- 4. a slow line: one save, however often it is pressed ---- */
  const held=new Set(['bring_in_save']);t=make({held});await t.open();await t.choose([file('a.md','## One\nKeep it short\n## Two\nKeep it true')]);await t.placeAll('*');
  const go=t.btn('Save 2 of 2');go.click();go.click();await wait();t.btn(/^Save/).click();await wait();assert.equal(t.calls.filter(c=>c[0]==='bring_in_save').length,1);
  t.let_go[0].fail('The hub did not answer');await wait();assert(t.text().includes('The hub did not answer'));assert(t.btn('Save 2 of 2'),'nothing is lost');
  held.clear();t.answers.bring_in_save=a=>({items:a.items.map(i=>({name:i.name,outcome:'same'})),counts:{same:2}});await t.press('Save 2 of 2');assert(t.text().includes('2 saved.'),'the first press had arrived after all: said as saved, not twice');assert(!t.btn('Undo'));
  /* ---- 5. an answer about a text that changed meanwhile is dropped; an edited card keeps its words while others are drawn ---- */
  const slow=new Set(['bring_in_check']);t=make({held:slow});await t.open();await t.choose([file('a.md','## One\nOld words here\n## Two\nOther words')]);await t.placeAll('p1');assert(t.text().includes('Comparing with what you have'));
  t.inCard('One','Edit').click();let form=t.p.walk(t.cardOf('One')).find(n=>n.tag==='form');const field=(tag,cls)=>t.p.walk(form).find(n=>n.tag===tag&&(!cls||n.className===cls));
  field('textarea').value='New words here';t.let_go[0].go();await wait();assert.equal(field('textarea').value,'New words here','the answer did not draw over what is being typed');assert.equal(t.p.walk(t.cardOf('One')).includes(form),true);
  t.answers.bring_in_check=a=>({items:a.items.map(()=>({plan:'add',caution:[{why:'x',line:1}]}))});form.onsubmit({preventDefault(){}});await wait();assert.equal(t.let_go.length,2);same(t.last('bring_in_check').items.map(i=>i.body),['New words here'],'only the changed one is asked about again');
  t.let_go[1].go();await wait();assert.equal(!!t.tick('One').checked,false,'your new text brought something in: it is not ticked any more');
  t=make();t.answers.bring_in_check=a=>({items:a.items.map(i=>i.name==='One'?{plan:'replace',base:'b',there:'x'}:{plan:'add',warnings:['a key']})});await t.open();await t.choose([file('a.md','## One\nOld words here\n## Two\nOther words')]);
  for(const n of ['One','Two']){const x=t.tick(n);x.checked=true;x.onchange()}await t.placeAll('p1');assert(t.btn('Save 0 of 2'),'ticked before anybody knew: the answer unticks it, so nothing is replaced unseen');
  t=make();t.answers.bring_in_check=a=>({items:a.items.map(i=>i.name==='One'?{plan:'add',caution:[{why:'it could not be looked through',line:0,unread:true}]}:i.name==='Two'?{plan:'add',not_compared:true}:{plan:'add'})});
  await t.open();await t.choose([file('a.md','## One\nOld words here\n## Two\nOther words\n## Three\nMore words')]);await t.placeAll('p1');assert.deepEqual(['One','Two','Three'].map(n=>!!t.tick(n).checked),[false,false,true],'what nobody looked at is not ticked by itself');
  assert(t.text().includes('The hub could not look through all of it for planted instructions.'));assert(!t.text().includes('Looks like planted'));assert(t.text().includes('Not compared with every memory you have'));
  t.answers.bring_in_save=a=>({items:a.items.map(i=>({name:i.name,outcome:'added'})),counts:{added:1},no_undo:true});await t.press('Save 1 of 3');assert(t.text().includes('The hub could not keep an Undo for them'));assert(!t.btn('Undo'));
  /* ---- 6. join, leave out, take out what nobody sees, change the other one instead ---- */
  t=make();await t.open();await t.choose([file('a.md',`## One\nFirst words\n## Two\nSecond${ch(0x200B)} words\n## Three\nThird words`)]);await t.placeAll('p1');
  assert(!t.tick('Two').checked);assert(t.text().includes('Second[U+200B] words'),'what nobody sees is written out');t.inCard('Two','Take out what nobody sees').click();await wait();assert(t.text().includes('Second words'));
  t.inCard('Two','Join with the one above').click();await wait();assert.equal(t.cards().length,2);assert.equal(t.last('bring_in_check').items[0].body,'First words\n\nSecond words');t.inCard('Three','Leave out').click();await wait();assert.equal(t.cards().length,1);
  assert(t.p.document.activeElement===t.tick('One'),'the keyboard goes on to the one before');const title=t.p.document.getElementById('bring-in-title');t.inCard('One','Leave out').click();await wait();assert.equal(t.cards().length,0);assert(t.p.document.activeElement===title,'1.258.1: none is left: the title');
  t=make();t.answers.bring_in_check=a=>({items:a.items.map(i=>({plan:i.name==='One'?'same':'add'}))});await t.open();await t.choose([file('a.md','## One\nFirst words\n## Two\nOther words')]);await t.placeAll('p1');t.inCard('Two','Leave out').click();await wait();
  assert(t.tick('One').disabled);assert(t.p.document.activeElement===t.inCard('One','Edit'),'1.258.1: a tick that rests takes no keyboard: its first button does');
  t=make();t.answers.bring_in_check=a=>({items:a.items.map(i=>i.name==='Deploy'?{plan:'replace',base:'z',there:'x'}:{plan:'add',alike:{name:'Deploy',hub_wide:false,project_id:'p2',body:'x',near:.6,how:'words'}})});
  await t.open();await t.choose([file('a.md','## How to deploy\nRun it')]);await t.placeAll('p1');t.inCard('How to deploy','Change "Deploy" instead').click();await wait();await t.press('Save 1 of 1');sent=t.last('bring_in_save');same([sent.items[0].name,sent.items[0].project_id,sent.replace[0].base],['Deploy','p2','z']);
  /* ---- 7. a project's own rule files ---- */
  t=make({info:{files:[{project:'p1',project_name:'Shop site',path:'CLAUDE.md',revision:4,bytes:9},{project:'p1',project_name:'Shop site',path:'.cursorrules',revision:4,bytes:9}]}});t.answers.read_file=a=>({text:a.path==='CLAUDE.md'?'## A\nUse tabs here':'Never guess'});
  await t.open();assert(t.text().includes('2 rule files in Shop site'));await t.press('Look at them');same(t.calls.filter(c=>c[0]==='read_file').map(c=>[c[1].path,c[1].revision,c[1].include_base64]),[['CLAUDE.md',4,false],['.cursorrules',4,false]]);
  assert(t.btn('Save 2 of 2'),'they go to their own project');await t.press('Leave these to the file');assert(t.btn('Save 0 of 2'));assert(t.text().includes('They stay in the file'));
  /* ---- 8. going on after a reload, under your own account, for 7 days ---- */
  t=make();await t.open();await t.choose([file('a.md','## One\nFirst words\n## Two\npassword: hunter2222')]);await t.placeAll('p1');await t.p.advance(1000);const box=t.p.local;assert(!JSON.stringify([...box._m]).includes('hunter2222'),'one that looks like a password is not written down');
  let u=make({store:box});await u.open();assert(u.text().includes('You were checking 1 piece from today.'));await u.press('Go on');assert.equal(u.cards().length,1);assert(u.tick('One').checked);
  u=make({store:box});u.p.env.portalWho=async()=>({hub_account:false,user:'someone-else'});await u.open();assert(!u.text().includes('You were checking'),'not the next person who signs in here');
  u=make({store:box});u.p.setNow(u.p.now()+8*86400000);await u.open();assert(!u.text().includes('You were checking'));
  u=make({store:box});await u.open();await u.press('Forget them');same([...u.p.local._m.keys()].filter(k=>k.startsWith('aihub.bring.in')),[]);
  /* ---- 9. chats: a list, none ticked, nothing sent; what was found is not ticked either ---- */
  const conv=(title,...m)=>({uuid:title,name:title,updated_at:'2026-01-02T00:00:00Z',chat_messages:m.map((text,i)=>({uuid:title+i,sender:i%2?'assistant':'human',text}))});
  t=make();await t.open();await t.choose([file('conversations.json',JSON.stringify([conv('Holiday','Where to go in May?'),conv('Work','Always answer in English. Thanks','ok','I prefer pnpm to npm')]))],1);
  assert(t.text().includes('Which conversations?')&&t.text().includes('you wrote 2 messages'));assert.equal(t.btn('Find what I said about how I work').disabled,true);assert(t.all().filter(n=>n.type==='checkbox').every(n=>!n.checked));same(t.ops(),['bring_in_files']);
  const search=t.all().find(n=>n.type==='search');search.value='wor';search.oninput();await wait();assert.equal(t.all().filter(n=>n.type==='checkbox').length,1);const c=t.all().find(n=>n.type==='checkbox');c.checked=true;c.onchange();
  await t.press('Find what I said about how I work (1)');same(t.cards().length,2);await t.placeAll('p1');assert(t.btn('Save 0 of 2'),'what was found in a chat is never ticked for you');same(t.last('bring_in_check').items.map(i=>i.body),['Always answer in English.','I prefer pnpm to npm']);
  assert(!JSON.stringify(t.calls).includes('Where to go'),'the rest of the chats stays in the browser');
  t=make();await t.open();await t.choose([file('x.json','[{"a":1}]')],1);assert(t.text().includes('x.json: This file is not a chat export the hub knows.'));await t.choose([file('x.bin','ab\0cd')]);assert(t.text().includes('x.bin is not a text file'));
  /* ---- 10. a hundred cards by keyboard ---- */
  t=make();await t.open();await t.choose([file('a.md',Array.from({length:100},(_,i)=>`## Rule ${i}\nWords of rule ${i}`).join('\n'))]);await t.placeAll('p1');assert.equal(t.cards().length,40);assert(t.btn('Save 100 of 100'));
  let at=t.tick('Rule 0');for(let i=0;i<39;i++){at.onkeydown({key:'ArrowDown',preventDefault(){}});at=t.p.document.activeElement}assert.equal(at,t.tick('Rule 39'));await t.press('Show 40 more');assert.equal(t.cards().length,80);assert.equal(t.p.document.activeElement,t.tick('Rule 40'),'and on from there');
  /* ---- 11. a person's own page, and a hub that waits for a yes ---- */
  t=make({me:true,info:{hub_wide:'waits',team:true}});const open=t.p.walk(t.p.document.getElementById('me-bring-in')).find(n=>n.tag==='button');open.click();await wait();await t.choose([file('a.md','## One\nFirst words\n## Two\nMore words\n## Three\nThe last')]);
  assert(t.all().some(n=>n.tag==='option'&&n.textContent==='Hub-wide: every agent of everyone here reads it (waits for a yes)'));assert.equal(t.p.document.getElementById('bring-in-all').value,'','hub-wide is never chosen for you');await t.placeAll('*');
  t.answers.bring_in_save=()=>({items:[{name:'One',outcome:'waiting'},{name:'Two',outcome:'refused',why:'This project is protected'},{name:'Three',outcome:'added'}],counts:{},undo:'bring_in-2'});await t.press('Save 3 of 3');
  assert(t.text().includes('1 saved.')&&t.text().includes('1 waits for a yes')&&t.text().includes('Two: This project is protected'));assert(t.btn('Go on with the other 1'));assert(t.ops().every(o=>o.startsWith('me_')));
  t.answers.undo_restore=()=>({names:['Three'],count:1,left:[]});await t.press('Undo');assert(t.ops().includes('me_undo_restore'));
  t=make();t.answers.bring_in_files=()=>{throw Error('Unknown operation')};await t.open();assert(t.text().includes('This hub does not have Bring in yet.'));
  console.log('bring-in: ticks and reasons, one save on a slow line, late answers, editing, joining, Undo, going on later, chats, keyboard and both pages');
})().catch(e=>{console.error(e);process.exit(1)});
