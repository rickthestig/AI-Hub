// node portal_tests/who_wrote_live.js <hub address> <project> (hub_tests/file_lines_cases.py runs it against its own local hub)
// Hub 1.293.0: Who wrote this and boxes in Markdown, asking that hub over /api/rpc as the portal does.
const assert=require('node:assert/strict');
const {settle}=require('./portal_data_env.js'),{page}=require('./who_wrote_test.js');
const [,,url,project]=process.argv;
(async()=>{
  const p=page(['js/file-editor.js','js/who-wrote.js','js/file-notes.js','js/md-ticks.js']);let busy=0;
  const rpc=async(op,args)=>{busy++;try{const r=await fetch(url+'/api/rpc',{method:'POST',headers:{'Content-Type':'application/json','X-AI-Request':'1',Origin:'https://hub.test',Authorization:'Bearer web-secret'},body:JSON.stringify({op,args})}),d=await r.json();if(!r.ok)throw Error(d.error);return d}finally{busy--}};
  p.env.hubAsk=(op,a)=>rpc(op,JSON.parse(JSON.stringify(a||{})));p.run("api=(op,a)=>hubAsk(op,a);var said=[];notice=(t,bad,o)=>{said.push([t,!!bad,o])}");
  const tick=async()=>{for(let still=0;still<4;){await settle();await new Promise(r=>setTimeout(r,10));still=busy?0:still+1}},box=p.nodes['file-pane-body'];
  p.env.file_={project_id:project,revision:2,path:'n.md',hash:'',size:40,parts:false};p.run("renderPreview($('file-pane-body'),file_)");await tick();
  const boxes=()=>box.querySelectorAll('input'),press=(k,on)=>{const b=boxes()[k];assert(!b.disabled,'may be pressed');b.checked=on;b.onchange()},wait=async()=>{await p.advance(1000);await tick()};
  press(0,true);press(2,true);await wait();assert.equal(p.run('said[0][0]'),'Ticked: Milk, Tea.');assert.equal(p.run('file_.revision'),3);
  const now=await rpc('read_file',{project_id:project,path:'n.md'});await rpc('patch_files',{project_id:project,base_revision:3,summary:'Somebody else',edits:[{path:'n.md',old:'# To do\n',new:'# To do now\n'}]});assert.match(now.text,/\[x\] Milk/);
  press(1,true);await wait();assert.match(p.flat(box),/To do now/,'drawn again with what somebody else saved');assert(boxes().every(b=>b.checked));
  await p.run('said[said.length-1][2].action.run()');await tick();assert.deepEqual(boxes().map(b=>b.checked),[true,false,true]);
  const b=p.nodes['file-pane-who'];p.run("wwSync($('file-pane-body'))");p.fire(b,'click');await tick();const lines=box.querySelectorAll('.ww-line');assert.equal(lines.length,5);
  assert.deepEqual(lines.map(l=>l._ww[2]),[4,1,3,6,3].map((r,i)=>i===1?1:r));   // Bread was ticked and unticked: its line was written again by the Undo
  p.env.getSelection=()=>({isCollapsed:true});p.fire(box.querySelector('.ww-code'),'click',{target:lines[1]});assert.match(p.flat(box.querySelector('.ww-card')),/What was asked \| Make a list/);
  p.fire(box.querySelector('.ww-code'),'click',{target:lines[2]});const see=p.button(box.querySelector('.ww-card'),'See the change');p.fire(see,'click');await tick();assert.match(p.flat(box.querySelector('.ww-diff')),/Milk/);
  console.log('live ok');process.exit(0);
})().catch(e=>{console.error(e);process.exit(1)});
