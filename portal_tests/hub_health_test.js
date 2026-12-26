// node portal_tests/hub_health_test.js <hub address> <json> (hub_tests/hub_health_cases.py runs it, against its own local hub: a Git link that fails and a
// computer with an older client). Hub 1.248.0: What is wrong on Status (static/js/hub-health.js) asking that hub over /api/rpc as the page does, then with
// answers held back: a late one never undoes a "Fixed", the keyboard's place stays, a role without the buttons, and nothing wrong.
const assert=require('node:assert/strict');
const {env,settle}=require('./portal_data_env.js');
const [,,url,json]=process.argv,at=JSON.parse(json||'{}'),J=JSON.stringify;
const make=pre=>{
  const p=env([],{pre:`currentView='status';function timeEl(t){return el('time','a time')}function fmtDateTime(){return 'a date'}var asked=[],answer=async()=>7;async function askChoice(o){asked.push(o);return answer(o)}window=globalThis;hubHealthNoStart=true;${pre||''}`,ids:{'hub-health':'section','status-tab':'button'}});
  p.nodes['hub-health'].hidden=true;const at=p.nodes['hub-health'];at.querySelectorAll=s=>p.walk(at).slice(1).filter(n=>n.tag!=='#text'&&n.matches(s));
  p.document.querySelectorAll=s=>p.walk(p.html).slice(1).filter(n=>n.tag!=='#text'&&n.matches(s));
  p.document.createTextNode=t=>{const n=p.document.createElement('#text');n.textContent=t;return n};
  p.load('js/hub-health.js');return p;
};
const flat=(p,n)=>p.walk(n).map(x=>x.children.length&&!x.textContent?'':x.textContent).filter(Boolean).join(' ').replace(/\s+/g,' ');
const line=(p,id)=>p.walk(p.nodes['hub-health']).find(n=>n.dataset&&n.dataset.hhLine===id),by=(p,key)=>p.walk(p.nodes['hub-health']).find(n=>n.dataset&&n.dataset.hh===key);
const problem=(id,o={})=>({id,level:'warn',title:'Title '+id,means:'Means.',since:5,detail:'',steps:'',project:null,computer:null,fix:{key:'git',label:'Try again',does:'Looks now.',fresh:false},open:null,asked:null,...o});
const view=(problems,o={})=>({checked:Date.now()/1000,count:30,red:problems.filter(p=>p.level==='error').length,problems,asked:[],fixed:[],left:[],fine:[{id:'webhooks',name:'Webhooks',checked:5}],...o});
(async()=>{
  { // against the hub
    const p=make();let busy=0;
    const ask=async(op,args={})=>{const r=await fetch(url+'/api/rpc',{method:'POST',headers:{'Content-Type':'application/json','X-AI-Request':'1',Authorization:'Bearer web-secret',Origin:'https://hub.test'},body:J({op,args})}),d=await r.json();if(!r.ok)throw Error(d.error||'HTTP '+r.status);return d};
    p.run('window').hubAsk=async(op,a)=>{busy++;try{return await ask(op,a)}finally{busy--}};p.run('api=(op,a)=>{calls.push([op,a]);return hubAsk(op,JSON.parse(JSON.stringify(a||{})))}');
    const tick=async()=>{for(let still=0;still<3;){await settle();await new Promise(r=>setTimeout(r,5));still=busy?0:still+1}},box=p.nodes['hub-health'];
    p.run('hubHealthRefresh(true)');await tick();const git='git-link:'+at.project,pc='client-old:'+at.computer;
    let t=flat(p,box);assert.equal(box.hidden,false);assert.match(t,/What is wrong/);assert.match(t,/things need a look\. 33 things checked/);assert.match(flat(p,line(p,git)),/Worth a look: The Git link of .* fails Saves do not reach .* The repository was not found/);
    assert.match(flat(p,line(p,pc)),new RegExp(at.name+' has an older AI Hub client'));assert.match(t,/Checked, and fine \(\d+\)/);assert.match(t,/Webhooks/);
    assert.equal(by(p,'open:'+git).href,`#project/${at.project}/settings`);
    by(p,'fix:'+pc).onclick({});await tick();t=flat(p,line(p,pc));assert.match(t,new RegExp(`Asked ${at.name} to update\\. Waiting for it\\.`));assert(!by(p,'fix:'+pc),'no second press while it waits');assert.match(p.run('toasts').join(),/Waiting for it/);
    assert.deepEqual([...p.run('calls')].filter(c=>c[0]==='hub_health_fix').map(c=>J(c[1])),[J({id:pc})],'only the id is sent');assert(p.run('hubHealth.timer'),'it looks again by itself');
    by(p,'leave:'+git).onclick({});await tick();assert(!line(p,git));assert.match(flat(p,box),/Left for now \(1\) .*Git link/);assert.match(p.run('asked[0].text'),/sooner if it gets worse/);
    by(p,'back:'+git).onclick({});await tick();assert(line(p,git));p.run('answer=async()=>null');by(p,'leave:'+git).onclick({});await tick();assert(line(p,git),'a cancelled choice leaves it');
  }
  { // answers held back
    const p=make(`var agains=[];async function statusAgain(k){agains.push(k)}`),box=p.nodes['hub-health'];
    p.run('hubHealthRefresh()');p.run('held.hub_health').shift().y(view([problem('a',{level:'error'}),problem('b',{detail:'<b>x</b>'})]));await settle();
    assert.match(flat(p,box),/Can lose work: Title a/);assert.match(flat(p,line(p,'a')),/Means\. It began a time \./);assert(p.walk(box).some(n=>n.textContent==='<b>x</b>'));
    { // 1.287.0: what to do stands on the line, the rest opens under Why and stays open; what can lose work says what it means at once
      const q=make(),two=[problem('w',{steps:'Turn it on.',detail:'Last here Monday'}),problem('e',{level:'error',steps:'Free some room.'})];q.run('hubHealthRefresh()');q.run('held.hub_health').shift().y(view(two));await settle();
      const why=()=>q.walk(line(q,'w')).find(n=>n.tag==='details');assert.match(flat(q,why()),/^Why Means\. It began a time \. Last here Monday$/);assert.match(flat(q,line(q,'w')),/Title w Turn it on\. Why/);
      assert(!q.walk(line(q,'e')).some(n=>n.tag==='details'));assert.match(flat(q,line(q,'e')),/Means\. It began a time \. Free some room\./);
      why().open=true;q.run('hubHealthRefresh()');q.run('held.hub_health').shift().y(view(two));await settle();assert.equal(why().open,true);
    }
    const n=p.walk(p.nodes['status-tab']).find(x=>x.classList.contains('nav-count'));assert.equal(flat(p,n),'1 , 1 problem that can lose work');
    const fix=by(p,'fix:a');fix.focus();p.run('hubHealthRefresh()');const late=p.run('held.hub_health').shift();   // a look is on its way
    fix.onclick({});await settle();assert.equal(by(p,'fix:a').disabled,true);assert.match(flat(p,by(p,'fix:a')),/Working on it/);
    p.run('held.hub_health_fix').shift().y({state:'fixed',text:'Fixed.',health:view([problem('b')],{fixed:[{id:'a',title:'Title a',at:9}]})});await settle();
    assert.match(flat(p,line(p,'a')),/Fixed: Title a Fixed ago/);late.y(view([problem('a',{level:'error'}),problem('b')]));await settle();assert.match(flat(p,line(p,'a')),/^Fixed/,'the older look changes nothing');
    assert.equal(p.document.activeElement.dataset.hhLine,'b','the keyboard goes on to the next line');assert(!p.walk(p.nodes['status-tab']).some(x=>x.classList.contains('nav-count')));assert.deepEqual([...p.run('agains')],[true]);
    const kept=by(p,'fix:b');kept.focus();p.run('hubHealthRefresh()');p.run('held.hub_health').shift().y(view([problem('c'),problem('b')]));await settle();assert.equal(p.document.activeElement.dataset.hh,'fix:b','the same button, drawn again');
    by(p,'fix:c').onclick({});await settle();p.run('held.hub_health_fix').shift().y({state:'wrong',text:'Still wrong: No answer',health:view([problem('c',{asked:{at:5,text:'Still wrong: No answer',wrong:true}}),problem('b')])});await settle();
    assert.match(flat(p,line(p,'c')),/Still wrong: No answer/);assert(by(p,'fix:c'),'and it can be pressed again');by(p,'fix:c').onclick({});await settle();p.run('held.hub_health_fix').shift().n(Error('no'));await settle();assert.equal(by(p,'fix:c').disabled,false);
    p.run('hubHealthRefresh()');p.run('held.hub_health').shift().n(Error('The hub is away'));await settle();assert(line(p,'c'),'what was shown stays');assert.match(flat(p,box),/said earlier.*The hub is away/);
    p.run('hubHealthRefresh()');p.run('held.hub_health').shift().y(view([]));await settle();assert.match(flat(p,box),/Everything looks fine\. 30 things checked ago\./);
    p.run('currentView="home";var fresh=0;hubHealthShow()');assert.equal(p.document.activeElement.id,'hub-health-h');
  }
  { // who only reads, and a first answer that never comes
    const p=make(`var portalMay=op=>op==='hub_health';`);p.run('hubHealthRefresh()');p.run('held.hub_health').shift().y(view([problem('a',{open:{to:'#projects',label:'Projects'}})],{left:[{id:'z',title:'Zed',level:'warn',until:9,by:'Ann (co-owner)'}]}));await settle();
    assert(!by(p,'fix:a')&&!by(p,'leave:a')&&!by(p,'back:z'));assert(by(p,'open:a'));assert.match(flat(p,p.nodes['hub-health']),/Until a date, by Ann/);
    const q=make();q.run('hubHealthRefresh()');q.run('held.hub_health').shift().n(Error('No'));await settle();assert.match(flat(q,q.nodes['hub-health']),/could not say what is wrong: No/);q.button('hub-health','Try again').onclick({});await settle();q.run('held.hub_health').shift().y(view([]));await settle();assert.match(flat(q,q.nodes['hub-health']),/looks fine/);
  }
  console.log('hub health: ok');
  process.exit(0);
})().catch(e=>{console.error(e);process.exit(1)});
