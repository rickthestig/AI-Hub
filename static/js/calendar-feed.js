/* See it in your calendar (hub 1.255.0; hubstore/calendar_feed.py, hubweb/calendar_ops.py, docs/week.md): what runs next as an address your calendar app
   reads. Opened from the notification pane's Coming up, from the next seven days and from Jump to. Off until you make one; the address is shown once, since the hub
   keeps only its hash; a new one stops the old one. Owners only, each their own. Every top-level name starts with calendarFeed. */
let calendarFeedSeq=0,calendarFeedAddress='';   // the address just made, while its pop-up is open
const CALENDAR_FEED_WAYS=[['Google Calendar, on a computer','Other calendars, the plus sign, From URL.'],['Apple Calendar','File, New Calendar Subscription. On an iPhone: Calendars, Add Calendar, Add Subscription Calendar.'],['Outlook','Add calendar, Subscribe from web.']];
function calendarFeedMay(op){return typeof portalMay!=='function'||portalMay(op)}
function calendarFeedUrl(path){return location.origin+location.pathname.replace(/\/[^/]*$/,'')+'/'+path}
/* An address that only this network (or this computer) reaches, as far as its name tells. */
function calendarFeedPrivate(host){
  const h=String(host||'').toLowerCase().replace(/^\[|\]$/g,'');
  if(/^\d+\.\d+\.\d+\.\d+$/.test(h)){const [a,b]=h.split('.').map(Number);return a===10||a===127||(a===192&&b===168)||(a===172&&b>=16&&b<=31)||(a===169&&b===254)||(a===100&&b>=64&&b<=127)}
  if(h.includes(':'))return h==='::1'||/^f[cd]/.test(h)||/^fe[89ab]/.test(h);
  return !h.includes('.')||/\.(local|lan|home|internal|localhost|test|home\.arpa|ts\.net)$/.test(h);
}
function calendarFeedNotes(){
  const out=[el('p','Google Calendar looks only every few hours, some calendars once a day, so a change here takes a while to show there.','muted small-note')];
  if(calendarFeedPrivate(location.hostname))out.push(el('p','You opened this hub at an address of your own network. Only calendars on your network can reach it there: one in the cloud, such as Google Calendar, cannot.','note small-note'));
  return out;
}
function calendarFeedShown(path){
  const url=calendarFeedUrl(path),box=el('div',undefined,'key-hygiene-shown calendar-feed-shown'),pre=el('pre',url,'admins-code'),copy=el('button','Copy','sm'),ways=el('ul',undefined,'small-note');
  pre.tabIndex=0;pre.setAttribute('aria-label','Your calendar address');copy.type='button';copy.onclick=run(async()=>{if(await copyText(url))notice('Address copied.');else{pre.focus();notice('This browser does not let the portal copy. Mark the address and copy it by hand.',true)}});
  for(const [app,how] of CALENDAR_FEED_WAYS){const li=el('li');li.append(el('b',app+': '),how);ways.append(li)}
  box.append(el('p','Copy it now: it is shown this once. Whoever has it can read your calendar feed until you turn it off.','small-note'),pre,copy,el('p','Where to paste it:','small-note'),ways);
  return box;
}
function calendarFeedTick(on){
  const l=el('label',undefined,'inline'),i=el('input');i.type='checkbox';i.checked=on;i.id='calendar-feed-names';l.append(i,' Show the names of routines, flows, scheduled tests and projects too');
  return [l,i];
}
function calendarFeedButton(text,cls,fn){const b=el('button',text,cls);b.type='button';b.onclick=busyHandler(b,fn);return b}
function calendarFeedDraw(g){
  const body=$('calendar-feed-body'),out=[],[tick,names]=calendarFeedTick(g.names),acts=el('div',undefined,'actions start');
  if(!g.on){
    out.push(el('p','What runs next, in the calendar you already use. This makes an address that opens without a sign-in, because your calendar\'s provider reads it. It says "Routine" or "Scheduled test" and when, nothing else.'),tick,
      el('p','The words of a quick task, titles of board tasks and names of computers are never in it.','muted small-note'));
    if(calendarFeedMay('calendar_feed_make'))acts.append(calendarFeedButton('Make the address','primary',async()=>{
      calendarFeedSet(await api('calendar_feed_make',{names:names.checked,tz:typeof laterZone==='function'?laterZone():'',utc_offset:-new Date().getTimezoneOffset()}));
    }));
    out.push(acts,el('p','Asks you to sign in again. You can turn it off at any time.','muted small-note'),...calendarFeedNotes());
  }else{
    if(calendarFeedAddress)out.push(calendarFeedShown(calendarFeedAddress));
    out.push(el('p',(g.read_at?'Last read '+ago(g.read_at)+'.':'Not read yet.')+` It shows the next ${g.days} days.`));
    names.onchange=run(async()=>{
      const want=names.checked,seq=calendarFeedSeq;names.disabled=true;
      try{const r=await api('calendar_feed_names',{names:want});if(seq===calendarFeedSeq)calendarFeedSet(r);else await calendarFeedLoad();notice(want?'The feed shows names now.':'The feed shows no names now. What a calendar has read stays there until it reads again.')}
      catch(e){names.checked=!want;throw e}
      finally{names.disabled=false}
    });
    acts.append(calendarFeedButton('New address','sm',async()=>{
      if(!await askYesNo({title:'Make a new address?',text:'The old address stops now. Your calendar shows nothing new until you paste the new one there.',yes:'Make a new address'}))return;
      calendarFeedSet(await api('calendar_feed_renew'));
    }),calendarFeedButton('Turn off','sm danger-ghost',async()=>{
      if(!await askYesNo({title:'Turn the calendar feed off?',text:'The address stops now, for good. Remove the calendar in your calendar app too, or it keeps what it read last.',yes:'Turn it off'}))return;
      calendarFeedSet(await api('calendar_feed_off'));notice('The calendar feed is off. Its address opens nothing now.');
    }));
    out.push(tick,acts,...calendarFeedNotes());
  }
  const at=document.activeElement,had=!at||at===document.body||body.contains(at);
  body.replaceChildren(...out);
  if(had)(g.path&&body.querySelector('pre')||body.querySelector('button,input'))?.focus();   // the pressed button is gone (or was off while it worked): a keyboard goes on from here
}
/* What a press answered. An answer to a question asked before it never replaces it. */
function calendarFeedSet(g){
  calendarFeedSeq++;if(g.path)calendarFeedAddress=g.path;else if(!g.on)calendarFeedAddress='';
  calendarFeedDraw(g);const d=$('calendar-feed-dialog');if(g.path&&!d.open)openDialog(d);   // closed while it was on its way: this address is never shown again
}
async function calendarFeedLoad(){
  const seq=++calendarFeedSeq;let g;
  try{g=await api('calendar_feed_get')}
  catch(e){if(seq===calendarFeedSeq)$('calendar-feed-body').replaceChildren(el('p','Could not load this: '+(e.message||'no answer')+'. Close it and open it again.','note'));return}
  if(seq===calendarFeedSeq)calendarFeedDraw(g);
}
async function calendarFeedOpen(){
  let d=$('calendar-feed-dialog');
  if(!d){
    d=el('dialog');d.id='calendar-feed-dialog';d.setAttribute('aria-labelledby','calendar-feed-title');
    const head=el('div',undefined,'dialog-head'),t=el('h2','See it in your calendar'),body=el('div',undefined,'dialog-body'),acts=el('div',undefined,'actions'),x=el('button','Close','sm');
    t.id='calendar-feed-title';body.id='calendar-feed-body';body.setAttribute('aria-live','polite');x.type='button';x.onclick=()=>shut(d);head.append(t);acts.append(x);
    d.append(head,body,acts);d.addEventListener('cancel',e=>{e.preventDefault();shut(d)});document.body.append(d);
  }
  if(d.open)return;
  $('calendar-feed-body').replaceChildren(el('p','Loading…','muted small-note'));openDialog(d);calendarFeedAddress='';await calendarFeedLoad();
}
/* The button for the places that show what runs next, or null where this person may not have a feed. */
function calendarFeedLink(){if(!calendarFeedMay('calendar_feed_get'))return null;const b=el('button','See it in your calendar','sm');b.type='button';b.onclick=run(()=>calendarFeedOpen());return b}
if(typeof window!=='undefined'){
  window.jumpToExtras=window.jumpToExtras||[];
  window.jumpToExtras.push(()=>calendarFeedMay('calendar_feed_get')?[{label:'See what runs next in your calendar',hint:'Page',run:run(()=>calendarFeedOpen())}]:[]);
}
