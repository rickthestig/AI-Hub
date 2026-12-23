// Arrange (hub 1.236.0; static/js/widgets-arrange.js with widgets.js and widget-grid.js): node portal_tests/widgets_arrange_test.js, run by
// test_hub.py when node is installed. A stand-in page that knows how the page's twelve columns and 4 px rows lie, so a widget can be held and
// dragged by its place on the screen: a mouse drags from anywhere, a finger from the bar only, the others make room, one save when it is let
// go, Escape saves nothing, the keys and Options do the same without dragging, and Undo goes back to the page nobody arranged.
// portal_tests/layout_check.py does it once more in a real browser on the deploy gate.
const fs=require('fs'),vm=require('vm'),assert=require('assert/strict');
const {mk,walk}=require('./stand_in_dom.js')(),read=n=>fs.readFileSync(__dirname+'/../static/js/'+n+'.js','utf8');
let WIDTH=1176,GAP=24,BAR=0;const NATURAL={'right-now':200,approvals:120,'agents-now':300,w_1:160,'home-totals':80,'home-queue':400,'home-recent':240};
const body=mk('body'),listeners={},doc={},calls=[];let active=body,frames=[],scrolled=0;
function node(tag){
  const n=mk(tag),on={};n.addEventListener=(t,f)=>{(on[t]=on[t]||[]).push(f)};n.fire=(t,e)=>{for(const f of on[t]||[])f(e)};
  n.style={setProperty(k,v){this[k]=v}};n.isConnected=true;n.focus=()=>{active=n};n.contains=x=>walk(n).includes(x);n.setPointerCapture=()=>{};n.scrollIntoView=()=>{};
  n.before=x=>{const p=n.parentNode;x.parentNode&&x.parentNode._detach(x);x.parentNode=p;p.children.splice(p.children.indexOf(n),0,x)};n.after=x=>{const p=n.parentNode;p._detach(x);x.parentNode=p;p.children.splice(p.children.indexOf(n)+1,0,x)};
  n.showModal=()=>{n.open=true};n.close=()=>{n.open=false;const l=on.close||[];on.close=[];for(const f of l)f({})};
  const slot=()=>n.dataset.widgetId,cell=()=>{const c=/^(\d+) \/ span (\d+)$/.exec(n.style.gridColumn||''),r=/^(\d+) \/ span (\d+)$/.exec(n.style.gridRow||'');return {x:c?+c[1]-1:0,w:c?+c[2]:12,top:r?(+r[1]-1)*4:0}};
  const col=()=>(WIDTH+GAP)/12;
  Object.defineProperties(n,{
    offsetHeight:{get(){if(slot()){if(!n.children.some(c=>c.className!=='widget-frame'&&!c.hidden))return n.classList.contains('has-height')?parseInt(n.style['--wh'])+GAP:doc.arranging()?44+GAP:0;return n.classList.contains('has-height')?parseInt(n.style['--wh'])+GAP:NATURAL[slot()]+GAP}if(n.className==='widget-frame')return n.parentNode.offsetHeight-GAP;return n.className==='widget-grip'?BAR:0}},
    offsetLeft:{get:()=>cell().x*col()},offsetTop:{get:()=>cell().top},clientWidth:{get:()=>WIDTH},offsetParent:{get:()=>body}});
  n.getBoundingClientRect=()=>{let l=0,t=100-scrolled,w=WIDTH,hh=0;if(slot()){const c=cell();l=c.x*col();t+=c.top;w=c.w*col()-GAP;hh=n.offsetHeight;const m=/translate\((-?\d+)px,(-?\d+)px\)/.exec(n.style.transform||'');if(m){l+=+m[1];t+=+m[2]}}return {left:l,top:t,width:w,height:hh,right:l+w,bottom:t+hh}};
  return n;
}
const overview=node('div'),home=node('section');overview.id='home-overview';home.append(overview);body.append(home);body.dataset.view='home';body.classList.contains=()=>false;
doc.arranging=()=>walk(body).some(n=>n.className&&/is-arranging/.test(n.className));
let answer;
const ctx=vm.createContext({console,Promise,JSON,Map,Set,WeakSet,Array,String,Object,Math,Date,Number,URL,Error,parseFloat,parseInt,
  document:{body,hidden:false,get activeElement(){return active},createElement:node,createElementNS:(_,t)=>node(t),addEventListener:(t,f)=>{(doc[t]=doc[t]||[]).push(f)},removeEventListener:(t,f)=>{doc[t]=(doc[t]||[]).filter(x=>x!==f)},querySelector:s=>s==='dialog[open]'?body.children.find(n=>n.tag==='dialog'&&n.open)||null:null},
  $:id=>walk(body).find(n=>n.id===id)||null,setInterval(){},setTimeout:f=>f(),clearTimeout(){},MutationObserver:function(){this.observe=()=>{}},requestAnimationFrame:f=>{frames.push(f);return 1},cancelAnimationFrame(){frames=[]},
  getComputedStyle:()=>({columnGap:GAP+'px'}),innerHeight:900,scrollBy:(x,y)=>{scrolled+=y},get scrollY(){return scrolled},
  addEventListener:(t,f)=>{(listeners[t]=listeners[t]||[]).push(f)},removeEventListener:(t,f)=>{listeners[t]=(listeners[t]||[]).filter(x=>x!==f)},
  notice:t=>calls.push(['said',t]),api:async(op,a)=>{calls.push([op,JSON.parse(JSON.stringify(a||{}))]);return answer(op,a)}});
vm.runInContext('var window=globalThis;',ctx);
const HOME=[['home-totals','Totals','classic',0,12],['home-queue','Work queue','classic',0,7],['home-recent','Recent projects','classic',7,5],['calm-continue','Continue','simple',0,12]].map(([id,title,look,x,w])=>({id,title,look,x,w}));
const W={id:'w_1',spec:{kind:'note',title:'Note',size:'small',text:'hi'},mine:true,shared:false,by:'x',usable:true,why:'',updated:1,locked:false};
let stored=null,gone=false;
const layout=()=>stored?{order:[...(Object.keys(stored.place||{}).length?HOME.map(p=>p.id).filter(i=>!stored.order.includes(i)&&!stored.removed.includes(i)):[]),...stored.order],size:stored.size||{},removed:stored.removed||[],hidden:{},place:stored.place||{},came:'yours'}
  :{order:['right-now','approvals','agents-now','w_1'],size:{approvals:'small'},removed:[],hidden:{},place:{},came:'built-in'};
answer=(op,a)=>{
  if(op==='widget_layout_set'){if(gone&&a.layout.order.includes('w_1'))throw Error('There is no widget w_1');stored=JSON.parse(JSON.stringify(a.layout))}if(op==='widget_layout_reset')stored=null;
  const now=layout();if(gone)now.order=now.order.filter(i=>i!=='w_1');
  return {mode:'single',surface:'portal',pages:[{id:'projects',name:'Projects'}],may:{build:true,hub:false,share:false},count:{mine:1,max:40},sources:[],displays:[],parts:{},home:{projects:HOME},
    defaults:{projects:['right-now','approvals','agents-now'].map(id=>({id,title:id,locked:false,parts:[]}))},layouts:{projects:now},widgets:gone?[]:[W]};
};
for(const n of ['widget-grid','widgets-arrange','widgets'])vm.runInContext(read(n),ctx);
const A=ctx.AIHubWidgets,flush=async()=>{for(let i=0;i<6;i++)await new Promise(r=>setImmediate(r))};
const grid=()=>walk(body).find(n=>/\bwidgets-grid\b/.test(n.className)),slotOf=id=>walk(grid()).find(n=>n.dataset.widgetId===id),at=id=>{const s=slotOf(id),r=s.getBoundingClientRect();return [Math.round(s.offsetLeft/100),s.offsetTop,Math.round((r.width+GAP)/100)]};
const frame=id=>slotOf(id).children.find(n=>n.className==='widget-frame'),grip=id=>frame(id).children[0],button=t=>walk(body).find(n=>n.tag==='button'&&n.textContent===t);
const saves=()=>calls.filter(c=>c[0]==='widget_layout_set').length;
const point=(x,y,type,more)=>Object.assign({clientX:x,clientY:y,pointerId:1,isPrimary:true,button:0,pointerType:type||'mouse',preventDefault(){}},more);
function hold(id,part,type,where){const f=frame(id),r=slotOf(id).getBoundingClientRect(),[x,y]=where||[r.left+30,r.top+12];f.fire('pointerdown',point(x,y,type,{target:part||f,currentTarget:f}));return [x,y]}
const to=(x,y)=>{for(const f of [...listeners.pointermove||[]])f(point(x,y));for(const f of frames.splice(0))f()},drop=(x,y)=>{for(const f of [...listeners.pointerup||[]])f(point(x,y));frames=[]};
const press=async(id,key,more)=>{grip(id).onkeydown(Object.assign({key,preventDefault(){}},more));await flush()};
(async()=>{
  for(const id of ['right-now','approvals','agents-now'])A.place(id,node('article'));
  await A.ready;await flush();
  assert.equal(A.arranged('projects'),false);assert.ok(!/is-free/.test(grid().className),'a page nobody arranged is as it was');
  assert.equal(A.panels('projects',{'home-queue':node('article')}),false,'and Home keeps its own panels');
  // Home draws its panels as widgets as soon as the page is arranged (home.js does this through watch)
  A.watch(()=>{if(A.arranged('projects'))A.panels('projects',Object.fromEntries(['home-totals','home-queue','home-recent'].map(i=>[i,slotOf(i)&&slotOf(i).children.find(n=>n.tag==='article')||node('article')])))});
  const open=button('Arrange');open.onclick();await flush();
  assert.ok(/is-arranging/.test(grid().className));assert.equal(saves(),0,'opening Arrange saves nothing');
  assert.deepEqual([at('home-totals'),at('home-queue'),at('home-recent'),at('right-now'),at('approvals'),at('agents-now')],[[0,0,12],[0,104,7],[7,104,5],[0,528,12],[0,752,4],[0,896,12]],'it starts as it looked');
  assert.equal(slotOf('calm-continue'),undefined,"the other Home's panels stay out");
  assert.ok(slotOf('approvals').children.every(n=>n.className==='widget-frame'||n.inert),'what is in a widget rests');
  assert.equal(active,grip('home-totals'),'the keyboard starts on the first widget');
  button('Done').onclick({preventDefault(){}});await flush();
  assert.equal(saves(),0);assert.equal(A.arranged('projects'),false,'looking only: as it was');assert.equal(active,open);
  open.onclick();await flush();
  // A mouse, from anywhere on the widget: Agents now to the right of Approvals needs it narrower first, by its right edge.
  let [x,y]=hold('agents-now',frame('agents-now').children.find(n=>n.dataset.dir==='e'));to(x-400,y);assert.equal(at('agents-now')[2],8,'it follows the edge');drop(x-400,y);await flush();
  assert.equal(saves(),1,'one save when it is let go');assert.deepEqual(stored.place['agents-now'],{x:0,w:8,h:0});
  [x,y]=hold('agents-now');to(x+400,y-150);
  assert.deepEqual(at('agents-now'),[4,752,8],'it lands beside Approvals');assert.ok(/translate/.test(slotOf('agents-now').style.transform)&&/is-held/.test(slotOf('agents-now').className),'and stays under the pointer');
  assert.ok(walk(grid()).some(n=>n.className==='widget-landing'),'a box shows where it lands');assert.equal(saves(),1,'nothing is saved on the way');
  drop(x+400,y-150);await flush();assert.equal(saves(),2);assert.equal(slotOf('agents-now').style.transform,'');assert.deepEqual(at('agents-now'),[4,752,8]);
  // Let go on Escape: nothing changes.
  const before=JSON.stringify(stored);[x,y]=hold('right-now');to(x,y-500);assert.equal(at('right-now')[1],0,'to the very top, and the others move down');assert.equal(at('home-totals')[1],224);
  for(const f of [...doc.keydown])f({key:'Escape',preventDefault(){}});await flush();
  assert.equal(JSON.stringify(stored),before);assert.equal(saves(),2);assert.equal(at('home-totals')[1],0,'put back');assert.ok(/is-arranging/.test(grid().className),'still arranging');
  // A finger scrolls the page unless it is on the bar; a short press is a press.
  hold('right-now',null,'touch');assert.equal((listeners.pointermove||[]).length,0,'a finger on the widget itself holds nothing');
  [x,y]=hold('w_1',grip('w_1'),'touch');to(x+2,y+2);assert.ok(!/is-held/.test(slotOf('w_1').className));drop(x+2,y+2);assert.equal(saves(),2);
  [x,y]=hold('w_1',grip('w_1'),'touch');to(x,120);drop(x,120);await flush();assert.equal(saves(),3);assert.equal(at('w_1')[1],0,'a finger on the bar moves it');
  // Its height, by the lower edge, in steps of 40 px; what does not fit scrolls.
  [x,y]=hold('w_1',frame('w_1').children.find(n=>n.dataset.dir==='s'));to(x,y+100);drop(x,y+100);await flush();
  assert.equal(stored.place.w_1.h,7);assert.equal(slotOf('w_1').style['--wh'],'280px');assert.ok(/has-height/.test(slotOf('w_1').className));
  // The keys: the arrows move, Shift and the arrows resize, and the place is said.
  await press('home-totals','ArrowUp');assert.equal(at('home-totals')[1],0);await press('home-totals','ArrowDown');assert.ok(at('home-totals')[1]>0);
  await press('w_1','ArrowRight');assert.equal(stored.place.w_1.x,1);await press('w_1','ArrowRight',{shiftKey:true});assert.equal(stored.place.w_1.w,5);
  await press('w_1','ArrowUp',{shiftKey:true});assert.equal(stored.place.w_1.h,6);
  const said=walk(body).find(n=>n.attrs.role==='status').textContent;assert.match(said,/^Note: \d of 7 from the top, columns 2 to 6 of 12, 240 pixels tall$/);
  // Options: the same without dragging.
  grip('approvals').onclick();const dlg=body.children.find(n=>n.tag==='dialog');assert.ok(dlg.open);
  const [wide,high]=walk(dlg).filter(n=>n.tag==='select');wide.value='6';wide.onchange();high.value='8';high.onchange();await flush();assert.deepEqual(stored.place.approvals,{x:0,w:6,h:8});
  await walk(dlg).find(n=>n.textContent==='Take it off').onclick({preventDefault(){}});await flush();assert.ok(stored.removed.includes('approvals')&&!stored.place.approvals);assert.equal(slotOf('approvals').dataset.widgetOff,'');
  // Undo, one step at a time, back to a page nobody arranged.
  await button('Undo').onclick({preventDefault(){}});await flush();assert.ok(!stored.removed.includes('approvals'));assert.deepEqual(stored.place.approvals,{x:0,w:6,h:8});
  for(let i=0;i<30&&!button('Undo').disabled;i++){await button('Undo').onclick({preventDefault(){}});await flush()}
  assert.equal(stored,null,'the last Undo is the page as it was');assert.ok(button('Put it all back').disabled);
  // 1.258.1: the button rests now that nothing is left to undo, and the keyboard goes on to Done; the bar above a widget is no part of its height.
  assert.ok(button('Undo').disabled);await press('home-totals','ArrowDown');const all=button('Put it all back');active=all;await all.onclick({preventDefault(){}});await flush();assert.ok(all.disabled);assert.ok(active===button('Done'),'Put it all back leaves the keyboard on Done');
  await press('home-totals','ArrowDown');await press('home-queue','ArrowDown');const un=button('Undo');active=un;await un.onclick({preventDefault(){}});await flush();assert.ok(active===un,'one step is left: it stays on Undo');await un.onclick({preventDefault(){}});await flush();assert.ok(active===button('Done'));assert.equal(stored,null);
  BAR=40;await press('home-recent','ArrowDown',{shiftKey:true});assert.equal(stored.place['home-recent'].h,6,'240 px with the bar is 200 without: one step more is 6');await button('Undo').onclick({preventDefault(){}});await flush();assert.equal(stored,null);BAR=0;
  button('Done').onclick({preventDefault(){}});await flush();assert.equal(A.arranged('projects'),false);assert.ok(!frame('approvals'),'the bars are gone');assert.ok(slotOf('approvals').children.every(n=>!n.inert));
  // A phone: one column, dragging changes the order, and the arranged page keeps its columns for wider screens.
  WIDTH=358;GAP=16;open.onclick();await flush();assert.ok(/is-one/.test(grid().className));
  [x,y]=hold('agents-now',grip('agents-now'),'touch');to(x,60);drop(x,60);await flush();assert.equal(stored.order[0],'agents-now');assert.deepEqual(stored.place['home-queue'],{x:0,w:7,h:0});assert.equal(slotOf('agents-now').offsetTop,0);
  // The hub says no: the person is told, and the page is what the hub has.
  const real=answer;answer=(op,a)=>{if(op==='widget_layout_set')throw Error('Not now');return real(op,a)};
  await press('agents-now','ArrowDown');await flush();assert.ok(calls.some(c=>c[0]==='said'&&/Your layout was not saved: Not now/.test(c[1])));assert.equal(slotOf('agents-now').offsetTop,0);
  // Both the save and the reading after it fail: the page stays arranged as the hub last had it, and the next change goes through.
  answer=()=>{throw Error('Failed to fetch')};await press('agents-now','ArrowDown');await flush();
  assert.equal(A.arranged('projects'),true);assert.equal(slotOf('agents-now').offsetTop,0);answer=real;
  await press('agents-now','ArrowDown');assert.ok(slotOf('agents-now').offsetTop>0);assert.notEqual(stored.order[0],'agents-now');
  // A held key: one save at a time, and the hub ends with what the page shows.
  WIDTH=1176;GAP=24;await press('w_1','ArrowLeft');let q=[];answer=(op,a)=>op==='widget_layout_set'?new Promise(res=>q.push(()=>res(real(op,a)))):real(op,a);
  const was=stored.place.w_1.x;for(let i=0;i<4;i++)grip('w_1').onkeydown({key:'ArrowRight',repeat:true,preventDefault(){}});await flush();
  assert.equal(q.length,1,'one on its way');q.shift()();await flush();assert.equal(q.length,1,'then only the newest');q.shift()();await flush();assert.equal(q.length,0);
  assert.equal(stored.place.w_1.x,was+4);assert.equal(at('w_1')[0],was+4);
  // The answer to an earlier change comes while something else is held: the drag counts all the same.
  grip('home-totals').onkeydown({key:'ArrowDown',preventDefault(){}});await flush();assert.ok(at('right-now')[1]>0);[x,y]=hold('right-now');to(x,y-3000);q.shift()();await flush();drop(x,y-3000);await flush();
  assert.equal(at('right-now')[1],0);assert.equal(q.length,1,'and is saved');q.shift()();await flush();answer=real;assert.equal(at('right-now')[1],0);
  // A small window of halves: moving up or down, or a corner pulled straight down, leaves the columns for wide screens alone.
  WIDTH=700;A.redraw();let p=JSON.parse(JSON.stringify(stored.place.w_1));[x,y]=hold('w_1');to(x,y-90);drop(x,y-90);await flush();assert.deepEqual(stored.place.w_1,p);
  [x,y]=hold('w_1',frame('w_1').children.find(n=>n.dataset.dir==='se'));to(x,y+120);drop(x,y+120);await flush();assert.equal(stored.place.w_1.w,p.w);assert.notEqual(stored.place.w_1.h,p.h);WIDTH=1176;A.redraw();
  // A panel taken off stays off when Home draws again, the other Home's panels have their own widths, and a scrolled list stays where it was.
  grip('home-totals').onclick();const dl=body.children.find(n=>n.tag==='dialog');await walk(dl).find(n=>n.textContent==='Take it off').onclick({preventDefault(){}});await flush();
  assert.match(active.className,/widget-grip/,'the keyboard goes on from the next one');
  A.panels('projects',{'home-totals':node('article'),'home-queue':node('article'),'home-recent':node('article')});assert.equal(slotOf('home-totals').dataset.widgetOff,'');assert.ok(!slotOf('home-totals').children.some(n=>n.tag==='article'));
  const list=slotOf('home-queue').children.find(n=>n.tag==='article');list.scrollTop=130;A.panels('projects',{'home-queue':node('article')});assert.equal(slotOf('home-queue').children.find(n=>n.tag==='article').scrollTop,130);
  ctx.hcMode=()=>'simple';A.redraw();A.panels('projects',{'calm-continue':node('article')});assert.match(slotOf('calm-continue').style.gridColumn,/^1 \/ span 12$/);
  ctx.hcMode=()=>'classic';A.redraw();
  // A widget deleted meanwhile leaves the steps to go back to, so Undo still works.
  await press('home-queue','ArrowDown');gone=true;await A.load();await flush();await button('Undo').onclick({preventDefault(){}});await flush();
  assert.ok(!stored.order.includes('w_1'));assert.ok(!calls.slice(-3).some(c=>c[0]==='said'));
  // 1.240.0: reset on a phone, the page has nothing left of an arranged one.
  await button('Done').onclick({preventDefault(){}});WIDTH=358;A.redraw();assert.match(grid().className,/is-one/);
  stored=null;await A.load();await flush();assert.ok(!/is-one|is-free/.test(grid().className),grid().className);WIDTH=1176;
  for(const n of ['widget-grid','widgets-arrange'])assert.ok(!/innerHTML|outerHTML|insertAdjacentHTML|document\.write/.test(read(n)));
  console.log('arrange ok');
})().catch(e=>{console.error(e);process.exit(1)});
