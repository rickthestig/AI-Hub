/* Policy as code (hub 1.129.0, hubstore/policy_code.py, docs/policy-as-code.md). Settings, Security, Policy as code:
   - Export the hub's rules (access, approvals, guardrails, secret checks, retention, audit trail, signed saves, internet allow lists,
     detections, flight recorder) as one JSON file, or only some sections.
   - Check a file (pasted, opened from disk, or kept in a hub project): what it would change, warnings, and a dry run of what the new or
     changed rules would have held, refused or paused over recent days.
   - Load it (a fresh sign-in; every section is checked first and a failure puts every rule back), kept as a numbered version.
   What a file says is shown only as text. Every top-level name starts with policyCode or POLICY_CODE. */
const POLICY_CODE_SECTIONS=[['access','Access'],['approvals','Approvals'],['guardrails','Guardrails'],['secret_checks','Secret checks'],['retention','Retention'],
  ['audit_trail','Audit trail'],['provenance','Signed saves'],['internet','Internet allow lists'],['detections','Detections'],['flight_recorder','Flight recorder']];
const POLICY_CODE_NAMES=Object.fromEntries(POLICY_CODE_SECTIONS);
const POLICY_CODE_STATE={checked:null};
function policyCodeButton(text,cls,fn){const b=el('button',text,(cls||'')+' sm');b.type='button';b.onclick=busyHandler(b,fn);return b}
function policyCodeWhen(t){return t?fmtDateTime(t):''}   // hub 1.217.0: static/js/display.js
function policyCodeShort(v){
  if(v===undefined)return 'not set';
  let s=typeof v==='string'?v:JSON.stringify(v);
  if(s===undefined||s===null)s=String(v);
  return s.length>160?s.slice(0,157)+'...':s;
}
function policyCodeDownload(text,name){
  const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([text],{type:'application/json'}));a.download=name;
  document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(a.href),10000);
}
function policyCodeSource(){
  const text=$('policy-code-text').value.trim(),pid=$('policy-code-project').value.trim(),path=$('policy-code-path').value.trim();
  if(text)return {text};
  if(pid&&path){const r=$('policy-code-revision').value.trim();return {project_id:pid,path,...(r?{revision:Number(r)}:{})}}
  throw new Error('Paste a policy file, open one, or name a project and the path of a file kept there.');
}
function policyCodeChangeRow(s){
  const r=el('div',undefined,'token-row'),i=el('span',undefined,'row-info');
  i.append(el('strong',(POLICY_CODE_NAMES[s.section]||s.section)+': '),el('span',s.what));
  const b=el('p','','muted small-note');b.append(el('span','Now '),el('code',policyCodeShort(s.before)),el('span',' → '),el('code',policyCodeShort(s.after)));
  i.append(b);r.append(i);return r;
}
function policyCodeFinding(f){
  const r=el('div',undefined,'token-row'),i=el('span',undefined,'row-info');
  i.append(el('strong',f.count+' '),el('span',f.what));
  for(const e of f.examples||[]){
    const parts=Object.entries(e).filter(([,v])=>v!==''&&v!=null).map(([k,v])=>k==='at'?policyCodeWhen(v):k+' '+policyCodeShort(v));
    i.append(el('p',parts.join(' · '),'muted small-note'));
  }
  if(f.count>(f.examples||[]).length&&(f.examples||[]).length)i.append(el('p',`and ${f.count-f.examples.length} more`,'muted small-note'));
  r.append(i);return r;
}
function policyCodeResult(k){
  const box=$('policy-code-result');box.replaceChildren();
  POLICY_CODE_STATE.checked=k;
  const head=el('p','','small-note');
  head.append(el('strong',k.unchanged?'This file matches the hub\'s rules now: loading it changes nothing.':`${k.changes.length} ${k.changes.length===1?'setting':'settings'} would change.`));
  head.append(el('span',` Sections in the file: ${k.sections.map(s=>POLICY_CODE_NAMES[s]||s).join(', ')}. File SHA-256 `),el('code',k.sha256.slice(0,16)));
  box.append(head);
  if(k.warnings.length){box.append(el('h4','Warnings'));for(const w of k.warnings)box.append(el('p',(w.section?(POLICY_CODE_NAMES[w.section]||w.section)+': ':'')+w.text,'small-note'))}
  if(k.refused_sections.length)box.append(el('p','Your admin role may not load: '+k.refused_sections.map(s=>POLICY_CODE_NAMES[s]||s).join(', ')+'. An owner can.','error small-note'));
  if(k.changes.length){box.append(el('h4','What would change'));const l=el('div',undefined,'rows');l.append(...k.changes.map(policyCodeChangeRow));box.append(l)}
  const d=k.dry_run;
  if(!k.unchanged){
    box.append(el('h4',`Dry run: the last ${d.days} ${d.days===1?'day':'days'}`));
    box.append(el('p','Read: '+d.coverage+'.','muted small-note'));
    const hits=d.findings.filter(f=>f.count>0);
    if(hits.length){const l=el('div',undefined,'rows');l.append(...hits.map(policyCodeFinding));box.append(l)}
    else box.append(el('p','Nothing recorded in that time would have been held, refused or paused by the new rules'+(d.findings.length?` (checked: ${d.findings.map(f=>f.what).join('; ')})`:'')+'.','small-note'));
    if(d.from_now_on.length){box.append(el('h4','From now on'));for(const f of d.from_now_on)box.append(el('p',(POLICY_CODE_NAMES[f.section]||f.section)+': '+f.what,'muted small-note'))}
  }
  const may=portalMay('policy_apply');
  if(!k.unchanged&&may&&!k.refused_sections.length){
    const note=el('input');note.type='text';note.maxLength=300;note.placeholder='Why (kept with the version)';note.id='policy-code-note';
    const acts=el('div',undefined,'row-actions');
    acts.append(note,policyCodeButton('Load these rules','primary',async()=>{
      if(!await askYesNo({title:'Load this policy file?',text:`${k.changes.length} ${k.changes.length===1?'setting changes':'settings change'} at once; if one fails, every rule is put back. Loading needs a recent sign-in.`,yes:'Load these rules'}))return;
      const out=await api('policy_apply',{...policyCodeSource(),expect_sha256:k.sha256,note:note.value});
      notice(`Loaded as policy version ${out.version}: ${out.changed}.`);
      box.replaceChildren(el('p',`Loaded as version ${out.version}. Changed: ${out.changed}.`,'small-note'));
      POLICY_CODE_STATE.checked=null;await policyCodeVersions();
    }));
    box.append(acts);
  }else if(!k.unchanged&&!may)box.append(el('p','Only an owner or a security admin loads policy files.','muted small-note'));
}
async function policyCodeVersions(){
  const list=$('policy-code-versions');if(!list)return;
  const v=await api('policy_versions',{limit:20});
  list.replaceChildren();
  for(const x of v.versions){
    const r=el('div',undefined,'token-row'),i=el('span',undefined,'row-info');
    i.append(el('strong','Version '+x.version+' '),el('small',[policyCodeWhen(x.at),x.by&&'by '+x.by,x.source,`${x.changes} ${x.changes===1?'change':'changes'}`].filter(Boolean).join(' · ')));
    if(x.after_sha256&&x.after_sha256===v.current_sha256)i.append(pill('rules unchanged since','info'));
    if(x.note)i.append(el('p',x.note,'small-note'));
    if(x.sections.length)i.append(el('p',x.sections.map(s=>POLICY_CODE_NAMES[s]||s).join(', '),'muted small-note'));
    const a=el('div',undefined,'row-actions');
    a.append(policyCodeButton('Check again','',async()=>{
      const g=await api('policy_version_get',{version:x.version});
      $('policy-code-text').value=g.text;policyCodeResult(await api('policy_check',{text:g.text,days:Number($('policy-code-days').value)||7}));
      $('policy-code-result').scrollIntoView({block:'nearest'});
    }),policyCodeButton('Download','',async()=>{const g=await api('policy_version_get',{version:x.version});policyCodeDownload(g.text,`hub-policy-v${x.version}.json`)}));
    r.append(i,a);list.append(r);
  }
  if(!v.versions.length)list.append(el('p','No policy file has been loaded on this hub yet.','muted small-note'));
}
/* ---- Settings, Security, Policy as code ---- */
function policyCodeBuild(){
  if($('settings-policy-code')||!$('settings-pane-security'))return null;
  const p=settingsPanel('security','settings-policy-code','Policy as code','Export the hub\'s rules as one file you can keep in version control and review, and load a file to set every rule in it at once. Before loading, Check shows what would change and a dry run of what the new rules would have held, refused or paused over recent days. Each load is kept as a numbered version and recorded in the audit trail.');
  const body=el('div');body.id='policy-code-body';p.append(body);
  return p;
}
async function policyCodeLoad(){
  if(!policyCodeBuild()&&!$('settings-policy-code'))return;
  const p=$('settings-policy-code'),body=$('policy-code-body');
  const w=typeof portalWho==='function'?await portalWho():null;
  if(!portalMay('policy_export',w)){p.hidden=true;return}
  p.hidden=false;
  const picks=el('div',undefined,'row-actions');const boxes=[];
  for(const [k,label] of POLICY_CODE_SECTIONS){const c=el('input');c.type='checkbox';c.checked=true;c.value=k;boxes.push(c);const l=el('label','','small-note');l.append(c,el('span',' '+label));picks.append(l)}
  const exp=el('div',undefined,'row-actions');
  exp.append(policyCodeButton('Export the rules','',async()=>{
    const chosen=boxes.filter(b=>b.checked).map(b=>b.value);
    if(!chosen.length)throw new Error('Pick at least one section.');
    const out=await api('policy_export',chosen.length===boxes.length?{}:{sections:chosen});
    policyCodeDownload(out.text,out.name);notice(`Exported ${out.sections.length} ${out.sections.length===1?'section':'sections'} (rules SHA-256 ${out.sha256.slice(0,16)}).`);
  }));
  const text=el('textarea');text.id='policy-code-text';text.rows=8;text.placeholder='Paste a policy file here, or open one';text.spellcheck=false;
  const file=el('input');file.type='file';file.accept='.json,application/json';
  file.onchange=run(async()=>{const f=file.files[0];if(!f)return;if(f.size>512*1024)throw new Error('A policy file is at most 512 KiB.');text.value=await f.text()});
  const proj=el('input');proj.id='policy-code-project';proj.placeholder='or a project id';
  const path=el('input');path.id='policy-code-path';path.placeholder='path of the file there';
  const rev=el('input');rev.id='policy-code-revision';rev.type='number';rev.min='1';rev.placeholder='revision (newest)';
  const days=el('input');days.id='policy-code-days';days.type='number';days.min='1';days.max='90';days.value='7';
  const from=el('div',undefined,'row-actions');from.append(file,proj,path,rev);
  const chk=el('div',undefined,'row-actions');
  chk.append(settingsField('Dry run over the last days ',days),policyCodeButton('Check','primary',async()=>{
    policyCodeResult(await api('policy_check',{...policyCodeSource(),days:Number(days.value)||7}));
  }));
  const result=el('div');result.id='policy-code-result';
  const versions=el('div',undefined,'rows');versions.id='policy-code-versions';
  body.replaceChildren(el('h4','Export'),picks,exp,el('h4','Check and load a file'),text,from,chk,result,el('h4','Loaded versions'),versions);
  await policyCodeVersions();
}
