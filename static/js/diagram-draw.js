/* Diagrams in Markdown (hub 1.303.0, docs/diagrams.md): what a ```mermaid block of a Markdown text becomes on the page. mdBlock (static/js/markdown.js) asks dgFigure()
   for it; the text is read by diagram-read.js and gets its places from diagram-lay.js.
   - Drawn with createElementNS and text nodes: the text comes from project files and agents. No markup, no style from it, nothing that can be pressed in it.
     Colours are the theme's, by classes in style.css.
   - What cannot be read is shown as the text it is, with one sentence that says why.
   - It never holds the page: tidying has a time limit, a page with several diagrams draws them one after the other, and what was laid out once is kept, so a text that is
     drawn again (an answer that grows, a ticked box) does not flicker.
   - A screen reader gets a list of what is joined to what; the picture itself is hidden from it. */
const DG_SVG='http://www.w3.org/2000/svg',DG_TIME=250,DG_AT_ONCE=90,dgKept=new Map(),dgAsText=new Set(),dgWaiting=[],dgClockNow={spent:0,open:false,timer:0};let dgCount=0,dgPen=null,dgLast=null;
function dgNew(tag,at,...kids){const n=document.createElementNS(DG_SVG,tag);for(const [k,v] of Object.entries(at||{}))if(v!==undefined&&v!=='')n.setAttribute(k,typeof v==='number'?String(Math.round(v*100)/100):v);if(kids.length)n.append(...kids);return n}
function dgNow(){return typeof performance==='object'?performance.now():Date.now()}
/* ---- reading and laying out, once for every text ---- */
function dgFamily(){try{return getComputedStyle(document.body).fontFamily||'sans-serif'}catch(e){return 'sans-serif'}}
function dgMeasure(family){
  if(!dgPen){try{dgPen=document.createElement('canvas').getContext('2d')}catch(e){}}
  if(!dgPen||!dgPen.measureText)return (s,size,weight)=>[...s].reduce((a,c)=>a+(c.codePointAt(0)>0x2e80?1:/[A-Z_mwMW@%]/.test(c)?.75:.56),0)*size*(weight>=600?1.06:1);
  let font='';return (s,size,weight)=>{const f=`${weight} ${size}px ${family}`;if(f!==font)dgPen.font=font=f;return dgPen.measureText(s).width};
}
/** {scene, tree} or {why}. */
function dgMade(text,wait){
  const family=dgFamily(),key=family+'\n'+text,was=dgKept.get(key);if(was){dgKept.delete(key);dgKept.set(key,was);return was}
  if(wait)return null;
  const from=dgNow();let got;
  try{const tree=dgRead(text);got={tree,scene:dgLay(tree,dgMeasure(family),()=>dgNow()-from<DG_TIME)}}
  catch(e){got={why:e.dg?e.message:'It could not be drawn.'}}
  dgKept.set(key,got);if(dgKept.size>80)dgKept.delete(dgKept.keys().next().value);
  return got;
}
/* ---- the figure ---- */
function dgFigure(text){
  const fig=el('figure',undefined,'dg');text=String(text);
  const c=dgClockNow;if(!c.timer){c.spent=0;c.timer=setTimeout(()=>{c.timer=0},0)}   // how long this turn of the page has drawn already
  const kept=dgMade(text,true);
  if(kept||c.spent<DG_AT_ONCE&&!dgWaiting.length){const t=dgNow();dgFill(fig,text,kept||dgMade(text));c.spent+=dgNow()-t;return fig}
  fig.append(el('p','Drawing…','muted small-note'));dgWaiting.push([fig,text]);if(dgWaiting.length===1)setTimeout(dgNext,0);
  return fig;
}
function dgNext(){
  let next=dgWaiting.findIndex(([f])=>f.isConnected!==false&&(!f.getBoundingClientRect||f.getBoundingClientRect().top<innerHeight*2));if(next<0)next=0;   // the ones near the window first
  const [fig,text]=dgWaiting.splice(next,1)[0];
  if(fig.isConnected!==false||dgKept.size<4)dgFill(fig,text,dgMade(text));
  if(dgWaiting.length)setTimeout(dgNext,0);
}
function dgFill(fig,text,got){
  try{dgPut(fig,text,got)}catch(e){dgPut(fig,text,{why:'It could not be drawn.'})}   // one of them never takes the text around it, or the ones that wait, with it
}
/** What waits to be drawn in a node, for whoever needs it whole (print-one.js). */
async function dgDone(node){while(dgWaiting.some(([f])=>node.contains(f)))await new Promise(y=>setTimeout(y,30))}
function dgPut(fig,text,got){
  if(got.why){fig.className='dg dg-not';fig.replaceChildren(el('pre',text,'preview-text md-code'),el('p','Shown as text. '+got.why,'muted small-note'));return}
  const {tree,scene}=got,name=tree.title||tree.what,view=el('div',undefined,'dg-view'),bar=el('div',undefined,'dg-bar'),told=dgTold(tree),flip=el('button','Show the text','sm ghost'),large=el('button','Large','sm ghost');
  fig.setAttribute('aria-label',tree.title?`${tree.what}: ${tree.title}`:tree.what);flip.type=large.type='button';
  const show=()=>{const as=dgAsText.has(text);view.className=as?'dg-source':'dg-view';if(as)view.replaceChildren(el('pre',text,'preview-text md-code'));else{const svg=dgDraw(scene,name);svg.style.width=scene.w+'px';svg.style.minWidth=Math.round(Math.min(scene.w,Math.max(280,scene.w*.62)))+'px';view.replaceChildren(svg,told)}flip.textContent=as?'Show the diagram':'Show the text'};
  flip.onclick=()=>{if(!dgAsText.delete(text))dgAsText.add(text);show()};
  large.onclick=()=>dgLarge(tree,scene,name);
  view.addEventListener('click',e=>{   // the picture itself is a large button for a mouse or a finger
    if(dgAsText.has(text)||e.target===view||fig.closest('.cv'))return;const s=typeof getSelection==='function'?getSelection():null;if(s&&!s.isCollapsed)return;dgLarge(tree,scene,name)});
  bar.append(flip,large);
  if(typeof moreMenu==='function'){
    const more=moreMenu('dg-more-'+(++dgCount),'More','More for this diagram');more.button.className='sm ghost';
    const item=(label,fn)=>{const b=el('button',label);b.type='button';b.onclick=run(fn);more.menu.append(b)};
    item('Copy as text',async()=>{if(!await copyText(text))throw Error('The browser did not let the hub copy.');notice('The text of the diagram is copied.')});
    item('Save as SVG',()=>dgSave(scene,name,'svg',fig));item('Save as PNG',()=>dgSave(scene,name,'png',fig));bar.append(more.wrap);
  }
  show();fig.replaceChildren(view,bar);
}
/** The diagrams in a text that the hub shows as it is written (a task, a skill, a memory), to stand under it. */
function dgUnder(text){
  const out=[],go=list=>{for(const b of list){if(b.t==='code'&&/^(mermaid|mmd)$/.test(b.lang))out.push(dgFigure(b.text));for(const k of b.items||[])go(k.kids);if(b.kids)go(b.kids)}};
  if(!/(^|\n)[ >]*(`{3,}|~{3,})\s*(mermaid|mmd)\b/i.test(String(text||'')))return out;
  try{go(mdParse(String(text).slice(0,MD_MAX)))}catch(e){}return out.slice(0,20);
}
function dgAfter(node,text){
  const was=node.nextElementSibling;if(was&&was.classList.contains('dg-under'))was.remove();
  const all=dgUnder(text);if(!all.length)return;const box=el('div',undefined,'md-body dg-under');box.append(...all);node.after(box);
}
/* ---- marks to SVG ---- */
function dgOutlinePath(m){
  const {x,y,w,h}=m,p=(...a)=>'M'+a.map(([u,v])=>dgNum(u)+' '+dgNum(v)).join('L')+'Z',s=h*.35;
  switch(m.shape){
    case 'diamond':case 'choice':return p([x+w/2,y],[x+w,y+h/2],[x+w/2,y+h],[x,y+h/2]);
    case 'hex':return p([x+h*.3,y],[x+w-h*.3,y],[x+w,y+h/2],[x+w-h*.3,y+h],[x+h*.3,y+h],[x,y+h/2]);
    case 'lean':return p([x+s,y],[x+w,y],[x+w-s,y+h],[x,y+h]);case 'back':return p([x,y],[x+w-s,y],[x+w,y+h],[x+s,y+h]);
    case 'trap':return p([x+s,y],[x+w-s,y],[x+w,y+h],[x,y+h]);case 'trapflip':return p([x,y],[x+w,y],[x+w-s,y+h],[x+s,y+h]);
    case 'flag':return p([x,y],[x+w,y],[x+w,y+h],[x,y+h],[x+14,y+h/2]);
    case 'cyl':return `M${dgNum(x)} ${dgNum(y+8)}A${dgNum(w/2)} 8 0 0 1 ${dgNum(x+w)} ${dgNum(y+8)}V${dgNum(y+h-8)}A${dgNum(w/2)} 8 0 0 1 ${dgNum(x)} ${dgNum(y+h-8)}Z`;
  }
  return '';
}
function dgNum(v){return Math.round(v*100)/100}
function dgPathText(pts){return pts.map(([k,...v])=>k+v.map(dgNum).join(' ')).join('')}
function dgHeads(e){   // what an arrow ends in: [tag, attributes] in order
  const {x,y,dx,dy}=e,at=(back,side)=>[dgNum(x-dx*back-dy*side),dgNum(y-dy*back+dx*side)],p=(...a)=>a.map(q=>q.join(' ')).join('L'),ring=(back,r,cls)=>{const [cx,cy]=at(back,0);return ['circle',{cx,cy,r,class:cls}]},bar=(back,s)=>'M'+p(at(back,-s),at(back,s));
  switch(e.kind){
    case 'arrow':return [['path',{d:'M'+p(at(0,0),at(9.5,-4.6),at(7.5,0),at(9.5,4.6))+'Z',class:'dg-head'}]];
    case 'open':return [['path',{d:'M'+p(at(9,-5),at(0,0),at(9,5)),class:'dg-stroke'}]];
    case 'cross':return [['path',{d:'M'+p(at(1,-4.5),at(10,4.5))+'M'+p(at(1,4.5),at(10,-4.5)),class:'dg-stroke dg-cross'}]];
    case 'circle':return [ring(4.5,4,'dg-hollow')];
    case 'tri':return [['path',{d:'M'+p(at(0,0),at(13,-7),at(13,7))+'Z',class:'dg-hollow'}]];
    case 'full':case 'hollow':return [['path',{d:'M'+p(at(0,0),at(8,-5),at(16,0),at(8,5))+'Z',class:e.kind==='full'?'dg-head dg-stroke-too':'dg-hollow'}]];
    case 'one':return [['path',{d:bar(6,6)+bar(11,6),class:'dg-stroke'}]];
    case 'maybe':return [['path',{d:bar(6,6),class:'dg-stroke'}],ring(14,4,'dg-hollow')];
    case 'many':return [['path',{d:'M'+p(at(0,-7),at(12,0),at(0,7))+bar(15,6),class:'dg-stroke'}]];
    case 'any':return [['path',{d:'M'+p(at(0,-7),at(12,0),at(0,7)),class:'dg-stroke'}],ring(16,4,'dg-hollow')];
  }
  return [];
}
function dgLineMark(m){
  const g=dgNew('g',{class:'dg-line dg-'+m.line+(m.tone?' dg-t-'+m.tone:'')});if(m.line==='none')return g;
  const pts=m.pts.map(p=>[...p]),near=(p,e)=>Math.hypot(p.at(-2)-e.x,p.at(-1)-e.y);
  for(const e of m.ends){const back={arrow:6,tri:12,full:14,hollow:15,circle:8}[e.kind]||0;if(!back)continue;const p=near(pts[0],e)<near(pts.at(-1),e)?pts[0]:pts.at(-1);p[p.length-2]-=e.dx*back;p[p.length-1]-=e.dy*back}   // the line stops inside its head
  g.append(dgNew('path',{d:dgPathText(pts),class:'dg-path'}));for(const e of m.ends)for(const [tag,at] of dgHeads(e))g.append(dgNew(tag,at));return g;
}
function dgBoxMark(m){
  const {x,y,w,h}=m,tone=m.tone?' dg-t-'+m.tone:'',s=m.shape,rect=(cls,r,more)=>dgNew('rect',{x,y,width:w,height:h,rx:r,class:cls+tone,...more}),g=(...k)=>dgNew('g',{},...k),lines=d=>dgNew('path',{d,class:'dg-inner'+tone});
  if(m.area)return rect('dg-area',12);
  switch(s){
    case 'words':return rect('dg-ground',4);case 'frame':return rect('dg-frame',6);case 'wash':return rect('dg-wash',8);case 'band':return rect('dg-band'+(m.odd?' dg-odd':''),0);case 'bar':return rect('dg-box dg-busy',2);case 'tag':return rect('dg-tag',4);case 'plain':return rect('dg-ground',4);
    case 'task':return rect('dg-task'+(m.state?' dg-'+m.state:'')+(m.done?' dg-done':''),4);
    case 'round':return rect('dg-box',10);case 'stadium':return rect('dg-box',h/2);case 'note':return rect('dg-note',3);case 'fork':return rect('dg-solid',3);
    case 'circle':return dgNew('circle',{cx:x+w/2,cy:y+h/2,r:w/2,class:'dg-box'+tone});
    case 'dbl':return g(dgNew('circle',{cx:x+w/2,cy:y+h/2,r:w/2,class:'dg-box'+tone}),dgNew('circle',{cx:x+w/2,cy:y+h/2,r:w/2-4,class:'dg-inner'+tone}));
    case 'start':return dgNew('circle',{cx:x+w/2,cy:y+h/2,r:w/2,class:'dg-solid'});
    case 'end':return g(dgNew('circle',{cx:x+w/2,cy:y+h/2,r:w/2,class:'dg-box'}),dgNew('circle',{cx:x+w/2,cy:y+h/2,r:w/2-4.5,class:'dg-solid'}));
    case 'sub':return g(rect('dg-box',4),lines(`M${dgNum(x+7)} ${dgNum(y)}V${dgNum(y+h)}M${dgNum(x+w-7)} ${dgNum(y)}V${dgNum(y+h)}`));
    case 'cyl':return g(dgNew('path',{d:dgOutlinePath(m),class:'dg-box'+tone}),lines(`M${dgNum(x)} ${dgNum(y+8)}A${dgNum(w/2)} 8 0 0 0 ${dgNum(x+w)} ${dgNum(y+8)}`));
  }
  const d=dgOutlinePath(m);return d?dgNew('path',{d,class:'dg-box'+tone,'stroke-linejoin':'round'}):rect('dg-box',6);
}
const DG_SLICES=['blue','orange','green','purple','yellow','teal','pink','red'];
function dgMark(m){
  const {x,y,w,h}=m;
  switch(m.t){
    case 'box':return dgBoxMark(m);case 'line':return dgLineMark(m);
    case 'text':{const n=dgNew('text',{x,y:y+m.size*.35,'font-size':m.size,'font-weight':m.weight,'text-anchor':m.left?'start':'middle',class:m.cls});n.textContent=m.s;return n}
    case 'rule':return dgNew('path',{d:`M${dgNum(x)} ${dgNum(y)}H${dgNum(x+w)}`,class:'dg-rule'});case 'cut':return dgNew('path',{d:`M${dgNum(x)} ${dgNum(y)}H${dgNum(x+w)}`,class:'dg-cut'});
    case 'life':return dgNew('path',{d:`M${dgNum(x)} ${dgNum(y)}V${dgNum(y+h)}`,class:m.plain?'dg-axis':'dg-life'});case 'grid':return dgNew('path',{d:`M${dgNum(x)} ${dgNum(y)}V${dgNum(y+h)}`,class:'dg-grid'});
    case 'num':{const wide=Math.max(8.5,5+String(m.s).length*3.4),n=dgNew('text',{x,y:y+3.6,'font-size':10.5,'font-weight':700,'text-anchor':'middle',class:'dg-count'});n.textContent=m.s;return dgNew('g',{},dgNew('rect',{x:x-wide,y:y-8.5,width:2*wide,height:17,rx:8.5,class:'dg-solid'}),n)}
    case 'person':return dgNew('path',{d:`M${dgNum(x-6)} ${dgNum(y+7)}a6 6 0 1 0 12 0a6 6 0 1 0 -12 0ZM${dgNum(x-11)} ${dgNum(y+25)}a11 10 0 0 1 22 0`,class:'dg-person'});
    case 'stone':return dgNew('path',{d:`M${dgNum(x)} ${dgNum(y-8)}l8 8l-8 8l-8 -8Z`,class:'dg-stone'+(m.crit?' dg-crit':'')});case 'dot':return dgNew('circle',{cx:x,cy:y,r:5,class:'dg-dot dg-t-'+m.tone});
    case 'swatch':return dgNew('rect',{x,y,width:12,height:12,rx:3,class:'dg-slice dg-t-'+DG_SLICES[m.k]});
    case 'slice':{const {cx,cy,r,a,b}=m;if(b-a>6.28)return dgNew('circle',{cx,cy,r,class:'dg-slice dg-t-'+DG_SLICES[m.k]});const q=t=>dgNum(cx+r*Math.cos(t))+' '+dgNum(cy+r*Math.sin(t));return dgNew('path',{d:`M${dgNum(cx)} ${dgNum(cy)}L${q(a)}A${r} ${r} 0 ${b-a>Math.PI?1:0} 1 ${q(b)}Z`,class:'dg-slice dg-t-'+DG_SLICES[m.k]})}
  }
  return dgNew('g',{});
}
function dgDraw(scene){const s=dgNew('svg',{viewBox:`0 0 ${scene.w} ${scene.h}`,width:scene.w,height:scene.h,class:'dg-svg','aria-hidden':'true',focusable:'false'});for(const m of scene.marks)s.append(dgMark(m));return s}
/* ---- in words ---- */
function dgTold(d){
  const box=el('div',undefined,'sr-only'),line=s=>String(s).replace(/\s+/g,' ').trim(),list=(items,tag='ul')=>{const l=el(tag);for(const i of items){const li=el('li',Array.isArray(i)?i[0]:i);if(Array.isArray(i)&&i[1].length)li.append(list(i[1]));l.append(li)}return l},say=(sum,items,tag)=>{box.append(el('p',sum));if(items.length)box.append(list(items,tag))};
  if(d.kind==='graph'){
    const names=new Map([...d.groups.map(g=>[g.id,line(g.title||'a group')]),...d.nodes.map(n=>[n.id,line(n.text)||{start:'Start',end:'End',choice:'a choice',fork:'a fork'}[n.shape]||'a box'])]),of=i=>names.get(i),joined=new Set(d.edges.flatMap(e=>[e.from,e.to])),words=e=>e.text?': '+line(e.text):'';
    const one=e=>{
      const a=of(e.from),b=of(e.to),card=(k,n)=>DG_CARD_WORDS[k]?`${DG_CARD_WORDS[k]} of ${n}`:n;
      if(DG_CARD_WORDS[e.head])return `${card(e.tail,a)} with ${card(e.head,b)}${words(e)}`;if(e.note)return `Note on ${b}: ${a}`;
      const near=e.near?` (${e.near})`:'',far=e.far?` (${e.far})`:'',back=['tri','full','hollow'].includes(e.tail),[k,x,y]=back?[e.tail,b+far,a+near]:[e.head,a+near,b+far];
      if(k==='tri')return `${x} is a kind of ${y}${words(e)}`;if(k==='full')return `${y} is made of ${x}${words(e)}`;if(k==='hollow')return `${y} has ${x}${words(e)}`;
      const to=e.head!=='none',fro=!!e.tail&&e.tail!=='none';return (to&&fro?`${a}${near} and ${b}${far} lead to each other`:to?`${a}${near} leads to ${b}${far}`:fro?`${b}${far} leads to ${a}${near}`:`${a}${near} is joined with ${b}${far}`)+words(e);
    };
    const drawn=d.edges.filter(e=>e.line!=='none');
    say(`${d.what} with ${countNoun(d.nodes.length,'box','boxes')} and ${countNoun(drawn.length,'arrow')}.`,[...drawn.map(one),...d.groups.map(g=>`${of(g.id)} holds ${[...d.nodes.filter(n=>n.group===g.id),...d.groups.filter(x=>x.parent===g.id)].map(n=>of(n.id)).join(', ')}`),
      ...d.nodes.filter(n=>n.fields&&n.fields.length||n.rows&&n.rows.length+n.acts.length).map(n=>`${of(n.id)}: ${(n.fields?n.fields.map(f=>line(f.filter(Boolean).join(' '))):[...n.rows,...n.acts]).join('; ')}`),...d.nodes.filter(n=>!joined.has(n.id)&&!n.group&&!n.fields&&!n.rows).map(n=>of(n.id)+' stands alone')]);
  }else if(d.kind==='seq'){
    const names=new Map(d.who.map(w=>[w.id,line(w.text)])),out=[];for(const s of d.steps){if(s.t==='say')out.push(`${names.get(s.from)} to ${s.from===s.to?'itself':names.get(s.to)}: ${line(s.text)}`);if(s.t==='note')out.push(`Note at ${s.at.map(x=>names.get(x)).join(' and ')}: ${line(s.text)}`);if(s.t==='open'&&s.frame!=='rect')out.push(`${DG_FRAMES[s.frame]}: ${line(s.text)}`);if(s.t==='next')out.push(`Or: ${line(s.text)}`);if(s.t==='shut')out.push('End of this part')}
    say(`${d.what} between ${[...names.values()].join(', ')}.`,out,'ol');
  }else if(d.kind==='pie'){const sum=d.parts.reduce((a,p)=>a+p.v,0);say(`${d.what} with ${countNoun(d.parts.length,'part')}.`,d.parts.map(p=>`${line(p.text)}: ${(p.v/sum*100).toFixed(1).replace('.0','')}%`))}
  else if(d.kind==='gantt'){const at=t=>new Date(t).toISOString().slice(0,d.clock?16:10).replace('T',' ');say(`${d.what}, ${countNoun(d.tasks.length,'line')}.`,d.tasks.map(t=>`${t.section?line(t.section)+', ':''}${line(t.text)}: ${t.stone?'on '+at(t.from):at(t.from)+' to '+at(d.clock?t.to:Math.max(t.from,t.to-DG_DAY))}${t.done?', done':t.active?', under way':''}${t.crit?', critical':''}`))}
  else if(d.kind==='mind'){const tree=n=>[line(n.text),n.kids.map(tree)];say(d.what+'.',[tree(d.root)])}
  else say(d.what+'.',d.times.map(t=>`${t.section?line(t.section)+', ':''}${line(t.at)}: ${t.what.map(line).join('; ')}`));
  return box;
}
/* ---- large: a window of its own with the canvas's hands (static/js/canvas-view.js) ---- */
function dgLarge(tree,scene,name){
  if(dgLast&&dgLast.open)return;
  const d=el('dialog',undefined,'cv-dialog dg-dialog'),head=el('div',undefined,'cv-head'),words=el('div',undefined,'cv-headwords'),title=el('h2',name),acts=el('div',undefined,'actions'),close=el('button','Close','sm'),main=el('div',undefined,'cv-main'),stage=el('div',undefined,'cv dg-stage'),svg=dgDraw(scene);
  dgLast=d;d.id='dg-dialog';title.id='dg-dialog-title';d.setAttribute('aria-labelledby',title.id);close.type='button';close.onclick=()=>shut(d);words.append(title,el('span','Drag to move it. The wheel or two fingers zoom.','muted small-note dg-how'));acts.append(close);head.append(words,acts);
  stage.tabIndex=0;stage.setAttribute('role','group');stage.setAttribute('aria-label',name+'. The arrow keys move it, plus and minus zoom, 1 shows all of it.');stage.append(svg,dgTold(tree));main.append(stage);d.append(head,main);
  const bd={node:stage,cam:{x:0,y:0,z:1},own:false,space:false,size:()=>({w:stage.clientWidth||600,h:stage.clientHeight||400}),at:(x,y)=>({x:(x-bd.cam.x)/bd.cam.z,y:(y-bd.cam.y)/bd.cam.z}),point:e=>{const r=stage.getBoundingClientRect();return {x:e.clientX-r.left,y:e.clientY-r.top}}};
  bd.draw=()=>{const {x,y,z}=bd.cam;svg.style.transform=`translate(${x}px,${y}px)`;svg.style.width=scene.w*z+'px';svg.style.height=scene.h*z+'px'};
  bd.move=(x,y,z=bd.cam.z)=>{bd.own=true;const s=bd.size();z=Math.min(CV_Z[1],Math.max(CV_Z[0],z));bd.cam={x:Math.min(s.w-40,Math.max(40-scene.w*z,x)),y:Math.min(s.h-40,Math.max(40-scene.h*z,y)),z};bd.draw()};   // never out of sight
  bd.zoom=(by,x,y)=>{const s=bd.size();x??=s.w/2;y??=s.h/2;const p=bd.at(x,y),z=Math.min(CV_Z[1],Math.max(CV_Z[0],bd.cam.z*by));bd.move(x-p.x*z,y-p.y*z,z)};
  bd.fit=()=>{const s=bd.size(),z=Math.min(1.5,Math.max(CV_Z[0],Math.min((s.w-32)/scene.w,(s.h-32)/scene.h)));bd.move((s.w-scene.w*z)/2,(s.h-scene.h*z)/2,z);bd.own=false};
  cvHands(bd);stage.append(cvZoomBar(bd));stage.addEventListener('keydown',e=>{if(e.target===stage)cvLookKeys(bd,e)});
  let watch=null;if(typeof ResizeObserver==='function'){watch=new ResizeObserver(()=>{if(!bd.own)bd.fit()});watch.observe(stage)}
  d.addEventListener('cancel',e=>{e.preventDefault();shut(d)});d.addEventListener('close',()=>{if(watch)watch.disconnect();if(dgLast===d)dgLast=null;d.remove()});
  document.body.append(d);openDialog(d);bd.fit();stage.focus({preventScroll:true});d._bd=bd;return d;
}
/* ---- as a picture ---- */
/** Any colour the browser knows as #rrggbb and how solid it is: other programs do not know color-mix. */
function dgPlain(colour,pen){
  if(!colour||colour==='none')return ['none',1];if(/^(transparent|rgba\(0, 0, 0, 0\))$/.test(colour))return ['none',1];
  const m=/^rgb\((\d+), (\d+), (\d+)\)$/.exec(colour);let c=m?[+m[1],+m[2],+m[3],255]:null;
  if(!c&&pen){pen.clearRect(0,0,1,1);pen.fillStyle='#000';pen.fillStyle=colour;pen.fillRect(0,0,1,1);c=[...pen.getImageData(0,0,1,1).data]}
  return c?['#'+c.slice(0,3).map(v=>v.toString(16).padStart(2,'0')).join(''),Math.round(c[3]/2.55)/100]:[colour,1];
}
function dgPicture(scene,name,host){   // the drawing as it looks now, with every colour written into it
  const live=dgDraw(scene),at=host.querySelector('.dg-view')||host,had=host.querySelector('svg.dg-svg');
  if(!had){live.style.position='absolute';live.style.visibility='hidden';at.append(live)}
  try{
    const from=had||live,svg=from.cloneNode(true),olds=[from,...from.querySelectorAll('*')],news=[svg,...svg.querySelectorAll('*')];let pen=null;try{const c=document.createElement('canvas');c.width=c.height=1;pen=c.getContext('2d',{willReadFrequently:true})}catch(e){}
    olds.forEach((o,i)=>{
      const n=news[i],s=getComputedStyle(o);n.removeAttribute('class');n.removeAttribute('style');if(/^(svg|g)$/i.test(o.tagName))return;
      const [fill,a]=dgPlain(s.fill,pen),[stroke,b]=dgPlain(s.stroke,pen);n.setAttribute('fill',fill);if(a<1)n.setAttribute('fill-opacity',String(a));
      if(stroke!=='none'){n.setAttribute('stroke',stroke);if(b<1)n.setAttribute('stroke-opacity',String(b));n.setAttribute('stroke-width',String(parseFloat(s.strokeWidth)||1));if(s.strokeDasharray&&s.strokeDasharray!=='none')n.setAttribute('stroke-dasharray',s.strokeDasharray.replace(/px/g,''))}
    });
    svg.removeAttribute('aria-hidden');svg.removeAttribute('focusable');svg.setAttribute('xmlns',DG_SVG);svg.setAttribute('font-family',dgFamily().replace(/"/g,"'"));svg.setAttribute('width',scene.w);svg.setAttribute('height',scene.h);
    const [ground]=dgPlain(getComputedStyle(at).backgroundColor,pen),t=dgNew('title');t.textContent=name;svg.prepend(t,dgNew('rect',{width:scene.w,height:scene.h,fill:ground==='none'?'#ffffff':ground}));
    return new XMLSerializer().serializeToString(svg);
  }finally{live.remove()}
}
async function dgSave(scene,name,kind,host){
  const text=dgPicture(scene,name,host),file=(name.replace(/[^\p{L}\p{N}]+/gu,'-').replace(/^-+|-+$/g,'').toLowerCase().slice(0,60)||'diagram')+'.'+kind;let blob;
  if(kind==='svg')blob=new Blob(['<?xml version="1.0" encoding="UTF-8"?>\n'+text+'\n'],{type:'image/svg+xml'});
  else blob=await new Promise((yes,no)=>{   // drawn from a data: address, which the page's rules allow
    const bad=()=>no(Error('This browser could not make a PNG of it. Save as SVG works everywhere.')),img=new Image(),late=setTimeout(bad,15000);img.onerror=()=>{clearTimeout(late);bad()};
    img.onload=()=>{clearTimeout(late);try{const by=Math.min(2,8000/scene.w,8000/scene.h,Math.sqrt(16e6/(scene.w*scene.h))),c=document.createElement('canvas');c.width=Math.max(1,Math.round(scene.w*by));c.height=Math.max(1,Math.round(scene.h*by));c.getContext('2d').drawImage(img,0,0,c.width,c.height);c.toBlob(b=>b?yes(b):bad(),'image/png')}catch(e){bad()}};
    img.src='data:image/svg+xml;charset=utf-8,'+encodeURIComponent(text);
  });
  const url=URL.createObjectURL(blob),a=el('a');a.href=url;a.download=file;document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),1000);notice(file+' is saved.');
}
/* Jump to: whoever looks for the word finds out how to write one */
if(typeof window==='object'){window.jumpToExtras=window.jumpToExtras||[];window.jumpToExtras.push(()=>typeof helpOpen==='function'&&(typeof portalMay!=='function'||portalMay('help_docs_list'))?[{label:'Diagrams in Markdown: how to write one',hint:'Guide',words:'mermaid diagram flowchart flow chart sequence state class entity er gantt pie mindmap mind map timeline draw drawing graph boxes arrows picture',run:()=>helpOpen({guide:'docs/diagrams.md'})}]:[])}
