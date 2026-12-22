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
const storage={getItem(){return this.value},setItem(k,v){this.value=v}};
let dialog,chosen;
const ctx={HEAD,$:id=>nodes[id],el,localStorage:storage,moveNavIndicator(){},document:{querySelector:()=>nav,body:el('body')},
  openDialog:d=>dialog=d,shut(){},busyHandler:(_,fn)=>fn,portalMay:()=>true,homeContinueProject:id=>chosen=id};
const views=src('views');
vm.runInNewContext(views.slice(views.indexOf('function setupHubNavigation'),views.lastIndexOf('if(document.readyState')),ctx);
ctx.setupHubNavigation();
const [more,edit]=nav.children.slice(-2);
const hidden=k=>nodes[k+'-tab'].classList.contains('nav-secondary');
function choose(mode){
  edit.onclick();
  const [, ,select,list,actions]=dialog.children;
  select.value=mode;select.onchange();assert(list.children[1].children[0].disabled);
  actions.children[1].onclick();
}
choose('simple');assert(hidden('skills')&&!hidden('board'));assert.equal(JSON.parse(storage.value).mode,'simple');
more.onclick();assert(!hidden('skills'));more.onclick();assert(hidden('skills'));
choose('administrator');assert.equal(nav.children[1],nodes['status-tab']);
choose('developer');assert.equal(nav.children[1],nodes['projects-tab']);assert(more.hidden);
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
