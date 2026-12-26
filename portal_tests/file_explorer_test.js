// node portal_tests/file_explorer_test.js (hub_tests/widget_cases.py runs it)
// The file explorer's list (static/js/file-explorer.js, 1.285.0): what kind each file is, folders with their size, the headings that sort and
// turn round, the filter, and going into a folder and back.
const assert=require('node:assert/strict');
const {env,settle}=require('./portal_data_env.js');
(async()=>{
  const p=env([],{ids:{'files-body':'div'},pre:"var window=globalThis;document.createElementNS=(ns,t)=>document.createElement(t);function prefGet(k,f){return f}function prefSet(){}function run(f){return f}var requestAnimationFrame=f=>f()"});
  p.load('js/file-explorer.js');
  const kind=n=>{const k=p.run('fxKind')(n);return k.tone+' '+k.label};
  assert.deepEqual(['app.py','README.md','a.PNG','Dockerfile','data.json','x.zip','thing.qqq','noext'].map(kind),['code Python','doc Markdown','media Image','data Dockerfile','data JSON','pack Archive','other QQQ file','other File']);
  p.env.files=['b.md','a.py','src/one.py','src/two.py','docs/guide.md'];p.env.sizes={'b.md':900,'a.py':100,'src/one.py':5000,'src/two.py':10,'docs/guide.md':20};p.env.picked=[];
  const v=p.run('fxView({onFile:async f=>{picked.push(f)}})');v.setTree(p.run('fxTree(files,sizes)'));
  const rows=()=>v.node.querySelectorAll('.fx-row').map(r=>r.querySelector('.file-base').textContent),head=k=>v.node.querySelectorAll('.fx-col').find(b=>b.dataset.sort===k);
  assert.deepEqual(rows(),['docs','src','a.py','b.md'],'folders first');
  head('size').onclick();assert.deepEqual(rows(),['src','docs','b.md','a.py'],'the largest first');assert.equal(head('size').attrs['aria-pressed'],'true');
  head('size').onclick();assert.deepEqual(rows(),['docs','src','a.py','b.md'],'and turned round');
  v.node.querySelectorAll('.fx-row')[1].onclick();assert.deepEqual(rows(),['..','two.py','one.py']);
  await v.node.querySelectorAll('.fx-row')[1].onclick();await settle();assert.deepEqual([...p.env.picked],['src/two.py']);
  v.node.querySelectorAll('.fx-row')[0].onclick();assert.equal(rows().length,4,'back up');
  const find=v.node.querySelector('input');find.value='one';find.oninput();await p.advance(200);assert.deepEqual(rows(),['one.py']);
  console.log('file explorer: ok');
})().catch(e=>{console.error(e);process.exit(1)});
