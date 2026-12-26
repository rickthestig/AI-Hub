/* The main menu on a phone (hub 1.210.0; since 1.286.0 the short menu is the only one, and static/js/views.js builds it: Home, Projects, Board,
   Review and Talk, the rest under More). The menu row steps aside while a field has the keyboard, so it never sits over a form's button. */
/* 1.306.3: the row comes back when the press that left the field is over, not in the middle of it. It moves the page down, so the first tap on a
   button after typing landed beside the button. */
let nvHeld=false,nvTimer=0;
function nvField(t){return !!t&&/^(INPUT|TEXTAREA|SELECT)$/.test(t.tagName||'')&&!['checkbox','radio','button','submit'].includes(t.type)}
function nvBack(){clearTimeout(nvTimer);nvTimer=setTimeout(()=>{if(!nvHeld&&!nvField(document.activeElement))document.body.classList.remove('nv-typing')},300)}
document.addEventListener('focusin',e=>{if(nvField(e.target)){clearTimeout(nvTimer);document.body.classList.add('nv-typing')}});
document.addEventListener('focusout',nvBack);
document.addEventListener('pointerdown',()=>{nvHeld=true},true);
for(const type of ['pointerup','pointercancel'])document.addEventListener(type,()=>{nvHeld=false;if(document.body.classList.contains('nv-typing'))nvBack()},true);
