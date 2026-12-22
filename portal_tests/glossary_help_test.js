// node portal_tests/glossary_help_test.js (hub_tests/glossary_help_cases.py runs it)
// Hub 1.225.0: the glossary (static/js/glossary-terms.js), the word help that underlines the hub's own words in place
// (static/js/glossary.js) and Help with its guide reader (static/js/help.js, drawing with static/js/markdown.js), against a small page
// with real text nodes. Not a browser: no layout and no events, so where the tip lands is checked through glossPlace's arithmetic only.
// Hub 1.227.0 (sections 4, 4a, 4b and 5): the tip keeps clear of the tile whose figure its word labels (boxes are given by hand here), a
// press on a tab or menu entry hides its tip until the pointer or focus left and came back, and Help has What's new at its foot.
const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm'),assert=require('node:assert/strict');
const top=path.join(__dirname,'..'),read=f=>fs.readFileSync(path.join(top,f),'utf8');

/* ---- A page with text nodes: elements, classes, attributes and the selectors these scripts use ---- */
const camel=s=>s.replace(/-([a-z])/g,(_,c)=>c.toUpperCase());
let doc=null;
class Txt{
  constructor(v){this.nodeType=3;this.nodeValue=String(v);this.parentNode=null}
  get textContent(){return this.nodeValue}
  get isConnected(){return !!this.parentNode&&this.parentNode.isConnected}
  splitText(n){const rest=new Txt(this.nodeValue.slice(n));this.nodeValue=this.nodeValue.slice(0,n);const p=this.parentNode;if(p){p.childNodes.splice(p.childNodes.indexOf(this)+1,0,rest);rest.parentNode=p;p._told([rest])}return rest}
}
function parseSel(sel){   // "a b > c.d[e=f], g" -> [[{rel,tag,id,classes,attrs}...]...]
  return sel.split(',').map(one=>{
    const out=[];let rel=' ';
    for(const tok of one.trim().replace(/\s*>\s*/g,' > ').split(/\s+/)){
      if(tok==='>'){rel='>';continue}
      const part={rel,tag:'',id:'',classes:[],attrs:[]};
      for(const m of tok.matchAll(/([.#]?[A-Za-z0-9_-]+)|\[([\w-]+)(?:=["']?([^\]"']*)["']?)?\]/g)){
        if(m[2]!==undefined)part.attrs.push([m[2],m[3]]);
        else if(m[1][0]==='.')part.classes.push(m[1].slice(1));
        else if(m[1][0]==='#')part.id=m[1].slice(1);
        else part.tag=m[1].toUpperCase();
      }
      out.push(part);rel=' ';
    }
    return out;
  });
}
const selCache=new Map();
const sels=s=>{let p=selCache.get(s);if(!p){p=parseSel(s);selCache.set(s,p)}return p};
function hit(n,p){
  if(p.tag&&n.tagName!==p.tag)return false;
  if(p.id&&n.id!==p.id)return false;
  for(const c of p.classes)if(!n.classList.contains(c))return false;
  for(const [k,v] of p.attrs){const a=n.getAttribute(k);if(a===null||a===undefined||(v!==undefined&&String(a)!==v))return false}
  return true;
}
function chainHit(n,chain){
  let i=chain.length-1;
  if(!hit(n,chain[i]))return false;
  let cur=n;
  while(i>0){
    const rel=chain[i].rel;i--;
    if(rel==='>'){cur=cur.parentNode;if(!cur||cur.nodeType!==1||!hit(cur,chain[i]))return false}
    else{cur=cur.parentNode;while(cur&&cur.nodeType===1&&!hit(cur,chain[i]))cur=cur.parentNode;if(!cur||cur.nodeType!==1)return false}
  }
  return true;
}
class El{
  constructor(tag){
    this.nodeType=1;this.tagName=tag.toUpperCase();this.childNodes=[];this.attrs={};this.className='';this.id='';this.dataset={};this.style={};this.parentNode=null;this.hidden=false;this._on={};
    if(['INPUT','TEXTAREA','SELECT'].includes(this.tagName))this.value='';
    const n=this;
    this.classList={add(...c){for(const x of c)if(!n.classList.contains(x))n.className=(n.className+' '+x).trim()},remove(...c){n.className=n.className.split(' ').filter(x=>!c.includes(x)).join(' ')},
      contains:c=>typeof n.className==='string'&&n.className.split(' ').includes(c),toggle(c,on){if(on===undefined)on=!n.classList.contains(c);on?n.classList.add(c):n.classList.remove(c)}};
  }
  getAttribute(k){if(k==='class')return this.className;if(k==='id')return this.id||null;if(k.startsWith('data-')){const v=this.dataset[camel(k.slice(5))];return v===undefined?null:v}return k in this.attrs?this.attrs[k]:null}
  setAttribute(k,v){v=String(v);if(k==='class')this.className=v;else if(k==='id')this.id=v;else if(k.startsWith('data-'))this.dataset[camel(k.slice(5))]=v;else this.attrs[k]=v}
  removeAttribute(k){if(k.startsWith('data-'))delete this.dataset[camel(k.slice(5))];else delete this.attrs[k]}
  get firstChild(){return this.childNodes[0]||null}
  get lastChild(){return this.childNodes[this.childNodes.length-1]||null}
  get children(){return this.childNodes.filter(c=>c.nodeType===1)}
  get lastElementChild(){const c=this.children;return c[c.length-1]||null}
  get nextSibling(){const p=this.parentNode;return p?p.childNodes[p.childNodes.indexOf(this)+1]||null:null}
  get isConnected(){let c=this;while(c){if(c===doc.documentElement)return true;c=c.parentNode}return false}
  get offsetParent(){return this.isConnected&&!this.closest('[hidden]')?this.parentNode:null}
  get textContent(){return this.childNodes.map(c=>c.textContent).join('')}
  set textContent(v){for(const c of this.childNodes)c.parentNode=null;this.childNodes=[];if(v!==''&&v!==undefined&&v!==null)this.append(String(v))}
  _take(x){if(typeof x==='string')x=new Txt(x);if(x.parentNode)x.parentNode.removeChild(x);x.parentNode=this;return x}
  _told(added){if(doc&&doc._seen&&added.length&&this.isConnected)doc._seen.push({target:this,addedNodes:added})}
  append(...xs){const a=xs.map(x=>this._take(x));this.childNodes.push(...a);this._told(a)}
  appendChild(x){this.append(x);return x}
  prepend(...xs){const a=xs.map(x=>this._take(x));this.childNodes.unshift(...a);this._told(a)}
  insertBefore(x,ref){x=this._take(x);const i=ref?this.childNodes.indexOf(ref):-1;if(i<0)this.childNodes.push(x);else this.childNodes.splice(i,0,x);this._told([x]);return x}
  removeChild(x){const i=this.childNodes.indexOf(x);if(i>=0){this.childNodes.splice(i,1);x.parentNode=null}return x}
  remove(){if(this.parentNode)this.parentNode.removeChild(this)}
  replaceChildren(...xs){for(const c of this.childNodes)c.parentNode=null;this.childNodes=[];this.append(...xs)}
  after(x){this.parentNode.insertBefore(x,this.nextSibling)}
  normalize(){
    const out=[];
    for(const c of this.childNodes){const last=out[out.length-1];if(c.nodeType===3&&last&&last.nodeType===3){last.nodeValue+=c.nodeValue;c.parentNode=null}else if(c.nodeType!==3||c.nodeValue!==''){out.push(c);if(c.nodeType===1)c.normalize()}}
    this.childNodes=out;
  }
  contains(x){while(x){if(x===this)return true;x=x.parentNode}return false}
  matches(sel){if(sel===':focus-visible')return !!doc.focusVisible&&doc.activeElement===this;if(/:/.test(sel))return false;return sels(sel).some(chain=>chainHit(this,chain))}
  closest(sel){let c=this;while(c&&c.nodeType===1){if(c.matches(sel))return c;c=c.parentNode}return null}
  querySelectorAll(sel){const chains=sels(sel),out=[];const walk=n=>{for(const c of n.childNodes)if(c.nodeType===1){if(chains.some(ch=>chainHit(c,ch)))out.push(c);walk(c)}};walk(this);return out}
  querySelector(sel){return this.querySelectorAll(sel)[0]||null}
  addEventListener(type,fn,opt){const list=this._on[type]=this._on[type]||[];if(opt&&opt.once){const once=e=>{list.splice(list.indexOf(once),1);fn(e)};list.push(once)}else list.push(fn)}
  fire(type,e={}){for(const fn of (this._on[type]||[]).slice())fn(Object.assign({target:this,preventDefault(){},stopPropagation(){}},e))}
  focus(){doc.activeElement=this}
  click(){if(typeof this.onclick==='function')return this.onclick({target:this,preventDefault(){}})}
  scrollIntoView(){this.scrolledTo=(this.scrolledTo||0)+1}
  getBoundingClientRect(){return this.box||{left:0,top:0,right:0,bottom:0,width:0,height:0}}
  showModal(){this.open=true}
  close(){this.open=false;this.fire('close')}
}
function newPage(){
  doc={_seen:null,activeElement:null,readyState:'loading',_on:{},
    createElement:t=>new El(t),
    addEventListener(type,fn){(doc._on[type]=doc._on[type]||[]).push(fn)},
    getElementById:id=>doc.documentElement.querySelectorAll('#'+id)[0]||null,
    querySelectorAll:s=>doc.documentElement.querySelectorAll(s),querySelector:s=>doc.documentElement.querySelector(s)};
  doc.documentElement=new El('html');doc.body=new El('body');doc.documentElement.append(doc.body);doc.body.dataset.view='home';
  doc.documentElement.clientWidth=390;
  return doc;
}
// h('p.muted#id', {role:'x'}, 'text', child...)
function h(spec,...kids){
  const m=/^([a-z0-9-]+)(.*)$/i.exec(spec),n=new El(m[1]);
  for(const t of m[2].match(/[.#][\w-]+/g)||[]){if(t[0]==='.')n.classList.add(t.slice(1));else n.id=t.slice(1)}
  for(const k of kids){
    if(k&&typeof k==='object'&&!(k instanceof El)&&!(k instanceof Txt)){for(const [a,v] of Object.entries(k))n.setAttribute(a,v)}
    else if(k!==undefined&&k!==null)n.append(k);
  }
  return n;
}
const marks=root=>root.querySelectorAll('.gloss-term');
const marked=root=>marks(root).map(s=>s.textContent);

/* ---- A portal with only what these scripts reach ---- */
function portal(){
  newPage();
  const timers=[],store=new Map(),said=[],calls=[];let timerIds=0;
  const env={document:doc,console,performance,URL,
    localStorage:{getItem:k=>store.has(k)?store.get(k):null,setItem:(k,v)=>store.set(k,String(v)),removeItem:k=>store.delete(k)},
    location:{origin:'https://hub.test',pathname:'/ai/',search:'',hash:''},navigator:{clipboard:{writeText:async t=>{env.copied=t}}},
    setTimeout:(fn,ms)=>{fn.timer=++timerIds;timers.push(fn);return fn.timer},clearTimeout(id){const i=timers.findIndex(fn=>fn.timer===id);if(i>=0)timers.splice(i,1)},requestAnimationFrame:fn=>{timers.push(fn);return 1},
    addEventListener(type,fn){(env._on[type]=env._on[type]||[]).push(fn)},_on:{},innerHeight:800,innerWidth:390,
    matchMedia:()=>({matches:false}),
    MutationObserver:class{constructor(fn){this.fn=fn;env.observer=this}observe(){doc._seen=[]}takeRecords(){const r=doc._seen;doc._seen=[];return r}},
    $:id=>doc.getElementById(id),
    el(tag,text,cls){const n=new El(tag);if(text!==undefined)n.textContent=text;if(cls)n.className=cls;return n},
    run:fn=>async e=>{try{await fn(e)}catch(err){said.push(['error',err.message])}},
    notice:(t,err)=>said.push([err?'error':'ok',t]),countNoun:(n,one,many)=>n+' '+(n===1?one:(many||one+'s')),motionOK:()=>false,
    openDialog:d=>d.showModal(),shut:d=>d.close(),portalMay:()=>true,
    api:async(op,args)=>{calls.push([op,args]);if(!env.answers[op])throw Error('Unknown operation');return env.answers[op](args||{})},answers:{}};
  env.window=env;env.said=said;env.calls=calls;env.store=store;
  env.tick=()=>{let n=0;while(timers.length&&n++<200)timers.shift()()};   // run what was put off
  env.news=()=>{const r=doc._seen||[];doc._seen=[];if(r.length&&env.observer)env.observer.fn(r);env.tick()};   // what a browser tells the watcher after each change
  vm.createContext(env);
  return env;
}
const load=(env,...files)=>{for(const f of files)vm.runInContext(read(f),env,{filename:f})};

/* ---- 1. The words ---- */
const {GLOSSARY}=require(path.join(top,'static/js/glossary-terms.js'));
const md=require(path.join(top,'static/js/markdown.js'));
assert(GLOSSARY.length>=25&&GLOSSARY.length<=40,'about 25 to 40 words: '+GLOSSARY.length);
const ids=new Set(),claimed=new Map();
function slugs(text){   // the heading addresses markdown.js gives a guide, repeats numbered as mdBuild numbers them
  const seen=new Map(),out=new Set();
  const walk=bs=>{for(const b of bs){if(b.t==='h'){let s=md.mdSlug(b.text)||'section';const n=seen.get(s)||0;seen.set(s,n+1);if(n)s+='-'+n;out.add(s)}if(b.kids)walk(b.kids);if(b.items)for(const i of b.items)walk(i.kids)}};
  walk(md.mdParse(text));return out;
}
for(const t of GLOSSARY){
  assert(/^[a-z][a-z0-9-]*$/.test(t.id)&&!ids.has(t.id),'an id of its own: '+t.id);ids.add(t.id);
  assert(t.term&&typeof t.term==='string',t.id+' has a name');
  assert(t.short&&t.short.length>=30&&t.short.length<=150&&/[.]$/.test(t.short)&&!/\n/.test(t.short),t.id+' has one short sentence ('+(t.short||'').length+')');
  assert(t.long&&t.long.length>=60&&t.long.length<=520&&/[.]$/.test(t.long),t.id+' has a longer explanation ('+(t.long||'').length+')');
  assert(!/!/.test(t.short+t.long),t.id+' has no exclamation mark');
  assert(Array.isArray(t.also)&&t.also.length&&t.also.every(a=>a&&typeof a==='string'),t.id+' names the other words used for it');
  assert(Array.isArray(t.match)&&t.match.length,t.id+' says which words to underline');
  for(const w of t.match){
    assert(w===w.toLowerCase()&&w===w.trim()&&w.length>=4,t.id+': "'+w+'" is lower case and long enough to be a word');
    assert(!claimed.has(w),'"'+w+'" belongs to one entry only ('+claimed.get(w)+', '+t.id+')');claimed.set(w,t.id);
  }
  for(const k of ['skipIn','onlyIn'])if(t[k])assert(Array.isArray(t[k])&&t[k].every(v=>['home','projects','detail','connections','board','skills','memories','status','settings'].includes(v)),t.id+' '+k+' names views');
  assert(typeof t.doc==='string'&&typeof t.anchor==='string',t.id+' says its guide or that it has none');
  if(t.doc){
    assert(/^(docs\/[a-z0-9-]+\.md|client\/SETUP\.md|UPDATING\.md)$/.test(t.doc),t.id+' points at a guide Help can show: '+t.doc);
    assert(fs.existsSync(path.join(top,t.doc)),t.id+': '+t.doc+' exists');
    if(t.anchor)assert(slugs(read(t.doc)).has(t.anchor),t.id+': '+t.doc+' has the heading #'+t.anchor);
  }else assert.equal(t.anchor,'',t.id+' has no heading without a guide');
}
for(const must of ['checkpoint','revision','handoff','home-computer','receiver','leader','sub-agents','item','scratchpad','intent','lock','lease','clash','removal-guard','guardrails','enrolled','agent-kit','prune','hub-wide','break-glass','provenance','state-page'])
  assert(ids.has(must),'the audit\'s word is in the glossary: '+must);

/* ---- 2. The page the word help works on ---- */
function page(env){
  const d=env.document;
  const side=h('aside#sidebar',h('nav.nav-list',h('button.nav#board-tab',h('svg',{'aria-hidden':'true'}),h('span','Board')),h('button.nav#skills-tab',h('span','Skills'))),
    h('div.settings',h('button.ghost','Settings'),h('div#settings-menu',{hidden:''})));
  const main=h('main#main',
    h('header',h('h1#title','Home'),h('p#subtitle')),
    h('div.toasts#notice',h('div.toast',h('span.toast-text','Checkpoint saved. The lock is released.'))),
    h('section.view#detail-view',
      h('h2#project-name'),   // shipped empty: a slot the page fills with a project's name
      h('div.subnav',{role:'tablist'},h('button#tab-handoff',{role:'tab'},'Handoff',h('span.count','3')),h('button#tab-files',{role:'tab'},'Files')),
      h('article.panel#save',h('h3','Save a checkpoint'),h('p.muted','Bring the latest checkpoint to another device. A checkpoint becomes a revision; checkpoints are kept.'),
        h('form',h('label','Keep the newest N revisions',h('input#keep-last',{type:'number',value:'30',placeholder:'revisions'})),
          h('label.inline',h('input',{type:'checkbox'}),'Include the Agent Kit'),
          h('textarea',{placeholder:'checkpoint'},'my checkpoint text with a lock'),
          h('button.primary','Save checkpoint'))),
      h('article.panel#storage',h('h3','Storage and history'),h('p.muted','Pruned revisions keep only a one-line summary. See ',h('a',{href:'#x'},'the checkpoint guide'),' or run ',h('code','aihub.py checkpoint'),'.'),
        h('pre','checkpoint revision lock'),h('p','A plain paragraph about a checkpoint is left alone.'),
        h('details',h('summary','How saves reach home computers'),h('p.small-note','A home computer pulls each new revision.'))),
      h('article.panel#people',h('h3','Teamwork'),h('p.muted.small-note','Their locks and intents end. Hub-wide rules apply. A locksmith, a blocker, a non-lock and a dashboard are other things.'),
        h('table',h('thead',h('tr',h('th','Lock'),h('th','Holder'))),h('tbody',h('tr',h('td','a lock on README.md'),h('td','Mina')))),
        h('div.rows',h('div.row',h('span.row-title',h('strong','Lease checker')),h('small.muted','renew the lease for the handoff'),h('label','Receiver policy',h('select')))),
        h('div.card',h('h2','Checkpoint cleaner'),h('p','A memory about a lock and a lease.')),
        h('div.md-body',h('h2','Handoff notes'),h('p.muted','the scratchpad')),
        h('div.preview-box',h('p.muted','a file about provenance')),
        h('p.muted',{contenteditable:'true'},'typed here: scratchpad'),
        h('p.muted',{'data-gloss':'off'},'opted out: provenance'),
        h('div',{'data-gloss':'on'},'opted in: the audit trail')),
      h('article.panel.widget-card',h('h2','Board health, by me'),h('p.muted','my own note about the leader'))),
    h('section.view#board-view',
      h('article.panel#board-settings',h('h2','Leader and settings'),h('p.muted.small-note','The leader breaks every new item into tasks before they reach the board; the fallback does both when the leader is not available.')),
      h('button.board-card',h('strong.board-title','Fix the lease bug'),h('small.board-note','the leader said no'))),
    h('section.view#skills-view',h('article.panel',h('h3','Import skills'),h('p.muted','Skills are instructions; a memory is a fact.'))));
  const dlg=h('dialog#task-dialog',h('div.dialog-head',h('h2','Write the handoff checkpoint'),h('p.muted','a lease of 15 min')),h('div.dialog-body',h('h3','What the leader answered'),h('pre','the leader text')));
  d.body.append(side,main,dlg);
  return {side,main,dlg};
}
const env=portal();load(env,'static/js/glossary-terms.js','static/js/glossary.js');
const pg=page(env);
const pageText=()=>pg.side.textContent+pg.main.textContent+pg.dlg.textContent,before=pageText();
// the portal starts it after every other script (DOMContentLoaded), and it looks a little later, not at once
assert(doc._on.DOMContentLoaded&&doc._on.DOMContentLoaded.length===1,'it waits for the page to be set up');
doc._on.DOMContentLoaded[0]();
assert.equal(marks(doc.body).length,0,'nothing is marked while the page is still starting');
env.tick();
assert(pageText()===before,'marking changes no character of the page');
const save=doc.getElementById('save'),storage=doc.getElementById('storage'),people=doc.getElementById('people');
// headings, help text and labels: the first use in each panel, once
assert.deepEqual(marked(save),['checkpoint','revision','Agent Kit'],'the panel\'s first checkpoint and revision, and a label\'s word: '+marked(save));
assert.deepEqual(marks(save).map(s=>s.closest('h3,p,label').tagName),['H3','P','LABEL']);
// the words around a marked word stay in one plain span with it, so a flex box (a button, a tick-box label) keeps its spaces and gets no new gaps
const tick=save.querySelectorAll('label')[1];
assert.deepEqual(tick.childNodes.map(c=>c.nodeType===1?c.tagName+'.'+c.className:'#text'),['INPUT.','SPAN.gloss-wrap'],'one item beside the box, as before');
assert.equal(tick.querySelector('.gloss-wrap').textContent,'Include the Agent Kit');
assert.equal(doc.getElementById('tab-handoff').querySelector('.gloss-wrap'),null,'a tab whose whole name is the word needs no extra span');
assert.deepEqual(marked(storage),['Pruned','revisions','home computers','revision'],'each panel marks its own first use; a folded section is a panel of its own, and its summary counts: '+marked(storage));
assert.deepEqual(marked(people),['locks','intents','Hub-wide','audit trail'],'whole words only, hyphens kept, the table heading waits its turn: '+marked(people));
const term=marks(save)[0];
assert.equal(term.getAttribute('role'),'term');assert.equal(term.getAttribute('tabindex'),'0');assert.equal(term.getAttribute('data-term'),'checkpoint');
const told=doc.getElementById(term.getAttribute('aria-describedby'));
assert(told&&told.textContent===GLOSSARY.find(t=>t.id==='checkpoint').short,'the word is described by its one-sentence meaning');
assert(told.closest('[hidden]')&&told.closest('.gloss-descs'),'the meanings sit in one hidden box, read only through aria-describedby');
// what it must never touch
for(const [what,node] of [['a field',save.querySelector('input')],['a typed text',save.querySelector('textarea')],['a button',save.querySelector('button')],['a link',storage.querySelector('a')],
  ['code',storage.querySelector('code')],['pre',storage.querySelector('pre')],['a table row',people.querySelector('tbody')],['a list of rows',people.querySelector('.rows')],['a card',people.querySelector('.card')],
  ['rendered Markdown',people.querySelector('.md-body')],['a file preview',people.querySelector('.preview-box')],['a message',doc.getElementById('notice')],['a board card',pg.main.querySelector('.board-card')],
  ['a pop-up\'s title',pg.dlg.querySelector('.dialog-head')],['a widget someone made',pg.main.querySelector('.widget-card')]])
  assert.equal(marks(node).length,0,what+' is never marked: '+marked(node));
assert.equal(save.querySelector('input').getAttribute('placeholder'),'revisions');assert.equal(save.querySelector('textarea').textContent,'my checkpoint text with a lock');
assert.equal(storage.querySelectorAll('p')[1].childNodes.length,1,'a paragraph that is not help text is left alone');
assert(!marked(people).includes('scratchpad')&&!marked(people).includes('provenance'),'editable text and data-gloss="off" are left alone');
assert.equal(marks(people.querySelector('thead')).length,0,'"Lock" in the table heading was already explained in this panel');
// tab names and the sidebar: marked, but never a control inside a control, and the button's own name is unchanged
const tab=doc.getElementById('tab-handoff'),inTab=marks(tab)[0];
assert(inTab&&inTab.classList.contains('gloss-passive')&&inTab.getAttribute('tabindex')===null&&inTab.getAttribute('role')===null,'a tab\'s word is plain text inside the tab');
assert.equal(tab.textContent,'Handoff3');assert.equal(tab.getAttribute('aria-describedby'),null);assert.equal(marks(tab.querySelector('.count')).length,0);
assert.deepEqual(marked(pg.side),['Board','Skills'],'sidebar entries');assert(marks(pg.side).every(s=>s.classList.contains('gloss-passive')));
assert.equal(marks(pg.side.querySelector('.settings')).length,0,'other buttons are left alone');
// a word that is the page's own subject, or only means this on one page
const board=doc.getElementById('board-view'),skills=doc.getElementById('skills-view');
assert.deepEqual(marked(board),['Leader','item','fallback'],'on the Board "board" is not explained again, and "item" is: '+marked(board));
assert.deepEqual(marked(skills),['memory'],'on Skills "skills" is not explained again: '+marked(skills));
assert(!marked(save).includes('item')&&!marked(storage).includes('item'));
assert.deepEqual(marked(pg.dlg),['leader'],'a pop-up\'s body headings count, its title does not: '+marked(pg.dlg));
assert.equal(marks(doc.getElementById('title')).length,0);
// the slot the page shipped empty is filled with a project's name later: never marked
doc.getElementById('project-name').textContent='Handoff and checkpoint tools';env.news();
assert.equal(marks(doc.getElementById('project-name')).length,0,'a name the hub fills in is not the portal\'s wording');
// a redraw: the same text again is marked again, once; text that stays is not marked twice
const para=save.querySelector('p');
para.textContent='A checkpoint is a save. Another checkpoint follows.';env.news();
assert.deepEqual(marked(save),['checkpoint','Agent Kit'],'the heading still explains checkpoint, so the new sentence does not: '+marked(save));
save.querySelector('h3').textContent='Save a checkpoint';env.news();
assert.equal(marks(save).filter(s=>s.getAttribute('data-term')==='checkpoint').length,1,'one checkpoint in the panel after its heading was redrawn');
env.glossMark([pg.main,pg.side,pg.dlg]);env.news();   // a look at everything: the label's "revisions" is now the panel's first use
assert.deepEqual(marked(save),['checkpoint','revisions','Agent Kit']);
const count=marks(doc.body).length;
assert.equal(env.glossMark([pg.main,pg.side,pg.dlg]),0);env.news();
assert.equal(marks(doc.body).length,count,'looking again adds nothing');
// other scripts add things it has never seen: nothing breaks
const odd=new El('x-thing');odd.className={baseVal:'muted'};odd.append('a lock');
people.append(odd,h('made-up-box',h('p.muted','A clash is settled on the clash screen.')));env.news();
assert(marked(people).includes('clash'),'help text inside an unknown element is still help text');
// the settings search reads a label's own text: whole while a word in it is marked, and exactly as before once the marks are off
const label=save.querySelector('label');
assert.notEqual(label.firstChild.nodeValue,'Keep the newest N revisions');assert.equal(label.textContent,'Keep the newest N revisions');
assert.equal(env.glossOwnText(label),'Keep the newest N revisions');
assert.equal(env.glossOwnText(h('label',h('input'),'Include the Agent Kit')),'Include the Agent Kit');
// off: everything is put back as it was, and stays off through redraws; on again marks again
env.glossSet(false);
assert.equal(marks(doc.body).length,0);assert.equal(doc.querySelectorAll('.gloss-wrap').length,0);assert.equal(label.firstChild.nodeValue,'Keep the newest N revisions');assert.equal(label.childNodes.length,2);
assert.equal(env.store.get('aihub-gloss'),'off');
para.textContent='A checkpoint again.';env.news();assert.equal(marks(doc.body).length,0,'off stays off');
env.glossSet(true);env.tick();
assert(marks(save).length>=2&&!env.store.has('aihub-gloss'),'on again');
// a choice that arrives from another device is applied without being sent back
env.store.set('aihub-gloss','off');env._on['aihub-prefs'][0]({detail:{changed:['aihub-gloss']}});
assert.equal(marks(doc.body).length,0);env.store.delete('aihub-gloss');env._on['aihub-prefs'][0]({detail:{changed:['aihub-gloss']}});env.tick();assert(marks(doc.body).length>5);
assert(read('static/js/prefs-sync.js').includes("SYNCED.add('aihub-gloss')"),'the choice follows the account');
// fix after revision 974: the tip of a word inside a tab or menu entry takes no click and has no link (it opens over the neighbouring entry)
assert(/const quiet=term\.getAttribute\('tabindex'\)==null;/.test(read('static/js/glossary.js'))&&/more\.hidden=!!plain\|\|quiet/.test(read('static/js/glossary.js'))&&/\.gloss-tip\.is-quiet\{pointer-events:none\}/.test(read('static/style.css')),'a tip on a tab or menu entry lets clicks through');
assert(read('static/js/settings-page.js').includes('glossOwnText(label)'),'Find a setting reads whole labels');

/* ---- 3. Speed: a large page, and a redraw of part of it ---- */
{
  const e2=portal();load(e2,'static/js/glossary-terms.js','static/js/glossary.js');
  const main=h('main');
  for(let i=0;i<400;i++){
    const rows=h('div.rows');
    for(let r=0;r<25;r++)rows.append(h('div.row',h('span.row-title',h('strong','Task '+r+' about the lease')),h('small.muted','a checkpoint, a handoff and a lock, revision '+r),h('button.sm','Open')));
    main.append(h('article.panel',h('h3','Panel '+i+': handoffs and checkpoints'),h('p.muted','Every checkpoint becomes a revision. The leader hands work out; a lease runs out.'),rows));
  }
  doc.body.append(main);
  doc._on.DOMContentLoaded[0]();
  let t0=performance.now();e2.tick();const first=performance.now()-t0;
  assert.equal(marks(main).length,400*5,'five words a panel, none in its 25 rows: '+marks(main).length);
  assert(first<1500,'a page of 400 panels and 10,000 rows is marked in '+first.toFixed(0)+' ms');
  // the board redraws: 30 panels get new rows and one new sentence each
  const panels=main.querySelectorAll('.panel').slice(0,30);
  for(const p of panels){p.querySelector('.rows').replaceChildren(...Array.from({length:25},(_,r)=>h('div.row',h('small.muted','a lease and a checkpoint '+r))));p.querySelector('p').textContent='The fallback reviews when the leader cannot. A revision is saved.'}
  t0=performance.now();e2.news();const redraw=performance.now()-t0;
  assert(redraw<200,'a redraw of 30 panels is looked at in '+redraw.toFixed(0)+' ms');
  assert.equal(marks(panels[0]).length,5,'handoffs and checkpoints in the heading; fallback, leader and revision in the new sentence: '+marked(panels[0]));
  t0=performance.now();e2.glossMark([main]);const again=performance.now()-t0;
  assert(again<800,'looking at everything again takes '+again.toFixed(0)+' ms');
  console.log(`Word help: ${marks(main).length} words on a large page in ${first.toFixed(0)} ms, a redraw in ${redraw.toFixed(0)} ms, a second look in ${again.toFixed(0)} ms`);
}

/* ---- 4. Where the tip goes ---- */
{
  const {glossPlace}=env,phone={width:390,height:800},tip={width:300,height:90};
  let p=glossPlace({left:150,top:400,right:230,bottom:418,width:80,height:18},tip,phone,null);
  assert.equal(p.side,'above');assert.equal(p.top,400-8-90);assert(p.left>=8&&p.left+300<=390-8);
  p=glossPlace({left:20,top:30,right:100,bottom:48,width:80,height:18},tip,phone,null);
  assert.equal(p.side,'below','no room above: below the word');assert.equal(p.top,56);assert.equal(p.left,8,'kept inside the window');
  p=glossPlace({left:330,top:400,right:380,bottom:418,width:50,height:18},tip,phone,null);assert.equal(p.left,390-300-8);
  // a label near the top of a phone: below the word would cover its field, so the tip goes under the field
  const field={left:16,top:54,right:374,bottom:98,width:358,height:44};
  p=glossPlace({left:20,top:30,right:100,bottom:48,width:80,height:18},tip,phone,field);
  assert.equal(p.top,98+8,'under the field, not over it');
  const over=(q,box)=>q.top<box.bottom&&q.top+tip.height>box.top&&q.left<box.right&&q.left+tip.width>box.left;
  assert(!over(p,field));
  // a tab: above or below the whole tab, never on it
  const tabBox={left:100,top:120,right:190,bottom:160,width:90,height:40};
  p=glossPlace({left:110,top:130,right:170,bottom:148,width:60,height:18},tip,phone,tabBox);assert(!over(p,tabBox),'not over the tab');
  p=glossPlace({left:10,top:10,right:60,bottom:28,width:50,height:18},{width:600,height:90},{width:320,height:480},null);assert(p.left>=8,'a tip wider than the window still starts inside it');
  // hub 1.227.0: a count tile (a figure, the word under it): the tip keeps clear of the whole tile, under it when there is room, else over it
  const tileBox={left:120,top:200,right:280,bottom:292,width:160,height:92},word={left:136,top:246,right:190,bottom:260,width:54,height:14};
  p=glossPlace(word,tip,phone,tileBox);assert.equal(p.side,'below');assert.equal(p.top,292+8,'under the tile');assert(!over(p,tileBox),'not over the figure the word labels');
  p=glossPlace(word,tip,{width:390,height:380},tileBox);assert.equal(p.side,'above');assert.equal(p.top,200-8-90,'no room under: over the tile, still clear of it');assert(!over(p,tileBox));
}

/* ---- 4a. Hub 1.227.0: what the tip keeps clear of when its word is the caption under a figure (glossTile, by position only) ---- */
{
  const e5=portal();load(e5,'static/js/glossary-terms.js','static/js/glossary.js');
  const B=(left,top,width,height)=>({left,top,right:left+width,bottom:top+height,width,height}),plain=b=>b&&{...b};
  const put=(n,...b)=>{n.box=B(...b);return n};
  // Memories, At a glance: "21" over "hub-wide" over a quiet line; Status: a caption with two words that runs over two lines
  const tile=put(h('div.stat',put(h('strong','21'),136,214,128,28),put(h('small.muted','hub-wide'),136,244,128,16),put(h('span.stat-sub','read on every project'),136,262,128,14)),120,200,160,92);
  const two=put(h('div.stat.stat-pop',{role:'button',tabindex:'0'},put(h('strong','310 / 12'),316,214,128,28),put(h('small.muted','checkpoints kept / pruned'),316,244,128,32)),300,200,160,92);
  // not tiles: a sentence under a heading, a short line in a tall panel, a heading under a small eyebrow, something beside the word
  const text=put(h('article.panel',put(h('h3','Storage'),36,420,300,24),put(h('p.muted','Every checkpoint becomes a revision, and the old ones are pruned after a while.'),36,452,300,40)),20,400,340,110);
  const tall=put(h('article.panel',put(h('h3','Teamwork'),36,620,300,24),put(h('p.muted','Locks end here.'),36,652,300,18)),20,600,340,400);
  const brow=put(h('article.panel',put(h('span.eyebrow','AT A GLANCE'),36,1116,300,11),put(h('h3','Your handoffs'),36,1132,300,24)),20,1100,340,120);
  const beside=put(h('article.panel',put(h('div',put(h('svg',{'aria-hidden':'true'}),36,1316,24,24),put(h('p.muted','The scratchpad.'),68,1318,200,18)),36,1316,300,24)),20,1300,340,60);
  doc.body.append(h('main',h('div.stats',tile,two),text,tall,brow,beside));
  doc._on.DOMContentLoaded[0]();e5.tick();
  const w=(box,name)=>{const t=marks(box).find(x=>x.textContent===name);assert(t,name+' is marked: '+marked(box));return t};
  const hub=put(w(tile,'hub-wide'),136,245,54,14);
  assert.deepEqual(plain(e5.glossTile(hub)),tile.box,'the word under a figure: the whole tile is kept clear');
  assert.deepEqual(plain(e5.glossAvoid(hub)),tile.box,'and that is what the tip is placed around');
  put(w(two,'checkpoints'),316,245,70,14);const pruned=put(w(two,'pruned'),316,261,44,14);put(two.querySelector('.gloss-wrap'),316,245,110,30);
  assert.deepEqual(plain(e5.glossTile(pruned)),two.box,'the second line of a caption still belongs to its tile, not to the caption\'s first line');
  assert.equal(e5.glossTile(put(w(text,'checkpoint'),90,453,70,16)),null,'a sentence under a heading is running text: as before');
  assert.equal(e5.glossTile(put(w(tall,'Locks'),36,653,40,16)),null,'a short line in a large panel: as before');
  assert.equal(e5.glossTile(put(w(brow,'handoffs'),76,1136,70,18)),null,'a heading under its small eyebrow: as before');
  assert.equal(e5.glossTile(put(w(beside,'scratchpad'),100,1319,80,16)),null,'something beside the word is not above it');
  tile.box=B(120,200,160,300);assert.equal(e5.glossTile(hub),null,'a tall box is not a tile');tile.box=B(120,200,160,92);
  tile.querySelector('strong').box=B(136,204,128,10);assert.equal(e5.glossTile(hub),null,'what is above must be at least as tall as the word');tile.querySelector('strong').box=B(136,214,128,28);
  // the whole way: moving to the word shows the tip under the tile; a tile near the foot of the window gets it over the tile
  const ev=(type,target,more={})=>{const e={target,key:'',preventDefault(){},stopPropagation(){},...more};for(const fn of doc._on[type]||[])fn(e);return e};
  hub.focus();ev('focusin',hub);
  let tip=doc.querySelector('.gloss-tip');
  assert(tip&&tip.classList.contains('is-shown'));assert.equal(tip.style.top,(292+8)+'px','under the tile, not on its figure');assert.equal(tip.dataset.side,'below');
  tip.box=B(0,0,300,90);e5.innerHeight=380;e5.glossMove();
  assert.equal(tip.style.top,(200-8-90)+'px','no room under: over the tile');assert.equal(tip.dataset.side,'above');
  e5.innerHeight=800;ev('keydown',hub,{key:'Escape'});
}

/* ---- 4b. The tip: hover is not checked here (no pointer), but focus, keys and taps are ---- */
{
  const e4=portal();load(e4,'static/js/glossary-terms.js','static/js/glossary.js');
  const pg4=page(e4);doc._on.DOMContentLoaded[0]();e4.tick();
  const ev=(type,target,more={})=>{const e={target,key:'',prevented:false,stopped:false,preventDefault(){this.prevented=true},stopPropagation(){this.stopped=true},...more};for(const fn of doc._on[type]||[])fn(e);return e};
  const word=marks(doc.getElementById('save'))[0];word.box={left:100,top:300,right:180,bottom:318,width:80,height:18};
  const tipNow=()=>doc.querySelector('.gloss-tip');
  assert.equal(tipNow(),null,'no tip until one is asked for');
  word.focus();ev('focusin',word);
  let tip=tipNow();
  assert(tip&&tip.parentNode===doc.body&&tip.getAttribute('role')==='tooltip'&&tip.classList.contains('is-shown'),'moving to a word with the keyboard shows its tip');
  assert.equal(tip.children[0].textContent,'Checkpoint');assert.equal(tip.children[1].textContent,GLOSSARY.find(t=>t.id==='checkpoint').short);
  assert.equal(tip.children[2].textContent,'Learn more');assert.equal(tip.children[2].href,'#help/term/checkpoint');assert.equal(tip.children[2].hidden,false);
  assert.equal(tip.style.top,(300-8-0)+'px','above the word');
  // Tab goes into the tip's link, and on from the word after it: never a trap
  let k=ev('keydown',word,{key:'Tab'});assert(k.prevented&&doc.activeElement===tip.children[2],'Tab reaches Learn more');
  tip.children[2].fire('keydown',{key:'Tab',shiftKey:true});assert.equal(doc.activeElement,word,'Shift+Tab returns to the word');assert(tipNow());
  tip.children[2].focus();tip.children[2].fire('keydown',{key:'Tab'});assert.equal(doc.activeElement,word);assert.equal(tipNow(),null,'Tab from the link leaves through the word and closes the tip');
  // Escape closes the tip and nothing else
  ev('focusin',word);assert(tipNow());k=ev('keydown',word,{key:'Escape'});assert(k.prevented&&k.stopped&&!tipNow(),'Escape closes the tip first');
  k=ev('keydown',word,{key:'Escape'});assert(!k.prevented,'with no tip open Escape is the page\'s own');
  // a tap or click: on, and a later one off; a click elsewhere closes it; a word in a label does not tick its box
  k=ev('click',word);assert(k.prevented&&tipNow());
  e4.Date=Date;const real=Date.now;Date.now=()=>real()+1000;k=ev('click',word);Date.now=real;assert(!tipNow(),'a second tap closes it');
  ev('click',word);ev('click',doc.getElementById('storage'));assert(!tipNow(),'a click elsewhere closes it');
  ev('keydown',word,{key:'Enter'});assert(tipNow());ev('keydown',word,{key:' '});assert(!tipNow(),'Enter and Space open and close it');
  // a tab reached with the keyboard: the meaning shows, without a link that could not be reached, and the tab still works
  const tab4=doc.getElementById('tab-handoff');marks(tab4)[0].box={left:50,top:100,right:110,bottom:118,width:60,height:18};tab4.box={left:40,top:90,right:150,bottom:130,width:110,height:40};
  doc.focusVisible=true;tab4.focus();ev('focusin',tab4);
  tip=tipNow();assert(tip&&tip.children[0].textContent==='Handoff'&&tip.children[2].hidden===true);
  assert(parseInt(tip.style.top,10)>=130+8||parseInt(tip.style.top,10)<90,'the tip is not on the tab');
  k=ev('click',marks(tab4)[0]);assert(!k.prevented,'a click on a tab\'s word is the tab\'s click');
  ev('focusout',tab4,{relatedTarget:word});e4.tick();assert(!tipNow());
  // hub 1.227.0: a press on a tab or menu entry sends its tip away at once, and it stays away until the pointer or focus left and came back
  const boardTab=doc.getElementById('board-tab'),boardWord=marks(boardTab)[0],skillsTab=doc.getElementById('skills-tab'),skillsWord=marks(skillsTab)[0],mouse={pointerType:'mouse'};
  boardTab.box={left:8,top:200,right:228,bottom:240,width:220,height:40};boardWord.box={left:44,top:211,right:86,bottom:229,width:42,height:18};
  skillsTab.box={left:8,top:244,right:228,bottom:284,width:220,height:40};skillsWord.box={left:44,top:255,right:80,bottom:273,width:36,height:18};
  doc.focusVisible=false;
  ev('pointerover',boardWord,mouse);assert(!tipNow(),'a hover waits a moment');e4.tick();
  tip=tipNow();assert(tip&&tip.children[0].textContent==='Board'&&tip.classList.contains('is-quiet')&&tip.children[2].hidden,'a menu entry\'s tip is a label only');
  ev('pointerdown',boardWord,mouse);assert(!tipNow(),'the press hides it at once');
  boardTab.focus();ev('focusin',boardTab);k=ev('click',boardWord,{detail:1});assert(!k.prevented&&!tipNow(),'the click is the entry\'s own, and no tip');
  ev('pointerout',boardWord,{...mouse,relatedTarget:boardTab});ev('pointerover',boardWord,{...mouse,relatedTarget:boardTab});e4.tick();
  assert(!tipNow(),'the pointer moved inside the entry: it has not left, so the tip stays away');
  ev('pointerout',boardWord,{...mouse,relatedTarget:pg4.main});ev('pointerover',boardWord,{...mouse,relatedTarget:pg4.main});e4.tick();
  assert(tipNow()&&tipNow().children[0].textContent==='Board','left and came back: the tip shows again');
  // the tip reaches over the next entry: a press there sends it away too
  ev('pointerdown',skillsWord,mouse);assert(!tipNow(),'a press on the neighbouring entry hides the tip that reached over it');
  ev('click',skillsWord,{detail:1});ev('pointerout',skillsWord,{...mouse,relatedTarget:pg4.main});
  // a quick press, before the tip had come: it never opens (it used to open afterwards and stay over the entries below)
  ev('pointerover',skillsWord,mouse);ev('pointerdown',skillsWord,mouse);ev('click',skillsWord,{detail:1});e4.tick();
  assert(!tipNow(),'pressed before the tip came: it does not come');
  ev('pointerout',skillsWord,{...mouse,relatedTarget:pg4.main});
  // a press anywhere else hides a label-only tip; a word with its own tip is not disturbed by a press on it
  ev('pointerover',skillsWord,mouse);e4.tick();assert(tipNow());ev('pointerdown',pg4.main,mouse);assert(!tipNow());
  ev('pointerout',skillsWord,{...mouse,relatedTarget:pg4.main});
  ev('click',word);assert(tipNow());ev('pointerdown',word,mouse);assert(tipNow(),'a pinned tip of a word in the text stays through a press on it');ev('click',doc.getElementById('storage'));assert(!tipNow());
  // the keyboard: Enter or Space on the entry hides the tip; it shows again when focus has left and come back
  doc.focusVisible=true;boardTab.focus();ev('focusin',boardTab);assert(tipNow()&&tipNow().children[0].textContent==='Board');
  k=ev('keydown',boardTab,{key:'Enter'});assert(!tipNow()&&!k.prevented,'Enter presses the entry: the tip goes, the key is the entry\'s own');
  ev('click',boardTab,{detail:0});ev('focusin',boardTab);assert(!tipNow(),'still on the entry: no tip');
  ev('focusout',boardTab,{relatedTarget:skillsTab});skillsTab.focus();ev('focusin',skillsTab);assert(tipNow()&&tipNow().children[0].textContent==='Skill');
  k=ev('keydown',skillsTab,{key:' '});assert(!tipNow()&&!k.prevented,'Space too');
  ev('focusout',skillsTab,{relatedTarget:boardTab});boardTab.focus();ev('focusin',boardTab);assert(tipNow()&&tipNow().children[0].textContent==='Board','focus left and came back: the tip shows again');
  tab4.focus();ev('focusin',tab4);assert.equal(tipNow().children[0].textContent,'Handoff');k=ev('keydown',tab4,{key:'Enter'});assert(!tipNow(),'a tab is pressed the same way');
  ev('focusout',tab4,{relatedTarget:word});e4.tick();doc.focusVisible=false;
  // an entry that left the page holds nothing back
  ev('pointerdown',boardWord,mouse);assert.equal(e4.glossHeld(boardTab,'pointer'),true);boardTab.remove();assert.equal(e4.glossHeld(boardTab,'pointer'),false);
  // inside a pop-up the tip is put in the pop-up, where it can be seen and used
  const inDlg=marks(pg4.dlg)[0];inDlg.box={left:60,top:200,right:120,bottom:218,width:60,height:18};
  ev('focusin',inDlg);assert.equal(tipNow().parentNode,pg4.dlg);ev('keydown',inDlg,{key:'Escape'});
  // a word that left the page takes its tip with it
  ev('focusin',word);word.parentNode.textContent='gone';e4.glossMove();assert(!tipNow());
}

/* ---- 5. Help: addresses, the Glossary, the guides and their links ---- */
{
  const e=portal();
  vm.runInContext('let routeReady=true,currentView="board";const routeWrites=[];function routeHash(){return "#board"}async function routeGo(h){return h==="#skills"}function routeWrite(){routeWrites.push(routeHash())}function view(){}',e);
  load(e,'static/js/markdown.js','static/js/glossary-terms.js','static/js/glossary.js','static/js/help.js');
  const menu=h('div#settings-menu',{hidden:''},h('button#settings-all','All settings')),toggle=h('button#settings-toggle','Settings');
  doc.body.append(h('aside#sidebar',h('div.settings',toggle,menu)),h('main#main',h('section.view#settings-view',h('div.pane#settings-pane-general',h('article.panel#settings-appearance',h('h3','Appearance'))))));
  for(const fn of doc._on.DOMContentLoaded)fn();e.tick();
  // where Help is offered
  const open=doc.getElementById('help-open');
  assert(open&&open.textContent==='Help'&&menu.lastElementChild===open,'Help is the last entry of the Settings menu');
  menu.prepend(open);toggle.fire('click');assert.equal(menu.lastElementChild,open,'and stays last when the menu puts itself in order');
  const words=doc.getElementById('settings-help-words'),box=doc.getElementById('help-underline');
  assert(words&&words.parentNode===doc.getElementById('settings-pane-general')&&words.querySelector('h3').textContent==='Help with words');
  assert.equal(box.checked,true);box.checked=false;box.onchange();assert.equal(e.store.get('aihub-gloss'),'off');box.checked=true;box.onchange();assert(!e.store.has('aihub-gloss'));
  // addresses
  const P=e.helpParse;
  assert.equal(P('#board'),null);assert.equal(P('#helpful'),null);assert.equal(P(''),null);
  assert.deepEqual({...P('#help')},{tab:'glossary',term:'',guide:'',anchor:''});
  assert.deepEqual({...P('#help/term/break-glass')},{tab:'glossary',term:'break-glass',guide:'',anchor:''});
  assert.deepEqual({...P('#help/guides')},{tab:'guides',term:'',guide:'',anchor:''});
  assert.deepEqual({...P('#help/guide/docs/agent-board.md/4-the-leader-and-the-fallback')},{tab:'reader',term:'',guide:'docs/agent-board.md',anchor:'4-the-leader-and-the-fallback'});
  assert.deepEqual({...P('#help/guide/client/SETUP.md')},{tab:'reader',term:'',guide:'client/SETUP.md',anchor:''});
  assert.deepEqual({...P('#help/guide/docs/releases/1.210.1.md')},{tab:'reader',term:'',guide:'docs/releases/1.210.1.md',anchor:''});
  assert.equal(P('#help/guide/nothing').tab,'guides');
  // closed: the portal's own address; other addresses still go where they went
  assert.equal(e.routeHash(),'#board');
  // the guides this hub has (a packaged hub: fewer than the glossary points at)
  const guide=['# The agent board','','Intro with <b>raw html</b> and <script>alert(1)</script>.','','## 1. Put agents on the roster','','See [clashes](clashes.md#settling-one), [the client guide](../client/SETUP.md), [the roadmap](orchestration-roadmap.md),',
    '[source](../hubstore/board.py), [a site](https://example.org/x), [mail](mailto:a@example.org), [bad](javascript:alert(1)), [worse](//evil.example/x),','[data](data:text/html;base64,AAAA), [up](../../etc/passwd) and [here](#5-add-work). ![shot](images/board.png)',
    '','## 4. The leader and the fallback','','Text.','','### Models','','Text.','','## 5. Add work','','Text.','','## 6. What happens to a task','','Text.'].join('\n');
  const listed=[{path:'client/SETUP.md',title:'Setting up a computer: the client guide',group:'setup',bytes:10},{path:'docs/agent-board.md',title:'The agent board',group:'guide',bytes:guide.length},
    {path:'docs/clashes.md',title:'Clashes',group:'guide',bytes:10},{path:'docs/releases/1.210.1.md',title:'Release 1.210.1',group:'release',bytes:10}];
  e.answers.help_docs_list=()=>({guides:listed,max_bytes:400000});
  e.answers.help_doc_read=({path:p})=>{if(p==='docs/agent-board.md')return {path:p,title:'The agent board',text:guide};if(p==='docs/clashes.md')return {path:p,title:'Clashes',text:'# Clashes\n\n## Settling one\n\nPick.'};throw Error('This hub does not ship that guide')};
  const flush=async()=>{for(let i=0;i<12;i++)await null;e.tick();for(let i=0;i<12;i++)await null};
  (async()=>{
    assert.equal(await e.routeGo('#skills'),true);assert.equal(doc.getElementById('help-dialog'),null,'another address does not open Help');
    // the Settings menu opens the Glossary
    await open.click();await flush();
    const d=doc.getElementById('help-dialog');
    assert(d&&d.open&&d.getAttribute('data-gloss')==='off'&&d.getAttribute('aria-labelledby')==='help-title');
    assert.equal(menu.hidden,true);assert.equal(e.routeHash(),'#help');assert.equal(vm.runInContext('routeWrites[routeWrites.length-1]',e),'#help');
    const cards=d.querySelectorAll('.help-term');
    assert.equal(cards.length,GLOSSARY.length);
    const names=cards.map(c=>c.querySelector('h4').textContent);
    assert.deepEqual(names,names.slice().sort((a,b)=>a.localeCompare(b,undefined,{sensitivity:'base'})),'A to Z');
    assert.equal(marks(d).length,0,'the Glossary itself is not underlined');
    const lease=doc.getElementById('help-term-lease');
    assert(lease.querySelector('.help-short').textContent.startsWith('How long')&&lease.querySelector('.help-also').textContent.startsWith('Also called: lease recovery'));
    // find a word: every word typed must be in the entry; its other names count
    const find=doc.getElementById('help-find');
    find.value='controller';find.fire('input');
    assert.deepEqual(d.querySelectorAll('.help-term').filter(c=>!c.hidden).map(c=>c.dataset.term),['leader'],'"controller" finds the leader');
    assert(d.querySelectorAll('.help-letter').filter(x=>!x.hidden).length===1&&/1 of 35 words|1 of \d+ words/.test(d.querySelector('#help-pane-glossary').querySelectorAll('p')[0].textContent));
    find.value='zzzz';find.fire('input');assert.match(d.querySelector('#help-pane-glossary').querySelectorAll('p')[0].textContent,/No word matches/);
    find.fire('keydown',{key:'Escape'});assert.equal(find.value,'','Escape clears the box first');assert.equal(d.open,true);
    assert.deepEqual(e.helpMatches(GLOSSARY,'save note').includes('checkpoint'),true);assert.deepEqual(e.helpMatches(GLOSSARY,''),GLOSSARY.map(t=>t.id));
    // "Read the guide" only for guides this hub has
    const guideButton=id=>doc.getElementById('help-term-'+id).querySelector('button[data-guide]');
    assert.equal(guideButton('leader').hidden,false);assert.equal(guideButton('leader').textContent,'Read the guide: The agent board');
    assert.equal(guideButton('provenance').hidden,true,'this hub has no provenance guide: no button');assert.equal(guideButton('revision'),null);
    // one word by its address, found even when the box hid it
    find.value='board';find.fire('input');
    assert.equal(await e.routeGo('#help/term/break-glass'),true);await flush();
    const bg=doc.getElementById('help-term-break-glass');
    assert(!bg.hidden&&bg.classList.contains('is-target')&&doc.activeElement===bg&&bg.scrolledTo,'the word is shown, marked and focused');assert.equal(e.routeHash(),'#help/term/break-glass');
    await bg.querySelectorAll('button').find(b=>b.textContent==='Copy link').click();assert.equal(e.copied,'https://hub.test/ai/#help/term/break-glass');
    // the list of guides
    await d.querySelectorAll('.help-tabs button')[1].click();await flush();
    assert.equal(e.routeHash(),'#help/guides');
    const list=d.querySelector('.help-guide-list');
    assert.deepEqual(list.children.map(b=>b.tagName+':'+b.querySelectorAll('li').length),['SECTION:2','SECTION:1','DETAILS:1'],'guides, setting up, and the release notes folded');
    const gfind=doc.getElementById('help-guide-find');gfind.value='clash';gfind.fire('input');
    assert.deepEqual(list.querySelectorAll('li').filter(li=>!li.hidden).map(li=>li.textContent),['Clashes']);gfind.value='';gfind.fire('input');
    // a tip's Learn more: the word's guide at its heading when this hub has it, else the word
    e.shut(d);assert.equal(e.routeHash(),'#board','closed: the address is the portal\'s again');
    e.helpOpen({term:'leader',guide:true});await flush();
    assert.equal(e.routeHash(),'#help/guide/docs/agent-board.md/4-the-leader-and-the-fallback');
    const body=d.querySelector('.help-doc'),mdb=body.querySelector('.md-body');
    assert(mdb,'drawn by the portal\'s Markdown renderer');
    const target=mdb.querySelectorAll('[data-anchor]').find(x=>x.dataset.anchor==='4-the-leader-and-the-fallback');
    assert(target.scrolledTo&&doc.activeElement===target,'opened at the heading');
    assert.equal(doc.getElementById('help-doc-title').textContent,'The agent board');
    // the file's HTML stays text; nothing in it becomes an element
    assert.equal(mdb.querySelectorAll('script').length+mdb.querySelectorAll('b').length+mdb.querySelectorAll('img').length,0);assert(mdb.textContent.includes('<script>alert(1)</script>'));
    // links: other sites in a new tab without an opener; guides here; everything else plain text
    const as=mdb.querySelectorAll('a');
    assert.deepEqual(as.map(a=>a.href),['https://example.org/x','mailto:a@example.org'],'only http, https and mailto become links');
    for(const a of as){assert.equal(a.target,'_blank');assert(/\bnoopener\b/.test(a.rel)&&/\bnoreferrer\b/.test(a.rel))}
    const inside=mdb.querySelectorAll('button.md-link').map(b=>b.textContent);
    assert.deepEqual(inside,['clashes','the client guide','here'],'guides this hub lists, and a heading of this guide: '+inside);
    const dead=mdb.querySelectorAll('.md-deadlink').map(s=>s.textContent);
    assert.deepEqual(dead,['the roadmap','source','bad','worse','data','up','🖼 shot'],'not opened here: '+dead);
    assert.match(mdb.querySelectorAll('.md-deadlink')[0].title,/^Not one of the guides shown here: docs\/orchestration-roadmap\.md$/);
    // headings: an address each, and a list of them for a long guide
    const anchors=mdb.querySelectorAll('button.help-anchor');
    assert.equal(anchors.length,6);assert.match(anchors[1].getAttribute('aria-label'),/^Copy a link to this heading: 1\. Put agents on the roster$/);
    await anchors[4].click();assert.equal(e.copied,'https://hub.test/ai/#help/guide/docs/agent-board.md/5-add-work');assert.equal(e.routeHash(),'#help/guide/docs/agent-board.md/5-add-work');
    const toc=d.querySelector('.help-toc');
    assert.equal(toc.hidden,false);assert.deepEqual(toc.querySelectorAll('li').map(li=>li.className+':'+li.textContent),['help-toc-2:1. Put agents on the roster','help-toc-2:4. The leader and the fallback','help-toc-3:Models','help-toc-2:5. Add work','help-toc-2:6. What happens to a task']);
    await toc.querySelectorAll('button')[0].click();assert.equal(e.routeHash(),'#help/guide/docs/agent-board.md/1-put-agents-on-the-roster');
    // a link to another guide opens it here, at its heading
    await mdb.querySelectorAll('button.md-link')[0].click();await flush();
    assert.equal(e.routeHash(),'#help/guide/docs/clashes.md/settling-one');assert.equal(doc.getElementById('help-doc-title').textContent,'Clashes');
    assert.equal(toc.hidden,true,'a short guide needs no list of headings');
    // Back to glossary returns to the word Help was opened for
    await d.querySelectorAll('.help-reader-bar button')[0].click();await flush();
    assert.equal(e.routeHash(),'#help/term/leader');assert(doc.getElementById('help-term-leader').classList.contains('is-target'));
    // an address for another place closes Help and goes there
    assert.equal(await e.routeGo('#skills'),true);assert.equal(d.open,false);assert.equal(e.routeHash(),'#board');
    // a guide this hub does not ship, by address: said plainly, nothing breaks
    assert.equal(await e.routeGo('#help/guide/docs/provenance.md'),true);await flush();
    assert.equal(doc.getElementById('help-doc-title').textContent,'This guide is not here');assert.match(body.textContent,/does not ship that guide/);
    // Learn more for a word whose guide is missing stays on the word
    e.helpOpen({term:'provenance',guide:true});await flush();assert.equal(e.routeHash(),'#help/term/provenance');
    // hub 1.227.0: What's new at the foot of Help. Not offered without the release notes script, or to someone who may not read the notes
    const news=doc.getElementById('help-whats-new');
    assert(news&&news.textContent==="What's new"&&news.getAttribute('aria-haspopup')==='dialog'&&news.parentNode.classList.contains('actions')&&news.parentNode.children[0]===news,'at the foot, before Close');
    assert.equal(news.hidden,true,'this page has no whats-new.js: not offered');assert.equal(await e.helpWhatsNew(),false);assert.equal(d.open,true);
    const asked=[];e.whatsNewAgain=async o=>{asked.push(o);await o.before();asked.push('help open: '+d.open);return true};
    e.portalMay=op=>op!=='release_notes';e.helpOpen();assert.equal(news.hidden,true,'not for someone who may not read release notes');
    e.portalMay=()=>true;e.shut(d);toggle.focus();e.helpOpen({from:toggle});assert.equal(news.hidden,false,'offered');
    await news.click();await flush();
    assert.equal(asked.length,2);assert.equal(asked[0].from,toggle,'the notes give focus back to where Help was opened from');
    assert.equal(asked[1],'help open: false','Help has closed before the notes open: one pop-up never opens over another');assert.equal(e.routeHash(),'#board');
    e.helpOpen();e.shut(d);assert.equal(asked.length,2,'closing Help later opens nothing');
    // the notes turn out to be missing: Help stays as it is (whats-new.js says so in a message and never asks Help to close)
    e.whatsNewAgain=async o=>{asked.push('none');return false};e.helpOpen();await news.click();await flush();assert.equal(d.open,true);assert.equal(asked.pop(),'none');e.shut(d);
    delete e.whatsNewAgain;
    // the hub cannot list its guides: the Glossary still works and says why the guides do not show
    const e3=portal();load(e3,'static/js/markdown.js','static/js/glossary-terms.js','static/js/glossary.js','static/js/help.js');
    e3.helpOpen({tab:'guides'});for(let i=0;i<40;i++)await null;
    const d3=doc.getElementById('help-dialog');
    assert.match(d3.querySelector('#help-pane-guides').querySelectorAll('p')[0].textContent,/The guides could not be read: Unknown operation/);
    assert.equal(d3.querySelectorAll('.help-term').length,GLOSSARY.length);
    console.log(`Glossary and Help: ${GLOSSARY.length} words, each whole and pointing at a real guide and heading; marks only headings, labels, tabs and help text, once a panel; guides open here with safe links`);
  })().catch(err=>{console.error(err);process.exit(1)});
}
