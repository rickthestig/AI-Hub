// node portal_tests/worker_providers_test.js (hub_tests/worker_providers_cases.py runs it)
// Hub 1.216.0, Model providers for Docker workers (static/js/worker-providers.js) against a small stand-in page: the worker settings offer
// the listed providers' models and say "add a provider first" on a new hub; the list starts empty with no kind chosen; adding an endpoint
// sends its address, its models and the NAME of its key file, never a key; a provider in use cannot simply be removed, and Remove offers
// another model to use instead; focus goes back where it came from.
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const {nodes,mk,walk,text}=require('./stand_in_dom.js')();
const el=(tag,t,cls)=>{const n=mk(tag,t,cls);if(tag==='select')Object.defineProperty(n,'options',{get(){return n.children}});return n};
const calls=[],said=[],filled=[];
const same=(a,b,m)=>assert.equal(JSON.stringify(a),JSON.stringify(b),m);   // values made inside the script's own context compare by what they hold
let answer={},confirmed=true;
const pane=el('div');pane.id='settings-pane-infrastructure';
const env={el,$:id=>nodes[id]||null,Promise,JSON,Number,Object,Array,Set,Error,String,
  Option:function(label,value){const o=mk('option',label);o.value=value;return o},
  pill:(t,kind)=>mk('span',t,'pill pill-'+kind),notice:(t,bad)=>said.push([t,!!bad]),askYesNo:async()=>confirmed,
  busyHandler:(btn,fn)=>async e=>{try{await fn(e)}catch(err){said.push([err.message,true])}},
  portalMay:()=>true,fillEnvironment:(policy,saved)=>filled.push(policy),
  settingsPanel:(p,id,title,blurb)=>{const a=el('article',undefined,'panel');a.id=id;a.append(mk('h3',title));if(blurb)a.append(mk('p',blurb));pane.append(a);return a},
  api:async(op,args)=>{calls.push([op,args]);if(answer[op] instanceof Error)throw answer[op];return answer[op]}};
vm.createContext(env);
vm.runInContext(fs.readFileSync(__dirname+'/../static/js/worker-providers.js','utf8'),env);
const run=code=>vm.runInContext(code,env);
const tick=()=>new Promise(r=>setTimeout(r,5));
const button=(root,label)=>walk(root).find(n=>n.tag==='button'&&n.textContent===label);
const kinds=taken=>[['openai','An OpenAI-compatible endpoint'],['codex-plan','Codex on a ChatGPT plan'],['claude-plan','Claude Code on a Claude plan'],['bridge','A model bridge set up on the worker computer']]
  .map(([id,label])=>({id,label,add:id==='openai'||!taken.includes(id),note:id==='openai'?'':'Fixed models for '+label}));
const limits={providers:20,models:30,context:[1000,4000000,128000],output:[256,200000,8192]};
const BUILT=[{id:'deeprelay',name:'DeepRelay',kind:'openai',builtin:true,models:[{id:'deeprelay/deepseek-v4.1-flash',name:'DeepSeek Flash',reported:true,medium:false}]},
  {id:'mistral',name:'Mistral (Vibe Bridge)',kind:'bridge',builtin:true,models:[{id:'vibe/mistral-large-4',name:'Mistral Large 4',reported:false},{id:'vibe/glm-5.3',name:'GLM 5.3',reported:false}]},
  {id:'codex',name:'Codex (ChatGPT plan)',kind:'codex-plan',builtin:true,models:[{id:'codex/default',name:'Codex',reported:false}]}];
const ACME={id:'acme',name:'Acme <b>AI</b>',kind:'openai',builtin:false,enabled:true,base_url:'https://api.acme.example/v1',allow_local:false,key_name:'ACME_API_KEY',
  key:{how:'key_file',name:'ACME_API_KEY',on_hub:false,text:'The key file ACME_API_KEY is not on the hub: add it under Key files.'},
  models:[{id:'acme/big-model',name:'Big',upstream:'big-model',context:64000,output:8192,reported:false}],uses:[]};

(async()=>{
  /* ---- 1. the Docker worker settings pick from the list ---- */
  const old={medium:'receiver',low:'',fallback_catalog:BUILT};
  // A hub from before the list: Receiver default first, every listed model after it; the built-in small model is not a medium choice.
  same(run('workerEnvModels')(old,'medium').map(o=>o[0]),['receiver','vibe/mistral-large-4','vibe/glm-5.3','codex/default']);
  assert.equal(run('workerEnvModels')(old,'medium')[0][1],'Receiver default');
  same(run('workerEnvModels')(old,'low').map(o=>o[0]),['','deeprelay/deepseek-v4.1-flash','vibe/mistral-large-4','vibe/glm-5.3','codex/default']);
  assert.equal(run('workerEnvModels')(old,'low')[1][1],'DeepRelay: DeepSeek Flash');
  assert.equal(run('workerEnvNote')(old),'');
  // A new hub: nothing is offered and no vendor is picked; the form says what to do first.
  const fresh={medium:'receiver',low:'',fallback_catalog:[]};
  same(run('workerEnvModels')(fresh,'medium'),[['receiver','Choose a model']]);
  same(run('workerEnvModels')(fresh,'low'),[['','The same as the medium model']]);
  assert(run('workerEnvNote')(fresh).startsWith('Add a model provider first'));
  // One provider added, no medium model picked yet, then picked.
  const one={medium:'receiver',low:'',fallback_catalog:[{id:'acme',name:'Acme AI',kind:'openai',builtin:false,models:[{id:'acme/big-model',name:'Big',reported:false}]}]};
  assert(run('workerEnvNote')(one).startsWith('Pick the medium model'));
  assert.equal(run('workerEnvNote')({...one,medium:'acme/big-model'}),'');
  same(run('workerEnvModels')(one,'medium')[1],['acme/big-model','Acme AI: Big']);
  // A saved model that is no longer listed still shows, so saving does not change it silently.
  same(run('workerEnvModels')({...fresh,medium:'gone/model'},'medium')[1],['gone/model','gone/model (not on the list)']);
  // The form's two lists and its note are filled; what was picked stays picked.
  const medium=el('select'),low=el('select'),note=mk('p','');medium.value='codex/default';
  run('workerEnvChoices')(old,{medium,low},note);
  assert.equal(medium.options.length,4);assert.equal(low.options.length,5);assert.equal(medium.value,'codex/default');assert.equal(note.hidden,true);
  run('workerEnvChoices')(fresh,{medium,low},note);
  assert.equal(medium.options.length,1);assert.equal(note.hidden,false);assert(note.textContent.includes('Add a model provider first'));
  run('workerEnvChoices')(null,{medium,low},note);   // nothing arrived: nothing changes

  /* ---- 2. a new hub's list: empty, and no kind chosen ---- */
  answer.worker_providers_get={providers:[],new_hub:true,client:'aihub-1.89.0',key_files:[],kinds:kinds([]),limits};
  answer.environment_defaults=fresh;
  await run('workerProvidersLoad')();
  const panel=nodes['settings-worker-providers'],list=nodes['worker-providers-list'],editor=nodes['worker-provider-editor'],add=nodes['worker-providers-add'];
  assert.equal(panel.hidden,false);assert(text(list).includes('No providers yet'));assert.equal(editor.hidden,true);
  await run('workerProvidersLoad')();assert.equal(pane.children.length,1,'built once');
  add.onclick();
  const form=()=>editor.children[0];
  const kind=()=>nodes['worker-provider-kind'];
  same(kind().options.map(o=>[o.value,o.textContent]),[['','Choose a kind'],...kinds([]).map(k=>[k.id,k.label])]);
  assert.equal(kind().focused,true);assert.equal(editor.hidden,false);
  // hub 1.227.0: the form has its own heading "Add a provider", so the button of the same name is put away while the form is open;
  // Cancel brings it back and gives it the keyboard focus.
  assert.equal(add.hidden,true,'Add a provider is hidden while its form is open');
  assert.equal(walk(editor).filter(n=>n.tag==='h4'&&n.textContent==='Add a provider').length,1);
  add.focused=false;button(editor,'Cancel').onclick();
  assert.equal(editor.hidden,true);assert.equal(add.hidden,false,'Cancel shows the button again');assert.equal(add.focused,true,'and puts the focus back on it');
  add.focused=false;add.onclick();assert.equal(add.hidden,true);assert.equal(editor.hidden,false);
  // Nothing chosen, nothing typed: plain words, and nothing is sent.
  kind().value='';
  await form().onsubmit();same(said.pop(),['Choose what kind of provider this is.',true]);
  kind().value='openai';kind().onchange();
  await form().onsubmit();same(said.pop(),['Give the provider a name.',true]);
  assert.equal(add.hidden,true,'a form that was refused stays open, and the button stays away');assert.equal(add.focused,false);
  nodes['worker-provider-name'].value='  Acme AI ';
  await form().onsubmit();assert(said.pop()[0].startsWith('Give the endpoint\'s base address'));
  nodes['worker-provider-url'].value=' https://api.acme.example/v1 ';
  nodes['worker-provider-key'].value='sk live key with spaces';
  await form().onsubmit();assert(said.pop()[0].includes('not the key itself'));
  nodes['worker-provider-key'].value='ACME_API_KEY';
  await form().onsubmit();same(said.pop(),['Name at least one model the endpoint offers.',true]);
  assert.equal(calls.filter(c=>c[0]==='worker_provider_save').length,0);
  // Two models, the second with its own name and limits; a model row can be taken away again and one always stays.
  const rows=()=>walk(editor).filter(n=>n.classList.contains('wp-model'));
  rows()[0].querySelector('.wp-upstream').value='big-model';
  button(editor,'Add another model').onclick();
  assert.equal(rows().length,2);assert.equal(rows()[1].querySelector('.wp-upstream').focused,true);
  rows()[1].querySelector('.wp-upstream').value='vendor/small:7b';rows()[1].querySelector('.wp-name').value='Small';
  rows()[1].querySelector('.wp-context').value='32000';rows()[1].querySelector('.wp-output').value='1.5';
  await form().onsubmit();same(said.pop(),['The token limits are whole numbers.',true]);
  rows()[1].querySelector('.wp-output').value='';
  button(editor,'Add another model').onclick();button(rows()[2],'Remove this model').onclick();assert.equal(rows().length,2);
  answer.worker_provider_save={...answer.worker_providers_get,providers:[ACME],saved:'acme'};
  answer.environment_defaults=one;
  await form().onsubmit();await tick();
  const sent=calls.find(c=>c[0]==='worker_provider_save')[1];
  same(sent,{name:'Acme AI',enabled:true,kind:'openai',base_url:'https://api.acme.example/v1',allow_local:false,key_name:'ACME_API_KEY',
    models:[{upstream:'big-model'},{upstream:'vendor/small:7b',name:'Small',context:32000}]});
  assert(!JSON.stringify(sent).includes('sk live'),'no key value is ever sent');
  assert(said.pop()[0].startsWith('Acme AI added.'));
  assert.equal(editor.hidden,true);assert.equal(add.hidden,false,'shown again once the provider is added');assert.equal(add.focused,true,'focus goes back to Add a provider');
  same(filled.pop(),one,'the worker settings get the new choices');

  /* ---- 3. a row: the name stays text, the address, the key file's name, where it is used ---- */
  const row=()=>list.children[0];
  assert(text(row()).includes('Acme <b>AI</b>'));assert.equal(walk(row()).filter(n=>n.tag==='b').length,0);
  for(const want of ['Models: Big (acme/big-model)','Address: https://api.acme.example/v1','Key: The key file ACME_API_KEY is not on the hub'])assert(text(row()).includes(want),want);
  assert(!text(row()).includes('In use'));assert(!text(row()).includes('no worker has it yet'),'said only once some worker reports models');
  // Turn off keeps everything else as it is.
  calls.length=0;answer.worker_provider_save={...answer.worker_provider_save,providers:[{...ACME,enabled:false}]};
  await button(row(),'Turn off').onclick();await tick();
  same(calls[0],['worker_provider_save',{id:'acme',name:'Acme <b>AI</b>',enabled:false,base_url:'https://api.acme.example/v1',allow_local:false,key_name:'ACME_API_KEY',
    models:[{upstream:'big-model',name:'Big',context:64000,output:8192}]}]);
  assert(text(row()).includes('off'));assert(button(row(),'Turn on'));

  /* ---- 4. a fixed kind takes only a name; a built-in is renamed, not edited ---- */
  const CODEX={id:'codex',name:'Codex (ChatGPT plan)',kind:'codex-plan',builtin:true,enabled:true,base_url:'',allow_local:false,key_name:'',
    key:{how:'sign_in',name:'CODEX_AUTH_JSON',on_hub:true,text:'The sign-in key file CODEX_AUTH_JSON.'},models:[{id:'codex/default',name:'Codex',reported:true}],uses:['the medium model','the fallback chain']};
  const USED={...ACME,name:'Acme AI',uses:['the small model']};
  run('workerProvidersSet')({...answer.worker_providers_get,providers:[CODEX,USED],kinds:kinds(['codex-plan'])});await tick();
  assert(text(list.children[0]).includes('In use: it is the medium model and the fallback chain.'));
  assert(text(list.children[1]).includes('no worker has it yet'));
  // Rename opens in the same box under the list (hub 1.227.0): Add a provider is away while it is open, one form at a time; Cancel goes
  // back to the Rename button it came from, and after a save, when the row was drawn again, to Add a provider.
  const rename=button(list.children[0],'Rename');Object.defineProperty(rename,'isConnected',{get:()=>walk(list).includes(rename)});
  rename.onclick();await tick();
  assert.equal(add.hidden,true,'Add a provider is hidden while Rename is open');assert(text(editor).includes('Rename Codex (ChatGPT plan)'));
  add.focused=false;button(editor,'Cancel').onclick();
  assert.equal(add.hidden,false);assert.equal(rename.focused,true,'Cancel goes back to Rename');assert.equal(add.focused,false);
  rename.focused=false;rename.onclick();await tick();assert.equal(add.hidden,true);
  assert.equal(kind().disabled,true);assert.equal(nodes['worker-provider-name'].focused,true);
  nodes['worker-provider-name'].value='Codex';calls.length=0;
  answer.worker_provider_save={...answer.worker_providers_get,providers:[CODEX,USED],kinds:kinds(['codex-plan'])};
  await form().onsubmit();await tick();
  same(calls[0],['worker_provider_save',{name:'Codex',enabled:true,id:'codex'}]);
  assert.equal(add.hidden,false);assert.equal(rename.isConnected,false);assert.equal(rename.focused,false);assert.equal(add.focused,true,'the row was drawn again: Add a provider takes the focus');
  add.onclick();
  assert(!kind().options.some(o=>o.value==='codex-plan'),'one Codex entry: the kind is not offered again');
  kind().value='claude-plan';kind().onchange();nodes['worker-provider-name'].value='Claude Code';calls.length=0;
  assert(text(editor).includes('Fixed models for Claude Code on a Claude plan'));
  await form().onsubmit();await tick();
  same(calls[0],['worker_provider_save',{name:'Claude Code',enabled:true,kind:'claude-plan'}]);

  /* ---- 5. removing: asked first; in use, another model is offered; a board worker stops it ---- */
  run('workerProvidersSet')({...answer.worker_providers_get,providers:[CODEX,{...ACME,name:'Acme AI'}],kinds:kinds(['codex-plan'])});await tick();
  calls.length=0;confirmed=false;
  await button(list.children[1],'Remove').onclick();await tick();
  assert.equal(calls.filter(c=>c[0]==='worker_provider_remove').length,0,'not removed without a yes');
  confirmed=true;answer.worker_provider_remove={...answer.worker_providers_get,providers:[CODEX],removed:'acme'};
  await button(list.children[1],'Remove').onclick();await tick();
  same(calls.find(c=>c[0]==='worker_provider_remove'),['worker_provider_remove',{id:'acme'}]);
  // In use, with another provider on the list.
  run('workerProvidersSet')({...answer.worker_providers_get,providers:[CODEX,USED]});await tick();
  calls.length=0;confirmed=false;   // no plain yes or no here: the form asks what to use instead
  const remove=button(list.children[1],'Remove');
  await remove.onclick();await tick();
  assert(text(editor).includes('Acme AI is in use: it is the small model.'));
  const pick=nodes['worker-provider-instead'];
  same(pick.options.map(o=>[o.value,o.textContent]),[['codex/default','Codex (ChatGPT plan): Codex']]);
  assert.equal(pick.focused,true);
  pick.value='codex/default';
  await form().onsubmit();await tick();
  same(calls.find(c=>c[0]==='worker_provider_remove'),['worker_provider_remove',{id:'acme',replace_with:'codex/default'}]);
  // In use by a board worker: nothing to press but Cancel, and the row says what to change.
  run('workerProvidersSet')({...answer.worker_providers_get,providers:[CODEX,{...USED,uses:['the board worker "Night shift"']}]});await tick();
  await button(list.children[1],'Remove').onclick();await tick();
  assert(text(editor).includes('Change that board worker first'));assert(!button(editor,'Remove and use that model'));
  assert.equal(add.hidden,true,'the Remove form too: Add a provider is away while it is open');
  button(editor,'Cancel').onclick();assert.equal(editor.hidden,true);assert.equal(add.hidden,false);
  // The only provider, in use: nothing to move to.
  run('workerProvidersSet')({...answer.worker_providers_get,providers:[{...CODEX}]});await tick();
  await button(list.children[0],'Remove').onclick();await tick();
  assert(text(editor).includes('There is no other provider to use instead'));
  // A refusal from the hub is said as it came.
  run('workerProvidersSet')({...answer.worker_providers_get,providers:[{...ACME,name:'Acme AI'}]});await tick();
  confirmed=true;answer.worker_provider_remove=Error('Acme AI is in use: it is the medium model.');
  await button(list.children[0],'Remove').onclick();await tick();
  same(said.pop(),['Acme AI is in use: it is the medium model.',true]);

  /* ---- 6. an older hub, or a person who may not: the panel stays hidden; a missing page breaks nothing ---- */
  answer.worker_providers_get=Error('Unknown operation');
  await run('workerProvidersLoad')();assert.equal(panel.hidden,true);
  env.portalMay=()=>false;answer.worker_providers_get={providers:[],kinds:kinds([]),limits};
  await run('workerProvidersLoad')();assert.equal(panel.hidden,true);
  const bare={el,$:()=>null,Promise,settingsPanel:env.settingsPanel};vm.createContext(bare);
  vm.runInContext(fs.readFileSync(__dirname+'/../static/js/worker-providers.js','utf8'),bare);
  assert.equal(vm.runInContext('workerProvidersBuild()',bare),null);await vm.runInContext('workerProvidersLoad()',bare);
  console.log('worker providers: ok');
})().catch(e=>{console.error(e);process.exit(1)});
