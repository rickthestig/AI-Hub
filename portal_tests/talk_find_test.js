// node portal_tests/talk_find_test.js (hub_tests/talk_find_cases.py runs it)
// Hub 1.280.0 (static/js/talk-find.js): the pop-up from a press alone, one search with two computers, a conversation of Talk and one that goes on by a command, an older
// search whose answer comes late, closing it, a computer that says nothing, why others cannot be searched, and a role that may not.
const assert=require('node:assert/strict');
const {env,settle}=require('./portal_data_env.js');
const pc=(name,state='ready')=>({computer:'pc-'+name,device:'k'+name,name,state,seen:1});
const hit=(o={})=>({agent:'claude',folder:'shop',title:'Fix <b>login',at:5,messages:4,line:'the zebra redirect',hid:false,part:false,mark:'0123456789ab',talk:'',...o});
const done=(name,hits,o={})=>({computer:'pc-'+name,name,state:'done',answer:{error:'',hits,left:0,all:true,back:null,looked:3,...o}});
function make(pre=''){
  const p=env([],{pre:"var window=globalThis,timers=[];setTimeout=(f,n)=>{timers.push([f,n]);return timers.length};clearTimeout=i=>{if(i)timers[i-1]=null};function talkOpen(id){calls.push(['open',id])}"+pre,ids:{'talk-find-here':'div',search:'input'}});
  p.load('js/talk-find.js');p.d=()=>p.walk(p.html).find(n=>n.id==='talk-find-dialog');p.text=()=>p.flat(p.d());p.ops=n=>JSON.parse(JSON.stringify(p.run('calls').filter(c=>c[0]===n).map(c=>c[1])));
  p.answer=o=>p.run(`var answers=${JSON.stringify(o)};auto=op=>answers[op]`);p.next=async()=>{const t=p.run('timers.filter(Boolean)');assert(t.length,'it looks again');p.run('for(const t of timers.splice(0))if(t)t[0]()');await settle()};
  p.go=async w=>{const i=p.walk(p.d()).find(n=>n.id==='talk-find-words');i.value=w;p.walk(p.d()).find(n=>n.tag==='form').onsubmit({preventDefault(){}});await settle()};return p;
}
async function nothing_by_itself(){
  const p=make();p.nodes.search.value='nginx redirect';const rows=p.run('talkFind.row()');assert.equal(rows.length,1);p.nodes.search.value='n';assert.equal(p.run('talkFind.row()').length,0);assert.equal(p.run('calls.length'),0,'drawing the row asks nothing');
  p.nodes.search.value='nginx redirect';p.answer({find_start:{id:'',computers:[pc('desk','not_on'),pc('mini','off'),pc('old','old'),pc('older','old')]},find_stop:{}});p.walk(rows[0]).find(n=>n.tag==='button').onclick();await settle();assert.deepEqual(p.ops('find_start'),[{words:'nginx redirect'}]);
  const t=p.text();assert.match(t,/None of your computers can be searched yet/);assert.match(t,/desk: not switched on\. Type there: .*aihub\.py find on/);assert.match(t,/mini: not on now/);assert.match(t,/mini: not on now, so its /);assert.match(t,/old, older: their AI Hub client is too old/);assert.equal(p.run('timers.filter(Boolean).length'),0);
  assert.match(p.flat('talk-find-here'),/Find a conversation/);assert.equal(p.d().attrs['aria-labelledby'],'talk-find-title');
}
async function two_computers(){
  const p=make();p.answer({find_computers:{computers:[pc('lap'),pc('desk')]}});p.run('talkFind.open()');await settle();assert.equal(p.ops('find_start').length,0);await p.go('  ');assert.equal(p.ops('find_start').length,0);
  p.answer({find_start:{id:'s1',computers:[pc('lap'),pc('desk')]},find_look:{over:false,parts:[done('lap',[hit({talk:'t9'}),hit({hid:true,agent:'codex'})],{left:2,all:false,back:9}),{computer:'pc-desk',name:'desk',state:'waiting',answer:null}]},find_stop:{}});
  await p.go('zebra redirect');assert.match(p.text(),/Searching on lap, desk/);await p.next();let t=p.text();assert.match(t,/On lap/);assert.match(t,/Fix <b>login/);assert.match(t,/Claude Code, in shop, 4 messages of yours, d/);assert.match(t,/looked like a secret was left out/);assert.match(t,/To go on with it, type on lap: .*aihub\.py find open 0123456789ab/);assert.match(t,/2 more matches in work of the Board/);assert.match(t,/looked back to d/);
  p.answer({find_look:{over:true,parts:[{computer:'pc-desk',name:'desk',state:'late',answer:null}]},find_stop:{}});await p.next();assert.deepEqual(p.ops('find_look').at(-1),{id:'s1',have:['pc-lap']});t=p.text();assert.match(t,/desk did not answer/);assert.match(t,/2 conversations found/);assert.equal(p.run('timers.filter(Boolean).length'),0);assert.deepEqual(p.ops('find_stop'),[{id:'s1'}]);
  p.button(p.d(),'Open in Talk').onclick();assert.equal(p.run('currentView'),'talk');assert.deepEqual(p.ops('open'),['t9']);assert.equal(p.d().open,false);
}
async function late_and_closed(){
  const p=make();p.answer({find_computers:{computers:[pc('lap')]},find_stop:{}});p.run('talkFind.open()');await settle();p.run('auto=op=>op==="find_stop"?{}:undefined');await p.go('first words');await p.go('second words');const h=p.run('held.find_start');assert.equal(h.length,2);
  h[1].y({id:'new',computers:[pc('lap')]});await settle();h[0].y({id:'old',computers:[]});await settle();assert.deepEqual(p.ops('find_stop'),[{id:'old'}],'the older one is taken back');await p.next();p.answer({find_stop:{},find_start:{id:'third',computers:[pc('lap')]}});await p.go('third words');
  p.run('held.find_look')[0].y({over:true,parts:[done('lap',[hit({title:'of the second'})])]});await settle();assert.doesNotMatch(p.text(),/of the second/);assert.deepEqual(p.ops('find_stop').map(x=>x.id),['old','new']);
  p.button(p.d(),'Close').onclick();await settle();assert.deepEqual(p.ops('find_stop').map(x=>x.id),['old','new','third']);assert.equal(p.run('timers.filter(Boolean).length'),0);
  p.answer({find_computers:{computers:[]}});p.run('talkFind.open()');await settle();assert.match(p.text(),/No computer of yours is connected yet/);
}
async function faults(){
  const p=make();p.answer({find_computers:{computers:[pc('lap')]}});p.run('talkFind.open()');await settle();p.run("auto=()=>{throw Error('no line')}");await p.go('zebra redirect');assert.match(p.text(),/no line/);
  p.run(`auto=op=>{if(op==='find_look')throw Error('gone for a moment');return {id:'s',computers:[${JSON.stringify(pc('lap'))}]}}`);await p.go('zebra redirect');for(let i=0;i<4;i++)await p.next();assert.match(p.text(),/gone for a moment/);assert.equal(p.run('timers.filter(Boolean).length'),0,'it gives up');
  p.answer({find_start:{id:'s',computers:[pc('lap')]},find_stop:{},find_look:{over:true,parts:[done('lap',[],{error:'It was switched off there meanwhile'})]}});await p.go('zebra redirect');await p.next();assert.match(p.text(),/switched off there meanwhile\./);assert.match(p.text(),/Nothing found/);
  p.answer({find_start:{id:'s',computers:[pc('lap')]},find_stop:{},find_look:{over:true,parts:[done('lap',[])]}});await p.go('zebra redirect');await p.next();assert.match(p.text(),/No conversation there has all of these words/);
}
async function who_may_not(){
  const p=make(';function portalMay(){return false}');await settle();assert.equal(p.nodes['talk-find-here'].hidden,true);p.nodes.search.value='nginx';assert.equal(p.run('talkFind.row()').length,0);assert.equal(p.run('jumpToExtras[0]()').length,0);
}
(async()=>{for(const f of [nothing_by_itself,two_computers,late_and_closed,faults,who_may_not]){try{await f()}catch(e){e.message=f.name+': '+e.message;throw e}}console.log('talk-find.js: ok')})().catch(e=>{console.error(e);process.exit(1)});
