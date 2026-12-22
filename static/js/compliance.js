/* Compliance evidence (hub 1.118.0, hubstore/compliance.py, docs/compliance-evidence.md): Settings, Security, Compliance evidence. Makes a report on
   demand of what this hub's own settings and records show for SOC 2 criteria and NIST SP 800-53 (FedRAMP High) controls, keeps the newest 50
   with a SHA-256 digest each, and downloads one as JSON (the saved copy, so its digest checks), CSV or Markdown. The report is evidence, not
   an audit opinion: it never says the hub or its owner is compliant. Owners, security admins and auditors use it. Every top-level name starts
   with compliance or COMPLIANCE. */
const COMPLIANCE_FRAMEWORKS=[['both','SOC 2 and FedRAMP High'],['soc2','SOC 2'],['fedramp','FedRAMP High (NIST SP 800-53)']];
const COMPLIANCE_ORDER=['gap','off','partial','unknown','org','on','na'];
let complianceSeq=0;
function complianceButton(text,cls,fn){const b=el('button',text,(cls||'')+' sm');b.type='button';b.onclick=busyHandler(b,fn);return b}
function complianceWhen(t){return t?fmtDateTime(t):''}   // hub 1.217.0: static/js/display.js
function complianceFramework(f){const x=COMPLIANCE_FRAMEWORKS.find(([k])=>k===f);return x?x[1]:f}
function complianceSummary(s,statuses){
  const names=statuses||{};   // status id to its words, from compliance_reports_list
  return COMPLIANCE_ORDER.filter(k=>s&&s[k]).map(k=>`${names[k]||k} ${s[k]}`).join(' · ');
}
function complianceRefs(e){
  const bits=[];if(e.soc2&&e.soc2.length)bits.push('SOC 2 '+e.soc2.join(', '));if(e.nist&&e.nist.length)bits.push('NIST '+e.nist.join(', '));
  return bits.join(' · ');
}
function complianceSave(name,type,text){
  const url=URL.createObjectURL(new Blob([text],{type}));const a=document.createElement('a');a.href=url;a.download=name;document.body.append(a);a.click();a.remove();
  setTimeout(()=>URL.revokeObjectURL(url),2000);
}
function complianceSaved(body){const out={...body};delete out.digest_ok;return out}
function complianceCell(v){
  let s=Array.isArray(v)?v.join(' | '):String(v==null?'':v);
  if(/^[=+\-@\t\r]/.test(s))s="'"+s;   // a spreadsheet never runs a cell as a formula
  return '"'+s.replace(/"/g,'""')+'"';
}
function complianceCsv(body){
  const rows=[['Area','Id','Title','Status','SOC 2','NIST SP 800-53','Evidence','What to do','Where in the hub']];
  for(const e of body.controls)rows.push([e.area,e.id,e.title,e.status_text,e.soc2,e.nist,e.evidence,e.note,e.where]);
  return rows.map(r=>r.map(complianceCell).join(',')).join('\r\n')+'\r\n';
}
function complianceMd(body){
  const lines=[`# AI Hub compliance evidence ${body.id}`,'',`Made ${body.generated_utc} by ${body.by}, hub ${body.hub_version} (${body.hub_mode==='multi'?'multi-user':'one person'}). Framework: ${complianceFramework(body.framework)}.`,'',
    `> ${body.note}`,'',`SHA-256 digest: \`${body.digest}\``,'','| Status | Entries |','|---|---|'];
  for(const k of COMPLIANCE_ORDER)if(body.summary[k])lines.push(`| ${(body.controls.find(e=>e.status===k)||{}).status_text||k} | ${body.summary[k]} |`);
  let area='';
  for(const e of body.controls){
    if(e.area!==area){area=e.area;lines.push('',`## ${area}`)}
    lines.push('',`### ${e.title}: ${e.status_text}`,'',`${complianceRefs(e)}`,'');
    for(const v of e.evidence)lines.push(`- ${v}`);
    if(e.note)lines.push('',`What to do: ${e.note}`);
    if(e.where)lines.push('',`Where: ${e.where}`);
  }
  return lines.join('\n')+'\n';
}
function complianceShow(body,statuses){
  const box=el('div',undefined,'rows');
  const head=el('p','','small-note');
  head.append(el('strong',`Report ${body.id}`),el('span',` · ${complianceWhen(body.generated)} · by ${body.by} · hub ${body.hub_version} · ${complianceFramework(body.framework)}`,'muted'));
  const note=el('p',body.note,'muted small-note');
  const sum=el('p',complianceSummary(body.summary,statuses),'small-note');
  const dig=el('p','','small-note');dig.append(el('span','SHA-256 digest: ','muted'),el('code',body.digest));
  if(body.digest_ok===false)dig.append(el('strong',' The saved copy no longer matches its digest: it was changed after it was made.'));
  else if(body.digest_ok===true)dig.append(el('span',' (checked)','muted'));
  if(!body.audit_chain_checked)dig.append(el('span',' The audit chain was not checked for this report.','muted'));
  const base=`aihub-compliance-${body.id}`;
  const acts=el('div',undefined,'row-actions');
  acts.append(complianceButton('Download JSON','',async()=>complianceSave(base+'.json','application/json',JSON.stringify(complianceSaved(body),null,1))),
    complianceButton('Download CSV','',async()=>complianceSave(base+'.csv','text/csv',complianceCsv(body))),
    complianceButton('Download Markdown','',async()=>complianceSave(base+'.md','text/markdown',complianceMd(body))));
  box.append(head,note,sum,dig,acts);
  const areas=[];for(const e of body.controls)if(!areas.includes(e.area))areas.push(e.area);
  for(const a of areas){
    const items=body.controls.filter(e=>e.area===a),d=el('details');
    const counts={};for(const e of items)counts[e.status]=(counts[e.status]||0)+1;
    d.append(el('summary',`${a} (${complianceSummary(counts,statuses)})`));
    for(const e of items){
      const row=el('div',undefined,'token-row'),info=el('span',undefined,'row-info');
      info.append(el('strong',e.title),el('small',' '+e.status_text+' · '+complianceRefs(e)));
      const list=el('ul');for(const v of e.evidence)list.append(el('li',v,'small-note'));
      info.append(list);
      if(e.note)info.append(el('p','What to do: '+e.note,'small-note'));
      if(e.where)info.append(el('p','Where: '+e.where,'muted small-note'));
      row.append(info);d.append(row);
    }
    box.append(d);
  }
  return box;
}
function complianceBuild(){
  if($('settings-compliance')||!$('settings-pane-security'))return null;
  const p=settingsPanel('security','settings-compliance','Compliance evidence','A report of what this hub\'s own settings and records show for SOC 2 criteria and FedRAMP High (NIST SP 800-53) controls, for an auditor or a security review. It is evidence, not an audit opinion: policies, training, physical security and outside reviews are the organisation\'s and are marked "Outside the hub". Making a report changes no setting.');
  const body=el('div');body.id='compliance-body';p.append(body);
  return p;
}
async function complianceLoad(){
  if(!complianceBuild()&&!$('settings-compliance'))return;
  const p=$('settings-compliance'),body=$('compliance-body'),seq=++complianceSeq;
  const w=typeof portalWho==='function'?await portalWho():null;
  if(!portalMay('compliance_reports_list',w)){p.hidden=true;return}
  const g=await api('compliance_reports_list',{}).catch(()=>null);
  if(seq!==complianceSeq)return;
  p.hidden=!g;if(!g)return;
  const shown=el('div');shown.id='compliance-shown';
  const out=[];
  if(portalMay('compliance_report',w)){
    const f=el('div',undefined,'row-actions');
    const fw=el('select',undefined,'sm');fw.setAttribute('aria-label','Framework');
    for(const [v,t] of COMPLIANCE_FRAMEWORKS){const o=el('option',t);o.value=v;fw.append(o)}
    const chk=el('input');chk.type='checkbox';chk.checked=true;
    const lab=el('label',' Check the audit chain (slower on a long trail)','small-note');lab.prepend(chk);
    f.append(fw,lab,complianceButton('Make report','primary',async()=>{
      const r=await api('compliance_report',{framework:fw.value,verify_audit:chk.checked});
      shown.replaceChildren(complianceShow(r,g.statuses));await complianceList(g,w,shown);notice('Report made and kept with its digest.');
    }));
    out.push(f);
  }
  const past=el('div',undefined,'rows');past.id='compliance-past';
  out.push(el('h4','Reports kept'),past,shown);
  body.replaceChildren(...out);
  await complianceList(g,w,shown);
}
async function complianceList(g,w,shown){
  const past=$('compliance-past');if(!past)return;
  const now=await api('compliance_reports_list',{}).catch(()=>g);
  const rows=[];
  for(const r of now.reports){
    const row=el('div',undefined,'token-row'),info=el('span',undefined,'row-info'),acts=el('span',undefined,'row-actions');
    info.append(el('strong',complianceWhen(r.at)),el('small',' '+[complianceFramework(r.framework),'by '+r.by,'hub '+r.version,complianceSummary(r.summary,now.statuses)].join(' · ')));
    if(portalMay('compliance_report_get',w))acts.append(complianceButton('Open','',async()=>{const b=await api('compliance_report_get',{id:r.id});shown.replaceChildren(complianceShow(b,now.statuses));shown.scrollIntoView({block:'nearest'})}));
    row.append(info,acts);rows.push(row);
  }
  if(!rows.length)rows.push(el('p',`No reports yet. The newest ${now.keep} are kept.`,'muted small-note'));
  past.replaceChildren(...rows);
  if(typeof fold==='function')fold(past,{keep:5,noun:'reports',key:'compliance-reports'});
}
