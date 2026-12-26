// The widget section (hub 1.92.0, charts, column filters and Right now's parts 1.97.0): node portal_tests/widgets_test.js static/js/widgets.js
// (run by test_hub.py when node is installed).
// The script runs here against a small stand-in for the portal page, with no browser: it makes the section on Projects and Status, takes the
// built-in panels in the right order before the layout is known, arranges a page from the layout the hub sends (order, size, a panel taken
// off), draws a built widget from a read the viewer may make, says why one they may not read is empty, and Customize saves a change at once.
// 1.97.0: a filter by a column's value keeps only the rows that match (and an audit outcome is asked of the hub), charts draw bars across,
// a donut and a line, Customize takes one of Right now's tiles off, and the builder saves a chart with its filter.
const fs=require('fs'),vm=require('vm');
const SETUP=`
var window=globalThis,calls=[],notices=[],listeners={},answers={};
class Node{
  constructor(tag){this.tagName=String(tag).toUpperCase();this.children=[];this.parentNode=null;this.attrs={};this.dataset={};this.hidden=false;this.id='';this._text='';this.className='';this.open=false;this.value='';this.disabled=false;this.style={};
    const n=this;this.classList={toggle(c,on){const s=new Set(n.className.split(' ').filter(Boolean));if(on===undefined?!s.has(c):on)s.add(c);else s.delete(c);n.className=[...s].join(' ')},
      contains(c){return n.className.split(' ').includes(c)},add(c){this.toggle(c,true)},remove(c){this.toggle(c,false)}}}
  set textContent(t){this._text=String(t);this.children=[]}
  get textContent(){return this._text+this.children.map(c=>typeof c==='string'?c:c.textContent).join('')}
  _out(x){if(x&&typeof x==='object'&&x.parentNode){const p=x.parentNode;p.children.splice(p.children.indexOf(x),1);x.parentNode=null}}
  append(...xs){for(const x of xs){this._out(x);if(x&&typeof x==='object')x.parentNode=this;this.children.push(x)}}
  prepend(...xs){for(const x of xs.reverse()){this._out(x);if(x&&typeof x==='object')x.parentNode=this;this.children.unshift(x)}}
  replaceChildren(...xs){for(const c of this.children)if(typeof c==='object')c.parentNode=null;this.children=[];this.append(...xs)}
  before(x){const p=this.parentNode;this._out(x);x.parentNode=p;p.children.splice(p.children.indexOf(this),0,x)}
  after(x){const p=this.parentNode;this._out(x);x.parentNode=p;p.children.splice(p.children.indexOf(this)+1,0,x)}
  remove(){this._out(this)}
  setAttribute(k,v){this.attrs[k]=String(v)}
  addEventListener(t,f){this['on_'+t]=f}
  showModal(){this.open=true}
  close(){this.open=false;if(this.on_close)this.on_close()}
  reportValidity(){return true}
  all(){const out=[];for(const c of this.children)if(typeof c==='object'){out.push(c,...c.all())}return out}
  querySelectorAll(sel){return this.all().filter(n=>n.tagName===sel.toUpperCase())}
}
var body=new Node('body'),projectsView=new Node('section'),results=new Node('div'),row=new Node('div'),toggle=new Node('button'),statusView=new Node('section'),grid=new Node('div');
results.id='search-results';toggle.id='toggle-archived';row.append(toggle);projectsView.append(results,row);grid.id='status-grid';statusView.append(grid);body.append(projectsView,statusView);
body.dataset.view='projects';
var document={hidden:false,readyState:'loading',body,createElement:t=>new Node(t),createElementNS:(ns,t)=>new Node(t),addEventListener(t,f){listeners['doc '+t]=f}};
function $(id){return body.all().find(n=>n.id===id)||null}
function setInterval(fn,ms){calls.push('every '+ms)}
function setTimeout(fn){fn()}
function clearTimeout(){}
function addEventListener(t,f){listeners[t]=f}
function MutationObserver(fn){this.observe=()=>{}}
async function askYesNo(){return true}
async function api(op,args){calls.push(op+' '+JSON.stringify(args||{}));if(op in answers){const a=answers[op];if(a instanceof Error)throw a;return typeof a==='function'?a(args):a}throw Error('Unknown operation')}
function notice(t,bad){notices.push((bad?'! ':'')+t)}
function texts(n){return n.all().filter(x=>x._text).map(x=>x._text)}
`;
const SCRIPT=fs.readFileSync(process.argv[2],'utf8'),GRID=fs.readFileSync(require('path').join(__dirname,'../static/js/widget-grid.js'),'utf8');
function fresh(before){const c=vm.createContext({console,Promise,JSON,Map,Set,Array,String,Object,Math,Date,Number,URL,Error});vm.runInContext(SETUP,c);if(before)vm.runInContext(before,c);vm.runInContext(GRID,c);vm.runInContext(SCRIPT,c);return c}
const ctx=fresh();
const g=k=>vm.runInContext(k,ctx);
let failed=0;
function same(got,want,what){if(JSON.stringify(got)!==JSON.stringify(want)){failed++;console.log('FAIL '+what+': got '+JSON.stringify(got)+', want '+JSON.stringify(want))}}
const flush=()=>new Promise(r=>setImmediate(r));
function answer(layouts,widgets){
  return {mode:'single',surface:'portal',pages:[{id:'projects',name:'Projects'},{id:'status',name:'Status'}],may:{build:true,hub:false,share:false},count:{mine:widgets.length,max:40},
    sources:[{id:'projects',label:'Projects',text:'Your projects',op:'list_projects',filters:['words'],displays:['list','number','table'],needs:[]}],displays:['number','list','bars','table','text'],
    defaults:{projects:[{id:'right-now',title:'Right now',text:'',locked:false},{id:'approvals',title:'Approvals',text:'',locked:false},{id:'agents-now',title:'Agents now',text:'',locked:false,x:0,w:6}],
      status:[{id:'checks',title:'Checks',text:'',locked:false}]},layouts:Object.fromEntries(Object.entries(layouts).map(([k,l])=>[k,{hidden:{},place:{},...(k==='projects'?{v:2}:{}),...l}])),widgets};
}
async function main(){
  // Before the layout is known: the sections exist where the old panels sat, and the built-in panels take their built-in order.
  same(g("projectsView.children.map(n=>n.id||n.tagName)"),['search-results','widgets-projects','DIV'],'the Projects section sits between the search results and the toggle row');
  same(g("statusView.children.map(n=>n.id)"),['status-grid','widgets-status'],'the Status section sits after the overview');
  g("var agents=new Node('article');agents.id='now-front';var approvals=new Node('article');approvals.id='approvals-widget';var glance=new Node('section');glance.id='glance'");
  same(g("AIHubWidgets.place('agents-now',agents)"),true,'Agents now takes its place');
  same(g("AIHubWidgets.place('approvals',approvals)"),true,'Approvals takes its place');
  same(g("AIHubWidgets.place('right-now',glance)"),true,'Right now takes its place');
  same(g("AIHubWidgets.place('nothing',new Node('div'))"),false,'an unknown panel is refused');
  same(g("$('widgets-projects').children[0].children.map(s=>s.dataset.widgetId)"),['right-now','approvals','agents-now'],'built-in order before the layout is known');
  same(g("AIHubWidgets.off('approvals')"),false,'nothing is off before the layout is known');
  // The hub's layout: a built widget on top, Approvals taken off, Agents now small.
  const w={id:'w_1',spec:{kind:'data',title:'My projects',size:'small',source:'projects',filters:{words:'hub'},display:'list',refresh:0,rows:5},mine:true,shared:false,by:'the hub account',usable:true,why:'',updated:1,locked:false};
  const bad={id:'w_2',spec:{kind:'data',title:'Audit',size:'wide',source:'audit',filters:{},display:'list',refresh:0,rows:5},mine:true,shared:false,by:'x',usable:false,why:'Your admin role does not read audit trail',updated:1,locked:false};
  const note={id:'w_3',spec:{kind:'links',title:'Links',size:'small',links:[{label:'Docs',url:'https://example.com/docs'},{label:'Bad',url:'javascript:alert(1)'}]},mine:true,shared:false,by:'x',usable:true,why:'',updated:1,locked:false};
  ctx.answers.widgets_get=answer({projects:{order:['w_1','agents-now','right-now','w_2','w_3'],size:{'agents-now':'small'},removed:['approvals'],came:'yours'},status:{order:['checks'],size:{},removed:[],came:'built-in'}},[w,bad,note]);
  ctx.answers.list_projects=[{id:'p1',name:'AI Hub',description:'',revision:4,updated:1,archived:false},{id:'p2',name:'Resume',description:'',revision:2,updated:1,archived:false}];
  g("document.readyState='complete';listeners.load&&listeners.load()");
  await g('AIHubWidgets.ready');await flush();await flush();
  const slots=g("$('widgets-projects').children[0].children.map(s=>[s.dataset.widgetId,'widgetOff' in s.dataset,s.classList.contains('is-wide')])");
  same(slots,[['w_1',false,false],['agents-now',false,false],['right-now',false,true],['w_2',false,true],['w_3',false,false],['approvals',true,true]],'arranged: order, sizes, the panel taken off hidden at the end');
  same(g("AIHubWidgets.off('approvals')"),true,'Approvals is off now');
  same(g("approvals.parentNode.dataset.widgetId"),'approvals','the panel itself stays in its slot, hidden');
  same(g("$('widgets-projects').children[1].hidden"),false,'Customize shows once the layout is known');
  const shownText=g("texts($('widgets-projects').children[0].children[0])");
  same([shownText[0],shownText.includes('AI Hub'),shownText.includes('Resume')],['My projects',true,false],'the built widget lists only the projects that match its words');
  same(g("texts($('widgets-projects').children[0].children[3]).includes('Your admin role does not read audit trail')"),true,'a widget the viewer may not read says why');
  same(g("$('widgets-projects').children[0].children[4].all().filter(n=>n.tagName==='A').map(a=>[a.href,a.rel,a.target])"),[['https://example.com/docs','noopener noreferrer','_blank']],'links: https only, opening safely');
  same(g("calls.filter(c=>c.startsWith('list_projects')).length"),1,'one read of the projects for the widget');
  // Customize: take Agents now off; the change is saved at once and the page rearranged from the answer.
  ctx.answers.widget_layout_set=a=>{ctx.saved=a;return answer({projects:Object.assign({},a.layout,{came:'yours'}),status:{order:['checks'],size:{},removed:[],came:'built-in'}},[w,bad,note])};
  g("$('widgets-projects').children[1].children.at(-1).onclick()");await flush();
  const dialog=g("body.children.find(n=>n.tagName==='DIALOG')");
  same(!!(dialog&&dialog.open),true,'Customize opens');
  const off=g("body.children.find(n=>n.tagName==='DIALOG').all().filter(n=>n.tagName==='BUTTON'&&n.attrs['aria-label']===undefined&&n._text==='Take off')[0]");
  await off.onclick({preventDefault(){}});await flush();await flush();
  same(ctx.saved&&ctx.saved.page,'projects','saved for Projects');
  same(ctx.saved&&ctx.saved.layout,{order:['w_1','right-now','w_2','w_3'],size:{'agents-now':'small'},removed:['approvals','agents-now'],hidden:{},place:{},v:2},'Agents now taken off, the rest kept');
  same(g("AIHubWidgets.off('agents-now')"),true,'Agents now is off now');
  // A panel that comes in after the layout, and is not on the page: hidden, and it reads nothing (1.285.0).
  const lateC=fresh();lateC.answers.widgets_get=answer({projects:{order:['agents-now'],size:{},removed:[],came:'built-in'},status:{order:['checks'],size:{},removed:[],came:'built-in'}},[]);
  vm.runInContext("document.readyState='complete';listeners.load&&listeners.load()",lateC);await vm.runInContext('AIHubWidgets.ready',lateC);await flush();
  same(vm.runInContext("AIHubWidgets.place('approvals',new Node('article'));[$('widgets-projects').children[0].children.find(s=>s.dataset.widgetId==='approvals').dataset.widgetOff,AIHubWidgets.off('approvals'),AIHubWidgets.off('agents-now'),AIHubWidgets.off('checks')]",lateC),['',true,false,false],'a late panel that is not on the page stays off');
  // A person's own page: the two panels written in the page join the section after Allow, read with the person's own calls.
  const me=fresh("body.classList.add('me-page');var allow=new Node('section');allow.id='me-allow-panel';var usage=new Node('section');usage.id='me-usage-panel';var mine=new Node('section');mine.id='me-approvals-panel';"
    +"var main=new Node('main');main.append(allow,new Node('section'),usage,mine);body.replaceChildren(main)");
  const m=k=>vm.runInContext(k,me);
  same(m("main.children.map(n=>n.id||n.tagName)"),['me-allow-panel','widgets-me','SECTION'],'the section sits after Allow');
  same(m("$('widgets-me').children[0].children.map(s=>s.dataset.widgetId)"),['me-usage','me-approvals'],'its own panels move into it in order');
  me.answers.me_widgets_get={mode:'multi',surface:'me',pages:[{id:'me',name:'Your page'}],may:{build:false,hub:false,share:false},count:{mine:0,max:40},sources:[],displays:[],
    defaults:{me:[{id:'me-usage',title:'Your usage',text:'',locked:false},{id:'me-approvals',title:'Waiting for your yes',text:'',locked:true}]},
    layouts:{me:{order:['me-approvals'],size:{},removed:['me-usage'],came:'everyone'}},widgets:[]};
  m("document.readyState='complete';listeners.load&&listeners.load()");await m('AIHubWidgets.ready');await flush();await flush();
  same(m("calls.filter(c=>c.startsWith('me_widgets_get')||c.startsWith('widgets_get')).map(c=>c.split(' ')[0])"),['me_widgets_get'],'read with the person\'s own call');
  same(m("$('widgets-me').children[0].children.map(s=>[s.dataset.widgetId,'widgetOff' in s.dataset])"),[['me-approvals',false],['me-usage',true]],'the owners\' start layout applies');
  // A hub that refuses the read leaves the page as it was.
  const old=fresh();old.answers.widgets_get=new Error('Unknown operation');
  vm.runInContext("document.readyState='complete';listeners.load&&listeners.load()",old);await vm.runInContext('AIHubWidgets.ready',old);await flush();
  same(vm.runInContext("[$('widgets-projects').children[1].hidden,AIHubWidgets.off('approvals')]",old),[true,false],'an older hub: no Customize, nothing off');

  // 1.97.0: column filters, charts and Right now's parts, in a page of their own.
  await charts();
  same(/innerHTML|outerHTML|insertAdjacentHTML|document\.write/.test(SCRIPT),false,'nothing is set as HTML');
  if(failed){console.log(failed+' failed');process.exit(1)}
  console.log('widgets ok');
}

const AUDIT={id:'audit',label:'Audit trail',text:'Calls the hub refused or that failed',op:'audit_trail_list',filters:['project','person','words'],displays:['list','table','number','chart'],needs:[],
  columns:[{id:'call',label:'Call'},{id:'outcome',label:'Outcome'},{id:'who',label:'Who'},{id:'when',label:'When'}],by:'outcome',days:true};
const PARTS=[{id:'saves',title:'Saves'},{id:'computers',title:'Computers'},{id:'waiting',title:'Waiting for you'},{id:'latest',title:'Latest save'}];
function chartAnswer(layout,widgets){
  return {mode:'single',surface:'portal',pages:[{id:'projects',name:'Projects'},{id:'status',name:'Status'}],may:{build:true,hub:false,share:false},count:{mine:widgets.length,max:40},
    sources:[AUDIT],displays:['number','list','bars','table','text','chart'],charts:['bars','line','donut'],hows:['has','is','not','lacks'],parts:{'right-now':PARTS},
    defaults:{projects:[{id:'right-now',title:'Right now',text:'',locked:false,parts:PARTS},{id:'approvals',title:'Approvals',text:'',locked:false,parts:[]},{id:'agents-now',title:'Agents now',text:'',locked:false,parts:[]}],
      status:[{id:'checks',title:'Checks',text:'',locked:false,parts:[]}]},
    layouts:{projects:{hidden:{},place:{},v:2,...layout},status:{order:['checks'],size:{},removed:[],hidden:{},place:{},came:'built-in'}},widgets};
}
async function charts(){
  const c=fresh(),q=k=>vm.runInContext(k,c),now=Date.now()/1000;
  const entries=[{op:'patch_files',target:'p1',outcome:'ok',person:'Erek',at:now-60,detail:{why:'nothing failed'}},{op:'lock_files',target:'p1',outcome:'failed',person:'Erek',at:now-120},
    {op:'admin_set',target:'',outcome:'refused',person:'Sam',at:now-180},{op:'patch_files',target:'p2',outcome:'failed',person:'Sam',at:now-86400*2},{op:'read_file',target:'p1',outcome:'ok',person:'Sam',at:now-240}];
  c.answers.audit_trail_list=a=>({entries:a.outcome==='problems'?entries.filter(e=>e.outcome!=='ok'):a.outcome?entries.filter(e=>e.outcome===a.outcome):entries});
  c.answers.list_projects=[];
  const spec=(id,title,more)=>({id,spec:Object.assign({kind:'data',title,size:'wide',source:'audit',filters:{},display:'table',refresh:0,rows:5},more),mine:true,shared:false,by:'x',usable:true,why:'',updated:1,locked:false});
  const ws=[spec('w_t','Failed calls',{where:[{column:'outcome',how:'has',value:'Fail'}]}),spec('w_d','By outcome',{display:'chart',chart:'donut',by:'outcome'}),
    spec('w_b','By who',{display:'chart',chart:'bars',by:'who',where:[{column:'outcome',how:'not',value:'ok'}]}),spec('w_l','Per day',{display:'chart',chart:'line',by:'day'}),
    spec('w_n','How many',{display:'number',where:[{column:'who',how:'is',value:'sam'}]})];
  const lay={order:['w_t','w_d','w_b','w_l','w_n','right-now','approvals','agents-now'],size:{},removed:[],hidden:{'right-now':['computers','waiting']},came:'yours'};
  c.answers.widgets_get=chartAnswer(lay,ws);
  let heard=0;q("AIHubWidgets.watch(()=>{globalThis.heard=(globalThis.heard||0)+1})");
  q("document.readyState='complete';listeners.load&&listeners.load()");await q('AIHubWidgets.ready');for(let i=0;i<4;i++)await flush();
  heard=q('globalThis.heard||0');
  same(heard>=1,true,'a panel that watches hears of the layout');
  same(q("AIHubWidgets.hidden('right-now')"),['computers','waiting'],"Right now's parts taken off");
  same(q("AIHubWidgets.hidden('approvals')"),[],'a panel with no parts hidden');
  const slotOf=id=>`$('widgets-projects').children[0].children.find(s=>s.dataset.widgetId==='${id}')`;
  // The table with Outcome contains "Fail": only the failed rows (an ok row whose details say "failed" stays out), and the hub was asked for failed ones.
  const reads=q("calls.filter(c=>c.startsWith('audit_trail_list')).map(c=>JSON.parse(c.slice(17)))");
  same(reads.some(a=>a.outcome==='failed'&&a.limit===200),true,'the outcome is asked of the hub, with a wide read');
  same(reads.some(a=>a.outcome==='problems'),true,'Outcome is not ok asks the hub for problems');
  same(q(`${slotOf('w_t')}.all().filter(n=>n.tagName==='TBODY')[0].children.map(tr=>tr.children[1]._text)`),['failed','failed'],'only the failed rows');
  same(q(`${slotOf('w_t')}.all().filter(n=>n.tagName==='TH').map(n=>n._text)`),['Call','Outcome','Who','When'],"the table's heads are the source's columns");
  same(q(`texts(${slotOf('w_t')}).includes('Only where Outcome contains "Fail"')`),true,'the filter is said under it');
  // A donut by outcome: a part and a legend line for each outcome, the biggest first.
  same(q(`${slotOf('w_d')}.all().filter(n=>n.tagName==='CIRCLE').map(n=>n.attrs.class)`),['widget-donut-hole','widget-donut-part wc-0','widget-donut-part wc-1','widget-donut-part wc-2'],'a donut: three parts');
  same(q(`${slotOf('w_d')}.all().filter(n=>n.className==='widget-legend-name').map(n=>n._text)`),['failed','ok','refused'],'its legend, the biggest first');
  same(q(`${slotOf('w_d')}.all().find(n=>n.tagName==='SVG').attrs['aria-label']`),'By Outcome: failed 2, ok 2, refused 1','the donut says its numbers');
  // Bars across by who, of the rows that are not ok.
  same(q(`${slotOf('w_b')}.all().filter(n=>n.className==='widget-hbar').map(li=>[li.children[0]._text,li.children[2]._text,li.children[1].children[0].style.width])`),
    [['Sam','2','100%'],['Erek','1','50%']],'bars across: Sam 2, Erek 1');
  // A line over the last 14 days.
  same(q(`${slotOf('w_l')}.all().filter(n=>n.tagName==='PATH').map(n=>n.attrs.class)`),['widget-line-area','widget-line-stroke'],'a line chart');
  same(q(`texts(${slotOf('w_l')}).some(t=>/^5 in 14 days/.test(t))`),true,'it counts every entry in the 14 days');
  // A number with a filter counts the rows that match (Who is "sam": case does not matter).
  same(q(`${slotOf('w_n')}.all().find(n=>n.className==='widget-number').textContent`),'3 entries that match','a number counts the matching rows');
  // Customize: Right now shows a chip for each tile; Saves is on and Computers off; the last tile shown cannot come off.
  c.answers.widget_layout_set=a=>{c.saved=a;return chartAnswer(Object.assign({},a.layout,{came:'yours'}),ws)};
  q("$('widgets-projects').children[1].children.at(-1).onclick()");await flush();
  const chips=()=>q("body.children.find(n=>n.tagName==='DIALOG').all().filter(n=>n.className==='sm chip widget-part').map(b=>[b._text,b.attrs['aria-pressed'],b.disabled])");
  same(chips(),[['Saves','true',false],['Computers','false',false],['Waiting for you','false',false],['Latest save','true',false]],'a chip for each of Right now\'s tiles');
  const before=q("calls.length");
  await q("body.children.find(n=>n.tagName==='DIALOG').all().find(n=>n.className==='sm chip widget-part'&&n._text==='Saves')").onclick({preventDefault(){}});for(let i=0;i<3;i++)await flush();
  same(c.saved&&c.saved.layout.hidden,{'right-now':['saves','computers','waiting']},'taking Saves off saves it at once');
  same(q("AIHubWidgets.hidden('right-now')"),['saves','computers','waiting'],'and the page knows');
  same(q("calls.length")>before,true,'the change was sent');
  same(chips()[3],['Latest save','true',true],'the last tile shown stays');
  await q("body.children.find(n=>n.tagName==='DIALOG').all().find(n=>n.className==='sm chip widget-part'&&n._text==='Computers')").onclick({preventDefault(){}});for(let i=0;i<3;i++)await flush();
  same(c.saved.layout.hidden,{'right-now':['saves','waiting']},'putting Computers back');
  // The builder: a chart by outcome with a filter, saved as the hub takes it.
  c.answers.widget_save=a=>{c.built=a;return chartAnswer(c.saved.layout,ws)};
  const dl="body.children.find(n=>n.tagName==='DIALOG')";
  for(const t of ['Add widget','Build your own'])await q(`${dl}.all().find(n=>n.tagName==='BUTTON'&&n._text==='${t}')`).onclick({preventDefault(){}});for(let i=0;i<3;i++)await flush();
  const sel=label=>`${dl}.all().find(n=>n.tagName==='LABEL'&&n._text==='${label}').children.find(x=>x.tagName==='SELECT'||x.tagName==='INPUT')`;
  q(`(t=>{t.value='Failures by call';t.oninput()})(${sel('Title')})`);
  q(`(s=>{s.value='chart';s.onchange()})(${sel('Shown as')})`);await flush();
  same(q(`${sel('Chart')}.children.map(o=>o.value)`),['bars','line','donut'],'the chart kinds this source can draw');
  same(q(`${sel('Count by')}.children.map(o=>o.value)`),['day','call','outcome','who'],'what it can count by (not How long ago)');
  same(q(`${sel('Count by')}.value`),'outcome','it counts by outcome at first');
  q(`(s=>{s.value='donut';s.onchange()})(${sel('Chart')})`);
  same(q(`${sel('Count by')}.children.map(o=>o.value)`),['call','outcome','who'],'a donut does not count by day');
  q(`(s=>{s.value='call';s.onchange()})(${sel('Count by')})`);
  await q(`${dl}.all().find(n=>n.tagName==='BUTTON'&&n._text==='Add a condition')`).onclick({preventDefault(){}});await flush();
  const row=`${dl}.all().find(n=>n.className==='widget-where-row')`;
  q(`(r=>{const col=r.children[0];col.value='outcome';col.onchange()})(${row})`);await flush();await flush();
  same(q(`${row}.children[3].children.map(o=>o.value).sort()`),['failed','ok','refused'],'the values seen in the preview are offered');
  q(`(r=>{const [,how,val]=r.children;how.value='is';how.onchange();val.value=' failed ';val.oninput()})(${row})`);await flush();await flush();
  await q(`${dl}.all().find(n=>n.tagName==='BUTTON'&&n._text==='Save and add')`).onclick({preventDefault(){}});await flush();
  same(c.built&&c.built.spec,{kind:'data',title:'Failures by call',size:'small',source:'audit',filters:{},display:'chart',refresh:0,rows:5,where:[{column:'outcome',how:'is',value:'failed'}],chart:'donut',by:'call'},'the builder saves a chart with its filter');
}
main().catch(e=>{console.log('FAIL '+e.stack);process.exit(1)});
