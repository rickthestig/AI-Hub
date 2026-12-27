/* The hub's side of a plugin's screen (hub 1.310.0, docs/plugins.md; the screen's side is static/plugin-sdk.js):
     const h=pluginMount(box,{plugin,screen,project,params,mine,base,onTitle,onParams,onScreens,onSaved,openFile,openTask})   -> {close,show,hide,send,dirty}
   It draws the screen in a frame with no rights of its own and answers it over one message port. Whoever wrote the plugin is not trusted:
   - Which plugin, which project and who looks are what this page asked the hub for. Nothing in a message changes them, and the hub checks every call again.
   - A message counts only from this frame's own window with the origin "null", and after that only on the port made for it. A frame that starts again gets a new
     port and the old one is dead. Calls have a set form, a size and a number at a time; a screen that floods is closed.
   - What the plugin sends is only ever shown as text, without the characters that hide or turn text, and never used as an address of the hub.
   - The hub asks its questions itself: one at a time, never over another pop-up, only while the screen shows, with "From the plugin NAME" on top and a moment before
     yes works, so that nothing typed or clicked in the frame can answer one.
   Calls named previews.* go to a global pluginPreviews(host,method,args), when one is loaded. host: {root,stage,plugin,project,mine,name,call,send,ask,line,alive,onEnd}.
   Used by the portal (plugin-tabs.js) and by static/plugin.html; it needs api(), el(), notice() and ask.js. Every top-level name starts with pluginHost, or is pluginMount. */
const PLUGIN_HOST_LOOK=('bg surface surface-2 surface-3 sunken line line-2 line-3 text text-2 muted faint accent accent-strong on-accent accent-ink accent-soft accent-line success warn danger danger-strong info neutral '
  +'s1 s2 s3 s4 s5 s6 s8 s10 s12 r-xs r-sm r-md r-lg r-pill sh-1 sh-2 sh-3 font mono fs-xs fs-sm fs-base fs-md fs-lg fs-xl fs-2xl ease-out d1 d2 d3 skel-a skel-b').split(' ');
const PLUGIN_HOST_MIB=1024*1024,PLUGIN_HOST_LIMITS={calls:8,waiting:500,held:64*PLUGIN_HOST_MIB,flood:20000,starts:20,file:200*PLUGIN_HOST_MIB,save:40*PLUGIN_HOST_MIB,ask_files:10,ask_file:10*PLUGIN_HOST_MIB,ask_all:25*PLUGIN_HOST_MIB,title:200,detail:20000,params:1500};
const PLUGIN_HOST_PIECE=2*PLUGIN_HOST_MIB,PLUGIN_HOST_LOOK_MS=30000,PLUGIN_HOST_ARM=800;
const PLUGIN_HOST_HUB=new Set(['files.list','files.text','files.read','data.list','data.get','data.put','data.put_many','data.remove','data.search','data.usage','board.list','board.get','board.picture']);
/* Characters nobody sees, or that turn the text around them: control and direction marks, zero-width and tag characters, half characters. */
const PLUGIN_HOST_UNSEEN=new RegExp('['+[[0,8],[11,12],[14,31],[127,159],[173,173],[847,847],[1564,1564],[4447,4448],[6068,6069],[6155,6159],[8203,8203],[8206,8207],[8232,8238],[8288,8303],[10240,10240],[12644,12644],[65024,65038],[65279,65279],[65440,65440],[65529,65531],[55296,57343],[0xE0000,0xE0FFF]]
  .map(r=>r.map(c=>String.fromCodePoint(c)).join('-')).join('')+']|['+String.fromCharCode(8204,8205)+']{2,}','gu');
function pluginHostText(s,most){return typeof s==='string'?s.slice(0,most*2).replace(/\r\n?/g,'\n').replace(PLUGIN_HOST_UNSEEN,'').replace(/\n(?:[^\S\n]*\n){3,}/g,'\n\n\n').slice(0,most):''}
function pluginHostLine(s,most=200){const t=pluginHostText(typeof s==='string'?s.replace(/\s+/g,' '):'',most*2).trim();return t.length>most?t.slice(0,most-1)+'…':t}
function pluginHostFault(code,message){return Object.assign(Error(message),{code})}
function pluginHostObject(v){return Object.prototype.toString.call(v)==='[object Object]'}
function pluginHostGet(o,k){return pluginHostObject(o)&&Object.prototype.hasOwnProperty.call(o,k)?o[k]:undefined}
/* How large a message is. Only plain values, lists, objects and bytes may come; anything else, or far too many parts, is refused before anything reads it. */
function pluginHostWeigh(v){
  let parts=0,size=0;
  const go=(x,deep)=>{
    if(++parts>200000||deep>40)throw pluginHostFault('too_large','That is too much at once.');
    if(x===null||x===undefined||typeof x==='boolean'||typeof x==='number'){size+=8;return}
    if(typeof x==='string'){size+=x.length*2;return}
    if(pluginHostBytes(x)){size+=x.byteLength;return}
    if(Array.isArray(x)){for(let i=0;i<x.length;i++)go(x[i],deep+1);return}
    if(!pluginHostObject(x))throw pluginHostFault('bad','Only plain values can be sent to the hub.');
    for(const k of Object.keys(x)){size+=k.length*2;go(x[k],deep+1)}
  };
  go(v,0);return size;
}
/* The bytes of an ArrayBuffer or a view of one, else null. */
function pluginHostBytes(v){return Object.prototype.toString.call(v)==='[object ArrayBuffer]'?new Uint8Array(v):ArrayBuffer.isView(v)?new Uint8Array(v.buffer,v.byteOffset,v.byteLength):null}
function pluginHost64(b){let s='';for(let i=0;i<b.length;i+=0x8000)s+=String.fromCharCode(...b.subarray(i,i+0x8000));return btoa(s)}
function pluginHostFrom64(t){const s=atob(t),b=new Uint8Array(s.length);for(let i=0;i<s.length;i++)b[i]=s.charCodeAt(i);return b}
function pluginHostSize(n){return n<1024?n+' bytes':n<PLUGIN_HOST_MIB?Math.round(n/102.4)/10+' KiB':Math.round(n/PLUGIN_HOST_MIB*10)/10+' MiB'}
/* The kind of picture the bytes themselves say they are, whatever the name says. */
function pluginHostPicture(b){
  const at=(i,...x)=>x.every((c,j)=>b[i+j]===c);
  return at(0,137,80,78,71)?'image/png':at(0,255,216,255)?'image/jpeg':at(0,71,73,70,56)?'image/gif':at(0,82,73,70,70)&&at(8,87,69,66,80)?'image/webp':'';
}
function pluginHostName(s,most=120){return pluginHostLine(s,most*2).split(/[\\/]/).pop().replace(/[<>:"|?*]/g,'_').replace(/^[.\s]+/,'').slice(-most)}
/* The colours, letters and spaces of this page, and whether it is dark. */
function pluginHostLook(){
  const root=document.documentElement,at=getComputedStyle(root),look={};
  for(const k of PLUGIN_HOST_LOOK){const v=at.getPropertyValue('--'+k).trim();if(v)look['--'+k]=v}
  const t=root.dataset.scheme||root.dataset.theme;return {theme:t==='light'||t==='dark'?t:matchMedia('(prefers-color-scheme: light)').matches?'light':'dark',look};
}
/* The link part that holds a screen's parameters: strings, read back with nothing but strings in it. */
function pluginParamsText(p){const s=new URLSearchParams(p||{}).toString();return s?'~'+s:''}
function pluginParamsRead(part){const out={};if(typeof part==='string'&&part[0]==='~'&&part.length<8000)for(const [k,v] of new URLSearchParams(part.slice(1)))if(/^[\w.-]{1,40}$/.test(k)&&k!=='__proto__')out[k]=v;return out}
function pluginParamsClean(p){
  const keys=pluginHostObject(p)?Object.keys(p):null,out={};let size=0;
  if(!keys||keys.length>20)throw pluginHostFault('bad','Parameters are up to 20 names with a text each.');
  for(const k of keys){const v=p[k];if(!/^[\w.-]{1,40}$/.test(k)||k==='__proto__'||typeof v!=='string')throw pluginHostFault('bad','A parameter is a short name and a text.');size+=k.length+v.length;out[k]=v}
  if(size>PLUGIN_HOST_LIMITS.params)throw pluginHostFault('too_large','Parameters are at most '+PLUGIN_HOST_LIMITS.params+' characters together.');
  return out;
}
/* A press inside the frame counts for this page too, for a few seconds: the browser says so. */
function pluginHostPressed(){return !!(navigator.userActivation&&navigator.userActivation.isActive)}
function pluginHostDownload(name,data){
  const url=URL.createObjectURL(new Blob([data],{type:'application/octet-stream'})),a=el('a');
  a.href=url;a.download=name;document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),60000);
}
/* Why a screen's page arrived and never said hello (hub 1.336.1): '' for a page that does not use aihub.js and so never will. The hub sends one policy and leaves the scripts
   as they are; whatever else is there, something between the hub and this browser put in. */
async function pluginHostWhy(url){
  let r,text;
  try{r=await fetch(url,{cache:'no-store',redirect:'manual',signal:AbortSignal.timeout(10000)});text=r.ok?await r.text():''}
  catch(e){return 'Its page could not be read again, so the hub cannot say why. Check your connection, then try again.'}
  const front='the web server or the service in front of the hub (such as Cloudflare)';
  if(!r.ok)return `Instead of the page, ${r.status?'the answer '+r.status:'a way to another page'} came back. If trying again does not help, ${front} may be holding it back. Addresses that start with /oauth/plugin/ have to pass as they are.`;
  const rules=(r.headers.get('content-security-policy')||'').split(',').filter(x=>x.trim());
  if(rules.length!==1||!/^\s*sandbox allow-scripts/.test(rules[0]))return `Its page came with ${rules.length>1?'more rules than':'other rules than'} the hub gave it (Content-Security-Policy), and they stop it. They come from ${front}. They have to be left off for addresses that start with /oauth/plugin/.`;
  const tag=(text.match(/<script\b[^>]*_hub\/aihub\.js[^>]*>/i)||[''])[0];
  if(!tag)return /_hub\/aihub\.js/.test(text)?'Its page was changed on the way. '+front[0].toUpperCase()+front.slice(1)+' did that.':'';
  if(/\stype\s*=\s*["']?(?!(text|application)\/javascript\b|module\b)[^\s"'>]/i.test(tag)||/rocket-loader/i.test(text))return `Its scripts were changed on the way by ${front}. On Cloudflare that is Rocket Loader: turn it off for the hub's address, then try again.`;
  return 'Its page arrived, but its code did not run. A content blocker or an extension in this browser may be stopping it, or the browser is too old. Try again, or try another browser.';
}
function pluginMount(box,{plugin,screen,project='',params={},mine=false,base='',onTitle,onParams,onScreens,onSaved,openFile,openTask}={}){
  const L=PLUGIN_HOST_LIMITS,pre=mine?'me_':'',where=project?{project_id:project}:{};
  const root=el('div',undefined,'ph'),state=el('div',undefined,'ph-state'),stage=el('div',undefined,'ph-stage');
  let closed=false,shown=true,frame=null,port=null,got=null,turn=0,session=0,starts=[],came=[0,0],waiting=[],running=0,held=0,asking=false,noes=[],toasts=[],dirty=false,hi=false,looked=0,ends=[],sent='',slow=0;
  state.setAttribute('role','status');root.append(stage,state);box.replaceChildren(root);
  const name=()=>got&&got.name||'this plugin',visible=()=>!closed&&shown&&!document.hidden;
  /* ---- what shows while there is no screen ---- */
  function say(head,words,again){
    state.hidden=!head;state.replaceChildren();if(!head)return;
    const n=el('div',undefined,'ph-word');
    if(again){n.append(el('h3',head),el('p',words));const b=el('button','Try again');b.type='button';b.onclick=()=>open();n.append(b)}
    else n.append(el('span',undefined,'skel w40'),el('span',undefined,'skel w70'),el('span',undefined,'skel w60'),el('p',head,'muted'));
    state.append(n);
  }
  function drop(wait=0){   // the frame and everything it had under way; wait: a moment for a last word to arrive
    const p=port,f=frame,end=()=>{if(p)p.close();if(f)f.remove()};
    clearTimeout(slow);session++;port=frame=null;waiting=[];held=0;dirty=hi=false;if(wait)setTimeout(end,wait);else end();
    for(const f of ends.splice(0))try{f()}catch(e){}
  }
  function stop(why){
    if(closed)return;
    send('off');turn++;
    const words={off:['This plugin is turned off','It was turned off, or it does not work in this project any more. An owner turns it on in Settings, Plugins.'],
      flood:['This screen was closed','It sent the hub far too many requests in a short time. If it happens again, tell whoever wrote the plugin.'],
      loop:['This screen was closed','It kept starting over. If it happens again, tell whoever wrote the plugin.']}[why];
    drop(200);say(words[0],words[1],true);
  }
  /* ---- the hub's answers ---- */
  async function screens(){
    looked=Date.now();const r=await api(pre+'plugin_screens',where),row=(r.screens||[]).find(s=>s.plugin===plugin&&s.key===screen);
    if(onScreens&&!closed)onScreens(r);return row||null;
  }
  async function look(){   // is it still on, and still for this project?
    const mine=turn;let row;
    try{row=await screens()}catch(e){return}   // the hub cannot be asked just now: what shows stays
    if(!row&&mine===turn&&frame)stop('off');
  }
  async function call(method,args={}){
    let r;
    try{r=await api(pre+'plugin_call',{id:plugin,method,args,...where})}
    catch(e){throw pluginHostFault(e.unreachable||e.signedOut||e.name==='TimeoutError'||e instanceof TypeError?'offline':'bad',e.message)}
    if(!r.refused)return r.ok;
    const code=String(r.refused.code);
    if(code==='off')stop('off');else if(code==='project'||code==='not_approved')look();
    throw pluginHostFault(code,r.refused.error);
  }
  async function open(){
    const mine=++turn;drop();say('Opening…');
    let row,why;
    const [a,b]=await Promise.all([api(pre+'plugin_open',{id:plugin,screen,...where}).catch(e=>{why=e;return null}),screens().catch(()=>undefined)]);
    if(closed||mine!==turn)return;
    row=b;if(row||a)got={...a,name:pluginHostLine(a&&a.name||row&&row.name,80)||plugin,title:pluginHostLine(a&&a.title||row&&row.title,80)||screen};
    if(row===null)return stop('off');
    if(row&&row.ready===false)return say(name()+' still needs some files',(pluginHostLine(row.why,300)||'Parts of it have not been downloaded yet.')+' An owner gets them in Settings, Plugins.',true);
    if(!a)return say('This screen did not open',why.message||'The hub did not answer.',true);
    if(!/^oauth\/plugin\/[\w-]{16,}\/[\w./-]+$/.test(a.url)||a.url.includes('..'))return say('This screen did not open','The hub named an address that is not a plugin\'s.',true);
    if(onTitle)onTitle(got.title,got);
    frame=document.createElement('iframe');
    frame.setAttribute('sandbox','allow-scripts allow-forms');frame.setAttribute('allow','');frame.setAttribute('referrerpolicy','no-referrer');
    frame.title=got.title+', a screen of the plugin '+name();frame.className='ph-frame';
    const f=frame,quiet=()=>f===frame&&!hi&&!closed;
    f.addEventListener('load',()=>{if(quiet())setTimeout(async()=>{
      if(!quiet())return;
      const why=await pluginHostWhy(base+a.url);if(!quiet())return;
      clearTimeout(slow);if(why)say('This screen did not start',why,true);else say('');   // a page without aihub.js shows as it is
    },1500)});
    f.src=base+a.url;stage.append(f);
    slow=setTimeout(()=>{if(f===frame&&!port)say('This screen is taking long','It has not started yet. It may still come, or you can try again.',true)},20000);
  }
  /* ---- the frame says hello: a line of its own ---- */
  async function hello(){
    const now=Date.now();starts=starts.filter(t=>now-t<60000);starts.push(now);if(starts.length>L.starts)return stop('loop');
    const my=++session,f=frame;if(port)port.close();port=null;waiting=[];held=0;dirty=false;hi=true;
    for(const end of ends.splice(0))try{end()}catch(e){}
    let about;
    try{about=await call('hello')}catch(e){if(my===session&&f===frame&&!closed&&f)say('This screen did not open',e.message,true);return}
    if(closed||my!==session||f!==frame)return;
    got.detail=about.limits&&about.limits.detail||L.detail;const line=new MessageChannel(),p=port=line.port1,theme=pluginHostLook();sent=JSON.stringify(theme);clearTimeout(slow);
    p.onmessage=e=>take(p,e.data);
    f.contentWindow.postMessage({aihubPlugin:1,info:{api:1,hub:about.hub,plugin:{id:plugin,name:name(),version:got.version},screen,project:got.project?{id:got.project.id,name:got.project.name,revision:about.project?about.project.revision:got.project.revision}:null,
      viewer:about.viewer,may:about.may,limits:about.limits,...theme,params:{...params}}},'*',[line.port2]);   // an origin of "null" can only be written to as *; the window is this frame's own
    if(!shown)send('hide');
    setTimeout(()=>{if(my===session&&!closed)say('')},60);   // once it has taken the colours, so that nothing flashes
  }
  function heard(e){
    if(closed||!frame||e.source!==frame.contentWindow||e.origin!=='null')return;
    if(pluginHostGet(e.data,'aihubPlugin')===1&&pluginHostGet(e.data,'hello')===1)hello();
  }
  function send(event,data){
    if(event==='params'&&data)params={...data};
    if(port)port.postMessage({event,data});
  }
  /* ---- one call ---- */
  function take(p,m){
    if(p!==port||closed)return;
    if(pluginHostPressed())window.dispatchEvent(new Event('aihub-used'));   // someone is at work in the frame, so this browser is not forgotten (static/js/idle-use.js)
    const now=Date.now();if(now-came[0]>10000)came=[now,0];if(++came[1]>L.flood)return stop('flood');
    const n=pluginHostGet(m,'n'),method=pluginHostGet(m,'call');if(!Number.isSafeInteger(n))return;
    let args=pluginHostGet(m,'args'),size;
    try{
      if(typeof method!=='string'||!/^[a-z_.]{1,40}$/.test(method))throw pluginHostFault('bad','That is not a call the hub knows.');
      if(args===undefined)args={};if(!pluginHostObject(args))throw pluginHostFault('bad','What a call takes is an object.');
      size=pluginHostWeigh(args);
      if(waiting.length>=L.waiting||held+size>L.held)throw pluginHostFault('busy','Too much is waiting already. Wait for some answers first.');
    }catch(e){return answer(p,n,undefined,e)}
    held+=size;waiting.push({p,n,method,args,size});next();
  }
  function answer(p,n,ok,e,move){if(p===port&&!closed)p.postMessage(e?{n,error:{code:typeof e.code==='string'?e.code:'bad',message:String(e.message||'That did not work.')}}:{n,ok},move||[])}
  function next(){
    while(running<L.calls&&waiting.length){
      const c=waiting.shift(),end=()=>{running--;if(c.p===port)held-=c.size;next()};running++;
      act(c).then(ok=>answer(c.p,c.n,ok,null,Object.prototype.toString.call(ok)==='[object ArrayBuffer]'?[ok]:[]),e=>answer(c.p,c.n,undefined,e)).then(end,end);
    }
  }
  async function act(c){
    const {method,args}=c;
    if(own.has(method))return own.get(method)(args,c);
    if(PLUGIN_HOST_HUB.has(method))return call(method,args);
    if(/^previews\.[a-z_]+$/.test(method)&&typeof pluginPreviews==='function')return pluginPreviews(host,method,args);
    throw pluginHostFault('bad',`This hub has no ${method}.`);
  }
  /* ---- questions, in the hub's own pop-ups ---- */
  async function ask(show){
    const now=Date.now();noes=noes.filter(t=>now-t<60000);
    if(asking||!visible()||document.querySelector('dialog[open]:not(.bs-held)'))throw pluginHostFault('busy','The person cannot be asked just now.');
    if(noes.length>=3)throw pluginHostFault('busy','The person said no three times. Wait a minute before you ask again.');
    asking=true;
    try{const a=await show({from:'From the plugin '+name(),arm:PLUGIN_HOST_ARM});if(a===false||a===null)noes.push(Date.now());if(closed)throw pluginHostFault('closed','This screen was closed.');return a}
    finally{asking=false}
  }
  const line=(a,k,most)=>pluginHostLine(pluginHostGet(a,k),most);
  async function boardAsk(a){
    const title=line(a,'title',L.title+1),raw=pluginHostGet(a,'detail'),most=Math.min(L.detail,got.detail),detail=pluginHostText(raw,most+1).trim(),agent=pluginHostGet(a,'agent'),size=pluginHostGet(a,'size'),list=pluginHostGet(a,'files');
    if(!title)throw pluginHostFault('bad','A request needs a title.');
    if(title.length>L.title||detail.length>most||typeof raw==='string'&&raw.length>most*2)throw pluginHostFault('too_large',`A title is at most ${L.title} characters and the detail ${most}.`);
    for(const v of [agent,size])if(v!==undefined&&v!==''&&(typeof v!=='string'||!/^[a-z0-9-]{1,32}$/.test(v)))throw pluginHostFault('bad','That is not an agent or a size.');
    if(list!==undefined&&(!Array.isArray(list)||list.length>L.ask_files))throw pluginHostFault('too_large',`At most ${L.ask_files} files go with a request.`);
    let all=0;
    const files=(list||[]).map(f=>{
      const b=pluginHostBytes(pluginHostGet(f,'bytes')),n=pluginHostName(pluginHostGet(f,'name'));if(!b||!n)throw pluginHostFault('bad','A file is a name and its bytes.');
      all+=b.length;if(b.length>L.ask_file||all>L.ask_all)throw pluginHostFault('too_large',`A file is at most ${pluginHostSize(L.ask_file)}, all of them ${pluginHostSize(L.ask_all)}.`);
      return {name:n,b:b.slice()};
    });
    /* The whole of it, as it will be sent: what the person reads here is what goes out. */
    const show=el('div',undefined,'ph-ask'),facts=[got.project?'Project: '+pluginHostLine(got.project.name,120):'In no project',agent?'Agent: '+agent:'',size?'Size: '+size:''].filter(Boolean);
    show.append(el('h3',title),el('p',facts.join(' · '),'muted'));
    if(detail.length>1200||detail.split('\n').length>18)show.append(el('p','This request is long. Read it to the end before you send it.','note small-note'));
    show.append(detail?el('div',detail,'ph-ask-detail'):el('p','No further detail.','muted'));
    const who=(got.agents||[]).find(a=>a.key===agent);   // what else goes with it is shown as well: the agent's own instructions and the text of a file
    if(who){const d=el('details');d.append(el('summary',`It goes with the plugin's instructions for ${who.name}`),el('div',who.instructions,'ph-ask-detail'));show.append(d)}
    if(files.length){
      const ul=el('ul',undefined,'ph-ask-files');
      for(const f of files){
        const li=el('li'),kind=pluginHostPicture(f.b);
        if(kind&&f.b.length<=5*PLUGIN_HOST_MIB){const i=el('img');i.alt='';i.decoding='async';i.src=`data:${kind};base64,${pluginHost64(f.b)}`;li.append(i)}
        li.append(el('span',f.name),el('small',pluginHostSize(f.b.length),'muted'));
        let words='';if(!kind)try{words=new TextDecoder('utf-8',{fatal:true}).decode(f.b)}catch(e){}
        if(words){const d=el('details');d.append(el('summary','Read it'),el('div',pluginHostText(words,200000),'ph-ask-detail'));li.append(d)}
        ul.append(li);
      }
      show.append(ul);
    }
    if(!await ask(q=>askYesNo({...q,title:'Send this to the board?',text:'An agent will work on it as if you had asked.',node:show,yes:'Send',no:'Not now'})))return null;
    const r=await call('board.ask',{title,detail,...(agent?{agent}:{}),...(size?{size}:{}),files:files.map(f=>({name:f.name,data:pluginHost64(f.b)}))});
    notice('Sent to the board.');return r;
  }
  async function fileBytes({path},c){
    let out=null,at=0,first=null;
    for(;;){
      if(c.p!==port)throw pluginHostFault('closed','This screen was closed.');
      const r=await call('files.read',{path,offset:at,length:PLUGIN_HOST_PIECE,...(first?{revision:first.revision}:{})});
      if(!first){first=r;if(!(r.size<=L.file))throw pluginHostFault('too_large',`A file is read up to ${pluginHostSize(L.file)}.`);out=new Uint8Array(r.size)}
      else if(r.hash!==first.hash)throw pluginHostFault('changed','The file changed while it was read. Read it again.');
      const b=pluginHostFrom64(r.data);if(at+b.length>out.length||r.more&&!b.length)throw pluginHostFault('bad','The file did not come whole. Read it again.');
      out.set(b,at);at+=b.length;if(c.p===port)c.p.postMessage({n:c.n,progress:{done:at,size:out.length}});
      if(!r.more)break;
    }
    if(at!==out.length)throw pluginHostFault('bad','The file did not come whole. Read it again.');
    return out.buffer;
  }
  async function filesSave(a){
    const list=pluginHostGet(a,'files');let all=0;
    if(!Array.isArray(list)||!list.length||list.length>50)throw pluginHostFault('bad','Save 1 to 50 files at once.');
    const files=list.map(f=>{
      const path=pluginHostGet(f,'path'),text=pluginHostGet(f,'text'),b=pluginHostBytes(pluginHostGet(f,'bytes'));
      if(typeof path!=='string'||!path)throw pluginHostFault('bad','A file needs a path.');
      const was=pluginHostGet(f,'hash');
      if(pluginHostGet(f,'remove')===true)return {path,remove:true,...(typeof was==='string'?{hash:was}:{})};
      if(typeof text!=='string'&&!b)throw pluginHostFault('bad','A file needs a text or its bytes.');
      all+=b?b.length:text.length;if(all>L.save)throw pluginHostFault('too_large',`At most ${pluginHostSize(L.save)} are saved at once.`);
      return {path,...(typeof was==='string'?{hash:was}:{}),...(b?{data:pluginHost64(b)}:{text})};
    });
    const r=await call('files.save',{files,summary:line(a,'summary',300)});if(onSaved&&!closed)onSaved(r);return r;
  }
  async function download(a){
    const file=pluginHostName(pluginHostGet(a,'name'))||'download.txt',data=pluginHostGet(a,'data'),b=pluginHostBytes(data);
    if(typeof data!=='string'&&!b)throw pluginHostFault('bad','A download is a text or bytes.');
    // Straight away only after a press in the screen, and only for a kind of file that is just read; else the person is asked first.
    if(!(visible()&&pluginHostPressed()&&/\.(csv|tsv|txt|md|json|bib|ris|pdf|png|jpe?g|webp|gif)$/i.test(file))
      &&!await ask(q=>askYesNo({...q,title:'Save this file on your computer?',text:`${file} (${pluginHostSize(b?b.length:data.length)}). The plugin made it, and the hub has not looked at it.`,yes:'Save it',no:'Not now'})))return false;
    pluginHostDownload(file,b||data);return true;
  }
  async function copy(a){
    const text=pluginHostGet(a,'text');if(typeof text!=='string'||text.length>PLUGIN_HOST_MIB)throw pluginHostFault('bad','Copy a text of up to a million characters.');
    if(!visible()||!pluginHostPressed())throw pluginHostFault('refused','Copying works right after the person pressed something.');
    try{await navigator.clipboard.writeText(text)}catch(e){throw pluginHostFault('refused','The browser did not allow copying.')}
    notice(name()+' copied something for you to paste.');return true;
  }
  async function openLink(a){
    let u;try{u=new URL(pluginHostGet(a,'url'))}catch(e){throw pluginHostFault('bad','That is not a web address.')}
    if(u.host===location.host)throw pluginHostFault('refused','That is the hub itself. Use hub.ui.openFile or hub.ui.openTask.');
    if(!/^https?:$/.test(u.protocol)||u.username||u.password||u.href.length>2000)throw pluginHostFault('bad','Only a plain web address of up to 2000 characters can be opened.');
    const show=el('div');show.append(el('p',u.host,'ph-link-host'),el('p',u.href,'ph-link'),el('p','It leaves the hub. The address itself can carry what this screen has read here.','muted small-note'));
    if(!await ask(q=>askYesNo({...q,title:'Open this page?',node:show,yes:'Open it',no:'Not now'})))return false;
    window.open(u.href,'_blank','noopener,noreferrer');return true;
  }
  const go=async(f,v,ok)=>{if(!f)throw pluginHostFault('refused','That cannot be opened from here.');if(!ok)throw pluginHostFault('bad','That names nothing the hub can open.');if(!visible()||!pluginHostPressed()||document.querySelector('dialog[open]:not(.bs-held)'))throw pluginHostFault('busy','Something else is open.');await f(v);return true};
  const own=new Map(Object.entries({
    'board.ask':boardAsk,'files.bytes':fileBytes,'files.save':filesSave,'ui.download':download,'ui.copy':copy,'ui.open_link':openLink,
    'ui.notice':async a=>{
      const now=Date.now(),text=line(a,'text',300);toasts=toasts.filter(t=>now-t<10000);if(!text)throw pluginHostFault('bad','A message needs a text.');
      if(toasts.length>=5||!visible())throw pluginHostFault('busy','Too many messages.');toasts.push(now);notice(`${name()}: ${text}`);return true;
    },
    'ui.confirm':a=>ask(q=>askYesNo({...q,title:line(a,'title',200)||'Go on?',text:pluginHostText(pluginHostGet(a,'text'),4000),yes:line(a,'yes',40)||'Yes',danger:pluginHostGet(a,'danger')===true})),
    'ui.ask':a=>ask(q=>askText({from:q.from,title:line(a,'title',200)||'Your answer',label:line(a,'label',200),value:pluginHostText(pluginHostGet(a,'value'),4000),maxlength:4000,hint:'What you type goes to the plugin. Never type a password or a key here.'})),
    'ui.open_file':a=>{const p=pluginHostGet(a,'path');return go(openFile,p,typeof p==='string'&&p.length<=1000&&p)},
    'ui.open_task':a=>{const t=pluginHostGet(a,'id');return go(openTask,t,typeof t==='string'&&/^[\w-]{1,64}$/.test(t))},
    'ui.title':async a=>{if(onTitle)onTitle(line(a,'text',80)||got.title,got);return true},
    'ui.dirty':async a=>{dirty=pluginHostGet(a,'on')===true;return true},
    'params.set':async a=>{params=pluginParamsClean(pluginHostGet(a,'params'));if(onParams)onParams({...params});return true},
  }));
  /* What another part of the host works with (previews): the hub is asked with call(), the screen told with send(), and onEnd() runs when the frame goes or starts again. */
  const host={root,stage,plugin,project,mine,name,call,send,ask,line:pluginHostLine,alive:()=>!closed&&!!port,onEnd:f=>ends.push(f)};
  /* ---- the page around it ---- */
  const theme=()=>{if(!port)return;const t=pluginHostLook(),s=JSON.stringify(t);if(s!==sent){sent=s;send('theme',t)}};
  const watch=new MutationObserver(()=>setTimeout(theme,50)),system=matchMedia('(prefers-color-scheme: light)'),timer=setInterval(()=>{if(frame&&visible())look()},PLUGIN_HOST_LOOK_MS);
  watch.observe(document.documentElement,{attributes:true,attributeFilter:['data-theme','data-scheme','data-palette','data-glass','class','style']});system.addEventListener('change',theme);
  const leaving=e=>{if(dirty&&!closed)e.preventDefault()};
  window.addEventListener('message',heard);window.addEventListener('beforeunload',leaving);
  open();
  return {
    send,dirty:()=>dirty,name,
    show(){if(closed||shown)return;shown=true;send('show');if(frame&&Date.now()-looked>PLUGIN_HOST_LOOK_MS)look()},
    hide(){if(closed||!shown)return;shown=false;send('hide')},
    close(){
      if(closed)return;drop();closed=true;turn++;clearInterval(timer);watch.disconnect();system.removeEventListener('change',theme);
      window.removeEventListener('message',heard);window.removeEventListener('beforeunload',leaving);root.remove();
    },
  };
}
