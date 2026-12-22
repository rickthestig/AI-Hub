// node portal_tests/memory_history_test.js (hub_tests/memory_history_cases.py runs it)
// Hub 1.229.0, memory history (static/js/memory-history.js with js/memory-keep.js and the comparison lines of js/history.js) against a small
// stand-in page: Save names the text it started from; when the hub says the memory changed meanwhile the typed text stays, both texts are
// shown and the person picks; History lists the earlier versions, shows what changed and restores one with a way back; Recently deleted
// lists what is gone and brings it back; removing versions for good asks first.
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const {nodes,mk,walk,text,same}=require('./stand_in_dom.js')();
const root=__dirname+'/../static/js/',read=f=>fs.readFileSync(root+f,'utf8');
const listeners=[];
const el=(tag,t,cls)=>{const n=mk(tag,t,cls);n.addEventListener=(k,f)=>{n['on_'+k]=f;listeners.push([n,k])};n.after=(...xs)=>{const p=n.parentNode;let ref=n.nextSibling;for(const x of xs)p.insertBefore(x,ref)};n.before=(...xs)=>{for(const x of xs)n.parentNode.insertBefore(x,n)};n.options=[];return n};
const env={calls:[],shown:[],asked:[],answers:{},yes:true,currentView:'memories',openMemory:null,memoryList:[],projects:[{id:'p1',name:'Weather'}],
  $:id=>nodes[id]||null,el,document:{createElement:t=>el(t),activeElement:null},
  api:async(op,args={})=>{env.calls.push([op,JSON.parse(JSON.stringify(args))]);const a=env.answers[op],r=typeof a==='function'?a(args):a;if(r instanceof Error)throw r;return r},
  notice:(t,error,opts)=>{env.shown.push({text:t,error:!!error,opts})},
  run:fn=>async e=>{try{await fn(e)}catch(x){env.notice(x.message,true)}},busyHandler:(b,fn)=>async()=>{try{await fn()}catch(x){env.notice(x.message,true)}},
  askYesNo:async o=>{env.asked.push(o);return env.yes},countNoun:(n,one,many)=>n+' '+(n===1?one:(many||one+'s')),
  date:t=>'day '+t,ago:t=>t+' ago',pill:t=>el('span',t,'pill'),fold(){},timeEl:t=>el('time',String(t)),
  memoryArgs:m=>({project_id:m.hub_wide?'':m.project_id,name:m.name,hub_wide:!!m.hub_wide}),
  memoriesAgain:async()=>{env.reloads=(env.reloads||0)+1},shut:()=>{env.shutCount=(env.shutCount||0)+1},
  popupMake:()=>env.popup=env.popup||{body:el('div')},popupOpen:k=>{env.popupOpened=k},localStorage:{getItem:()=>null,setItem(){}},addEventListener(){},setTimeout};
vm.createContext(env);
const hist=read('history.js'),part=(from,to)=>hist.slice(hist.indexOf(from),hist.indexOf(to));
vm.runInContext(part('function diffRow(','async function showDiff(')+part('function diffLines(','function diffSideRows('),env);
vm.runInContext(read('memory-keep.js'),env);vm.runInContext(read('memory-history.js'),env);
const run=code=>vm.runInContext(code,env);
const button=(box,label)=>walk(box).find(n=>n.tag==='button'&&n.textContent===label);
const mem=(o={})=>({name:'deploy',body:'port 8080',hub_wide:false,project_id:'p1',project_name:'Weather',updated:5,base:'b1',author:'',...o});

(async()=>{
  /* ---- the pop-up ---- */
  const dialog=el('dialog'),form=el('div'),label=el('label'),box=el('textarea');dialog.id='memory-dialog';box.id='memory-body';label.append(box);form.append(label);dialog.append(form);
  for(const id of ['memory-title']){const n=el('div');n.id=id}
  const open=m=>{env.openMemory=m;box.value=m.body;run('memoryKeepOpen(openMemory)');run('memoryHistoryOpen(openMemory)')};
  const m=mem();env.memoryList=[m];open(m);nodes['memory-name'].value='deploy';nodes['memory-where'].value='p1';

  /* ---- 1. Save names the text it started from ---- */
  box.value='port 8080 (typo fixed)';env.answers={memory_save:{saved:true,base:'b2'}};
  await run('memoryKeepSave()');
  same(env.calls,[['memory_save',{project_id:'p1',name:'deploy',hub_wide:false,body:'port 8080 (typo fixed)',base:'b1'}]]);assert.equal(m.base,'b2','the next save starts from what was just saved');

  /* ---- 2. an agent saved meanwhile: nothing typed is lost, both texts are shown ---- */
  env.calls.length=0;env.shown.length=0;env.shutCount=0;const m2=mem();open(m2);nodes['memory-name'].value='deploy';nodes['memory-where'].value='p1';box.value='my text';
  env.answers={memory_save:a=>a.base==='b9'?{saved:true,replaced:true,base:'b10'}:Error('Conflict: this memory was changed since you opened it'),memory_catalog:[mem({name:'other'}),mem({body:'port 9443',base:'b9',updated:7,author:'laptop'})]};
  await run('memoryKeepSave()');
  const clash=nodes['memory-conflict'];assert.equal(clash.hidden,false);assert.equal(env.shutCount,0,'the pop-up stays open');assert.equal(box.value,'my text');
  assert.match(text(clash),/This memory was changed 7 ago by laptop, after you opened it\. Your text is not saved yet\./);
  same(walk(clash).filter(n=>n.tag==='pre').map(n=>n.textContent),['port 9443','my text']);assert.equal(clash.focused,true,'a screen reader is taken to it');
  await run('memoryKeepSave()');assert.equal(env.calls.filter(c=>c[0]==='memory_save').length,2);assert.equal(clash.hidden,false,'Save again without picking: asked again, still nothing replaced');
  env.calls.length=0;await button(clash,'Save mine anyway').onclick();
  same(env.calls,[['memory_save',{project_id:'p1',name:'deploy',hub_wide:false,body:'my text',base:'b9'}]]);assert.equal(env.shutCount,1);
  // Use theirs
  const m3=mem();open(m3);assert.equal(clash.hidden,true,'opening a memory clears the question of the one before');
  nodes['memory-name'].value='deploy';nodes['memory-where'].value='p1';box.value='my text';env.calls.length=0;await run('memoryKeepSave()');await button(clash,'Use theirs').onclick();
  assert.equal(box.value,'port 9443');assert.equal(m3.base,'b9');assert.equal(clash.hidden,true);assert.equal(env.calls.filter(c=>c[0]==='memory_save').length,1,'nothing is saved by it');
  // deleted meanwhile: Save makes it again
  env.answers.memory_catalog=[];env.answers.memory_save=a=>a.base===''?{saved:true,base:'b1'}:Error('Conflict: this memory was deleted since you opened it');
  const m4=mem();open(m4);nodes['memory-name'].value='deploy';nodes['memory-where'].value='p1';box.value='kept';await run('memoryKeepSave()');
  assert.match(text(clash),/was deleted after you opened it/);await button(clash,'Save it again').onclick();same(env.calls[env.calls.length-1][1].base,'');
  // any other refusal is the caller's to show, as before
  env.answers.memory_save=Error('Secret: nothing saved');const m5=mem();open(m5);nodes['memory-name'].value='deploy';nodes['memory-where'].value='p1';box.value='x';await assert.rejects(run('memoryKeepSave()'),/Secret/);

  /* ---- 3. History ---- */
  const m6=mem({body:'port 9443'});open(m6);nodes['memory-name'].value='deploy';nodes['memory-where'].value='p1';env.calls.length=0;env.shown.length=0;env.shutCount=0;
  const d=nodes['memory-history'],list=nodes['memory-history-list'];assert.equal(d.open,false);assert.equal(d.parentNode,form);
  const v=(id,o={})=>({id,saved:1,author:'',replaced:2,by:'web',how:'replaced',chars:9,start:'port 8080',...o});
  env.answers={memory_history:a=>a.version?{version:{...v(a.version),body:'port 8080\nsame',changed:'@@ -1,2 +1,2 @@\n-port 8080\n+port 9443\n same',against_now:'@@ -1 +1 @@\n-port 8080\n+port 1'}}
    :{keeps:20,days:30,versions:[v('v2',{author:'laptop'}),v('v1',{by:'desk'})]},memory_version_restore:{restored:'deploy',previous:'v3'}};
  d.open=true;await d.on_toggle();
  same(env.calls,[['memory_history',{project_id:'p1',name:'deploy',hub_wide:false}]],'read only when it is opened');
  const rows=list.querySelectorAll('.tidy-item');assert.equal(rows.length,2);
  assert.match(text(rows[0]),/Saved day 1 by laptop\. Replaced day 2 by the portal\./);assert.match(text(rows[1]),/Saved day 1\. Replaced day 2 by desk\./,'an unknown writer is not made up');
  const show=button(rows[0],'Show');await show.onclick();assert.equal(show.textContent,'Hide');assert.equal(show.attrs['aria-expanded'],'true');
  const pres=walk(rows[0]).filter(n=>n.tag==='pre');assert.equal(pres.length,3,'what replacing it changed, compared with now, the whole text');
  same(pres[0].children.map(n=>[n.className,text(n).replace(/ +/g,' ').trim()]),[['dl dl-del','- port 8080'],['dl dl-add','+ port 9443'],['dl dl-ctx','same']]);
  same(walk(pres[0]).filter(n=>n.tag==='mark').map(n=>n.textContent),['8080','9443'],'the part that differs is marked');assert.equal(pres[2].textContent,'port 8080\nsame');
  await show.onclick();assert.equal(walk(rows[0]).filter(n=>n.tag==='pre').length,0);
  env.calls.length=0;await button(rows[0],'Restore').onclick();
  same(env.calls,[['memory_version_restore',{project_id:'p1',name:'deploy',hub_wide:false,id:'v2'}]]);assert.equal(env.asked.length,0);assert.equal(env.shutCount,1);
  const said=env.shown[env.shown.length-1];assert.match(said.text,/has its earlier text again/);await said.opts.action.run();same(env.calls[1][1].id,'v3','Undo puts the replaced text back');
  // with something typed it asks first
  box.value='typed';env.yes=false;env.calls.length=0;await button(rows[0],'Restore').onclick();assert.equal(env.asked.length,1);same(env.calls,[]);
  env.answers.memory_history_clear={cleared:2};await button(list,'Remove earlier versions').onclick();same(env.calls,[],'a no removes nothing');assert.equal(env.asked[1].danger,true);
  env.yes=true;await button(list,'Remove earlier versions').onclick();same(env.calls[0],['memory_history_clear',{project_id:'p1',name:'deploy',hub_wide:false}]);
  env.answers.memory_history={keeps:20,versions:[]};await run('memoryHistoryLoad(openMemory)');assert.match(text(list),/No earlier text/);
  // a slow answer for a memory that is no longer the open one draws nothing
  let release;env.answers.memory_history=()=>new Promise(r=>{release=r});const slow=run('memoryHistoryLoad(openMemory)');const m7=mem({name:'next'});open(m7);release({keeps:20,versions:[v('v9')]});await slow;assert.equal(list.children.length,0);

  /* ---- 4. Recently deleted ---- */
  const bar=el('div'),tidy=el('button','Memories to check');tidy.id='memory-tidy-open';bar.append(tidy);
  env.answers.memory_deleted={days:30,total:0,deleted:[]};await run('memoryHistoryGone()');const btn=nodes['memory-gone-open'];assert.equal(btn.hidden,true);
  const g=(name,o={})=>({...v('d1'),name,how:'deleted',by:'desk',hub_wide:false,project_id:'p1',project_name:'Weather',versions:1,until:99,...o});
  env.answers.memory_deleted={days:30,total:2,deleted:[g('gone'),g('held',{hub_wide:true,project_id:'',project_name:'',until:null,how:'moved'})]};
  await run('memoryHistoryGone()');assert.equal(btn.hidden,false);assert.equal(btn.textContent,'Recently deleted (2)');btn.onclick();assert.equal(env.popupOpened,'memory-gone');
  const gone=env.popup.body.querySelectorAll('.tidy-item');assert.match(text(gone[0]),/gone Weather .*Deleted day 2 by desk\. Kept until day 99\./);assert.match(text(gone[1]),/Hub-wide moved elsewhere .*a legal hold covers it/);
  env.calls.length=0;env.shown.length=0;env.answers.memory_version_restore={restored:'gone'};await button(gone[0],'Restore').onclick();
  same(env.calls,[['memory_version_restore',{project_id:'p1',name:'gone',hub_wide:false,id:'d1'}]]);assert.equal(env.shown[0].text,'Brought back "gone".');assert.equal(env.shown[0].opts,undefined);
  env.answers.memory_deleted=Error('not allowed');await run('memoryHistoryGone()');   // an older hub or a role that may not: no message, no button drawn anew

  /* ---- 5. an import names what its preview showed; the page loads the script ---- */
  const src=read('memory-keep.js'),page=read('memories.js'),html=fs.readFileSync(__dirname+'/../static/index.html','utf8');
  assert(src.includes('...(r.base?{base:r.base}:{})'));assert(page.includes("base:there?there.base:''"));for(const h of ['memoryHistoryOpen(m)','memoryHistoryGone()'])assert(page.includes(h));
  assert(html.indexOf('js/memory-history.js')>html.indexOf('js/memory-keep.js'));
  assert(!/innerHTML|confirm\(|alert\(|prompt\(/.test(read('memory-history.js').replace(/\/\*[\s\S]*?\*\//g,'')));
  /* ---- 6. a person's own page: versions where they may read, Restore where they may save ---- */
  const me={calls:[],said:[],$:id=>nodes[id],el,when:t=>'day '+t,notice:t=>me.said.push(t),act:(b,f)=>f,button:(t,c,f)=>{const b=el('button',t);b.onclick=f;return b},
    row:(t,sub,...acts)=>{const r=el('div');r.append(el('strong',t),el('small',sub),...acts);return r},
    api:async(op,a={})=>{me.calls.push([op,a]);if(op==='me_memory_check')return {shown:true,on:true,note:'',when:'Mondays',next:1,recent:[],queue:{total:1,items:[{name:'mine',hub_wide:false,project_id:'p1',project_name:'Weather',reasons:['stale'],snippet:''}]}};
      if(op==='me_memory_deleted')return {deleted:[g('gone')]};if(op==='me_memory_restore')return {waiting:true,message:'It waits for a yes.'};
      return a.version?{version:{body:'the old text'}}:{may_restore:false,versions:[v('v1')]}}};
  for(const id of ['me-mc-panel','me-mc-on','me-mc-note','me-mc-when','me-mc-items','me-mc-recent','me-md-panel','me-md-items']){const n=el('div');n.id=id}
  vm.createContext(me);vm.runInContext(read('me-memories.js'),me);await new Promise(r=>setTimeout(r,5));
  const own=nodes['me-mc-items'],bin=nodes['me-md-items'];assert.equal(nodes['me-md-panel'].hidden,false);
  await button(own,'Earlier').onclick();assert.match(text(own),/Saved day 1\. Replaced day 2 by the hub's owner\./);assert.equal(button(own,'Restore'),undefined,'no Restore where they may only read');
  await button(own,'Show').onclick();assert(text(own).includes('the old text'));
  await button(bin,'Restore').onclick();same(me.calls.find(c=>c[0]==='me_memory_restore')[1],{project_id:'p1',name:'gone',hub_wide:false,id:'d1'});same(me.said,['It waits for a yes.']);
  console.log('Memory history: a save on an older text loses nothing, versions are shown and restored, recently deleted ones come back');
})().catch(e=>{console.error(e);process.exit(1)});
