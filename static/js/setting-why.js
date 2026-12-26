/* Why a setting has its value (hub 1.208.0; UX-21 in docs/orchestration-roadmap.md).
   seOpen(setting, projectId) opens a pop-up for a project's spending caps (budget), its workers' internet access (network) or what runs by
   itself (automation), from setting_effective: what holds now, each setting that contributes and which one decides, conflicts, who may
   change it (and, for someone who may not, who to ask), the work it affects, and what a reset would leave (Preview reset; Reset to default
   for automation and internet, after checking nothing changed meanwhile).
   It also keeps the Automation and Internet forms from saving over a change they have not seen: when one was opened, the setting's version
   is noted; before its save, the version is read again, and a different one stops the save with the reason, leaving what you typed in place.
   It is reachable from a project's Tools (Why a setting wins) and from Settings' plain requests (spending, internet, automation).
   Every top-level name here starts with se. Nothing here uses innerHTML. */
const SE_NAMES={budget:'Spending caps',network:'Internet for Docker workers',automation:'What runs by itself'};
const seSeen=new Map();   // project|setting -> the version a form was opened with
function seVal(v){
  if(Array.isArray(v))return v.map(x=>x.action+': '+(x.allowed?'allowed':'not now')+(x.why&&!x.allowed?' ('+x.why+')':'')).join('; ');
  if(v&&typeof v==='object')return Object.entries(v).map(([k,x])=>k+': '+x).join('; ');
  return String(v??'');
}
function seDialog(){
  let d=$('se-dialog');if(d)return d;
  d=el('dialog',undefined,'wide');d.id='se-dialog';d.setAttribute('aria-labelledby','se-title');document.body.append(d);return d;
}
async function seOpen(setting,projectId){
  const d=seDialog();
  const got=await api('setting_effective',{project_id:projectId,setting});
  const name=(typeof projects!=='undefined'&&Array.isArray(projects)&&projects.find(p=>p.id===projectId)||{}).name||projectId;
  const h=el('h2',SE_NAMES[setting]+' · '+name);h.id='se-title';const head=el('div',undefined,'dialog-head');head.append(h);
  const body=el('div',undefined,'dialog-body se-body');
  const part=(title,...n)=>{const s=el('section');s.append(el('h3',title),...n);body.append(s)};
  part('What holds now',el('p',seVal(got.value)));
  const t=el('table',undefined,'rv-pair-table'),hr=el('tr');for(const x of ['Setting','Value','Decides'])hr.append(el('th',x));t.append(hr);
  for(const s of got.sources||[]){
    const val=s.value!==undefined?s.value:[s.hub!=null?'hub '+s.hub:'',s.project!=null?'project '+s.project:''].filter(Boolean).join(', ')+(s.holds!=null?' → '+s.holds:'');
    const tr=el('tr');tr.append(el('td',s.name),el('td',String(val)),el('td',s.wins===true||s.wins==='hub'||s.wins==='project'?(typeof s.wins==='string'?'yes (the '+s.wins+'\'s)':'yes'):'no'));t.append(tr);
  }
  part('Where it comes from',(got.sources||[]).length?t:el('p','Nothing is set: the default holds.','muted'));
  if((got.conflicts||[]).length){const u=el('ul',undefined,'bv-list');for(const c of got.conflicts)u.append(el('li',c));part('Settings that do not take effect',u)}
  const may=typeof portalMay!=='function'||portalMay(setting==='network'?'project_egress_set':setting==='automation'?'control_set':'setup_route_rules_set');
  part('Who can change it',el('p',got.who_changes||''),...(may?[]:[el('p','You cannot change this yourself. Ask one of the people named above; they can open the same place.','note small-note')]));
  const aff=el('ul',undefined,'bv-list');for(const a of (got.affected||[]).slice(0,10))aff.append(el('li',a.title+': '+(a.how||a.status)));
  part('Work it affects',(got.affected||[]).length?aff:el('p','No waiting or running work of this project.','muted'));
  const resetOut=el('p','','muted');
  const preview=el('button','Preview reset','sm');preview.type='button';preview.onclick=()=>{resetOut.textContent='After a reset: '+seVal(got.reset)+'. Nothing has changed yet.'};
  const resets=el('div',undefined,'actions start');resets.append(preview);
  if(may&&setting!=='budget'){
    const r=el('button','Reset to default','danger sm');r.type='button';
    r.onclick=run(async()=>{
      const now=await api('setting_effective',{project_id:projectId,setting});
      if(now.version!==got.version){resetOut.textContent='This setting changed since you opened it, so nothing was reset. Read the new value: it is shown now.';return seOpen(setting,projectId)}
      if(!await askYesNo({title:'Reset '+SE_NAMES[setting].toLowerCase()+' of '+name+'?',text:'After it: '+seVal(got.reset)+'.',yes:'Reset to default',danger:true}))return;
      if(setting==='network')await api('project_egress_set',{project_id:projectId,enabled:false});
      else await api('control_set',{project_id:projectId,policy:{actions:{hand_out:true,merge:true,deploy:true},window:null,spending:{spend_day:0,spend_month:0},stop:{failures_in_row:0,unknown_cost_usd:0,failed_deploy:false}}});
      notice('Reset. '+SE_NAMES[setting]+' of '+name+' is back to the default.');await seOpen(setting,projectId);
    });
    resets.append(r);
  }
  part('Reset',resets,resetOut);
  const close=el('button','Close');close.type='button';close.onclick=()=>d.close();
  const acts=el('div',undefined,'actions');acts.append(close);
  d.replaceChildren(head,body,acts);if(!d.open)(typeof openDialog==='function'?openDialog(d):d.showModal());
  return got;
}
// The Tools entry: one button per setting.
function seTool(out,projectId){
  const row=el('div',undefined,'actions start');
  for(const k of Object.keys(SE_NAMES)){const b=el('button',SE_NAMES[k]);b.type='button';b.onclick=run(()=>seOpen(k,projectId));row.append(b)}
  out.replaceChildren(el('p','Pick a setting to see what holds now for this project, where it comes from, who can change it and what a reset would leave.','muted'),row);
}
// The stale-save guard for the Automation and Internet forms (pure on its inputs: exported for the node test).
async function seGuard(op,args,call){
  const map={control_set:'automation',project_egress_set:'network'},setting=map[op];
  if(!setting||!args||!args.project_id)return call();
  const key=args.project_id+'|'+setting,seen=seSeen.get(key);
  if(seen){
    let now=null;try{now=(await call.read({project_id:args.project_id,setting})).version}catch(e){now=null}
    if(now&&now!==seen)throw Error('This setting changed since you opened it, so your change was not saved. What you typed is still here: compare with the new value (open it again) before saving.');
  }
  const out=await call();
  try{seSeen.set(key,(await call.read({project_id:args.project_id,setting})).version)}catch(e){}
  return out;
}
{
  const f=typeof api==='function'?api:null;
  if(f&&!f.seWrapped&&typeof window!=='undefined'){
    const read=a=>f('setting_effective',a);
    const wrapped=async function(op,args,signal){
      if(op==='control_set'||op==='project_egress_set'){const call=()=>f(op,args,signal);call.read=read;return seGuard(op,args,call)}
      const out=await f(op,args,signal);
      try{   // a form opened: note the version it shows
        if((op==='control_pause'||op==='control_resume')&&args&&args.project_id&&seSeen.has(args.project_id+'|automation'))read({project_id:args.project_id,setting:'automation'}).then(v=>seSeen.set(args.project_id+'|automation',v.version),()=>{});
        if(typeof portalMay==='function'&&!portalMay('setting_effective'))return out;
        if(op==='control_get'&&args&&args.project_id)read({project_id:args.project_id,setting:'automation'}).then(v=>seSeen.set(args.project_id+'|automation',v.version),()=>{});
        if(op==='get_project'&&args&&args.project_id&&out&&out.environment&&out.environment.egress)read({project_id:args.project_id,setting:'network'}).then(v=>seSeen.set(args.project_id+'|network',v.version),()=>{});
      }catch(e){}
      return out;
    };
    for(const k of Object.keys(f))wrapped[k]=f[k];
    wrapped.seWrapped=true;window.api=wrapped;
  }
}
