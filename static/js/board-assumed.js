/* What the agent assumed (hub 1.264.0; hubstore/board_assumed.py, docs/agent-board.md, What the agent assumed): the things an agent says it took for granted in a finished answer,
   under its result in the task's pop-up and on its Work Log page. Right is only a mark. Wrong asks what it should be and sends the task back with that sentence. Keep
   as a rule opens the box for a rule with the words in it, to be edited first (static/js/agent-rules.js). Nothing waits for an answer.
   Every top-level name here starts with boardAssumed. Nothing here uses innerHTML. */
const BOARD_ASSUMED_STATES={right:['Right','success'],wrong:['Wrong','danger'],rule:['Kept as a rule','info']};
function boardAssumedMay(){return typeof portalMay!=='function'||portalMay('board_assumed_answer')}
/* t: {id, project, status, handoff, assumed}. after(): draw the place again. */
function boardAssumedPart(t,after){
  const rows=t.assumed||[];if(!rows.length)return [];
  const list=el('ul',undefined,'board-assumed'),edit=boardAssumedMay(),out=!!t.handoff&&['underway','review'].includes(t.status);
  for(const a of rows){
    const li=el('li'),state=BOARD_ASSUMED_STATES[a.state];li.append(el('p',a.text,'board-assumed-text'));
    if(state){li.append(pill(state[0],state[1]));if(a.said)li.append(el('small',' It should be: '+a.said,'muted'))}
    if(edit&&a.state!=='wrong'){
      const acts=el('div',undefined,'actions start'),label=(b,w)=>{b.setAttribute('aria-label',w+': '+a.text.slice(0,100));return b},say=answer=>async()=>{await api('board_assumed_answer',{id:a.id,answer});await after()};
      if(a.state)acts.append(label(bButton('Take back','sm ghost',say('')),'Take back your answer'));
      else{
        acts.append(label(bButton('Right','sm ghost',say('right')),'Right'));
        if(!out)acts.append(label(bButton('Wrong','sm ghost',async()=>{
          const words=await askText({title:'What should it be?',text:'The agent assumed: '+a.text,label:'In your words',hint:'The task goes back to its agent with this sentence.',multiline:true,required:true,maxlength:2000,yes:'Send it back'});
          if(!words)return;
          await api('board_assumed_answer',{id:a.id,answer:'wrong',words});notice('Sent back with your words.');await after()}),'Wrong'));
      }
      if(a.state!=='rule'&&typeof agentRulesAdd==='function'&&(t.project||agentRulesOwner()))acts.append(label(bButton('Keep as a rule','sm ghost',()=>agentRulesAdd(t.project||'',{text:a.text,evidence:[{kind:'item',ref:t.id}],button:'Keep as a rule'},async()=>{
        await api('board_assumed_answer',{id:a.id,answer:'rule'});await after()})),'Keep as a rule'));
      li.append(acts);
    }
    list.append(li);
  }
  const said=[el('h3','What the agent assumed'),el('p','What it says it took for granted. Nothing waits for your answer.'+(edit&&out?' It is out for review now, so Wrong comes back here once that is done.':''),'muted small-note'),list];
  return said;
}
