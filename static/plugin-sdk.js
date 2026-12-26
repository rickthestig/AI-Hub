/* aihub.js: what a plugin's screen talks to the hub with (hub 1.310.0, docs/plugins.md). A screen loads it as _hub/aihub.js, before its own scripts:
     const hub=await aihub.ready();      hub.info says who looks, at which project, and what this screen may do
   The screen runs in a locked frame: no cookies, no storage, no internet but the sites an owner allowed. Everything goes over one line to the hub's page around
   it (static/js/plugin-host.js), and the hub checks every call. Each call gives a promise; what is refused is an Error with a .code:
   off, not_approved, project, not_found, changed, too_large, full, busy, refused, bad, offline, closed. */
(()=>{
'use strict';
const root=document.currentScript.src.replace(/_hub\/aihub\.js([?#].*)?$/,''),on=new Map(),waits=new Map();
let port=null,info=null,count=0,over=false,params={};
const fail=(code,message)=>Object.assign(Error(message||code),{code});
function look(v){   // the hub's own colours, letters and spaces, as plugin-ui.css and your own styles use them: var(--surface), var(--accent)
  const r=document.documentElement;
  r.dataset.theme=v.theme;r.style.colorScheme=v.theme;
  for(const [k,x] of Object.entries(v.look||{}))if(k.startsWith('--'))r.style.setProperty(k,x);
}
function emit(name,data){for(const f of [...(on.get(name)||[])])try{f(data)}catch(e){console.error(e)}}
function heard({data:m}){
  if(m.event){
    if(m.event==='theme'){info.theme=m.data.theme;look(m.data)}
    if(m.event==='params')params={...m.data};
    if(m.event==='off'){over=true;for(const w of waits.values())w.no(fail('closed','This screen was closed.'));waits.clear()}
    emit(m.event,m.event==='params'?{...params}:m.data);return;
  }
  const w=waits.get(m.n);if(!w)return;
  if(m.progress){if(w.progress)w.progress(m.progress);return}
  waits.delete(m.n);if(m.error)w.no(fail(m.error.code,m.error.message));else w.yes(m.ok);
}
const started=new Promise((yes,no)=>{
  if(parent===window){no(fail('closed','Open this screen from the hub.'));return}
  addEventListener('message',function first(e){
    if(e.source!==parent||!e.data||e.data.aihubPlugin!==1||!e.data.info||!e.ports[0])return;
    removeEventListener('message',first);
    info=e.data.info;params={...info.params};look(info);delete info.look;port=e.ports[0];port.onmessage=heard;yes();
  });
  parent.postMessage({aihubPlugin:1,hello:1},'*');
});
started.catch(()=>{});
async function call(name,args={},progress){
  await started;if(over)throw fail('closed','This screen was closed.');
  return new Promise((yes,no)=>{
    const n=++count;waits.set(n,{yes,no,progress});
    try{port.postMessage({n,call:name,args})}catch(e){waits.delete(n);no(fail('bad',e.message))}   // something that cannot be sent, such as a function
  });
}
const bytesOf=b64=>Uint8Array.from(atob(b64),c=>c.charCodeAt(0)),asset=path=>new URL(path,root).href;
const aihub={
  ready:async()=>{await started;return aihub},
  get info(){return info},
  files:{
    list:(o={})=>call('files.list',o),
    text:async path=>{const r=await call('files.text',{path});return typeof r==='string'?r:r.text},
    bytes:(path,{onprogress}={})=>call('files.bytes',{path},onprogress),   // onprogress({done,size})
    save:(files,{summary=''}={})=>call('files.save',{files,summary}),
  },
  data:{
    list:(collection,o={})=>call('data.list',{...o,collection}),
    all:async(collection,o={})=>{const out=[];let after;do{const r=await call('data.list',{...o,collection,...(after?{after}:{})});out.push(...r.items);after=r.next}while(after);return out},
    get:(collection,id)=>call('data.get',{collection,id}),
    put:(collection,id,value,o={})=>call('data.put',{...o,collection,id,value}),
    putMany:(collection,items)=>call('data.put_many',{collection,items}),
    remove:(collection,ids)=>call('data.remove',{collection,ids:[].concat(ids)}),
    search:(q,o={})=>call('data.search',{...o,q}),
    usage:()=>call('data.usage'),
  },
  board:{
    ask:o=>call('board.ask',o),list:()=>call('board.list'),get:id=>call('board.get',{id}),
    picture:async(id,name)=>{const r=await call('board.picture',{id,name});return new Blob([bytesOf(r.data)],{type:r.mime})},
  },
  previews:{
    list:()=>call('previews.list'),start:()=>call('previews.start'),startTask:task=>call('previews.start_task',{task}),stop:id=>call('previews.stop',{id}),
    show:(id,o={})=>call('previews.show',{...o,id}),hide:()=>call('previews.hide'),pick:on=>call('previews.pick',{on:!!on}),
  },
  ui:{
    notice:text=>call('ui.notice',{text}),confirm:o=>call('ui.confirm',o),ask:o=>call('ui.ask',o),copy:text=>call('ui.copy',{text}),
    download:(name,data)=>call('ui.download',{name,data}),openFile:path=>call('ui.open_file',{path}),openTask:id=>call('ui.open_task',{id}),
    openLink:url=>call('ui.open_link',{url:String(url)}),title:text=>call('ui.title',{text}),dirty:on=>call('ui.dirty',{on:!!on}),
  },
  params:{get:()=>({...params}),set:async p=>{await call('params.set',{params:p});params={...p}}},
  on(name,f){if(!on.has(name))on.set(name,new Set());on.get(name).add(f);return()=>on.get(name).delete(f)},   // theme, params, show, hide, off, pick, preview; gives a function that ends it
  asset,
  /* A worker from one of the plugin's own files. A locked frame may not start one from an address, so a small one of its own reads the file. A module is
     brought in by import(): some browsers refuse a module worker that a locked frame made. What is sent before the file is there waits for it. */
  worker(path,{type}={}){
    const url=JSON.stringify(asset(path)),module=type==='module'||!type&&/\.mjs$/.test(path);
    const late=`const q=[],keep=e=>{e.stopImmediatePropagation();q.push(e)};addEventListener('message',keep);import(${url}).then(()=>{removeEventListener('message',keep);for(const e of q)dispatchEvent(new MessageEvent('message',{data:e.data,ports:[...e.ports]}))},e=>{setTimeout(()=>{throw e})});`;
    return new Worker(URL.createObjectURL(new Blob([module?late:`importScripts(${url});`],{type:'text/javascript'})));
  },
};
for(const k of ['files','data','board','previews','ui','params'])Object.freeze(aihub[k]);
/* A link to another site cannot open in here: the hub shows its whole address and asks. */
addEventListener('click',e=>{
  const a=e.target.closest&&e.target.closest('a[href]');
  if(!a||e.defaultPrevented||!/^https?:/.test(a.href)||a.href.startsWith(root))return;
  e.preventDefault();aihub.ui.openLink(a.href).catch(()=>{});
});
window.aihub=Object.freeze(aihub);
})();
