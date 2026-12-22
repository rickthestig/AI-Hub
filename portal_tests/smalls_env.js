// A small page for the node tests of hub 1.220.0 to 1.224.0 (shortcuts, offline banner, waiting count, copy and link, what's new).
// It builds on stand_in_dom.js and adds what those scripts need: a document that makes and finds elements, events that can be sent by
// hand, storage, timers that the test moves forward itself, and a context that loads portal scripts the way the page does (one shared
// set of names). Not a browser: no layout and no styles.
const fs=require('node:fs'),vm=require('node:vm'),path=require('node:path');
const standIn=require('./stand_in_dom.js');
const STATIC=path.join(__dirname,'..','static');
function storage(){
  const m=new Map();
  return {getItem:k=>m.has(k)?m.get(k):null,setItem:(k,v)=>{m.set(k,String(v))},removeItem:k=>{m.delete(k)},clear:()=>m.clear(),get length(){return m.size},key:i=>[...m.keys()][i]??null,_m:m};
}
function page(opts={}){
  const dom=standIn(),{mk,nodes,walk}=dom;
  const listeners=new Map();   // target -> {type: [fn]}
  const on=(target,type,fn)=>{if(!listeners.has(target))listeners.set(target,{});const l=listeners.get(target);(l[type]=l[type]||[]).push(fn)};
  const fire=(target,type,ev={})=>{const e={type,target,defaultPrevented:false,preventDefault(){e.defaultPrevented=true},stopPropagation(){e.stopped=true},...ev};
    for(const fn of ((listeners.get(target)||{})[type]||[]).slice())fn(e);
    const h=target['on'+type];if(typeof h==='function')h(e);
    return e};
  const make=tag=>{
    const n=mk(String(tag).toLowerCase());
    n.tagName=String(tag).toUpperCase();n.hidden=false;n.disabled=false;n.value='';n.title='';n.open=false;
    n.addEventListener=(type,fn)=>on(n,type,fn);
    n.removeEventListener=(type,fn)=>{const l=(listeners.get(n)||{})[type];if(l){const i=l.indexOf(fn);if(i>=0)l.splice(i,1)}};
    n.dispatchEvent=e=>fire(n,e.type,e);
    n.click=()=>{if(!n.disabled)fire(n,'click')};
    n.hasAttribute=k=>k in n.attrs;
    n.contains=x=>walk(n).includes(x);
    n.showModal=()=>{n.open=true};n.close=()=>{if(n.open){n.open=false;fire(n,'close')}};
    n.select=()=>{n.selected=true};n.blur=()=>{n.focused=false};
    n.scrollIntoView=()=>{};n.getBoundingClientRect=()=>({left:0,top:0,right:0,bottom:0,width:0,height:0});
    n.after=(...xs)=>{const p=n.parentNode;if(!p)return;let ref=n.nextSibling;for(const x of xs){const y=typeof x==='string'?mk('#text',x):x;p.insertBefore(y,ref)}};
    n.before=(...xs)=>{const p=n.parentNode;if(!p)return;for(const x of xs){const y=typeof x==='string'?mk('#text',x):x;p.insertBefore(y,n)}};
    Object.defineProperty(n,'firstElementChild',{get(){return n.children.find(c=>c.tag!=='#text')||null}});
    if(!('lastElementChild' in n))Object.defineProperty(n,'lastElementChild',{configurable:true,get(){return n.children.filter(c=>c.tag!=='#text').pop()||null}});
    Object.defineProperty(n,'childElementCount',{get(){return n.children.filter(c=>c.tag!=='#text').length}});
    Object.defineProperty(n,'offsetParent',{get(){let c=n;while(c){if(c.hidden)return null;c=c.parentNode}return n.parentNode}});
    return n;
  };
  const html=make('html'),head=make('head'),body=make('body'),main=make('main');
  html.append(head,body);body.append(main);main.id='main';
  const text=n=>walk(n).filter(x=>x.children.length===0).map(x=>x.textContent).join('');
  const document={documentElement:html,head,body,title:opts.title||'AI Hub',hidden:false,activeElement:body,
    createElement:make,createElementNS:(ns,tag)=>make(tag),createTextNode:t=>mk('#text',t),
    getElementById:id=>{const n=nodes[id];return n&&walk(html).includes(n)?n:null},
    querySelector:sel=>html.querySelector(sel),querySelectorAll:sel=>html.querySelectorAll(sel),
    addEventListener:(type,fn)=>on(document,type,fn),removeEventListener:()=>{},dispatchEvent:e=>fire(document,e.type,e)};
  // Timers the test moves forward by hand.
  let now=opts.now||1766300000000,seq=0;const timers=[];
  const setTimeout_=(fn,ms=0)=>{const id=++seq;timers.push({id,at:now+Math.max(0,ms),fn});return id};
  const clearTimeout_=id=>{const i=timers.findIndex(t=>t.id===id);if(i>=0)timers.splice(i,1)};
  const setInterval_=(fn,ms)=>{const id=++seq;timers.push({id,at:now+ms,fn,every:ms});return id};
  const advance=async ms=>{
    const end=now+ms;
    for(;;){
      timers.sort((a,b)=>a.at-b.at);
      const t=timers[0];
      if(!t||t.at>end)break;
      now=t.at;
      if(t.every)t.at=now+t.every;else timers.shift();
      t.fn();
      for(let i=0;i<40;i++)await Promise.resolve();
    }
    now=end;for(let i=0;i<40;i++)await Promise.resolve();
  };
  class FakeDate extends Date{constructor(...a){if(a.length)super(...a);else super(now)}static now(){return now}}
  const local=storage(),session=storage();
  // As in a browser, the window is the set of global names itself: window.api=... replaces what api() calls.
  const env={document,localStorage:local,sessionStorage:session,location:{pathname:'/',search:'',hash:'',origin:'https://hub.example',href:'https://hub.example/'},
    navigator:{onLine:true,platform:'Linux x86_64',userAgent:'node'},console,
    setTimeout:setTimeout_,clearTimeout:clearTimeout_,setInterval:setInterval_,clearInterval:clearTimeout_,Date:FakeDate,Promise,Map,Set,WeakSet,WeakMap,JSON,Math,
    el:(tag,t,cls)=>{const n=make(tag);if(t!==undefined)n.textContent=t;if(cls)n.className=cls;return n},
    $:id=>document.getElementById(id),
    notices:[],noticeListeners:[],
    icon:()=>make('svg'),
    shut:d=>d.close(),openDialog:d=>d.showModal(),
    portalMay:()=>true,run:fn=>async e=>{try{await fn(e)}catch(err){env.notice(err.message,true)}},
    ...opts.globals};
  env.addEventListener=(type,fn)=>on(env,type,fn);env.removeEventListener=()=>{};env.dispatchEvent=e=>fire(env,e.type,e);
  const window=env;env.window=env;
  env.notice=(t,error=false,o)=>{env.notices.push([t,!!error,o||null]);for(const fn of env.noticeListeners)fn(t,!!error);return make('div')};
  env.globalThis=env;
  vm.createContext(env);
  const load=file=>vm.runInContext(fs.readFileSync(path.join(STATIC,file),'utf8'),env,{filename:file});
  const run=code=>vm.runInContext(code,env);
  return {env,window,document,html,head,body,main,make,fire,load,run,advance,text,walk,nodes,local,session,timers,setNow:t=>{now=t},now:()=>now};
}
module.exports={page,storage,STATIC};
