/* Model providers for Docker workers (hub 1.216.0, hubstore/worker_providers.py, docs/worker-providers.md). Settings, Infrastructure:
   - The list the hub keeps: each provider's name, kind, models and how its key is supplied. Add an OpenAI-compatible endpoint by its base
     address, the model ids it uses and the NAME of its key file; Codex and Claude Code on your own plan and a model bridge on the worker
     computer are kinds with fixed models. A key is never typed here: it is a key file (OpenCode for board workers, Key files) or a secret
     kept on the worker computer.
   - A provider that the worker settings, the fallback chain or a board worker uses cannot be turned off or removed until something else
     is picked; Remove offers to move the settings to another model in the same step.
   - The Docker worker settings (static/js/settings-page.js, Development environments) take their model choices from this list through
     workerEnvChoices: the medium model, the small model and the fallback chain.
   Owners only. What a provider is called is shown only as text. Every top-level name starts with workerProvider, workerEnv or
   WORKER_PROVIDERS. */
const WORKER_PROVIDERS={data:null,editing:null,opener:null};
/* ---- the Docker worker settings form ---- */
function workerEnvModels(policy,which){
  // The choices for the medium ('medium') or the small ('low') model: [[value, label]...], the first one meaning "nothing picked here".
  const catalog=Array.isArray(policy&&policy.fallback_catalog)?policy.fallback_catalog:[];
  const builtIn=catalog.some(p=>p.builtin),small=which==='low';
  const out=[small?['',builtIn?'Receiver default':'The same as the medium model']:['receiver',builtIn?'Receiver default':'Choose a model']];
  for(const p of catalog)for(const m of p.models||[])if(small||m.medium!==false)out.push([m.id,p.name+': '+m.name]);
  const now=policy?policy[small?'low':'medium']:undefined;
  if(typeof now==='string'&&now&&!out.some(o=>o[0]===now))out.push([now,now+' (not on the list)']);
  return out;
}
function workerEnvNote(policy){
  // What the settings form says above the model choices when Docker workers have nothing to run on yet ('' when they do).
  const catalog=Array.isArray(policy&&policy.fallback_catalog)?policy.fallback_catalog:[];
  if(!catalog.some(p=>(p.models||[]).length))return 'Add a model provider first, under Model providers for Docker workers below. Until then OpenCode workers have no model to run on.';
  if(policy.medium==='receiver'&&!catalog.some(p=>p.builtin))return 'Pick the medium model. No board work starts in an OpenCode worker until you do.';
  return '';
}
function workerEnvChoices(policy,fields,note){
  // Called by the settings form each time the settings arrive: fills the two model lists and the note. Keeps what is picked when it can.
  if(!policy)return;
  for(const which of ['medium','low']){
    const select=fields[which];if(!select)continue;
    const was=select.value;
    select.replaceChildren(...workerEnvModels(policy,which).map(([value,label])=>new Option(label,value)));
    if([...select.options].some(o=>o.value===was))select.value=was;
  }
  if(note){const text=workerEnvNote(policy);note.textContent=text;note.hidden=!text}
}
/* ---- the list ---- */
function workerProviderKind(id){
  const k=((WORKER_PROVIDERS.data||{}).kinds||[]).find(x=>x.id===id);
  return k||{id,label:id,add:false,note:''};
}
function workerProviderButton(text,cls,fn){const b=el('button',text,(cls||'')+' sm');b.type='button';b.onclick=busyHandler(b,()=>fn(b));return b}
function workerProviderAnd(items){return items.length<2?items.join(''):items.slice(0,-1).join(', ')+' and '+items[items.length-1]}
function workerProviderSaveArgs(p,change){
  // What worker_provider_save takes to keep a provider as it is, with `change` on top (a fixed kind takes only its name).
  const base={id:p.id,name:p.name,enabled:p.enabled};
  if(!p.builtin&&p.kind==='openai')Object.assign(base,{base_url:p.base_url,allow_local:p.allow_local,key_name:p.key_name,
    models:p.models.map(m=>({upstream:m.upstream,name:m.name,context:m.context,output:m.output}))});
  return Object.assign(base,change||{});
}
function workerProviderRow(p){
  const data=WORKER_PROVIDERS.data,row=el('div',undefined,'token-row'),info=el('span',undefined,'row-info');
  const anyReported=data.providers.some(x=>x.models.some(m=>m.reported));
  const head=el('span');head.append(el('strong',p.name+' '),pill(workerProviderKind(p.kind).label,'neutral'));
  if(!p.enabled)head.append(el('span',' '),pill('off','warn'));
  info.append(head);
  info.append(el('small','Models: '+(p.models.map(m=>m.name+' ('+m.id+')'+(p.enabled&&anyReported&&!m.reported?', no worker has it yet':'')).join('; ')||'none')));
  if(p.base_url)info.append(el('small','Address: '+p.base_url+(p.allow_local?' (on your own network)':'')));
  info.append(el('small','Key: '+p.key.text));
  if(p.uses.length)info.append(el('small','In use: it is '+workerProviderAnd(p.uses)+'.'));
  const actions=el('div',undefined,'row-actions');
  actions.append(workerProviderButton(p.builtin||p.kind!=='openai'?'Rename':'Edit','',async b=>workerProviderEdit(p,b)));
  actions.append(workerProviderButton(p.enabled?'Turn off':'Turn on','',async()=>{
    workerProvidersSet(await api('worker_provider_save',workerProviderSaveArgs(p,{enabled:!p.enabled})));
    notice(p.name+(p.enabled?' is off: its models are no longer offered.':' is on.'));
  }));
  actions.append(workerProviderButton('Remove','danger',async b=>workerProviderRemove(p,b)));
  row.append(info,actions);
  return row;
}
function workerProvidersFill(){
  const data=WORKER_PROVIDERS.data,list=$('worker-providers-list');if(!data||!list)return;
  list.replaceChildren(...data.providers.map(workerProviderRow));
  if(!data.providers.length)list.append(el('p','No providers yet. Add one to give Docker workers a model to run on: an endpoint you have a key for, a model server on your own network, or Codex or Claude Code on your own plan.','muted small-note'));
  const add=$('worker-providers-add');
  if(add)add.disabled=data.providers.length>=data.limits.providers;
}
function workerProvidersSet(data){
  WORKER_PROVIDERS.data=data;workerProvidersFill();
  // the Docker worker settings pick from this list: fill their choices again
  if(typeof fillEnvironment==='function'&&(typeof portalMay!=='function'||portalMay('environment_defaults')))
    api('environment_defaults').then(policy=>fillEnvironment(policy,false)).catch(()=>{});
}
/* ---- adding and changing one ---- */
function workerProviderModelRow(m,limits){
  const row=el('div',undefined,'wp-model');
  const field=(label,input)=>{const l=el('label',label);l.append(input);return l};
  const id=el('input');id.className='wp-upstream';id.maxLength=100;id.placeholder='model-name';id.value=m&&m.upstream||'';id.autocomplete='off';id.spellcheck=false;
  const name=el('input');name.className='wp-name';name.maxLength=60;name.placeholder='The same as the model id';name.value=m&&m.name&&m.name!==m.upstream?m.name:'';
  const number=(cls,value,range)=>{const n=el('input');n.type='number';n.className=cls;n.min=range[0];n.max=range[1];n.step=1;n.placeholder=String(range[2]);n.value=value&&value!==range[2]?String(value):'';return n};
  const context=number('wp-context',m&&m.context,limits.context),output=number('wp-output',m&&m.output,limits.output);
  const drop=el('button','Remove this model','sm');drop.type='button';
  drop.onclick=()=>{const box=row.parentNode;row.remove();if(box&&!box.querySelector('.wp-model'))box.append(workerProviderModelRow(null,limits))};
  row.append(field('Model id, as the endpoint names it',id),field('Name to show (optional)',name),field('Context window in tokens (optional)',context),
    field('Longest answer in tokens (optional)',output),drop);
  return row;
}
function workerProviderRead(form){
  // The form's fields ({kind, name, base_url, allow_local, key_name, models}) as worker_provider_save takes them. Throws an Error with a
  // plain sentence when something is missing.
  const kind=form.kind.value,name=form.name.value.trim(),p=WORKER_PROVIDERS.editing;
  if(!kind)throw Error('Choose what kind of provider this is.');
  if(!name)throw Error('Give the provider a name.');
  const args={name,enabled:p?p.enabled:true};
  if(p)args.id=p.id;else args.kind=kind;
  if(kind!=='openai'||(p&&p.builtin))return args;
  args.base_url=form.base_url.value.trim();args.allow_local=form.allow_local.checked;args.key_name=form.key_name.value.trim();
  if(!args.base_url)throw Error('Give the endpoint\'s base address, such as https://api.example.com/v1.');
  if(/\s/.test(args.key_name)||args.key_name.length>64)throw Error('The key file is a name such as EXAMPLE_API_KEY, not the key itself. Add the key under Key files.');
  args.models=[];
  for(const row of form.models.querySelectorAll('.wp-model')){
    const upstream=row.querySelector('.wp-upstream').value.trim();if(!upstream)continue;
    const model={upstream},shown=row.querySelector('.wp-name').value.trim();
    if(shown)model.name=shown;
    for(const [cls,key] of [['wp-context','context'],['wp-output','output']]){
      const raw=row.querySelector('.'+cls).value;if(raw==='')continue;
      const n=Number(raw);if(!Number.isInteger(n))throw Error('The token limits are whole numbers.');
      model[key]=n;
    }
    args.models.push(model);
  }
  if(!args.models.length)throw Error('Name at least one model the endpoint offers.');
  return args;
}
function workerProviderClose(){
  const box=$('worker-provider-editor'),back=WORKER_PROVIDERS.opener;
  if(box){box.replaceChildren();box.hidden=true}
  WORKER_PROVIDERS.editing=null;WORKER_PROVIDERS.opener=null;
  const add=$('worker-providers-add');
  if(add)add.hidden=false;   // hub 1.227.0: it was put away while the form was open
  (back&&back.isConnected?back:add)?.focus();   // the row was drawn again after a save: its button is gone, so Add takes the focus
}
/* Show a form (add, change, rename or remove) in the box under the list. While it is open the Add a provider button is put away (hub
   1.227.0): the form has its own heading and its own Cancel, and one form is open at a time. workerProviderClose brings the button back. */
function workerProviderShow(box,form){
  const add=$('worker-providers-add');
  box.replaceChildren(form);box.hidden=false;
  if(add)add.hidden=true;
}
function workerProviderEdit(p,opener){
  const data=WORKER_PROVIDERS.data,box=$('worker-provider-editor');if(!data||!box)return;
  WORKER_PROVIDERS.editing=p||null;WORKER_PROVIDERS.opener=opener||null;
  const form=el('form',undefined,'wp-form');form.noValidate=true;
  const field=(label,input)=>{const l=el('label',label);l.append(input);return l};
  const fixed=p&&(p.builtin||p.kind!=='openai');
  form.append(el('h4',p?(fixed?'Rename '+p.name:'Change '+p.name):'Add a provider'));
  const kind=el('select');kind.id='worker-provider-kind';
  if(p){kind.append(new Option(workerProviderKind(p.kind).label,p.kind));kind.value=p.kind}
  else{kind.append(new Option('Choose a kind',''));for(const k of data.kinds)if(k.add)kind.append(new Option(k.label,k.id));kind.value=''}   // no kind is chosen for you
  kind.disabled=!!p;
  const name=el('input');name.id='worker-provider-name';name.maxLength=60;name.value=p?p.name:'';name.autocomplete='off';
  const note=el('p','','muted small-note');
  const more=el('div');
  const baseUrl=el('input');baseUrl.id='worker-provider-url';baseUrl.type='url';baseUrl.maxLength=2000;baseUrl.placeholder='https://api.example.com/v1';baseUrl.value=p&&p.base_url||'';baseUrl.autocomplete='off';baseUrl.spellcheck=false;
  const local=el('input');local.type='checkbox';local.id='worker-provider-local';local.checked=!!(p&&p.allow_local);
  const localLine=el('label',undefined,'inline');localLine.append(local,' The model server is on my own network (plain http and private addresses are then allowed)');
  const keyName=el('input');keyName.id='worker-provider-key';keyName.maxLength=64;keyName.placeholder='EXAMPLE_API_KEY';keyName.value=p&&p.key_name||'';keyName.autocomplete='off';keyName.spellcheck=false;
  const keyHelp=el('p','The name of a key file, never the key itself. Add the key under OpenCode for board workers, Key files (it is kept sealed and given to a worker only for the board work it holds), or keep it on the worker computer with aihub.py secrets set and the same name. Leave this empty when the endpoint needs no key.','muted small-note');
  const held=(data.key_files||[]).filter(n=>n!=='CODEX_AUTH_JSON'&&n!=='CLAUDE_CODE_OAUTH_TOKEN');
  if(held.length)keyHelp.append(' Key files on the hub now: '+held.join(', ')+'.');
  const models=el('div',undefined,'wp-models');
  for(const m of (p&&!fixed?p.models:[null]))models.append(workerProviderModelRow(m,data.limits));
  const addModel=el('button','Add another model','sm');addModel.type='button';
  addModel.onclick=()=>{
    if(models.querySelectorAll('.wp-model').length>=data.limits.models){notice(`A provider lists up to ${data.limits.models} models.`,true);return}
    const row=workerProviderModelRow(null,data.limits);models.append(row);row.querySelector('.wp-upstream').focus();
  };
  more.append(field('Base address',baseUrl),el('p','The address of the API, as the provider documents it (it usually ends in /v1). Workers call it from the task\'s own gateway container; the hub never does.','muted small-note'),
    localLine,field('Key file',keyName),keyHelp,el('h4','Models'),
    el('p','The model ids the endpoint uses. Workers see each one as the provider\'s short name, a slash and the model id.','muted small-note'),models,addModel);
  const show=()=>{
    const k=workerProviderKind(kind.value);
    more.hidden=fixed||kind.value!=='openai';
    note.textContent=kind.value&&kind.value!=='openai'?k.note:(p&&p.builtin?'This provider\'s models and address are set up on the worker computer, as before. Only its name changes here.':'');
    note.hidden=!note.textContent;
  };
  kind.onchange=show;
  const save=el('button',p?'Save changes':'Add this provider','primary');save.type='submit';
  const cancel=el('button','Cancel');cancel.type='button';cancel.onclick=workerProviderClose;
  const buttons=el('div',undefined,'actions start');buttons.append(save,cancel);
  form.append(field('Kind',kind),note,field('Name',name),more,buttons);
  const fields={kind,name,base_url:baseUrl,allow_local:local,key_name:keyName,models};   // not on the form itself: form.name is the form's own
  form.onsubmit=busyHandler(save,async()=>{
    const args=workerProviderRead(fields),was=WORKER_PROVIDERS.editing;
    const got=await api('worker_provider_save',args);
    workerProvidersSet(got);workerProviderClose();   // the list first: a changed row's button is gone by now, so Add takes the focus (hub 1.227.0)
    notice(was?args.name+' saved.':args.name+' added. Pick its models in the Docker worker settings above.');
  });
  show();
  workerProviderShow(box,form);
  (p?name:kind).focus();
  if(typeof box.scrollIntoView==='function')box.scrollIntoView({block:'nearest'});
}
/* ---- removing one ---- */
function workerProviderOthers(p){
  // The models of the other providers that are on, to use instead: [[id, label]...].
  const out=[];
  for(const x of WORKER_PROVIDERS.data.providers)if(x.id!==p.id&&x.enabled)for(const m of x.models)out.push([m.id,x.name+': '+m.name]);
  return out;
}
async function workerProviderRemove(p,opener){
  const box=$('worker-provider-editor');
  if(!p.enabled||!p.uses.length){
    if(!await askYesNo({title:`Remove ${p.name} from the list?`,text:'Its models are no longer offered. Work already running keeps it.',yes:'Remove provider',danger:true}))return;
    workerProvidersSet(await api('worker_provider_remove',{id:p.id}));
    notice(p.name+' removed.');
    return;
  }
  // In use: say where, and offer to move the settings to another model in the same step.
  WORKER_PROVIDERS.editing=null;WORKER_PROVIDERS.opener=opener||null;
  const form=el('form',undefined,'wp-form');
  form.append(el('h4','Remove '+p.name),el('p',`${p.name} is in use: it is ${workerProviderAnd(p.uses)}.`,'small-note'));
  const worker=p.uses.some(u=>u.startsWith('the board worker')),others=workerProviderOthers(p);
  const cancel=el('button','Cancel');cancel.type='button';cancel.onclick=workerProviderClose;
  const buttons=el('div',undefined,'actions start');
  if(worker)form.append(el('p','Change that board worker first (Board, Sub agents): it names one of this provider\'s models.','muted small-note'));
  else if(!others.length)form.append(el('p','There is no other provider to use instead. Add one first, or pick other models in the Docker worker settings above.','muted small-note'));
  else{
    const pick=el('select');pick.id='worker-provider-instead';for(const [id,label] of others)pick.append(new Option(label,id));
    const l=el('label','Use this model instead');l.append(pick);
    form.append(l,el('p','The medium and small model move to it where they were this provider\'s, and this provider\'s steps leave the fallback chain.','muted small-note'));
    const go=el('button','Remove and use that model','danger');go.type='submit';buttons.append(go);
    form.onsubmit=busyHandler(go,async()=>{
      const got=await api('worker_provider_remove',{id:p.id,replace_with:pick.value});
      workerProvidersSet(got);workerProviderClose();notice(p.name+' removed.');
    });
  }
  buttons.append(cancel);form.append(buttons);
  workerProviderShow(box,form);
  (form.querySelector('select')||cancel).focus();
  if(typeof box.scrollIntoView==='function')box.scrollIntoView({block:'nearest'});
}
/* ---- Settings, Infrastructure, Model providers for Docker workers ---- */
function workerProvidersBuild(){
  if($('settings-worker-providers')||!$('settings-pane-infrastructure')||typeof settingsPanel!=='function')return null;
  const p=settingsPanel('infrastructure','settings-worker-providers','Model providers for Docker workers','The providers whose models OpenCode workers run on. Each has a name, a kind, its models and a key file. A key is never typed here: it goes in a key file, or stays on the worker computer.');
  p.hidden=true;
  const list=el('div',undefined,'rows');list.id='worker-providers-list';
  const add=el('button','Add a provider','primary sm');add.type='button';add.id='worker-providers-add';add.onclick=()=>workerProviderEdit(null,add);
  const editor=el('div');editor.id='worker-provider-editor';editor.hidden=true;
  const need=el('p','Models of a provider you add here need AI Hub client 1.89 or newer and the current worker files on each Docker worker computer; computers that update themselves get both.','muted small-note');
  p.append(list,add,editor,need);
  return p;
}
async function workerProvidersLoad(){
  if(!workerProvidersBuild()&&!$('settings-worker-providers'))return;
  const p=$('settings-worker-providers');
  if(typeof portalMay==='function'&&!portalMay('worker_providers_get')){p.hidden=true;return}
  const data=await api('worker_providers_get').catch(()=>null);   // an older hub has no list: the panel stays hidden
  p.hidden=!data;
  if(!data)return;
  WORKER_PROVIDERS.data=data;workerProvidersFill();
}
