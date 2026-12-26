/* Sign-in rules (docs/signin-rules.md, hubstore/signin_rules.py): the panel on Settings, Security, Access and API. What an owner may tighten about signing
   in to the portal: a use notice, how long and in how many browsers someone stays signed in, passkeys only, a check of new passwords against
   known leaks, and turning off people nobody has seen. Every rule is off, or as it always was, until someone changes it here. settings-page.js
   calls signinRulesBuild and signinRulesLoad. Every top-level name here starts with signinRules or SIGNIN_RULES. */
const SIGNIN_RULES_ONOFF=[['false','Off'],['true','On']];
// key, label, kind (bool, text, long, number, or the choices), team: only on a hub for more than one person
const SIGNIN_RULES_GROUPS=[
  ['Notice before signing in','Shown on the sign-in page before anyone can sign in, and when an app asks to connect. Plain text.',[
    ['notice_on','Show the notice',SIGNIN_RULES_ONOFF],['notice_accept','Must be accepted with a button first',SIGNIN_RULES_ONOFF],['notice_title','Its title','text'],['notice_text','What it says','long']]],
  ['Staying signed in','In minutes. These can only be shorter than the hub\'s own limits.',[
    ['owner_idle','The hub account, without use','number'],['owner_total','The hub account, in all','number'],['team_idle','People, without use','number',true],['team_total','People, in all','number',true],
    ['idle_by_use','Only what someone does in the page counts as use',SIGNIN_RULES_ONOFF]]],
  ['Browsers signed in at once','0 for no limit. A new sign-in signs the oldest browser out.',[
    ['owner_sessions','The hub account','number'],['team_sessions','Each person','number',true]]],
  ['Ways to sign in','',[
    ['passkeys_only','Passkeys only: the hub account\'s password no longer signs in',SIGNIN_RULES_ONOFF],
    ['breach_check','Refuse a new password found in a known leak',[['off','Off'],['online','On, asks haveibeenpwned.com']]]]],
  ['People nobody has seen','They are turned off as you would by hand, and you can turn them on again in People. 0 for never.',[
    ['person_idle_days','Days without a sign-in or a key in use','number',true]],true]];
const SIGNIN_RULES_FIELDS=SIGNIN_RULES_GROUPS.flatMap(g=>g[2]);
function signinRulesInput(key,kind){
  const i=document.createElement(Array.isArray(kind)?'select':kind==='long'?'textarea':'input');i.id='signin-rules-'+key;
  if(Array.isArray(kind))for(const [v,t] of kind){const o=el('option',t);o.value=v;i.append(o)}
  else if(kind==='number'){i.type='number';i.min=0;i.step=1}
  else if(kind==='long'){i.rows=5;i.maxLength=4000}else{i.type='text';i.maxLength=80}
  return i;
}
/** What the form holds that differs from the rules as they were loaded. */
function signinRulesChanged(was){
  const out={};
  for(const [k,,kind,team] of SIGNIN_RULES_FIELDS){
    if(team&&!was.multi)continue;
    const raw=$('signin-rules-'+k).value,v=kind===SIGNIN_RULES_ONOFF?raw==='true':kind==='number'?(raw===''?was[k]:Number(raw)):raw;
    if(v!==was[k])out[k]=v;
  }
  return out;
}
function signinRulesBuild(){
  if($('settings-signin-rules')||!$('settings-pane-security'))return;
  const p=settingsPanel('security','settings-signin-rules','Sign-in rules','Make signing in to this portal stricter, for a workplace\'s rules or your own. Computers, agents and connected apps work on as before; only the keys of a person who is turned off stop with them.');
  const form=el('form');form.id='signin-rules-form';
  for(const [title,text,fields,team] of SIGNIN_RULES_GROUPS){
    const g=el('div',undefined,'signin-rules-group');if(team)g.dataset.team='1';
    g.append(el('h4',title));if(text)g.append(el('p',text,'muted small-note'));
    const box=el('div',undefined,'field-pair'),rest=el('div');
    for(const [k,label,kind,one] of fields){const f=settingsField(label,signinRulesInput(k,kind));f.id='signin-rules-field-'+k;if(one)f.dataset.team='1';(kind==='long'||kind==='text'?rest:box).append(f)}
    g.append(box,rest);form.append(g);
  }
  const save=el('button','Save','primary');save.type='submit';
  const acts=el('div',undefined,'actions start');acts.append(save);form.append(acts);
  form.onsubmit=busyHandler(save,async()=>{
    const was=form._was;if(!was)return;
    const changed=signinRulesChanged(was);
    if(!Object.keys(changed).length){notice('Nothing changed.');return}
    if(changed.passkeys_only&&was.passkeys<2&&!await askYesNo({title:'Passkeys only, with one passkey?',text:'If that passkey is lost, only the recovery command on the hub\'s own server lets you in again. A second passkey on another device is safer.',yes:'Turn it on',no:'Not yet'}))return;
    if(changed.person_idle_days&&!await askYesNo({title:`Turn off people unused for ${changed.person_idle_days} days?`,text:'The hub looks every hour. Their keys stop with them. You can turn each one on again in Settings, People.',yes:'Turn it on',no:'Not yet'}))return;
    signinRulesFill(await api('signin_rules_set',changed),true);notice('Saved the sign-in rules.');
  });
  const state=el('div');state.id='signin-rules-state';
  p.append(form,state);
}
function signinRulesFill(s,saved=false){
  const form=$('signin-rules-form');if(!form||!s)return;
  refreshDraftForm(form,()=>{
    form._was=s;
    for(const n of form.querySelectorAll('[data-team]'))n.hidden=!s.multi;
    for(const [k,,kind] of SIGNIN_RULES_FIELDS){
      const i=$('signin-rules-'+k);i.value=String(s[k]);
      if(kind==='number')i.max=(s.most||{})[k]||(k==='person_idle_days'?730:50);
      if((s.least||{})[k])i.min=s.least[k];
    }
  },saved);
  const lines=[];
  if(s.passkeys_only)lines.push([`Passkeys only is on. ${countNoun(s.passkeys,'passkey','passkeys')} on the hub account.`,s.passkeys<2]);
  else if(!s.passkey_used)lines.push(['Passkeys only can be turned on once a passkey has signed in here (Your account, Sign-in and passkeys).']);
  if((s.unused||[]).length)lines.push(['Turned off at the next look: '+s.unused.join(', ')+'.',true]);
  $('signin-rules-state').replaceChildren(...lines.map(([t,warn])=>el('p',t,warn?'small-note warn-text':'muted small-note')));
}
async function signinRulesLoad(){
  signinRulesBuild();if(!$('settings-signin-rules'))return;
  signinRulesFill(await api('signin_rules_get'));
}
