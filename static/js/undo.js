/* Undo for deletes (hub 1.214.0, hubstore/undo.py): the portal no longer asks "Are you sure?" before it deletes a memory, a routine, a
   widget or a lesson offer. The delete runs on the hub at once and its answer carries an undo value; the message then offers Undo for ten
   seconds (base.js notice with an action), and Undo calls undo_restore, which puts the item back as it was. Nothing waits in the browser, so
   a closed tab, a reload or a lost connection leaves a finished delete, never a half-done one. Each delete gets a message and an Undo of
   its own. Every top-level name starts with undo. */
const UNDO_MS=10000;
/* 'Deleted "name".' (or another verb: Dropped). */
function undoText(name,verb){return `${verb||'Deleted'} "${name}".`}
/* What to say after an Undo: what came back, and what could not (something took its place meanwhile). r: undo_restore's answer. */
function undoDone(r){
  const names=(r&&r.names)||[],left=(r&&r.left)||[];
  let t=names.length===1?`Brought back "${names[0]}".`:`Brought back ${names.length} items.`;
  if(left.length===1)t+=` "${left[0].name}" stays deleted: ${left[0].why}.`;
  else if(left.length)t+=` ${left.length} stay deleted, the first because ${left[0].why}.`;
  return t;
}
/* Show a delete's message. got: the delete's answer; with an undo value in it the message has an Undo button, otherwise it is a plain
   message (an older hub, or a delete that only waits for approval). after(answer) runs once the item is back, to draw the list again;
   op: the restore call (a person's own page has its own). Returns the message's element. */
function undoOffer(text,got,after,op){
  const token=got&&typeof got.undo==='string'?got.undo:'';
  if(!token)return notice(text);
  return notice(text,false,{ms:UNDO_MS,action:{label:'Undo',run:async()=>{
    const r=await api(op||'undo_restore',{id:token});
    notice(undoDone(r));
    if(typeof after==='function')await after(r);
  }}});
}
