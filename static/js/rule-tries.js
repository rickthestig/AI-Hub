/* Try an event rule over the past, and why it did or did not run (hub 1.242.0; hubstore/rule_tries.py, docs/event-rules.md). Used by
   static/js/event-rules.js, on a project's Settings tab and on a person's own page: a button in the form of a rule that is still being written,
   and two in the row of one that exists. io.call('history'|'why', args) reaches the hub; nothing here starts or sends anything. Text from events is
   only ever set as text. Every top-level name starts with ruleTry. */
const RULE_TRY_STATES={would:['would run','success'],done:['ran','success'],failed:['failed','danger'],running:['running','info'],unknown:['not known','warn'],skipped:['held back','neutral'],ignored:['made by a rule','neutral'],nomatch:['no match','neutral']};
function ruleTryPill(state){const [t,k]=RULE_TRY_STATES[state]||[state,'neutral'];return eventRuleNode('span',t,'pill pill-'+k)}
function ruleTryPast(g,io){
  const box=eventRuleNode('div',undefined,'note event-rule-try'),days=n=>`${n} day${n===1?'':'s'}`,note=eventRuleNode('p',undefined,'muted small-note');box.setAttribute('role','status');
  box.append(eventRuleNode('strong',g.runs?`It would have run ${g.runs===1?'once':g.runs+' times'} in the last ${days(g.back)}`:`It would not have run in the last ${days(g.back)}`),note);
  if(g.cut)note.append('Looked at the newest ones only, back to ',io.time(g.looked_from),'. ');
  else if(!g.held_from)note.append('The hub has no record of this kind for the project yet. ');
  else if(g.held_from>g.looked_from)note.append('The oldest record it still has of this kind is ',io.time(g.held_from),'. ');
  note.append('What was paused or turned off back then is not known, so it is not counted. Nothing was started or sent.');
  for(const x of g.rows){
    const p=eventRuleNode('p',undefined,'small-note event-rule-run');p.append(ruleTryPill(x.state),' ',io.time(x.at),' · '+x.what+(x.why?'. '+x.why:''));box.append(p);
    if(x.title||x.text){const d=eventRuleNode('details');d.append(eventRuleNode('summary',g.then==='alert'?'The alert':(g.then==='person'?'The task: ':'The item: ')+x.title),eventRuleNode('pre',(g.then==='alert'?x.title+'\n\n':'')+x.text));box.append(d)}
  }
  if(g.more)box.append(eventRuleNode('p',`${g.more} more before that.`,'muted small-note'));
  return box;
}
function ruleTryWhy(g,io){
  const box=eventRuleNode('div',undefined,'note event-rule-try'),note=eventRuleNode('p',undefined,'muted small-note');box.setAttribute('role','status');
  box.append(eventRuleNode('strong',g.now?'It would not run now: '+g.now:'It would run at the next match'),note);
  note.append('It last looked ',io.time(g.looked),' and looks every 30 seconds. ');
  if(g.quiet&&g.quiet.due)note.append('The latest save was ',io.time(g.quiet.last),', so it is due ',io.time(g.quiet.due),' unless somebody saves. ');
  if(!g.rows.length)note.append('It has decided nothing yet: nothing of its kind happened since it was turned on.');
  for(const x of g.rows){const p=eventRuleNode('p',undefined,'small-note event-rule-run');p.append(ruleTryPill(x.state),' ',io.time(x.at),' · '+x.what+(x.detail?'. '+x.detail:''));box.append(p)}
  return box;
}
/* The days to look back, and the button that does it. args(): what the hub is asked about (a rule's id, or the settings in the form); null when something is missing there. */
function ruleTryControls(io,args,out){
  const n=eventRuleSelect([['7','the last 7 days'],['14','the last 14 days'],['30','the last 30 days'],['60','the last 60 days']],'14'),wrap=eventRuleNode('span',undefined,'rule-try-controls');n.setAttribute('aria-label','How far back to try it');
  wrap.append(eventRuleButton('Try it over','',io,async()=>{const a=args();if(a)out.replaceChildren(ruleTryPast(await io.call('history',{...a,back:Number(n.value)}),io))}),' ',n);return wrap;
}
