/* Setup guide (static/setup-guide.html, hub 1.94.0; the server side is hubweb/setup_guide.py). Shows each choice a new hub starts with: what it
   is now, why it matters and the other choices. A choice calls the setting's own portal operation (the server names it), so each keeps its own
   checks and fresh sign-in; then the guide notes the step as changed. "Keep as is" and "Skip for now" only note the answer. Nothing changes
   unless the owner presses a choice. Classic script, no inline code (strict CSP); every text from the server goes in with textContent. */
(()=>{
const $=id=>document.getElementById(id);
const el=(tag,text,cls)=>{const n=document.createElement(tag);if(text!=null)n.textContent=text;if(cls)n.className=cls;return n};
const note=(t,bad)=>{const n=$('note');n.textContent=t;n.className=t?(bad?'err':'ok'):''};
let where=location.hash.slice(1);
const back=()=>encodeURIComponent(location.pathname+(where?'#'+where:''));
const safeUrl=u=>{
 if(typeof u!=='string'||!u)return '';
 try{const p=new URL(u,location.href);if(p.origin===location.origin&&(p.protocol==='http:'||p.protocol==='https:'))return p.pathname+p.search}catch(e){}
 return '';
};
const signinUrl=(stepup,url)=>{
 const u=stepup?safeUrl(url):'';
 if(u)return u+(u.includes('?')?'&':'?')+'next='+back();
 return '../oauth/portal?'+(stepup?'stepup=1&':'')+'next='+back();
};
function stepupBanner(on,url){$('stepup-link').href=signinUrl(true,url);$('stepup').hidden=!on;if(on)$('stepup').scrollIntoView({block:'nearest'})}
async function api(op,args={}){
 const r=await fetch('../api/rpc',{method:'POST',headers:{'Content-Type':'application/json','X-AI-Request':'1'},body:JSON.stringify({op,args})});
 const d=await r.json().catch(()=>({}));
 if(r.status===401&&d.error==='Authentication required'){sessionEnded(signinUrl(false));throw Error('Sign in to continue, then try again.')}   // 1.231.0: in a window of its own, so what you typed stays (static/js/reauth.js)
 if((r.ok||d.stepup)&&typeof reauthOk==='function')reauthOk();
 if(r.status===403&&d.stepup){stepupBanner(true,d.url);throw Error('Confirm it is you first (the button at the top), then try again.')}
 if(!r.ok)throw Error(d.error||'Request failed');
 return d;
}
const run=(f,section)=>async e=>{
 if(e&&e.preventDefault)e.preventDefault();
 const btn=e?(e.submitter||(e.currentTarget&&e.currentTarget.tagName==='BUTTON'?e.currentTarget:null)):null;
 if(section)where=section;
 if(btn){btn.disabled=true;btn.setAttribute('aria-busy','true')}
 try{note('');await f()}catch(x){note(x.message||String(x),true)}
 finally{if(btn){btn.disabled=false;btn.removeAttribute('aria-busy')}}
};
const MARK={kept:['Kept','pill-success'],changed:['Changed','pill-info'],skipped:['Skipped','pill-neutral']};
// Only portal pages and this folder's pages: the server names them, but a link is checked here too.
const safeLink=h=>typeof h==='string'&&/^(\.\.\/(#[\w\/-]*)?|[\w-]+\.html(#[\w-]*)?)$/.test(h);

async function call(c){
 let r=await api(c.op,c.args||{});
 if(c.op==='hub_mode_set'&&r&&r.changed===false&&r.confirm){   // going back to one person turns other people's keys off: ask first
  if(!await askYesNo({title:'Make this a one-person hub?',text:r.confirm.replace(/: switch again with confirm=true$/,'.')+' Switch anyway?',yes:'Switch anyway',danger:true}))throw Error('Nothing changed.');
  r=await api(c.op,Object.assign({},c.args,{confirm:true}));
 }
 return r;
}
async function mark(step,m){await api('setup_guide_mark',{step,mark:m})}
async function choose(step,ch){
 if(ch.current){await mark(step.id,'kept');note('Kept: '+step.title+'.');return load()}
 if(ch.confirm&&!await askYesNo({title:step.title,text:ch.confirm,yes:'Change it'}))return;
 for(const c of ch.apply)await call(c);
 await mark(step.id,'changed');note('Changed: '+step.title+' is now "'+ch.label+'".');
 await load();
}

function stepPanel(s,i,total){
 const p=el('section',null,'panel');p.id='step-'+s.id;p.setAttribute('aria-labelledby','sg-h-'+s.id);
 p.append(el('span','STEP '+(i+1)+' OF '+total+(s.team?' · TEAM':''),'eyebrow'));
 const head=el('div',null,'sg-head'),h=el('h2',s.title);h.id='sg-h-'+s.id;head.append(h);
 if(s.mark&&MARK[s.mark])head.append(el('span',MARK[s.mark][0],'pill '+MARK[s.mark][1]));
 p.append(head,el('p',s.why,'muted'));
 if(s.now.length){const dl=el('dl',null,'sg-now');for(const [k,v] of s.now)dl.append(el('dt',k),el('dd',v));p.append(dl)}
 for(const n of s.notes)p.append(el('p',n,'banner banner-warn'));
 if(s.field){
  const f=s.field,form=el('form',null,'ls-add sg-field'),lab=el('label',f.label),inp=el('input');
  inp.maxLength=f.max||80;inp.value=f.value||'';inp.autocomplete='off';inp.spellcheck=false;lab.append(inp);
  const b=el('button','Save','primary');b.type='submit';form.append(lab,b);
  form.onsubmit=run(async()=>{
   const v=inp.value.trim();
   if(v===(f.value||'')){await mark(s.id,'kept');note('Kept: '+s.title+'.')}
   else{await api(f.op,{[f.arg]:v});await mark(s.id,'changed');note('Saved: '+s.title+'.')}
   await load();
  },'step-'+s.id);
  p.append(form);
 }
 if(s.choices.length){
  const rows=el('div',null,'rows sg-choices');
  for(const ch of s.choices){
   const r=el('div',null,'token-row'),info=el('div',null,'row-info'),title=el('div',null,'row-title'),acts=el('div',null,'row-actions');
   title.append(el('strong',ch.label));if(ch.current)title.append(' ',el('span','Now','pill pill-success'));
   info.append(title);if(ch.text)info.append(el('small',ch.text));
   const b=el('button',ch.current?'Keep this':'Use this',ch.current?'':'primary');b.type='button';
   b.onclick=run(()=>choose(s,ch),'step-'+s.id);acts.append(b);r.append(info,acts);rows.append(r);
  }
  p.append(rows);
 }
 const links=s.links.filter(([,h])=>safeLink(h));
 if(links.length){const a=el('div',null,'actions start sg-links');for(const [t,h] of links){const l=el('a',t,'button ghost sm');l.href=h;a.append(l)}p.append(a)}
 const foot=el('div',null,'actions start sg-foot');
 if(!s.choices.some(c=>c.current)||!s.choices.length){const k=el('button','Keep as is','ghost');k.type='button';k.onclick=run(async()=>{await mark(s.id,'kept');await load()},'step-'+s.id);foot.append(k)}
 const sk=el('button','Skip for now','ghost');sk.type='button';sk.onclick=run(async()=>{await mark(s.id,'skipped');await load()},'step-'+s.id);foot.append(sk);
 p.append(foot);
 return p;
}

async function load(){
 const d=await api('setup_guide');
 $('sg-top-h').textContent=d.mode==='multi'?'A hub for a team':'A hub for one person';
 const left=d.total-d.looked;
 $('sg-top-text').textContent=(d.state==='done'?'You finished the guide. ':'')+'You have looked at '+d.looked+' of '+d.total+' steps'+(left&&d.state!=='done'?'; '+left+' to go.':'.')+(d.mode==='multi'?' Steps marked TEAM are for a hub with several people.':' Switch to a team in step 1 to see the team\'s steps.');
 $('sg-bar').className='w'+Math.round(d.looked/Math.max(d.total,1)*10)*10;
 $('sg-finish').hidden=d.state==='done';$('sg-again').hidden=d.state!=='done';
 const box=$('sg-steps');box.replaceChildren(...d.steps.map((s,i)=>stepPanel(s,i,d.steps.length)));
 if(where){const t=document.getElementById(where);if(t)t.scrollIntoView({block:'start'});where=''}
}
$('sg-finish').onclick=run(async()=>{await api('setup_guide_finish',{state:'done'});note('Done. The front page no longer offers the guide; it stays in Settings, General.');await load()});
$('sg-again').onclick=run(async()=>{await api('setup_guide_finish',{state:'open'});note('The front page offers the guide again.');await load()});
api('hub_identity').then(i=>{if(i&&i.name)document.title='Setup guide · '+i.name}).catch(()=>{});
run(load)();
if(typeof reauth==='object')reauth.back=()=>{if(!$('sg-steps').children.length)run(load)()};   // 1.231.0: signed in again before anything was drawn
})();
