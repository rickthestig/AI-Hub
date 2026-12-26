// The Approvals panel on the Projects front page (hub 1.82.0): node portal_tests/approvals_widget_test.js static/js/approvals.js
// static/js/approvals-widget.js (run by test_hub.py when node is installed). Both scripts run here against a small stand-in for the page, with
// no browser: the panel counts what waits by kind, shows the oldest four with Settings, Approvals' own buttons, opens Settings at one item,
// says when nothing waits, and stays away from someone who may not read the approvals inbox.
const fs=require('fs'),vm=require('vm');
const ctx=vm.createContext({console,Promise,JSON,Map,Set,Array,String,Object});
vm.runInContext(`
var window=globalThis,calls=[],notices=[],timers=[],listeners={};
class Node{
  constructor(tag){this.tagName=String(tag).toUpperCase();this.children=[];this.parentNode=null;this.attrs={};this.dataset={};this.hidden=false;this.id='';this._text='';this.className='';
    const n=this;this.classList={toggle(c,on){const s=new Set(n.className.split(' ').filter(Boolean));if(on===undefined?!s.has(c):on)s.add(c);else s.delete(c);n.className=[...s].join(' ')},
      contains(c){return n.className.split(' ').includes(c)},add(c){this.toggle(c,true)},remove(c){this.toggle(c,false)}}}
  set textContent(t){this._text=String(t);this.children=[]}
  get textContent(){return this._text+this.children.map(c=>typeof c==='string'?c:c.textContent).join('')}
  append(...xs){for(const x of xs){if(x&&typeof x==='object'){if(x.parentNode)x.parentNode.children.splice(x.parentNode.children.indexOf(x),1);x.parentNode=this}this.children.push(x)}}
  replaceChildren(...xs){for(const c of this.children)if(typeof c==='object')c.parentNode=null;this.children=[];this.append(...xs)}
  before(x){const p=this.parentNode;if(x.parentNode)x.parentNode.children.splice(x.parentNode.children.indexOf(x),1);x.parentNode=p;p.children.splice(p.children.indexOf(this),0,x)}
  setAttribute(k,v){this.attrs[k]=String(v)}
  all(){const out=[];for(const c of this.children)if(typeof c==='object'){out.push(c,...c.all())}return out}
  querySelector(sel){return this.all().find(n=>sel.startsWith('.')?n.classList.contains(sel.slice(1)):n.tagName===sel.toUpperCase())||null}
}
var body=new Node('body'),page=new Node('section'),row=new Node('div'),toggle=new Node('button');
toggle.id='toggle-archived';row.append(toggle);page.append(row);body.append(page);
var document={hidden:false,body,createElement:t=>new Node(t),addEventListener(t,f){listeners['doc '+t]=f}};
function $(id){return body.all().find(n=>n.id===id)||null}
function el(tag,text,cls){const n=document.createElement(tag);if(text!==undefined)n.textContent=text;if(cls)n.className=cls;return n}
function pill(text,kind){return el('span',text,'pill pill-'+(kind||'neutral'))}
function ago(t){return 'a minute ago'}
function anim(){}
function busyHandler(btn,fn){return fn}
function setInterval(fn,ms){timers.push(ms)}
function addEventListener(t,f){listeners[t]=f}
function MutationObserver(fn){this.observe=(n,o)=>calls.push('observe '+o.attributeFilter.join())}
var navigator={},location={pathname:'/ai/',search:'',hash:''},history={replaceState(){}};
var currentView='projects',projects=[{id:'p1',name:'Hub'}],who={role:'owner'},inbox=null,may=true;
async function portalWho(){return who}
function portalMay(op,w){calls.push('may '+op);return may}
async function api(op,args){calls.push('api '+op);if(op==='approvals_inbox')return inbox;return {}}
function notice(t){notices.push(t)}
function openHubSettings(tab){calls.push('settings '+tab)}
async function askYesNo(){return true}   // hub 1.226.0: static/js/ask.js
`,ctx);
vm.runInContext(fs.readFileSync(process.argv[2],'utf8'),ctx);
vm.runInContext(fs.readFileSync(process.argv[3],'utf8'),ctx);
const g=k=>vm.runInContext(k,ctx);
let failed=0;
function same(got,want,what){if(JSON.stringify(got)!==JSON.stringify(want)){failed++;console.log('FAIL '+what+': got '+JSON.stringify(got)+', want '+JSON.stringify(want))}}
function item(id,kind,extra){return Object.assign({id,kind,what:'thing '+id,project_name:'Hub',asked_by:'codex',at:1},extra||{})}
async function main(){
  same(g('timers'),[30000],'it looks again every 30 seconds');
  same(g("calls.includes('observe data-view')"),true,'it watches which view shows');
  // Six waiting, of four kinds: the summary counts them, the oldest four show, the rest are one button away.
  g('inbox='+JSON.stringify({count:6,decided:[],waiting:[item('a','deploy'),item('b','removal'),item('c','removal'),item('d','git',{offer:true}),item('e','git',{number:3}),item('f','memory')]}));
  await g('approvalsWidgetLoad()');
  same(g("calls.filter(c=>c.startsWith('may ')||c.startsWith('api '))"),['may approvals_inbox','api approvals_inbox'],'reads the inbox only after the role check');
  same(g("$('approvals-widget').hidden"),false,'the panel shows');
  same(g("$('approvals-widget').className"),'panel approvals-widget is-waiting','a .panel, so see-through applies');
  same(g("page.children.indexOf($('approvals-widget'))"),0,'it sits above the toggle row');
  same(g("$('approvals-widget-title').textContent"),'Approvals (6)','title counts');
  same(g("$('approvals-widget-summary').textContent"),'6 waiting for your yes: 1 deploy, 2 removals, 1 Git push, 1 pull request, 1 memory change.','summary by kind');
  const kids=g("$('approvals-widget-list').children.map(c=>c.dataset.approvalId||c.textContent)");
  same(kids,['a','b','c','d','+2 more'],'four rows and a more button');
  same(g("$('approvals-widget-list').children[0].querySelector('.row-actions').children.map(c=>c.textContent)"),['Approve','Decline'],'a deploy has Approve and Decline');
  same(g("$('approvals-widget-list').children[1].querySelector('.row-actions').children.map(c=>c.textContent)"),['Allow','Dismiss'],'a removal has Allow and Dismiss');
  same(g("$('approvals-widget-list').children[3].querySelector('.pill').textContent"),'Git push','a push offer is named as one');
  // Pressing an item's name opens Settings, Approvals at that item; the more button and All approvals open the tab.
  g("calls.length=0;$('approvals-widget-list').children[1].querySelector('.approvals-widget-open').onclick()");
  same(g('calls'),['settings approvals'],'opens Settings, Approvals');same(g('approvalsFocusId'),'b','at that item');
  g("calls.length=0;approvalsFocusId='';$('approvals-widget-list').children[4].onclick();$('approvals-widget-all').onclick()");
  same(g('calls'),['settings approvals','settings approvals'],'more and All approvals open the tab');same(g('approvalsFocusId'),'','with no item');
  // A yes on the front page asks, approves, then reads the inbox again (Settings, Approvals was never opened here).
  g("calls.length=0;inbox={count:5,decided:[],waiting:inbox.waiting.slice(1)}");
  await g("$('approvals-widget-list').children[0].querySelector('.row-actions').children[0].onclick()");
  same(g("calls.filter(c=>c.startsWith('api '))"),['api portal_whoami','api approval_approve','api approvals_inbox'],'a yes, then the panel reads the inbox again');
  same(g("$('approvals-widget-title').textContent"),'Approvals (5)','the panel shows what is left');
  // Nothing waiting: the panel says so and has no rows.
  g("inbox={count:0,decided:[],waiting:[]}");await g('approvalsWidgetLoad()');
  same(g("$('approvals-widget-summary').textContent"),'Nothing is waiting for your yes.','the clear state');
  same([g("$('approvals-widget-list').hidden"),g("$('approvals-widget').classList.contains('is-clear')")],[true,true],'no rows when clear');
  // 1.258.1: every kind the inbox has is said in words, one or several.
  same(g("approvalsWidgetSummary([...Array(12).fill({kind:'lesson'}),{kind:'folder'},{kind:'tools'},{kind:'peer'},{kind:'peer'}])"),'12 lessons, 1 folder to allow, 1 request for tools, 2 changes from other hubs','lessons, folders, tools and other hubs');
  // Away from Projects, or with the browser tab hidden, it does not read the inbox.
  g("calls.length=0;currentView='skills'");await g('approvalsWidgetLoad()');
  g("currentView='projects';document.hidden=true");await g('approvalsWidgetLoad()');g('document.hidden=false');
  same(g("calls.filter(c=>c.startsWith('api '))"),[],'no reads off Projects or while hidden');
  // Someone who may not read the inbox never sees the panel, and it is not asked for.
  g("calls.length=0;may=false");await g('approvalsWidgetLoad()');
  same([g("$('approvals-widget').hidden"),g("calls.includes('api approvals_inbox')")],[true,false],'hidden without the role');
  g("approvalsWidgetPaint({count:1,waiting:[{id:'x',kind:'deploy',what:'x',at:1}],decided:[]})");
  same(g("$('approvals-widget').hidden"),true,'a paint from elsewhere does not show it either');
  // Settings, Approvals shows the item the panel asked for once its list is drawn, or says it is gone.
  g("approvalsFocusOn('zz')");const list=g("(()=>{const l=el('div');const r=el('div');r.dataset.approvalId='a';r.scrollIntoView=()=>calls.push('scroll');r.focus=()=>calls.push('focus');l.append(r);return l})()");
  g("notices.length=0");ctx.l=list;g('approvalsFocusShow(l)');same(g('notices'),['That one is no longer waiting: it was decided already, or it ran out.'],'a decided item is said to be gone');
  // 1.253.0: a suggestion for a skill says what it takes out, or that it only adds a line.
  const row=x=>g(`approvalsRow(${JSON.stringify({id:'lesson:sg_1.abc',kind:'lesson',suggestion:true,what:'keep a suggestion',name:'Copies',text:'Make two.',target:'skill',skill:'deploy',at:1,seen:1,...x})}).textContent`);
  same([row({old:'Make a backup first.'}).includes('Takes this out of the skill: Make a backup first.'),row({old:'',moved:true}).includes('it adds a line'),row({old:''}).includes('Adds a line to the skill')],[true,true,true],'what a yes does to the skill');
  if(failed){console.log(failed+' failed');process.exit(1)}
  console.log('approvals widget: all passed');
}
main().catch(e=>{console.log('FAIL '+(e&&e.stack||e));process.exit(1)});
