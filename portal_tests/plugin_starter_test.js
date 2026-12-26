// node portal_tests/plugin_starter_test.js [dev.js] (hub_tests/plugin_starter_cases.py runs it)
// Hub 1.310.0: the starter plugin (docs/plugin-starter) as a person uses it, its real index.html and script on the stand-in page of canvas_page.js, with a stand-in for the hub:
// adding, ticking, two people at once, search, asking an agent, saving and taking in files, a viewer, and items an agent wrote badly. With dev.js, the page of docs/plugin-dev too.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),vm=require('node:vm'),{page}=require('./canvas_page.js'),{make,hub,wait}=require('./plugin_page.js');
const same=(a,b,m)=>assert.equal(JSON.stringify(a),JSON.stringify(b),m),dir=path.join(__dirname,'..','docs','plugin-starter'),err=c=>Object.assign(Error('no: '+c),{code:c}),FULL={files_read:true,files_write:true,data:true,board:true};
function build(p,html){   // the elements of index.html, as a browser makes them: enough for this page
  let at=p.doc.body;const VOID=new Set(['input','br','meta','link']);
  for(const [,end,tag,rest,text] of html.slice(html.indexOf('<body>')+6,html.indexOf('</body>')).matchAll(/<(\/?)([a-z0-9]+)([^>]*)>([^<]*)/g)){
    if(end){at=at.parentNode}else{const n=p.doc.createElement(tag);for(const [,k,v] of rest.matchAll(/([a-z-]+)(?:="([^"]*)")?/g))if(k==='hidden')n.hidden=true;else n.setAttribute(k,v??'');at.append(n);if(!VOID.has(tag))at=n}
    if(text.trim())at.append(text.trim());
  }
}
async function open({may=FULL,data=new Map(),files={'README.md':'- [ ] One\n* [x] Two\n- One\n+ Plain\ntext'},params={}}={}){
  const p=page({}),on={},h={data,files:new Map(Object.entries(files)),asked:[],said:[],dirty:[],tasks:[],params,answers:[],fail:'',clock:0,send:true};
  const up=f=>async(...a)=>{await 0;if(h.fail)throw err(h.fail);return f(...a)},put=(id,value,o={})=>{const was=data.get(id);if(o.rev!==undefined&&(was?was.rev:0)!==o.rev)throw err('changed');data.set(id,{id,title:o.title||'',text:o.text||'',value,rev:(was?was.rev:0)+1,agent:!!o.agent});return {rev:data.get(id).rev}};
  h.put=put;h.tell=(n,d)=>(on[n]||[]).forEach(f=>f(d));
  h.hub={info:{plugin:{id:'project-checklist'},project:{id:'P',name:'Thesis'},may},on:(n,f)=>{(on[n]||=[]).push(f)},params:{get:()=>({...h.params}),set:async v=>{h.params=v}},
    data:{all:up(()=>[...data.values()].sort((a,b)=>a.id<b.id?-1:1).map(({text,...i})=>structuredClone(i))),get:up((c,id)=>data.get(id)||null),put:up((c,id,v,o)=>put(id,v,o)),putMany:up((c,l)=>{assert(l.length<=200);for(const i of l)put(i.id,i.value,i);return {saved:l.length}}),remove:up((c,id)=>{data.delete(id)})},
    files:{list:up(()=>({files:[...h.files.keys()].map(k=>({path:k}))})),text:up(k=>h.files.get(k)),save:up(l=>{for(const f of l)h.files.set(f.path,f.text);return {revision:2}})},
    board:{list:up(()=>h.tasks),ask:up(o=>{h.asked.push(o);if(!h.send)return null;h.tasks.push({id:'t1',words:'Waiting'});return {id:'t1'}})},
    ui:{notice:async t=>{h.said.push(t)},confirm:async o=>{h.said.push(o.text);return h.answers.shift()},dirty:async v=>{h.dirty.push(v)},openTask:async id=>{h.said.push('task '+id)}}};
  p.doc.getElementById=p.$;build(p,fs.readFileSync(path.join(dir,'index.html'),'utf8'));p.env.aihub={ready:async()=>h.hub};p.env.setInterval=f=>{h.tick=f};
  vm.runInContext(fs.readFileSync(path.join(dir,'checklist.js'),'utf8'),p.env,{filename:'checklist.js'});await p.settle();
  const list=p.$('list');return Object.assign(h,{p,list,$:p.$,titles:()=>list.querySelectorAll('label').map(n=>n.textContent),press:async(l,b)=>{await p.press(l,b);await wait(5)},add:async t=>{p.$('what').value=t;p.$('what').oninput();p.$('add').onsubmit(p.ev('submit'));await wait(10)}});
}
(async()=>{
let h=await open();same([h.$('add').hidden,h.$('save').hidden,h.$('import').hidden,h.$('none').hidden],[false,false,false,false]);assert.match(h.$('none').textContent,/Nothing to do yet/);
await h.add('  Write <b>it</b> ');await h.add('Read');await h.add('  ');same(h.titles(),['Write <b>it</b>','Read']);same(h.dirty,[true,false,true,false,false]);same([h.$('count').textContent,h.$('none').hidden,h.p.doc.activeElement===h.$('what')],['0 of 2 done',true,true]);
// a tick, and one that somebody else changed meanwhile: theirs stays and the person is told
const first=h.list.children[0],second=h.list.children[1],tick=n=>n.querySelector('input').click();tick(first);await wait(10);const [a,b]=[...h.data.values()];same([a.value.done,h.$('count').textContent,h.list.children[0].className],[true,'1 of 2 done','item done']);assert(h.list.children[1]===second,'the other line is the same one');
h.put(b.id,{done:false},{title:'Read slowly',text:'An agent\'s note'});tick(h.list.children[1]);await wait(10);same([h.data.get(b.id).value.done,h.data.get(b.id).text,h.titles()[1]],[false,'An agent\'s note','Read slowly']);assert.match(h.said.at(-1),/Somebody changed this/);tick(h.list.children[1]);await wait(10);same([h.data.get(b.id).value.done,h.data.get(b.id).text],[true,'An agent\'s note'],'the note of the agent is kept');
h.fail='offline';tick(h.list.children[1]);await wait(10);same([h.list.children[1].querySelector('input').checked,h.said.at(-1)],[true,'The hub cannot be reached. Try again in a moment.']);h.fail='closed';const n=h.said.length;tick(h.list.children[1]);await wait(10);same(h.said.length,n);h.fail='';tick(h.list.children[1]);await wait(10);
// search, kept in the address
h.$('find').value='SLOW';h.$('find').oninput();same([h.titles(),h.params],[['Read slowly'],{find:'SLOW'}]);h.$('find').value='zzz';h.$('find').oninput();assert.match(h.$('none').textContent,/these words/);h.tell('params',{});same(h.titles().length,2);
// asking an agent: nothing without Send; then the task shows and can be opened
h.send=false;await h.press(h.list.children[1],'Ask an agent to do Read slowly');same([h.asked.length,h.data.get(b.id).value.task],[1,undefined]);h.send=true;await h.press(h.list.children[1],'Ask an agent to do Read slowly');assert(h.asked[1].detail.includes(b.id)&&h.asked[1].detail.includes('plugin_data_save')&&h.asked[1].detail.length<1000);same(h.data.get(b.id).value.task,'t1');
await h.press(h.list.children[1],'Waiting: open the task for Read slowly');same(h.said.at(-1),'task t1');h.tasks[0].words='Done';h.tick();await wait(10);assert(h.p.button(h.list,'Done: open the task for Read slowly'));
// files: out as Markdown, in again without what is there
await h.press(h.p.doc.body,'Save as a file');same(h.files.get('checklist/checklist.md'),'# Checklist\n\n- [x] Write <b>it</b>\n- [ ] Read slowly\n');h.$('import').open=true;h.$('import').ontoggle();await wait(10);h.$('from').value='README.md';await h.press(h.p.doc.body,'Take it in');same(h.titles().slice(2),['One','Two','Plain']);same([...h.data.values()].map(i=>i.value.done),[true,false,false,true,false]);await h.press(h.p.doc.body,'Take it in');assert.match(h.said.at(-1),/nothing new/);
h.answers.push(false,true);await h.press(h.list.children[4],'Remove Plain');same(h.titles().length,5);await h.press(h.list.children[4],'Remove Plain');same(h.titles().length,4);
// what an agent wrote badly shows as text and breaks nothing; a viewer may look and change nothing
const odd=new Map();h=await open({data:odd,may:{...FULL}});h.put('x',null,{agent:true});h.put('y',[1],{title:'<img src=x>',agent:true});h.put('z','text',{title:'T'});h.tick();await wait(10);same(h.titles(),['No words','<img src=x>','T']);same(h.list.querySelectorAll('.pill').length,2);tick(h.list.children[0]);await wait(10);same(odd.get('x').value,{done:true});
h=await open({data:odd,may:{files_read:true},params:{find:'t'}});same([h.titles(),h.$('add').hidden,h.$('save').hidden,h.$('import').hidden,h.list.querySelectorAll('button').length,h.list.querySelector('input').disabled],[['T'],true,true,true,0,true]);
// ---- the workbench page of plugin_dev.py: the hub's own page around the screen, with a list of every call ----
if(process.argv[2]){
  const k=hub();k.screens[0]={plugin:'lib',name:'Lib',key:'list',title:'List',where:'project',ready:true,why:''};let body=null;
  const p=make(k,{});p.doc.getElementById=p.$;p.box.remove();for(const [t,id] of [['strong','title'],['select','screen'],['select','theme'],['select','refuse'],['input','viewer'],['button','again'],['button','clear'],['div','box'],['ol','log'],['div','notice']]){const n=p.el(t);n.id=id;n.value='';p.doc.body.append(n)}
  p.env.history={replaceState:(a,b,u)=>{p.went=u}};p.env.performance=performance;p.env.fetch=async(u,o)=>{const q=body=JSON.parse(o.body);return {ok:true,json:async()=>q.op==='about'?{id:'lib',name:'Lib',screens:[{key:'list',title:'List',where:'project'}]}:k.api(q.op,q.args)}};
  delete p.env.api;delete p.env.$;delete p.env.el;delete p.env.notice;vm.runInContext(fs.readFileSync(process.argv[2],'utf8'),p.env,{filename:'dev.js'});await wait();const s=await p.last().sdk().ready();await wait(80);
  same(await s.data.usage(),{did:'data.usage'});await wait();assert.match(p.run('document').querySelectorAll('li').map(x=>x.textContent).join('|'),/data\.usage \{\}.*did/);await s.params.set({a:'1'});same(p.went,'#list/~a=1');
  p.run('document').querySelectorAll('select')[2].value='offline';let code='';await s.data.usage().catch(e=>{code=e.code});same(code,'offline');p.run('document').querySelectorAll('select')[2].value='full';await s.data.usage();same(body.refuse,'full','the server refuses it');console.log('the workbench: ok');
}
console.log('the starter: ok');process.exit(0);   // the message ports would keep it waiting
})().catch(e=>{console.error(e);process.exit(1)});
