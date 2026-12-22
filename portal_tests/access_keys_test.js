// node portal_tests/access_keys_test.js (hub_tests/portal_cases.py runs it)
// Hub 1.202.0 (UX-ACCESS; static/js/access-keys.js) against a stand-in page: Escape in a search box with text clears it first and keeps the
// dialog open, an empty box or another key does nothing, a page's own handler wins, and closing a dialog sends focus back to what opened it,
// or to its stand-in when the page redrew it.
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const {nodes,mk}=require('./stand_in_dom.js')();
const listeners=[];
const body=mk('body');
const doc={body,activeElement:body,addEventListener:(type,f,cap)=>listeners.push({type,f,cap:!!cap}),getElementById:id=>nodes[id]||null};
const env={document:doc,Date,setTimeout:f=>f(),Event:class{constructor(t,o){this.type=t;Object.assign(this,o)}}};
vm.createContext(env);
vm.runInContext(fs.readFileSync(__dirname+'/../static/js/access-keys.js','utf8'),env);
const fire=(type,e)=>{for(const l of listeners.filter(l=>l.type===type&&l.cap))l.f(e);if(!e.stopped)for(const l of listeners.filter(l=>l.type===type&&!l.cap))l.f(e)};
const key=(k,target)=>({key:k,target,defaultPrevented:false,preventDefault(){this.defaultPrevented=true},stopPropagation(){this.stopped=true}});
// A search box with text: Escape clears it, tells the page, and the dialog's cancel that follows is held back.
const box=mk('input');box.tagName='INPUT';box.type='search';box.value='deploy';let told=0;box.dispatchEvent=e=>{if(e.type==='input')told++};
const e1=key('Escape',box);fire('keydown',e1);
assert.equal(box.value,'');assert.equal(told,1);assert(e1.defaultPrevented,'the dialog does not close on this Escape');
const c1={target:mk('dialog'),defaultPrevented:false,preventDefault(){this.defaultPrevented=true}};fire('cancel',c1);
assert(c1.defaultPrevented,'a cancel right after clearing is held back');
// Empty now: the next Escape is left alone, so the dialog closes as before.
const e2=key('Escape',box);fire('keydown',e2);assert(!e2.defaultPrevented);
const c2={target:mk('dialog'),defaultPrevented:false,preventDefault(){this.defaultPrevented=true}};fire('cancel',c2);assert(!c2.defaultPrevented);
// Another key, a plain text box, or a box marked data-query.
box.value='x';const e3=key('a',box);fire('keydown',e3);assert.equal(box.value,'x');
const plain=mk('input');plain.tagName='INPUT';plain.type='text';plain.value='name';fire('keydown',key('Escape',plain));assert.equal(plain.value,'name');
const q=mk('input');q.tagName='INPUT';q.type='text';q.dataset.query='';q.value='tool';q.dispatchEvent=()=>{};fire('keydown',key('Escape',q));assert.equal(q.value,'');
// A page's own handler that stopped the event keeps it, and the dialog still stays open.
const own=mk('input');own.tagName='INPUT';own.type='search';own.value='keep';own.dispatchEvent=()=>{};
const e4=key('Escape',own);e4.stopped=true;
for(const l of listeners.filter(l=>l.type==='keydown'&&l.cap))l.f(e4);   // the page's handler stopped it after the early look
assert.equal(own.value,'keep','the page clears its own box its own way');
const c4={target:mk('dialog'),defaultPrevented:false,preventDefault(){this.defaultPrevented=true}};fire('cancel',c4);assert(c4.defaultPrevented);
// Focus back: the opener itself, the same id after a redraw, or the same label in the same place.
const bar=mk('div');bar.id='project-shortcuts';
const tools=mk('button','Tools');tools.id='';tools.getAttribute=()=>null;tools.isConnected=true;bar.append(tools);
const saved=env.accRemember(tools);
assert.equal(saved.parentId,'project-shortcuts');assert.equal(saved.label,'Tools');
assert.equal(env.accBackTarget(saved,doc),tools);
tools.isConnected=false;const again=mk('button','Tools');again.getAttribute=()=>null;again.isConnected=true;bar.replaceChildren(again);
assert.equal(env.accBackTarget(saved,doc),again,'a redrawn Tools button gets the focus');
const withId=mk('button','Open');withId.id='open-x';withId.getAttribute=()=>null;withId.isConnected=false;
const s2=env.accRemember(withId);const fresh=mk('button','Open');fresh.id='open-x';fresh.isConnected=true;
assert.equal(env.accBackTarget(s2,doc),fresh);
assert.equal(env.accBackTarget(null,doc),null);
// 1.204.0 (UX-14): three rows each with a Review button; open the second, reorder, close: focus finds the same row's button.
const list=mk('div');list.id='queue';body.append(list);
const mkRow=id=>{const r=mk('div');r.dataset.id=id;const b=mk('button','Review');b.getAttribute=()=>null;b.isConnected=true;r.append(b);return r};
let rows=['t1','t2','t3'].map(mkRow);list.replaceChildren(...rows);
const second=rows[1].children[0];const sv=env.accRemember(second);
assert.equal(sv.row.value,'t2');assert.equal(JSON.stringify(sv.rows),'["t1","t2","t3"]');
second.isConnected=false;rows=['t3','t2','t1'].map(mkRow);list.replaceChildren(...rows);
assert.equal(env.accBackTarget(sv,doc),rows[1].children[0],'the same row, moved');
// The row is gone: the next row's button, marked so a notice says why.
rows=['t1','t3'].map(mkRow);list.replaceChildren(...rows);
const next=env.accBackTarget(sv,doc);assert.equal(next,rows[1].children[0]);assert(next.accGone);
// Every row gone: the list's heading.
const wrap=mk('section');const heading=mk('h3','Queue');heading.setAttribute=(k,v)=>{heading[k]=v};wrap.append(heading);const l2=mk('div');l2.id='queue2';wrap.append(l2);body.append(wrap);
const r9=mkRow('t9');l2.append(r9);const s9=env.accRemember(r9.children[0]);r9.children[0].isConnected=false;l2.replaceChildren();
assert.equal(env.accBackTarget(s9,doc),heading,'the heading when nothing is left');
// A control under a hidden ancestor never takes focus.
const hid=mk('div');hid.hidden=true;const hb=mk('button','Open');hb.id='open-hidden';hb.isConnected=true;hb.getAttribute=()=>null;hid.append(hb);body.append(hid);
assert.equal(env.accBackTarget({node:hb,id:'open-hidden',label:'Open'},doc),null);
// Two quick Escapes: the first clears, the second closes the dialog.
const qb=mk('input');qb.tagName='INPUT';qb.type='search';qb.value='abc';qb.dispatchEvent=()=>{};
const k1=key('Escape',qb);fire('keydown',k1);assert(k1.defaultPrevented&&qb.value==='');
const k2=key('Escape',qb);fire('keydown',k2);assert(!k2.defaultPrevented);
const c9={target:mk('dialog'),defaultPrevented:false,preventDefault(){this.defaultPrevented=true}};fire('cancel',c9);
assert(!c9.defaultPrevented,'the second Escape closes the dialog');
console.log('Keyboard and focus: Escape clears a search first, the dialog stays open once, a page keeps its own handler, focus goes back');
