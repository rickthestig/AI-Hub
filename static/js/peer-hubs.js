/* Sharing a project with another hub (hub 1.101.0, hubstore/peer_hubs.py, docs/peer-hubs.md): the project Settings tab's panel. Either side of
   a share: the hub that has the project shares it (a key limited to it, shown once inside a share code), and the other hub pastes that code into
   one of its own projects, which then stays in step with it both ways. A project is shared from here or linked to another hub's, not both.
   Who may change it: the hub's own account and its co-owners; auditors and security admins read it. Every top-level name starts with peer or
   PEER. */
const PEER_DIRECTIONS={both:'Both ways',receive:'Only take the other hub\'s changes',send:'Only send this hub\'s changes'};
const PEER_INCOMING={apply:'Take them in at once',review:'Wait for a yes in Settings, Approvals'};
const PEER_CONFLICT={pause:'Pause and ask me',mine:'This hub\'s version wins',theirs:'The other hub\'s version wins'};
function peerField(text,control){const l=el('label',text);l.append(control);return l}
function peerSelect(id,map,value,label){const s=el('select',undefined,'sm');s.id=id;s.setAttribute('aria-label',label);for(const [v,t] of Object.entries(map)){const o=el('option',t);o.value=v;o.selected=v===value;s.append(o)}return s}
function peerInput(id,value,placeholder,type='text'){const i=document.createElement('input');i.type=type;i.id=id;i.autocomplete='off';i.spellcheck=false;if(value!==undefined&&value!==null)i.value=value;if(placeholder)i.placeholder=placeholder;return i}
function peerWhen(t){return t&&typeof ago==='function'?ago(t):''}
async function renderPeerHubs(){
  const box=$('peer-hubs'),panel=$('peer-hubs-panel');
  if(!box||!current)return;
  const project=current.id;
  const w=typeof portalWho==='function'?await portalWho():null;
  if(typeof portalMay==='function'&&!portalMay('peer_link_get',w)){box.replaceChildren();if(panel)panel.hidden=true;return}
  const g=await api('peer_link_get',{project_id:project}).catch(()=>null);
  if(!current||current.id!==project)return;
  if(!g){box.replaceChildren();if(panel)panel.hidden=true;return}
  if(panel)panel.hidden=false;
  const edit=typeof portalMay!=='function'||portalMay('peer_link_set',w);
  box.replaceChildren(...(g.linked?peerLinked(g,project,edit):peerShares(g,project,edit)));
}
/* This hub has the project: who it is shared with, and a new share. */
function peerShares(g,project,edit){
  const out=[];
  if(!g.shares.length)out.push(el('p','Not shared. Share this project with another AI Hub, yours or a colleague\'s: that hub gets a copy that stays in step with this one both ways. What it sends is saved here under its own key, so every rule of this hub applies to it.','muted small-note'));
  const rows=el('div',undefined,'rows');rows.id='peer-shares';
  for(const s of g.shares){
    const row=el('div',undefined,'token-row'),info=el('span',undefined,'row-info'),acts=el('span',undefined,'row-actions');
    info.append(el('strong',s.name),el('small',' '+[s.revoked?'its key was revoked: remove this share':s.can_send?'sends and receives':'only receives',
      s.last_used?'last reached this hub '+peerWhen(s.last_used):'has not linked yet','shared '+peerWhen(s.created)].join(' · '),'muted'));
    if(edit&&!s.revoked){
      const send=el('button',s.can_send?'Only let it receive':'Let it send changes','sm');send.type='button';
      send.onclick=busyHandler(send,async()=>{await api('peer_share_set',{id:s.id,can_send:!s.can_send});await renderPeerHubs();notice(s.can_send?'It now only receives: what it sends is turned away.':'It may send changes again.')});
      acts.append(send);
    }
    if(edit){
      const x=el('button','Stop sharing','danger-ghost sm');x.type='button';
      x.onclick=busyHandler(x,async()=>{if(!await askYesNo({title:`Stop sharing with ${s.name}?`,text:'Its key is revoked, so nothing crosses any more. The copy on that hub stays there.',yes:'Stop sharing',danger:true}))return;await api('peer_share_remove',{id:s.id});await renderPeerHubs();notice('Stopped sharing.')});
      acts.append(x);
    }
    row.append(info,acts);rows.append(row);
  }
  out.push(rows);
  if(!edit)return out;
  const f=el('div',undefined,'peer-form');f.id='peer-share-form';
  const name=peerInput('peer-share-name','','Like Lab hub or Dana\'s hub');name.maxLength=60;
  const send=document.createElement('input');send.type='checkbox';send.id='peer-share-send';send.checked=true;const sl=el('label');sl.append(send,' It may send changes back');
  const url=peerInput('peer-share-url','','This hub\'s public address');url.maxLength=500;
  const more=el('details');more.append(el('summary','The address the other hub reaches this hub at'),el('p','Leave it empty to use this hub\'s public address. Fill it in only when the other hub reaches this one another way, like a VPN address.','muted small-note'),peerField('Address',url));
  const make=el('button','Share','primary sm');make.type='button';make.id='peer-share-make';
  const shown=el('div');shown.id='peer-share-shown';
  make.onclick=busyHandler(make,async()=>{
    const args={project_id:project,name:name.value.trim(),can_send:send.checked};if(url.value.trim())args.url=url.value.trim();
    const r=await api('peer_share_create',args);
    const b=el('div',undefined,'key-hygiene-shown'),pre=el('pre',r.code,'admins-code');pre.setAttribute('aria-label','Share code');
    const copy=el('button','Copy code','sm');copy.type='button';copy.onclick=run(async()=>{await navigator.clipboard.writeText(r.code);notice('Code copied.')});
    const hide=el('button','I passed it on: hide the code','sm');hide.type='button';hide.onclick=()=>b.remove();
    const a=el('div',undefined,'actions start');a.append(copy,hide);
    b.append(el('p',`Share code for ${r.name}. Paste it into a project on the other hub, Settings tab, Share with another hub. It holds a key to this project: it is shown only this once, so send it only to the person who runs that hub, in a private message.`,'banner banner-warn'),pre,a);
    name.value='';
    const g2=await api('peer_link_get',{project_id:project}).catch(()=>null);
    if(g2){$('peer-hubs').replaceChildren(...peerShares(g2,project,edit));$('peer-share-shown').replaceChildren(b)}
    notice('Shared. Copy the code now.');
  });
  const pair=el('div',undefined,'field-pair');pair.append(peerField('The other hub\'s name',name));
  const acts=el('div',undefined,'actions start');acts.append(sl,make);
  f.append(el('h4','Share with another hub'),pair,more,acts,shown);
  out.push(f);
  if(!g.shares.length){
    const l=el('details');l.id='peer-link-new';l.append(el('summary','Or link this project to one another hub shared with you'));
    l.append(...peerLinkForm(g,project,null));out.push(l);
  }
  return out;
}
/* The other hub has the project and this one keeps a copy in step. */
function peerLinked(g,project,edit){
  const out=[],s=g.settings;
  const facts=[`Linked to “${g.remote_name||g.remote}” on ${g.name} (${g.url})`,PEER_DIRECTIONS[s.direction].toLowerCase(),
    g.state==='paused'?(g.why==='conflict'?'paused: files changed on both hubs':g.why==='rewound'?'paused: the other hub went back to an older version':g.why==='owner'?'paused by you':'paused'):'on',
    g.last_ok?'last in step '+peerWhen(g.last_ok):'not in step yet',`${g.received} change${g.received===1?'':'s'} taken in, ${g.sent} sent`];
  if(!g.can_send&&s.direction!=='receive')facts.push('the other hub lets this one only receive');
  out.push(el('p',facts.join(' · ')+'.','small-note'));
  if(g.last_error)out.push(el('p',`It could not reach the other hub at its last look${g.fails>1?` (${g.fails} times in a row)`:''}: ${g.last_error}. It tries again ${peerWhen(g.next_try)||'soon'}.`,'banner banner-warn'));
  if(g.skipped&&g.skipped.length)out.push(el('p',`${g.skipped.length} file${g.skipped.length===1?' is':'s are'} too large for this hub and stay on the other hub: ${g.skipped.slice(0,5).map(x=>x[0]).join(', ')}.`,'muted small-note'));
  if(g.pending){
    const n=el('p',undefined,'small-note'),go=el('button','Settings, Approvals','link-button');go.type='button';go.dataset.settingsLink='approvals';
    n.append(`${g.pending.count} changed file${g.pending.count===1?'':'s'} from ${g.name} wait for your yes in `,go,': '+g.pending.files.slice(0,6).map(f=>f[0]+' ('+f[1]+')').join(', ')+(g.pending.count>6?' and more':'')+'.');out.push(n);
  }
  if(g.held&&g.held.length){
    const n=el('p',undefined,'muted small-note'),go=el('button','Settings, Approvals','link-button');go.type='button';go.dataset.settingsLink='approvals';
    n.append(`A deploy of changes from ${g.name} waits for your yes in `,go,'.');out.push(n);
  }
  if(g.rewound)out.push(peerRewound(g,project,edit));
  if(g.conflicts.length&&!g.rewound){
    const c=el('div',undefined,'banner banner-warn');c.id='peer-conflicts';
    c.append(el('p',`These files changed on both hubs in ways that cannot be put together. Nothing crosses until you keep one side:`));
    const ul=el('ul');for(const x of g.conflicts)ul.append(el('li',`${x.path}: ${x.why}`+(x.keep?` (keeping ${x.keep==='mine'?'this hub\'s':'the other hub\'s'})`:'')));c.append(ul);
    if(edit){
      const mine=el('button','Keep this hub\'s','sm'),theirs=el('button','Keep the other hub\'s','sm');mine.type=theirs.type='button';mine.id='peer-keep-mine';theirs.id='peer-keep-theirs';
      mine.onclick=busyHandler(mine,async()=>{if(!await askYesNo({title:`Send this hub's version to ${g.name}?`,text:`This hub's version of these files goes to ${g.name}, replacing what it has. Its version stays in its history.`,yes:'Send this version'}))return;await api('peer_link_resolve',{project_id:project,keep:'mine'});await renderPeerHubs();notice('Settled: this hub\'s version goes to the other hub.')});
      theirs.onclick=busyHandler(theirs,async()=>{if(!await askYesNo({title:`Bring in ${g.name}'s version?`,text:`${g.name}'s version of these files comes in as a new revision. This hub's version stays in its history.`,yes:'Bring it in'}))return;await api('peer_link_resolve',{project_id:project,keep:'theirs'});await renderPeerHubs();notice('Settled: the other hub\'s version comes in.')});
      const a=el('div',undefined,'actions start');a.append(mine,theirs);c.append(a);
    }
    out.push(c);
  }
  if(!edit)return out;
  const acts=el('div',undefined,'actions start');
  const sync=el('button','Sync now','sm');sync.type='button';sync.id='peer-sync';
  sync.onclick=busyHandler(sync,async()=>{const r=await api('peer_link_sync_now',{project_id:project});await renderPeerHubs();notice(r.last_error?'Could not reach the other hub: '+r.last_error:'Looked at the other hub.')});
  const pause=el('button',g.rewound?'Look again':g.state==='paused'?'Start again':'Pause','sm');pause.type='button';pause.id='peer-pause';
  pause.onclick=busyHandler(pause,async()=>{const r=await api('peer_link_pause',{project_id:project,paused:g.state!=='paused'});await renderPeerHubs();notice(g.rewound&&r.rewound?'Looked again: the other hub is still at an older version.':g.state==='paused'?'Started again.':'Paused. Nothing crosses until you start it again.')});
  const drop=el('button','Unlink','danger-ghost sm');drop.type='button';drop.id='peer-unlink';
  drop.onclick=busyHandler(drop,async()=>{if(!await askYesNo({title:`Unlink this project from ${g.name}?`,text:'Both hubs keep their copy as it is, and nothing crosses any more.',yes:'Unlink project',danger:true}))return;await api('peer_link_remove',{project_id:project});await renderPeerHubs();notice('Unlinked.')});
  acts.append(sync,pause,drop);out.push(acts);
  const d=el('details');d.id='peer-link-settings';d.append(el('summary','Settings and a new code'),...peerLinkForm(g,project,g));out.push(d);
  return out;
}
/* The other hub was restored from a backup (1.237.0): nothing crossed, and the owner sends this hub's version or takes theirs. */
function peerRewound(g,project,edit){
  const w=g.rewound,box=el('div',undefined,'banner banner-warn'),c=el('div');box.id='peer-rewound';box.append(c);c.style.minWidth='0';c.style.overflowWrap='anywhere';   // one column: a banner lays its own children side by side
  c.append(el('p',(w.kind==='older'?`${g.name} went back to an older version: it is at revision ${w.rev}, and this hub had already seen its revision ${w.seen}.`
    :`${g.name} went back to an older version: its revision ${w.seen} is not the save this hub had seen under that number.`)+' It was probably restored from a backup. Its older files were not taken in, and nothing crosses until you choose:'));
  const ul=el('ul');for(const [path,what] of w.files.slice(0,20))ul.append(el('li',`${path} (${what})`));
  if(w.count>20)ul.append(el('li',`and ${w.count-20} more`));c.append(ul);
  if(w.files.some(f=>f[1]==='only there'))c.append(el('p',`Files that are only there are ${g.name}'s own: they stay there, whichever you choose.`,'small-note'));
  if(!edit)return box;
  const a=el('div',undefined,'actions start');
  const answer=(id,label,title,text,yes,keep,done)=>{const b=el('button',label,'sm');b.type='button';b.id=id;
    b.onclick=busyHandler(b,async()=>{if(!await askYesNo({title:title,text:text,yes:yes}))return;const r=await api('peer_link_resolve',{project_id:project,keep});await renderPeerHubs();
      notice(r.rewound?'The other hub changed since you looked. Check the files again.':r.last_error?'Not done yet: '+r.last_error:done)});a.append(b)};
  if(w.mine)answer('peer-back-mine','Send our newer version',`Send this hub's version to ${g.name}?`,`This hub's version of these files goes to ${g.name}, and files deleted here are removed there too. Files that are only there stay. Its version stays in its history.`,'Send our version','mine','Sent. Both hubs have this hub\'s version.');
  if(w.theirs)answer('peer-back-theirs','Take their version',`Take ${g.name}'s older version?`,`${g.name}'s version of these files comes in as a new revision, and files that are not there any more are removed here. This hub's version stays in History.`,'Take their version','theirs','Taken in as a new revision. This hub\'s version is in History.');
  c.append(a);return box;
}
function peerLinkForm(g,project,link){
  const s=(link||g).settings||{},ch=g.choices||{};
  const code=document.createElement('textarea');code.id='peer-code';code.rows=2;code.spellcheck=false;code.placeholder='aihub-share-1.…';code.autocomplete='off';
  const name=peerInput('peer-name',link?link.name:'','Like Office hub');name.maxLength=60;
  const dir=peerSelect('peer-direction',PEER_DIRECTIONS,s.direction||'both','Which way changes go');
  const inc=peerSelect('peer-incoming',PEER_INCOMING,s.incoming||'apply','The other hub\'s changes');
  const con=peerSelect('peer-conflict',PEER_CONFLICT,s.on_conflict||'pause','When both hubs changed the same lines');
  const hold=document.createElement('input');hold.type='checkbox';hold.id='peer-hold';hold.checked=!!s.hold_deploys;const hl=el('label');hl.append(hold,' A home computer gets the other hub\'s changes only after a yes in Settings, Approvals');
  const ex=document.createElement('textarea');ex.id='peer-exclude';ex.rows=2;ex.spellcheck=false;ex.placeholder='One per line, like build/ or *.pdf';ex.value=(s.exclude||[]).join('\n');
  const poll=peerInput('peer-poll',s.poll||60,'','number');poll.min=String((ch.poll||[30])[0]);poll.max=String((ch.poll||[30,3600])[1]);
  const local=document.createElement('input');local.type='checkbox';local.id='peer-local';local.checked=!!(link&&link.allow_local);const ll=el('label');ll.append(local,' Allow my own network (the other hub is on a private address of yours)');
  const pair=el('div',undefined,'field-pair');pair.append(peerField('Which way',dir),peerField('The other hub\'s changes',inc));
  const pair2=el('div',undefined,'field-pair');pair2.append(peerField('When both hubs changed the same lines',con),peerField('Seconds between looks',poll));
  const save=el('button',link?'Save settings':'Link','primary sm');save.type='button';save.id='peer-link-save';
  save.onclick=busyHandler(save,async()=>{
    const settings={direction:dir.value,incoming:inc.value,on_conflict:con.value,hold_deploys:hold.checked,exclude:ex.value.split('\n').map(x=>x.trim()).filter(Boolean),poll:Number(poll.value)||60};
    const args={project_id:project,settings,allow_local:local.checked};if(code.value.trim())args.code=code.value.trim();if(name.value.trim())args.name=name.value.trim();
    await api('peer_link_set',args);code.value='';await renderPeerHubs();
    notice(link?(args.code?'Saved with the new code.':'Saved.'):'Linked. Files on one side only cross now; a file that differs on both sides waits for you to keep one.');
  });
  const out=[];
  out.push(el('p',link?'Paste a new code only when the other hub made a new share for this project (its old key stopped working).':'Paste the share code the other hub showed when its owner shared the project. This project then keeps a copy in step with it: files on one side only cross, and a file that differs on both sides waits for you to keep one. Files the hub keeps private, like keys, databases and archives, never cross.','muted small-note'));
  out.push(peerField('Share code',code),peerField('A name for the other hub',name),pair,pair2,peerField('Never cross (paths)',ex),hl,ll);
  if(ch.multi)out.push(el('p','On a hub for more than one person the other hub\'s changes wait for a yes, and so do their deploys, unless you change it here.','muted small-note'));
  const a=el('div',undefined,'actions start');a.append(save);out.push(a);
  return out;
}
