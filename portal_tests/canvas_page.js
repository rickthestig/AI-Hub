// A stand-in page for Canvas (hub 1.294.0; portal_tests/canvas_test.js and canvas_live.js use it): elements with parents, styles and events that bubble,
// enough of selectors, and a stage of a given size, so that the real canvas scripts, markdown.js and the portal's More menu run in node as they do in the page.
// No layout: a text field says that it needs 20 pixels a line. frames() runs what waits for the next picture.
const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const read=f=>fs.readFileSync(path.join(__dirname,'..','static','js',f),'utf8');
function page({api,width=1200,height=800,touch=false,may=()=>true,store=new Map()}={}){
  const said=[],asked=[],answers=[],frames=new Map(),opened=[],listeners={};
  class N{
    constructor(tag){this.tagName=tag==='#text'?tag:tag.toUpperCase();this.tag=tag.toLowerCase();this.nodeType=tag==='#text'?3:1;this.kids=[];this.parentNode=null;this.dataset={};this.attrs={};this.on={};this._t='';this.hidden=false;this.disabled=false;this._c='';if(tag==='input'||tag==='textarea')this.value='';
      const st={};this.style=new Proxy(st,{get:(o,k)=>k==='setProperty'?(n,v)=>{o[n]=String(v)}:k==='removeProperty'?n=>{delete o[n]}:o[k]??'',set:(o,k,v)=>{o[k]=v;return true}});
      this.classList={add:(...c)=>{this.className=[...new Set([...this._l(),...c])].join(' ')},remove:(...c)=>{this.className=this._l().filter(x=>!c.includes(x)).join(' ')},contains:c=>this._l().includes(c),toggle:(c,on)=>{on??=!this._l().includes(c);this.classList[on?'add':'remove'](c);return on}};}
    _l(){return this.className.split(/\s+/).filter(Boolean)}
    get className(){return this._c}set className(v){this._c=String(v)}
    get children(){return this.kids.filter(k=>k.nodeType===1)}get childNodes(){return this.kids}get childElementCount(){return this.children.length}
    get firstChild(){return this.kids[0]||null}get lastChild(){return this.kids.at(-1)||null}get firstElementChild(){return this.children[0]||null}get lastElementChild(){return this.children.at(-1)||null}
    get nextSibling(){const p=this.parentNode;return p?p.kids[p.kids.indexOf(this)+1]||null:null}
    get textContent(){return this.nodeType===3?this._t:this.kids.map(k=>k.textContent).join('')}
    set textContent(v){if(this.nodeType===3){this._t=String(v);return}for(const k of this.kids)k.parentNode=null;this.kids=[];if(String(v)!=='')this.append(String(v))}
    get isConnected(){let n=this;while(n.parentNode)n=n.parentNode;return n===doc.documentElement}
    append(...xs){for(const x of xs)this._put(x,this.kids.length)}prepend(...xs){xs.reverse().forEach(x=>this._put(x,0))}
    _put(x,i){if(x&&x.fragment){for(const k of [...x.kids])this._put(k,i++);return}if(!(x instanceof N)){const t=new N('#text');t._t=String(x);x=t}else if(x.parentNode){const p=x.parentNode,j=p.kids.indexOf(x);p.kids.splice(j,1);if(p===this&&j<i)i--}x.parentNode=this;this.kids.splice(i,0,x)}
    insertBefore(x,r){this._put(x,r?this.kids.indexOf(r):this.kids.length);return x}before(...xs){for(const x of xs)this.parentNode._put(x,this.parentNode.kids.indexOf(this))}after(...xs){for(const x of xs.reverse())this.parentNode._put(x,this.parentNode.kids.indexOf(this)+1)}
    replaceChildren(...xs){const had=doc.activeElement;for(const k of this.kids)k.parentNode=null;this.kids=[];this.append(...xs);lost(had)}
    replaceWith(...xs){const p=this.parentNode,i=p.kids.indexOf(this);this.parentNode=null;p.kids.splice(i,1);xs.forEach((x,j)=>p._put(x,i+j))}
    remove(){const p=this.parentNode;if(!p)return;const had=doc.activeElement;p.kids.splice(p.kids.indexOf(this),1);this.parentNode=null;lost(had)}
    contains(x){for(;x;x=x.parentNode)if(x===this)return true;return false}
    setAttribute(k,v){v=String(v);this.attrs[k]=v;if(k==='class')this.className=v;else if(k==='id')this.id=v;else if(k.startsWith('data-'))this.dataset[k.slice(5)]=v}getAttribute(k){return k==='class'?this.className:this.attrs[k]??null}removeAttribute(k){delete this.attrs[k]}hasAttribute(k){return k in this.attrs}
    addEventListener(t,f,o){(this.on[t]=this.on[t]||[]).push([f,o&&o.once])}removeEventListener(t,f){this.on[t]=(this.on[t]||[]).filter(x=>x[0]!==f)}
    dispatch(e){e.target??=this;for(let n=this;n;n=n.parentNode||(n===doc.documentElement?doc:null)){e.currentTarget=n;for(const x of [...(n.on&&n.on[e.type]||[])]){if(x[1])n.on[e.type]=n.on[e.type].filter(y=>y!==x);x[0](e)}const h=n['on'+e.type];if(typeof h==='function')h.call(n,e);if(e.stopped||e.bubbles===false)break}return !e.defaultPrevented}
    click(){if(this.disabled)return;if(this.tag==='input'&&this.type==='checkbox'){this.checked=!this.checked;this.dispatch(ev('change'))}for(let n=this.parentNode;n;n=n.parentNode)for(const x of n.on&&n.on.click||[])if(n.className.includes('hc-menu'))x[0](ev('click',{target:this}));const go=this.onclick,e=ev('click',{target:this,currentTarget:this});if(go)return go.call(this,e);this.dispatch(e)}
    focus(){if(this.disabled)return;const was=doc.activeElement;if(was===this)return;doc.activeElement=this;if(was&&was.dispatch)was.dispatch(ev('blur',{bubbles:false}))}blur(){if(doc.activeElement===this){doc.activeElement=doc.body;this.dispatch(ev('blur',{bubbles:false}))}}
    matches(s){return s.split(',').some(p=>hit(this,p.trim()))}closest(s){for(let n=this;n&&n.nodeType===1;n=n.parentNode)if(n.matches(s))return n;return null}
    querySelectorAll(s){const out=[];const go=n=>{for(const k of n.children){if(k.matches(s))out.push(k);go(k)}};go(this);return out}querySelector(s){return this.querySelectorAll(s)[0]||null}
    get id(){return this._id||''}set id(v){this._id=v}
    get offsetWidth(){return this.clientWidth}get offsetHeight(){return this.clientHeight}get clientWidth(){return this.classList.contains('cv')?size.w:0}get clientHeight(){return this.classList.contains('cv')?size.h:0}
    get scrollHeight(){return this.tag==='textarea'?String(this.value).split('\n').length*20+24:0}
    getBoundingClientRect(){return {left:0,top:0,right:size.w,bottom:size.h,width:size.w,height:size.h}}
    getClientRects(){return [1]}setPointerCapture(){}animate(){return null}scrollIntoView(){}setSelectionRange(){}reportValidity(){return true}
    showModal(){this.open=true}close(){if(!this.open)return;this.open=false;this.dispatch(ev('close',{bubbles:false}))}
  }
  const lost=had=>{if(had&&had!==doc.body&&!had.isConnected){doc.activeElement=doc.body;had.dispatch(ev('blur',{bubbles:false}))}};
  function hit(n,s){   // the last part on the element, the ones before it on what holds it
    const parts=s.replace(/\s*>\s*/g,' > ').split(/\s+/),one=(x,p)=>{const m=/^([a-z][\w-]*|\*)?((?:[.#][\w-]+|\[[^\]]+\]|:[\w-]+(?:\([^)]*\))?)*)$/i.exec(p);if(!m)throw Error('selector '+p);if(m[1]&&m[1]!=='*'&&x.tag!==m[1].toLowerCase())return false;
      return (m[2].match(/[.#][\w-]+|\[[^\]]+\]|:[\w-]+(?:\([^)]*\))?/g)||[]).every(q=>{if(q[0]==='.')return x.classList.contains(q.slice(1));if(q[0]==='#')return x.id===q.slice(1);if(q[0]===':'){const y=/^:not\((.*)\)$/.exec(q);return y?!one(x,y[1]):false}
        const a=/^\[([\w-]+)(?:=["']?([^"']*)["']?)?\]$/.exec(q),k=a[1],v=k==='open'?(x.open?'':undefined):k.startsWith('data-')?x.dataset[k.slice(5)]:k==='role'?x.attrs.role:x.attrs[k];return a[2]===undefined?v!==undefined:v===a[2]})};
    const back=(x,i)=>{if(i<0)return true;if(parts[i]==='>')return !!x.parentNode&&x.parentNode.nodeType===1&&one(x.parentNode,parts[i-1])&&back(x.parentNode,i-2);for(let y=x.parentNode;y&&y.nodeType===1;y=y.parentNode)if(one(y,parts[i])&&back(y,i-1))return true;return false};
    return one(n,parts.at(-1))&&back(n,parts.length-2);
  }
  const ev=(type,o={})=>({type,bubbles:true,defaultPrevented:false,preventDefault(){this.defaultPrevented=true},stopPropagation(){this.stopped=true},...o});
  const size={w:width,h:height},doc={on:{},hidden:false,createElement:t=>new N(t),createElementNS:(_,t)=>new N(t),createDocumentFragment(){const f=new N('fragment');f.fragment=true;return f},createTextNode:t=>{const n=new N('#text');n._t=t;return n},
    addEventListener(t,f){(doc.on[t]=doc.on[t]||[]).push([f])},removeEventListener(t,f){doc.on[t]=(doc.on[t]||[]).filter(x=>x[0]!==f)}};
  doc.documentElement=new N('html');doc.body=new N('body');doc.documentElement.append(doc.body);doc.activeElement=doc.body;doc.querySelectorAll=s=>doc.documentElement.querySelectorAll(s);doc.querySelector=s=>doc.querySelectorAll(s)[0]||null;
  const $=id=>{let got=null;const go=n=>{for(const k of n.children){if(got)return;if(k.id===id){got=k;return}go(k)}};go(doc.documentElement);return got};
  const el=(t,x,c)=>{const n=new N(t);if(x!==undefined)n.textContent=x;if(c)n.className=c;return n};
  const env={console,document:doc,$,el,location:{origin:'https://hub.test',pathname:'/',hash:''},URL,Math,Date,JSON,setTimeout,clearTimeout,setInterval:()=>0,clearInterval(){},crypto:globalThis.crypto,TextEncoder,btoa,
    requestAnimationFrame:f=>{frames.set(++p.at,f);return p.at},cancelAnimationFrame:i=>{frames.delete(i)},addEventListener:(t,f)=>{listeners[t]=f},innerWidth:width,innerHeight:height,navigator:{platform:'Linux',clipboard:{async writeText(t){env.copied=t}}},
    localStorage:{get length(){return store.size},key:i=>[...store.keys()][i]??null,getItem:k=>store.has(k)?store.get(k):null,setItem:(k,v)=>{store.set(k,String(v))},removeItem:k=>{store.delete(k)}},
    prefKey:k=>k+'|me',prefGet:(k,f)=>f,prefSet(){},icon:n=>new N('svg'),pill:(t,k)=>el('span',t,'pill pill-'+k),notice:(t,bad)=>{said.push((bad?'! ':'')+t)},countNoun:(n,a,b)=>n+' '+(n===1?a:b||a+'s'),fmtBytes:n=>n+' B',fmtDateTime:t=>'earlier',
    run:f=>async e=>{try{await f(e)}catch(x){said.push('! '+x.message)}},busyHandler:(b,f)=>async e=>{if(b.disabled)return;b.disabled=true;try{await f(e)}catch(x){said.push('! '+x.message)}finally{b.disabled=false}},
    openDialog:d=>d.showModal(),shut:d=>d.close(),api:(...a)=>api(...a),portalMay:(...a)=>may(...a),projects:[],current:null,currentView:'home',boardSettingsState:{},boardAdd:o=>{opened.push(o)},openProject:async id=>{opened.push(['project',id])},view(){},boardOpen:async id=>{opened.push(['task',id])},openFileDialog:f=>{opened.push(['file',f.path])},
    askYesNo:async o=>{asked.push(o);return answers.shift()},askText:async o=>{asked.push(o);return answers.shift()},askChoice:async o=>{asked.push(o);return answers.shift()},askForm:async o=>{asked.push(o);return answers.shift()},tell:async o=>{asked.push(o)},
    edAccess:async id=>env.access,access:{may_edit:true,why:'',review:'save',locks:'off',edit_max:1048576,archived:false},edAccessCache:new Map(),edSession:()=>'portal-edit-'+(++env.count).toString(16).padStart(12,'0'),count:0,ED_LOCK_MINUTES:30,ED_RENEW_MS:600000,ED_SUMMARY_MAX:300,edAfterSave:async f=>{opened.push(['after',f.path])},edDeployNote(){},edOpen:async(...a)=>{opened.push(['text',a[0].path,a[2]])},
    fxLoadProject:async id=>{const p=await api('get_project',{project_id:id,history:false}),s=await api('file_sizes',{project_id:id,revision:p.revision}).catch(()=>({sizes:{}}));return {id:p.id,name:p.name,revision:p.revision,manifest:p.manifest,sizes:s.sizes,parts:new Set()}},refresh:async()=>{},homePaint(){}};
  env.window=env.globalThis=env;vm.createContext(env);
  const cut=(f,a,b)=>{const s=read(f);return s.slice(s.indexOf(a),s.indexOf(b,s.indexOf(a)))};
  const load=(name,code)=>vm.runInContext(code,env,{filename:name});
  load('highlight.js',read('highlight.js'));load('files.js',cut('files.js','const IMAGE_TYPES=','function searchWords'));load('file-editor.js',cut('file-editor.js','function edWarned(','/** What check_interference'));load('views.js',cut('views.js','function moreMenu(','/* ---- Status pills'));load('home-calm.js',cut('home-calm.js','function hcOpenTasks(','function hcPlan('));
  load('home.js',cut('home.js','function homeButton(','/* The first few rows'));load('markdown.js',read('markdown.js'));load('file-views.js',read('file-views.js'));for(const f of ['canvas-core.js','canvas-view.js','canvas-edit.js'])load(f,read(f));
  const p={at:0,env,doc,$,el,said,asked,answers,opened,store,size,listeners,ev,run:c=>vm.runInContext(c,env),
    frames(n=3){for(let i=0;i<n;i++)for(const [k,f] of [...frames]){frames.delete(k);f()}},
    async settle(n=6){for(let i=0;i<n;i++){await new Promise(r=>setTimeout(r,0));p.frames(1)}},
    get e(){return p.run('cvE')},get stage(){return p.e.bd.node},get chosen(){return [...p.e.bd.chosen]},
    doc_:()=>p.e.bd.doc,box:id=>p.run('cvLook')(p.e.bd.doc).by.get(id),
    // where something of the canvas is on the stage
    spot(id,fx=.5,fy=.5){const b=p.box(id);const q=p.e.bd.to(b.x+b.w*fx,b.y+b.h*fy);return [q.x,q.y]},
    under(x,y){   // what a real page would find there: the bars and dots by their own node are given by hand
      const w=p.e.bd.at(x,y),l=p.run('cvLook')(p.e.bd.doc).boxes;for(let i=l.length-1;i>=0;i--){const b=l[i];if(b.type!=='group'&&w.x>=b.x&&w.x<=b.x+b.w&&w.y>=b.y&&w.y<=b.y+b.h)return p.e.bd.card(b.id)}return p.stage},
    fire(type,x,y,o={},node){(node||p.under(x,y)).dispatch(ev(type,{clientX:x,clientY:y,button:0,buttons:1,pointerId:1,isPrimary:true,pointerType:'mouse',...o}))},
    drag(from,to,o={},node,steps=5){p.fire('pointerdown',...from,o,node);for(let i=1;i<=steps;i++){p.fire('pointermove',from[0]+(to[0]-from[0])*i/steps,from[1]+(to[1]-from[1])*i/steps,o,p.stage);p.frames(1)}p.fire('pointerup',...to,o,p.stage);p.frames()},
    tap(x,y,{again,...o}={},node){if(!again&&p.e)p.e.tapped=null;p.fire('pointerdown',x,y,o,node);p.fire('pointerup',x,y,o,node);p.frames()},
    key(k,o={}){const n=doc.activeElement;const e=ev('keydown',{key:k,...o});n.dispatch(e);p.frames();return e.defaultPrevented},
    button(root,label){const b=root.querySelectorAll('button').find(b=>b.textContent===label||b.attrs['aria-label']===label);if(!b)throw Error(`no button "${label}" among ${root.querySelectorAll('button').map(b=>b.textContent||b.attrs['aria-label']).join(' | ')}`);return b},
    async press(root,label){await p.button(root,label).click();await p.settle()}};
  return p;
}
module.exports={page};
