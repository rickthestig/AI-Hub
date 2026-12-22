// node portal_tests/graph_focus_test.js (hub_tests/portal_cases.py runs it)
// Hub 1.209.0 (UX-22; static/js/graph-focus.js): the graph starts at the selected file with one hop, two hops or everything; kind boxes
// filter the drawing and the list alike; nothing is added that graph_view did not return.
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const {mk}=require('./stand_in_dom.js')();
const env={el:mk};vm.createContext(env);
vm.runInContext(fs.readFileSync(__dirname+'/../static/js/graph-focus.js','utf8'),env);
const n=(id,kind,path)=>({id,kind,label:path||id,path});
const v={nodes:[n('f:a','file','src/a.py'),n('t:a','test','tests/test_a.py'),n('s:api','service'),n('p:other','project'),n('f:b','file','src/b.py')],
  edges:[{source:'f:a',target:'t:a',kind:'tested by'},{source:'f:a',target:'s:api',kind:'part of'},{source:'s:api',target:'p:other',kind:'used by'},{source:'f:b',target:'s:api',kind:'part of'}],counts:{}};
const ids=x=>x.nodes.map(n=>n.id).sort().join(',');
const one=env.grFocus(v,{focus:['src/a.py']});
assert.equal(ids(one),'f:a,s:api,t:a','one hop');
assert(one.edges.every(e=>one.nodes.some(n=>n.id===e.source)&&one.nodes.some(n=>n.id===e.target)),'the list holds only edges between shown nodes');
assert.equal(ids(env.grFocus(v,{focus:['src/a.py'],hops:2})),'f:a,f:b,p:other,s:api,t:a','two hops');
assert.equal(ids(env.grFocus(v,{focus:['src/a.py'],hops:0})),ids(v),'everything');
assert.equal(ids(env.grFocus(v,{focus:['src/'],hops:1})),'f:a,f:b,s:api,t:a','a folder');
const tests=env.grFocus(v,{focus:['src/a.py'],kinds:['test']});assert.equal(ids(tests),'f:a,t:a','kinds filter, the selected file stays');
assert.equal(env.grFocus(v,{focus:['gone.py']}).focus_found,false);
const restricted={nodes:v.nodes.filter(x=>x.id!=='p:other'),edges:v.edges.filter(e=>e.target!=='p:other'),counts:{}};
assert(!env.grFocus(restricted,{focus:['src/a.py'],hops:2}).nodes.some(x=>x.id==='p:other'),'never adds what the hub left out');
console.log('Graph focus: one hop by default, two hops, everything, folders, kinds, drawing and list alike, nothing added');
