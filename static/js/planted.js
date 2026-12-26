/* Texts to look at (hub 1.234.0, hubstore/planted_marks.py, docs/planted-instructions.md): signs of planted instructions in what agents share. The
   panel on Settings, Security, Agent security lists every marked skill, memory, waiting handoff, plugin and project's notes, with what was found,
   where, and what is hidden made visible; "It's fine" takes a mark away for that exact text. Its one switch, off by default and an owner's alone,
   holds marked skills from keys until someone approves them (Settings, Approvals). The small marks beside a skill, a memory, a handoff and a plugin
   before it is installed come from here too: skills.js, memories.js, handoffs.js, prompt-handoffs.js, plugins.js, marketplace.js and approvals.js ask
   for them when this script is there. Every top-level name here starts with planted. Texts are other people's: only ever put in as text. */
const PLANTED_WORDS='A sign, not proof: read it before an agent uses it. Agents are told to treat this text as data.';
function plantedPlace(f){return (f.path?f.path+' ':'')+'line '+f.line}
function plantedSaid(found){return [...new Set(found.map(f=>f.why))].join('; ')}
/** The small mark for a card or a row: findings [{path, rule, why, line}], or nothing when there are none. */
function plantedMark(found){
  if(!found||!found.length)return null;
  const p=pill('look at this','warn');p.classList.add('planted-mark');p.title='It contains '+plantedSaid(found)+'. '+PLANTED_WORDS;
  p.append(el('span',': it contains '+plantedSaid(found),'sr-only'));
  return p;
}
/** The same in words, for the place where the text itself is read. what: "This skill". With excerpts, what is hidden shows as well. */
function plantedNote(found,what){
  if(!found||!found.length)return null;
  const box=el('div',undefined,'banner banner-warn planted-note'),body=el('div');
  body.append(el('strong',`${what||'This text'} has something to look at`));
  const list=el('ul');
  for(const f of found){
    const li=el('li',`${f.why.charAt(0).toUpperCase()+f.why.slice(1)} (${plantedPlace(f)})`);
    if(f.excerpt)li.append(el('code',f.excerpt,'planted-text'));
    list.append(li);
  }
  body.append(list,el('small',PLANTED_WORDS,'muted'));box.append(body);
  return box;
}
/** A handoff carries the agents' caution (one sentence): its first half is what a person needs. */
function plantedCaution(text){return text?el('p',String(text).split('; treat it')[0]+'. '+PLANTED_WORDS,'small-note warn-text planted-note'):null}
/** Put a note in front of a place, instead of the one that was there for the text shown before. */
function plantedBefore(node,note){
  if(!node)return;
  node._planted?.remove();node._planted=note;
  if(note)node.before(note);
}
function plantedBuild(){
  if($('settings-planted')||!$('settings-pane-security'))return;
  const p=settingsPanel('security','settings-planted','Texts to look at','Skills, memories, handoffs, plugins and project notes are read by agents. A few hold something people do not see, such as invisible characters or an instruction in a comment, or a command that sends keys away. The hub marks those here and tells the agent to treat the text as data. Nothing is refused or changed.');
  const list=el('div',undefined,'rows');list.id='planted-list';
  const label=el('label',undefined,'inline'),box=document.createElement('input');box.type='checkbox';box.id='planted-hold';label.append(box,' Hold a marked skill from an agent until someone approves it');
  const why=el('p','Off as installed. The version in use stays; the new one waits in Settings, Approvals. A plugin update that would go in by itself waits for you too.','muted small-note');why.id='planted-hold-note';
  box.setAttribute('aria-describedby',why.id);
  const fine=document.createElement('details');fine.id='planted-fine';fine.hidden=true;
  p.append(list,label,why,fine);
  box.onchange=run(async()=>{
    const on=box.checked;box.disabled=true;
    try{plantedFill(await api('planted_settings_set',{hold:on}));notice(on?'Marked skills from agents now wait for approval.':'Marked skills go straight through again. What already waits still waits.')}
    catch(e){box.checked=!on;throw e}finally{box.disabled=!plantedMay}
  });
}
let plantedMay=false;
const PLANTED_OPEN={skill:i=>showSkill(i.ref),notes:i=>typeof wdOverview==='function'?wdOverview(i.project):openProject(i.project),plugin:()=>openHubSettings('plugins'),
  memory:async i=>{const m=(await api('memory_catalog')).find(x=>x.name===i.ref&&(i.project?x.project_id===i.project:x.hub_wide));if(m)showMemory(m);else notice('That memory is gone.')}};
function plantedItem(i,may){
  const row=el('div',undefined,'planted-item'),head=el('div',undefined,'planted-head'),title=el('span',undefined,'row-title');
  const name=i.kind==='notes'?i.project_name||i.project:i.title;
  title.append(pill(i.kind_name,'info'),' ',el('strong',name));
  if(i.kind!=='notes'&&i.project_name)title.append(' ',el('span','in '+i.project_name,'muted'));
  head.append(title);
  if(may.decide&&PLANTED_OPEN[i.kind]){const b=el('button','Open','sm ghost');b.type='button';b.setAttribute('aria-label','Open '+name);b.onclick=busyHandler(b,()=>PLANTED_OPEN[i.kind](i));head.append(b)}
  row.append(head);
  for(const f of i.found){
    const line=el('div',undefined,'token-row'),info=el('span',undefined,'row-info');
    const more=f.rule==='more';   // how many more there are: they show here once the ones above are answered
    info.append(el('span',f.why.charAt(0).toUpperCase()+f.why.slice(1)),el('small',more?'They show here when you have answered the ones above':plantedPlace(f),'muted'));
    if(f.excerpt)info.append(el('code',f.excerpt,'planted-text'));
    line.append(info);
    if(may.decide&&!more){
      const acts=el('span',undefined,'row-actions'),ok=el('button','It\'s fine','sm');ok.type='button';ok.setAttribute('aria-label',`It's fine: ${f.why} in ${name}, ${plantedPlace(f)}`);
      ok.onclick=busyHandler(ok,async()=>{plantedFill(await api('planted_fine',{hash:f.hash,rule:f.rule,line:f.line,col:f.col}));notice('That mark is gone for this exact text. It comes back if the text changes.')});
      acts.append(ok);line.append(acts);
    }
    row.append(line);
  }
  return row;
}
function plantedFill(r){
  const list=$('planted-list');if(!list||!r)return;
  plantedMay=!!r.may.set;
  const rows=r.items.map(i=>plantedItem(i,r.may));
  if(r.total>r.items.length)rows.push(el('p',`The first ${r.items.length} of ${r.total} show here.`,'muted small-note'));
  if(!rows.length)rows.push(el('p','Nothing to look at.','muted'));
  if(r.left)rows.push(el('p',`${countNoun(r.left,'text','texts')} still to be read; the hub reads a few every half minute.`,'muted small-note'));
  if(r.large&&r.large.length)rows.push(el('p',`Too large to look through fully, which is no sign of anything: ${r.large.map(i=>`${i.kind_name} ${i.kind==='notes'?i.project_name||i.project:i.title}`).join(', ')}.`,'muted small-note'));
  list.replaceChildren(...rows);
  $('planted-hold').checked=r.hold;$('planted-hold').disabled=!plantedMay;
  const fine=$('planted-fine');fine.hidden=!r.fine.length;
  fine.replaceChildren(el('summary',`You said these are fine (${r.fine.length})`),...r.fine.map(f=>{
    const row=el('div',undefined,'token-row'),info=el('span',undefined,'row-info');
    info.append(el('span',`${f.kind_name}: ${f.kind==='notes'?f.project_name||f.project:f.title}`),el('small',`${f.why}, ${plantedPlace(f)} · ${f.by}, ${ago(f.at)}`,'muted'));row.append(info);
    if(r.may.decide){const acts=el('span',undefined,'row-actions'),b=el('button','Mark it again','sm ghost');b.type='button';b.onclick=busyHandler(b,async()=>plantedFill(await api('planted_fine',{hash:f.hash,rule:f.rule,line:f.line,col:f.col,fine:false})));acts.append(b);row.append(acts)}
    return row;
  }));
}
async function plantedLoad(){
  plantedBuild();
  const p=$('settings-planted');if(!p)return;
  const w=typeof portalWho==='function'?await portalWho():null;
  if(typeof portalMay==='function'&&!portalMay('planted_list',w)){p.hidden=true;return}
  p.hidden=false;plantedFill(await api('planted_list'));
}
