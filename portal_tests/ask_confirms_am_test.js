// node portal_tests/ask_confirms_am_test.js
// Hub 1.226.0 (step 2 of the in-portal questions, files alerts.js to meaning.js): the browser's own confirm() boxes are the portal's
// askYesNo (static/js/ask.js). A handful of the converted places are cut out of their scripts and run with stand-in yes and no answers:
// a "no" changes nothing, a "yes" does what the old box did, what the page showed is read before the question (which no longer blocks the
// page), and each question has a heading, a yes button named for the act and the risky look where it removes or revokes. Two guards over
// the thirty scripts: none calls the browser's confirm() any more, and each still parses (an await outside an async function does not).
const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm'),assert=require('node:assert/strict');
const root=path.join(__dirname,'..'),read=f=>fs.readFileSync(path.join(root,f),'utf8');
const same=(a,b,why)=>assert.deepEqual(JSON.parse(JSON.stringify(a)),JSON.parse(JSON.stringify(b)),why);
const cut=(file,from,to)=>{const s=read(file),a=s.indexOf(from);assert(a>=0,file+' has '+from);const b=to?s.indexOf(to,a+from.length):-1;assert(!to||b>=0,file+' has '+to);return s.slice(a,b<0?undefined:b)};
const FILES=['static/alerts.js','static/clashes.js',...['actions','admin-api','admins','agent-keys','allow-link','approvals','connections','data-rules','deploy-targets','deps','encryption',
  'file-editor','git-link','groups','guardrails','handoffs','history','integrations','key-hygiene','lessons','marketplace','me-alerts','me-allow','me-chat','me-conversations','me-usage','me',
  'meaning'].map(n=>'static/js/'+n+'.js')];
// A stand-in element: enough for the rows these scripts build.
function mk(tag,text,cls){
  const n={tag,textContent:text===undefined?'':String(text),className:cls||'',children:[],attrs:{},hidden:false,
    append(...xs){n.children.push(...xs)},setAttribute(k,v){n.attrs[k]=String(v)},replaceChildren(...xs){n.children=xs},
    all(){return n.children.flatMap(c=>c&&typeof c==='object'?[c,...(c.all?c.all():[])]:[])}};
  return n;
}
// The answers a test gives, in order; every question asked is kept so its words can be checked.
function asker(){
  const a={asked:[],answers:[],askYesNo:async o=>{a.asked.push(o);assert(a.answers.length,'a question nobody expected: '+JSON.stringify(o));return a.answers.shift()}};
  return a;
}
const needsWords=q=>{assert(q&&typeof q==='object','the question is an object');assert(q.title&&/\?$/.test(q.title),'a heading that asks: '+q.title);assert(q.yes&&q.yes.split(' ').length<=3&&!/^(yes|ok)$/i.test(q.yes),'a yes button named for the act: '+q.yes)};

async function keyHygiene(){
  const a=asker(),calls=[],said=[];let reloads=0,shown=null;
  const env={askYesNo:a.askYesNo,api:async(op,args)=>{calls.push([op,args]);return op==='keys_revoke_all'?(args.confirm?{revoked:3}:env.preview):{token:'aihub_new',label:'Laptop'}},
    notice:(t,bad)=>said.push([t,!!bad]),olderVersion:()=>false,keyHygieneShow:(token,text)=>{shown=[token,text]}};
  vm.createContext(env);
  vm.runInContext(cut('static/js/key-hygiene.js','async function keyHygieneReplace(','function keyHygieneShow('),env);
  vm.runInContext(cut('static/js/key-hygiene.js','async function keyHygieneRevokeAll(','function keyHygienePersonButton('),env);
  const reload=async()=>{reloads++},key={id:'k1',label:'Laptop',enrolled:true,info:{client:'aihub-1.83.0'}};
  // a computer that can replace its own key: yes lets it, and nothing else is asked
  a.answers=[true];await env.keyHygieneReplace(key,null,reload);
  same(calls,[['key_rotate',{id:'k1',mode:'ask'}]]);assert.equal(a.asked.length,1);needsWords(a.asked[0]);
  assert.equal(a.asked[0].no,'Make it here','the other way is the no button, as Cancel was');assert(a.asked[0].text.includes('Nobody sees the new key'));assert.equal(reloads,1);
  // no (or Escape) goes on to the second question; a no there makes nothing
  calls.length=0;a.asked.length=0;a.answers=[false,false];await env.keyHygieneReplace(key,null,reload);
  same(calls,[]);assert.equal(a.asked.length,2);needsWords(a.asked[1]);assert(a.asked[1].title.includes('Laptop')&&a.asked[1].text.includes('aihub.py setup --paste'));
  // no, then yes: the new key is made here and shown once
  a.asked.length=0;a.answers=[false,true];await env.keyHygieneReplace(key,null,reload);
  same(calls,[['key_rotate',{id:'k1',mode:'now'}]]);assert.equal(shown[0],'aihub_new');
  // a computer that cannot replace its own key is asked the second question only
  calls.length=0;a.asked.length=0;a.answers=[true];await env.keyHygieneReplace({id:'k2',label:'Old box',enrolled:false},null,reload);
  assert.equal(a.asked.length,1);assert.equal(a.asked[0].yes,'Make new key');same(calls,[['key_rotate',{id:'k2',mode:'now'}]]);
  // every key of a person: the hub's preview is the text, and only a yes revokes
  env.preview={count:3,computers:['Laptop','Desk'],apps:['Chat app'],portal:true,warnings:['Riley is the only maintainer of Shop site.']};
  calls.length=0;a.asked.length=0;a.answers=[false];let after=0;await env.keyHygieneRevokeAll('u1','Riley',async()=>{after++});
  same(calls,[['keys_revoke_all',{user:'u1',confirm:false}]],'a no revokes nothing');assert.equal(after,0);
  const q=a.asked[0];needsWords(q);assert.equal(q.title,'Revoke every key and app of Riley?');assert.equal(q.danger,true);assert.equal(q.yes,'Revoke all');
  for(const part of ['3 in all:','computers: Laptop, Desk','apps: Chat app','Riley is the only maintainer of Shop site.','They stop at once.'])assert(q.text.includes(part),'the text keeps: '+part);
  a.answers=[true];await env.keyHygieneRevokeAll('u1','Riley',async()=>{after++});
  same(calls.at(-1),['keys_revoke_all',{user:'u1',confirm:true}]);assert.equal(after,1);
  a.asked.length=0;env.preview={count:0,computers:[],apps:[],warnings:[]};await env.keyHygieneRevokeAll('','',null);assert.equal(a.asked.length,0,'nothing to revoke asks nothing');
}

async function adminRole(){
  const a=asker(),calls=[];let refuse=true;
  const env={askYesNo:a.askYesNo,adminsRoles:[['owner','Co-owner'],['auditor','Auditor']],notice(){},
    api:async(op,args)=>{calls.push(args);if(refuse&&!args.confirm)throw Error("Riley is the last co-owner who can sign in: afterwards only the hub's own account is an owner. Send confirm true to go ahead");return {}}};
  vm.createContext(env);vm.runInContext(cut('static/js/admins.js','async function adminsSetRole(','function adminsRow('),env);
  a.answers=[false];assert.equal(await env.adminsSetRole('u1','auditor','Riley'),false,'a no tells the caller, which puts the old role back');
  same(calls,[{user:'u1',role:'auditor'}]);
  const q=a.asked[0];needsWords(q);assert.equal(q.danger,true);
  assert.equal(q.text,"Riley is the last co-owner who can sign in: afterwards only the hub's own account is an owner.",'the hub\'s own words are the text');
  calls.length=0;a.answers=[true];assert.notEqual(await env.adminsSetRole('u1','','Riley'),false);
  same(calls,[{user:'u1',role:''},{user:'u1',role:'',confirm:true}]);
  refuse=false;calls.length=0;a.asked.length=0;await env.adminsSetRole('u2','auditor','Sam');assert.equal(a.asked.length,0,'no warning, no question');
  refuse=true;const boom=env.api;env.api=async()=>{throw Error('Only an owner may change admins.')};
  await assert.rejects(env.adminsSetRole('u2','auditor','Sam'),/Only an owner/);assert.equal(a.asked.length,0,'another refusal is not a question');env.api=boom;
}

async function offboard(){
  const a=asker(),calls=[],said=[];
  const plan={blocked:false,warnings:['Riley is the only maintainer of Shop site.'],plan:{computers:['Laptop'],apps:['Chat app'],portal_key:true,sessions:2,invites:0,handoffs:1,quick_tasks:0,admin_role:true}};
  const env={askYesNo:a.askYesNo,api:async(op,args)=>{calls.push(args);return args.confirm?{revoked:2,cancelled:1}:plan},notice:(t,bad)=>said.push([t,!!bad]),peopleRefreshWork(){}};
  vm.createContext(env);vm.runInContext(cut('static/js/groups.js','function groupsPlanText('),env);
  a.answers=[false];await env.groupsOffboard({id:'u1',name:'Riley'},null);same(calls,[{id:'u1'}],'a no offboards nobody');
  const q=a.asked[0];needsWords(q);assert.equal(q.title,'Offboard Riley?');assert.equal(q.yes,'Offboard');assert.equal(q.danger,true);
  assert(!q.text.startsWith('Offboard'),'the heading asks; the text is the plan');
  for(const part of ['- Disable them','- Revoke 2 keys (computers and apps): Laptop, Chat app','- End 2 sign-in sessions','- Take away their hub admin role','Kept: their projects, saves, memories and memberships.','Riley is the only maintainer of Shop site.'])
    assert(q.text.includes(part),'the plan keeps: '+part);
  a.answers=[true];await env.groupsOffboard({id:'u1',name:'Riley'},null);same(calls.at(-1),{id:'u1',confirm:true});assert(said.at(-1)[0].startsWith('Riley is offboarded: 2 keys revoked'));
  plan.blocked=true;a.asked.length=0;await env.groupsOffboard({id:'u1',name:'Riley'},null);assert.equal(a.asked.length,0);assert.equal(said.at(-1)[1],true,'a blocked offboarding is an error message, not a question');
}

async function fileEditor(){
  let open=[],dirty=true;
  const env={ed:null,closed:0,edDirty:()=>dirty,notice:t=>{throw Error(t)},askYesNo:o=>new Promise(done=>open.push({o,done}))};
  vm.createContext(env);
  // `let ed` belongs to the script; here it is a property the cut code reads and edClose clears
  vm.runInContext('function edClose(){closed++;ed=null}\n'+cut('static/js/file-editor.js','let edLeaveAsk=null','function edBuild('),env);
  const tick=()=>new Promise(r=>setTimeout(r,0));
  env.ed={file:{path:'src/app.py'}};dirty=false;
  assert.equal(await env.edConfirmLeave(),true,'nothing typed: leave without a question');assert.equal(open.length,0);
  dirty=true;
  const one=env.edConfirmLeave(),two=env.edConfirmLeave();await tick();
  assert.equal(open.length,1,'Escape held down asks once');needsWords(open[0].o);
  assert.equal(open[0].o.yes,'Discard changes');assert.equal(open[0].o.no,'Keep editing');assert.equal(open[0].o.danger,true);assert(open[0].o.text.includes('src/app.py'));
  open[0].done(false);same([await one,await two],[false,false]);
  // the X button and Escape: a no keeps the editor, a yes closes it
  open=[];let leaving=env.edLeave();await tick();open[0].done(false);await leaving;assert.equal(env.closed,0);assert(env.ed,'still editing');
  open=[];leaving=env.edLeave();await tick();assert.equal(open.length,1,'the first answer is forgotten: it asks again');open[0].done(true);await leaving;assert.equal(env.closed,1);assert.equal(env.ed,null);
  // another file was opened while the question was up: that editor is not the one to close
  env.ed={file:{path:'old.txt'}};open=[];leaving=env.edLeave();await tick();env.ed={file:{path:'new.txt'}};open[0].done(true);await leaving;
  assert.equal(env.closed,1);assert.equal(env.ed.file.path,'new.txt');
  /* Escape and the browser's own close requests (edCloseGuard), with a stand-in pop-up */
  const on={},d={open:true,addEventListener:(t,f)=>{on[t]=f},remove(){d.removed=true}},ta={focus(){ta.focused=(ta.focused||0)+1}};
  let reopened=0,backs=0;env.openDialog=x=>{assert(x===d);reopened++;d.open=true};env.edBackToEdit=()=>{backs++;env.ed.mode='edit'};env.setTimeout=f=>f();
  const key=(more={})=>{const e={key:'Escape',defaultPrevented:false,preventDefault(){e.defaultPrevented=true},...more};on.keydown(e);return e};
  const closeAsked=(cancelable=true)=>{const e={cancelable,prevented:false,preventDefault(){e.prevented=true}};on.cancel(e);return e};
  env.ed={file:{path:'src/app.py'},dialog:d,mode:'edit'};env.closed=0;open=[];env.edCloseGuard(d,ta);
  assert.equal(key().defaultPrevented,true,'Escape never reaches the browser as a close request');await tick();assert.equal(open.length,1,'Escape asks');
  key({repeat:true});closeAsked();await tick();assert.equal(open.length,1,'the key held down, or the same press seen as a close request, does not ask twice');
  open[0].done(false);await tick();assert.equal(env.closed,0);assert(env.ed,'Keep editing keeps the editor');
  assert.equal(key({isComposing:true}).defaultPrevented,false,'Escape that ends typing in an input method is left alone');
  assert.equal(key({defaultPrevented:true}).defaultPrevented,true);await tick();assert.equal(open.length,1,'the text box used this Escape itself (Tab moves focus on)');
  // from the review, Escape goes back to the text and asks nothing
  env.ed.mode='review';open=[];key();await tick();assert.equal(backs,1);assert.equal(open.length,0);
  // a close request the page may refuse (a phone's Back gesture): refused, and the question is asked
  await new Promise(r=>setTimeout(r,320));
  open=[];const asked=closeAsked(true);assert.equal(asked.prevented,true);await tick();assert.equal(open.length,1);open[0].done(false);await tick();
  // one the page may not refuse: the browser closes the editor anyway. With unsaved text it opens again as it was...
  open=[];closeAsked(false);await tick();assert.equal(open.length,0,'nothing is asked while the editor is being closed');
  d.open=false;on.close();await tick();
  assert.equal(reopened,1,'the unsaved text is back');assert.equal(ta.focused,1);assert(!d.removed);assert.equal(open.length,0,'the question was just answered: that Escape meant keep editing');
  // ...and when no question was open, it asks then (on top of the editor that is open again)
  await new Promise(r=>setTimeout(r,1050));
  d.open=false;on.close();await tick();assert.equal(reopened,2);assert.equal(open.length,1);open[0].done(true);await tick();
  assert.equal(env.closed,1,'a yes closes it');assert.equal(env.ed,null);d.open=false;on.close();assert.equal(d.removed,true,'closed by the editor itself: taken off the page');
  // with nothing to lose, a forced close is a proper close (the lock is released by edClose)
  d.removed=false;dirty=false;env.ed={file:{path:'src/app.py'},dialog:d,mode:'edit'};env.closed=0;d.open=false;on.close();
  assert.equal(env.closed,1);assert.equal(reopened,2);assert.equal(d.removed,true);dirty=true;
  const src=read('static/js/file-editor.js');
  assert(src.includes('if(ed&&ed.dialog.open){if(!await edConfirmLeave())return;edClose(true)}'),'opening another file waits for the answer');
  assert(src.includes('edCloseGuard(d,ta);'),'the editor is built with the guard');
  assert(!/if\(!?edConfirmLeave\(\)\)/.test(src),'no caller reads the promise as a yes');
  assert(/addEventListener\('beforeunload'/.test(src),'leaving the page with unsaved text is still the browser\'s own warning');
}

async function archiveAndPrune(){
  const a=asker(),calls=[],opened=[],said=[],byId={};
  const $=id=>byId[id]||(byId[id]={id,value:'10'});
  const env={$,askYesNo:a.askYesNo,busyHandler:(b,f)=>f,api:async(op,args)=>{calls.push([op,args]);return {revisions:4,bytes:2048}},openProject:async id=>{opened.push(id)},notice:t=>said.push(t),
    current:{id:'p1',name:'Shop site',archived:false},prunePreview:{project:'p1',revisions:4,keep:10},keepLastValue:()=>10,resetPrune(){},fmtBytes:n=>n+' bytes'};
  vm.createContext(env);
  vm.runInContext(cut('static/js/helpers.js','function countNoun(','async function withBusy('),env);
  vm.runInContext(cut('static/js/actions.js',"$('archive-project').onclick=","$('delete-project').onclick="),env);
  vm.runInContext(cut('static/js/actions.js',"$('prune-run').onclick="),env);
  a.answers=[false];await byId['archive-project'].onclick();same(calls,[],'a no archives nothing');
  needsWords(a.asked[0]);assert.equal(a.asked[0].title,'Archive "Shop site"?');assert.equal(a.asked[0].yes,'Archive project');assert(!a.asked[0].danger,'archiving can be undone');
  // the person moves to another project (the browser's Back button) while the question is open: the project that was asked about is archived
  a.askYesNo=null;env.askYesNo=async o=>{a.asked.push(o);env.current={id:'p2',name:'Other',archived:false};return true};
  await byId['archive-project'].onclick();same(calls,[['project_archive',{project_id:'p1',archived:true}]]);same(opened,[],'and you are not pulled back to it (1.231.0)');assert.equal(said.at(-1),'Project archived.');
  env.current={id:'p1',name:'Shop site',archived:true};calls.length=0;a.asked.length=0;env.askYesNo=async o=>{a.asked.push(o);return true};
  await byId['archive-project'].onclick();assert.equal(a.asked.length,0,'unarchiving asks nothing, as before');same(calls,[['project_archive',{project_id:'p1',archived:false}]]);
  calls.length=0;env.askYesNo=async o=>{a.asked.push(o);return false};await byId['prune-run'].onclick();same(calls,[],'a no prunes nothing');
  const q=a.asked[0];needsWords(q);assert.equal(q.title,'Prune 4 old revisions of "Shop site"?');assert.equal(q.danger,true);assert(q.text.includes('can no longer be opened, compared or restored')&&q.text.includes('The newest 10 revisions are kept.'));
  env.askYesNo=async()=>true;await byId['prune-run'].onclick();
  same(calls,[['checkpoints_prune',{project_id:'p1',keep_last:10,keep_days:0,dry_run:false}]]);assert.equal(opened.at(-1),'p1');
  // 1.231.0: another project opened while the question is up: nothing is pruned
  calls.length=0;env.askYesNo=async()=>{env.current={id:'p2',name:'Other'};return true};await assert.rejects(byId['prune-run'].onclick(),/nothing was pruned/);same(calls,[]);
}

async function handoffCancel(){
  const a=asker(),calls=[];let refreshed=0;
  const env={el:mk,pill:t=>mk('span',t),icon:()=>mk('i'),timeEl:()=>mk('time'),busyHandler:(b,f)=>f,askYesNo:a.askYesNo,api:async(op,args)=>{calls.push([op,args])},notice(){},
    $:()=>({hidden:true}),statusPage:async()=>{},refreshHandoffs:async()=>{refreshed++}};
  vm.createContext(env);vm.runInContext(cut('static/js/handoffs.js','function handoffRow(','async function refreshHandoffs('),env);
  const row=env.handoffRow({id:'h1',status:'pending',revision:3,to_label:'Desk',from_label:'Laptop',created:1},false);
  const cancel=row.all().find(n=>n.tag==='button'&&n.textContent==='Cancel');
  a.answers=[false];await cancel.onclick();same(calls,[]);
  const q=a.asked[0];needsWords(q);assert.equal(q.yes,'Cancel handoff');assert.equal(q.no,'Keep it','two buttons that both say Cancel would be a trap');assert.equal(q.danger,true);
  a.answers=[true];await cancel.onclick();same(calls,[['handoff_cancel',{handoff_id:'h1'}]]);assert.equal(refreshed,1);
}

async function myKeys(){
  const a=asker(),calls=[],nodes={};
  const env={el:mk,$:id=>nodes[id]||(nodes[id]=mk('div')),row:(title,sub,...acts)=>({title,acts}),button:(text,cls,fn)=>({text,cls,fn}),keyBits:()=>'',notice(){},askYesNo:a.askYesNo,
    api:async(op,args)=>{calls.push([op,args]);if(op==='me_keys')return {keys:[{id:'k1',label:'Laptop',kind:'device'},{id:'a1',label:'Chat app',kind:'app'}]};
      if(op==='me_keys_revoke_all')return args.confirm?{revoked:2}:{count:2,warnings:['Chat app is how you get alerts.']};return {token:'aihub_new'}}};
  vm.createContext(env);vm.runInContext(cut('static/js/me.js','async function keys(){','\nlet leftTimer'),env);
  await env.keys();
  const [laptop,app,all]=nodes['me-keys'].children,press=async(list,text)=>{calls.length=0;a.asked.length=0;await list.find(b=>b.text===text).fn()};
  a.answers=[false];await press(laptop.acts,'Revoke');same(calls,[]);needsWords(a.asked[0]);assert.equal(a.asked[0].title,'Revoke Laptop?');assert.equal(a.asked[0].yes,'Revoke key');assert.equal(a.asked[0].danger,true);
  a.answers=[true];await press(app.acts,'Revoke');assert.equal(a.asked[0].yes,'Revoke app');same(calls[0],['me_key_revoke',{id:'a1'}]);
  a.answers=[false];await press(laptop.acts,'Replace key');same(calls,[]);assert.equal(a.asked[0].yes,'Make new key');assert(!a.asked[0].danger,'the old key keeps working for a while');
  a.answers=[false];await press(all.children,'Revoke all my computers and apps');same(calls,[['me_keys_revoke_all',{confirm:false}]],'the preview is read, and a no revokes nothing');
  const q=a.asked[0];needsWords(q);assert.equal(q.danger,true);assert(q.text.includes('Revoke all 2 of your keys and apps')&&q.text.includes('Chat app is how you get alerts.')&&q.text.includes('you stay signed in here'));
  a.answers=[true];await press(all.children,'Revoke all my computers and apps');same(calls[1],['me_keys_revoke_all',{confirm:true}]);
}

async function allowLink(){
  const a=asker(),calls=[],done=[];
  const env={el:mk,pill:t=>mk('span',t),ago:()=>'just now',busyHandler:(b,f)=>f,askYesNo:a.askYesNo,api:async(op,args)=>{calls.push([op,args]);return {asked_by:'the agent on Laptop'}},
    ALLOW_LINK_TITLE:'Allow link',allowLinkHead(){},allowLinkWhat:()=>'remove 2 files',allowLinkSpan:()=>'',allowLinkClose(){},allowLinkFinished:(p,said)=>done.push(said),allowLinkToken:'tok-A'};
  vm.createContext(env);vm.runInContext(cut('static/js/allow-link.js','function allowLinkShow(','function allowLinkFinished('),env);
  const p=mk('section');env.allowLinkShow(p,{state:'waiting',project_name:'Shop site',asked_by:'the agent on Laptop',allow_minutes:30});
  const allow=p.all().find(n=>n.tag==='button'&&n.textContent==='Allow');
  a.answers=[false];await allow.onclick();same(calls,[],'a no allows nothing');
  const q=a.asked[0];needsWords(q);assert.equal(q.yes,'Allow removals');assert.equal(q.text,'Let the agent on Laptop remove files and restore revisions in Shop site for 30 minutes?');
  a.answers=[true];await allow.onclick();same(calls,[['approval_link_allow',{token:'tok-A'}]]);assert(done[0].startsWith('Allowed: the agent on Laptop may remove files'));
  // another alert's link opens in this tab while the question is up: the yes was for the first one, so nothing is allowed
  calls.length=0;env.askYesNo=async()=>{env.allowLinkToken='tok-B';return true};
  await assert.rejects(allow.onclick(),/no longer the one on the page, so nothing was allowed/);same(calls,[]);
  // the person's own page (me.html) guards its link the same way
  const mine=read('static/js/me-allow.js');
  assert(mine.includes("if(asked!==token)throw Error(")&&mine.includes("api('me_approval_link_decide',{token:asked,decision:'approve'})"),'me-allow.js sends the link that was asked about');
}

async function removeOneFile(){
  const log=[];let answer=true,move=null;
  const env={current:{id:'p1',revision:2},diffState:{project:'p1',a:2,b:1,restore:1},projectReload:async()=>{},api:async(op,args)=>{log.push([op,args.project_id]);return {revision:3}},openProject:async()=>{},showDiff:async()=>{},notice(){},
    askYesNo:async()=>{if(move)move();return answer}};
  vm.createContext(env);vm.runInContext(cut('static/js/history.js','async function restoreOneFile(','\n}\n')+'\n}',env);
  answer=false;await env.restoreOneFile('new.txt',1,true);same(log,[]);
  answer=true;await env.restoreOneFile('new.txt',1,true);same(log,[['restore_revision','p1']]);
  // Back to another project while the question is open: its file of the same name is left alone
  log.length=0;move=()=>{env.current={id:'p2',revision:2}};
  await assert.rejects(env.restoreOneFile('new.txt',1,true),/nothing was removed/);same(log,[]);
  env.current={id:'p1',revision:2};move=()=>{env.diffState=null};await assert.rejects(env.restoreOneFile('new.txt',1,true),/nothing was removed/);same(log,[]);
}

function guards(){
  // Comments out, then quoted text emptied (a pattern such as /confirm true/ has no bracket after the word, so it is left as it is).
  const code=s=>s.replace(/\/\*[\s\S]*?\*\//g,' ').replace(/(^|[^:\\])\/\/[^\n]*/g,'$1').replace(/'(?:[^'\\\n]|\\.)*'|"(?:[^"\\\n]|\\.)*"/g,"''");
  const NATIVE=/(?<![\w$.])confirm\s*\(|\b(?:window|globalThis|self)\s*\??\.\s*confirm\s*\(/;
  assert(NATIVE.test("if(!confirm('x'))return"),'the guard sees a call');assert(!NATIVE.test("api('x',{confirm:true});box.confirm('y')"),'and not an argument or another object\'s own method');
  let questions=0;
  for(const f of FILES){
    const src=read(f);
    assert(!NATIVE.test(code(src)),f+" still calls the browser's confirm()");
    assert.doesNotThrow(()=>new vm.Script(src,{filename:f}),f+' parses');
    for(const m of src.matchAll(/(?<![\w$.])askYesNo\s*\(/g)){questions++;assert(/await\s*$/.test(src.slice(Math.max(0,m.index-12),m.index)),f+' awaits its question near '+src.slice(m.index,m.index+60))}
  }
  assert(questions>=68,'the 67 converted questions and the one that was there are awaited ('+questions+')');
  // the three pages outside the main portal load ask.js before the scripts that ask
  for(const [page,script] of [['static/alerts.html','alerts.js'],['static/clashes.html','clashes.js'],['static/me.html','static/js/me.js']]){
    const html=read(page),at=html.indexOf('js/ask.js');assert(at>=0&&at<html.indexOf('src="'+script+'"'),page+' loads ask.js before '+script);
  }
  return questions;
}

(async()=>{
  await keyHygiene();await adminRole();await offboard();await fileEditor();await archiveAndPrune();await handoffCancel();await myKeys();await allowLink();await removeOneFile();
  const n=guards();
  console.log('In-portal questions, step 2 (alerts.js to meaning.js): '+n+' questions awaited in '+FILES.length+' scripts, none uses the browser\'s confirm(); a no changes nothing and a yes acts on what was asked about');
})().catch(e=>{console.error(e);process.exit(1)});
