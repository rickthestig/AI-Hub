// node portal_tests/canvas_live.js <hub address> <json> (hub_tests/canvas_cases.py runs it against its own local hub)
// Hub 1.294.0: Canvas asking a real hub over /api/rpc as the page does: a map of a project started and saved, a second person's save coming in, both kept,
// a save whose answer is lost not made twice, and cards that become tasks on the real board.
const assert=require('node:assert/strict'),{page}=require('./canvas_page.js');
const [,,url,json]=process.argv,at=JSON.parse(json);
const ask=async(op,args={})=>{const r=await fetch(url+'/api/rpc',{method:'POST',headers:{'Content-Type':'application/json','X-AI-Request':'1',Origin:'https://hub.test',Authorization:'Bearer web-secret'},body:JSON.stringify({op,args})}),d=await r.json();if(!r.ok)throw Error(d.error);return d};
(async()=>{
  let lose=false;const api=async(op,args)=>{const d=await ask(op,JSON.parse(JSON.stringify(args||{})));if(lose&&op==='patch_files'){lose=false;throw Object.assign(TypeError('Could not reach the hub.'),{unreachable:true})}return d},file=async()=>JSON.parse((await ask('read_file',{project_id:at.project,path:'Plan.canvas',include_base64:false})).text);
  const one=page({api}),two=page({api}),wait=async(p,f,n=400)=>{for(let i=0;i<n;i++){await p.settle(1);if(await f())return;await new Promise(r=>setTimeout(r,25))}throw Error('waited in vain: '+f+' said '+p.said.join(' | '))};
  const save=async p=>{await p.e.go.onclick(p.ev('click'));await p.settle()},rev=async()=>(await ask('get_project',{project_id:at.project,history:false})).revision;
  one.env.access=await ask('file_edit_access',{project_id:at.project});assert.equal(one.env.access.may_edit,true);
  one.answers.push({path:'Plan',from:'project'});assert.equal(await one.run('cvNew')({id:at.project}),true);assert(one.doc_().nodes.some(n=>n.file==='README.md'));assert(one.doc_().nodes.some(n=>n.url&&n.url.endsWith(at.task)),'the open task is on the map');
  await wait(one,()=>one.stage.textContent.includes('Measure it'));await save(one);assert.equal(one.e.state.textContent,'Saved',one.said.join());assert.equal((await file()).nodes.length,one.doc_().nodes.length);
  // another one, opened at the same time; each changes something
  await two.run('cvOpen')({project_id:at.project,path:'Plan.canvas'});await two.settle();const id=two.doc_().nodes[0].id;two.run('cvPick')(two.e,[id]);two.frames();two.key('ArrowDown');two.key('n');two.doc.activeElement.value='From two';two.key('Escape');await save(two);
  one.tap(1,1,{},one.stage);one.key('n');one.doc.activeElement.value='Write it\nin plain words';one.key('Escape');const before=await rev();lose=true;await save(one);assert.match(one.said.at(-1),/never saved twice/);assert.equal(await rev(),before+1);await save(one);assert.equal(await rev(),before+1,'the lost one is not saved again');assert.equal(one.e.state.textContent,'Saved');
  let now=await file();assert.equal(now.nodes.filter(n=>n.text==='From two').length,1);assert.equal(now.nodes.filter(n=>n.text&&n.text.startsWith('Write it')).length,1);assert.equal(now.nodes[0].y,two.box(id).y);assert.match(one.e.news.textContent,/changed this canvas/);
  // a card that becomes a task
  one.key('Escape');one.run('cvPick')(one.e,[now.nodes.find(n=>n.text&&n.text.startsWith('Write it')).id]);one.run('cvMake')(one.e);await one.button(one.doc.querySelector('.cv-make'),'Make 1 task').onclick(one.ev('click'));await one.settle();now=await file();
  const link=now.nodes.filter(n=>n.type==='link').at(-1).url,t=await ask('board_task_get',{id:link.split('/').pop()});assert.equal(t.title,'Write it');assert.match(t.detail,/in plain words\n\nFrom the canvas Plan\.canvas\./);
  // the tool finds the newest, and what is refused says why
  const out=one.el('div');one.doc.body.append(out);one.env.renderPreview=async()=>{};await one.run('cvTool')(out,at.project);assert(out.textContent.includes('Plan.canvas'));
  await ask('patch_files',{project_id:at.project,base_revision:await rev(),summary:'Broken by hand',edits:[{path:'Plan.canvas',content:'{"nodes":['}]});one.run('cvPick')(one.e,[id]);one.key('ArrowDown');await save(one);assert.match(one.said.at(-1),/not a canvas that can be read/);
  console.log('canvas live: ok');process.exit(0);
})().catch(e=>{console.error(e);process.exit(1)});
