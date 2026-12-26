/* Small parts of the page (Point and fix): elements, buttons that wait, a window, a line with a way back. Nothing here puts text into HTML. */
export const el=(tag,text,cls)=>{const n=document.createElement(tag);if(text!==undefined&&text!==null)n.textContent=text;if(cls)n.className=cls;return n};
export const box=(cls,...kids)=>{const n=el('div',undefined,cls);n.append(...kids.filter(k=>k!==null&&k!==undefined&&k!==false));return n};
export const plural=(n,one,many=one+'s')=>`${n} ${n===1?one:many}`;
/** What goes wrong in words, each with what to do. */
const WORDS={off:'This plugin was turned off. An owner turns it on again in Settings, Plugins.',not_approved:'The plugin may not do that here. An owner approves it in Settings, Plugins.',project:'This project is not open to the plugin any more. An owner opens it in Settings, Plugins.',
  not_found:'That is not there any more. Open this screen again to see what is.',changed:'Somebody else changed this meanwhile. Look at it again, then save once more.',too_large:'That is too large. Use a smaller picture, or send fewer notes at once.',
  full:'The plugin has no room left in this project. Delete old notes here, or an owner gives it more room in Settings, Plugins.',busy:'The hub is busy with something else you have open. Close it, or try again in a moment.',offline:'The hub cannot be reached just now. Your notes are kept. Try again in a moment.',closed:'This screen was closed. Open it again.'};
export const sayError=e=>WORDS[e?.code]||(String(e?.message||'That did not work').replace(/[.\s]*$/,'')+'. ')+(e?.code==='refused'?'If you need it, ask an owner of this hub.':'Try again, or open this screen anew.');
let said=null;
export const onError=f=>{said=f};
/** Runs a press: the button waits, and what goes wrong is said in words. */
export async function run(button,job){
  if(button?.disabled||button?.getAttribute('aria-busy'))return;const had=document.activeElement===button;button?.setAttribute('aria-busy','true');
  try{return await job()}catch(e){said?.(e)}finally{button?.removeAttribute('aria-busy');if(had&&document.activeElement===document.body&&button.isConnected)button.focus()}
}
export function button(label,job,{cls='',title}={}){const b=el('button',label,cls);b.type='button';if(title){b.title=title;b.setAttribute('aria-label',title)}b.onclick=()=>run(b,()=>job(b));return b}
export function field(label,input){const l=el('label',label);l.append(input);return l}
/** A window over the page. unsaved(): true asks before it closes. */
export function dialog(title,cls='',unsaved=()=>false){
  const d=el('dialog',undefined,'pf-dialog '+cls),body=box('pf-dialog-body'),foot=box('pf-dialog-foot row'),was=document.activeElement,ask=box('pf-dialog-foot row',el('span','Close without keeping it?','grow'),button('Close',()=>d.close()),button('Stay here',()=>{ask.hidden=true;foot.hidden=false})),leave=()=>{if(!unsaved())return d.close();foot.hidden=true;ask.hidden=false;ask.lastChild.focus()};ask.hidden=true;
  d.setAttribute('aria-label',title);d.append(box('pf-dialog-head',el('h2',title),button('×',leave,{cls:'ghost',title:'Close'})),body,foot,ask);d.addEventListener('cancel',e=>{e.preventDefault();leave()});
  d.addEventListener('close',()=>{d.remove();if(was?.isConnected)was.focus()});document.body.append(d);d.showModal();return {node:d,body,foot,close:()=>d.close()};
}
let line=null;
export function toast(text,back){
  line?.remove();const t=line=box('pf-toast',el('span',text));t.setAttribute('role','status');const gone=()=>t.remove();
  if(back)t.append(button('Undo',async()=>{await back();gone()},{cls:'sm'}));t.append(button('×',gone,{cls:'ghost sm',title:'Close'}));(document.querySelector('dialog[open]')||document.body).append(t);setTimeout(gone,back?12000:7000);
}
