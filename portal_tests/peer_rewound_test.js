// node portal_tests/peer_rewound_test.js (hub_tests/links_cases.py runs it)
// Hub 1.237.0 (static/js/peer-hubs.js): when the other hub was restored from a backup, the linked project's panel says so, lists the files and
// offers this hub's version or theirs, each after a question; a reader sees no buttons, and a link that may not send offers only theirs. And the Git link's panel says which files stay in Git because of their names.
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const {nodes,mk,walk,text}=require('./stand_in_dom.js')();
const calls=[],said=[],asked=[];let yes=true,link,may=true,answer={};
const box=mk('div');box.id='peer-hubs';const panel=mk('article');panel.id='peer-hubs-panel';
const el=(t,x,c)=>mk(t,x,c);
const env={el,$:id=>nodes[id]||null,current:{id:'p1'},document:{createElement:t=>mk(t)},Promise,Object,Number,String,
  portalMay:op=>op==='peer_link_get'||may,portalWho:async()=>null,ago:()=>'just now',notice:(t,bad)=>said.push([t,!!bad]),run:f=>f,
  askYesNo:async q=>{asked.push(q);return yes},busyHandler:(b,f)=>f,
  api:async(op,args)=>{calls.push([op,args]);return op==='peer_link_get'?link:answer}};
vm.createContext(env);vm.runInContext(fs.readFileSync(__dirname+'/../static/js/peer-hubs.js','utf8'),env);
const show=async()=>{for(const k of Object.keys(nodes))if(!['peer-hubs','peer-hubs-panel'].includes(k))delete nodes[k];await vm.runInContext('renderPeerHubs()',env)};
const base={linked:true,name:'Office hub',url:'https://office.example/ai',remote:'r1',remote_name:'Shared',state:'paused',why:'rewound',can_send:true,received:1,sent:1,
  conflicts:[],shares:[],settings:{direction:'both',incoming:'apply',on_conflict:'pause',exclude:[],poll:60},choices:{poll:[30,3600]}};
const back={kind:'older',seen:7,rev:4,files:[['app.py','different there'],['new.py','not there any more'],['old.py','deleted here']],count:3,mine:true,theirs:true};
(async()=>{
  link={...base,rewound:back};await show();
  let t=text(box);assert.match(t,/paused: the other hub went back to an older version/);assert.match(t,/at revision 4, and this hub had already seen its revision 7/);
  assert.match(t,/app\.py \(different there\)/);assert.match(t,/new\.py \(not there any more\)/);assert.equal(nodes['peer-pause'].textContent,'Look again');
  assert.equal(nodes['peer-back-mine'].textContent,'Send our newer version');assert.equal(nodes['peer-back-theirs'].textContent,'Take their version');
  assert.match(t,/old\.py \(deleted here\)/);assert.doesNotMatch(t,/they stay there/);
  await nodes['peer-back-mine'].onclick();assert.match(asked[0].text,/files deleted here are removed there too\. Files that are only there stay/);asked.length=0;
  link={...base,rewound:{...back,files:[...back.files,['own.txt','only there']],count:4}};await show();assert.match(text(box),/Files that are only there are Office hub's own: they stay there, whichever you choose/);link={...base,rewound:back};await show();
  yes=false;calls.length=0;await nodes['peer-back-theirs'].onclick();assert.equal(calls.length,0,'nothing without a yes');assert.match(asked[0].text,/stays in History/);
  yes=true;await nodes['peer-back-theirs'].onclick();assert.equal(JSON.stringify(calls[0]),JSON.stringify(['peer_link_resolve',{project_id:'p1',keep:'theirs'}]));
  answer={rewound:back};calls.length=0;said.length=0;await nodes['peer-back-mine'].onclick();assert.equal(calls[0][1].keep,'mine');assert.match(said[0][0],/changed since you looked/);
  said.length=0;await nodes['peer-pause'].onclick();assert.match(said[0][0],/still at an older version/);
  link={...base,rewound:{...back,kind:'other',mine:false,count:40,files:Array.from({length:30},(_,i)=>['f'+i,'different there'])}};await show();
  t=text(box);assert.match(t,/its revision 7 is not the save this hub had seen/);assert.match(t,/and 20 more/);assert(!nodes['peer-back-mine']);assert(nodes['peer-back-theirs']);
  may=false;await show();assert.match(text(box),/older version/);assert(!nodes['peer-back-theirs'],'a reader gets no buttons');
  may=true;link={...base,state:'on',why:'',rewound:null};await show();assert(!nodes['peer-rewound']);assert.equal(nodes['peer-pause'].textContent,'Pause');
  // The Git link's panel names what stays in Git: too large, or a name that differs from another only in capital letters.
  vm.runInContext(fs.readFileSync(__dirname+'/../static/js/git-link.js','utf8'),env);
  for(const f of ['gitRules','gitChecks','gitStage','gitSign'])env[f]=()=>'';
  const git={linked:true,provider:'github',repo:'o/r',branch:'main',web:'',state:'on',settings:{push:'save'},conflict_files:[],settled_files:[],requests:[],commits:[],checks:[],
    skipped:['big.bin','readme.md'],skipped_names:['readme.md']};
  const holder=mk('div');env.git=git;holder.append(...vm.runInContext("gitLinked(git,'p1',false)",env));t=text(holder);
  assert.match(t,/Left in Git \(too large for the hub\): big\.bin/);assert.match(t,/only in capital letters.*: readme\.md\. Rename one/);
  console.log('peer_rewound_test ok');
})().catch(e=>{console.error(e);process.exit(1)});
