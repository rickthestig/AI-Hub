// A stand-in page for the tests of plugins with screens (hub 1.310.0): the elements of canvas_page.js, several listeners a kind, a hub that answers the plugin operations, and
// frames that run the real static/plugin-sdk.js in a world of their own, with a window, a parent and a message port as a browser gives them.
const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const {page}=require('./canvas_page.js'),STATIC=path.join(__dirname,'..','static'),read=f=>fs.readFileSync(path.join(STATIC,f),'utf8');
const wait=(ms=25)=>new Promise(r=>setTimeout(r,ms)),b64=b=>Buffer.from(b).toString('base64');
const URL_='oauth/plugin/abcdefghijklmnop1234/index.html';
function hub(over={}){
  const h={calls:[],on:true,screens:[{plugin:'lib',name:'Library plugin',key:'main',title:'Library',where:'project',ready:true,why:''}],opens:[],big:null,...over};
  h.api=async(op,a={})=>{
    h.calls.push([op,JSON.parse(JSON.stringify(a))]);if(h.down)throw Object.assign(Error('Could not reach the hub.'),{unreachable:true});
    const o=op.replace(/^me_/,'');if(h.ops&&h.ops[o]){const r=await h.ops[o](a);if(r!==undefined)return r}
    if(o==='plugin_screens')return {screens:h.on?h.screens.filter(s=>(s.where==='project')===!!a.project_id):[],opens:h.on?h.opens:[]};
    if(o==='plugin_open'){if(!h.on)throw Error('This plugin is off.');const s=h.screens.find(s=>s.plugin===a.id&&s.key===a.screen);return {url:h.url||URL_,title:s.title,name:s.name,version:'1.2.0',plugin:a.id,screen:a.screen,project:a.project_id?{id:a.project_id,name:'Thesis'}:null}}
    if(o==='plugin_call'){
      if(!h.on)return {refused:{code:'off',error:'This plugin is off.'}};
      if(a.method==='hello')return {ok:{hub:'1.310.0',project:{revision:7},viewer:{id:'owner',name:'Me',owner:true},may:{files_read:true},limits:{}}};
      if(a.method==='files.read'){const b=h.big.subarray(a.args.offset,a.args.offset+a.args.length);return {ok:{path:a.args.path,hash:h.hash||'h1',size:h.big.length,revision:7,offset:a.args.offset,data:b64(b),more:a.args.offset+b.length<h.big.length}}}
      if(h.answer)return h.answer(a);return {ok:{did:a.method}};
    }
    return {};
  };
  return h;
}
function make(h,o={}){
  const p=page({api:(...a)=>h.api(...a),...o}),{env}=p,on={},frames=[];p.h=h;p.frames_=frames;p.opened_=[];p.saved=[];p.pressed=true;
  env.addEventListener=(t,f)=>{(on[t]=on[t]||[]).push(f)};env.removeEventListener=(t,f)=>{on[t]=(on[t]||[]).filter(x=>x!==f)};env.dispatchEvent=e=>{for(const f of [...(on[e.type]||[])])f(e)};
  Object.assign(env,{MessageChannel,Event,Blob,URLSearchParams,atob,matchMedia:()=>({matches:false,addEventListener(){},removeEventListener(){}}),MutationObserver:class{constructor(f){p.looked=f}observe(){}disconnect(){}},
    getComputedStyle:()=>({getPropertyValue:k=>k==='--bg'?p.bg||'#101418':k==='--accent'?'#a7e8c3':''}),window:env,open:(...a)=>{p.opened_.push(a)},clearInterval:clearInterval,setInterval:(f,ms)=>{p.tick=f;return 0}});
  env.navigator.userActivation={get isActive(){return p.pressed}};
  const make=p.doc.createElement;
  p.doc.createElement=t=>{
    const n=make(t);if(t==='input')Object.defineProperty(n,'type',{get(){return n.attrs.type||'text'},set(v){n.attrs.type=v}});   // as a page has it, so that input[type=checkbox] finds it
    if(t!=='iframe')return n;
    const world={console,URL,Blob,atob,setTimeout,Worker:class{constructor(u,x){world.worker=[u,x]}},document:{currentScript:{src:'https://hub.test/ai/oauth/plugin/tok/_hub/aihub.js'},documentElement:{dataset:{},style:{props:{},setProperty(k,v){this.props[k]=v}}}}},heard={};
    world.window=world;world.addEventListener=(t,f)=>{(heard[t]=heard[t]||[]).push(f)};world.removeEventListener=(t,f)=>{heard[t]=heard[t].filter(x=>x!==f)};
    const inner={postMessage(data,to,ports){n.got=[data,to];setTimeout(()=>{for(const f of [...(heard.message||[])])f({source:world.parent,data,ports:ports||[]})},0)}};
    world.parent={postMessage:data=>say(data)};n.contentWindow=inner;n.world=world;n.heard=heard;
    const say=n.say=(data,x={})=>env.dispatchEvent({type:'message',source:inner,origin:'null',data,...x});
    n.sdk=()=>{heard.message=[];vm.createContext(world);vm.runInContext(read('plugin-sdk.js'),world,{filename:'plugin-sdk.js'});return world.aihub};
    n.raw=()=>new Promise(y=>{inner.postMessage=(data,to,ports)=>y({data,port:ports[0]});say({aihubPlugin:1,hello:1})});   // a plugin that speaks the line itself
    frames.push(n);return n;
  };
  for(const f of o.files||['js/plugin-host.js'])vm.runInContext(read(f),env,{filename:f});
  p.box=p.el('div');p.doc.body.append(p.box);
  p.mount=(x={})=>{env.x_={plugin:'lib',screen:'main',project:'P',...x};env.box_=p.box;return p.run('pluginMount(box_,x_)')};
  p.words=()=>p.box.querySelector('.ph-state')?.hidden?'':p.box.querySelector('.ph-state')?.textContent;
  p.last=()=>frames.at(-1);p.did=m=>h.calls.filter(c=>c[1].method===m).map(c=>c[1].args);
  return p;
}
module.exports={make,hub,wait,read,b64,STATIC};
