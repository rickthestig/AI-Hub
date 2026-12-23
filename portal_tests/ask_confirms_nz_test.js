// node portal_tests/ask_confirms_nz_test.js
// Hub 1.226.0 (ask-confirms, step 2 of the in-portal questions): the browser's own confirm() boxes in the scripts from memories.js to
// worker-providers.js, the Sign-in and passkeys page (static/login-setup.js) and the setup guide (static/setup-guide.js) are the portal's
// questions now (static/js/ask.js). Here the real ask.js runs on a stand-in page and its real buttons are pressed:
//   1. Sign-in and passkeys, as the portal embeds it: removing a passkey (and the last way to sign in), another authenticator app,
//      the portal's own sign-in, the owner's provider. Cancel changes nothing; no question has a box to type in.
//   2. The setup guide: going back to one person asks with the hub's own words, and a choice that carries a question asks it.
//   3. A handful of the portal's own handlers: an update, the removal guard for several projects, a restore, a skill.
//   4. Guards over every converted script: no confirm( is left, every question is awaited, has a heading and a button named for the act.
const fs=require('node:fs'),vm=require('node:vm'),path=require('node:path'),assert=require('node:assert/strict');
const top=path.join(__dirname,'..');
const read=f=>fs.readFileSync(path.join(top,f),'utf8');
const {mk,walk}=require('./stand_in_dom.js')();
const askSrc=read('static/js/ask.js');
const tick=(ms=0)=>new Promise(r=>setTimeout(r,ms));
const same=(a,b,m)=>assert.equal(JSON.stringify(a),JSON.stringify(b),m);   // values made in another realm: compare what they hold

/* ---- The stand-in page: modal pop-ups that take and give back focus, elements made on demand for a page's own ids, and the real ask.js ---- */
function page(more={}){
  const body=mk('body'),byId={};let cur=null;
  const doc={body,documentElement:mk('html'),modals:[],hidden:false,title:'',get activeElement(){return cur&&cur.isConnected&&!cur.disabled?cur:body},
    createElement:t=>make(t),querySelector:()=>null,
    getElementById:id=>{if(!byId[id]){const n=make(/form$/.test(id)?'form':'div');n.id=id;byId[id]=n;body.append(n)}return byId[id]}};
  function make(tag,txt,cls){
    const n=mk(tag,txt,cls);
    n.tagName=tag.toUpperCase();n.listeners={};n.hidden=false;n.disabled=false;n.value='';
    Object.defineProperty(n,'isConnected',{get(){for(let c=n;c;c=c.parentNode)if(c===body)return true;return false}});
    n.contains=x=>walk(n).includes(x);
    n.addEventListener=(type,fn)=>{(n.listeners[type]||(n.listeners[type]=[])).push(fn)};
    n.dispatch=(type,props={})=>{
      const e={type,target:n,defaultPrevented:false,preventDefault(){e.defaultPrevented=true},...props};
      for(let c=n;c;c=c.parentNode){if(typeof c['on'+type]==='function')c['on'+type](e);for(const fn of (c.listeners&&c.listeners[type])||[])fn(e)}
      return e;
    };
    n.focus=()=>{const over=doc.modals[doc.modals.length-1];if(n.disabled||!n.isConnected||(over&&!over.contains(n)))return;cur=n};
    n.scrollIntoView=()=>{};n.reset=()=>{};n.select=()=>{};
    const find=n.querySelector.bind(n);
    n.querySelector=sel=>sel.startsWith('#')?walk(n).slice(1).find(x=>x.id===sel.slice(1))||null:find(sel);
    if(tag==='dialog'){
      n.open=false;
      n.showModal=()=>{
        if(!n.isConnected)throw new Error('The pop-up is not in the page');
        n.open=true;n._back=doc.activeElement;doc.modals.push(n);cur=null;
        const first=walk(n).find(x=>x.attrs&&x.attrs.autofocus!==undefined&&!x.disabled);if(first)first.focus();
      };
      n.close=()=>{if(!n.open)return;n.open=false;doc.modals=doc.modals.filter(x=>x!==n);cur=null;if(n._back&&n._back!==body)n._back.focus();setTimeout(()=>n.dispatch('close'),0)};
      n.getBoundingClientRect=()=>({left:100,right:500,top:100,bottom:400});
    }
    return n;
  }
  const env={document:doc,setTimeout,clearTimeout,console,...more};
  vm.createContext(env);vm.runInContext(askSrc,env);
  const p={env,doc,body,make,
    now:()=>{const d=body.children.filter(n=>n.tag==='dialog'&&n.open&&n.classList.contains('ask-dialog'));return d[d.length-1]||null},
    click:n=>{assert(n&&!n.disabled,'the button is there and can be pressed');const e=n.dispatch('click');if(!e.defaultPrevented&&n.tag==='button'&&n.type==='submit')n.closest('form').dispatch('submit')},
    button:(d,label)=>walk(d).find(n=>n.tag==='button'&&n.textContent===label),
    labelled:(d,label)=>walk(d).find(n=>n.tag==='button'&&n.attrs['aria-label']===label),
    words:d=>walk(d).filter(n=>n.tag!=='#text').map(n=>n.textContent).filter(Boolean).join(' | '),
    title:d=>{const h=walk(d).find(n=>n.id===d.attrs['aria-labelledby']);return h?h.textContent:''},
    // press a control the way a person does: focus on it, then its handler; the handler's promise is returned, not awaited
    press:b=>{assert(b&&!b.hidden,'the control is on the page');b.focus();return (b.onclick||b.onsubmit)({currentTarget:b,target:b,preventDefault(){}})},
    async shown(){for(let i=0;i<20&&!p.now();i++)await tick();const d=p.now();assert(d,'a question is open');return d},
    async none(){await tick();await tick();assert.equal(p.now(),null,'no question is open')},
    // answer the open question with one of its buttons; checks what a question must always have
    async answer(label,want={}){
      const d=await p.shown(),yes=walk(d).find(n=>n.tag==='button'&&n.classList.contains('ask-yes')),no=p.button(d,'Cancel');
      assert(yes&&no,'a question has its yes button and Cancel');
      assert.equal(walk(d).filter(n=>n.tag==='input'||n.tag==='textarea'||n.tag==='select').length,0,'a yes or no question has nothing to type in');
      if(want.title!==undefined)assert.equal(p.title(d),want.title);
      if(want.yes!==undefined)assert.equal(yes.textContent,want.yes,'the yes button is named for the act');
      if(want.danger!==undefined){assert.equal(yes.classList.contains('danger'),want.danger,'the risky look, only for a risky act');if(want.danger)assert(doc.activeElement===no,'a risky question opens on Cancel')}
      for(const w of want.says||[])assert(p.words(d).includes(w),'the question says: '+w+'\n(it says: '+p.words(d)+')');
      for(const w of want.not||[])assert(!p.words(d).includes(w),'the question does not say: '+w);
      p.click(label==='yes'?yes:label==='no'?no:p.button(d,label));
      await tick();await tick();await tick();
      return d;
    }};
  return p;
}
/* What a separate page needs besides the document: its address, the hub's answers and the calls it made. */
function pageWithHub(answers){
  const calls=[],went=[];
  const fetch=async(url,o)=>{
    const {op,args}=JSON.parse(o.body);calls.push([op,args]);
    const a=typeof answers[op]==='function'?answers[op](args):answers[op];
    if(a instanceof Error)return {ok:false,status:400,json:async()=>({error:a.message})};
    return {ok:true,status:200,json:async()=>a===undefined?{}:a};
  };
  const p=page({fetch,location:{pathname:'/ai/',hash:'',origin:'https://hub.test',href:'https://hub.test/ai/',assign:u=>went.push(u)},navigator:{userAgent:'Linux Firefox/130'},
    setInterval:()=>0,URL,btoa,atob,encodeURIComponent,Uint8Array,JSON,Promise,Error});
  p.env.window=p.env;p.calls=calls;p.went=went;
  p.ops=()=>calls.map(c=>c[0]);
  return p;
}

/* ---- 1. Sign-in and passkeys (static/login-setup.js), as the portal's Settings embeds it ---- */
async function signIn(){
  const SECRET='JBSWY3DPEHPK3PXP';
  const status={origin:'https://hub.test',passkeys:[{id:'k1',label:'Laptop',created:1,last_used:0}],methods:{password:false},password_set:false,totp:'none',locked_seconds:0};
  const portal={portal_login:true,fixed:false,sessions:1,register_window:0};
  const sso={mode:'single',callback:'https://hub.test/ai/oauth/sso/callback',portal_login:true,
    providers:[{id:'p1',name:'Example ID',issuer:'https://id.example',enabled:true,client_id:'c',auth:'none',scopes:'openid',groups_claim:'',has_secret:false}],owner:[{provider:'p1',email:'me@example.com'}]};
  const answers={login_status:()=>status,portal_status:()=>portal,sso_settings:()=>sso,login_passkey_remove:()=>({...status,passkeys:[]}),
    login_totp_begin:{secret:SECRET,uri:'otpauth://totp/x'},login_totp_remove:()=>status,login_portal_set:a=>({...portal,portal_login:a.on}),
    sso_owner_link_begin:{url:'https://id.example/authorize?x=1'},sso_owner_unlink:{},sso_provider_remove:{}};
  const p=pageWithHub(answers),$=id=>p.doc.getElementById('ls-'+id);
  vm.runInContext(read('static/login-setup.js'),p.env);
  assert.equal(p.now(),null);
  const started=p.env.loginSetupStart({prefix:'ls-',base:''});await started.loaded;
  same(p.ops(),['login_status','portal_status','sso_settings']);
  assert.equal($('note').className,'','the page loaded without an error: '+$('note').textContent);
  const removeKey=()=>p.labelled($('keys'),'Remove the passkey Laptop');

  // A passkey that is the last way in, while the portal asks for the sign-in: the lock-out is spelled out, Cancel removes nothing.
  p.calls.length=0;let done=p.press(removeKey());
  let d=await p.answer('no',{title:'Remove this passkey?',yes:'Remove passkey',danger:true,
    says:['Remove the passkey "Laptop"?','It is your last way to sign in, and the portal asks for it.','locked out until someone runs the recovery command']});
  await done;same(p.calls,[],'Cancel: nothing was sent');assert.equal($('note').textContent,'');
  assert.equal(removeKey().disabled,false,'the button works again');
  // Escape is no as well.
  done=p.press(removeKey());d=await p.shown();d.dispatch('cancel');await tick();await tick();await done;same(p.calls,[],'Escape: nothing was sent');
  // Yes removes exactly that passkey.
  done=p.press(removeKey());await p.answer('yes');await done;
  same(p.calls,[['login_passkey_remove',{id:'k1'}]]);assert.equal($('note').textContent,'Passkey removed.');
  // With another way left there is no lock-out warning.
  status.methods={password:true};status.password_set=true;status.totp='active';
  await started.reload();
  p.calls.length=0;done=p.press(removeKey());
  await p.answer('no',{says:['Remove the passkey "Laptop"?'],not:['last way to sign in']});await done;same(p.calls,[]);

  // Another authenticator app: asked only while one is connected; the secret is never part of a question.
  done=p.press($('totp-begin'));
  d=await p.answer('no',{title:'Connect a different authenticator app?',yes:'Connect another app',danger:true,says:['Password sign-in stops working until you confirm a code from the new app. Passkeys keep working.']});
  await done;same(p.calls,[],'Cancel: the app that is connected stays');
  done=p.press($('totp-begin'));d=await p.answer('yes');await done;
  assert.equal(p.ops()[0],'login_totp_begin');assert(!p.words(d).includes(SECRET));
  assert.equal($('secret').textContent.replace(/ /g,''),SECRET,'the code to type is shown on the page, as before');
  status.totp='none';await started.reload();p.calls.length=0;
  done=p.press($('totp-begin'));await p.none();await done;assert.equal(p.ops()[0],'login_totp_begin','no app connected yet: nothing to ask');

  // Removing the password and the app.
  status.totp='active';status.passkeys=[];await started.reload();p.calls.length=0;
  done=p.press($('totp-remove'));
  await p.answer('no',{title:'Remove password sign-in?',yes:'Remove both',danger:true,says:['Remove the password and the authenticator app?','It is your last way to sign in']});
  await done;same(p.calls,[]);
  done=p.press($('totp-remove'));await p.answer('yes');await done;same(p.calls,[['login_totp_remove',{}]]);

  // The portal's own sign-in.
  p.calls.length=0;done=p.press($('portal-off'));
  await p.answer('no',{title:'Stop asking for this sign-in to open the portal?',yes:'Stop asking',danger:true,says:['Every browser is signed out, and only your web server or proxy login protects the portal.']});
  await done;same(p.calls,[]);
  done=p.press($('portal-off'));await p.answer('yes');await done;same(p.calls,[['login_portal_set',{on:false}]]);
  assert.equal($('note').textContent,'The portal no longer asks for this sign-in.');

  // The owner's own provider: link again, unlink, remove.
  const rows=$('sso-providers');
  p.calls.length=0;done=p.press(p.labelled(rows,'Link again at Example ID'));
  await p.answer('no',{title:'Link again?',yes:'Link again',danger:false,says:['The account you sign in with at Example ID replaces the one linked now.']});
  await done;same(p.calls,[]);same(p.went,[]);
  done=p.press(p.labelled(rows,'Link again at Example ID'));await p.answer('yes');await done;
  same(p.calls,[['sso_owner_link_begin',{id:'p1'}]]);same(p.went,['https://id.example/authorize?x=1']);
  p.calls.length=0;done=p.press(p.labelled(rows,'Unlink Example ID'));
  await p.answer('no',{title:'Unlink your account at Example ID?',yes:'Unlink account',danger:true,says:['It stops signing you in.']});await done;same(p.calls,[]);
  done=p.press(p.labelled(rows,'Remove Example ID'));
  await p.answer('yes',{title:'Remove Example ID?',yes:'Remove provider',danger:true,says:['Your account there is unlinked with it.']});await done;
  same(p.ops(),['sso_provider_remove','sso_settings']);
  // The script asks for no secret through a question: no askText or askForm in it at all.
  assert(!/\bask(Text|Form|Choice|Typed)\(/.test(read('static/login-setup.js')),'the sign-in page only asks yes or no');
}

/* ---- 2. The setup guide (static/setup-guide.js) ---- */
async function setupGuide(){
  const HUB_WORDS='2 keys of other people stop working on a one-person hub, and their locks and open intents end';
  let mode='multi';
  const guide=()=>({mode,total:2,looked:0,state:'open',steps:[
    {id:'mode',title:'Who uses this hub',why:'One person or a team.',now:[],notes:[],links:[],team:false,choices:[
      {id:'single',label:'Just me',text:'',current:mode==='single',apply:[{op:'hub_mode_set',args:{mode:'single'}}]},
      {id:'multi',label:'A team',text:'',current:mode==='multi',apply:[{op:'hub_mode_set',args:{mode:'multi'}}]}]},
    {id:'board',title:'How board work starts',why:'',now:[],notes:[],links:[],team:false,choices:[
      {id:'off',label:'Board off',text:'',current:false,confirm:'Work that is waiting stays where it is until the board is on again.',apply:[{op:'board_settings_set',args:{running:false}}]}]}]});
  const p=pageWithHub({setup_guide:guide,hub_identity:{name:'Lab Hub'},setup_guide_mark:{},board_settings_set:{},
    hub_mode_set:a=>a.confirm?(mode=a.mode,{mode:a.mode,changed:true}):{mode:'multi',changed:false,turned_off:[1,2],confirm:HUB_WORDS+': switch again with confirm=true'}});
  const $=id=>p.doc.getElementById(id);
  vm.runInContext(read('static/setup-guide.js'),p.env);
  for(let i=0;i<10&&!$('sg-steps').children.length;i++)await tick();
  const use=n=>walk($('sg-steps').children[n]).filter(x=>x.tag==='button'&&x.textContent==='Use this')[0];
  // Back to one person: the hub's own warning is the question; Cancel leaves the hub as it is and says so.
  p.calls.length=0;let done=p.press(use(0));
  await p.answer('no',{title:'Make this a one-person hub?',yes:'Switch anyway',danger:true,says:[HUB_WORDS+'. Switch anyway?'],not:['confirm=true']});
  await done;same(p.calls,[['hub_mode_set',{mode:'single'}]],'only the first ask reached the hub');
  assert.equal($('note').textContent,'Nothing changed.');assert.equal(mode,'multi');
  p.calls.length=0;done=p.press(use(0));await p.answer('yes');await done;
  same(p.calls.slice(0,3),[['hub_mode_set',{mode:'single'}],['hub_mode_set',{mode:'single',confirm:true}],['setup_guide_mark',{step:'mode',mark:'changed'}]]);
  assert.equal(mode,'single');assert.equal($('note').textContent,'Changed: Who uses this hub is now "Just me".');
  // A choice that carries its own question asks it under the step's name.
  p.calls.length=0;done=p.press(use(1));
  await p.answer('no',{title:'How board work starts',yes:'Change it',danger:false,says:['Work that is waiting stays where it is until the board is on again.']});
  await done;same(p.calls,[],'Cancel: nothing was changed or marked');
  done=p.press(use(1));await p.answer('yes');await done;
  same(p.calls.slice(0,2),[['board_settings_set',{running:false}],['setup_guide_mark',{step:'board',mark:'changed'}]]);
}

/* ---- 3. A handful of the portal's own handlers, each cut out of its script and run beside the real ask.js ---- */
function cut(file,from,to){const src=read(file),a=src.indexOf(from),b=src.indexOf(to,a+1);assert(a>=0&&b>a,file+' still has '+from);return src.slice(a,b)}
async function portalHandlers(){
  const calls=[],said=[];
  const p=page({api:async(op,args)=>{calls.push([op,args]);return p.answers[op]},notice:(t,bad)=>said.push([t,!!bad]),run:f=>async e=>{try{await f(e)}catch(x){said.push([x.message,true])}}});
  const {env}=p,opener=p.make('button','Open');p.body.append(opener);opener.focus();
  p.answers={};

  // An update: yes asks first, a decline does not ask.
  env.updatesLoad=async()=>{};
  vm.runInContext(cut('static/js/updates.js','async function updatesDecide(','function updatesConflicts('),env);
  let done=env.updatesDecide('r1',true,'version 2.0.0');
  await p.answer('no',{title:'Install version 2.0.0 on this hub?',yes:'Install update',danger:false,says:['rolls back by itself if the new version is not healthy']});
  await done;same(calls,[]);
  done=env.updatesDecide('r1',true,'version 2.0.0');await p.answer('yes');await done;same(calls,[['approval_approve',{id:'update:r1'}]]);
  calls.length=0;done=env.updatesDecide('r1',false,'version 2.0.0');await p.none();await done;same(calls,[['approval_decline',{id:'update:r1'}]]);
  assert(p.doc.activeElement===opener,'focus went back to where it was');

  // The removal guard for several projects: turning it off asks, with the asks that would be forgotten; turning it on does not.
  vm.runInContext('let removalBulkData=null,current=null;const removalBulkPicked=new Set();async function removalBulkRefresh(){}\n'+
    cut('static/js/removal-guard-bulk.js','async function removalBulkApply(','async function removalBulkRefresh('),env);
  vm.runInContext("removalBulkData={projects:[{project_id:'a',on:true,asks:2},{project_id:'b',on:true,asks:1},{project_id:'c',on:false,asks:0}]};removalBulkPicked.add('a');removalBulkPicked.add('b')",env);
  p.answers.removal_guard_set_many={changed:['a','b'],unchanged:[]};
  calls.length=0;done=env.removalBulkApply(false);
  await p.answer('no',{title:'Stop asking before removals in these 2 projects?',yes:'Stop asking',danger:true,
    says:['Agents and computers can then delete files and restore revisions there without your yes. The 3 asks waiting there will be forgotten.']});
  await done;same(calls,[]);assert.equal(vm.runInContext('removalBulkPicked.size',env),2,'the ticks stay after Cancel');
  done=env.removalBulkApply(false);await p.answer('yes');await done;same(calls,[['removal_guard_set_many',{project_ids:['a','b'],on:false}]]);
  vm.runInContext("removalBulkPicked.add('c')",env);calls.length=0;
  done=env.removalBulkApply(true);await p.none();await done;same(calls,[['removal_guard_set_many',{project_ids:['c'],on:true}]]);

  // A restore: over something that is there it is a risky question; bringing back what was deleted is not.
  const preview=p.make('div');
  Object.assign(env,{$:()=>preview,restoresWhen:()=>'today',restoresPlural:(n,a,b)=>n+' '+(n===1?a:b),restoresShow:()=>{}});
  vm.runInContext('let restoresPick=null,restoresCopy=null;\n'+cut('static/js/restores.js','async function restoresGo(','async function restoresLoad('),env);
  const pick=(kind,live)=>vm.runInContext(`restoresCopy={copy:{where:'The nightly backup',made:1,source:'s1'}};restoresPick={kind:'${kind}',v:{name:'Shop site',live:${live}},args:{id:'x1'}}`,env);
  p.answers.project_restore={state:'restored',name:'Shop site',live:true,files_restored:2,revision:7};p.answers.restore_open={};
  pick('project',true);calls.length=0;done=env.restoresGo();
  await p.answer('no',{title:'Restore this project?',yes:'Restore project',danger:true,says:['Restore Shop site from the nightly backup made today? It is saved as a new revision on top of its history, so you can undo it from its History tab.']});
  await done;same(calls,[]);assert(vm.runInContext('restoresPick!==null',env),'Cancel keeps the preview');
  done=env.restoresGo();await p.answer('yes');await done;
  same(calls[0],['project_restore',{id:'x1',confirm:true}]);assert.equal(said.pop()[0],'Restored Shop site: 2 files as revision 7.');
  pick('project',false);done=env.restoresGo();
  await p.answer('no',{title:'Bring back this project?',yes:'Bring it back',danger:false,says:['Bring back the deleted project Shop site from the nightly backup made today?']});await done;
  pick('person',true);done=env.restoresGo();
  await p.answer('no',{title:'Restore this account?',yes:'Restore account',danger:true,says:["Restore Shop site's account and access from the nightly backup made today?"]});await done;

  // A skill: the skill that was open when the question was asked is the one deleted.
  const nodes={};
  Object.assign(env,{$:id=>nodes[id]||(nodes[id]=p.make('button',id)),shut:d=>{if(d.open)d.close();else d.shutNow=true},skillsAgain:async()=>{}});   // ask.js closes its own pop-up with shut() when the page has one
  vm.runInContext("let openSkill={name:'deploy-check'};\n"+cut('static/js/skills.js',"$('delete-skill').onclick=",'\n'),env);
  p.body.append(nodes['delete-skill']);
  calls.length=0;done=p.press(nodes['delete-skill']);
  await p.answer('no',{title:'Delete skill deploy-check and all its versions?',yes:'Delete skill',danger:true,says:['Agents on every site lose it.']});
  await done;same(calls,[]);
  done=p.press(nodes['delete-skill']);await p.shown();vm.runInContext("openSkill={name:'another'}",env);await p.answer('yes');await done;
  same(calls,[['skill_delete',{name:'deploy-check'}]]);assert.equal(said.pop()[0],'Deleted deploy-check.');assert.equal(nodes['skill-dialog'].shutNow,true,'the skill\'s pop-up closes');
  vm.runInContext('openSkill=null',env);calls.length=0;done=p.press(nodes['delete-skill']);await p.none();await done;same(calls,[],'no skill open: nothing asked, nothing deleted');
}

/* ---- 4. Guards over every script of this step ---- */
const FILES=['memories','offsite','opencode-config','peer-hubs','people','plugins','policy-code','profiles','prompt-handoffs','provenance','readme-refresh','removal-guard-bulk','restores',
  'routines','scim','setting-why','settings-page','setup-discovery','share-links','skills','sso','start-page','status','task-inbox','trackers','updates','usage-alerts','usage-cost','widgets',
  'worker-providers'].map(n=>'static/js/'+n+'.js').concat(['static/login-setup.js','static/setup-guide.js'],fs.readdirSync(path.join(top,'static/ui')).filter(f=>f.endsWith('.js')).map(f=>'static/ui/'+f));
/* The text between a call's brackets, from the opening one at i: quotes and templates (with code inside ${}) are stepped over. */
function argument(src,i){
  const modes=[{depth:0}];   // a template's text is {tpl:true}; code, at the top or inside ${}, counts its brackets
  for(let k=i;k<src.length;k++){
    const c=src[k],m=modes[modes.length-1];
    if(m.tpl){if(c==='\\')k++;else if(c==='`')modes.pop();else if(c==='$'&&src[k+1]==='{'){modes.push({depth:0,inTpl:true});k++}continue}
    if(c==="'"||c==='"'){for(k++;src[k]!==c;k++)if(src[k]==='\\')k++;continue}
    if(c==='`'){modes.push({tpl:true});continue}
    if(c==='('||c==='{'||c==='[')m.depth++;
    else if(c===')'||c==='}'||c===']'){
      if(m.inTpl&&c==='}'&&m.depth===0){modes.pop();continue}
      m.depth--;
      if(modes.length===1&&m.depth===0)return src.slice(i+1,k);
    }
  }
  throw new Error('The call does not end');
}
function guards(){
  same(argument("f({a:`x ${b?'(':')'} y`,c:')'},[1])+g()",1),"{a:`x ${b?'(':')'} y`,c:')'},[1]");
  let questions=0,risky=0;
  for(const f of FILES){
    const src=read(f);
    assert(!src.includes('confirm('),f+' no longer calls the browser\'s confirm()');
    assert.doesNotThrow(()=>new vm.Script(src,{filename:f}),f+' parses');
    for(const m of src.matchAll(/\baskYesNo\(/g)){
      const before=src.slice(Math.max(0,m.index-6),m.index),arg=argument(src,m.index+m[0].length-1),where=f+': askYesNo('+arg.slice(0,60)+'…';
      assert.equal(before,'await ',where+' is awaited');
      // one question, or one of two picked with ?: each has a heading and a yes button named for the act
      const titles=(arg.match(/\btitle:/g)||[]).length,yeses=(arg.match(/\byes:/g)||[]).length;
      assert(titles>=1&&yeses===titles,where+' has a heading and a named yes button');
      assert(!/\byes:\s*'(Yes|OK|Confirm)'/.test(arg),where+': the button says what it does');
      assert(!/\btype:\s*'password'/.test(arg),where);
      questions++;if(/\bdanger:/.test(arg))risky++;
    }
  }
  assert(questions>=59,'the questions were found ('+questions+')');
  // what deletes, revokes or cannot be undone is marked as a risk; what only turns something off is not
  const risk=(file,title)=>{const src=read(file),at=src.indexOf(title);assert(at>=0,file+' asks '+title);const end=src.indexOf('}))',at);return /danger:true/.test(src.slice(at,end))};
  assert(risk('static/js/people.js',"title:`Revoke ${u.name}'s key ${k.label}?`"));
  assert(risk('static/js/scim.js','title:`Revoke the provisioning token ${t.label}?`'));
  assert(risk('static/js/status.js','title:`Permanently delete'));
  assert(risk('static/js/widgets.js',"title:'Delete '+w.spec.title+'?'"));
  assert(risk('static/js/share-links.js','title:`Remove the link'));
  assert(!risk('static/js/share-links.js',"title:'Turn these pages off?'"));
  assert(!risk('static/js/plugins.js','title:`Turn ${p.name} off?`'));
  assert(!risk('static/js/offsite.js',"title:'Turn off-disk copies off?'"));
  // widgets.js keeps its helpers to itself and reaches the shared askYesNo; a shared widget still asks, one's own does not
  assert(/if\(w\.shared&&!await askYesNo\(/.test(read('static/js/widgets.js')));
  // the two separate pages load ask.js before their own script (ask_test.js checks the order for every page)
  for(const pg of ['login-setup.html','setup-guide.html'])assert(read('static/'+pg).includes('<script src="js/ask.js" defer></script>'),pg);
  return {questions,risky};
}

let finished=false;
process.on('exit',()=>{if(!finished&&!process.exitCode){console.error('The test stopped before its end: a question was never answered.');process.exitCode=1}});
(async()=>{
  await signIn();
  await setupGuide();
  await portalHandlers();
  const g=guards();
  console.log(`Questions in place of confirm(), N to Z: sign-in and passkeys, the setup guide and four portal handlers answered with the real buttons; ${FILES.length} scripts, ${g.questions} questions (${g.risky} marked as a risk), none left native`);
  finished=true;
})().catch(e=>{console.error(e);process.exitCode=1});
