// node portal_tests/private_names_test.js (hub_tests/portal_cases.py runs it)
// Hub 1.210.1. The portal's scripts are plain scripts that share one set of names, except the few that wrap themselves in a function
// (widgets.js, theme-boot.js, qr-code.js): a helper inside one of those is private to it. The first save of 1.210.1 called widgets.js's
// plural() from detail.js, history.js and memories.js; no unit test saw it, and a project with files then did not draw (only the layout check
// in a real browser caught it). This test reads every script index.html loads and fails when a shared script calls a name that only a
// wrapped script defines. Quoted text and comments are left out; a name the calling file defines itself, or takes as a parameter, is fine.
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const top=path.join(__dirname,'..');
const read=f=>fs.readFileSync(path.join(top,f),'utf8');
const strip=s=>s.replace(/\/\*[\s\S]*?\*\//g,'').replace(/'(?:\\.|[^'\\\n])*'|"(?:\\.|[^"\\\n])*"/g,"''");
const wrapped=code=>/^\s*\(\s*(?:async\s+)?(?:function\s*\(|\(\s*\)\s*=>)/.test(code);
const defs=code=>new Set([...code.matchAll(/(?:^|[\s;{}(,])(?:async\s+)?function\s*\*?\s*([A-Za-z_$][\w$]*)\s*\(/g)].map(m=>m[1])
  .concat([...code.matchAll(/(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*=/g)].map(m=>m[1]))
  .concat([...code.matchAll(/[,{(\s]([A-Za-z_$][\w$]*)\s*=\s*(?:async\s*)?(?:\([^()]*\)|[A-Za-z_$][\w$]*)\s*=>/g)].map(m=>m[1])));
function privateCalls(files){   // files: [[name, source], ...] in the order the page loads them
  const shared=[],priv=[];
  for(const [f,s] of files){const code=strip(s);(wrapped(code)?priv:shared).push([f,code])}
  const sharedDefs=new Set();for(const [,code] of shared)for(const d of defs(code))sharedDefs.add(d);
  const privDefs=new Map();for(const [f,code] of priv)for(const d of defs(code))if(!sharedDefs.has(d)&&!(d in globalThis))privDefs.set(d,f);
  const bad=new Set();
  for(const [f,code] of shared){
    const own=defs(code);
    for(const m of code.matchAll(/(?<![\w$.])([A-Za-z_$][\w$]*)\s*\(/g)){
      const n=m[1];
      if(!privDefs.has(n)||own.has(n))continue;
      if(new RegExp('[(,{\\[]\\s*'+n.replace(/\$/g,'\\$')+'\\s*[,)=}\\]]').test(code))continue;   // a parameter or a local taken apart from an object
      bad.add(`${f} calls ${n}(), which only ${privDefs.get(n)} can see`);
    }
  }
  return {bad:[...bad],shared:shared.length,wrapped:priv.map(p=>p[0])};
}

// The check itself, on stand-ins: it sees the mistake, and is not fooled by the same word in quoted text, a method, a local or a parameter.
const lib="(function(){\nfunction plural(n,w){return n+' '+w}\nfunction most(a){return a}\nwindow.lib={plural};\n})();";
assert.deepEqual(privateCalls([['lib.js',lib],['a.js',"function show(n){return `${plural(n,'file')} kept`}"]]).bad,['a.js calls plural(), which only lib.js can see']);
assert.deepEqual(privateCalls([['lib.js',lib],['a.js',"function show(n){return 'at most (entries) '+lib.plural(n,'file')+[1].every(x=>x)}"]]).bad,[]);
assert.deepEqual(privateCalls([['lib.js',lib],['a.js',"function show(n,most){const plural=(a,b)=>a+b;return plural(n,'x')+most(n)}"]]).bad,[]);
assert.deepEqual(privateCalls([['lib.js',lib],['a.js',"function plural(n,w){return n+w}"],['b.js',"function show(n){return plural(n,'x')}"]]).bad,[]);

// The real portal page.
const html=read('static/index.html');
const srcs=[...html.matchAll(/<script src="([^"]+)"/g)].map(m=>m[1]);
assert(srcs.length>80,'index.html lists its scripts');
const got=privateCalls(srcs.map(f=>[f,read(f)]));
assert(got.wrapped.includes('static/js/widgets.js'),'widgets.js still keeps its helpers to itself (if not, this test needs another look)');
assert.deepEqual(got.bad,[],got.bad.join('\n'));
// Hub 1.261.2: no two scripts give the same id to a thing they make. The filter over the Projects list and the Tools button of a project's page were both
// project-tools: a project opened by its link made the button first, and the list then took it for its own and stopped with an error.
const ids=new Map(),both=new Set(['project-shortcuts']);   // detail.js makes the row, project-tools.js only when it is not there
for(const f of srcs)for(const m of read(f).matchAll(/\.id\s*=\s*'([a-z][\w-]*)'(?!\s*\+)/g)){if(!ids.has(m[1]))ids.set(m[1],new Set());ids.get(m[1]).add(f)}
assert(ids.size>200,'the ids that scripts give are found');
for(const [id,where] of ids)assert(where.size<2||both.has(id),`${id} is given by ${[...where].join(' and ')}: two things with one id`);
// The shared way to count things: "1 file", "3 files", "2 memories".
const helpers=read('static/js/helpers.js');
const countNoun=new Function(helpers.slice(helpers.indexOf('function countNoun'),helpers.indexOf('function dur('))+';return countNoun')();
assert.equal(countNoun(1,'file'),'1 file');assert.equal(countNoun(3,'file'),'3 files');assert.equal(countNoun(0,'revision'),'0 revisions');
assert.equal(countNoun(1,'memory','memories'),'1 memory');assert.equal(countNoun(2,'memory','memories'),'2 memories');
for(const f of ['detail.js','history.js','memories.js'])assert(read('static/js/'+f).includes('countNoun('),f+' counts with the shared helper');
console.log(`Private names: ${got.shared} shared scripts call nothing that only ${got.wrapped.length} wrapped scripts can see; countNoun counts`);
