/* A person's own page (team sign-in, hub 1.44.0): who they are, their projects (read only here), their Claude app, their keys, and what waits
   for their yes. Calls /api/rpc with the session cookie the sign-in set; the hub runs each call as this person (hubweb/sso_ops.py PERSON).
   Standalone: the owner's portal scripts are not loaded here. Everything shown that people or agents wrote is set as text, never as HTML. */
'use strict';
const $=id=>document.getElementById(id);
function el(tag,text,cls){const n=document.createElement(tag);if(text!==undefined)n.textContent=text;if(cls)n.className=cls;return n}
function notice(text,bad){if(bad&&reauthQuiet(text))return;const n=el('div',text,'toast'+(bad?' error':''));$('me-notice').append(n);setTimeout(()=>n.remove(),bad?9000:5000)}
function when(t){return t?fmtDateTime(t):'never'}   // hub 1.217.0: static/js/display.js, with this person's display choices
async function api(op,args={}){
  const r=await fetch('api/rpc',{method:'POST',headers:{'Content-Type':'application/json','X-AI-Request':'1'},body:JSON.stringify({op,args})});
  const data=await r.json().catch(()=>({}));
  if(r.status===401){sessionEnded('oauth/portal?next='+encodeURIComponent(location.pathname+location.hash));throw reauthError()}   // static/js/reauth.js
  if(r.ok||data.stepup)reauthOk();
  if(r.status===403&&data.stepup){stepUp(data.url);throw Error('Confirm it is you, then try again.')}
  if(!r.ok)throw Error(data.error||'Request failed');
  return data;
}
function act(btn,fn){return async e=>{if(e)e.preventDefault();if(btn)btn.disabled=true;try{await fn()}catch(x){notice(x.message,true)}finally{if(btn)btn.disabled=false}}}
function row(title,sub,...actions){
  const r=el('div',undefined,'token-row'),info=el('span',undefined,'row-info');info.append(el('strong',title));if(sub)info.append(el('small',sub,'muted'));
  const a=el('span',undefined,'row-actions');a.append(...actions);r.append(info,a);return r;
}
function button(text,cls,fn){const b=el('button',text,'sm'+(cls?' '+cls:''));b.type='button';b.onclick=act(b,fn);return b}
let me=null;
reauth.back=()=>{if(!me)load()};   // 1.231.0: signed in again before anything was drawn
async function load(){
  try{me=await api('me_info')}
  catch(x){
    if(/team sign-in/.test(x.message)){location.replace('./');return}   // the owner opened this page: their portal is the main page
    notice(x.message,true);return;
  }
  document.title='Your page · '+me.hub;$('me-hub').textContent=me.hub;$('me-name').textContent=me.name;
  ownLogo(me.branding);
  const via=me.identities.map(i=>i.name+(i.email?' ('+i.email+')':'')).join(', ');
  $('me-role').textContent=`${me.role[0].toUpperCase()+me.role.slice(1)} on this hub`+(via?' · signed in with '+via:'');
  $('me-mcp').textContent=me.app.mcp;
  appLeft(me.app.window_left);
  await projects();await keys();await approvals();
}
function ownLogo(b){   // the owner's own logo, or their icon, above the hub's name, and their icon in the tab (hub 1.50.0)
  if(!b)return;
  const v='?v='+encodeURIComponent(b.version);
  for(const l of document.querySelectorAll('link[rel=icon],link[rel=apple-touch-icon]')){const h=l.getAttribute('href')||'';if(h.includes('oauth/assets/'))l.setAttribute('href',h.split('?')[0]+v)}
  if(!(b.logo||b.icon)||$('me-logo'))return;
  const img=document.createElement('img');img.id='me-logo';img.className='me-logo'+(b.logo?'':' square');img.alt=b.show_name?'':me.hub;
  img.src='oauth/assets/'+(b.logo?'logo.png':'apple-touch-icon.png')+v;$('me-hub').before(img);
  $('me-hub').hidden=!b.show_name;
}
async function projects(){
  const box=$('me-projects'),list=await api('list_projects');
  const roles=Object.fromEntries(me.projects.map(p=>[p.project,p.effective]));
  const rows=list.filter(p=>!p.archived).map(p=>row(p.name,[roles[p.id]||'',p.revision?'revision '+p.revision:'empty',p.description||''].filter(Boolean).join(' · '),button('Open','',()=>openProject(p))));
  box.replaceChildren(...(rows.length?rows:[el('p','You are not in any project yet. Ask the hub\'s owner or a project\'s maintainer to add you.','muted small-note')]));
}
async function openProject(p){
  const box=$('me-project'),info=await api('get_project',{project_id:p.id,history_limit:5});
  const head=el('h3',p.name),files=el('div',undefined,'me-files'),view=el('pre');view.hidden=true;
  const names=Object.keys(info.manifest||{}).sort();
  for(const name of names.slice(0,300)){
    const b=el('button',name,'sm ghost');b.type='button';
    b.onclick=act(b,async()=>{const f=await api('read_file',{project_id:p.id,path:name,include_base64:false,line_count:400});view.hidden=false;view.textContent=typeof f.text==='string'?f.text:'(not a text file)'});
    files.append(b);
  }
  if(names.length>300)files.append(el('p',`And ${names.length-300} more files: use your Claude app or a computer to read them.`,'muted small-note'));
  const hist=el('div',undefined,'rows');
  for(const h of info.history||[])hist.append(row('Revision '+h.revision,[when(h.created),h.metadata&&h.metadata.summary||''].filter(Boolean).join(' · ')));
  const close=button('Close','ghost',()=>{box.hidden=true;box.replaceChildren()});
  box.replaceChildren(head,...renameTools(info,head),el('h4','Files'),names.length?files:el('p','No files yet.','muted small-note'),view,el('h4','Latest saves'),hist,close);box.hidden=false;
  box.scrollIntoView({block:'start'});
}
/* hub 1.218.0: a maintainer of the project changes its name and description here (project_rename; the hub checks the role). info: get_project's
   answer, which has the whole description (the list cuts it). Only what changed is sent; the project's id stays. */
function renameTools(info,head){
  if(!me.projects.some(x=>x.project===info.id&&x.effective==='maintainer'))return [];
  const form=el('form',undefined,'me-rename'),name=el('input'),desc=el('textarea'),ln=el('label','Name'),ld=el('label','Description');
  const open=el('button','Edit name and description','sm ghost'),save=el('button','Save','sm primary'),cancel=el('button','Cancel','sm ghost'),acts=el('div',undefined,'actions start');
  open.type=cancel.type='button';name.maxLength=120;name.required=true;desc.maxLength=10000;desc.rows=3;form.hidden=true;
  ln.append(name);ld.append(desc);acts.append(cancel,save);form.append(ln,ld,acts);
  open.onclick=()=>{name.value=info.name;desc.value=info.description||'';form.hidden=false;open.hidden=true;name.focus()};
  cancel.onclick=()=>{form.hidden=true;open.hidden=false;open.focus()};
  form.onsubmit=act(save,async()=>{
    const args={},n=name.value.trim();
    if(!n)throw Error('Give the project a name.');
    if(n!==info.name)args.name=n;
    if(desc.value!==(info.description||''))args.description=desc.value;
    if(Object.keys(args).length){
      const p=await api('project_rename',{project_id:info.id,...args});
      info.name=p.name;info.description=p.description;head.textContent=p.name;notice('Saved.');await projects();
    }
    form.hidden=true;open.hidden=false;open.focus();
  });
  return [open,form];
}
function keyBits(k){   // hub 1.51.0: where it was last used from, when to replace it (the owner's longest life) and its networks
  const day=t=>fmtDate(t);
  return [k.kind==='app'?'app':'computer',k.read_only?'read only':'',`last used ${when(k.last_used||k.last_seen)}`+(k.last_address?' from '+k.last_address:''),
    k.replace_state==='stopped'?'stopped: older than the hub allows':k.replace_by?(k.kind==='app'?'connect again by ':'replace by ')+day(k.replace_by):'',
    (k.networks||[]).length?'only from '+k.networks.join(', '):'',k.replaced?'being replaced':''].filter(Boolean).join(' · ');
}
async function keys(){
  const r=await api('me_keys'),box=$('me-keys');
  const rows=r.keys.map(k=>row(k.label,keyBits(k),...(k.kind==='app'||k.replaced?[]:[button('Replace key','',async()=>{
      if(!await askYesNo({title:`Make a new key for ${k.label}?`,text:'It keeps the same name and settings. Put it on that computer (aihub.py setup --paste); the old key stops ten minutes after the new one is first used, or in 7 days.',yes:'Make new key'}))return;
      const n=await api('me_key_rotate',{id:k.id,mode:'now'});$('me-new-key-value').textContent=n.token;$('me-new-key').hidden=false;notice('Key replaced. Copy the new key now.');await keys()})]),
    button('Revoke','danger-ghost',async()=>{if(!await askYesNo({title:`Revoke ${k.label}?`,text:'It stops working at once.',yes:k.kind==='app'?'Revoke app':'Revoke key',danger:true}))return;await api('me_key_revoke',{id:k.id});notice('Revoked.');await keys()})));
  const all=el('div',undefined,'actions start');   // with two or more: every one at once
  if(rows.length>1)rows.push(all);
  all.append(button('Revoke all my computers and apps','danger-ghost',async()=>{
    const p=await api('me_keys_revoke_all',{confirm:false});
    if(!await askYesNo({title:'Revoke all your keys and apps?',text:`Revoke all ${p.count} of your keys and apps at once (a lost laptop, a leaked key)?${p.warnings.length?'\n\n'+p.warnings.join('\n'):''}\n\nThey stop at once; you stay signed in here.`,yes:'Revoke all',danger:true}))return;
    const d=await api('me_keys_revoke_all',{confirm:true});notice(`Revoked ${d.revoked}.`);await keys()}));
  box.replaceChildren(...(rows.length?rows:[el('p','None yet.','muted small-note')]));
}
let leftTimer=0;
function appLeft(seconds){
  clearInterval(leftTimer);const out=$('me-app-left');let left=seconds||0;
  const tick=()=>{out.textContent=left>0?`Open for ${Math.floor(left/60)}:${String(left%60).padStart(2,'0')}`:'';left--;if(left<0)clearInterval(leftTimer)};
  tick();if(left>0)leftTimer=setInterval(tick,1000);
}
async function approvals(){
  const r=await api('me_approvals'),panel=$('me-approvals-panel');
  panel.hidden=!r.allowed;if(!r.allowed)return;
  const rows=[];
  for(const i of r.waiting){
    const content=i.kind==='skill'||i.kind==='memory'||i.kind==='change',shown=el('div',undefined,'me-change');shown.hidden=true;   // 1.243.0: in the order to read it (static/js/guided-review.js)
    const look=content?[button('Show changes','ghost',async()=>{   // 1.52.0: what a yes to a skill version or hub-wide memory change would change
      if(!shown.hidden){shown.hidden=true;return}
      const d=await api('me_review_diff',{id:i.id});
      const seen=(d.planted||[]).map(f=>el('p',`To look at: ${f.why} (${f.path?f.path+' ':''}line ${f.line})${f.excerpt?': '+f.excerpt:''}`,'note small-note'));
      if(d.files.length&&!(d.conflicts&&d.conflicts.length)&&typeof gvMount==='function'){
        const host=el('div');shown.replaceChildren(...seen,host);shown.hidden=false;
        if(await gvMount(host,{item:i.id},{ops:{guide:'me_review_guide',file:'me_review_file',mark:'me_review_mark'},args:{id:i.id},notes:false}).catch(()=>null))return;
      }
      shown.replaceChildren(...seen,el('pre',(d.conflicts&&d.conflicts.length?'It no longer applies to the latest revision: '+d.conflicts.map(x=>x.path+' ('+x.reason+')').join('; '):d.files.length?d.files.map(f=>f.diff+(f.truncated?'… diff cut here\n':'')).join('\n'):'Nothing would change: it matches what is there now.'),'me-diff'));
      shown.hidden=false;
    })]:[];
    rows.push(row(`${i.project_name}: ${i.what}`,[`asked by ${i.asked_by}`,when(i.at),i.summary||'',i.kind==='tracker'&&i.excerpt?'“'+i.excerpt+'”':'',i.kind==='tools'?(i.tools||[]).map(x=>x.name+': '+(x.reason||'no reason given')).join('; '):'',i.stale?'changed since it was proposed':'',i.checks?(i.checks.note||'checks '+i.checks.state):'',i.live_checks?i.live_checks.note:'',i.packages?i.packages.line:''].filter(Boolean).join(' · '),...look,
      ...(i.kind==='clash'?[Object.assign(el('a','Open the clash screen','button sm'),{href:'static/clashes.html?me=1#'+String(i.id).slice(6)})]:[]),   // 1.96.0: pick what to keep there first, then Approve lands it
      button('Approve','primary',async()=>{await api('me_approval_decide',{id:i.id,decision:'approve',revision:i.revision||0});notice('Approved.');await approvals()}),
      button('Decline','danger-ghost',async()=>{await api('me_approval_decide',{id:i.id,decision:'decline'});notice('Declined.');await approvals()})));
    if(content)rows.push(shown);
  }
  $('me-approvals').replaceChildren(...(rows.length?rows:[el('p','Nothing waits for you.','muted small-note')]));
}
$('me-signout').onclick=act($('me-signout'),async()=>{const r=await fetch('oauth/portal/logout',{method:'POST',headers:{'Content-Type':'application/json'},body:'{}'});const d=await r.json().catch(()=>({}));location.assign(d.redirect||'oauth/portal')});
$('me-mcp-copy').onclick=act(null,async()=>{await navigator.clipboard.writeText($('me-mcp').textContent);notice('Copied.')});
$('me-app-window').onclick=act($('me-app-window'),async()=>{const r=await api('me_app_window_open');appLeft(r.window_left);notice('A new app may connect for the next ten minutes. Add the connector in your app now.')});
$('me-code-form').onsubmit=act($('me-code-form').querySelector('button'),async()=>{
  const code=$('me-code').value.trim(),c=await api('me_device_lookup',{user_code:code});
  if(!await askYesNo({title:`Approve ${c.name||'this computer'} as yours?`,yes:'Approve computer'}))return;
  await api('me_device_approve',{user_code:code,name:$('me-code-name').value.trim(),mode:$('me-code-mode').value});
  $('me-code').value='';$('me-code-name').value='';notice('Approved: the computer gets its key in a moment.');setTimeout(()=>keys().catch(()=>{}),8000);
});
$('me-key-form').onsubmit=act($('me-key-form').querySelector('button'),async()=>{
  const r=await api('me_key_create',{label:$('me-key-label').value.trim()});
  $('me-new-key-value').textContent=r.token;$('me-new-key').hidden=false;$('me-key-label').value='';await keys();
});
$('me-new-key-copy').onclick=act(null,async()=>{await navigator.clipboard.writeText($('me-new-key-value').textContent);notice('Key copied.')});
load();
