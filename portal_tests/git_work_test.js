// node portal_tests/git_work_test.js (hub_tests/git_work_cases.py runs it)
// Hub 1.245.0 (static/js/git-work.js, me-git-work.js): the switches and what each needs, Try it with choices not saved yet, a look that keeps them,
// what the last look found and why it failed, items with Start and Leave, picking by hand, a reader without controls, a late answer that never lands
// under another project, text and addresses from the forge as plain text, and a person's own page with its own calls.
const assert=require('node:assert/strict');
const {env,settle}=require('./portal_data_env.js');
const J=x=>JSON.stringify(x),S={issues:false,pick:'label',label:'agent',assignee:'',builds:false,tries:2,pulls:false,every:5,most:10,ask:false};
const got=(o={})=>({project:'A',project_name:'Alpha',linked:true,provider:'github',forge:'GitHub',repo:'octo/app',branch:'main',web:'',on:false,rests:'',why:'',error:'',looked:null,next_look:null,by:'',found:{},items:[],total:0,
  needs:{issues:['Issues: read'],builds:['Actions: read','Commit statuses: read'],pulls:['Pull requests: read']},ranges:{tries:[1,5],every:[2,120],most:[1,30]},mode:'single',ask_forced:false,offer:true,board_on:true,edit:true,...o,settings:{...S,...o.settings}});
const item=(o={})=>({id:'gw_1',kind:'issue',ref:'12',title:'Crash',url:'https://github.com/octo/app/issues/12',author:'dana',state:'open',word:'At work',note:'',task:'bt_1',board:'todo',tries:0,updated:1,answer:'',...o});
const pre=`var opened=[];async function boardOpen(id){opened.push(id)}current={id:'A',selected_revision:1};`;
const start=(g,o={})=>{const p=env(['js/git-work.js'],{pre:pre+(o.pre||''),ids:{'git-work':'div'}});p.run(`var answers={git_work_get:${J(g)}};auto=op=>answers[op]&&JSON.parse(JSON.stringify(answers[op]))`);return p};
const inputs=(p,t)=>p.walk(p.nodes['git-work']).filter(n=>n.tag==='input'&&n.type===t);
const box=(p,t)=>p.walk(p.nodes['git-work']).filter(n=>n.tag==='label').find(l=>p.walk(l).some(x=>(x.textContent||'').includes(t))).children[0];
const calls=p=>JSON.parse(p.run('JSON.stringify(calls)'));
// The real hub over HTTP, from the Git link's own panel: try it, switch it on, look, see the item, pick another by hand, have a pull request reviewed.
async function realHub(url){
  const id=process.env.AIHUB_WORK_PROJECT,p=env(['js/git-link.js','js/git-work.js'],{pre:pre.replace("id:'A'",'id:'+J(id)),ids:{'git-link':'div','git-link-panel':'article'}}),wait=ms=>new Promise(y=>setTimeout(y,ms)),node=()=>p.document.getElementById('git-work');
  p.env.api=async(op,args={})=>{const r=await fetch(url+'/api/rpc',{method:'POST',headers:{Authorization:'Bearer web-secret','X-AI-Request':'1',Origin:'https://hub.test','Content-Type':'application/json'},body:JSON.stringify({op,args})}),b=await r.json();if(!r.ok)throw Error(b.error);return b};
  const text=()=>node()?p.flat(node()):'',button=t=>p.walk(node()).find(n=>n.tag==='button'&&n.textContent===t);
  const until=async(what,ok)=>{for(let i=0;i<300;i++){if(ok())return;await wait(50)}throw Error('waited too long for '+what+': '+text()+' '+p.run('JSON.stringify(toasts)'))};
  p.run('renderGitLink()');await until('the part',()=>node()&&!node().hidden&&/Off until/.test(text()));
  const tick=(t,v)=>{const l=p.walk(node()).filter(n=>n.tag==='label').find(l=>l.children[0]&&l.children[0].type==='checkbox'&&p.walk(l).some(x=>(x.textContent||'').includes(t))).children[0];l.checked=v;if(l.onchange)l.onchange()};
  tick('Issues',true);tick('Failed checks',true);button('Try it').onclick();await until('the try-out',()=>/2 things would become work now/.test(text()));
  button('Save').onclick();await until('saved',()=>!!button('Look now'));button('Look now').onclick();await until('the items',()=>/Issue #101/.test(text())&&/Checks on main/.test(text()));const first=text();
  button('Show open issues').onclick();await until('the list',()=>/#102/.test(text()));p.walk(node()).filter(n=>n.tag==='button'&&n.textContent==='Put on the board').find(b=>!b.disabled).onclick();await until('the second issue',()=>/Issue #102/.test(text()));
  button('Show open pull requests').onclick();await until('the requests',()=>/#1\b/.test(text())&&!!button('Ask for a review'));button('Ask for a review').onclick();await until('the review',()=>/Review of pull request #1/.test(text()));
  console.log(JSON.stringify({first,all:text()}));process.exit(0);
}
(async()=>{
  if(process.env.AIHUB_WORK_HUB)return realHub(process.env.AIHUB_WORK_HUB);
  { // off at first; trying sends what is in the form; saving
    const p=start(got());p.run('renderGitWork()');await settle();let t=p.flat('git-work');
    assert.equal(p.nodes['git-work'].hidden,false);assert.match(t,/Off until you switch a part on/);assert.match(t,/writes no comment, label or status/);assert.match(t,/and you said yes to sending it/);assert.match(t,/Issues: Issues: read/);
    assert(inputs(p,'checkbox').every(i=>!i.checked));assert(!p.button('git-work','Look now'));
    const on=box(p,'Issues');on.checked=true;on.onchange();
    p.run(`answers.git_work_try=${J({rows:[{kind:'issue',ref:'12',title:'<b>Crash</b>',url:'javascript:alert(1)',author:'x',would:true,why:''},{kind:'issue',ref:'13',title:'Two',url:'https://github.com/x',author:'x',would:false,why:'10 issues are at work already'}],total:2,would:1,lacks:{issues:['Issues: read']},notes:['Checks on main: they pass'],ask:true})}`);
    p.button('git-work','Try it').onclick();await settle();t=p.flat('git-work');
    assert.deepEqual(calls(p).pop(),['git_work_try',{project_id:'A',settings:{issues:true,pick:'label',label:'agent',assignee:'',builds:false,tries:2,pulls:false,ask:false,every:5,most:10}}]);
    assert.match(t,/1 thing would become work now/);assert.match(t,/Each would wait for a yes/);assert.match(t,/<b>Crash<\/b>/);assert.match(t,/not now: 10 issues/);assert.match(t,/lacks: Issues: read/);
    assert(!p.walk(p.nodes['git-work']).some(n=>n.tag==='a'&&/^javascript/.test(n.href||'')));
    p.run(`answers.git_work_set=${J(got({on:true,settings:{issues:true}}))}`);p.button('git-work','Save').onclick();await settle();
    assert.equal(calls(p).pop()[0],'git_work_set');assert.match(p.run('toasts.pop()'),/^Saved\. The hub looks/);assert(p.button('git-work','Look now'));assert.equal(box(p,'Issues').checked,true);
  }
  { // what was found, items and their buttons; a look keeps what is not saved
    const g=got({on:true,looked:1,settings:{issues:true,builds:true,pulls:true},total:80,error:'GitHub refused',found:{issues:{count:3,waits:1,more:true},builds:{rows:[{ref:'main',state:'failed',why:'Its fix waits'}]},pulls:{error:'the token lacks a permission'}},
      items:[item(),item({id:'gw_2',ref:'13',board:'yes',word:'Waits for a yes'}),item({id:'gw_3',kind:'build',ref:'main',title:'unit',word:'Needs you',board:'needs_you',note:'failed again',tries:2,url:''}),item({id:'gw_4',kind:'review',ref:'9',word:'Done',board:'done',answer:'Good to merge.'})]});
    const p=start(g);p.run('renderGitWork()');await settle();const t=p.flat('git-work');
    for(const r of [/The last look failed\. GitHub refused/,/3 open ones that fit, 1 wait their turn/,/narrower label/,/main: failed\. Its fix waits/,/Pull requests of the hub: the last look failed/,/Checks on main/,/failed again/,/2 tries/,/Good to merge/,/The newest 4 of 80/])assert.match(t,r);
    assert.equal(p.walk(p.nodes['git-work']).filter(n=>n.tag==='button'&&n.textContent==='Start it').length,1);
    p.button('git-work','Start it').onclick();p.run('answers.git_work_item_set={}');await settle();
    p.run('answers.git_work_item_set={}');p.button('git-work','Start it').onclick();await settle();assert(J(calls(p)).includes(J(['git_work_item_set',{project_id:'A',id:'gw_2',action:'start'}])));
    p.button('git-work','Open on the board').onclick();await settle();assert.equal(p.run('opened[0]'),'bt_1');
    const every=inputs(p,'number')[1];every.value='30';p.run(`answers.git_work_look=${J({...g,error:''})}`);p.button('git-work','Look now').onclick();await settle();assert.equal(inputs(p,'number')[1].value,'30');
  }
  { // by hand
    const p=start(got());p.run('renderGitWork()');await settle();
    p.run(`answers.git_work_list=${J({what:'issues',repo:'octo/app',forge:'GitHub',more:true,rows:[{ref:'5',title:'Five',url:'',author:'a',labels:['bug'],can:true,why:''},{ref:'6',title:'Six',url:'',author:'a',labels:[],can:false,why:'At work already'}]})}`);
    p.button('git-work','Show open issues').onclick();await settle();assert.match(p.flat('git-work'),/Only the first ones are listed/);
    const put=p.walk(p.nodes['git-work']).filter(n=>n.tag==='button'&&n.textContent==='Put on the board');assert.deepEqual(put.map(b=>!!b.disabled),[false,true]);
    p.run('answers.git_work_take={}');put[0].onclick();await settle();assert(J(calls(p)).includes(J(['git_work_take',{project_id:'A',what:'issue',number:5}])));
  }
  { // a team's rule holds; a reader has no controls; not linked or an older hub shows nothing; a late answer
    let p=start(got({ask_forced:true,mode:'multi'}));p.run('renderGitWork()');await settle();const ask=box(p,'Wait for a yes');assert(ask.checked&&ask.disabled);
    p=start(got({on:true}),{pre:`var portalMay=op=>op==='git_work_get';`});p.run('renderGitWork()');await settle();assert(inputs(p,'checkbox').every(i=>i.disabled));assert(!p.walk(p.nodes['git-work']).some(n=>n.tag==='button'));
    p=start({project:'A',linked:false,settings:S});p.run('renderGitWork()');await settle();assert.equal(p.nodes['git-work'].hidden,true);
    p=env(['js/git-work.js'],{pre,ids:{'git-work':'div'}});p.run('renderGitWork()');await settle();p.run(`current={id:'B',selected_revision:1};held.git_work_get[0].y(${J(got())})`);await settle();assert.equal(p.nodes['git-work'].children.length,0);
  }
  { // a person's own page
    const p=env(['js/git-work.js','js/me-git-work.js'],{ids:{'me-git-work-panel':'section','me-git-work-project':'select','me-git-work':'div'},pre:`var act=busyHandlerLike,when=()=>'then';function busyHandlerLike(b,fn){return async()=>{await fn()}}
      var answers={me_git_work:${J({projects:[{id:'A',name:'Alpha'},{id:'B',name:'Beta'}],...got({on:true,items:[item()],edit:false})})}};auto=op=>answers[op]&&JSON.parse(JSON.stringify(answers[op]));`});
    await settle();assert.equal(p.nodes['me-git-work-panel'].hidden,false);assert(!p.button('me-git-work','Save'));
    p.run(`answers.me_git_work.edit=true;answers.me_git_work_set=answers.me_git_work`);p.nodes['me-git-work-project'].onchange({target:{value:'A'}});await settle();p.button('me-git-work','Save').onclick();await settle();assert(calls(p).some(c=>c[0]==='me_git_work_set'&&c[1].project_id==='A'));
    p.run(`answers.me_git_work={projects:[],project:'',linked:false}`);p.nodes['me-git-work-project'].onchange({target:{value:'B'}});await settle();assert.equal(p.nodes['me-git-work-panel'].hidden,true);
  }
  console.log('git_work_test: ok');
})().catch(e=>{console.error(e);process.exit(1)});
