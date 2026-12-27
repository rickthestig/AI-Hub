/* What is open to the outside (hub 1.270.0; hubstore/open_doors.py, hubweb/open_ops.py, docs/open-to-the-outside.md): the first page of Settings, Security. Every share
   link, page, address, key and service that lets somebody in, those that deserve a look first, each with Close: its own operation, after a question that says what
   stops. A row that was closed stays where it is and says so until the page is read again. Below it, what the hub sends to. Status has the number.
   Owners, security admins and auditors. Every top-level name starts with openDoor or OPEN_DOOR. */
const OPEN_DOOR_MARKS={gone:['Opened by someone who left','Nobody on this hub has that name now. Ask whether it is still needed.'],unused:['Not used for 30 days','If nobody needs it, close it.'],noend:['No end date','It stays open until somebody closes it.']};
const OPEN_DOOR_STATES={on:'on',paused:'paused',fails:'does not get through'};
let openDoorSeq=0,openDoorLast=null,openDoorClosed={},openDoorOrder=null;   // openDoorClosed: what was closed on this page, by door, until it is read again on purpose
function openDoorMay(op){return typeof portalMay!=='function'||portalMay(op)}
function openDoorBuild(){
  if($('settings-open-doors')||typeof settingsPanel!=='function'||!$('settings-pane-security'))return $('settings-open-doors');
  const p=settingsPanel('security','settings-open-doors','Open to the outside','Every way into this hub that somebody opened: what it lets in, who opened it, when it was last used and when it ends.'),body=el('div');
  body.id='open-doors-body';p.append(body);p.hidden=true;return p;
}
function openDoorGo(go){
  if(!go)return null;
  if(go.tab&&typeof openHubSettings==='function')return ()=>openHubSettings(go.tab,go.panel);
  if(go.view==='connections'&&typeof connections==='function')return ()=>connections();
  if(go.view==='week'&&typeof calendarFeedOpen==='function')return ()=>calendarFeedOpen();
  if(go.page)return ()=>{location.href=go.page};
  if(go.project&&typeof openProject==='function')return async()=>{await openProject(go.project);showPane('settings');const n=$(go.panel);if(n&&!n.hidden&&typeof revealIn==='function'){revealIn(n);n.scrollIntoView({block:'start'})}};
  return null;
}
/* What a row says under its name (pure words; portal_tests/open_doors_test.js). */
function openDoorFacts(d){
  const out=[d.by?'opened by '+d.by+(d.made?' '+ago(d.made):''):d.made?'since '+fmtDate(d.made):''];
  out.push(!d.last_known?'last use not recorded':d.last?'last used '+ago(d.last):'never used');
  out.push(d.ends?(d.ends-Date.now()/1000<86400?'ends '+fmtDateTime(d.ends):'ends '+fmtDate(d.ends)):'no end');
  return out.filter(Boolean).join(' · ');
}
function openDoorButton(text,cls,fn,label){const b=el('button',text,(cls?cls+' ':'')+'sm');b.type='button';if(label)b.setAttribute('aria-label',label);b.onclick=busyHandler(b,fn);return b}
function openDoorRow(d){
  const row=el('div',undefined,'token-row open-door'),info=el('span',undefined,'row-info'),acts=el('span',undefined,'row-actions'),head=el('strong',d.name),closed=openDoorClosed[d.id];
  row.dataset.door=d.id;info.append(head,el('small',[d.kind_name,d.project_name].filter(Boolean).join(' · '),'muted'),el('span',d.lets,'open-door-lets'),el('small',openDoorFacts(d),'muted'));
  if(closed)info.append(el('small','Closed. Nothing comes in this way now.','open-door-closed'));
  else{
    if(d.state!=='open')info.append(el('small',(d.state==='switch'?'Closed by its switch: ':'Does not answer now: ')+d.why+'.','open-door-shut'));
    else for(const m of d.marks||[])if(OPEN_DOOR_MARKS[m]){const p=pill(OPEN_DOOR_MARKS[m][0],m==='noend'?'neutral':'warn');p.title=OPEN_DOOR_MARKS[m][1];info.append(p)}
    if(d.close)acts.append(openDoorButton(d.kind==='tracker'?'Pause':'Close','',async()=>{
      if(!await askYesNo({title:(d.kind==='tracker'?'Pause ':'Close ')+d.name+'?',text:d.close.says,yes:d.kind==='tracker'?'Pause it':'Close it',danger:true}))return;
      await api(d.close.op,d.close.args);openDoorClosed[d.id]=true;notice(d.name+(d.kind==='tracker'?' is paused.':' is closed.'));openDoorDraw();await openDoorLoad(true);
      const at=document.querySelector(`[data-door="${CSS.escape(d.id)}"] strong`);if(at&&at.closest('.open-door')){at.tabIndex=-1;at.focus()}
    },(d.kind==='tracker'?'Pause ':'Close ')+d.name));
  }
  const go=openDoorGo(d.go);if(go)acts.append(openDoorButton('Open','ghost',go,'Open where '+d.name+' is set'));
  row.append(info,acts);return row;
}
/* The rows to show: what the hub said, and what was closed on this page, at its old place. */
function openDoorRows(was,now){
  if(!was)return now;
  const by=new Map(now.map(d=>[d.id,d])),out=[],had=new Set();
  was.forEach(d=>{const n=by.get(d.id);if(n||openDoorClosed[d.id]){out.push(n||d);had.add(d.id)}});   // the order stays as it was, so nothing jumps under the hand
  return out.concat(now.filter(d=>!had.has(d.id)));
}
function openDoorSum(g){
  if(!g.open&&!g.keys)return 'Nothing is open to the outside.';
  const a=g.open?`${countNoun(g.open,'way')} in for people and services outside`:'Nothing is open to people or services outside',b=g.keys?countNoun(g.keys,'key')+' of computers and connected apps':'';
  return a+(b?(g.open?', and ':'. ')+b:'')+'.'+(g.look?` ${g.look===1?'One deserves':g.look+' deserve'} a look.`:'');
}
function openDoorDraw(){
  const body=$('open-doors-body'),g=openDoorLast;if(!body||!g)return;
  const out=[el('p',openDoorSum(g),'open-doors-sum')];
  if(g.unread.length)out.push(el('p',`The hub could not read: ${g.unread.join(', ')}. What is open there is not on this page.`,'warn-text small-note'));
  if(g.hidden)out.push(el('p',`${g.hidden} more ${g.hidden===1?'is':'are'} in projects or settings you may not open. An owner sees ${g.hidden===1?'it':'them'}.`,'muted small-note'));
  const acts=el('div',undefined,'actions start'),pages=g.pages||{};
  if(g.can_close_pages){
    const said=[pages.share?countNoun(pages.share,'share link'):'',pages.progress?countNoun(pages.progress,'progress page'):'',pages.online?countNoun(pages.online,'page')+' online':''].filter(Boolean).join(', ').replace(/, ([^,]*)$/,' and $1');
    acts.append(openDoorButton('Close every link and page','',async()=>{
      if(!await askYesNo({title:'Close every link and page?',text:`${said} ${(pages.share||0)+(pages.progress||0)+(pages.online||0)===1?'stops':'stop'} at once. This turns off Pages people outside can open${pages.online?', and pages online':''}. When an owner turns that on again, each opens again, so close by itself what should stay closed.`,yes:'Close them all',danger:true}))return;
      await api('share_links_hub_set',{on:false});notice('Closed. No share link and no progress page opens now.');await openDoorLoad(true);
    }));
  }
  acts.append(openDoorButton('Look again','ghost',async()=>{openDoorClosed={};await openDoorLoad()}));out.push(acts);
  if(!openDoorOrder)openDoorOrder=Object.keys(g.groups||{}).filter(k=>g.doors.some(d=>d.group===k&&d.state==='open'&&d.marks.length));   // hub 1.280.1: a group with something to look at first; the order stays after a press here
  const groups=Object.entries(g.groups||{}),first=k=>openDoorOrder.includes(k)?0:1;
  for(const [group,title] of groups.sort((a,b)=>first(a[0])-first(b[0]))){
    const rows=g.doors.filter(d=>d.group===group);if(!rows.length)continue;
    const box=el('div',undefined,'rows open-doors-rows');for(const d of rows)box.append(openDoorRow(d));
    out.push(el('h4',`${title} (${rows.length})`),box);
  }
  if(g.more)out.push(el('p',`${g.more} more are not listed here. Close some of these, then look again.`,'muted small-note'));
  if(!g.doors.length)out.push(el('p','Share links, progress pages, addresses that start work and keys show here as soon as somebody makes one.','muted small-note'));
  if(g.sends.length){
    const box=el('div',undefined,'rows open-doors-rows');
    for(const s of g.sends){
      const row=el('div',undefined,'token-row open-door'),info=el('span',undefined,'row-info'),acts=el('span',undefined,'row-actions'),go=openDoorGo(s.go);
      info.append(el('strong',s.name),el('small',[s.kind,s.to&&s.to!==s.name?s.to:'',s.project_name,OPEN_DOOR_STATES[s.state]||s.state,s.last?'last '+ago(s.last):'nothing yet'].filter(Boolean).join(' · '),'muted'));
      if(s.why)info.append(el('small',s.why,'open-door-shut'));
      if(go)acts.append(openDoorButton('Open','ghost',go,'Open where '+s.name+' is set'));row.append(info,acts);box.append(row);
    }
    out.push(el('h4',`The hub sends to (${g.sends.length})`),el('p','These let nobody in. The hub calls them.','muted small-note'),box);
  }
  body.replaceChildren(...out);
  if(typeof fold==='function')body.querySelectorAll('.open-doors-rows').forEach((b,i)=>fold(b,{keep:8,noun:'rows',key:'open-doors-'+i}));
}
/* keep: read again after a press here, with every row at its place. */
async function openDoorLoad(keep){
  const p=openDoorBuild()||$('settings-open-doors');if(!p)return;
  if(!openDoorMay('open_doors')){p.hidden=true;return}
  const seq=++openDoorSeq;let g;
  try{g=await api('open_doors')}catch(e){
    if(seq!==openDoorSeq)return;
    if(!panelNote(p,e,'what is open',()=>openDoorLoad(keep))&&!openDoorLast)p.hidden=true;
    return;
  }
  if(seq!==openDoorSeq)return;
  panelNote(p);
  if(!keep){openDoorClosed={};openDoorOrder=null}
  if(keep&&openDoorLast)g.doors=openDoorRows(openDoorLast.doors,g.doors);
  openDoorLast=g;p.hidden=false;openDoorDraw();
}
/* What deserves a look, with the keys by themselves: they are not in the figure above it (hub 1.280.1). */
function openDoorLook(g){const k=g.look_keys||0,w=g.look-k;return g.look?[w?String(w):'',k?countNoun(k,'key'):''].filter(Boolean).join(' and ')+' to look at':''}
/* The figure on Status: only while something is open to people or services outside. */
async function openDoorTile(grid,seq,still){
  if(!openDoorMay('open_doors'))return;
  const g=await api('open_doors',{brief:true}).catch(()=>null);
  if(!g||!still(seq))return;
  for(const n of grid.querySelectorAll('[data-open-doors]'))n.remove();
  if(!g.open)return;
  const t=stat('open to the outside',g.open,g.look?'warn':'',{sub:openDoorLook(g)||'pages, addresses and services'});
  t.dataset.openDoors='1';grid.append(typeof popupTile==='function'?popupTile(t,'settings:security/settings-open-doors','See what is open'):t);
}
