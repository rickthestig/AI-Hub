/* Small parts of the page (Research library): elements, icons, menus, windows, messages with a way back. Nothing here puts text into HTML. */
export const el=(tag,text,cls)=>{const n=document.createElement(tag);if(text!==undefined&&text!==null)n.textContent=text;if(cls)n.className=cls;return n};
export const box=(cls,...kids)=>{const n=el('div',undefined,cls);n.append(...kids.filter(k=>k!==null&&k!==undefined&&k!==false));return n};
const PATHS={back:'M15 5l-7 7 7 7',plus:'M12 5v14M5 12h14',minus:'M5 12h14',search:'M11 4a7 7 0 1 0 0 14 7 7 0 0 0 0-14M20 20l-4-4',list:'M5 6h14M5 12h14M5 18h9',notes:'M5 4h14v12l-4 4H5zM8 9h8M8 13h5',more:'M6 12h.01M12 12h.01M18 12h.01',close:'M6 6l12 12M18 6L6 18',up:'M6 15l6-6 6 6',down:'M6 9l6 6 6-6',width:'M4 5v14M20 5v14M8 12h8M10 9l-3 3 3 3M14 9l3 3-3 3',ask:'M4 5h16v11H10l-5 4v-4H4zM8 10h8'};
export function icon(name){
  const s=document.createElementNS('http://www.w3.org/2000/svg','svg'),p=document.createElementNS('http://www.w3.org/2000/svg','path');
  s.setAttribute('viewBox','0 0 24 24');s.setAttribute('class','ico');s.setAttribute('aria-hidden','true');p.setAttribute('d',PATHS[name]);s.append(p);return s;
}
/** Runs a press: the button waits, and what goes wrong is said in words. */
let said=null;
export const onError=f=>{said=f};
export async function run(button,job){
  if(button?.disabled)return;const had=document.activeElement===button;if(button){button.disabled=true;button.setAttribute('aria-busy','true')}
  try{return await job()}catch(e){said?.(e)}
  finally{if(button){button.disabled=false;button.removeAttribute('aria-busy');if(had&&document.activeElement===document.body)button.focus()}}
}
export function button(label,job,{cls='',ico,title}={}){
  const b=el('button',ico&&!title?undefined:title?undefined:label,cls);b.type='button';
  if(ico){b.append(icon(ico));if(title){b.title=title;b.setAttribute('aria-label',title);b.classList.add('rl-icon')}else b.append(el('span',label))}
  b.onclick=()=>run(b,()=>job(b));return b;
}
export const iconButton=(ico,title,job,cls='ghost')=>button('',job,{ico,title,cls});
export function field(label,input,hint){const l=el('label',label);l.append(input);if(hint){const h=el('span',hint,'muted rl-hint');l.append(h)}return l}
export function input(value='',o={}){const n=el(o.area?'textarea':'input');n.value=value??'';for(const [k,v] of Object.entries(o))if(k!=='area')n[k]=v;return n}
export function choose(options,value,onchange,label){
  const s=el('select');for(const [v,t] of options){const o=el('option',t);o.value=v;s.append(o)}s.value=value;if(label)s.setAttribute('aria-label',label);if(onchange)s.onchange=()=>onchange(s.value);return s;
}
/** A menu under a button. items: [label, job, {danger,on}] or null for a line. */
let openMenu=null;
export function closeMenu(focus){if(!openMenu)return;const {node,by}=openMenu;openMenu=null;node.remove();by.setAttribute('aria-expanded','false');if(focus)by.focus()}
export function menu(by,items){
  const again=openMenu?.by===by;closeMenu();if(again)return;
  const node=box('rl-menu');node.setAttribute('role','menu');
  for(const it of items){
    if(!it){node.append(el('hr'));continue}
    const [label,job,o={}]=it,b=el('button',label,'ghost'+(o.danger?' rl-danger':''));b.type='button';b.setAttribute('role',o.on===undefined?'menuitem':'menuitemcheckbox');if(o.on!==undefined)b.setAttribute('aria-checked',String(!!o.on));
    b.onclick=()=>{closeMenu(true);run(by,job)};node.append(b);
  }
  node.onkeydown=e=>{
    const all=[...node.querySelectorAll('button')],i=all.indexOf(document.activeElement),to={ArrowDown:i+1,ArrowUp:i-1,Home:0,End:all.length-1}[e.key];
    if(to!==undefined){e.preventDefault();all[(to+all.length)%all.length].focus()}else if(e.key==='Escape'||e.key==='Tab'){e.preventDefault();e.stopPropagation();closeMenu(true)}
  };
  (by.closest('dialog')||document.body).append(node);by.setAttribute('aria-expanded','true');by.setAttribute('aria-haspopup','menu');openMenu={node,by};
  const r=by.getBoundingClientRect(),w=node.offsetWidth,h=node.offsetHeight;node.style.left=Math.max(8,Math.min(r.left,innerWidth-w-8))+'px';node.style.top=(r.bottom+h+8>innerHeight&&r.top>h+8?r.top-h-4:r.bottom+4)+'px';
  node.querySelector('button')?.focus();
}
export const menuButton=(label,items,o={})=>{const b=button(label,()=>{},o);b.onclick=()=>menu(b,items());return b};
addEventListener('pointerdown',e=>{if(openMenu&&!openMenu.node.contains(e.target)&&!openMenu.by.contains(e.target))closeMenu()},true);
addEventListener('resize',()=>closeMenu());
/** A window over the page. before(): false keeps it open, for text that is not saved. */
export function dialog(title,{cls='',before}={}){
  const d=el('dialog',undefined,'rl-dialog '+cls),head=box('rl-dialog-head',el('h2',title)),body=box('rl-dialog-body'),foot=box('rl-dialog-foot row'),was=document.activeElement;
  const close=async force=>{if(!force&&before&&!await before())return false;d.close();return true};
  head.append(iconButton('close','Close',()=>close()));d.setAttribute('aria-label',title);d.append(head,body,foot);
  d.addEventListener('cancel',e=>{e.preventDefault();close()});d.addEventListener('keydown',e=>{if(e.key==='Escape'){e.preventDefault();close()}});   // a browser lets a second Escape through cancel
  d.addEventListener('close',()=>{closeMenu();d.remove();if(was?.isConnected)was.focus()});
  document.body.append(d);d.showModal();return {node:d,body,foot,close};
}
/** A question in this frame, about something of this frame. */
export const sure=(title,text,yes)=>new Promise(done=>{let is=false;const d=dialog(title);d.body.append(el('p',text));d.foot.append(button(yes,()=>{is=true;d.close(true)},{cls:'danger'}),button('Stay here',()=>d.close(true)));d.node.addEventListener('close',()=>done(is));d.foot.lastChild.focus()});
/** A line at the bottom for some seconds, with a way back where there is one. */
let toastNode=null;
export function toast(text,back,label='Undo'){
  toastNode?.remove();const t=toastNode=box('rl-toast',el('span',text));t.setAttribute('role','status');const gone=()=>{if(toastNode===t)toastNode=null;t.remove()};
  if(back)t.append(button(label,async()=>{await back();gone()},{cls:'sm'}));
  t.append(iconButton('close','Close',gone,'ghost sm'));document.body.append(t);setTimeout(gone,back?12000:6000);
}
/** What cannot be shown, why, and what to do. */
export function state(title,text,...buttons){const n=box('empty rl-state',el('h2',title),el('p',text));if(buttons.length)n.append(box('row rl-center',...buttons));return n}
/** Text that is not saved yet, by name; the hub asks before the screen is left. */
const open=new Set();let hubDirty=null;
export const watchDirty=f=>{hubDirty=f};
export function dirty(name,on){const was=open.size;if(on)open.add(name);else open.delete(name);if(!was!==!open.size)hubDirty?.(open.size>0)}
export const isDirty=()=>open.size>0;
export const clearDirty=()=>{for(const n of [...open])dirty(n,false)};
export const plural=(n,one,many=one+'s')=>`${n} ${n===1?one:many}`;
/** Light Markdown for notes: headings, lists, bold, italic, code and quotes, as elements. */
export function rich(text){
  const root=box('rl-rich');let list=null,para=[];
  const words=(node,s)=>{let at=0;for(const m of s.matchAll(/\*\*([^*]+)\*\*|(?<![\w*])\*([^*\s][^*]*)\*|`([^`]+)`/g)){node.append(s.slice(at,m.index));node.append(m[1]?el('strong',m[1]):m[2]?el('em',m[2]):el('code',m[3]));at=m.index+m[0].length}node.append(s.slice(at));return node};
  const flush=()=>{if(para.length)root.append(words(el('p'),para.join('\n')));para=[]};
  for(const line of String(text||'').split('\n')){
    const head=/^(#{1,6})\s+(.*)/.exec(line),item=/^\s*(?:[-*+]|(\d+)[.)])\s+(.*)/.exec(line),quote=/^>\s?(.*)/.exec(line);
    if(item){flush();const tag=item[1]?'ol':'ul';if(list?.tagName.toLowerCase()!==tag){list=el(tag);if(item[1])list.start=+item[1];root.append(list)}list.append(words(el('li'),item[2]));continue}
    if(!line.trim()){flush();continue}
    if(list&&/^\s{2,}/.test(line)&&!para.length){list.lastChild.append(' ');words(list.lastChild,line.trim());continue}
    list=null;if(head){flush();root.append(words(el('h4'),head[2]))}else if(quote){flush();root.append(words(el('blockquote'),quote[1]))}else para.push(line);
  }
  flush();return root;
}
