// node portal_tests/suggestions_test.js (hub_tests/session_lessons_cases.py runs it)
// Hub 1.253.0, static/js/suggestions.js: Worth keeping? and the list of suggestions, on a stand-in page with a made-up hub: who looks is asked once, a press on a
// slow line is one look, what is kept and with what it was seen on, a marked one asks twice, words you type stay while the list is read again, Undo,
// the keyboard, the settings, and a person's own page.
const assert=require('node:assert/strict');
const {page}=require('./smalls_env.js');
const same=(a,b,m)=>assert.equal(JSON.stringify(a),JSON.stringify(b),m);
const wait=async()=>{for(let i=0;i<40;i++)await new Promise(r=>setImmediate(r))};
const WAYS=[{computer:'pc-1',agent:'ollama',model:'small',local:true,label:'small on desk (stays on that computer)'},{computer:'pc-1',agent:'claude',model:'',local:false,label:'Claude Code on desk (uses your plan)'}];
const REF={client:'c1',agent:'claude',session:'s1'};
const O=(i,more)=>({id:'sg_'+i,name:'Name '+i,text:'Text '+i,why:'You corrected this twice',source:'session',agent:'claude',computer:'desk',project:'p1',project_name:'Shop',target:'memory',skill:'',replaces:'',old:'',wide:false,seen:1,state:'open',base:'',...more});
const SET={on:false,projects:[],who:'local',a_day:3,choices:{who:['local','plan'],a_day:[1,20]}};
function make({me=false}={}){
  const calls=[],answers={},asks=[],replies=[];
  const hub={suggestions:[],looks:[],decided:[],projects:[{id:'p1',name:'Shop'},{id:'p2',name:'Site'}],skills:['deploy'],settings:SET,others:0,...(me?{sessions:[{...REF,project:'p1',project_name:'Shop',task:'Fix it',computer:'desk'}]}:{})};
  const ask=async o=>{asks.push(o);return replies.shift()};
  const p=page({globals:{Error,RegExp,String,Object,Array,Number,Symbol,encodeURIComponent,askYesNo:ask,askChoice:ask,currentView:'board',NOW_ACTIONS:[],bringInSeen:t=>t.replace(new RegExp(String.fromCharCode(0x200B),'g'),'[U+200B]'),
    api:(op,args)=>{const plain=op.replace(/^me_/,'');calls.push([op,JSON.parse(JSON.stringify(args||{}))]);const f=answers[plain]||{suggestions:()=>hub,suggestion_ways:()=>({ways:WAYS,computer:'desk',why:''}),suggestion_look:()=>{hub.looks=[{...REF,id:'h1',state:'looking',made:0,why:''}];return {id:'h1',state:'looking'}},
      suggestion_stop:()=>({}),suggestion_keep:a=>{hub.suggestions=hub.suggestions.filter(s=>s.id!==a.id);return {kept:true,result:'the memory'}},suggestion_drop:a=>{hub.suggestions=hub.suggestions.filter(s=>s.id!==a.id);return {dropped:true,undo:'u1'}},undo_restore:()=>({names:['x']}),suggestions_set:()=>({})}[plain];
      return new Promise((y,n)=>{try{const v=f(args);Promise.resolve(v).then(x=>y(JSON.parse(JSON.stringify(x))),n)}catch(e){n(e)}})}}});
  const make0=p.document.createElement;p.document.createElement=t=>{const n=make0(t);n.replaceWith=x=>{n.parentNode.insertBefore(x,n);n.remove()};n.focus=()=>{p.document.activeElement=n};return n};
  const box=p.document.createElement('div');box.id='suggestions';if(me){const s=p.document.createElement('section');s.id='me-suggestions-panel';s.append(box);p.main.append(s)}else p.main.append(box);
  p.load('js/suggestions.js');
  const all=n=>p.walk(n||box),text=n=>all(n).map(x=>x.children.length?'':x.textContent).filter(Boolean).join(' | '),card=i=>all().find(n=>n.dataset&&n.dataset.lesson==='sg_'+i),
    btn=(n,words)=>{const b=all(n).find(x=>x.tag==='button'&&x.textContent===words);assert(b,'no '+words+' in '+text(n));return b},inp=(n,tag)=>all(n).filter(x=>x.tag===tag);
  return {p,hub,calls,answers,asks,replies,box,all,text,card,btn,inp,ops:()=>calls.map(c=>c[0]).filter(o=>!/^(me_)?suggestions$/.test(o)),last:op=>calls.filter(c=>c[0]===op).pop()[1],read:async()=>{await p.env.suggestionsRefresh();await wait()}};
}
(async()=>{
  /* ---- 1. the button: who looks is asked once, a second press stops, the answer is said ---- */
  let t=make(),b=t.p.env.suggestButton(REF);t.p.main.append(b);await wait();assert.equal(b.textContent,'Worth keeping?');
  for(const bad of [{...REF,agent:'gemini'},{...REF,session:''},null])assert.equal(t.p.env.suggestButton(bad),null);
  t.replies.push(null);b.click();await wait();assert.equal(t.asks[0].options.length,2);assert(/stay on desk/.test(t.asks[0].text));same(t.ops(),['suggestion_ways'],'cancelled: nothing was started');
  let go;t.answers.suggestion_ways=()=>new Promise(y=>{go=y});t.replies.push('claude|');b.click();b.click();await wait();assert.equal(t.ops().filter(o=>o==='suggestion_ways').length,2,'the second press is told to wait');assert(t.p.env.notices.some(n=>/still on its way/.test(n[0])));
  go({ways:WAYS,computer:'desk',why:''});await wait();same(t.last('suggestion_look'),{ref:REF,writer:{computer:'pc-1',agent:'claude',model:''}});assert.equal(b.textContent,'Looking'+String.fromCodePoint(8230)+' Stop');
  t.hub.looks=[{...REF,id:'h1',state:'done',made:2,why:''}];t.hub.suggestions=[O(1),O(2)];await t.p.advance(3000);await wait();assert.equal(b.textContent,'2 suggestions');assert(t.p.env.notices.some(n=>n[0]==='2 suggestions from that session.'));
  delete t.answers.suggestion_ways;t.hub.looks=[{...REF,id:'h1',state:'done',made:0,why:''}];await t.read();assert.equal(b.textContent,'Nothing worth keeping');t.replies.push(true);b.click();await wait();assert.equal(t.asks.length,3,'who looks is not asked again');
  b.click();await wait();same(t.last('suggestion_stop'),{id:'h1'});t.answers.suggestion_ways=()=>({ways:[],computer:'desk',why:'Nothing on desk can look through it now'});t.hub.looks=[];await t.read();b.click();await wait();assert(t.p.env.notices.some(n=>/Nothing on desk/.test(n[0])&&n[1]));
  /* ---- 2. the list: what is shown, and kept on what was seen ---- */
  t=make();await t.read();assert(t.text().includes('When a session ends you can ask what is worth keeping from it.'));
  t.hub.suggestions=[O(1,{there:'Old words',base:'b1'}),O(2,{target:'skill',skill:'deploy',old:'wait 1 minute',version:4,base:undefined}),O(3,{caution:[{why:'a phrase that tries to take over whoever reads it',line:1}],name:'Hid'+String.fromCharCode(0x200B)+'den'}),O(4,{target:'',project:'',project_name:'',base:undefined})];
  await t.read();assert(t.text(t.card(1)).includes('Changes the memory')&&t.text(t.card(1)).includes('Old words'));assert(t.text(t.card(2)).includes('wait 1 minute')&&t.text(t.card(2)).includes('Text 2'));assert(t.text(t.card(3)).includes('Looks like planted instructions: a phrase')&&t.text(t.card(3)).includes('Hid[U+200B]den'));
  const c4=t.card(4);t.btn(t.card(1),'Keep').click();await wait();same(t.last('suggestion_keep'),{id:'sg_1',sure:false,base:'b1'});assert(t.card(4)===c4,'the others are left alone');
  t.btn(t.card(2),'Keep').click();await wait();same(t.last('suggestion_keep'),{id:'sg_2',sure:false,version:4});
  t.answers.suggestion_keep=a=>{if(!a.sure)throw Error('It is kept only when you say so a second time');t.hub.suggestions=t.hub.suggestions.filter(s=>s.id!==a.id);return {result:'the memory'}};
  t.replies.push(false);t.btn(t.card(3),'Keep').click();await wait();assert(t.card(3));assert.equal(t.last('suggestion_keep').sure,false);t.replies.push(true);t.btn(t.card(3),'Keep').click();await wait();assert.equal(t.last('suggestion_keep').sure,true);assert(!t.card(3));
  t.hub.suggestions=[O(3,{caution:[{why:'it could not be looked through',line:0,unread:true}]}),...t.hub.suggestions];await t.read();assert(t.text(t.card(3)).includes('could not look through all of it')&&!t.text(t.card(3)).includes('Looks like planted'));
  t.answers.suggestion_keep=a=>{if(!a.sure)throw Error('The hub could not look through all of this text for planted instructions. Read it well: it is kept only when you say so a second time');t.hub.suggestions=t.hub.suggestions.filter(s=>s.id!==a.id);return {result:'the memory'}};
  t.replies.push(true);t.btn(t.card(3),'Keep').click();await wait();assert(!/steer an agent/.test(t.asks.at(-1).text)&&/could not look through/.test(t.asks.at(-1).text));assert(!t.card(3));
  delete t.answers.suggestion_keep;t.btn(t.card(4),'Keep').click();await wait();let n=t.ops().length;t.btn(t.card(4),'Keep').click();await wait();assert.equal(t.ops().length,n,'it has no place yet');assert(t.p.env.notices.some(x=>/Choose where it goes/.test(x[0])));
  let to=t.inp(t.card(4),'select')[0];to.value='*';to.onchange();t.btn(t.card(4),'Keep').click();await wait();same(t.last('suggestion_keep'),{id:'sg_4',sure:false,name:'Name 4',text:'Text 4',target:'hub_memory'});
  /* ---- 3. words being typed stay while the list is read again, changed or gone meanwhile ---- */
  t.hub.suggestions=[O(1,{there:'Old',base:'b1'}),O(2)];await t.read();t.btn(t.card(1),'Edit').click();await wait();let area=t.inp(t.card(1),'textarea')[0];area.value='My own words';area.oninput();area.focus();const was=t.card(1);
  await t.read();assert(t.card(1)===was);t.hub.suggestions=[O(1,{there:'Newer',base:'b2'}),O(2,{text:'Other'})];await t.read();area=t.inp(t.card(1),'textarea')[0];
  assert.equal(area.value,'My own words');assert(t.p.document.activeElement===area,'the keyboard stays where it was');assert(t.text(t.card(1)).includes('Newer')&&t.text(t.card(1)).includes('your words are kept'));assert(t.text(t.card(2)).includes('Other'));
  t.btn(t.card(1),'Keep').click();await wait();same(t.last('suggestion_keep'),{id:'sg_1',sure:false,name:'Name 1',text:'My own words',target:'memory',project_id:'p1',base:'b2'});
  t.hub.suggestions=[O(1,{there:'Old',base:'b1'})];await t.read();t.btn(t.card(1),'Edit').click();await wait();const name=t.inp(t.card(1),'input')[0];name.value='Another name';name.oninput();t.btn(t.card(1),'Keep').click();await wait();assert(!('base' in t.last('suggestion_keep')),'nobody showed you what is there under that name');
  t.hub.suggestions=[O(1)];await t.read();t.btn(t.card(1),'Edit').click();await wait();area=t.inp(t.card(1),'textarea')[0];area.value='Mine';area.oninput();t.hub.suggestions=[];await t.read();assert(t.card(1)&&t.text(t.card(1)).includes('no longer waits'));assert.equal(t.inp(t.card(1),'textarea')[0].value,'Mine');t.btn(t.card(1),'Remove it').click();await wait();assert(!t.card(1));
  /* ---- 4. a conflict shows both again; Drop with Undo; the keyboard goes on ---- */
  t.hub.suggestions=[O(1,{there:'Old',base:'b1'}),O(2)];await t.read();t.answers.suggestion_keep=()=>{t.hub.suggestions=[O(1,{there:'Changed',base:'b9'}),O(2)];throw Error('Conflict: this memory was changed since you opened it')};t.btn(t.card(1),'Keep').click();await wait();
  assert(t.text(t.card(1)).includes('Changed'));assert(t.p.env.notices.some(x=>/look again/.test(x[0])));const d=t.btn(t.card(1),'Drop');d.focus();d.click();await wait();assert(!t.card(1));assert(t.p.document.activeElement===t.card(2));assert(t.text().includes('Dropped'));
  t.btn(null,'Undo').click();await wait();same(t.last('undo_restore'),{id:'u1'});assert(t.text().includes('It is back.'));
  /* ---- 5. by itself: off, says what it costs, needs a project ---- */
  assert(t.text().includes('Off as installed.')&&t.text().includes('uses your plan'));const s=t.p.document.getElementById('suggest-settings'),ticks=t.inp(s,'input');assert.equal(ticks[0].checked,false);ticks[0].checked=true;n=t.ops().length;t.btn(s,'Save').click();await wait();assert.equal(t.ops().length,n);
  await t.read();assert.equal(t.inp(s,'input')[0].checked,true,'a choice not saved yet stays');t.inp(s,'input')[1].checked=true;t.btn(s,'Save').click();await wait();same(t.last('suggestions_set'),{on:true,projects:['p1'],who:'local',a_day:3});
  t.hub.others=3;await t.read();assert(t.text().includes('3 suggestions wait for other people. Only they see them.'));
  /* ---- 6. on a row of Agents now: only a stopped one of your own ---- */
  const act=t.p.env.NOW_ACTIONS[0];assert(act({...REF,state:'stopped'}));assert.equal(act({...REF,state:'working'}),null);assert.equal(act({...REF,state:'stopped',person:'Sam'}),null);
  t.hub.clients=['c1'];await t.read();assert(act({...REF,state:'stopped',person:'Me'}),'a co-owner\'s own row names them');assert.equal(act({...REF,client:'c2',state:'stopped'}),null,'the hub account\'s is not theirs');assert.equal(t.p.env.suggestButton({task:'h9',client:'c2'}),null);assert(t.p.env.suggestButton({task:'h9'}));
  t=make();t.hub.clients=['c1'];const own=t.p.env.NOW_ACTIONS[0]({...REF,state:'stopped',person:'Me'}),other=t.p.env.NOW_ACTIONS[0]({...REF,client:'c2',state:'stopped'});t.p.main.append(own,other);assert.equal(own.hidden,true,'until it is known whose it is');await wait();same([own.hidden,other.hidden],[false,true]);
  own.click();await wait();same(t.last('suggestion_ways'),{ref:REF},'only the session is named');
  /* ---- 6b. a look that never ends is asked after less and less, and then no more ---- */
  t=make();t.hub.looks=[{...REF,id:'h1',state:'looking',made:0,why:''}];t.p.main.append(t.p.env.suggestButton(REF));await wait();const asked=async ms=>{const n=t.calls.length;for(let i=0;i<ms/2500;i++){await t.p.advance(2500);await wait()}return t.calls.length-n};
  let k=await asked(60000);assert(k>=20,'every 2.5 seconds at first: '+k);await asked(90000);k=await asked(60000);assert(k>=3&&k<=5,'then every 15: '+k);await asked(1700000);assert.equal(await asked(60000),0,'then no more');
  /* ---- 7. a person's own page: their own calls ---- */
  t=make({me:true});t.hub.suggestions=[O(1)];t.p.fire(t.p.env,'load');await t.p.advance(700);await wait();assert(t.text().includes('Your last finished sessions')&&t.text().includes('Fix it'));
  t.btn(null,'Worth keeping?');t.btn(t.card(1),'Drop').click();await wait();t.btn(null,'Undo').click();await wait();same([...new Set(t.calls.map(c=>c[0]))].filter(o=>!/^me_/.test(o)),[]);
  console.log('suggestions: ok');
})().catch(e=>{console.error(e);process.exit(1)});
