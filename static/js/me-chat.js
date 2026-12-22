/* Your chat accounts, on a person's own page (hub 1.59.0; static/me.html, hubweb/sso_ops.py me_chat_*, hubstore/chat_actions.py). When the
   hub's owner turns on Slack or Teams chat actions and lets people link (Settings, Integrations), a person makes a one-time code here (a
   recent sign-in) and types it in Slack or Teams; that chat account then acts as them, with their own rights. Uses me.js's helpers ($, el,
   notice, api, act, button, when). Classic script, no inline code. */
'use strict';
(()=>{
const APPS={slack:'Slack',teams:'Teams'};
const MAY={waiting:'see what waits for your yes',approve:'approve or decline it',tasks:'send quick tasks',digest:'get the daily digest'};
async function load(){
  let s;
  try{s=await api('me_chat_links')}
  catch(x){$('me-chat-panel').hidden=true;return}   // an older hub, or not a team sign-in
  if(!s.apps.length&&!s.links.length){$('me-chat-panel').hidden=true;return}   // chat actions are off: nothing to show
  $('me-chat-panel').hidden=false;
  const why=$('me-chat-why');why.textContent=s.why||(s.may.length?'From chat you may '+s.may.map(m=>MAY[m]||m).join(', ')+'.':'');why.hidden=!why.textContent;
  const make=$('me-chat-make');make.hidden=!s.allowed;
  const rows=s.links.map(l=>{
    const r=el('div',undefined,'token-row'),info=el('span',undefined,'row-info'),acts=el('span',undefined,'row-actions');
    info.append(el('strong',(l.chat_name||'(no name)')+' · '+(APPS[l.app]||l.app)),el('small','Linked '+when(l.created)+' · last used '+when(l.last_used),'muted'));
    acts.append(button('Unlink','danger-ghost',async()=>{
      if(!await askYesNo({title:'Unlink this '+(APPS[l.app]||l.app)+' account?',text:'It can do nothing more as you until linked again.',yes:'Unlink account',danger:true}))return;
      await api('me_chat_link_remove',{id:l.id});notice('Unlinked.');await load();
    }));
    r.append(info,acts);return r;
  });
  $('me-chat-links').replaceChildren(...(rows.length?rows:[el('p','No chat account is linked to you yet.','muted small-note')]));
}
$('me-chat-make').onclick=act($('me-chat-make'),async()=>{
  const r=await api('me_chat_link_code',{});
  const box=$('me-chat-code');
  const lines=Object.entries(r.type_in).map(([a,t])=>{const p=el('p','','small-note');p.append((APPS[a]||a)+': ',el('code',t));return p});
  const done=el('button','Done','sm');done.type='button';done.onclick=()=>{box.replaceChildren();load()};
  box.replaceChildren(el('p',r.note,'muted small-note'),el('pre',r.code,'me-chat-code'),...lines,done);
});
load();
})();
