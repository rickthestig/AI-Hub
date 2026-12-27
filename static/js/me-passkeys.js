/* Your passkeys, on a person's own page (hub 1.332.0; static/me.html, hubweb/invite_ops.py me_passkey*, docs/invite-links.md): for whoever came with an invite
   link and signs in with a passkey of their own. A second one on another device is the only way back in without the owner, so the panel asks for it while there
   is one. Uses me.js's helpers ($, el, notice, api, act, button, when) and personPasskey (person-passkey.js). Classic script, no inline code. */
'use strict';
(()=>{
const panel=$('me-passkeys-panel');
function draw(s){
  panel.hidden=!s.shown;if(!s.shown)return;
  $('me-passkeys-one').hidden=s.passkeys.length!==1;
  $('me-passkey-add').disabled=s.passkeys.length>=s.most;
  $('me-passkeys').replaceChildren(...s.passkeys.map(k=>{
    const r=el('div',undefined,'token-row'),info=el('span',undefined,'row-info'),acts=el('span',undefined,'row-actions');
    info.append(el('strong',k.label),el('small','Made '+when(k.created)+(k.last_used?' · last used '+when(k.last_used):' · not used since'),'muted'));
    if(s.passkeys.length>1)acts.append(button('Remove','danger-ghost',async()=>{
      if(!await askYesNo({title:'Remove '+k.label+'?',text:'It cannot sign you in any more. You are signed out everywhere, here too: sign in again with a passkey you still have.',yes:'Remove passkey',danger:true}))return;
      await api('me_passkey_remove',{id:k.id});location.assign(new URL('oauth/portal',location.href).href);
    }));
    r.append(info,acts);return r;
  }));
}
async function load(){
  try{draw(await api('me_passkeys'))}
  catch(x){panel.hidden=true}   // an older hub
}
$('me-passkey-form').onsubmit=e=>{e.preventDefault()};
$('me-passkey-add').onclick=act($('me-passkey-add'),async()=>{
  const o=await api('me_passkey_options');
  const answer=await personPasskey.make(o),name=$('me-passkey-name');
  draw(await api('me_passkey_add',{label:name.value.trim()||'Passkey',answer}));name.value='';
  notice('Passkey added. You can sign in with it now.');
});
load();
})();
