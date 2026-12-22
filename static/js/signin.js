/* Approve a new computer (device sign-in, hub 1.18): `aihub.py setup` shows a code; the owner types it here, checks the computer, approves. */
/* ---- Device sign-in ---- */
// The hub never lists the codes themselves: the only way to approve one is to read it off the computer's own screen.
function signinDetails(d){
  const row=el('div',undefined,'token-row'),info=el('span',undefined,'row-info'),head=el('span',undefined,'row-title');
  head.append(el('strong',d.name),' ',pill('waiting','warn'));
  const keys=d.keys.length?'keys already on it: '+d.keys.map(k=>k.label).join(', '):'no keys on this computer yet';
  info.append(head,el('small',[d.computer,d.platform,d.client,'from '+d.address,'asked '+ago(d.asked),keys].filter(Boolean).join(' · '),'muted'));
  row.append(icon('device','row-ico'),info);
  return row;
}
function signinChoices(d,code){
  const form=el('form'),name=el('input'),mode=el('select'),buttons=el('div',undefined,'update-row');
  name.maxLength=100;name.value=d.name;name.required=true;
  for(const [value,text] of [['write','Write: sync projects (recommended)'],['read-only','Read-only'],['publish','Publish: also skills and hub-wide memories']]){const o=el('option',text);o.value=value;mode.append(o)}
  const nameLabel=el('label','Key name'),modeLabel=el('label','Permissions');nameLabel.append(name);modeLabel.append(mode);
  const approve=el('button','Approve this computer','primary'),deny=el('button','Deny','danger-ghost');deny.type='button';
  const whose=typeof peoplePicker==='function'?peoplePicker('signin-person'):null;   // a multi-user hub asks whose key it is (static/js/people.js)
  form.onsubmit=busyHandler(approve,async()=>{
    const r=await api('device_code_approve',{user_code:code,name:name.value,mode:mode.value,user:whose?whose.querySelector('select').value:''});
    notice(`Approved ${r.name}. The computer picks up its key within a few seconds.`);signinReset();await connectionsAgain();
  });
  deny.onclick=busyHandler(deny,async()=>{await api('device_code_deny',{user_code:code});notice('Denied. That computer stops waiting.');signinReset();await signinWaiting()});
  buttons.append(approve,deny);form.append(nameLabel,modeLabel);if(whose)form.append(whose);form.append(buttons);
  return form;
}
function signinReset(){$('signin-code').value='';$('signin-check').replaceChildren();$('signin-check').hidden=true}
async function signinWaiting(){
  const list=await api('device_codes_waiting').catch(()=>[]);
  $('signin-waiting').textContent=list.length?`Waiting now: ${list.map(d=>d.name+' ('+d.computer+')').join(', ')}. Enter the code shown on its screen.`:'';
}
$('signin-form').onsubmit=busyHandler($('signin-form').querySelector('button'),async()=>{
  const code=$('signin-code').value,d=await api('device_code_lookup',{user_code:code});
  $('signin-check').replaceChildren(signinDetails(d),el('p','Approve only if this is the computer in front of you. Never enter a code someone sent you.','muted small-note'),signinChoices(d,code));
  $('signin-check').hidden=false;
});
