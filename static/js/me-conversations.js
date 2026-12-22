/* What your computers carry on next, on a person's own page (hub 1.70.0; static/me.html, hubweb/sso_ops.py me_conversations and
   me_conversation_fresh, hubstore/conversations.py). For each of your computers: which conversation each agent picks up next on a project,
   and Start fresh, so the next session there starts a new one. The hub keeps only a short fingerprint, the folder inside the project, when it
   was last active and a short title; never the conversation itself. Uses me.js's helpers ($, el, notice, api, act, row, button, when). Classic
   script, no inline code. */
'use strict';
(()=>{
async function show(){
  let rows;
  try{rows=await api('me_conversations')}
  catch(x){$('me-conv-panel').hidden=true;return}   // an older hub
  const panel=$('me-conv-panel'),box=$('me-conv'),seen=new Set(),out=[];
  panel.hidden=!rows.length;
  for(const r of rows){
    const id=[r.computer||r.device,r.project,r.agent,r.ref].join('|');if(seen.has(id))continue;seen.add(id);
    const where=r.label||r.computer||r.device,name=r.project_name||r.project;
    const sub=[where,r.folder,'active '+when(r.at),r.title?'"'+r.title+'"':'',!r.resumes?(r.why==='off'?'starts new: always new on this computer':'starts new: too old to carry on'):r.fresh?'Start fresh asked: waits for the computer to check in':''].filter(Boolean).join(' · ');
    const actions=[];
    if(r.resumes&&!r.fresh)actions.push(button('Start fresh','',async()=>{
      if(!await askYesNo({title:`Start fresh on ${where}?`,text:`The next ${r.agent} session there on ${name} starts a new conversation. The old one stays in ${r.agent}; it just isn't picked up next.`,yes:'Start fresh'}))return;
      await api('me_conversation_fresh',{computer:r.computer||r.device,project_id:r.project,agent:r.agent});
      notice('Asked '+where+' to start fresh. It takes effect when the computer next checks in.');await show();
    }));
    out.push(row(r.agent+' · '+name,sub,...actions));
  }
  box.replaceChildren(...out);
}
show();
})();
