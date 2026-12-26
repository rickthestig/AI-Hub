/* New packages (hub 1.272.0; hubstore/new_packages.py, docs/new-packages.md): what the hub found in the packages that a change or a save adds. In a project's Dependencies: the switch,
   what was found lately with a yes for a saved revision, the yeses kept, and the two lists for every project. On a proposed change in Approvals and on a board task: one line for
   each package. Names come from an agent's files and are shown as text. Every top-level name here starts with newPackages or NEW_PACKAGES. Nothing here uses innerHTML. */
const NEW_PACKAGES_ECO={npm:'npm',pypi:'PyPI',cargo:'Rust',go:'Go',composer:'PHP'};
let newPackagesTimer=null;
function newPackagesMay(op){return typeof portalMay!=='function'||portalMay(op)}
function newPackagesButton(text,cls,fn){const b=el('button',text,cls||'sm');b.type='button';b.onclick=busyHandler(b,fn);return b}
/* The lines of one look: v is what the hub's np_look_view gives. */
function newPackagesList(v,{most=60}={}){
  const out=[],rows=(v.rows||[]).slice(0,most),more=(v.rows||[]).length-rows.length+(v.more||0);
  if(rows.length||(v.notes||[]).length){
    const list=el('ul',undefined,'new-packages-list');
    for(const r of rows){const li=el('li',undefined,r.state==='say'?'muted':'');li.append(el('code',r.name),' '+r.says+'.');if(r.path&&r.path!==r.name)li.title=r.path;list.append(li)}
    if(more>0)list.append(el('li',`And ${more} more.`,'muted'));
    for(const n of v.notes||[])list.append(el('li',n,'muted'));
    out.push(list);
  }
  return out;
}
async function newPackagesYes(project,v,after){
  const n=(v.rows||[]).filter(r=>r.state!=='say').length+(v.more||0);
  if(!await askYesNo({title:'Are these packages fine?',text:`${n===1?'It is':'They are'} remembered as fine in this project, and what waited goes on. A new version is still looked at for its age.`,yes:'Yes, they are fine'}))return;
  await api('new_packages_yes',{project_id:project,look:v.id});notice('Remembered. What waited goes on.');await after();
}
/* On a board task's page. */
function newPackagesTask(t,after){
  const v=t.packages;if(!v)return [];
  const out=[el('h3','New packages'),el('p',v.words,v.holds&&v.state!=='looking'?'note':'small-note'),...newPackagesList(v,{most:12})];
  if(v.holds&&v.state!=='looking'&&newPackagesMay('new_packages_yes')){
    const row=el('div',undefined,'actions start');row.append(newPackagesButton('Yes, they are fine','sm',()=>newPackagesYes(t.project,v,after)));
    if(v.change&&typeof approvalsDecisionOpen==='function')row.append(newPackagesButton('Open the change','sm ghost',()=>approvalsDecisionOpen(v.change)));
    out.push(row);
  }
  return out;
}
function newPackagesLook(v,project,after){
  const row=el('div',undefined,'new-packages-look'),head=el('p',undefined,'small-note');
  head.append(el('strong',v.revision?'Revision '+v.revision:'A proposed change'),': '+v.words+(v.looked?' '+ago(v.looked)+'.':'')+(v.said_by?' Said by '+v.said_by+'.':''));row.append(head,...newPackagesList(v,{most:12}));
  const acts=el('div',undefined,'actions start');
  if(v.holds&&v.state!=='looking'&&v.revision&&newPackagesMay('new_packages_yes'))acts.append(newPackagesButton('Yes, they are fine','sm',()=>newPackagesYes(project,v,after)));
  if(v.holds&&v.change&&typeof approvalsDecisionOpen==='function')acts.append(newPackagesButton('Open the change','sm',()=>approvalsDecisionOpen(v.change)));
  if(acts.children.length)row.append(acts);
  return row;
}
/* In Dependencies, after the tracker's own parts. */
async function newPackagesPanel(box,project){
  if(!newPackagesMay('new_packages_get'))return;
  const g=await api('new_packages_get',{project_id:project}).catch(()=>null);
  if(!g||!current||current.id!==project||!box.isConnected)return;
  const had=box.querySelector('#new-packages'),open=had?[...had.querySelectorAll('details')].filter(d=>d.open).map(d=>d.id):[];
  const part=newPackagesView(g,project,()=>newPackagesPanel(box,project));
  if(had)had.replaceWith(part);else box.append(part);
  for(const d of part.querySelectorAll('details'))if(open.includes(d.id))d.open=true;
  clearTimeout(newPackagesTimer);
  if(g.looks.some(v=>v.state==='looking'))newPackagesTimer=setTimeout(()=>{const a=document.activeElement;if(current&&current.id===project&&box.isConnected&&!(a&&part.contains(a)))newPackagesPanel(box,project)},4000);
}
function newPackagesView(g,project,after){
  const part=el('section');part.id='new-packages';const title=el('h4','New packages');title.id='new-packages-title';part.setAttribute('aria-labelledby',title.id);part.append(title);
  const edit=newPackagesMay('new_packages_set'),day=n=>countNoun(n,'day');
  part.append(el('p',g.on?`On: a package that a change or a save adds is looked at first${g.mode==='hold'?', and what is found waits for a yes':', and what is found is only shown here'}. A package has to be ${day(g.days)} old.`
    :'Off: a package that a change adds comes in without a look.','small-note'));
  if(g.why_not)part.append(el('p',`No public list is asked, because ${g.why_not}. Only what can be seen here is said: names that look like a well known one, and packages from another place.`,'note'));
  if(g.every)part.append(el('p','It is on for every project, in Settings, Projects, Checks before going live. The stricter of the two counts.','muted small-note'));
  if(edit){
    if(!g.own)part.append(el('p','Switching it on sends the names and versions of new packages to npm, PyPI, deps.dev and OSV, never code'+(g.dependency_checks?'.':'. Dependency checks are off here, so nothing is sent today.')+' What is in the project now counts as known.','small-note'));
    const mode=gitSelect('new-packages-mode',[['hold','Waits for a yes'],['say','Is only shown']],g.mode),days=gitInput('new-packages-days','number',3,String(g.days)),pair=el('div',undefined,'field-pair'),acts=el('div',undefined,'actions start');
    days.min=String(g.least);days.max=String(g.most);pair.append(gitField('What is found',mode),gitField('A package must be this many days old',days));
    const save=on=>async()=>{
      const n=Number(days.value);if(on&&!(Number.isInteger(n)&&n>=g.least&&n<=g.most))throw Error(`Days: a whole number from ${g.least} to ${g.most}.`);
      await api('new_packages_set',{project_id:project,on,mode:mode.value,days:on?n:g.days});if(typeof renderLiveChecks==='function')renderLiveChecks();await after();
      notice(on?(g.own?'Saved.':'On. From now on a new package is looked at before it comes in.'):'Off for this project.');
    };
    const go=newPackagesButton(g.own?'Save':'Switch on','sm'+(g.own?'':' primary'),save(true));go.id='new-packages-on';acts.append(go);
    if(g.own){const off=newPackagesButton('Switch off','sm ghost',save(false));off.id='new-packages-off';acts.append(off)}
    if(g.others&&newPackagesMay('new_packages_everywhere')){
      const all=newPackagesButton('Switch on for every project with dependency checks','sm ghost',async()=>{
        if(!await askYesNo({title:'Switch it on in '+countNoun(g.others,'project')+'?',text:`Every project whose dependency checks are on and where this is off: ${mode.value==='hold'?'what is found waits for a yes':'what is found is only shown'}. Each can be switched off again by itself.`,yes:'Switch on'}))return;
        const r=await api('new_packages_everywhere',{mode:mode.value,days:Number(days.value)||g.days});await after();notice('On in '+countNoun(r.switched_on,'more project')+'.')});
      all.id='new-packages-everywhere';acts.append(all);
    }
    part.append(pair,acts);
  }
  if(g.on&&!g.looks.length)part.append(el('p','Nothing was looked at yet. The next change that adds a package shows up here.','muted small-note'));
  if(g.looks.length){
    part.append(newPackagesLook(g.looks[0],project,after));
    if(g.looks.length>1){const d=el('details');d.id='new-packages-earlier';d.append(el('summary','Earlier looks'),...g.looks.slice(1).map(v=>newPackagesLook(v,project,after)));part.append(d)}
  }
  if(g.fine.length){
    const d=el('details'),rows=el('div',undefined,'rows');d.id='new-packages-fine';d.append(el('summary',`Said yes to (${g.fine.length})`),rows);
    for(const f of g.fine){
      const row=el('div',undefined,'token-row'),info=el('span',undefined,'row-info'),what=f.what.startsWith('v:')?'version '+f.what.slice(2):f.what.startsWith('s:')?'from '+f.what.slice(2):'the package';
      info.append(el('strong',f.name||f.what.slice(2)),el('small',[NEW_PACKAGES_ECO[f.ecosystem]||f.ecosystem,what,f.said_by,ago(f.at)].filter(Boolean).join(' · '),'muted'));row.append(info);
      if(newPackagesMay('new_packages_forget')){
        const b=newPackagesButton('Take back','sm ghost',async()=>{await api('new_packages_forget',{project_id:project,ecosystem:f.ecosystem,name:f.key,what:f.what});await after();notice('Taken back. It is looked at when it is new again.')});
        b.setAttribute('aria-label',`Take back the yes to ${f.name||f.what.slice(2)}, ${what}`);const acts=el('span',undefined,'row-actions');acts.append(b);row.append(acts)}
      rows.append(row);
    }
    part.append(d);
  }
  if(newPackagesMay('new_packages_names_set')){
    const d=el('details');d.id='new-packages-names';d.append(el('summary','Names for every project'));
    for(const [kind,label,help,names] of [['fine','Always fine','Your own packages, or ones you trust. They are not looked at.',g.always],['private','Do not ask about','Names that must not leave the hub. No public list is asked about them.',g.private]]){
      const t=document.createElement('textarea');t.id='new-packages-names-'+kind;t.rows=3;t.spellcheck=false;t.placeholder='One a line, like @yours/* or your-package';t.value=names.join('\n');
      const b=newPackagesButton('Save','sm',async()=>{await api('new_packages_names_set',{kind,names:t.value.split(/[\n,]/).map(x=>x.trim()).filter(Boolean)});await after();notice('Saved for every project.')});b.setAttribute('aria-label','Save: '+label);
      const hint=el('p',help,'muted small-note');hint.id=t.id+'-help';t.setAttribute('aria-describedby',hint.id);const acts=el('div',undefined,'actions start');acts.append(b);d.append(gitField(label,t),hint,acts);
    }
    part.append(d);
  }
  return part;
}
