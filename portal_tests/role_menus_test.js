// node portal_tests/role_menus_test.js (hub_tests/portal_data_cases.py runs it)
// Hub 1.231.0: a menu that changes what a person, a group or a key may do asks first, names who and where, and goes back to what it was when
// you say no or the hub refuses. The menus that change no access only go back on a refusal.
const assert=require('node:assert/strict');
const {env,settle}=require('./portal_data_env.js');
(async()=>{
  const ids={'pane-settings':'div','settings-pane-people':'div','security-access':'div'};
  for(const i of ['window-open','window-close','window-state','connector-url'])ids[i]='button';for(const i of ['tokens','connectors'])ids[i]='div';
  const p=env(['js/people.js','js/groups.js'],{pre:`var window=globalThis;window.__AIHUB_BUNDLED=true;current={id:'P1',name:'Alpha'}`,ids});
  const src=require('node:fs').readFileSync(__dirname+'/../static/js/connections.js','utf8');p.run(src.slice(src.indexOf('async function restrictAsk('),src.indexOf('function windowText(')));p.run(src.slice(src.indexOf('function choiceSelect('),src.indexOf('function accessPanel(')));
  p.run(`auto=()=>({});var refuse=false,peopleLoad=async()=>{},peopleMembersRender=async()=>{},groupsRender=async()=>{};{const f=api;api=async(op,a)=>{const r=await f(op,a);if(refuse)throw Error('Refused by the hub');return r}}`);
  const menus=root=>p.walk(root).filter(n=>n.tag==='select'),sent=()=>JSON.parse(p.run('JSON.stringify(calls)')),reset=()=>p.run('calls.length=asked.length=toasts.length=0');
  const pick=async(m,v)=>{m.value=v;m.onchange();await settle()};
  // One menu, all four outcomes. words: what the question must say; op: what is sent.
  const check=async(m,from,to,words,op)=>{
    reset();p.run('refuse=false;answer=async()=>false');await pick(m,to);
    const q=p.run('asked[0]');assert(q,'it asks: '+op);for(const w of words)assert((q.title+' '+q.text).includes(w),`${op}: "${q.title} ${q.text}" says ${w}`);assert(q.yes&&!/^(yes|ok)$/i.test(q.yes));
    assert.equal(m.value,from,'No puts it back');assert.equal(sent().length,0);
    reset();p.run('refuse=true;answer=async()=>true');await pick(m,to);
    assert.equal(sent()[0][0],op);assert.equal(m.value,from,'a refusal puts it back');assert.deepEqual([...p.run('toasts')],['Refused by the hub']);assert.equal(m.disabled,false);
    reset();p.run('refuse=false');await pick(m,to);assert.equal(sent().length,1);assert.equal(m.value,to);return sent()[0][1];
  };
  p.run(`var U={id:'u1',name:'Sam',role:'viewer',projects:[],keys:[],groups:[]}`);
  const hub=menus(p.run('peopleRow(U,null)'))[0];
  assert.deepEqual(await check(hub,'viewer','maintainer',['Sam','on this hub','viewer','maintainer','gets more'],'person_set'),{id:'u1',role:'maintainer'});
  await check(hub,'maintainer','member',['loses some','from maintainer to member'],'person_set');   // and down, from where it is now
  const mem=menus(p.run(`peopleMemberRow({user:'u1',name:'Sam',role:'member',effective:'member'},'P1')`))[0];
  assert.deepEqual(await check(mem,'member','viewer',['Sam','in this project','only read'],'project_member_set'),{project_id:'P1',user:'u1',role:'viewer'});
  const G=`{id:'g1',name:'Design',members:[{user:'u2',name:'Kim'}],projects:[{project:'P1',name:'Alpha',role:'member'}]}`;
  const [add,out,proj]=menus(p.run(`groupsRow(${G},[U],[{id:'P2',name:'Beta'},{id:'P1',name:'Alpha'}],null)`));
  assert.deepEqual(await check(add,'','u1',['Sam','Design','Alpha (member)'],'group_member_set'),{id:'g1',user:'u1'});
  assert.deepEqual(await check(out,'','u2',['Kim','Design'],'group_member_set'),{id:'g1',user:'u2',member:false});
  assert.deepEqual(await check(proj,'','P2',['Design','Beta','member','one person'],'group_project_set'),{id:'g1',project_id:'P2',role:'member'});
  // A group with no projects gives nobody anything yet: no question.
  const quiet=menus(p.run(`groupsRow({id:'g2',name:'New',members:[],projects:[]},[U],[],null)`))[0];reset();await pick(quiet,'u1');assert.equal(p.run('asked.length'),0);assert.equal(sent().length,1);
  p.run(`peopleMembersPanel();groupsProjectRender({groups:[{id:'g1',name:'Design',role:'viewer',members:3}],all_groups:[]},'P1')`);
  await check(menus(p.nodes['project-groups'])[0],'viewer','maintainer',['Design','3 people','from viewer to maintainer'],'group_project_set');
  // Other menus: no question, but a refused choice goes back.
  p.run(`var got=[],m=choiceSelect([['a','A'],['b','B']],'a',async v=>{got.push(v);if(refuse)throw Error('Refused')})`);const m=p.run('m');m.value='a';
  reset();p.run('refuse=true');await pick(m,'b');assert.equal(m.value,'a');p.run('refuse=false');await pick(m,'b');p.run('refuse=true');await pick(m,'a');assert.equal(m.value,'b');assert.equal(p.run('asked.length'),0);
  // Saved, but the list could not be read again: the menu keeps what the hub now holds (it went back before).
  p.run(`var after=0,m2=el('select');for(const v of ['a','b']){const o=el('option',v);o.value=v;m2.append(o)}m2.value='a';choiceAsk(m2,{save:async()=>async()=>{after++;throw Error('No answer')}})`);
  const m2=p.run('m2');reset();await pick(m2,'b');assert.equal(m2.value,'b');assert.equal(p.run('after'),1);assert.deepEqual([...p.run('toasts')],['No answer']);assert.equal(m2.disabled,false);
  // Limit a key to its granted projects, or let it into all: both ask.
  p.run(`refuse=false;answer=async()=>false`);reset();assert.equal(await p.run(`restrictAsk('Laptop',false)`),false);assert.equal(await p.run(`restrictAsk('Laptop',true)`),false);
  assert.match(p.run('asked[0].title'),/Limit Laptop to granted projects/);assert.match(p.run('asked[1].title'),/Let Laptop open all projects/);
  assert.equal((src.match(/if\(!await restrictAsk\(/g)||[]).length,2,'the computer\'s and the app\'s button');
  console.log('role menus: ok');
})().catch(e=>{console.error(e);process.exit(1)});
