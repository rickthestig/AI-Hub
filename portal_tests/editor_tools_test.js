// node portal_tests/editor_tools_test.js [<hub address> <json>] (hub_tests/editor_tools_cases.py runs it, alone and against its own local hub)
// Hub 1.304.0: static/js/editor-tools.js with the real file-editor.js, markdown.js and drop-upload.js on the stand-in page of canvas_page.js, whose text box
// gets a selection and setRangeText here. It has no layout, so where things stand on the screen is for portal_tests/layout_check.py.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),{page}=require('./canvas_page.js');
const read=f=>fs.readFileSync(path.join(__dirname,'..','static','js',f),'utf8'),same=(a,b,m)=>assert.equal(JSON.stringify(a),JSON.stringify(b),m),wait=ms=>new Promise(r=>setTimeout(r,ms||15));
function open(o={}){
  const calls=[],store=o.store||new Map(),h={api:o.api,calls,answer:o.answer||(()=>({}))};
  const p=page({api:async(op,a)=>{calls.push([op,JSON.parse(JSON.stringify(a||{}))]);return o.api?o.api(op,a):h.answer(op,a)},store,may:()=>true}),{env}=p,on={};
  const make=env.el;env.el=(t,x,c)=>{const n=make(t,x,c);if(t==='textarea'){
    let v='';n.selectionStart=n.selectionEnd=0;Object.defineProperty(n,'value',{get:()=>v,set(x){v=String(x);n.selectionStart=n.selectionEnd=v.length}});
    n.dispatchEvent=e=>n.dispatch(e);n.setSelectionRange=(a,b)=>{n.selectionStart=a;n.selectionEnd=b};n.setRangeText=(t,a,b)=>{const w=v.slice(0,a)+t+v.slice(b);v=w;n.selectionStart=n.selectionEnd=a+t.length}}if(t==='input')n.select=()=>{};return n};
  env.addEventListener=(t,f)=>{(on[t]=on[t]||[]).push(f)};env.Event=function(type){return p.ev(type)};env.performance={now:()=>0};env.getComputedStyle=()=>({lineHeight:'20px',overflowY:'visible'});env.Blob=Blob;env.Uint8Array=Uint8Array;
  env.FileReader=class{readAsDataURL(b){b.arrayBuffer().then(x=>{this.result='data:;base64,'+Buffer.from(x).toString('base64');this.onload()})}};env.MutationObserver=class{observe(){}};env.requestAnimationFrame=f=>setTimeout(f,0);
  let who=o.who||'hub-account';env.portalWho=async()=>who==='hub-account'?{hub_account:true}:who?{user:who}:null;env.skelRows=()=>[];env.location.pathname=o.path||'/ai/';
  p.run('window.dropUploadNoStart=true;var prefs={};prefGet=(k,f)=>k in prefs?prefs[k]:f;prefSet=(k,v)=>{prefs[k]=v};');
  const cut=(f,a,b)=>{const s=read(f);return s.slice(s.indexOf(a),s.indexOf(b,s.indexOf(a)))};
  p.run(cut('projects.js','async function sha256','// 1.219.0'));p.run(read('drop-upload.js'));
  p.run("function diffLines(t){return t.split('\\n').map(x=>({cls:x[0]==='+'?'dl-add':x[0]==='-'?'dl-del':'',o:'',n:'',text:x}))}function diffRow(c,o,n,t){return el('span',t,c)}");
  env.duPut=async(id,hash,bytes)=>{h.put=h.put||[];h.put.push([id,hash,bytes.byteLength]);if(o.put)await o.put(id,hash,bytes)};p.run('duPut=globalThis.duPut');
  p.run('edAfterSave=undefined;edInit=undefined');
  let src=read('file-editor.js');src=src.replace(/^let ed=null;/m,'var ed=null;').replace(/\nedInit\(\);\s*$/,'\n').replace(/^const edAccessCache/m,'var edAccessCache');p.run(src);p.run('edAfterSave=async()=>{};edDeployNote=()=>{};');p.run(read('editor-tools.js'));
  const D=()=>p.run('ed').dialog,ta=()=>p.run('ed').ta,two=()=>p.run('ed').two,t={h,p,env,store,on,D,ta,two,said:p.said,asked:p.asked,answers:p.answers,calls,
    saves:()=>calls.filter(c=>c[0]==='patch_files'&&!c[1].dry_run).map(c=>c[1]),
    edit:async(file,...x)=>{env.f_={project_id:'P',revision:1,path:'notes/a.md',hash:'h',size:9,parts:false,...file};env.x_=x;await p.run('edOpen(f_,...x_)');await wait()},
    type:async(text,a)=>{const n=ta();n.value=text;n.selectionStart=n.selectionEnd=a??text.length;n.dispatch(p.ev('input'));await wait(5)},
    sel:(a,b)=>ta().setSelectionRange(a,b??a),
    key:(k,m={},node)=>{const e=p.ev('keydown',{key:k,...m});(node||ta()).dispatch(e);return e.defaultPrevented},
    press:async(label,root)=>{await p.button(root||D(),label).click();await wait(20)},
    go:async()=>{await p.run('ed').go.click();await wait(30)},
    flat:n=>(n||D()).textContent.replace(/\s+/g,' '),leave:()=>{for(const f of on.pagehide||[])f()},drafts:()=>[...store.keys()].filter(k=>k.startsWith('aihub.editor.draft|'))};
  return t;
}
/* A small hub: revisions of files, a merge that refuses when the text on the hub is another one than the base, and what it was asked. */
function hub(files,o={}){
  const revs=[{...files}],get=r=>revs[r-1],last=()=>revs.length,k={revs,access:{may_edit:true,why:'',review:'save',locks:'off',edit_max:1048576,archived:false},push:f=>{revs.push({...revs.at(-1),...f});for(const x of Object.keys(f))if(f[x]===null)delete revs.at(-1)[x]}};
  k.api=async(op,a)=>{
    if(o.before)await o.before(op,a);
    if(op==='file_edit_access')return {...k.access,revision:last()};
    if(op==='get_project')return {id:'P',name:'Paper',revision:last(),manifest:Object.fromEntries(Object.entries(get(a.revision||last())).map(([p,t])=>[p,'h:'+t]))};
    if(op==='read_file'){const t=get(a.revision)[a.path];if(t===undefined)throw Error('File not found');return a.include_text===false?{content_base64:'AAAA'}:{text:t,size:t.length}}
    if(op==='check_interference')return {locks:[],reasons:[]};
    if(op==='file_edit_regions'){const now=get(last())[a.path];if(now===undefined)return {revision:last(),deleted:true};return {revision:last(),latest:now,pieces:k.pieces(get(a.base_revision)[a.path]||'',now,a.text)}}
    if(op==='patch_files'){
      const e=a.edits[0],now=get(last())[e.path],was=get(a.base_revision)[e.path],clash=now!==was&&a.base_revision!==last();
      if(a.dry_run)return clash?{would_merge:false,conflicts:[{path:e.path}]}:{diff:'-x\n+'+e.content};
      if(clash)throw Error('Conflict: nothing saved. 1 file(s) could not be merged');
      k.push(Object.fromEntries(a.edits.map(x=>[x.path,x.content??'blob '+x.hash])));if(o.lost&&o.lost()){const x=Error('Could not reach the hub.');x.unreachable=true;throw x}return {revision:last()};
    }
    return {};
  };
  return k;
}
const pic=(name,type='image/png',bytes='PNG!')=>{const b=Buffer.from(bytes);return {name,type,size:b.length,arrayBuffer:async()=>b.buffer.slice(b.byteOffset,b.byteOffset+b.length)}};
module.exports={open,hub,pic,wait};
async function live(url,at){
  const p=open({api:async(op,args={})=>{const r=await fetch(url+'/api/rpc',{method:'POST',headers:{'Content-Type':'application/json','X-AI-Request':'1',Origin:'https://hub.test',Authorization:'Bearer web-secret'},body:JSON.stringify({op,args})}),d=await r.json();if(!r.ok)throw Error(d.error);return d},
    put:async(id,hash,bytes)=>{const r=await fetch(`${url}/api/blob/${hash}?project=${id}`,{method:'PUT',headers:{'Content-Type':'application/octet-stream','X-AI-Request':'1',Origin:'https://hub.test',Authorization:'Bearer web-secret'},body:bytes});if(!r.ok)throw Error(await r.text())}});
  const ask=p.h.api,till=async(test,what)=>{for(let i=0;i<400;i++){if(test())return;await wait(20)}throw Error('never: '+what+' '+p.said.join(' | ')+' '+(p.p.run('!!ed')?p.flat():''))},f={project_id:at.project,path:'notes/day.md',revision:1};
  const save=(rev,text)=>ask('patch_files',{project_id:at.project,base_revision:rev,summary:'An agent',edits:[{path:'notes/day.md',content:text}]}),text=async()=>(await ask('read_file',{project_id:at.project,path:'notes/day.md',include_base64:false})).text;
  // a picture and its words in one revision, Windows line ends kept
  await p.edit(f,false,false,{line:3,how:'hit'});await till(()=>p.p.run('!!ed'),'the editor');assert.equal(p.ta().value.slice(p.ta().selectionStart).split('\n')[0],'two');
  p.env.fs=[pic('image.png')];await p.p.run('ed2Pictures(ed,fs)');assert.match(p.ta().value,/!\[Screenshot\]\(screenshot-[\d-]+\.png\)two/);
  await p.go();await till(()=>/Saved with it: notes\/screenshot/.test(p.flat()),'the review');await p.go();await till(()=>p.p.run('!ed'),'saved');
  let g=await ask('get_project',{project_id:at.project,history:false});assert.equal(g.revision,2);assert.equal(Object.keys(g.manifest).filter(x=>/^notes\/screenshot-.*\.png$/.test(x)).length,1);assert.match(await text(),/^# Day\r\n\r\n!\[/);
  // two people on the same line and on others: one place to choose, the rest is put together by the hub
  const now=await text(),L=now.split('\r\n');await p.edit({...f,revision:2});await till(()=>p.p.run('!!ed'),'the editor');await p.type(p.ta().value.replace('three','THREE mine').replace('five','five mine'));
  const other=L.map(x=>x==='three'?'three theirs':x==='# Day'?'# Their day':x).join('\r\n');await save(2,other);
  await p.go();await till(()=>/Choose what stays/.test(p.flat()),'the choice');assert(p.p.run('ed').go.hidden);assert.match(p.flat(),/THREE mine.*three theirs/);await p.press('Both');assert(!p.p.run('ed').go.hidden);await p.go();
  await till(()=>p.p.run('ed').mode==='review'&&/Summary for the history/.test(p.flat()),'the review after it');await p.go();await till(()=>p.p.run('!ed'),'saved again');
  assert.equal(await text(),other.replace('three theirs','three theirs\r\nTHREE mine').replace('five','five mine'));same(p.drafts(),[]);
  // deleted meanwhile
  g=await ask('get_project',{project_id:at.project,history:false});await p.edit({...f,revision:g.revision});await till(()=>p.p.run('!!ed'),'the editor');await p.type('Mine alone\n');await ask('patch_files',{project_id:at.project,base_revision:g.revision,summary:'Gone',edits:[{path:'notes/day.md',delete:true}]});
  await p.go();await till(()=>/was deleted, or moved/.test(p.flat()),'deleted');await p.press('Make it again with my text');await till(()=>p.p.run('ed').mode==='review'&&/Summary/.test(p.flat()),'the review');await p.go();await till(()=>p.p.run('!ed'),'made again');assert.equal(await text(),'Mine alone\r\n');
  console.log('editor tools, live: ok');process.exit(0);
}
if(require.main===module)(async()=>{
if(process.argv[2])return live(process.argv[2],JSON.parse(process.argv[3]));
let t=open(),F=t.env,run=t.p.run;
/* ---- the text helpers ---- */
const find=run('ed2Find');same(find('Aa aa AA','aa'),[[0,2],[3,2],[6,2]]);same(find('Aa aa AA','aa',{match:true}),[[3,2]]);same(find('cat concat cat_ cat.','cat',{word:true}),[[0,3],[16,3]]);same(find('a.b axb (x) [y]\\','a.b'),[[0,3]]);
for(const q of ['(x)','[y]','\\','$^*+?{}|/-']){assert.doesNotThrow(()=>find('(x) [y]\\ $^*+?{}|/-',q));assert.equal(find('(x) [y]\\ $^*+?{}|/-',q).length,1,q)}same(find('x','') ,[]);
const all=(s,q,by)=>{const r=run('ed2All')(s,find(s,q),by);return s.slice(0,r.from)+r.text+s.slice(r.to)};assert.equal(all('a b a b','b','$& $1'),'a $& $1 a $& $1');assert.equal(all('aaa','a',''),'');
const put=(s,r)=>r&&[s.slice(0,r.from)+r.text+s.slice(r.to),r.start,r.end],at=s=>{const i=s.indexOf('|'),j=s.indexOf('|',i+1),v=s.replace(/\|/g,'');return [v,i,j<0?i:j-1]},show=x=>x&&(x[1]===x[2]?x[0].slice(0,x[1])+'|'+x[0].slice(x[1]):x[0].slice(0,x[1])+'|'+x[0].slice(x[1],x[2])+'|'+x[0].slice(x[2]));
const enter=s=>show(put(at(s)[0],run('ed2Enter')(...at(s)))),tab=(s,back)=>show(put(at(s)[0],run('ed2Tab')(...at(s),back))),mark=(s,m)=>show(put(at(s)[0],run('ed2Mark')(...at(s),m))),link=s=>show(put(at(s)[0],run('ed2Link')(...at(s))));
for(const [a,b] of [['- one|','- one\n- |'],['  * one| two','  * one\n  * | two'],['9. nine|','9. nine\n10. |'],['- [x] done|','- [x] done\n- [ ] |'],['> said|','> said\n> |'],['> - a|','> - a\n> - |'],['- a\n- |','- a\n|'],['> a\n> |','> a\n|'],['plain|',null],['|- one',null],['```\n- code|',null],['```\nx\n```\n- list|','```\nx\n```\n- list\n- |']])assert.equal(enter(a),b,a);
for(const [a,b,back] of [['- a|','  - a|'],['1. a|','   1. a|'],['  - a|','- a|',true],['   1. a|','1. a|',true],['- a|','- a|',true],['word|',null],['|- a - b|',null]])assert.equal(tab(a,!!back),b,a);
for(const [a,m,b] of [['a |bold| c','**','a **|bold|** c'],['a **|bold|** c','**','a |bold| c'],['a |**bold**| c','**','a |bold| c'],['a wo|rd c','**','a **wo|rd** c'],['a **wo|rd** c','**','a wo|rd c'],['a | c','**','a **|** c'],['a **|** c','**','a | c'],['|x |','*','*|x|* '],['**|x|**','*','***|x|***'],['***|x|***','**','*|x|*'],['*|x|*','*','|x|'],['|- a\n- b|','**','|- **a**\n- **b**|'],['|- **a**\n- **b**|','**','|- a\n- b|']])assert.equal(mark(a,m),b,a+' '+m);
for(const [a,b] of [['see |this| now','see [this](|) now'],['|https://x.test/a|','[|](https://x.test/a)'],['go |','go [|]()']])assert.equal(link(a),b);
const where=run('ed2LineOf'),DOC='# Plan\n\nFirst words here\nsecond part.\n\n- [ ] Buy [milk](a.md)\n- Again\n\n## Again\n\nAgain\n';assert.equal(where(DOC,'Plan'),1);assert.equal(where(DOC,'First words here'),3);assert.equal(where(DOC,'Buy milk'),6);assert.equal(where(DOC,'Again',.4),7);assert.equal(where(DOC,'Again',1),11);assert.equal(where(DOC,'nowhere'),0);assert.equal(where(DOC,''),0);
const join=(p,k)=>run('ed2Join')(p,k),PC=[{same:'a\n'},{clash:[2,2],mine:'M',theirs:'T\n'},{same:'c\n'},{clash:[4,4],mine:'',theirs:'Z'}];assert.equal(join(PC,['mine','mine']),'a\nM\nc\n');assert.equal(join(PC,['theirs','theirs']),'a\nT\nc\nZ');assert.equal(join(PC,['both','both']),'a\nT\nM\nc\nZ\n');
assert.equal(run('ed2Href')("a b (1)'.png"),'a%20b%20%281%29%27.png');
/* ---- opening where you were, finding, replacing ---- */
const TEXT='one\ntwo two\nthree\nTwo\n';let k=hub({'notes/a.md':TEXT,'app.py':'x = 1\ny = 2\n','README.md':'# R','notes/Old.png':'png'});t=open({api:k.api});await t.edit({},false,false,{line:3,how:'top'});
assert.equal(t.ta().selectionStart,12,'the third line');assert(t.p.run('ed').wrap,'Markdown wraps');t.p.run('edClose()');await t.edit({path:'app.py'});assert(!t.p.run('ed').wrap,'code does not on a wide screen');assert.equal(t.ta().selectionStart,0);assert(!t.p.$('ed2-format'),'no Markdown helpers in code');
await t.press('Wrap long lines');assert(t.p.run('ed').wrap&&t.p.run('ed').hl.hidden&&t.p.run('ed').code.classList.contains('is-wrap'),'numbers and colours step aside');t.p.run('edClose()');await t.edit({path:'app.py'});assert(t.p.run('ed').wrap,'and it is remembered');t.p.run('edClose()');
await t.edit();t.sel(4);assert(t.key('f',{ctrlKey:true}));const two=()=>t.two();assert(!two().bar.hidden);const q=two().box,fill=(i,v)=>{i.value=v;if(i.oninput)i.oninput()};fill(q,'two');assert.equal(two().said.textContent,'1 of 3');
assert.equal(two().marks.querySelectorAll('mark').length,3);assert.equal(two().marks.querySelectorAll('.on').length,1);t.key('Enter',{},q);assert.equal(two().said.textContent,'2 of 3');t.key('Enter',{},q);t.key('Enter',{},q);assert.equal(two().said.textContent,'1 of 3','round to the first');t.key('Enter',{shiftKey:true},q);assert.equal(two().said.textContent,'3 of 3');
await t.press('Match capital letters');assert.equal(two().said.textContent,'1 of 2');fill(q,'nowhere');assert.equal(two().said.textContent,'No match');await t.press('Next match');assert.equal(two().said.textContent,'No match');fill(q,'two');
two().by.value='2';t.key('Enter',{},two().by);assert.equal(t.ta().value,'one\n2 two\nthree\nTwo\n');assert.equal(two().said.textContent,'1 of 1');await t.press('Match capital letters');await t.press('Replace all');assert.equal(t.ta().value,'one\n2 2\nthree\n2\n');assert.equal(two().said.textContent,'Replaced 2');
const before=t.asked.length;assert(t.key('Escape',{},q));assert(two().bar.hidden&&t.p.run('!!ed')&&t.asked.length===before,'Escape closes the bar, not the editor');assert.equal(t.p.doc.activeElement,t.ta());
t.key('f',{metaKey:true});t.key('Escape');assert(two().bar.hidden,'also with the text in focus');t.key('g',{ctrlKey:true});assert.equal(two().row3.hidden,false);two().line.value='3';t.key('Enter',{},two().line);assert.equal(t.ta().selectionStart,8);assert(two().bar.hidden);t.key('g',{ctrlKey:true});two().line.value='999';t.key('Enter',{},two().line);assert.equal(t.ta().selectionStart,t.ta().value.length,'past the end: the last line');
// Edit after In the files (1.300.0): the lit line while it is on screen, else the first line that shows, also where only a part of a long file is drawn
{const p=t.p,box=p.el('div'),view=p.el('div'),rect=(top,h)=>()=>({top,bottom:top+h,height:h}),lines=[7,8,9].map((n,i)=>{const x=p.el('span','x','ww-line');x.dataset.line=String(n);x.getBoundingClientRect=rect(-20+20*i,20);return x});
  p.env.getComputedStyle=()=>({overflowY:'visible'});p.env.innerHeight=600;view.append(...lines);box.append(view);p.doc.body.append(box);box.getBoundingClientRect=rect(-20,60);box._ww={text:'x\n'.repeat(9),lines,view};
  lines[2].classList.add('ww-on');same(run('ed2At')(box),{line:9,how:'hit'});lines[2].classList.remove('ww-on');same(run('ed2At')(box),{line:8,how:'top'});box.remove()}
// typed in the text while the bar is open: counted again
t.key('f',{ctrlKey:true});fill(q,'three');await t.type('three three');await wait(350);assert.equal(two().said.textContent,'2 matches');
// a very large replacement keeps its own way back
await t.type('ab\n'.repeat(80000));fill(q,'ab');two().by.value='abc';const big=t.ta().value;await t.press('Replace all');assert.equal(t.ta().value.length,big.length+80000);assert.equal(two().said.textContent,'Replaced 80,000');t.ta().focus();assert(t.key('z',{ctrlKey:true}));assert.equal(t.ta().value===big,true);assert(!t.key('z',{ctrlKey:true}),'after that Undo is the browser\'s');
/* ---- Markdown by keys, preview, pictures ---- */
await t.type('- a');assert(t.key('Enter'));assert.equal(t.ta().value,'- a\n- ');assert(t.key('Tab'));assert.equal(t.ta().value,'- a\n  - ');t.sel(2,3);assert(t.key('b',{ctrlKey:true}));assert.equal(t.ta().value,'- **a**\n  - ');assert(t.key('k',{ctrlKey:true}),'and Jump to does not open');
await t.type('# Hello\n\n<script>x</script> [r](../README.md) ![o](Old.png)');await t.press('Preview');assert(!two().shown.hidden);assert.match(two().shown.textContent,/Hello/);assert.equal(two().shown.querySelectorAll('script').length,0);assert.equal(two().shown.querySelectorAll('.md-link').length,1);assert.match(two().shown.querySelectorAll('img')[0].src,/^data:image\/png;base64,AAAA/);
await t.type('# Other');await wait(260);assert.match(two().shown.textContent,/Other/);await t.press('Write');assert(two().shown.hidden);
const paste=(files,types=['Files'])=>{const e=t.p.ev('paste',{clipboardData:{files,types}});t.ta().dispatch(e);return e.defaultPrevented};
t.ta().value='See ';t.sel(4);assert(!paste([pic('x.png')],['text/plain','Files']),'cells of a table come as text');assert(paste([pic('image.png')]));await wait(40);assert.match(t.ta().value,/^See !\[Screenshot\]\(screenshot-[\d-]+\.png\)$/);assert(!t.h.put,'nothing goes up yet');
const drop=t.p.ev('drop',{dataTransfer:{files:[pic('old.PNG','image/png','two')],types:['Files']}});t.sel(0);t.D().dispatch(drop);await wait(40);assert(drop.defaultPrevented);assert.match(t.ta().value,/^!\[old-2\]\(old-2\.PNG\)See/,'a name that differs only in capitals is taken');
await t.press('Preview');await wait(20);assert.match(two().shown.querySelectorAll('img')[0].src,/^data:image\/png;base64,dHdv/,'seen before it is saved');
await t.type(t.ta().value.replace(/^!\[old-2\]\(old-2\.PNG\)/,''));await t.go();assert.match(t.flat(),/Saved with it: notes\/screenshot-/);assert.doesNotMatch(t.flat(),/old-2/,'a picture whose link was taken out is left out');assert(two().tools.hidden&&two().work.hidden);assert(!t.h.put);
await t.press('Back to editing');assert(!two().work.hidden);await t.go();await t.go();assert(t.p.run('!ed'),t.said.join('|'));let s=t.saves().at(-1);assert.equal(t.h.put.length,1);same(s.edits.map(e=>Object.keys(e)),[['path','content'],['path','hash']]);assert.equal(s.edits[1].hash,t.h.put[0][1]);same(t.drafts(),[],'gone after the save');
// given up: nothing was sent, nothing is kept; a file dropped on code is refused and stays in the portal
await t.edit({revision:2});paste([pic('b.png')]);await wait(40);t.answers.push(true);await t.press('Close');await wait(20);assert(t.p.run('!ed'));assert.equal(t.h.put.length,1);same(t.drafts(),[]);
await t.edit({path:'app.py',revision:2});const d2=t.p.ev('drop',{dataTransfer:{files:[pic('b.png')],types:['Files']}});t.D().dispatch(d2);assert(d2.defaultPrevented);assert.equal(t.ta().value,'x = 1\ny = 2\n');t.p.run('edClose()');
k.access.review='propose';await t.edit({revision:2});paste([pic('b.png')]);await wait(30);assert.match(t.said.at(-1),/a picture cannot go with them/);t.p.run('edClose()');k.access.review='save';
/* ---- drafts ---- */
const store=new Map();k=hub({'notes/a.md':'one\ntwo\n'});t=open({api:k.api,store});await t.edit();await t.type('one\ntwo mine\n');same(t.drafts(),[]);t.leave();same(t.drafts(),['aihub.editor.draft|/ai/|hub-account|P|notes/a.md']);
let u=open({api:k.api,store,who:'other'});await u.edit();assert.equal(u.ta().value,'one\ntwo\n','another account sees nothing of it');u.p.run('edClose()');assert.equal(t.drafts().length,1);u=open({api:k.api,store,path:'/hub2/'});await u.edit();assert.equal(u.ta().value,'one\ntwo\n','nor another hub');u=open({api:k.api,store:new Map(),who:null});u.env.portalWho=async()=>null;await u.edit();await u.type('x');u.leave();same(u.drafts(),[],'nobody known: nothing kept');
t=open({api:k.api,store});await t.edit();assert.equal(t.ta().value,'one\ntwo mine\n');assert.match(t.flat(),/What you typed before is back\./);await t.press('Start fresh');assert.equal(t.ta().value,'one\ntwo\n');same(t.drafts(),[]);
const undo=()=>t.env.undo_.action.run();t.p.run('var undo_=null;notice=(x,b,o)=>{if(o&&o.action)undo_=o}');t.p.run('edClose()');store.set('aihub.editor.draft|/ai/|hub-account|P|notes/a.md',JSON.stringify({rev:1,text:'one\ntwo mine\n',at:Date.now(),by:'x',pics:['notes/s.png']}));await t.edit();assert.match(t.flat(),/Pictures are not kept with it: add s\.png again/);await t.press('Start fresh');await undo();await wait();assert.equal(t.ta().value,'one\ntwo mine\n','Undo brings it back');
t.answers.push(false);await t.press('Close');assert(t.p.run('!!ed'));t.answers.push(true);await t.press('Close');assert(t.p.run('!ed'));same(t.drafts(),[],'discarded is discarded');
// put back as it was: nothing to keep. Too old: swept. In the file already: dropped without a word
await t.edit();await t.type('one\n');t.leave();await t.type('one\ntwo\n');t.leave();same(t.drafts(),[]);t.p.run('edClose()');const K='aihub.editor.draft|/ai/|hub-account|P|notes/a.md';store.set(K,JSON.stringify({rev:1,text:'old',at:Date.now()-31*86400000}));await t.edit();assert.equal(t.ta().value,'one\ntwo\n');same(t.drafts(),[]);t.p.run('edClose()');store.set(K,JSON.stringify({rev:1,text:'one\ntwo\n',at:Date.now()}));await t.edit();assert.doesNotMatch(t.flat(),/is back/);same(t.drafts(),[]);t.p.run('edClose()');store.set(K,'{');await t.edit();assert.equal(t.ta().value,'one\ntwo\n');t.p.run('edClose()');store.clear();
// on an older revision: the save goes through the same merge. That version gone: said
{const id='portal-edit-0123456789ab';store.set(K,JSON.stringify({rev:1,text:'one\ntwo mine\n',at:Date.now(),by:id}));await t.edit();assert.equal(t.p.run('ed.session'),id,'what comes back goes on under the session that holds its lock (1.306.1)');t.p.run('edClose()');store.set(K,JSON.stringify({rev:1,text:'one\ntwo mine\n',at:Date.now(),by:'x'}));await t.edit();assert.match(t.p.run('ed.session'),/^portal-edit-[0-9a-f]{12}$/);t.p.run('edClose()')}store.set(K,JSON.stringify({rev:1,text:'one\ntwo mine\n',at:Date.now(),by:'x'}));k.push({'notes/a.md':'ONE\ntwo\n'});await t.edit({revision:2});assert.equal(t.p.run('ed').base,1);assert.equal(t.p.run('ed').original,'one\ntwo\n');assert.match(t.flat(),/has changed since/);t.p.run('edClose()');store.set(K,JSON.stringify({rev:9,text:'mine',at:Date.now(),by:'x'}));await t.edit({revision:2});assert.equal(t.p.run('ed').base,2);assert.match(t.flat(),/no longer keeps the version you typed on/);t.p.run('edClose()');store.clear();
// a new file that was never saved: Jump to has it, and so has New file
await t.edit({path:'notes/new.md',hash:''},true);await t.type('Begun');t.leave();t=open({api:k.api,store});await wait();const jump=()=>t.p.run('window.jumpToExtras').flatMap(f=>f());assert.equal(jump().at(-1).label,'Go on with notes/new.md');await jump().at(-1).run();await wait(20);assert.equal(t.ta().value,'Begun');assert(t.p.run('ed').newFile);await t.go();await t.go();assert(t.p.run('!ed'),t.said.join('|'));assert.equal(k.revs.at(-1)['notes/new.md'],'Begun');same(t.drafts(),[]);
// a browser that keeps nothing says so once
t.env.localStorage.setItem=()=>{throw Error('full')};await t.edit({revision:3});await t.type('a');t.leave();t.leave();assert.equal(t.said.filter(x=>/cannot keep a copy/.test(x)).length,1);t.p.run('edClose()');
/* ---- a lost answer, a save in between, both on the same lines ---- */
k=hub({'notes/a.md':'one\ntwo\n'},{lost:()=>true});t=open({api:k.api});await t.edit();await t.type('one\ntwo mine\n');await t.go();await t.go();assert(t.p.run('!!ed'));assert.match(t.flat(),/Could not reach the hub/);t.leave();assert.equal(t.drafts().length,1,'still kept');k=hub({'notes/a.md':'one\ntwo\n'});k.pieces=()=>[{same:'one\n'},{clash:[2,2],base:'two\n',mine:'two mine\n',theirs:'two theirs\n'}];t=open({api:k.api});await t.edit();await t.type('one\ntwo mine\n');await t.go();k.push({'notes/a.md':'one\ntwo theirs\n'});await t.go();
assert.match(t.flat(),/Somebody else changed the same place/,'found when Save was pressed: the choice comes, nothing is lost');assert(t.p.run('ed').go.hidden);assert.equal(k.revs.length,2);
await t.press('Back to editing');assert.equal(t.ta().value,'one\ntwo mine\n');await t.go();await t.press('Mine');assert.match(t.flat(),/All chosen/);await t.press('Both');await t.go();assert.equal(t.p.run('ed').base,2);assert.equal(t.p.run('ed').mode,'review');await t.go();assert(t.p.run('!ed'));assert.equal(k.revs.at(-1)['notes/a.md'],'one\ntwo theirs\ntwo mine\n');
// theirs everywhere: nothing of yours is left, and no empty save
await t.edit({revision:3});await t.type('one\nmine\n');k.push({'notes/a.md':'one\ntwo theirs\n'});await t.go();await t.press('Theirs');await t.go();assert.match(t.said.at(-1),/Nothing of yours is left/);assert.equal(t.p.run('ed').mode,'edit');assert.equal(k.revs.length,4);t.p.run('edClose()');
// deleted; too alike to cut; the hub refuses to answer
await t.edit({revision:4});await t.type('mine\n');k.push({'notes/a.md':null});await t.go();assert.match(t.flat(),/was deleted, or moved/);await t.press('Make it again with my text');assert.equal(t.p.run('ed').mode,'review');await t.go();assert.equal(k.revs.at(-1)['notes/a.md'],'mine\n');
for(const p of [()=>null,()=>{throw Error('No')}]){k.pieces=p;await t.edit({revision:k.revs.length});await t.type('x'+k.revs.length);k.push({'notes/a.md':'y'+k.revs.length});await t.go();assert.match(t.flat(),/Copy my text/);t.p.run('edClose()')}
// Escape goes back from the choice, and asks nothing
k.pieces=()=>[{clash:[1,1],base:'a',mine:'b',theirs:'c'},{same:'\n'},{clash:[3,3],base:'a',mine:'b',theirs:'c'},{same:'\n'},{clash:[5,5],base:'a',mine:'',theirs:'c'}];await t.edit({revision:k.revs.length});await t.type('z');k.push({'notes/a.md':'q'});await t.go();assert.match(t.flat(),/3 places left/);assert.match(t.flat(),/\(taken out\)/);await t.press('Theirs',t.D().querySelector('.ed2-every'));assert(!t.p.run('ed').go.hidden,'one press for all');t.D().dispatch(t.p.ev('keydown',{key:'Escape'}));assert.equal(t.p.run('ed').mode,'edit');
/* ---- a picture whose name somebody else took while it was being written about; Start fresh while the hub cannot be reached; typing without a pause ---- */
let down=false;k=hub({'notes/a.md':'one\n'},{before:(op,a)=>{if(op==='patch_files'&&!a.dry_run&&a.edits.some(e=>e.hash&&k.revs.at(-1)[e.path]))throw Error('Conflict: nothing saved. 1 file(s) could not be merged');if(down&&op==='read_file')throw Error('Could not reach the hub.')}});
t=open({api:k.api});await t.edit();t.sel(0);{const e=t.p.ev('paste',{clipboardData:{files:[pic('photo.png')],types:['Files']}});t.ta().dispatch(e);await wait(40)}assert.match(t.ta().value,/^!\[photo\]\(photo\.png\)one/);
await t.go();k.push({'notes/photo.png':'theirs'});await t.go();assert(t.p.run('!!ed'));assert.match(t.flat(),/Somebody else added notes\/photo\.png meanwhile, so your picture is called photo-2\.png now/);assert.match(t.flat(),/Saved with it: notes\/photo-2\.png/);
await t.go();assert(t.p.run('!ed'),t.said.join('|'));assert.equal(k.revs.at(-1)['notes/photo.png'],'theirs');assert.match(k.revs.at(-1)['notes/a.md'],/^!\[photo\]\(photo-2\.png\)one/);assert(k.revs.at(-1)['notes/photo-2.png']);
{const slot='aihub.editor.draft|/ai/|hub-account|P|notes/a.md';t.store.set(slot,JSON.stringify({rev:3,text:'mine',at:Date.now(),by:'x'}));await t.edit({revision:3});assert.equal(t.ta().value,'mine');down=true;await t.press('Start fresh');assert(t.p.run('!ed'));assert.equal(JSON.parse(t.store.get(slot)).text,'mine','the hub did not answer: what was typed is still there');down=false;await t.edit({revision:3});assert.equal(t.ta().value,'mine');
t.store.clear();t.p.run('ed.two.since=Date.now()-6000;ed.two.keep=setTimeout(()=>{},9e5)');await t.type('mine, and on');await wait(20);assert.equal(JSON.parse(t.store.get(slot)).text,'mine, and on','kept without a pause');t.p.run('edClose()')}
/* ---- where you were reading: JSON set out, a log, the line that Find in files opened, Markdown with a drawing ---- */
t=open();{
  const el=t.p.el,place=(n,top,h=20)=>{n.getBoundingClientRect=()=>({left:0,right:500,width:500,top,bottom:top+h,height:h});return n},box=(text,top,...kids)=>{const b=place(el('div'),top,5000);b._ww={text};b.append(...kids);t.env.b_=b;return t.p.run('ed2At(b_)')};
  const row=(cls,top,own)=>Object.assign(place(el('div',undefined,cls),top),own),J='{\n "a": 1,\n "b": 2\n}',up={},n=k=>({k,a:k+5,up});
  same(box(J,0,row('rd-row',20,{_n:{k:-1,a:0,up:null}}),row('rd-row rd-on',40,{_n:n(J.indexOf('"b"'))})),{line:3,how:'hit'});assert.equal(box(J,0,row('rd-row rd-on',20,{_n:{k:-1,a:0,up:null}}),row('rd-row',40,{_n:n(3)})),null,'nothing chosen, nothing scrolled');
  same(box('x\n'.repeat(900),-900,row('rd-l',-40,{_line:498}),row('rd-l',10,{_line:499})),{line:500,how:'top'});
  const line=(i,top,on)=>{const l=row('ww-line'+(on?' ww-on':''),top);l.dataset.line=String(i);return l};same(box('a\nb\nc\n',0,line(1,0),line(2,20,true),line(3,40)),{line:2,how:'hit'});same(box('a\nb\nc\n',-30,line(1,-30),line(2,-10),line(3,20)),{line:2,how:'top'});
  const md=place(el('div',undefined,'md-body'),-500,2000),fig=el('figure',undefined,'dg');fig.append(place(el('p','Flowchart with 2 boxes'),5));md.append(place(el('p','Up'),-100),fig,place(el('p','x²'),60),place(el('p','After the drawing'),90));same(box('Up\n\n$x^2$\n\nAfter the drawing\n',-500,md),{line:5,how:'top'});
  const at=Date.now();run=t.p.run;t.env.x_=']('.repeat(190000);run("ed2LineOf(x_,'word')");assert(Date.now()-at<4000,'a line of half links: '+(Date.now()-at));
}
console.log('editor tools: ok');process.exit(0);
})().catch(e=>{console.error(e);process.exit(1)});
