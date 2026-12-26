// node portal_tests/part_folds_test.js (hub_tests/portal_nav_cases.py runs it). Hub 1.289.0: panels that open (static/js/part-folds.js) on Settings, on a
// project's Settings tab and on its Overview: closed at first with a line of their own, open when alone, kept by the browser, opened by a link, and never
// losing what a script puts in them later.
const assert=require('node:assert/strict');
const {env}=require('./portal_data_env.js');
const make=(pre='')=>{
  const p=env([],{pre:`var store={};localStorage={getItem:k=>k in store?store[k]:null,setItem:(k,v)=>{store[k]=String(v)}};MutationObserver=undefined;${pre}`,ids:{'pane-settings':'div','pane-overview':'div','settings-view':'section'}});
  p.document.querySelectorAll=s=>p.walk(p.html).slice(1).filter(n=>n.tag!=='#text'&&n.matches(s));
  const el0=p.document.createElement;p.document.createElement=t=>{const n=el0(t);Object.defineProperty(n,'childNodes',{get(){return n.children}});return n};
  const mk=(where,id,title,said,o={})=>{
    const a=p.run(`(()=>{const a=el('article',undefined,'panel');a.id=${JSON.stringify(id)};const h=el('h3',${JSON.stringify(title)});${o.head?"const d=el('div',undefined,'panel-heading');d.append(h,el('button','Refresh'));a.append(d)":'a.append(h)'};const s=${JSON.stringify(said)};if(s)a.append(el('p',s,'muted'));a.append(el('div','inside'));return a})()`);
    where.append(a);return a};
  p.load('js/part-folds.js');return {p,mk,toggle:a=>p.walk(a).find(n=>n.className&&n.classList.contains('part-toggle')),head:a=>p.walk(a).find(n=>n.className&&n.classList.contains('part-head')),closed:a=>a.classList.contains('is-closed')};
};
{ // a project's Settings tab
  const {p,mk,toggle,head,closed}=make(),pane=p.nodes['pane-settings'],a=mk(pane,'a','Access','Who may open this. And more words.'),b=mk(pane,'b','Git link','Keeps a branch in step.',{head:true}),off=mk(pane,'c','Hidden','x');off.hidden=true;
  p.run('pfDraw()');assert(closed(a)&&closed(b));assert.equal(head(a).dataset.said,'Who may open this.');assert.equal(head(b).dataset.said,'Keeps a branch in step.');
  assert.equal(toggle(a).getAttribute('aria-expanded'),'false');toggle(a).onclick();assert(!closed(a));assert.equal(toggle(a).getAttribute('aria-expanded'),'true');assert.equal(p.run("store['hub.settings.open.a']"),'true');
  p.run('pfDraw()');assert(!closed(a),'drawn again it stays open');toggle(a).onclick();assert(closed(a));assert.equal(p.run("store['hub.settings.open.a']"),'false');
  p.run('pfOpen')(b,true);assert(!closed(b),'a link opens it');assert.equal(p.run("store['hub.settings.open.b']"),undefined,'and is not kept as a choice');
  const h=p.run("el('h3','Access')");a.replaceChildren(h,p.run("el('p','Now three.','muted')"));p.run('pfDraw()');assert(closed(a));assert(toggle(a),'filled again, it has its button again');assert.equal(head(a).dataset.said,'Now three.');
  p.run('pfAll(true)');assert(!closed(a)&&!closed(b));p.run('pfAll(false)');
}
{ // alone, and kept open by the browser
  const {p,mk,toggle,closed}=make("store['hub.settings.open.k']='true';"),pane=p.nodes['pane-settings'],k=mk(pane,'k','One','Said.');
  p.run('pfDraw()');assert(!closed(k)&&k.classList.contains('is-alone'));assert(!toggle(k).getAttribute('aria-expanded'));toggle(k).onclick();assert(!closed(k));
  mk(pane,'l','Two','Said.');p.run('pfDraw()');assert(!k.classList.contains('is-alone')&&!closed(k),'the choice of before');
}
{ // Overview: what has something to say is open
  const {p,mk,closed}=make(),pane=p.nodes['pane-overview'],quiet=mk(pane,'impact-panel','Impact map','Nothing to check from other projects'),busy=mk(pane,'board-work-panel','Board work','2 open'),save=mk(pane,'checkpoint-panel','Save a checkpoint','Write down what changed.');
  p.run('pfDraw()');assert(closed(quiet)&&!closed(busy)&&closed(save));
}
console.log('part folds: ok');
