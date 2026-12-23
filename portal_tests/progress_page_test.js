// node portal_tests/progress_page_test.js (hub_tests/progress_pages_cases.py runs it, also against a real hub over HTTP)
// Hub 1.260.0 (static/js/progress-page.js): the empty place, the form (steps ticked, written anew, moved, taken off), names asked about, the address, a note,
// changing a page, who may, answers that come late, and what somebody is writing that nothing draws over.
const assert=require('node:assert/strict');
const {env,settle}=require('./portal_data_env.js');
const LIM={title:100,about:600,words:160,note:1500,label:80,steps:40,notes:50};
const PICK={name:'Garden',more:0,board:[{id:'b1',item:false,title:'Dig up tulips <b>',done:false},{id:'b2',item:true,title:'Shed',done:true}],people:[{id:'pt1',words:'Ask Sam to sign'}]};
const base=(o={})=>({on:true,pages:[],may_make:true,may_stop:true,max:10,days:[30,90,365],default_days:90,limits:LIM,pick:PICK,...o});
const PAGE={id:'pp_1',project:'p1',project_name:'Garden',archived:false,title:'The garden',label:'Ada',state:'on',expires:2,made:1,by:'',off:null,off_by:'',views:12,last_view:1,updated:1,stale:false,done:1,total:2,left_out:0,about:'About',version:3,can_copy:true,new:0,
  steps:[{id:'s1',kind:'board',ref:'b1',words:'Dig',waits:'',gone:false,state:'',shows:'doing'},{id:'s2',kind:'hand',ref:'',words:'Plant',waits:'you',gone:false,state:'doing',shows:'you'}],notes:[]};
const ADDRESS='remote/progress/prg_one';
const start=(pre='')=>{
  const p=env(['js/copy.js','js/progress-page.js'],{ids:{'progress-pages-panel':'div','progress-pages':'div'},pre:`var window=globalThis,copied=[],looked=[];var location={origin:'https://hub.example.org',hostname:'hub.example.org',pathname:'/ai/'};var navigator={clipboard:{async writeText(t){copied.push(t)}}};
    function fmtDate(t){return 'day '+t}var DOMParser=class{parseFromString(h){looked.push(h);return {querySelector:s=>{const n=el(s);n.textContent=s==='style'?'body{}':h;return n}}}};`+pre});
  p.document.importNode=n=>n;p.run("current={id:'p1',revision:1,selected_revision:1}");return p;
};
const auto=(p,g,more='')=>p.run(`var G=${JSON.stringify(g)};auto=(op,a)=>op==='progress_pages_get'?G:op==='progress_preview'?{html:'<main>',asks:[]}:${more||'undefined'}`);
const see=p=>p.flat('progress-pages'),sent=(p,op)=>p.run('calls').filter(c=>c[0]===op).map(c=>c[1]),press=async(p,label,root='progress-pages')=>{const b=p.button(root,label);assert(b,'no button '+label+' in '+see(p));b.onclick();await settle()};
const draw=async p=>{p.run('renderProgressPages()');await settle()};
const inputs=(p,sel)=>[...p.nodes['progress-pages'].querySelectorAll(sel)],words=p=>inputs(p,'input').filter(i=>i.attrs['aria-label']==='What people outside read');
const tick=async(p,text)=>{const l=p.walk(p.nodes['progress-pages']).find(n=>n.tag==='label'&&p.flat(n).includes(text));const t=l.querySelector('input');t.checked=!t.checked;t.onchange();await settle();return t};
async function make(){
  const p=start();auto(p,base());await draw(p);assert.equal(p.nodes['progress-pages-panel'].hidden,false);
  assert.match(see(p),/Someone wants to know how it's going\? Make a page they can open without an account\. It shows only what you write and which steps are done\./);assert.equal(sent(p,'progress_make').length,0);
  await press(p,'Make a page');assert.equal(p.button('progress-pages','Make the page')!==undefined,true);assert(!inputs(p,'input').some(i=>i.checked),'nothing is ticked');
  const title=inputs(p,'input').find(i=>i.type==='text');assert.equal(title.value,'Garden');
  const b1=await tick(p,'Dig up tulips');assert.equal(words(p)[0].value,'Dig up tulips <b>');await tick(p,'Ask Sam to sign');assert.equal(words(p)[1].value,'','personal words are written anew');
  await press(p,'Make the page');assert.match(p.run('toasts').at(-1),/Write what people outside read/);assert.equal(sent(p,'progress_preview').length+sent(p,'progress_make').length,0);
  words(p)[1].value='Your signature';await press(p,'Add a step of your own');words(p)[2].value='Party';
  const up=()=>p.walk(p.nodes['progress-pages']).filter(n=>n.tag==='button'&&n.textContent==='Up');assert.equal(up()[0].disabled,true);up()[2].onclick();await settle();assert.deepEqual(words(p).map(w=>w.value),['Dig up tulips <b>','Party','Your signature']);assert.match(see(p),/place 2 of 3/);
  words(p)[0].value='Digging';await press(p,'Look at it');assert.equal(p.nodes['progress-look'].open,true);assert.match(p.flat('progress-look'),/Nothing is kept yet/);assert.equal(sent(p,'progress_make').length,0);
  const asked=sent(p,'progress_preview')[0];assert.equal(asked.project_id,'p1');assert.deepEqual(JSON.parse(JSON.stringify(asked.steps)),[{kind:'board',ref:'b1',words:'Digging'},{kind:'hand',ref:'',words:'Party',state:'todo',waits:''},{kind:'person',ref:'pt1',words:'Your signature',waits:'you'}]);
  // names: no is no, yes goes along
  p.run(`auto=(op,a)=>op==='progress_pages_get'?G:op==='progress_preview'?{html:'',asks:["It says 'server-2', one of your computers."]}:undefined;answer=async()=>false`);await press(p,'Make the page');assert.equal(sent(p,'progress_make').length,0);assert.match(p.run('asked').at(-1).lines[0],/server-2/);
  p.run('answer=async()=>true');await press(p,'Make the page');const [m]=sent(p,'progress_make');assert.equal(m.names_ok,true);assert.equal(m.expires_days,90);assert.equal(m.title,'Garden');
  p.run(`G=${JSON.stringify(base({pages:[PAGE]}))};held.progress_make[0].y(${JSON.stringify({page:PAGE,path:ADDRESS})})`);await settle();
  assert.match(see(p),/https:\/\/hub\.example\.org\/ai\/remote\/progress\/prg_one/);assert.match(see(p),/It sends the address to nobody/);assert(!p.button('progress-pages','Make the page'),'the form is gone');await press(p,'Copy');assert.deepEqual([...p.run('copied')],['https://hub.example.org/ai/'+ADDRESS]);
  await draw(p);assert.match(see(p),/prg_one/,'the address stays while the place is drawn again');p.run("current={id:'p2',revision:1,selected_revision:1};G.pages=[]");await draw(p);assert.doesNotMatch(see(p),/prg_one/,'and never shows in another project');
}
async function change(){
  const p=start();auto(p,base({pages:[{...PAGE,new:2,left_out:1,stale:true,archived:true}]}));await draw(p);
  assert.match(see(p),/The garden, for Ada/);assert.match(see(p),/on until day 2 · 1 of 2 steps done · opened 12 times, last ago/);assert.match(see(p),/2 new items on the board/);assert.match(see(p),/One step was cancelled or removed since, so the page left it out\./);assert.match(see(p),/last changed on day 1/);assert.match(see(p),/archived/);
  await press(p,'Add some?');assert.deepEqual(words(p).map(w=>w.value),['Dig','Plant']);assert.equal(inputs(p,'input').filter(i=>i.type==='checkbox'&&i.checked).length,1);assert.match(see(p),/On the board: Dig up tulips <b> · In progress/);
  words(p)[0].value='Dug';p.run('G.pages[0].title="Changed meanwhile"');await draw(p);assert.equal(words(p)[0].value,'Dug','what somebody is writing is not drawn over');assert.match(see(p),/Changed meanwhile/);
  await press(p,'Change');assert.match(p.run('toasts').at(-1),/Save or cancel/);await tick(p,'Dig up tulips');assert.equal(words(p).length,1);await tick(p,'Shed');
  await press(p,'Save');const [a]=JSON.parse(JSON.stringify(sent(p,'progress_set')));assert.equal(a.version,3);assert(!('expires_days' in a),'the end stays unless it is chosen');assert.deepEqual(a.steps,[{id:'s2',kind:'hand',ref:'',words:'Plant',state:'doing',waits:'you'},{kind:'board',ref:'b2',words:'Shed'}]);
  p.run("held.progress_set[0].n(Error('Conflict: this page changed since you opened it'))");await settle();assert.match(p.run('toasts').at(-1),/Conflict/);assert.equal(words(p)[0].value,'Plant','nothing typed is lost');await press(p,'Cancel');assert.equal(words(p).length,0);
}
async function notes(){
  const p=start();auto(p,base({pages:[PAGE]}));await draw(p);await press(p,'Write a note');const t=()=>inputs(p,'textarea')[0];
  await press(p,'Put it on the page');assert.match(p.run('toasts').at(-1),/Write a few sentences/);t().value='All well';p.run('answer=async()=>false');await press(p,'Put it on the page');assert.match(p.run('asked').at(-1).text,/Everybody with the address reads this/);assert.equal(sent(p,'progress_note').length,0);
  p.run('answer=async()=>true');await press(p,'Put it on the page');assert.deepEqual({...sent(p,'progress_note')[0]},{id:'pp_1',words:'All well',note:'',names_ok:false});
  p.run(`G=${JSON.stringify(base({pages:[{...PAGE,notes:[{id:'n1',at:5,words:'All well'}]}]}))};held.progress_note[0].y({page:{}})`);await settle();const n=p.run('asked').length;
  await press(p,'Write a note');const b=p.walk(p.nodes['progress-pages']).filter(x=>x.tag==='button'&&x.textContent==='Change').at(-1);b.onclick();await settle();assert.equal(t().value,'All well');t().value='All very well';await press(p,'Save the note');assert.equal(p.run('asked').length,n,'only the first note asks');assert.equal(sent(p,'progress_note')[1].note,'n1');
}
/* What somebody is writing outlives what is drawn anew: Change and Cancel, Turn off, a look at the address. */
async function half(){
  const n1={id:'n1',at:5,words:'All well'},p=start();auto(p,base({pages:[{...PAGE,notes:[n1]},{...PAGE,id:'pp_2',title:'Other'}]}));await draw(p);await press(p,'Write a note');const t=()=>inputs(p,'textarea')[0];
  t().value='Half a no';t().focus();await draw(p);assert.equal(inputs(p,'textarea').length,1);assert.equal(t().value,'Half a no','drawn again');assert.equal(p.document.activeElement,t());
  await press(p,'Change');await press(p,'Cancel');assert.equal(t().value,'Half a no','after Change and Cancel');await press(p,'Copy link');p.run(`held.progress_copy[0].y({path:'${ADDRESS}',state:'on'})`);await settle();await press(p,'Write a note');assert.equal(t().value,'Half a no','after a look at the address');
  p.run(`answer=async()=>true`);await press(p,'Put it on the page');p.run('held.progress_note[0].y({page:{}})');await settle();assert.equal(inputs(p,'textarea').length,0,'sent: the box is closed');
  await press(p,'Write a note');p.walk(p.nodes['progress-pages']).filter(x=>x.tag==='button'&&x.textContent==='Change')[1].onclick();await settle();t().value='Al';await draw(p);assert(p.button('progress-pages','Save the note'),'still that note');p.run('G.pages[0].notes=[]');await draw(p);assert(p.button('progress-pages','Put it on the page'),'it is gone: a new one');assert.equal(t().value,'Al');
}
/* The switch for all of them: says what opens again, and no is no. */
async function hubSwitch(){
  const p=start(`function settingsPanel(tab,id,h,t){const s=el('section');s.id=id;document.body.append(s);return s}const pane=el('div');pane.id='settings-pane-security';document.body.append(pane);`);p.load('js/share-links.js');
  const go=async reopens=>{p.run(`auto=op=>op==='share_links_get'?{on:false,links:[],reopens:${JSON.stringify(reopens)}}:op==='progress_pages_get'?{pages:[]}:op==='share_links_hub_set'?{}:undefined`);p.run('shareLinksLoad()');await settle();await press(p,'Turn them on','settings-share-links')};
  p.run('answer=async()=>false');await go({links:2,pages:1});assert.equal(p.run('asked').at(-1).text,'2 share links and 1 progress page open again. Anyone who has the address can read them.');assert.equal(sent(p,'share_links_hub_set').length,0);
  p.run('answer=async()=>true');await go({links:0,pages:1});assert.match(p.run('asked').at(-1).text,/^1 progress page opens again\./);assert.equal(sent(p,'share_links_hub_set').length,1);const n=p.run('asked').length;await go({links:0,pages:0});assert.equal(p.run('asked').length,n,'nothing opens: nothing to ask');assert.equal(sent(p,'share_links_hub_set').length,2);
}
async function ends(){
  const p=start();auto(p,base({pages:[PAGE]}));await draw(p);p.run('answer=async()=>false');await press(p,'New address');await press(p,'Remove');assert.equal(sent(p,'progress_renew').length+sent(p,'progress_remove').length,0);
  p.run('answer=async()=>true');await press(p,'New address');p.run(`held.progress_renew[0].y({page:{},path:'remote/progress/prg_two'})`);await settle();assert.match(see(p),/prg_two/);
  await press(p,'Turn off');assert.equal(sent(p,'progress_off').length,1);p.run(`G.pages[0].state='off';held.progress_off[0].y({})`);await settle();assert.match(see(p),/turned off/);await press(p,'Turn on');assert.equal(sent(p,'progress_set')[0].on,true);
  const e=start();auto(e,base({pages:[{...PAGE,state:'ended'}]}));await draw(e);assert.match(see(e),/ended day 2/);assert(!e.button('progress-pages','Copy link'));await press(e,'Start again');assert.deepEqual({...sent(e,'progress_set')[0]},{id:'pp_1',expires_days:90,on:true});
}
async function who(){
  const off=start();auto(off,base({on:false,pages:[]}));await draw(off);assert.match(see(off),/are off on this hub/);assert.match(see(off),/No pages for this project yet/);assert.doesNotMatch(see(off),/Make a page they can open/);assert(!off.button('progress-pages','Make a page'));
  const less={...PAGE};less.label='';for(const k of ['about','steps','notes','version','can_copy','new'])delete less[k];   // what a security admin and an auditor get
  const g={...base({pages:[less],may_make:false})};delete g.pick;
  for(const [ops,buttons] of [[['progress_pages_get','progress_off','progress_remove'],['Turn off','Remove']],[['progress_pages_get'],[]]]){
    const p=start(`function portalMay(op){return ${JSON.stringify(ops)}.includes(op)}`);auto(p,g);await draw(p);assert.deepEqual(p.walk(p.nodes['progress-pages']).filter(n=>n.tag==='button').map(n=>n.textContent),buttons);
    const rows=await p.run('progressHubRows({},async()=>{})');assert.match(p.flat(rows),/Garden: The garden/);
  }
  const no=start('function portalMay(){return false}');auto(no,base());await draw(no);assert.equal(no.nodes['progress-pages-panel'].hidden,true);assert.equal(sent(no,'progress_pages_get').length,0);
}
async function late(){
  const p=start();p.run('auto=()=>undefined');await draw(p);p.run("current={id:'p2',revision:1,selected_revision:1}");await draw(p);
  p.run(`held.progress_pages_get[1].y(${JSON.stringify(base())})`);await settle();p.run(`held.progress_pages_get[0].y(${JSON.stringify(base({pages:[PAGE]}))})`);await settle();assert.doesNotMatch(see(p),/The garden/,'the answer for the project before');
  const q=start();auto(q,base());await draw(q);await press(q,'Make a page');await press(q,'Make the page');q.run("current={id:'p2',revision:1,selected_revision:1}");await draw(q);q.run(`held.progress_make[0].y(${JSON.stringify({page:PAGE,path:ADDRESS})})`);await settle();assert.doesNotMatch(see(q),/prg_one/);assert.match(q.run('toasts').join(),/under Copy link/);
}
async function realHub(url,project){
  const p=start(),get=async path=>{const r=await fetch(url+'/'+path);return [r.status,await r.text()]},address=()=>/remote\/progress\/prg_[\w-]+/.exec(see(p))?.[0],wait=async ok=>{for(let i=0;i<600;i++){if(ok())return;await new Promise(y=>setTimeout(y,50))}throw Error('waited too long: '+see(p)+p.run('toasts'))};
  globalThis.hubCall=async(op,args)=>{const r=await fetch(url+'/api/rpc',{method:'POST',headers:{Authorization:'Bearer web-secret','X-AI-Request':'1',Origin:'https://hub.test','Content-Type':'application/json'},body:JSON.stringify({op,args:args||{}})}),b=await r.json();if(!r.ok)throw Error(b.error);return JSON.stringify(b)};
  p.run('(f)=>{api=async(op,a)=>JSON.parse(await f(op,a&&JSON.parse(JSON.stringify(a))))}')(globalThis.hubCall);p.run(`current={id:'${project}',revision:1,selected_revision:1};renderProgressPages()`);
  await wait(()=>p.button('progress-pages','Make a page'));p.button('progress-pages','Make a page').onclick();await settle();await tick(p,'Inner title');words(p)[0].value='Outer words';inputs(p,'input').find(i=>i.type==='text').value='From outside';
  p.button('progress-pages','Make the page').onclick();await wait(()=>address());const one=address(),[first,page]=await get(one);
  p.button('progress-pages','Write a note').onclick();await settle();inputs(p,'textarea').at(-1).value='A real note';p.button('progress-pages','Put it on the page').onclick();await wait(()=>/The note is on the page/.test(p.run('toasts').join()));const [,noted]=await get(one);
  p.button('progress-pages','New address').onclick();await wait(()=>address()!==one);const two=address(),[old]=await get(one),[fresh]=await get(two);p.run('renderProgressPages()');await wait(()=>/opened 3 times/.test(see(p)));const said=see(p).replace('opened','Opened');
  p.button('progress-pages','Turn off').onclick();await wait(()=>/turned off/.test(see(p)));const [off]=await get(two);console.log(JSON.stringify({first,page,noted,old,new:fresh,said,off}));process.exit(0);
}
(async()=>{
  if(process.env.AIHUB_PROGRESS_HUB)return realHub(process.env.AIHUB_PROGRESS_HUB,process.env.AIHUB_PROGRESS_PROJECT);
  for(const f of [make,change,notes,half,hubSwitch,ends,who,late]){try{await f()}catch(e){e.message=f.name+': '+e.message;throw e}}
  console.log('progress-page.js: ok');
})().catch(e=>{console.error(e);process.exit(1)});
