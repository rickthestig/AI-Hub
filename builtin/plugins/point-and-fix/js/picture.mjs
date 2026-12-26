/* A picture of the app and what is marked on it (Point and fix). The picture is kept small; marks are kept beside it, by share of its width and height, and are
   drawn on when it is sent. */
import {el,box,button,dialog,field} from './ui.mjs';
import {QUICK,WANT_MAX} from './request.mjs';
const SIDE=1600,KEEP=170*1024;
const blobOf=(canvas,q)=>new Promise(y=>canvas.toBlob(y,'image/jpeg',q)),bytesOf=async b=>new Uint8Array(await b.arrayBuffer());
export const from64=t=>Uint8Array.from(atob(t),c=>c.charCodeAt(0)),to64=b=>{let s='';for(let i=0;i<b.length;i+=0x8000)s+=String.fromCharCode(...b.subarray(i,i+0x8000));return btoa(s)};
function canvasOf(image,scale=1){const c=el('canvas');c.width=Math.max(1,Math.round(image.width*scale));c.height=Math.max(1,Math.round(image.height*scale));const g=c.getContext('2d');g.fillStyle='#fff';g.fillRect(0,0,c.width,c.height);g.drawImage(image,0,0,c.width,c.height);return c}
/** A chosen file, made small enough to keep: {data,width,height}. */
export async function takeIn(file){
  let image;try{image=await createImageBitmap(file)}catch{throw Object.assign(Error('That is not a picture this browser can read. Use a PNG, JPEG or WebP file'),{code:'bad'})}
  for(let scale=Math.min(1,SIDE/Math.max(image.width,image.height));;scale*=.75){
    const c=canvasOf(image,scale);for(const q of [.88,.72,.55]){const b=await blobOf(c,q);if(b&&b.size<=KEEP)return {data:to64(await bytesOf(b)),width:c.width,height:c.height}}
    if(scale<.05)throw Object.assign(Error('large'),{code:'too_large'});
  }
}
export const imageOf=p=>createImageBitmap(new Blob([from64(p.data)],{type:'image/jpeg'}));
export function draw(g,w,h,marks){
  const wide=Math.max(3,Math.round(Math.max(w,h)/260));g.lineJoin=g.lineCap='round';
  for(const m of marks){
    const [x,y,u,v]=[m.a[0]*w,m.a[1]*h,m.b[0]*w,m.b[1]*h],line=()=>{
      g.beginPath();if(m.t==='box')g.rect(Math.min(x,u),Math.min(y,v),Math.abs(u-x),Math.abs(v-y));
      else{const turn=Math.atan2(v-y,u-x),head=wide*5;g.moveTo(x,y);g.lineTo(u,v);for(const d of [2.6,-2.6]){g.moveTo(u,v);g.lineTo(u+Math.cos(turn+d)*head,v+Math.sin(turn+d)*head)}}
      g.stroke()};
    g.strokeStyle='#fff';g.lineWidth=wide*2;line();g.strokeStyle='#e01b24';g.lineWidth=wide;line();   // light under red shows on any picture
  }
}
/** The picture with its marks drawn on, as the bytes of a JPEG. */
export async function finished(p,marks){const c=canvasOf(await imageOf(p));draw(c.getContext('2d'),c.width,c.height,marks);return bytesOf(await blobOf(c,.9))}
/** The window to mark a picture and say what is wrong. done({marks,want,quick}) saves it. */
export async function markWindow(p,note,done){
  const image=await imageOf(p),marks=structuredClone(note.marks||[]),d=dialog('Mark what is wrong','pf-mark',()=>JSON.stringify([marks,words.value()])!==first),canvas=canvasOf(image),g=canvas.getContext('2d');let tool='box',start=null,at=[.5,.5],keys=false;
  const paint=()=>{
    g.drawImage(image,0,0,canvas.width,canvas.height);draw(g,canvas.width,canvas.height,start?[...marks,{t:tool,a:start,b:at}]:marks);
    if(keys){const [x,y]=[at[0]*canvas.width,at[1]*canvas.height];g.strokeStyle='#e01b24';g.lineWidth=3;g.beginPath();g.moveTo(x-14,y);g.lineTo(x+14,y);g.moveTo(x,y-14);g.lineTo(x,y+14);g.stroke()}
    back.disabled=!marks.length;
  };
  const spot=e=>{const r=canvas.getBoundingClientRect();return [(e.clientX-r.left)/r.width,(e.clientY-r.top)/r.height].map(v=>Math.max(0,Math.min(1,v)))};
  const end=()=>{if(start&&Math.abs(at[0]-start[0])+Math.abs(at[1]-start[1])>.01)marks.push({t:tool,a:start,b:at});start=null;paint()};
  const tools=['box','arrow'].map(t=>{const b=button(t==='box'?'Box':'Arrow',()=>{tool=t;tools.forEach(x=>x.setAttribute('aria-pressed',String(x===b)))},{cls:'sm'});b.setAttribute('aria-pressed',String(t===tool));return b}),back=button('Undo',()=>{marks.pop();paint()},{cls:'sm ghost'});
  canvas.tabIndex=0;canvas.className='pf-canvas';canvas.setAttribute('role','application');canvas.setAttribute('aria-label','The picture. Drag to draw. With the keyboard: arrow keys move, Enter starts a mark and Enter again ends it.');
  canvas.onpointerdown=e=>{if(e.button)return;keys=false;canvas.setPointerCapture(e.pointerId);start=at=spot(e);e.preventDefault()};canvas.onpointermove=e=>{if(start&&!keys){at=spot(e);paint()}};canvas.onpointerup=()=>{if(!keys)end()};canvas.onpointercancel=()=>{start=null;paint()};
  canvas.onkeydown=e=>{
    const by=e.shiftKey?.1:.02,to={ArrowLeft:[-by,0],ArrowRight:[by,0],ArrowUp:[0,-by],ArrowDown:[0,by]}[e.key];
    if(to){keys=true;at=at.map((v,i)=>Math.max(0,Math.min(1,v+to[i])))}else if(e.key==='Enter'){keys=true;if(start)return e.preventDefault(),end();start=[...at]}else if(e.key==='Escape'&&start){start=null;e.stopPropagation()}else return;
    e.preventDefault();paint();
  };
  const words=wantField(note),first=JSON.stringify([marks,words.value()]);d.body.append(box('row',...tools,back,el('span','Drag over the picture.','muted')),canvas,words.node);
  d.foot.append(button('Keep this note',async()=>{const v=words.value();if(!v.want&&!v.quick.length){words.focus();return}await done({marks,...v});d.close()},{cls:'primary'}));paint();words.focus();return d;
}
/** What should change: quick choices and a field. */
export function wantField(note,changed){
  const area=el('textarea'),quick=new Set(note.quick||[]),row=box('row pf-quick');area.value=note.want||'';area.maxLength=WANT_MAX;area.rows=2;area.placeholder='Say it in your own words';row.setAttribute('role','group');row.setAttribute('aria-label','Quick choices');
  const value=()=>({want:area.value.trim(),quick:QUICK.filter(q=>quick.has(q))});
  for(const q of QUICK){const b=button(q,()=>{quick.has(q)?quick.delete(q):quick.add(q);b.setAttribute('aria-pressed',String(quick.has(q)));changed?.(value())},{cls:'sm'});b.setAttribute('aria-pressed',String(quick.has(q)));row.append(b)}
  area.oninput=()=>changed?.(value());return {node:box('pf-want',field('What should change?',area),row),value,focus:()=>area.focus(),area};
}
