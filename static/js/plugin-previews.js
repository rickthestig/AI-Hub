/* The app's preview beside a plugin's screen (hub 1.312.0, docs/plugin-api.md, Previews): what plugin-host.js passes on when a screen calls previews.*
     pluginPreviews(host,method,args)   -> what the screen gets; events preview {id,state,slot,picking} and pick {preview,slot,selector,tag,text,html,…}
   The app is code nobody has reviewed and the plugin is not trusted either, so each talks to this page alone:
   - The app shows in a frame of this page, as static/preview-page.js shows it: no rights, an address the hub makes for this person and this page never tells.
   - Starting and stopping is asked in the hub's own words first. Which previews there are and who may open them is the hub's to say (hubstore/plugin_previews.py).
   - Nothing about the app reaches the plugin but what the person clicks while the bar says that picking is on. What comes is checked for its form, cut and
     cleaned here, and only from that frame's own window; the app may still have made it up, so a plugin has to treat it as the app's words.
   Uses the helpers of plugin-host.js. Every top-level name starts with pluginPreviews. */
const pluginPreviewsStages=new WeakMap(),PLUGIN_PREVIEWS_LOOK=7000,PLUGIN_PREVIEWS_GAP=150;
const PLUGIN_PREVIEWS_WIDTHS=[[0,'Fit'],[1280,'Desktop, 1280'],[768,'Tablet, 768'],[390,'Phone, 390']],PLUGIN_PREVIEWS_SLOTS={before:'Before',after:'After'};
const PLUGIN_PREVIEWS_STYLES=['color','background-color','font-family','font-size','font-weight','line-height','text-align','width','height','margin','padding','display','position','gap','border','border-radius','opacity'];
function pluginPreviews(host,method,args){
  const get=k=>pluginHostGet(args,k),id=get('id');
  if(['previews.stop','previews.show'].includes(method)&&!(typeof id==='string'&&/^pv_[0-9a-f]{1,40}$/.test(id)))throw pluginHostFault('bad','That names no preview.');
  let s=pluginPreviewsStages.get(host);if(!s)pluginPreviewsStages.set(host,s=pluginPreviewsStage(host));
  switch(method){
    case 'previews.list':return host.call(method);
    case 'previews.start':return pluginPreviewsStart(host,s,'');
    case 'previews.start_task':{const t=get('task');if(typeof t!=='string'||!/^[\w-]{1,64}$/.test(t))throw pluginHostFault('bad','That names no task.');return pluginPreviewsStart(host,s,t)}
    case 'previews.stop':return pluginPreviewsStop(host,s,id);
    case 'previews.show':{const slot=get('slot');if(!s.may())throw pluginHostFault('refused','A preview opens right after the person pressed something.');return s.show(id,{label:pluginHostLine(get('label'),60),slot:Object.hasOwn(PLUGIN_PREVIEWS_SLOTS,slot)?slot:''})}
    case 'previews.hide':s.hide();return true;
    case 'previews.pick':return s.pick(get('on')===true);
  }
  throw pluginHostFault('bad',`This hub has no ${method}.`);
}
async function pluginPreviewsStart(host,s,task){
  const can=await host.call('previews.list');if(!can.on)throw pluginHostFault('refused',can.why);
  if(!can.computers.length||!task&&!can.can_start)throw pluginHostFault('refused',can.start_why);
  const title=task?pluginHostLine((await host.call('board.get',{id:task})).title,200):'',pick=(label,list,value)=>{const l=el('label',label),n=el('select');for(const [v,t] of list){const o=el('option',t);o.value=v;n.append(o)}n.value=value;l.append(n);return [l,n]};
  const node=el('div'),[hl,hours]=pick('Take it down after',[1,4,24,72].map(h=>[String(h),h===1?'1 hour':h+' hours']),'4'),[cl,pc]=pick('Computer',can.computers.map(c=>[c.id,pluginHostLine(c.name,80)]),can.computers[0].id);
  node.append(hl);if(can.computers.length>1)node.append(cl);else node.append(el('p','It runs on '+pluginHostLine(can.computers[0].name,80)+'.','muted small-note'));
  if(!await host.ask(q=>askYesNo({...q,title:task?'Start a preview of this work?':`Start a preview of this project as it is now, revision ${can.revision}?`,
    text:(task?`What was done for “${title}” runs`:'A copy of the project runs')+' on your computer, reachable only from there and through this hub. No secrets are copied. It is taken down by itself. A preview of the same kind that runs already is replaced.',node,yes:'Start it',no:'Not now'})))return null;
  const got=await host.call(task?'previews.start_task':'previews.start',{...(task?{task}:{revision:can.revision}),hours:Number(hours.value),computer:pc.value});s.until=Date.now()+60000;return got;   // the yes to starting it is the press that lets it open
}
async function pluginPreviewsStop(host,s,id){
  const p=(await host.call('previews.list')).previews.find(p=>p.id===id);if(!p)throw pluginHostFault('not_found','That preview is not running any more.');
  if(!await host.ask(q=>askYesNo({...q,title:'Stop this preview?',text:`${pluginHostLine(p.title,200)}. Its computer takes it down with everything that was entered in it.`,yes:'Stop it',no:'Keep it'})))return false;
  await host.call('previews.stop',{id});s.gone(id);return true;
}
/* What the app says was clicked, as the plugin gets it: known fields only, each of its kind and length. */
function pluginPreviewsClean(p){
  const cutTo=(o,k,most,f=pluginHostLine)=>{const v=pluginHostGet(o,k);return typeof v==='string'?f(v.slice(0,most*4).replace(/(?:https?:\/\/[^\s"'<>\/]+)?(?:\/[\w.-]+)*\/oauth\/preview\/[\w-]{20,}/g,''),most):''},whole=(o,k)=>{const v=pluginHostGet(o,k);return Number.isFinite(v)?Math.round(Math.max(-1e5,Math.min(1e5,v))):0};
  const tag=cutTo(p,'tag',40),box=pluginHostGet(p,'box'),view=pluginHostGet(p,'view'),styles=pluginHostGet(p,'styles'),src=pluginHostGet(p,'source'),out={selector:cutTo(p,'selector',400),tag:/^[a-z][a-z0-9-]*$/.test(tag)?tag:'element',role:cutTo(p,'role',40),label:cutTo(p,'label',200),
    text:cutTo(p,'text',500),html:cutTo(p,'html',2000,pluginHostText),path:cutTo(p,'path',500),title:cutTo(p,'title',200),box:{x:whole(box,'x'),y:whole(box,'y'),w:whole(box,'w'),h:whole(box,'h')},view:{w:whole(view,'w'),h:whole(view,'h')},styles:{},source:null};
  for(const k of PLUGIN_PREVIEWS_STYLES){const v=cutTo(styles,k,120);if(v)out.styles[k]=v}
  if(pluginHostObject(src)){const s={file:cutTo(src,'file',300),line:Math.max(0,whole(src,'line')),component:cutTo(src,'component',200)};if(s.file||s.component)out.source=s}
  return out;
}
/* The part of the page that shows one preview, or two to switch between. */
function pluginPreviewsStage(host){
  const slots=new Map();let root=null,view,bar,title,which,note,notes='',pickBar,now='',width=0,picking=false,timer=0,last=0,seen=null,left=null;
  const button=(label,f,cls='sm ghost')=>{const b=el('button',label,cls);b.type='button';b.onclick=f;return b},on=()=>slots.get(now);
  const report=(s,state)=>{s.state=state;host.send('preview',{id:s.id,state,slot:s.slot,picking:picking&&s===on()})};
  function build(){
    root=el('section',undefined,'ph-pv');root.setAttribute('aria-label','The app');bar=el('div',undefined,'ph-pv-bar');view=el('div',undefined,'ph-pv-view');note=el('p',undefined,'ph-pv-note');pickBar=el('p',undefined,'ph-pv-pick');
    title=el('strong',undefined,'ph-pv-title');which=el('div',undefined,'ph-pv-which');which.setAttribute('role','group');which.setAttribute('aria-label','Which preview');
    const size=el('select'),big=button('Larger',()=>{const y=root.classList.toggle('big');host.stage.classList.toggle('ph-pv-big',y);big.setAttribute('aria-pressed',String(y));fit()});big.setAttribute('aria-pressed','false');
    size.setAttribute('aria-label','Width of the app');for(const [w,t] of PLUGIN_PREVIEWS_WIDTHS){const o=el('option',t);o.value=String(w);size.append(o)}size.value=String(width);size.onchange=()=>{width=Number(size.value);fit()};
    note.hidden=pickBar.hidden=true;note.setAttribute('role','status');pickBar.setAttribute('role','status');
    pickBar.append(el('span','Picking is on. '+host.name()+' learns what you click in the app, and the app does not get the click. Esc ends it.'),button('Stop picking',()=>setPick(false),'sm'));
    bar.append(title,which,size,big,button('Reload',()=>{const s=on();if(s)press(async()=>{s.frame=null;notes='';await enter(s)})}),button('Close',hide));
    root.append(bar,pickBar,note,view);root.onkeydown=e=>{if(e.key==='Escape'&&picking){e.preventDefault();setPick(false)}};host.stage.append(root);host.stage.classList.add('ph-with-pv');
    if(typeof ResizeObserver==='function'){seen=new ResizeObserver(fit);seen.observe(view)}
    window.addEventListener('message',heard);timer=setInterval(()=>{if(!document.hidden)for(const s of slots.values())look(s).catch(()=>{})},PLUGIN_PREVIEWS_LOOK);host.onEnd(hide);
  }
  async function press(f){try{await f()}catch(e){say(e.message)}}
  function say(text,label,f){const key=text+(label||'');if(key===notes||!root)return;notes=key;note.replaceChildren();note.hidden=!text;if(text){note.append(el('span',text));if(label){const b=button(label,()=>press(f),'sm');b.disabled=true;setTimeout(()=>{b.disabled=false},PLUGIN_HOST_ARM);note.append(b)}}}   // the app picks the moment this comes, so a click meant for the app must not land on it
  /* A width wider than the place is shown smaller, as a whole. */
  function fit(){
    const w=view.clientWidth,h=view.clientHeight;if(!w||!h)return;const want=width||w,scale=Math.min(1,w/want);
    for(const s of slots.values())if(s.frame){const f=s.frame.style;f.width=want+'px';f.height=h/scale+'px';f.transform=scale<1?`scale(${scale})`:'';f.marginLeft=want<w?(w-want)/2+'px':''}
  }
  function draw(){
    const s=on();if(!s)return;title.textContent=s.title?(s.label?`${s.title} (${s.label})`:s.title):s.label||'Preview';title.title=s.title||'';
    which.hidden=slots.size<2;which.replaceChildren(...[...slots.values()].map(x=>{const b=button(PLUGIN_PREVIEWS_SLOTS[x.slot]||'Preview',()=>turn(x.slot),'sm');b.setAttribute('aria-pressed',String(x===s));return b}));
    for(const x of slots.values())x.node.hidden=x!==s;pickBar.hidden=!picking;view.classList.toggle('picking',picking);fit();
  }
  function turn(slot){const was=on();if(was&&slot!==now)arm(was,false);now=slot;notes='';note.hidden=true;draw();if(picking)arm(on(),true)}
  function word(s,text,f){s.word=text;s.node.replaceChildren(el('p',text,'ph-pv-word'),...(f?[button('Open it again',f)]:[]));s.frame=null;if(s===on())picking=false}
  const arm=(s,v)=>{if(s&&s.frame)s.frame.contentWindow.postMessage({aihubPick:v},'*')};   // an origin of "null" can only be written to as *; the window is this frame's own
  function setPick(v){picking=v;const s=on();arm(s,v);if(root)draw();if(s){if(v&&s.frame)s.frame.focus();report(s,s.state)}}
  async function enter(s,opening=s.at&&s.at.id){
    report(s,'loading');const got=await host.call('previews.enter',{id:s.id});if(slots.get(s.slot)!==s)return;
    if(!/^(\/[\w.-]+)*\/oauth\/preview\/[\w-]{20,}\/$/.test(got.url))throw pluginHostFault('bad','The hub named an address that is not a preview\'s.');
    const f=document.createElement('iframe');f.setAttribute('sandbox','allow-scripts allow-forms allow-modals');f.setAttribute('referrerpolicy','no-referrer');f.title='The app: '+(s.title||'a preview');
    s.at={...got,id:opening,outside:s.outside};s.word='';s.told=new Set();s.frame=f;f.src=got.url;s.node.replaceChildren(f);fit();
  }
  /* What the hub says of it now, and the frame that goes with it. */
  async function look(s,open){
    if(s.busy){if(!open)return;await s.busy.catch(()=>{})}
    try{await (s.busy=looked(s,open))}finally{s.busy=null}
  }
  async function looked(s,open){
    await left;let v=await host.call('previews.look',{id:s.id});if(slots.get(s.slot)!==s)return;
    s.title=pluginHostLine(v.title,200);
    if(!v.opening&&v.ready&&(open||s.waits)){v=await host.call('previews.open',{id:s.id,...(open&&open.outside!==undefined?{outside:open.outside}:{})});s.ours=s.ours||v.fresh;if(slots.get(s.slot)!==s){if(v.fresh)leave(s);return}}
    else if(v.opening&&open&&open.outside!==undefined)v=await host.call('previews.open',{id:s.id,outside:open.outside});
    s.outside=!!(v.opening&&v.opening.outside);
    if(!v.opening){
      const over=!['starting','running'].includes(v.state),text=v.words?pluginHostLine(v.words,600)+'.':'It is closed'+(v.ended?': '+pluginHostLine(v.ended,200):'')+'.';
      s.waits=!over&&!v.ready&&(s.waits||!!open);if(text!==s.word){word(s,text,!over&&v.ready?()=>press(()=>look(s,{})):null);report(s,over||v.ready?'closed':'loading')}
    }else{
      s.waits=false;const a=s.at;
      if(!s.frame||!a||a.id!==v.opening.id||a.boot!==v.boot||a.outside!==s.outside||a.address&&(!v.address||a.address<v.address))await enter(s,v.opening.id);
      else if(s===on()){if(!v.ready&&v.words)say(pluginHostLine(v.words,600)+'. What you see may be old.');else if(/may be old\.$/.test(notes))say('')}
    }
    if(root)draw();
  }
  async function show(id,{label,slot}){
    const same=[...slots.values()].find(x=>x.id===id&&x.slot===slot);if(!root)build();
    if(!slot)for(const x of [...slots.values()])if(x!==same)drop(x);
    if(slot&&slots.has(''))drop(slots.get(''));
    if(same){same.label=label;turn(slot);await look(same,{});return true}
    if(slots.has(slot))drop(slots.get(slot));
    const s={id,slot,label,node:el('div',undefined,'ph-pv-one'),state:'loading',word:'',frame:null,at:null,ours:false,waits:true,title:'',since:0,came:0};slots.set(slot,s);view.append(s.node);word(s,'Opening…');turn(slot);
    try{await look(s,{})}catch(e){if(slots.get(slot)===s){drop(s);if(!slots.size)hide();else turn([...slots.keys()][0])}throw e}
    return true;
  }
  /* An opening this page made ends with it; one the person has on their phone as well goes on. Two frames of one preview share an opening. */
  function leave(s){if([...slots.values()].some(x=>x.id===s.id&&x.ours))return;const was=left;left=host.call('previews.close',{id:s.id}).catch(()=>{}).then(()=>was)}
  function drop(s){slots.delete(s.slot);s.node.remove();if(s.ours){const other=[...slots.values()].find(x=>x.id===s.id);if(other)other.ours=true;else leave(s)}report(s,'closed')}
  function hide(){
    if(!root)return;const had=[...slots.values()];picking=false;now='';for(const s of had)drop(s);
    clearInterval(timer);window.removeEventListener('message',heard);if(seen)seen.disconnect();seen=null;root.remove();root=null;notes='';host.stage.classList.remove('ph-with-pv','ph-pv-big');
  }
  function heard(e){
    const s=[...slots.values()].find(x=>x.frame&&x.frame.contentWindow===e.source);if(!s||e.origin!=='null')return;const t=Date.now();if(t-s.since>10000){s.since=t;s.came=0}if(++s.came>100)return;   // a page that talks without end is not passed on
    const w=pluginHostGet(e.data,'aihubPreview');if(['shown','live','blocked'].includes(w)){if(s.told.has(w)){if(w==='shown'&&picking&&s===on())arm(s,true);return}s.told.add(w)}   // each word once a frame: no way to talk to the plugin
    if(w==='shown'){report(s,'shown');if(picking&&s===on())arm(s,true)}
    else if(w==='live'){report(s,'live');if(s===on())say('This app wants to keep a connection open both ways, for live updates. That part does not work here. The rest does.')}
    else if(w==='blocked'&&!s.outside){report(s,'blocked');if(s===on())say('This page asked for files from other sites, such as a CDN, and did not get them. Those sites could learn what the page shows.','Allow them and reload',async()=>{notes='';note.hidden=true;await look(s,{outside:true})})}
    else if(s!==on()||!picking)return;
    else if(w==='pick-over')setPick(false);
    else if(w==='picked'&&pluginHostPressed()&&Date.now()-last>=PLUGIN_PREVIEWS_GAP){last=Date.now();window.dispatchEvent(new Event('aihub-used'));host.send('pick',{preview:s.id,slot:s.slot,...pluginPreviewsClean(pluginHostGet(e.data,'pick'))})}
  }
  return {until:0,show,hide,may(){if(document.hidden)return false;if(pluginHostPressed())this.until=Math.max(this.until,Date.now()+20000);return Date.now()<this.until},gone(id){for(const s of [...slots.values()])if(s.id===id)drop(s);if(root){if(slots.size)turn([...slots.keys()][0]);else hide()}},
    pick(v){if(v&&!(on()&&on().frame))throw pluginHostFault('bad','Show a preview first, then pick.');setPick(v);return true}};
}
