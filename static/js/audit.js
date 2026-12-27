/* The audit trail (hub 1.40.0; the store is hubstore/audit_trail.py, what is recorded is hubweb/audit_web.py) on Settings, Security: every
   change and every refused call on the hub, with the person, key, agent, session, computer and network address behind it. Search and
   filters, a live feed, Load older, export as CSV or JSON, the chain check, and the owner's settings: whether reads by keys are recorded, how
   long entries are kept, and a syslog server or webhook that gets a copy of each new entry. settings-page.js builds the panel (#settings-audit
   holding #audit-list) and calls auditTrailLoad when the Security tab opens; both looks load this script before settings-page.js. Every
   top-level name here starts with auditTrail or AUDIT_TRAIL. Entries hold text that agents and other people wrote (project and file names,
   sessions, client names): it is only ever shown as text.
   Refusals and failures (hub 1.83.0): each says why (detail.reason, in words from AUDIT_TRAIL_REASONS, and the hub's own message), the
   Result filter has "Refused or failed", a Reason filter narrows them, and a line above the list counts the last seven days' problems by
   reason, with a button for each that filters to it. */
const AUDIT_TRAIL_WORDS={checkpoint:'Saved files',patch_files:'Changed files',restore_revision:'Restored a revision',create_project:'Made a project',
  project_archive:'Archived a project',project_look_set:'Changed a project\'s group, colour or mark',project_sort_set:'Put projects into groups',look_limit_set:'Changed how much may wait for you',me_look_limit_set:'Changed how much may wait for you',board_task_go:'Sent a waiting board task now',plan_room_set:'Changed which plans may be used when there is room',board_room_set:'Marked board tasks: when there is room',routine_room_set:'Marked a routine: when there is room',project_delete:'Deleted a project',project_bin_back:'Brought a project back from the bin',project_bin_remove:'Removed projects from the bin for good',project_bin_cleared:'The bin let a project go after 30 days',memory_save:'Saved a memory',memory_delete:'Deleted a memory',undo_restore:'Brought back a deleted item',take_out_make:'Asked to take work back out',new_packages_set:'Changed the look at new packages',new_packages_everywhere:'Switched on the look at new packages in many projects',new_packages_yes:'Said yes to new packages',new_packages_forget:'Took back a yes to a package',new_packages_names_set:'Changed the package names for every project',memory_rename:'Renamed a memory',memory_move:'Moved a memory',memory_batch:'Changed several memories',memory_import:'Imported memories',bring_in_save:'Brought in memories',suggestion_look:'Looked through a finished session',suggestion_stop:'Stopped looking through a session',suggestion_keep:'Kept a suggestion',suggestion_drop:'Dropped a suggestion',suggestions_set:'Changed who looks at finished sessions',computer_use_set:'Said whether a computer is always on',client_updates_set:'Changed whether computers update by themselves',client_updates_again:'Had computers try an update again',client_updates_leave:'Left an update as it is',me_client_updates_set:'Changed whether their computers update by themselves',me_client_updates_again:'Had their computers try an update again',me_client_updates_leave:'Left an update of their computers as it is',me_computer_use_set:'Said whether a computer is always on',computer_wake:'Woke a computer',app_errors_watch:'Changed whether an app\'s log is looked at for new errors',app_errors_set:'Ignored an error in an app\'s log, or put it back',app_errors_task:'Put an error of an app\'s log on the board',
  break_in_set:'Changed the break-in test of a project',break_in_start:'Started a break-in test',break_in_check:'Tried known holes of an app again',break_in_stop:'Stopped a break-in test',break_in_hole_set:'Ignored a hole of an app, or put it back',break_in_task:'Put a hole of an app on the board',unsaved_save:'Asked a computer to save a project folder',me_unsaved_save:'Asked a computer to save a project folder',unsaved_cancel:'Took back a request to save a folder',me_unsaved_cancel:'Took back a request to save a folder',unsaved_switch:'Changed whether a computer says what is not saved',me_unsaved_switch:'Changed whether a computer says what is not saved',unsaved_hours_set:'Changed when Home speaks of unsaved work',local_undo_ask:'Asked a computer to bring files back, or changed what it keeps for that',local_undo_cancel:'Took back an undo request to a computer',me_computer_wake:'Woke a computer',me_local_undo_ask:'Asked a computer to bring files back, or changed what it keeps for that',me_local_undo_cancel:'Took back an undo request to a computer',computer_wake_set:'Changed when the hub wakes a computer',me_computer_wake_set:'Changed when the hub wakes a computer',calendar_feed_make:'Made a calendar address',calendar_feed_renew:'Made a new calendar address',calendar_feed_names:'Changed what the calendar feed shows',calendar_feed_off:'Turned the calendar feed off',calendar_feed_read:'Read a calendar feed',outside_make:'Made an address for work from outside',outside_set:'Changed an address for work from outside',outside_loosen:'Let more through an address for work from outside',outside_renew:'Made a new way in for work from outside',outside_on:'Turned an address on, or let it listen',outside_off:'Turned an address off',outside_remove:'Removed an address',outside_call_act:'Started or left what came from outside',outside_call:'Called an address for work from outside',outside_started:'Work started from outside',thinking_rules_set:'Changed how hard agents think',thinking_task_set:'Chose how hard agents think on a task',outside_off_itself:'An address turned itself off',progress_make:'Made a progress page',progress_set:'Changed a progress page',progress_note:'Wrote on a progress page',progress_renew:'Made a new address for a progress page',progress_copy:'Copied the address of a progress page',progress_off:'Turned a progress page off',progress_remove:'Removed a progress page',progress_page_open:'Opened a progress page',online_put:'Put a page online',online_update:'Updated a page that is online',online_set:'Changed a page online, or put it back',online_down:'Took a page down',online_remove:'Removed a page that was online',online_hub_set:'Set the address or the switch for pages online',suggest_keep:'Offered a suggestion',cost_limit_set:'Set a price limit on board work',cost_go_on:'Let board work go on past its price',circle_answer:'Said how a run that went in circles goes on',cost_count_set:'Chose whether board work is counted',plan_set:'Wrote down a plan',plan_delete:'Removed a plan',find_start:'Searched the conversations on their computers',tool_list_set:'Changed the list of tools and permissions',tool_list_back:'Went back to an earlier list of tools and permissions',me_bring_in_save:'Brought in memories',memory_version_restore:'Brought back an earlier or deleted memory',memory_history_clear:'Removed a memory\'s earlier versions for good',me_memory_restore:'Brought back an earlier or deleted memory',skill_publish:'Published a skill',
  handoff_create:'Handed work to a computer',handoff_prompt:'Sent a quick task',handoff_to_device:'Handed work to a computer',lock_files:'Locked files',unlock_files:'Unlocked files',
  lock_break:'Broke a lock',scratchpad_post:'Posted to the scratchpad',tokens_create:'Made a key',tokens_revoke:'Removed a key',key_policy:'Changed a key',
  key_check:'Key turned away',request_refused:'Request turned away',refused_calls_left_out:'More refused calls, counted',sign_in:'Signed in to the portal',
  sign_in_denied:'Turned down an app',portal_sign_out:'Signed out of the portal',app_register:'An app asked to connect',app_connected:'An app connected',
  app_token:'An app got a key',computer_key_asked:'A computer asked for a key',computer_key_issued:'A computer got a key',first_run_setup:'First-run setup',
  project_download:'Downloaded a project',audit_trail_export:'Exported the audit trail',audit_trail_settings_set:'Changed the audit trail settings',
  audit_trail_forward_test:'Sent a test entry',secret_found:'Possible secret found',secret_check_settings_set:'Changed the secret checks',planted_found:'Text to look at',planted_fine:'Said a marked text is fine',planted_settings_set:'Changed the hold on marked skills',
  secret_check_project_set:'Changed a project\'s secret checks',
  agents_stop:'Stopped every agent',agents_resume:'Let agents run again',guardrail_key_set:'Changed a key\'s guardrails',guardrail_person_set:'Changed a person\'s guardrails',
  guardrails_default_set:'Changed the default guardrails',agent_status:'Agent status',get_project:'Opened a project',read_file:'Read a file',list_projects:'Listed projects',
  task_failed:'A deploy or run failed on a computer',handoff_failed:'A computer could not do handed work',handoff_declined:'A computer declined handed work',
  prompt_handoff_failed:'An agent could not do a quick task',prompt_handoff_declined:'A quick task was declined',board_needs_you:'A board task needs you',
  git_link_failed:'The Git link could not sync',git_link_paused:'The Git link paused on a conflict',git_checks_failed:'Checks failed in Git',
  routine_failed:'A routine could not be sent',backup_failed:'A backup failed',offsite_copy_failed:'An off-disk copy failed',approval_declined:'Declined in Approvals'};
const AUDIT_TRAIL_REASONS={permission:'Not allowed',guardrail:'Guardrail',rate_limited:'Too many calls',locked:'Locked by someone else',secret:'Possible secret',
  stale_base:'Out of date: saved on an older revision',removal_guard:'Removal needs a yes',legal_hold:'Legal hold',git_link:'Git link rule',quota:'Storage quota',
  save_check:'A save check',key:'Key turned away',sign_in:'Sign-in',declined:'Declined',deploy:'Deploy or run',handoff:'Handed work',board:'Agent board',
  git:'Git sync or checks',routine:'Routine',backup:'Backup',invalid:'Bad request',error:'Error',many_refused:'Many refused calls'};
const AUDIT_TRAIL_OUTCOMES={ok:['done','success'],refused:['refused','danger'],failed:['failed','warn']};
const AUDIT_TRAIL_VIA={rpc:'API',mcp:'MCP tool',http:'web',hub:'the hub','earlier log':'older portal log',test:'test',computer:'a computer',board:'the agent board',
  git:'the Git link',routine:'a routine',approvals:'Approvals'};
const AUDIT_TRAIL_READS=[['auto','Automatic: on when more than one person uses the hub'],['on','Always'],['off','Never']];
const AUDIT_TRAIL_PAGE=50,AUDIT_TRAIL_LIVE_MS=3000;
let auditTrailNow={built:false,newest:0,oldest:0,seq:0,timer:0,live:false,typing:0,shownUrl:'',names:{}};
function auditTrailInput(id,type,placeholder){const i=document.createElement('input');i.id=id;i.type=type||'text';i.autocomplete='off';i.spellcheck=false;if(placeholder)i.placeholder=placeholder;return i}
function auditTrailSelect(id,options){const s=document.createElement('select');s.id=id;for(const [v,t] of options){const o=el('option',t);o.value=v;s.append(o)}return s}
function auditTrailLabel(text,control){const l=el('label',text);l.append(control);return l}
function auditTrailList(id,values){
  let d=$(id);if(!d){d=document.createElement('datalist');d.id=id;document.body.append(d)}
  d.replaceChildren(...values.map(v=>{const o=document.createElement('option');o.value=v;return o}));
}
function auditTrailBuild(){
  if(auditTrailNow.built)return true;
  const panel=$('settings-audit'),list=$('audit-list');if(!panel||!list)return false;
  auditTrailNow.built=true;
  const intro=panel.querySelector('p');
  if(intro)intro.textContent='Every change and every refused call on this hub: who made it (person, key, agent and session), from which address, and what happened. Each entry is chained to the one before it, so a changed or removed entry shows.';
  // Search and Live
  const row=el('div',undefined,'search-row audit-search-row'),box=el('div',undefined,'search-box audit-search');
  const q=auditTrailInput('audit-trail-q','search','Search: file, project, key, session, address…');q.setAttribute('aria-label','Search the audit trail');box.append(q);
  const live=el('button','Live');live.id='audit-trail-live';live.type='button';live.setAttribute('aria-pressed','false');live.title='Show new entries as they come in';
  row.append(box,live);
  // Filters
  const filters=el('div',undefined,'audit-filters');filters.id='audit-trail-filters';
  const outcome=auditTrailSelect('audit-trail-outcome',[['','Any result'],['ok','Went through'],['problems','Refused or failed'],['refused','Refused'],['failed','Failed']]);
  const reason=auditTrailSelect('audit-trail-reason',[['','Any reason'],...Object.entries(AUDIT_TRAIL_REASONS)]);
  const kind=auditTrailSelect('audit-trail-kind',[['','Everything'],['change','Changes'],['read','Reads'],['sign-in','Sign-ins and keys']]);
  const who=auditTrailInput('audit-trail-who','text','Person, key, agent, computer, session or address');who.setAttribute('list','audit-trail-who-list');
  const project=auditTrailSelect('audit-trail-project',[['','Every project']]);
  const op=auditTrailInput('audit-trail-op','text','For example checkpoint');op.setAttribute('list','audit-trail-op-list');
  const since=auditTrailInput('audit-trail-since','date'),until=auditTrailInput('audit-trail-until','date');
  filters.append(auditTrailLabel('Result',outcome),auditTrailLabel('Reason',reason),auditTrailLabel('Kind',kind),auditTrailLabel('Who',who),auditTrailLabel('Project',project),
    auditTrailLabel('Operation',op),auditTrailLabel('From',since),auditTrailLabel('To',until));
  // Export and the chain check
  const acts=el('div',undefined,'actions start');
  const csv=el('button','Export CSV');csv.type='button';csv.id='audit-trail-csv';
  const json=el('button','Export JSON');json.type='button';json.id='audit-trail-json';
  const check=el('button','Check the chain');check.type='button';check.id='audit-trail-verify';
  acts.append(csv,json,check);
  const state=el('p','','muted small-note audit-state');state.id='audit-trail-state';
  const signing=el('p','','muted small-note audit-state');signing.id='audit-trail-signing';
  const chain=el('p','','result audit-chain');chain.id='audit-trail-chain';chain.setAttribute('aria-live','polite');
  list.className='audit-entries';list.setAttribute('aria-label','Audit trail entries');
  const problems=el('div',undefined,'audit-problems');problems.id='audit-trail-problems';problems.setAttribute('aria-live','polite');
  list.before(row,filters,problems,acts,state,signing,chain);
  const older=el('button','Load older');older.type='button';older.id='audit-trail-older';older.hidden=true;
  const olderRow=el('div',undefined,'actions start audit-older');olderRow.append(older);list.after(olderRow);
  olderRow.after(auditTrailSettingsBuild());
  // Wiring
  const reload=()=>{clearTimeout(auditTrailNow.typing);auditTrailNow.typing=setTimeout(()=>auditTrailRefresh().catch(e=>notice(e.message,true)),300)};
  q.oninput=reload;who.oninput=reload;op.oninput=reload;
  for(const c of [outcome,reason,kind,project,since,until])c.onchange=reload;
  live.onclick=()=>auditTrailLive(!auditTrailNow.live);
  older.onclick=busyHandler(older,auditTrailOlder);
  csv.onclick=busyHandler(csv,()=>auditTrailExport('csv'));json.onclick=busyHandler(json,()=>auditTrailExport('json'));
  check.onclick=busyHandler(check,auditTrailVerify);
  document.addEventListener('visibilitychange',()=>{if(!document.hidden&&auditTrailNow.live)auditTrailPoll()});
  return true;
}
function auditTrailSettingsBuild(){
  const d=document.createElement('details');d.id='audit-trail-settings';
  d.append(el('summary','Recording, keeping and forwarding'));
  const body=el('div'),form=el('form');form.id='audit-trail-settings-form';
  const reads=auditTrailSelect('audit-trail-reads',AUDIT_TRAIL_READS);
  const days=auditTrailInput('audit-trail-days','number');days.min=1;days.max=3650;
  const rows=auditTrailInput('audit-trail-rows','number');rows.min=10000;rows.max=5000000;rows.step=10000;
  const host=auditTrailInput('audit-trail-syslog-host','text','logs.example.com (empty: off)');
  const port=auditTrailInput('audit-trail-syslog-port','number','514');port.min=1;port.max=65535;
  const proto=auditTrailSelect('audit-trail-syslog-proto',[['udp','UDP'],['tcp','TCP'],['tls','TLS (encrypted)']]);
  const url=auditTrailInput('audit-trail-webhook-url','url','https://siem.example.com/collector (empty: off)');
  const header=auditTrailInput('audit-trail-webhook-header','password','Authorization: Splunk … (optional)');header.autocomplete='new-password';
  const grid=(...kids)=>{const g=el('div',undefined,'audit-grid');g.append(...kids);return g};
  const save=el('button','Save','primary');save.type='submit';save.id='audit-trail-save';
  const test=el('button','Send a test entry');test.type='button';test.id='audit-trail-test';
  const acts=el('div',undefined,'actions start');acts.append(save,test);
  const forward=el('div',undefined,'audit-forward');forward.id='audit-trail-forward';
  const warn=el('p','','result audit-warn');warn.id='audit-trail-warn';
  form.append(grid(auditTrailLabel('Record reads by keys too',reads),auditTrailLabel('Keep entries for (days)',days),auditTrailLabel('Keep at most (entries)',rows)),
    el('p','Reads from this portal are never recorded. Routine check-ins by computers (asking for work, reporting they are alive) are left out unless refused.','muted small-note'),
    el('h4','Send a copy of each new entry'),
    grid(auditTrailLabel('Syslog server',host),auditTrailLabel('Port',port),auditTrailLabel('Protocol',proto)),
    grid(auditTrailLabel('Webhook address',url),auditTrailLabel('Webhook header',header)),
    el('p','Each entry goes to syslog as one RFC 5424 line (facility log audit) and to the webhook as JSON, in batches, from the moment you save. Use Export for older entries. Leave the header empty to keep the saved one.','muted small-note'),
    acts,forward,warn);
  form.onsubmit=busyHandler(save,auditTrailSettingsSave);
  test.onclick=busyHandler(test,async()=>{
    const out=await api('audit_trail_forward_test');
    notice(Object.entries(out).map(([k,v])=>(k==='syslog'?'Syslog: ':'Webhook: ')+(v==='sent'?'sent':v)).join(' · '),Object.values(out).some(v=>v!=='sent'));
  });
  body.append(form);d.append(body);
  return d;
}
function auditTrailFilters(){
  const v=id=>$(id).value.trim(),day=(id,next)=>{const s=$(id).value;if(!s)return null;const t=new Date(s+'T00:00');if(next)t.setDate(t.getDate()+1);return t.getTime()/1000};
  const f={q:v('audit-trail-q'),outcome:v('audit-trail-outcome'),reason:v('audit-trail-reason'),kind:v('audit-trail-kind'),who:v('audit-trail-who'),project:v('audit-trail-project'),op:v('audit-trail-op')};
  for(const k of Object.keys(f))if(!f[k])delete f[k];
  const since=day('audit-trail-since'),until=day('audit-trail-until',true);
  if(since!==null)f.since=since;if(until!==null)f.until=until;
  return f;
}
function auditTrailProjectName(id){return auditTrailNow.names[id]||id}
function auditTrailWhat(e){
  const words=AUDIT_TRAIL_WORDS[e.op]||e.op.replace(/_/g,' ');
  const target=e.target&&e.target!==e.project?e.target:'';
  return target?words+': '+target:words;
}
function auditTrailWho(e){
  return [e.person,e.key_label&&e.key_label!==e.person?e.key_label:'',e.agent,e.computer,e.session?'session '+e.session:'',e.address?'from '+e.address:'',
    e.via?'via '+(AUDIT_TRAIL_VIA[e.via]||e.via):''].filter(Boolean).join(' · ')||'Nobody signed in';
}
function auditTrailReason(e){const r=(e.detail||{}).reason;return r?AUDIT_TRAIL_REASONS[r]||String(r).replace(/_/g,' '):''}
function auditTrailDetail(e){
  const d=e.detail||{},parts=[];
  if(d.why&&e.outcome==='ok')parts.push(String(d.why));   // a refusal's or failure's why has its own line
  if(e.project)parts.push('project '+auditTrailProjectName(e.project));
  for(const k of ['files','deleted','edits','paths']){
    const f=d[k];if(!f||!f.count)continue;
    parts.push(`${k==='deleted'?'removed ':''}${f.count} ${f.count===1?'file':'files'}: ${f.first.join(', ')}${f.count>f.first.length?', …':''}`);
  }
  for(const [k,v] of Object.entries(d)){
    if(['why','reason','files','deleted','edits','paths','status','name','project_id'].includes(k)||v===''||v===null||typeof v==='object'&&!Array.isArray(v))continue;
    parts.push(k.replace(/_/g,' ')+' '+(Array.isArray(v)?v.join(', '):String(v)));
    if(parts.length>=9)break;
  }
  if(d.status&&e.outcome!=='ok')parts.push('answered '+d.status);
  return parts.join(' · ');
}
function auditTrailEntry(e,fresh){
  const item=el('div',undefined,'audit-entry outcome-'+e.outcome+(fresh?' is-new':''));item.dataset.id=e.id;
  const top=el('div',undefined,'audit-top'),[word,tone]=AUDIT_TRAIL_OUTCOMES[e.outcome]||[e.outcome,'neutral'];
  top.append(pill(word,tone),el('strong',auditTrailWhat(e),'audit-op'));
  if(e.outcome!=='ok'&&auditTrailReason(e))top.append(pill(auditTrailReason(e),'neutral'));
  if(e.kind==='read')top.append(pill('read','info'));else if(e.kind==='sign-in')top.append(pill('sign-in','info'));
  const when=timeEl(e.at,'both');when.classList.add('audit-when');top.append(when);
  item.append(top,el('p',auditTrailWho(e),'audit-who'));
  const why=(e.detail||{}).why;if(why&&e.outcome!=='ok')item.append(el('p','Why: '+String(why),'audit-why'));
  const what=auditTrailDetail(e);if(what)item.append(el('p',what,'audit-what'));
  item.title=`Entry ${e.id}, hash ${e.hash}…`;
  return item;
}
function auditTrailEmpty(list){if(!list.children.length)list.append(el('p',Object.keys(auditTrailFilters()).length?'Nothing matches these filters.':'Nothing yet.','muted small-note audit-empty'))}
async function auditTrailRefresh(){
  const seq=++auditTrailNow.seq,list=$('audit-list');
  const out=await api('audit_trail_list',{...auditTrailFilters(),limit:AUDIT_TRAIL_PAGE});
  if(seq!==auditTrailNow.seq)return;   // the filters changed while this was on its way
  list.replaceChildren(...out.entries.map(e=>auditTrailEntry(e)));auditTrailEmpty(list);
  auditTrailNow.newest=out.entries.length?out.entries[0].id:out.head;auditTrailNow.oldest=out.entries.length?out.entries[out.entries.length-1].id:0;
  $('audit-trail-older').hidden=!out.more;
}
async function auditTrailOlder(){
  if(!auditTrailNow.oldest)return;
  const seq=auditTrailNow.seq,out=await api('audit_trail_list',{...auditTrailFilters(),before_id:auditTrailNow.oldest,limit:AUDIT_TRAIL_PAGE});
  if(seq!==auditTrailNow.seq)return;
  $('audit-list').append(...out.entries.map(e=>auditTrailEntry(e)));
  if(out.entries.length)auditTrailNow.oldest=out.entries[out.entries.length-1].id;
  $('audit-trail-older').hidden=!out.more;
}
function auditTrailShown(){const p=$('settings-audit');return !!(p&&p.offsetParent&&!document.hidden)}
async function auditTrailPoll(){
  clearTimeout(auditTrailNow.timer);
  if(!auditTrailNow.live)return;
  try{
    if(auditTrailShown()){
      const seq=auditTrailNow.seq,out=await api('audit_trail_list',{...auditTrailFilters(),after_id:auditTrailNow.newest,limit:200});
      if(seq===auditTrailNow.seq&&auditTrailNow.live){
        if(out.more)await auditTrailRefresh();   // more than a page came in: start from the newest again
        else if(out.entries.length){
          const list=$('audit-list');list.querySelector('.audit-empty')?.remove();
          list.prepend(...out.entries.slice().reverse().map(e=>auditTrailEntry(e,true)));
          auditTrailNow.newest=out.entries[out.entries.length-1].id;
          while(list.children.length>500)list.lastElementChild.remove();
          $('audit-trail-older').hidden=false;
        }
      }
    }
  }catch(e){auditTrailLive(false);notice('The live feed stopped: '+e.message,true);return}
  if(auditTrailNow.live)auditTrailNow.timer=setTimeout(auditTrailPoll,AUDIT_TRAIL_LIVE_MS);
}
function auditTrailLive(on){
  auditTrailNow.live=on;const b=$('audit-trail-live');
  if(b){b.setAttribute('aria-pressed',String(on));b.classList.toggle('primary',on);b.textContent=on?'Live: on':'Live'}
  clearTimeout(auditTrailNow.timer);if(on)auditTrailPoll();
}
async function auditTrailExport(format){
  const out=await api('audit_trail_export',{...auditTrailFilters(),format});
  const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([out.content],{type:out.mime}));a.download=out.filename;
  document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(a.href),10000);
  notice(`Exported ${out.count} ${out.count===1?'entry':'entries'}`+(out.truncated?'. There were more: narrow the dates to get the rest.':'.'),out.truncated);
}
async function auditTrailVerify(){
  const v=await api('audit_trail_verify'),box=$('audit-trail-chain');
  const s=v.signing||{},weak=v.ok&&s.state!=='signed';
  const said=s.state==='signed'?` Every entry since #${s.start+1} is signed by this hub, and all ${s.signed} signatures fit.`:s.state==='none'?' The entries are not signed yet.':` Not every signature is good: ${s.words}.`;
  box.classList.toggle('bad',!v.ok||(weak&&s.state==='partly'));
  if(v.ok)box.textContent=v.head?`The chain checks out: ${v.checked} ${v.checked===1?'entry':'entries'}, the newest is #${v.head.id} with hash ${v.head.hash}. Keep that hash somewhere else: a later check that no longer reaches it means the trail was rewritten.${said}`:'The trail is empty.';
  else if(!v.problem.id)box.textContent=`The trail did not check out: ${v.problem.why}.`;
  else box.textContent=`The chain breaks at entry #${v.problem.id}: ${v.problem.why}. ${v.checked} ${v.checked===1?'entry':'entries'} before it check out.`;
}
function auditTrailFill(s){
  const st=s.settings;
  $('audit-trail-state').textContent=[`${s.entries} ${s.entries===1?'entry':'entries'}`+(s.oldest?' since '+shortDate(s.oldest):''),
    'reads by keys '+(s.reads_now?'recorded':'not recorded')+(st.reads==='auto'?(s.multi?' (more than one person)':' (one person)'):''),
    'kept '+st.keep_days+' days, at most '+st.max_rows.toLocaleString()].join(' · ');
  const g=s.signing||{},ck=g.check;
  $('audit-trail-signing').textContent=[g.on?`Signed since ${shortDate(g.since)} with key ${g.key}`:g.why==='token'?'Entries are not signed: the hub cannot read its web token':'Signing begins with the next entry',
    ck?`last checked ${ago(ck.at)}: `+(!ck.ok?'changed, '+ck.problem:ck.words?ck.words:'all good'):'not checked yet'].join(' · ')+(g.cut?`. ${shortDate(g.cut.at)}: ${g.cut.why}`:'');
  $('audit-trail-signing').classList.toggle('audit-failing',Boolean(ck&&!ck.ok));
  $('audit-trail-reads').value=st.reads;$('audit-trail-days').value=String(st.keep_days);$('audit-trail-rows').value=String(st.max_rows);
  $('audit-trail-syslog-host').value=st.syslog?st.syslog.host:'';$('audit-trail-syslog-port').value=st.syslog?String(st.syslog.port):'';
  $('audit-trail-syslog-proto').value=st.syslog?st.syslog.protocol:'udp';
  auditTrailNow.shownUrl=st.webhook?st.webhook.url:'';$('audit-trail-webhook-url').value=auditTrailNow.shownUrl;
  const hdr=$('audit-trail-webhook-header');hdr.value='';hdr.placeholder=st.webhook&&st.webhook.header?st.webhook.header+' (saved)':'Authorization: Splunk … (optional)';
  const fw=$('audit-trail-forward');fw.replaceChildren();
  for(const [name,label] of [['syslog','Syslog'],['webhook','Webhook']]){
    const f=s.forward[name];if(!f)continue;
    const line=el('p','','muted small-note');
    line.textContent=`${label}: ${f.sent||0} sent`+(f.last_ok?', last '+ago(f.last_ok):'')+(f.failures?`. Failing (${f.failures} in a row): ${f.last_error}`:'');
    if(f.failures)line.classList.add('audit-failing');
    fw.append(line);
  }
  $('audit-trail-test').hidden=!st.syslog&&!st.webhook;
  $('audit-trail-warn').textContent=s.not_written?`${s.not_written} ${s.not_written===1?'entry':'entries'} could not be written since the hub last started. The hub's log says why.`:'';
  auditTrailList('audit-trail-who-list',s.who||[]);auditTrailList('audit-trail-op-list',s.ops||[]);
}
async function auditTrailSettingsSave(){
  const n=id=>{const v=$(id).value.trim();return v===''?null:parseInt(v,10)};
  const args={reads:$('audit-trail-reads').value};
  const days=n('audit-trail-days'),rows=n('audit-trail-rows');if(days!==null)args.keep_days=days;if(rows!==null)args.max_rows=rows;
  const host=$('audit-trail-syslog-host').value.trim();
  args.syslog=host?{host,port:n('audit-trail-syslog-port')||514,protocol:$('audit-trail-syslog-proto').value}:false;
  const url=$('audit-trail-webhook-url').value.trim(),header=$('audit-trail-webhook-header').value.trim();
  if(!url)args.webhook=false;
  else if(url!==auditTrailNow.shownUrl)args.webhook=header?{url,header}:{url};
  else if(header)throw Error('Type the whole webhook address again to change its header.');   // the saved address is shown shortened
  auditTrailFill(await api('audit_trail_settings_set',args));
  notice('Saved the audit trail settings.');
}
async function auditTrailProblems(){
  const box=$('audit-trail-problems');if(!box)return;
  const p=await api('audit_trail_problems',{days:7}).catch(()=>null);
  if(!p){box.replaceChildren();return}
  if(!p.total){box.replaceChildren(el('span','No refused or failed calls in the last 7 days.','muted'));return}
  const head=el('span',`Last 7 days: ${p.refused} refused, ${p.failed} failed${p.truncated?' (counted from the newest)':''}.`);
  const kids=[head];
  for(const r of p.by_reason.slice(0,6)){
    const b=el('button',`${AUDIT_TRAIL_REASONS[r.name]||r.name} · ${r.count}`);b.type='button';b.className='audit-chip';
    b.title='Show only these';
    b.onclick=()=>{$('audit-trail-outcome').value='problems';const pick=$('audit-trail-reason');pick.value=AUDIT_TRAIL_REASONS[r.name]?r.name:'';
      auditTrailRefresh().catch(e=>notice(e.message,true))};
    kids.push(b);
  }
  const agents=p.by_agent.filter(a=>a.name!=='none').slice(0,3);
  if(agents.length)kids.push(el('span','Most from: '+agents.map(a=>`${a.name} (${a.count})`).join(', '),'muted'));
  box.replaceChildren(...kids);
}
async function auditTrailLoad(){
  if(!auditTrailBuild())return;
  const pick=$('audit-trail-project'),keep=pick.value;
  const list=(typeof projects!=='undefined'&&projects.length)?projects:await api('list_projects').catch(()=>[]);
  pick.replaceChildren(new Option('Every project',''),...list.map(p=>new Option(p.name+(p.archived?' (archived)':''),p.id)));
  auditTrailNow.names=Object.fromEntries(list.map(p=>[p.id,p.name]));
  if([...pick.options].some(o=>o.value===keep))pick.value=keep;
  const [s]=await Promise.all([api('audit_trail_settings'),auditTrailRefresh(),auditTrailProblems()]);
  auditTrailFill(s);
  if(auditTrailNow.live)auditTrailPoll();
}
