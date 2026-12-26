// node portal_tests/open_doors_test.js (hub_tests/open_doors_cases.py runs it)
// Hub 1.270.0 (static/js/open-doors.js): the page of what is open to the outside: what a row says, Close through the door's own operation after a yes, a closed row that
// stays at its place, late answers, who may not, the switch for every page, and the figure on Status.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {env,settle}=require('./portal_data_env.js');
const now=1766300000,door=(o)=>({id:'share:'+o.name,kind:'share',kind_name:'Share link',group:'address',name:'x',lets:'Reads the files of the project',project:'p',project_name:'Garden',by:'the hub account',made:now-9,last:null,last_known:true,ends:now+9*86400,state:'open',why:'',marks:[],close:{op:'share_link_off',args:{id:o.name},says:'It opens nothing from now on.'},go:{project:'p',panel:'share-links-panel'},...o});
const base=(doors=[],o={})=>({open:doors.filter(d=>d.group!=='key'&&d.state==='open').length,keys:doors.filter(d=>d.group==='key').length,look:doors.filter(d=>d.marks.length).length,hidden:0,unread:[],pages:{share:doors.length,progress:0},reopens:0,doors,more:0,sends:[],groups:{address:'Whoever has the address',service:'Programs and services with a key of their own',key:'Your computers and connected apps'},unused_days:30,can_close_pages:!!doors.length,...o});
const pre=`var window=globalThis,opened=[];function settingsPanel(t,id,h,x){const s=el('article');s.id=id;s.append(el('h3',h),el('p',x));$('settings-pane-'+t).append(s);return s}function openHubSettings(...a){opened.push(a)}function connections(){opened.push(['connections'])}function fmtDate(){return 'day'}function fmtDateTime(){return 'hour'}`;
const start=(g,more='')=>{const p=env(['js/open-doors.js'],{pre:pre+more,ids:{'settings-pane-security':'div'},now:now*1000});p.g=g;p.set=x=>p.run(`auto=(op,a)=>op==='open_doors'?${JSON.stringify(x)}:op.startsWith('share_')||op==='tokens_revoke'||op==='tracker_link_set'?{}:undefined`);p.set(g);return p};
const see=p=>p.flat('open-doors-body'),sent=(p,op)=>[...p.run('calls')].filter(c=>c[0]===op).map(c=>({...c[1]})),load=async p=>{p.run('openDoorLoad()');await settle()},button=(p,label)=>p.walk(p.nodes['open-doors-body']).find(n=>n.tag==='button'&&(n.attrs['aria-label']||n.textContent)===label),names=p=>p.walk(p.nodes['open-doors-body']).filter(n=>n.tag==='strong').map(n=>n.textContent);
async function realHub(url,mine){   // the page against a real hub: every door in mine (ids), closed one by one with its own button; what else stands there is somebody else's
  const p=start(base()),wait=async ok=>{for(let i=0;i<600;i++){if(ok())return;await new Promise(y=>setTimeout(y,50))}throw Error('waited too long: '+see(p)+p.run('toasts'))};
  const call=async(op,args)=>{const r=await fetch(url+'/api/rpc',{method:'POST',headers:{Authorization:'Bearer web-secret','X-AI-Request':'1',Origin:'https://hub.test','Content-Type':'application/json'},body:JSON.stringify({op,args:args||{}})}),b=await r.json();if(!r.ok)throw Error(b.error);return JSON.stringify(b)};
  p.run('(f)=>{api=async(op,a)=>JSON.parse(await f(op,a&&JSON.parse(JSON.stringify(a))))}')(call);p.run('openDoorLoad()');await wait(()=>button(p,'Look again')&&names(p).length);
  const first=see(p),list=()=>p.walk(p.nodes['open-doors-body']).filter(n=>n.dataset&&mine.has(n.dataset.door)).flatMap(n=>p.walk(n)).filter(n=>n.tag==='button'&&/^(Close|Pause) /.test(n.attrs['aria-label']||'')).map(n=>n.attrs['aria-label']),all=list();
  for(const label of all){const n=p.run('toasts').length;button(p,label).onclick();await wait(()=>p.run('toasts').length>n&&!button(p,label));if(!names(p).length)throw Error('a row went away')}
  const kept=names(p);p.run('openDoorLoad()');await wait(()=>!/Nothing comes in this way now/.test(see(p)));process.stdout.write(JSON.stringify({first,all,kept,left:list(),toasts:[...p.run('toasts')],end:see(p)})+'\n',()=>process.exit(0));   // a long answer: leave only once all of it is out
}
if(process.env.AIHUB_OPEN_HUB)realHub(process.env.AIHUB_OPEN_HUB,new Set(JSON.parse(process.env.AIHUB_OPEN_MINE))).catch(e=>{console.error(e);process.exit(1)});
else (async()=>{
  // nothing open: said plainly
  let p=start(base());await load(p);assert.equal(p.nodes['settings-open-doors'].hidden,false);assert.match(see(p),/^Nothing is open to the outside\./);assert.match(see(p),/show here as soon as/);assert(!button(p,'Close every link and page'));
  // what a row says
  const a=door({name:'Ann',marks:['gone','unused','noend'],ends:null}),b=door({name:'Bob <b>',last:now-60}),k=door({id:'key:1',kind:'key',kind_name:"Computer's key",group:'key',name:'Laptop',project:'',project_name:'',go:{view:'connections'},close:{op:'tokens_revoke',args:{id:'1'},says:'It can no longer reach the hub.'}});
  const s=door({id:'chat_account:1',kind:'chat_account',kind_name:'Linked chat account',group:'service',name:'maya',state:'switch',why:'Slack is off',last_known:false,close:undefined,go:{tab:'integrations',panel:'integrations-chat'}});
  p=start(base([a,b,s,k],{hidden:1,unread:['event webhooks'],sends:[{kind:'Event webhook',name:'Log',to:'log.example',last:null,state:'fails',why:'401',project:'',project_name:'',go:{}}]}));await load(p);const text=see(p);
  assert.match(text,/^2 ways in for people and services outside, and 1 key of computers and connected apps\. One deserves a look\./);assert.match(text,/could not read: event webhooks/);assert.match(text,/1 more is in projects or settings you may not open/);
  assert.match(text,/Opened by someone who left \| Not used for 30 days \| No end date/);assert.match(text,/never used · no end/);assert.match(text,/last used ago · ends day/);assert.match(text,/Closed by its switch: Slack is off\./);assert.match(text,/last use not recorded/);assert.match(text,/Bob <b>/);
  assert.match(text,/The hub sends to \(1\).*These let nobody in/s);assert.match(text,/does not get through/);assert(!button(p,'Close maya'));button(p,'Open where maya is set').onclick();assert.deepEqual([...p.run('opened')[0]],['integrations','integrations-chat']);
  // Close asks, says what stops, calls the door's own operation; no is no; the row stays at its place and says closed
  p.run('answer=async()=>false');button(p,'Close Ann').onclick();await settle();assert.equal(sent(p,'share_link_off').length,0);assert.equal(p.run('asked').at(-1).text,'It opens nothing from now on.');
  p.run('answer=async()=>true');p.set(base([b,s,k]));button(p,'Close Ann').onclick();await settle();assert.deepEqual(sent(p,'share_link_off'),[{id:'Ann'}]);assert.deepEqual(names(p).slice(0,2),['Ann','Bob <b>']);assert.match(see(p),/Closed\. Nothing comes in this way now\./);assert(!button(p,'Close Ann'));assert(button(p,'Close Bob <b>'));
  // a new one goes below, and what was closed goes when the page is read again on purpose
  p.set(base([door({name:'Zoe'}),b,s,k]));button(p,'Close Laptop').onclick();await settle();assert.deepEqual(names(p).slice(0,3),['Ann','Bob <b>','Zoe']);button(p,'Look again').onclick();await settle();assert.deepEqual(names(p).slice(0,2),['Zoe','Bob <b>']);
  // an operation that fails closes nothing
  p.run(`auto=op=>{if(op==='share_link_off')throw Error('No');}`);button(p,'Close Zoe').onclick();await settle();assert(button(p,'Close Zoe'));assert.doesNotMatch(see(p),/Nothing comes in/);
  // every page at once: the count, and what the switch does later
  p.set(base([a,b],{pages:{share:2,progress:1}}));await load(p);button(p,'Close every link and page').onclick();await settle();assert.match(p.run('asked').at(-1).text,/^2 share links and 1 progress page stop at once\..*each opens again/);assert.deepEqual(sent(p,'share_links_hub_set'),[{on:false}]);
  // an answer that comes late does not take the place of a newer one
  p=start(base());p.run('auto=()=>undefined;openDoorLoad();openDoorLoad()');await settle();p.run(`held.open_doors[1].y(${JSON.stringify(base([b]))})`);await settle();p.run(`held.open_doors[0].y(${JSON.stringify(base())})`);await settle();assert.deepEqual(names(p),['Bob <b>']);
  // it cannot be read: said, with Retry; an older hub, or a role that may not: no panel
  p=start(base());p.run("auto=()=>{throw Error('The hub is busy')};openDoorLoad()");await settle();assert.equal(p.nodes['settings-open-doors'].hidden,false);assert.match(p.flat('settings-open-doors'),/Couldn't load what is open: The hub is busy/);
  p=start(base(),"function portalMay(){return false}");await load(p);assert.equal(p.nodes['settings-open-doors'].hidden,true);assert.equal(sent(p,'open_doors').length,0);
  // Status: a figure only while something is open
  const tile=async(p,still='()=>true')=>{p.run(`openDoorTile(window.grid=window.grid||el('div'),1,${still})`);await settle();return p.flat(p.run('grid'))};
  p=start({open:0,keys:4,look:1});assert.equal(await tile(p),'');p.set({open:3,keys:1,look:1});assert.equal(await tile(p,'()=>false'),'');assert.match(await tile(p),/3 \| open to the outside \| 1 to look at/);assert.equal(p.run('openDoorLook({look:9,look_keys:8})'),'1 and 8 keys to look at');assert.equal(p.run('openDoorLook({look:1,look_keys:1})'),'1 key to look at');assert.equal(p.run('openDoorLook({look:0,look_keys:0})'),'');await tile(p);assert.equal(p.run('grid').children.length,1);assert.deepEqual(sent(p,'open_doors').at(-1),{brief:true});
  // it is the first page of Security, and Find a setting leads there
  const page=fs.readFileSync(path.join(__dirname,'..','static/js/settings-page.js'),'utf8');assert.match(page,/security:\[\['open','Open to the outside'\],/);assert(page.indexOf('openDoorBuild();')<page.indexOf("access.id='security-access'"));
  console.log('open-doors.js: ok');
})().catch(e=>{console.error(e);process.exit(1)});
