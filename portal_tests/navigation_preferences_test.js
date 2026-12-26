// node portal_tests/navigation_preferences_test.js
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const src=name=>fs.readFileSync(__dirname+'/../static/js/'+name+'.js','utf8');
const nodes={};
function el(tag,textContent='',cls=''){
  const classes=new Set();
  return {tag,textContent,cls,children:[],setAttribute(k,v){this[k]=v},
    classList:{toggle(k,on){if(on)classes.add(k);else classes.delete(k)},contains:k=>classes.has(k)},
    append(...xs){this.children.push(...xs)},get childElementCount(){return this.children.length},
    insertBefore(child,ref){this.children=this.children.filter(x=>x!==child);this.children.splice(this.children.indexOf(ref),0,child)},
    addEventListener(){},before(b){nodes.bar=b}};
}
const nav=el('nav'),HEAD={};
for(const k of ['home','projects','connections','board','skills','memories','status','settings']){
  HEAD[k]=['',k];const tab=nodes[k+'-tab']=el('button',k);nav.append(tab);
}
const kept={'aihub.navigation.v1':JSON.stringify({mode:'developer',picks:['home','skills']})},storage={getItem:k=>kept[k]??null,setItem:(k,v)=>{kept[k]=v}};   // the old full menu is not brought back
let dialog,chosen,reviewed=0;
const ctx={HEAD,JSON,approvalsOpen(){reviewed++},workLogOpen(){},$:id=>nodes[id],el,localStorage:storage,moveNavIndicator(){},document:{querySelector:()=>nav,body:el('body')},
  openDialog:d=>dialog=d,shut(){},busyHandler:(_,fn)=>fn,portalMay:()=>true,homeContinueProject:id=>chosen=id};
const views=src('views');
vm.runInNewContext(views.slice(views.indexOf('function setupHubNavigation'),views.lastIndexOf('if(document.readyState')),ctx);
ctx.setupHubNavigation();
const at=id=>nav.children.find(n=>n.id===id),more=at('more-tab'),edit=at('nav-customize'),order=()=>nav.children.filter(n=>!n.hidden).map(n=>n.id||n.textContent);
const hidden=k=>nodes[k+'-tab'].classList.contains('nav-secondary');
function choose(mode){
  edit.onclick();
  const [, ,select,list,actions]=dialog.children;
  select.value=mode;select.onchange();assert(list.children[1].children[0].disabled);
  actions.children[1].onclick();
}
// hub 1.286.0: the short menu is where everybody starts; More opens the rest under it, with the Work Log and Edit this menu.
assert(['connections','skills','memories','status'].every(hidden)&&['home','projects','board'].every(k=>!hidden(k)));
assert.deepEqual(order(),['home','projects','board','review-tab','more-tab','skills','memories','connections','status','settings'],'Review after Board, the rest after More');
assert(at('work-log-tab').hidden&&edit.hidden);
more.onclick();assert(!hidden('skills')&&!edit.hidden&&!at('work-log-tab').hidden);assert.equal(more.children[0].textContent,'Less');assert.equal(more['aria-expanded'],'true');
at('review-tab').onclick();assert.equal(reviewed,1);
more.onclick();assert(hidden('skills')&&edit.hidden);
choose('simple');assert(hidden('skills')&&!hidden('board'));assert.equal(JSON.parse(kept['aihub.navigation.v2']).mode,'simple');
choose('administrator');assert.equal(nav.children[1],nodes['status-tab']);
choose('developer');assert.equal(nav.children[1],nodes['projects-tab']);assert(!hidden('status'));
{   // pages somebody had picked themselves are kept
  const nav2=el('nav'),mine={};for(const k of ['home','projects','connections','board','skills','memories','status','settings']){mine[k+'-tab']=el('button',k);nav2.append(mine[k+'-tab'])}
  const c2={...ctx,$:id=>mine[id],localStorage:{getItem:k=>k==='aihub.navigation.v1'?JSON.stringify({mode:'simple',picks:['home','projects','status']}):null,setItem(){}},document:{querySelector:()=>nav2,body:el('body')}};
  vm.runInNewContext(views.slice(views.indexOf('function setupHubNavigation'),views.lastIndexOf('if(document.readyState')),c2);c2.setupHubNavigation();
  assert(!mine['status-tab'].classList.contains('nav-secondary')&&mine['board-tab'].classList.contains('nav-secondary'));
}
const detail=src('detail');
vm.runInNewContext(detail.slice(detail.indexOf('function projectShortcuts'),detail.indexOf('function renderDetail')),ctx);
nodes['historical-banner']=el('p');nodes['project-release-status']=el('details');
function links(extra={}){
  ctx.projectShortcuts({id:'one',revision:5,selected_revision:5,...extra});
  return nodes.bar.children.map(b=>b.textContent);
}
assert(links().includes('New task'));nodes.bar.children[0].onclick();assert.equal(chosen,'one');
assert(!links({archived:true}).includes('New task'));assert.deepEqual(links({selected_revision:4}),['Deployment']);
ctx.portalMay=()=>false;assert.deepEqual(links(),['Deployment']);
console.log('Navigation presets, More, ordering and project action visibility passed');
