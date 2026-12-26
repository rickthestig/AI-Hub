/* The pages of a PDF on the screen (Research library). Every page has its place from the start; only the ones near the view are drawn, and the furthest are given back when
   there are more than the budget allows, so a long thesis stays smooth. A zoom stretches what is there at once and draws it sharp a moment later.
   Over each page lie the words (to select), the highlights and the links. */
import {el,box,button} from './ui.mjs';
import {joinRects,rectsOf} from './text.mjs';
const GAP=14,UNIT=96/72,NEAR=1.2,BUDGET={pages:9,pixels:48e6,small:20e6,page:16e6};
/** The first page whose end is below y. tops: where each page begins. */
export function pageAt(tops,y){let a=0,b=tops.length-1;while(a<b){const m=(a+b+1)>>1;if(tops[m]<=y)a=m;else b=m-1}return a+1}
/** Which drawn pages to give back: furthest from the view first, never one in view. drawn: [[n,pixels],…] */
export function giveBack(drawn,first,last,pages=BUDGET.pages,pixels=BUDGET.pixels){
  const far=n=>n<first?first-n:n>last?n-last:0,left=[...drawn].sort((a,b)=>far(b[0])-far(a[0])),out=[];let sum=left.reduce((s,d)=>s+d[1],0);
  while(left.length&&(left.length>pages||sum>pixels)&&far(left[0][0])>0){const d=left.shift();sum-=d[1];out.push(d[0])}return out;
}
export class Pages{
  /** paint(page) puts highlights on a page; link(annotation) follows a link; moved(n) says which page is in view. */
  constructor({js,pdf,texts,paint=()=>{},link=()=>{},moved=()=>{}}){
    Object.assign(this,{js,pdf,texts,paint,link,moved,all:[],tops:[],zoom:'width',scale:1,now:1,busy:null,ends:new AbortController(),dead:false});
    this.node=box('rl-pages');this.node.tabIndex=0;this.node.setAttribute('aria-label','Pages');this.node.addEventListener('scroll',()=>this.soon(),{passive:true});
    this.small=matchMedia('(pointer:coarse)').matches;
  }
  async start(zoom='width',page=1,part=0){
    const p=await this.pdf.getPage(1),v=p.getViewport({scale:1});this.first={w:v.width,h:v.height};this.zoom=zoom||'width';
    for(let n=1;n<=this.pdf.numPages;n++){const node=box('rl-page');node.dataset.page=n;node.setAttribute('role','region');node.setAttribute('aria-label','Page '+n);this.all.push({n,node,w:v.width,h:v.height,known:n===1})}
    this.node.replaceChildren(...this.all.map(x=>x.node));this.lay();this.go(page,part);
    this.watch=new ResizeObserver(()=>{if(this.zoom==='width'&&this.node.clientWidth!==this.wide)this.setZoom('width')});this.watch.observe(this.node);
    addEventListener('pointerup',()=>{for(const p of this.all)p.words?.classList.remove('selecting')},{signal:this.ends.signal});
  }
  /** Sizes and places. The spot in view stays where it is. */
  lay(){
    this.wide=this.node.clientWidth;const widest=Math.max(...this.all.map(p=>p.w));this.scale=this.zoom==='width'?Math.max(.2,(this.wide-2*GAP)/widest):this.zoom*UNIT;
    let y=GAP;this.tops=this.all.map(p=>{const t=y;p.node.style.width=Math.floor(p.w*this.scale)+'px';p.node.style.height=Math.floor(p.h*this.scale)+'px';p.node.style.setProperty('--total-scale-factor',String(this.scale));y+=Math.floor(p.h*this.scale)+GAP;return t});
  }
  spot(){const y=this.node.scrollTop,n=pageAt(this.tops,y+GAP);return {n,part:(y-this.tops[n-1])/(this.all[n-1].h*this.scale)}}
  setZoom(z){const at=this.spot();this.zoom=z==='width'?z:Math.min(5,Math.max(.25,z));this.lay();for(const p of this.all)p.sharp=false;this.go(at.n,at.part)}
  get percent(){return Math.round(this.scale/UNIT*100)}
  go(n,part=0){n=Math.min(this.all.length,Math.max(1,n|0));this.node.scrollTop=this.tops[n-1]+part*this.all[n-1].h*this.scale-(part?0:GAP/2);this.soon()}
  /** Brings a box of a page into view. */
  show(n,rect){const h=this.all[n-1].h*this.scale,y=this.tops[n-1]+(rect?rect[1]*h:0),top=this.node.scrollTop,high=this.node.clientHeight;if(!rect)return this.go(n);if(y<top+40||y+rect[3]*h>top+high-60)this.node.scrollTop=Math.max(0,y-high*.3);const x=rect[0]*this.all[n-1].w*this.scale;if(x<this.node.scrollLeft||x>this.node.scrollLeft+this.wide-60)this.node.scrollLeft=Math.max(0,x-40);this.soon()}
  soon(){if(this.wait||this.dead)return;this.wait=requestAnimationFrame(()=>{this.wait=0;this.look()})}
  look(){
    if(this.dead)return;const y=this.node.scrollTop,high=this.node.clientHeight||1,first=pageAt(this.tops,y),last=pageAt(this.tops,y+high),mid=pageAt(this.tops,y+high*.4);
    if(mid!==this.now){this.now=mid;this.moved(mid)}
    this.from=pageAt(this.tops,y-high*NEAR);this.to=pageAt(this.tops,y+high*(1+NEAR));
    const drawn=this.all.filter(p=>p.canvas).map(p=>[p.n,p.canvas.width*p.canvas.height]);for(const n of giveBack(drawn,first,last,BUDGET.pages,this.small?BUDGET.small:BUDGET.pixels))this.drop(this.all[n-1]);
    if(this.busy&&(this.busy.p.n<this.from||this.busy.p.n>this.to))this.busy.task?.cancel();
    this.next(first,last);
  }
  next(first,last){
    if(this.busy||this.dead)return;
    const want=[];for(let n=first;n<=last;n++)want.push(n);for(let d=1;last+d<=this.to||first-d>=this.from;d++){if(last+d<=this.to)want.push(last+d);if(first-d>=this.from)want.push(first-d)}
    const p=want.map(n=>this.all[n-1]).find(p=>!p.sharp&&!p.bad);if(!p)return;
    const busy=this.busy={p};this.draw(p,busy).catch(e=>{if(e?.name!=='RenderingCancelledException'){p.bad=true;p.node.replaceChildren(box('rl-page-bad',el('p','This page could not be shown.'),button('Try again',()=>{p.bad=false;p.node.replaceChildren();this.soon()},{cls:'sm'})))}}).finally(()=>{this.busy=null;this.soon()});
  }
  async draw(p,busy){
    const page=await this.pdf.getPage(p.n),size=page.getViewport({scale:1});if(this.dead)return;
    if(!p.known||p.w!==size.width||p.h!==size.height){   // the real size of this page; what is in view does not jump
      const at=this.spot(),differs=p.w!==size.width||p.h!==size.height;Object.assign(p,{w:size.width,h:size.height,known:true});if(differs){this.lay();this.node.scrollTop=this.tops[at.n-1]+at.part*this.all[at.n-1].h*this.scale}
    }
    const scale=this.scale,ratio=Math.min(globalThis.devicePixelRatio||1,this.small?2:3,Math.sqrt(BUDGET.page/(p.w*p.h*scale*scale))),view=page.getViewport({scale:scale*ratio}),canvas=el('canvas');
    canvas.width=Math.max(1,Math.floor(view.width));canvas.height=Math.max(1,Math.floor(view.height));canvas.setAttribute('aria-hidden','true');
    busy.task=page.render({canvas,viewport:view});
    try{await busy.task.promise}catch(e){canvas.width=canvas.height=0;throw e}
    if(this.dead)return;
    if(p.canvas){p.canvas.replaceWith(canvas);p.canvas.width=p.canvas.height=0}else p.node.prepend(canvas);
    p.canvas=canvas;p.sharp=scale===this.scale;
    if(!p.words){await this.letters(p,page);await this.links(p,page).catch(()=>{})}
  }
  async letters(p,page){
    const words=box('textLayer'),marks=box('rl-marks'),content=await page.getTextContent(),layer=new this.js.TextLayer({textContentSource:content,container:words,viewport:page.getViewport({scale:this.scale})});
    p.node.append(marks,words);p.words=words;p.marks=marks;await layer.render();const text=await this.texts.get(p.n);if(p.words!==words)return;p.spans=layer.textDivs;p.text=text;
    words.append(box('endOfContent'));
    words.addEventListener('pointerdown',()=>words.classList.add('selecting'));   // a drag over an empty spot does not select the whole page
    this.paint(p);
  }
  async links(p,page){
    const view=page.getViewport({scale:1}),list=(await page.getAnnotations()).filter(a=>a.subtype==='Link'&&(a.url||a.dest||a.action));if(!list.length||this.dead||!p.words)return;
    const layer=box('rl-links');
    for(const a of list){
      const [x1,y1]=view.convertToViewportPoint(a.rect[0],a.rect[1]),[x2,y2]=view.convertToViewportPoint(a.rect[2],a.rect[3]),b=el('button');b.type='button';b.setAttribute('aria-label',a.url?'Link to '+a.url:'Go to another place in this paper');b.title=a.url||'';
      const s={left:Math.min(x1,x2)/p.w,top:Math.min(y1,y2)/p.h,width:Math.abs(x2-x1)/p.w,height:Math.abs(y2-y1)/p.h};for(const [k,v] of Object.entries(s))b.style[k]=v*100+'%';b.onclick=()=>this.link(a);layer.append(b);
    }
    p.node.append(layer);
  }
  drop(p){if(p.canvas){p.canvas.width=p.canvas.height=0}for(const k of ['canvas','words','marks','spans','text'])p[k]=null;p.sharp=false;p.node.replaceChildren();this.pdf.getPage(p.n).then(x=>x.cleanup()).catch(()=>{})}
  repaint(n){for(const p of n?[this.all[n-1]]:this.all)if(p.marks)this.paint(p)}
  /** The boxes of a stretch of a page's words: measured where the page is drawn, worked out from the letters where it is not. */
  rects(n,start,end,text){
    const p=this.all[n-1];if(!p.spans)return rectsOf(text,start,end);
    const at=p.node.getBoundingClientRect(),out=[];
    p.text.items.forEach((it,i)=>{const s=p.spans[i],t=s?.firstChild;if(!t||it.end<=start||it.at>=end||!it.str.trim())return;const r=document.createRange();r.setStart(t,Math.max(0,start-it.at));r.setEnd(t,Math.min(t.length,end-it.at));for(const c of r.getClientRects())out.push([(c.left-at.left)/at.width,(c.top-at.top)/at.height,c.width/at.width,c.height/at.height])});
    return out.length?joinRects(out,p.h/p.w):rectsOf(p.text,start,end);
  }
  /** What is selected, by page: [{n,start,end,text}] in the letters of the page's text. */
  selected(){
    const s=getSelection();if(!s||s.isCollapsed||!s.rangeCount)return [];
    const r=s.getRangeAt(0),out=[];
    for(const p of this.all){
      if(!p.spans||!r.intersectsNode(p.words))continue;let start=null,end=null;
      p.spans.forEach((span,i)=>{
        const it=p.text.items[i],t=span.firstChild;if(!it||!t||!span.isConnected||!r.intersectsNode(t))return;
        const a=r.startContainer===t?r.startOffset:0,b=r.endContainer===t?r.endOffset:t.length;if(b<=a)return;
        if(start===null||it.at+a<start)start=it.at+a;if(end===null||it.at+b>end)end=it.at+b;
      });
      if(start!==null&&p.text.text.slice(start,end).trim())out.push({n:p.n,start,end,text:p.text});
    }
    return out;
  }
  close(){this.dead=true;this.ends.abort();this.watch?.disconnect();cancelAnimationFrame(this.wait);this.busy?.task?.cancel();for(const p of this.all)if(p.canvas)p.canvas.width=p.canvas.height=0;this.node.remove()}
}
