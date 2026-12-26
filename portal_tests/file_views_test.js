// node portal_tests/file_views_test.js (hub_tests/guided_review_cases.py runs it)
// Hub 1.243.0: tables, notebooks and PDFs in the file preview (static/js/file-views.js and files.js) on a stand-in page. The parsers on quoted
// cells, other separators and hostile input; sorting; a large table read in parts; a notebook whose HTML, scripts and widgets never reach the
// page as anything but words; a PDF offered as a download without being fetched; and plain words when a file is too large.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {env,settle}=require('./portal_data_env.js');
const same=(a,b,m)=>assert.equal(JSON.stringify(a),JSON.stringify(b),m);
const IDS={};const src=fs.readFileSync(path.join(__dirname,'../static/js/files.js'),'utf8');
for(const m of src.matchAll(/\$\('([\w-]+)'\)/g))IDS[m[1]]='div';
function page(){   // with the globals a browser has and the stand-in lacks
  const p=env([],{ids:{...IDS,box:'div'}});
  Object.assign(p.env,{btoa:t=>Buffer.from(t,'latin1').toString('base64'),TextEncoder,Intl,Uint8Array,syntaxFor:()=>'',NodeFilter:{SHOW_TEXT:4},requestAnimationFrame:f=>f(),__AIHUB_BUNDLED:1});
  p.document.createTreeWalker=()=>({nextNode:()=>null});p.document.createDocumentFragment=()=>p.make('div');
  for(const f of ['js/markdown.js','js/files.js','js/file-views.js'])p.load(f);
  return p;
}
(async()=>{
  const p=page(),call=(f,...a)=>{p.env.args_=a;return p.run(`${f}(...args_)`)};
  same(call('fvCsv','a,"b, ""c""\nd",e\r\n1,,3\n\n4,5,',',').rows,[['a','b, "c"\nd','e'],['1','','3'],['4','5','']]);
  assert(call('fvCsv','a,"open\nend',',').open);same(call('fvCsv',String.fromCharCode(0xFEFF)+'x;y\n1;2',';').rows[0],['x','y']);
  same([call('fvSplitter','a.csv','x;y;z\n1,5;2;3\n'),call('fvSplitter','a.csv','x,y\n1,2\n'),call('fvSplitter','a.tsv','x,y'),call('fvSplitter','a.csv','one\ntwo\n')],[';',',','\t',',']);
  same(call('fvSorted',[['10'],['b'],[''],['9'],['1,200'],['A2'],['a10']],0,false).map(r=>r[0]),['9','10','1,200','A2','a10','b','']);same(call('fvSorted',[['1'],['3'],[],['2']],0,true).map(r=>r[0]),['3','2','1',undefined]);
  const t0=Date.now();call('fvCsv','"'.repeat(300001),',');call('fvCsv',',"'.repeat(200000),',');call('fvSplitter','x.csv','"'.repeat(2e6));assert(Date.now()-t0<3000,'hostile quotes stay quick');
  // A table: the header row, numbers to the right, sort by pressing a heading, the raw text one press away.
  const box=()=>p.nodes.box,file=(path,size,o={})=>({project_id:'p',revision:3,path,hash:'h',size,parts:false,...o});
  const show=async(f,answer)=>{p.env.answer_=answer;p.run('auto=(op,a)=>answer_(op,a)');p.env.file_=f;p.run('renderPreview($("box"),file_).catch(e=>toasts.push(e.message))');await settle()};
  const text=t=>()=>({text:t,size:t.length});
  await show(file('d.csv',40),text('name,score\nAna,9\nBo,10\nCy,\n'));
  const cells=()=>box().querySelectorAll('tbody tr').map(r=>r.children.map(c=>c.textContent)),press=async b=>{p.fire(b,'click');await settle()};
  same(cells(),[['Ana','9'],['Bo','10'],['Cy','']]);assert(p.flat('box').includes('3 rows, 2 columns'));
  same(box().querySelectorAll('th').map(t=>t.classList.contains('fv-num')),[false,true],'a heading stands over its numbers (hub 1.307.0)');
  await press(p.button('box',/^score/));await press(p.button('box',/^score/));same(cells().map(r=>r[0]),['Bo','Ana','Cy']);assert.equal(box().querySelectorAll('th')[1].getAttribute('aria-sort'),'descending');
  await press(p.button('box',/^score/));same(cells().map(r=>r[0]),['Ana','Bo','Cy']);
  await press(p.button('box','Raw text'));assert.equal(box().querySelector('.preview-text').textContent,'name,score\nAna,9\nBo,10\nCy,\n');await press(p.button('box','Table'));
  await show(file('n.csv',10),text('1,2\n3,4\n'));assert(p.flat('box').includes('Column 1'));same(cells().length,2);
  await show(file('many.csv',10),text('n\n'+Array.from({length:450},(_,i)=>i).join('\n')));assert.equal(cells().length,200);await press(p.button('box',/Show 200 more of 250/));assert.equal(cells().length,400);
  await show(file('bad.csv',10),text('h\n<img src=x onerror=alert(1)>\n=cmd()\n'));same(cells()[0],['<img src=x onerror=alert(1)>']);assert(!box().querySelector('img'));   // shown as text
  // A large one: its first rows without fetching it whole, then the next.
  const asked=[];await show(file('big.csv',9e6),(op,a)=>{asked.push(a);const from=a.start_line;return {text:Array.from({length:1000},(_,i)=>from===1&&i===0?'id,v\n':`${from+i},x\n`).join(''),start_line:from,line_count:1000,total_lines:5000}});
  same([asked[0].start_line,asked[0].line_count,asked.length],[1,1000,1]);assert(p.flat('box').includes('a large file: 1000 of 5000 lines read'));await press(p.button('box',/^id/));assert(p.flat('box').includes('only these are sorted'));
  await press(p.button('box','Read the next 1000 lines'));assert.equal(asked[1].start_line,1001);assert(p.flat('box').includes('1999 rows read so far'));
  p.run('calls.length=0');await show(file('huge.csv',9e7),()=>{throw Error('asked')});assert(p.flat('box').includes('Too large to preview here')&&p.flat('box').includes('Download'));assert.equal(p.run('calls').length,0);
  // A PDF is never fetched or framed.
  await show(file('a.pdf',900),()=>{throw Error('asked')});assert(p.flat('box').includes('A PDF: download it to read it.')&&p.flat('box').includes('can hold scripts'));assert.equal(p.run('calls').length,0);assert(!box().querySelector('iframe'));
  // A notebook.
  const png=Buffer.from('png').toString('base64'),esc=String.fromCharCode(27),nb={nbformat:4,metadata:{language_info:{name:'python',file_extension:'.py'}},cells:[
    {cell_type:'markdown',source:['# Title\n','<script>alert(1)</script> [x](javascript:alert(1))']},
    {cell_type:'code',execution_count:3,source:'print(1)',outputs:[{output_type:'stream',name:'stdout',text:['1\n',esc+'[31mred'+esc+'[0m']},{output_type:'display_data',data:{'image/png':png,'text/plain':'<Figure>'}},
      {output_type:'execute_result',data:{'text/html':'<script>alert(2)</script><b>table</b>','text/plain':'   a\n0  1'}},{output_type:'display_data',data:{'application/javascript':'alert(3)'}},{output_type:'display_data',data:{'image/png':'"><script>'}},
      {output_type:'display_data',data:{'image/svg+xml':'<svg onload="alert(4)"/>'}},{output_type:'display_data',data:{'application/vnd.jupyter.widget-view+json':{model_id:'x'},'text/plain':'IntSlider()'}},{output_type:'error',ename:'ValueError',evalue:'no',traceback:[esc+'[0;31mTraceback'+esc+'[0m']},null,{output_type:'stream',text:'z'.repeat(30000)}]},
    {cell_type:'raw',source:'as is'},{cell_type:'code',source:'',outputs:'odd'},7]};
  await show(file('n.ipynb',5000),text(JSON.stringify(nb)));let flat=p.flat('box');
  for(const want of ['4 cells, 2 with code (python). To read only: nothing in it runs here.','Title','In [3]','print(1)','red','   a\n0  1','This cell also made a web page. It is not shown here','This cell also made a script.','an interactive part','IntSlider()','ValueError: no','Traceback','as is'])assert(flat.includes(want),want+'\n'+flat);
  assert(!flat.includes('alert(2)')&&!flat.includes('alert(3)')&&!flat.includes(esc));
  const tags=new Set(p.walk(box()).map(n=>n.tag));for(const t of ['script','iframe','object','embed','b'])assert(!tags.has(t),t);
  const pics=box().querySelectorAll('img').map(i=>i.src);same(pics,['data:image/png;base64,'+png,'data:image/svg+xml;base64,'+Buffer.from('<svg onload="alert(4)"/>').toString('base64')]);   // in <img>, where a script in an SVG does not run
  assert(!box().querySelectorAll('a').some(a=>/javascript/i.test(String(a.href))));await press(p.button('box',/Show all of it \(30/));assert(p.flat('box').includes('z'.repeat(30000)));
  await show(file('old.ipynb',500),text(JSON.stringify({nbformat:3,worksheets:[{cells:[{cell_type:'heading',level:2,source:'Old'},{cell_type:'code',input:['x=1'],prompt_number:1,outputs:[{output_type:'pyout',text:['1'],html:['<b>1</b>']}]}]}]})));flat=p.flat('box');assert(flat.includes('Old')&&flat.includes('x=1')&&flat.includes('a web page'));
  for(const [t,why] of [['{oops','not valid JSON'],['{"a":1}','does not hold a notebook'],['null','does not hold a notebook'],['{"cells":[]}','has no cells']]){await show(file('x.ipynb',10),text(t));assert(p.flat('box').includes(why),why)}
  // Everything else as before.
  await show(file('a.txt',5),text('hello'));assert.equal(box().querySelector('.preview-text').textContent,'hello');await show(file('b.txt',5e6),()=>{throw Error('asked')});assert(p.flat('box').includes('this kind of file shows up to'));
  console.log('file views: ok');
})().catch(e=>{console.error(e);process.exitCode=1});
