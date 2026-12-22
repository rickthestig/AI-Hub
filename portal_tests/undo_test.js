// node portal_tests/undo_test.js (hub_tests/undo_cases.py runs it)
// Hub 1.214.0, Undo instead of "Are you sure?" (static/js/undo.js, hubstore/undo.py) against small stand-ins: the message for a delete has
// an Undo button only when the hub kept the item; Undo calls undo_restore with the delete's value, says what came back and what could not,
// and draws the list again; two deletes get two messages, each with its own Undo; the four screens ask for undo and no longer ask
// "Are you sure?" for one item; a person's own page (which has no shared message helper) builds the same message for a widget.
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const root=__dirname+'/../static/js/';
const read=f=>fs.readFileSync(root+f,'utf8');
const same=(a,b,m)=>assert.equal(JSON.stringify(a),JSON.stringify(b),m);   // values made inside the stand-in page are compared as text

/* ---- undo.js ---- */
const shown=[],calls=[];
const env={shown,calls,answers:{},
  notice:(text,error,opts)=>{const t={text,error:!!error,opts};shown.push(t);return t},
  api:async(op,args)=>{calls.push([op,args]);const a=env.answers[op];if(a instanceof Error)throw a;return a}};
vm.createContext(env);
vm.runInContext(read('undo.js'),env);
const run=code=>vm.runInContext(code,env);

assert.equal(run("undoText('build')"),'Deleted "build".');
assert.equal(run("undoText('Use tabs','Dropped')"),'Dropped "Use tabs".');
assert.equal(run('UNDO_MS'),10000,'the message stays ten seconds');
assert.equal(run("undoDone({names:['build'],left:[]})"),'Brought back "build".');
assert.equal(run("undoDone({names:['a','b','c'],left:[]})"),'Brought back 3 items.');
assert.equal(run("undoDone({names:['a'],left:[{name:'b',why:'a memory named \"b\" was saved again since'}]})"),
  'Brought back "a". "b" stays deleted: a memory named "b" was saved again since.');
assert.match(run("undoDone({names:['a'],left:[{name:'b',why:'x'},{name:'c',why:'y'}]})"),/2 stay deleted, the first because x\.$/);

(async()=>{
  // No undo value (an older hub, or a delete that waits for approval): a plain message, no button.
  run("undoOffer('Deleted \"x\".',{deleted:true})");
  assert.equal(shown.length,1);assert.equal(shown[0].opts,undefined);
  // With one: a message of its own with an Undo button, for ten seconds.
  let after=0;env.after=r=>{after++;env.got=r};
  run("undoOffer(undoText('build'),{deleted:true,undo:'memory-1'},after)");
  const one=shown[1];
  assert.equal(one.text,'Deleted "build".');assert.equal(one.error,false);
  assert.equal(one.opts.action.label,'Undo');assert.equal(one.opts.ms,10000);
  // A second delete before the first message has left: its own message and its own value.
  run("undoOffer(undoText('deploy'),{deleted:true,undo:'memory-2'},after)");
  const two=shown[2];assert.notEqual(one,two);
  assert.equal(calls.length,0,'nothing is sent until Undo is pressed: the delete already happened on the hub');
  // Undo on the second: the hub is asked with that delete's value, the answer is told, the list is drawn again.
  env.answers.undo_restore={id:'memory-2',kind:'memory',names:['deploy'],left:[]};
  await two.opts.action.run();
  same(calls,[['undo_restore',{id:'memory-2'}]]);
  assert.equal(shown[3].text,'Brought back "deploy".');assert.equal(after,1);assert.equal(env.got.kind,'memory');
  // Undo on the first still works, with its own value.
  env.answers.undo_restore={id:'memory-1',kind:'memory',names:['build'],left:[]};
  await one.opts.action.run();
  same(calls[1],['undo_restore',{id:'memory-1'}]);assert.equal(after,2);
  // A person's own page restores with its own call.
  run("undoOffer('Deleted \"w\".',{undo:'widget-9'},null,'me_undo_restore')");
  env.answers.me_undo_restore={names:['w'],left:[]};
  await shown[shown.length-1].opts.action.run();
  same(calls[2],['me_undo_restore',{id:'widget-9'}]);
  // Too late, or refused: the error is the caller's to show (base.js notice does), and the list is not redrawn.
  env.answers.undo_restore=new Error('It is too late to undo that');
  run("undoOffer('Deleted \"y\".',{undo:'memory-3'},after)");
  await assert.rejects(shown[shown.length-1].opts.action.run(),/too late/);
  assert.equal(after,2);

  /* ---- the four screens ---- */
  const mem=read('memories.js'),tidy=read('memory-tidy.js'),routines=read('routines.js'),lessons=read('lessons.js'),widgets=read('widgets.js');
  assert(/api\('memory_delete',\{\.\.\.memoryArgs\(m\),undo:true\}\)/.test(mem),'the memory pop-up asks the hub to keep the memory');
  assert(/api\('memory_delete',\{\.\.\.memoryArgs\(i\),undo:true\}\)/.test(tidy),'Memories to check does too');
  assert(/api\('routine_delete',\{id:r\.id,undo:true\}\)/.test(routines));
  assert(/api\('board_lesson_decline',\{id:o\.id,undo:true\}\)/.test(lessons));
  assert(/call\(OP\.del,\{id:w\.id,undo:true\}\)/.test(widgets));
  for(const [name,code] of [['memories.js',mem],['memory-tidy.js',tidy]])assert(!/confirm\(`Delete memory/.test(code),name+' no longer asks before deleting one memory');
  assert(!/confirm\(`Delete the routine/.test(routines),'routines.js no longer asks');
  assert(/if\(w\.shared&&!await askYesNo\(/.test(widgets),'a shared widget, which leaves everyone\'s pages, still asks');
  // A hub-wide delete that waits for approval is not called deleted.
  assert(/got&&got\.waiting/.test(mem));
  // The page loads undo.js before the scripts that use it.
  const html=fs.readFileSync(__dirname+'/../static/index.html','utf8');
  const srcs=[...html.matchAll(/<script src="([^"]+)"/g)].map(m=>m[1]);
  const at=n=>srcs.indexOf('static/js/'+n);
  assert(at('undo.js')>at('base.js')&&at('undo.js')>at('helpers.js'),'undo.js comes after base.js and helpers.js');
  for(const n of ['memories.js','memory-tidy.js','lessons.js'])assert(at(n)>at('undo.js'),n+' comes after undo.js');

  /* ---- a person's own page: widgets.js builds the message itself ---- */
  const from=widgets.indexOf('function deleted(title,got){'),to=widgets.indexOf('\nfunction ',from+10);
  assert(from>0&&to>from,'widgets.js keeps its own deleted()');
  const made=[];let timers=[];
  const node=(tag,text,cls)=>{const n={tag,text,cls,kids:[],attrs:{},removed:false,append(...x){n.kids.push(...x)},remove(){n.removed=true},setAttribute(k,v){n.attrs[k]=v},addEventListener(){}};made.push(n);return n};
  const host=node('div');
  const me={ME:true,OP:{get:'me_widgets_get'},said:[],taken:[],calls:[],h:node,$:id=>id==='me-notice'?host:null,
    say:(t,bad)=>me.said.push((bad?'! ':'')+t),take:a=>{me.taken.push(a);return a},
    call:async(op,args)=>{me.calls.push([op,args]);if(op==='me_undo_restore'&&me.fail)throw Error('Only the person who deleted it brings it back');return {layouts:{}}},
    setTimeout:(fn,ms)=>{timers.push([fn,ms]);return timers.length},clearTimeout:()=>{}};
  vm.createContext(me);vm.runInContext(widgets.slice(from,to),me);
  vm.runInContext("deleted('Docs',{deleted:true})",me);
  same(me.said,['Deleted "Docs".'],'no undo value: a plain message');
  vm.runInContext("deleted('Docs',{deleted:true,undo:'widget-7'})",me);
  const toast=host.kids[0];assert(toast&&toast.cls.includes('has-action'));
  assert.equal(toast.attrs.role,'status');
  const [label,button]=toast.kids;assert.equal(label.text,'Deleted "Docs".');assert.equal(button.text,'Undo');assert.equal(button.type,'button');
  assert.equal(timers[timers.length-1][1],10000,'it leaves by itself after ten seconds');
  await button.onclick();
  same(me.calls,[['me_undo_restore',{id:'widget-7'}],['me_widgets_get',undefined]]);
  assert.equal(toast.removed,true);assert.equal(me.said[1],'Brought back "Docs".');assert.equal(me.taken.length,1);
  me.fail=true;vm.runInContext("deleted('Docs',{undo:'widget-8'})",me);
  await host.kids[1].kids[1].onclick();
  assert.equal(me.said[2],'! Only the person who deleted it brings it back');
  console.log('Undo: a message with Undo per delete, the hub asked with that delete\'s value, plain when nothing was kept, the four screens, a person\'s own page');
})().catch(e=>{console.error(e);process.exit(1)});
