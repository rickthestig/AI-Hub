// node portal_tests/new_packages_test.js (hub_tests/new_packages_cases.py runs it)
// Hub 1.272.0, static/js/new-packages.js on a stand-in page: the lines of a look, the task's page, the panel off and on, the yes, the lists, and who may only read. And the new
// kind in static/js/live-checks.js.
const assert=require('node:assert/strict');
const {env,settle}=require('./portal_data_env.js');
const L=(more={})=>({id:'npl_1',revision:4,change:'',state:'held',words:'1 thing to look at in its packages. It waits for your yes.',holds:true,rows:[{name:'reqeusts',says:'has two letters swapped compared with requests',state:'stop',path:'requirements.txt'}],more:0,notes:[],looked:5,said_by:'',...more});
const G=(more={})=>({project:'p',on:false,own:false,every:false,mode:'hold',days:3,least:1,most:90,dependency_checks:false,why_not:'',looks:[],fine:[],always:[],private:[],others:0,...more});
function make(may=()=>true,files=['js/git-link.js','js/new-packages.js']){
  const p=env(files,{ids:{deps:'div'}});
  const el0=p.document.createElement;p.document.createElement=t=>{const n=el0(t);if(t==='select')Object.defineProperty(n,'value',{get(){const o=n.children.includes(n._pick)?n._pick:n.children.find(o=>o.selected)||n.children[0];return o?o.value:''},set(v){n._pick=n.children.find(o=>o.value===String(v))}});return n};
  p.run('current={id:"p"};approvalsDecisionOpen=async k=>{calls.push(["open",k])}');
  p.run(`portalMay=op=>(${may.toString()})(op)`);p.text=n=>p.flat(n).replace(/ \| /g,' ').replace(/\s+/g,' ');p.calls=op=>JSON.parse(JSON.stringify(p.run('calls').filter(c=>c[0]===op).map(c=>c[1])));
  p.show=(g,after='async()=>{calls.push(["after"])}')=>{p.nodes.deps.replaceChildren(p.run('newPackagesView')(g,'p',p.run('('+after+')')));return p.nodes.deps};p.id=id=>p.walk(p.nodes.deps).find(n=>n.id===id);
  return p;
}
(async()=>{
  /* ---- the lines ---- */
  let p=make(),b=p.document.createElement('div');b.append(...p.run('newPackagesList')(L({rows:[...L().rows,{name:'<b>x</b>',says:'does not exist on the public list (npm)',state:'stop',path:''}],more:3,notes:['1 new Rust package was not looked at.']})));
  assert.equal(p.text(b),'reqeusts has two letters swapped compared with requests. <b>x</b> does not exist on the public list (npm). And 3 more. 1 new Rust package was not looked at.');assert.equal(p.run('newPackagesList')(L({rows:[]})).length,0);
  b.replaceChildren(...p.run('newPackagesList')(L({rows:[...L().rows,...L().rows,...L().rows]}),{most:2}));assert(/And 1 more\./.test(p.text(b)));
  /* ---- a task ---- */
  assert.equal(p.run('newPackagesTask')({project:'p'},()=>{}).length,0);b.replaceChildren(...p.run('newPackagesTask')({project:'p',packages:L({revision:0,change:'change:x'})},p.run('(async()=>{calls.push(["after"])})')));
  p.button(b,'Open the change').onclick();await settle();assert.equal(p.run('calls').at(-1)[1],'change:x');p.run('auto=()=>({})');p.button(b,'Yes, they are fine').onclick();await settle();assert.deepEqual(p.calls('new_packages_yes'),[{project_id:'p',look:'npl_1'}]);assert.equal(p.run('calls').at(-1)[0],'after');
  p.run('answer=async()=>false');p.button(b,'Yes, they are fine').onclick();await settle();assert.equal(p.calls('new_packages_yes').length,1,'a no changes nothing');
  b.replaceChildren(...p.run('newPackagesTask')({project:'p',packages:L({state:'looking',rows:[],words:'New packages are being looked at.'})},()=>{}));assert.equal(p.button(b,'Yes, they are fine'),undefined);
  /* ---- off: what switching on does ---- */
  p=make();let s=p.text(p.show(G()));assert(/Off: a package that a change adds comes in without a look/.test(s)&&/sends the names and versions of new packages to npm, PyPI, deps\.dev and OSV, never code/.test(s)&&/nothing is sent today/.test(s)&&/counts as known/.test(s),s);assert(!/undefined|null|NaN/.test(s),s);
  p.run('auto=()=>({switched_on:2})');p.id('new-packages-days').value='7';p.button('deps','Switch on').onclick();await settle();assert.deepEqual(p.calls('new_packages_set'),[{project_id:'p',on:true,mode:'hold',days:7}]);
  p.id('new-packages-days').value='0';p.button('deps','Switch on').onclick();await settle();assert.equal(p.calls('new_packages_set').length,1,'a number out of range is not sent');
  p.show(G({others:2}));p.button('deps','Switch on for every project with dependency checks').onclick();await settle();assert.equal(p.calls('new_packages_everywhere').length,1);assert(/On in 2 more projects/.test(p.run('toasts').join()));
  /* ---- on: looks, yeses, lists ---- */
  s=p.text(p.show(G({on:true,own:true,days:1})));assert(/On: .*has to be 1 day old/.test(s)&&/Nothing was looked at yet/.test(s),s);
  s=p.text(p.show(G({on:true,own:true,looks:[L(),L({id:'npl_0',revision:3,state:'yes',holds:false,words:'You said yes to its new packages.',said_by:'Sam'}),L({revision:0,change:'change:y'})],fine:[{ecosystem:'pypi',name:'young',key:'young',what:'v:0.1.0',said_by:'Sam',at:1}],always:['@mine/*'],why_not:'lookups are turned off on this hub'})));
  assert(/No public list is asked, because lookups are turned off on this hub/.test(s)&&/Revision 4/.test(s)&&/Said by Sam/.test(s)&&/Said yes to \(1\)/.test(s)&&/young PyPI · version 0\.1\.0/.test(s),s);assert.equal(p.id('new-packages-names-fine').value,'@mine/*');
  p.button('deps','Take back').onclick();await settle();assert.deepEqual(p.calls('new_packages_forget'),[{project_id:'p',ecosystem:'pypi',name:'young',what:'v:0.1.0'}]);
  p.id('new-packages-names-private').value='a-*\n\n b ';p.walk(p.nodes.deps).filter(n=>n.tag==='button'&&n.textContent==='Save').at(-1).onclick();await settle();assert.deepEqual(p.calls('new_packages_names_set'),[{kind:'private',names:['a-*','b']}]);
  /* ---- who only reads ---- */
  p=make(op=>op==='new_packages_get');p.show(G({on:true,own:true,looks:[L()],fine:[{ecosystem:'npm',name:'a',key:'a',what:'',said_by:'',at:1}]}));assert.equal(p.walk(p.nodes.deps).filter(n=>n.tag==='button').length,0);
  /* ---- the panel does not land on another project ---- */
  p=make();p.run('newPackagesPanel')(p.nodes.deps,'p');await settle();p.run('current={id:"q"};held.new_packages_get[0].y('+JSON.stringify(G())+')');await settle();assert.equal(p.id('new-packages'),undefined);
  /* ---- the kind in Checks before going live ---- */
  p=make(()=>true,['js/live-checks.js']);assert(/At least 5 days old/.test(p.run('liveChecksDescribe')({kind:'new_packages',days:5},[])));let saved=null;p.run('sent=null');
  p.run('liveChecksEditor')(p.nodes.deps,{settings:{checks:[]},choices:{}},'lc',true,async x=>{saved=JSON.parse(JSON.stringify(x))});const kind=p.id('lc-kind'),fail=p.id('lc-on-fail'),opt=v=>fail.children.find(o=>o.value===v);
  kind.value='new_packages';kind.onchange();assert.equal(opt('refuse').disabled,true);assert.equal(opt('say').disabled,false);fail.value='say';p.id('lc-days').value='9';p.id('lc-add').onclick();await settle();p.id('lc-save').onclick();await settle();
  assert.deepEqual(saved,{checks:[{kind:'new_packages',name:'New packages',on:true,on_fail:'say',days:9}]});kind.value='syntax';kind.onchange();assert.equal(opt('say').disabled,true);
  console.log('ok');
})().catch(e=>{console.error(e);process.exit(1)});
