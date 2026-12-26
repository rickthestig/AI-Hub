/* Diagrams in Markdown (hub 1.303.0, docs/diagrams.md): every part of a diagram gets its place. No page in it: dgLay(tree, measure, clock) takes what dgRead gave,
   a way to measure words and a clock, and gives {w, h, marks}: boxes, lines and words with their numbers, which static/js/diagram-draw.js turns into SVG.
   A graph (flowchart, states, classes, entities) is laid out in layers. Everything is worked out as if it ran from top to bottom, x across the layers and
   y along the arrows, and turned at the end for the other directions:
   1 loops are turned round, 2 every box gets a layer, 3 long arrows are cut into one part a layer, and the words of an arrow are a part with a size of its own, so no
   box and no other words can lie on them, 4 the order in a layer is found by sweeps that count crossings, with a group's boxes always beside each other,
   5 the places come from pulling joined parts together under the rule that neighbours stay apart, so boxes cannot overlap, 6 arrows run between the layers.
   When the clock runs out the sweeps stop early: the picture is less tidy, never late. Names start with dg or DG. */
const DG_FONT=14,DG_SMALL=12.5,DG_HIGH=1.36,DG_PAD=14,DG_WRAP=200;
/* ---- words in a width ---- */
function dgWrap(text,size,weight,max,measure){
  const out=[],wide=t=>measure(t,size,weight);
  for(const para of String(text||'').split('\n')){
    let line='';
    const put=(w,gap)=>{const next=line?line+gap+w:w;if(!line||wide(next)<=max){line=next;return}out.push(line);line=w};
    for(const word of para.split(' ')){
      if(wide(word)<=max){put(word,' ');continue}
      let first=true;   // longer than a line: broken after a sign, else between letters
      for(let bit of word.split(/(?<=[/_.\-:,|\\])/)){
        if(wide(bit)<=max){put(bit,first?' ':'');first=false;continue}
        let cur='';for(const c of bit){if(cur&&wide(cur+c)>max){put(cur,first?' ':'');first=false;cur=''}cur+=c}
        if(cur)put(cur,first?' ':'');first=false;
      }
    }
    out.push(line);
  }
  const lines=out.length>24?[...out.slice(0,23),out[23]+' …']:out;
  return {lines,w:Math.max(0,...lines.map(wide)),h:lines.length*size*DG_HIGH,size,weight};
}
/** The words' lines as marks, middle at x (or from x with left) and the block's middle at y. */
function dgSay(marks,box,x,y,how={}){
  const step=box.size*DG_HIGH;
  box.lines.forEach((s,i)=>{if(s)marks.push({t:'text',s,x,y:y-box.h/2+step*(i+.5),size:box.size,weight:box.weight,left:!!how.left,cls:how.cls||'',of:how.of,w:how.measure?how.measure(s,box.size,box.weight):box.w})});
}
/* ---- the shapes of boxes ---- */
function dgSize(n,ctx){
  const {measure}=ctx,wrap=(t,max=DG_WRAP,size=DG_FONT,weight=500)=>dgWrap(t,size,weight,max,measure);
  if(n.shape==='class'||n.shape==='entity')return dgTable(n,ctx);
  if(n.shape==='start')return Object.assign(n,{w:16,h:16,say:null});
  if(n.shape==='end')return Object.assign(n,{w:18,h:18,say:null});
  if(n.shape==='fork')return Object.assign(n,ctx.flat?{w:7,h:72}:{w:72,h:7},{say:null});
  if(n.shape==='choice')return Object.assign(n,{w:30,h:30,say:null});
  const t=wrap(n.text,n.shape==='diamond'?150:n.shape==='note'?220:DG_WRAP,n.shape==='note'?DG_SMALL:DG_FONT,n.shape==='note'?400:500);
  let w=Math.max(40,t.w+28),h=Math.max(36,t.h+18);
  switch(n.shape){
    case 'round':w=t.w+32;break;case 'stadium':w=t.w+36;break;case 'sub':w=t.w+42;break;case 'flag':w=t.w+42;break;case 'note':w=t.w+30;break;
    case 'cyl':w=t.w+32;h=t.h+36;break;
    case 'circle':case 'dbl':w=h=Math.max(38,Math.hypot(t.w,t.h)+(n.shape==='dbl'?24:16));break;
    case 'diamond':w=Math.max(64,t.w*1.6+26);h=Math.max(44,t.h/(.93-t.w/w));break;
    case 'hex':w=t.w+h*.6+22;break;case 'lean':case 'back':case 'trap':case 'trapflip':w=t.w+h*.7+22;break;
  }
  return Object.assign(n,{w:Math.ceil(Math.max(w,40)),h:Math.ceil(h),say:t});
}
/** Classes and entities: a name over rows. */
function dgTable(n,ctx){
  const {measure}=ctx,row=20,rows=[],name=dgWrap(n.text,DG_FONT,650,260,measure),mark=n.mark?dgWrap(`«${n.mark}»`,DG_SMALL,400,260,measure):null;let w=Math.max(name.w,mark?mark.w:0);
  const cut=s=>{let t=[...s];if(t.length>70)t=[...t.slice(0,69),'…'];return t.join('')};
  if(n.shape==='class'){
    for(const list of [n.rows,n.acts]){const g=list.slice(0,40).map(s=>[cut(s)]);if(list.length>40)g.push([`and ${list.length-40} more`]);for(const [s] of g)w=Math.max(w,measure(s,DG_SMALL,400));if(g.length)rows.push(g)}
    n.cols=[0];
  }else{
    const g=n.fields.slice(0,60).map(f=>[cut(f[0]),cut(f[1]),f[2],cut(f[3])]);if(n.fields.length>60)g.push(['',`and ${n.fields.length-60} more`,'','']);
    const wide=[0,1,2,3].map(k=>Math.max(0,...g.map(r=>r[k]?measure(r[k],DG_SMALL,k===2?600:400):0)));let at=0;n.cols=wide.map(x=>{const was=at;if(x)at+=x+14;return was});if(g.length){rows.push(g);w=Math.max(w,at-14)}
  }
  n.head=name.h+(mark?mark.h:0)+14;n.name=name;n.sign=mark;n.parts=rows;n.row=row;
  n.w=Math.ceil(Math.max(70,w+26));n.h=Math.ceil(n.head+rows.reduce((a,g)=>a+g.length*row+10,0));return n;
}
/** How far the outline is from the middle on a side ('top', 'bottom', 'left', 'right'), d away from the middle along that side. */
function dgOutline(n,side,d){
  const up=side==='top'||side==='bottom',a=(up?n.w:n.h)/2,b=(up?n.h:n.w)/2,t=Math.min(1,Math.abs(d)/a);
  switch(n.shape){
    case 'diamond':case 'choice':return b*(1-t);
    case 'circle':case 'dbl':case 'start':case 'end':return Math.sqrt(Math.max(0,b*b-d*d));
    case 'cyl':return up?b-8+8*Math.sqrt(1-t*t):b;
    case 'hex':return up?b:b-n.h*.3*t;
    case 'stadium':return up?b:b-n.h/2+Math.sqrt(Math.max(0,n.h*n.h/4-d*d));
    case 'flag':return side==='left'?b-14*(1-t):b;
    case 'lean':case 'back':case 'trap':case 'trapflip':{
      if(up)return b;const s=n.h*.35,k=(d+n.h/2)/n.h,wide=n.shape==='trap'?1-k:n.shape==='trapflip'?k:(n.shape==='lean')===(side==='left')?1-k:k;return b-s*wide}
    default:return b;
  }
}
function dgReach(n,side){   // how far from the middle of a side an arrow may end
  const up=side==='top'||side==='bottom',a=(up?n.w:n.h)/2;
  if(n.shape==='diamond'||n.shape==='choice')return a*.3;if(['circle','dbl','start','end'].includes(n.shape))return a*.5;
  if(up&&n.shape==='hex')return Math.max(0,a-n.h*.3-4);if(up&&/^(lean|back|trap)/.test(n.shape))return Math.max(0,a-n.h*.35-4);if(up&&n.shape==='stadium')return Math.max(4,a-n.h/2);
  return Math.max(0,a-10);
}
/* ---- a graph ---- */
function dgGraphLay(g,ctx){
  const flat=d=>d==='LR'||d==='RL',nodes=g.nodes.map(n=>({...n})),by=new Map(nodes.map(n=>[n.id,n])),groups=new Map(g.groups.map(x=>[x.id,{...x,kids:[]}]));
  for(const x of groups.values())if(x.parent)groups.get(x.parent).kids.push(x);
  const chain=id=>{const out=[];let p=by.has(id)?by.get(id).group:(groups.get(id)||{}).parent;while(p){out.push(p);p=groups.get(p).parent}return out};
  // a group no arrow leaves from inside is laid out alone and is one box for the rest
  const open=new Set();for(const e of g.edges){const a=chain(e.from),b=chain(e.to);for(const x of a)if(!b.includes(x))open.add(x);for(const x of b)if(!a.includes(x))open.add(x)}
  const inner=(id,dir)=>{   // everything directly under a group (or the whole), closed groups as boxes
    const c={...ctx,flat:flat(dir)},items=[],inside=new Set(),boxes=[];
    const take=(gid,as)=>{
      for(const n of nodes)if((n.group||null)===gid){items.push(Object.assign(dgSize(n,c),{group:as}));inside.add(n.id)}
      for(const x of groups.values())if((x.parent||null)===gid){
        if(open.has(x.id)){boxes.push(Object.assign(x,{up:as,cap:dgCap(x,ctx)}));inside.add(x.id);take(x.id,x.id)}
        else{
          const own=inner(x.id,x.dir||dir),cap=dgCap(x,ctx),strip=cap?cap.h+8:0,w=Math.max(own.w,cap?cap.w:0)+2*DG_PAD,h=own.h+strip+2*DG_PAD;
          items.push({id:x.id,shape:'group',w,h,own,cap,strip,tone:x.tone,group:as,title:x.title});inside.add(x.id);
        }
      }
    };
    take(id,null);
    return dgFlowLay(items,boxes,g.edges.filter(e=>inside.has(e.from)&&inside.has(e.to)),dir,c);
  };
  return inner(null,g.dir);
}
function dgCap(x,ctx){return x.title?dgWrap(x.title,DG_SMALL,650,260,ctx.measure):null}
/** Items that hang together are laid out together; the parts stand beside each other in rows. */
function dgFlowLay(items,boxes,edges,dir,ctx){
  const root=new Map(),find=x=>{while(root.get(x)!==x){root.set(x,root.get(root.get(x)));x=root.get(x)}return x},join=(a,b)=>{a=find(a);b=find(b);if(a!==b)root.set(b,a)};
  for(const x of [...boxes,...items])root.set(x.id,x.id);
  for(const x of boxes)if(x.up)join(x.up,x.id);for(const n of items)if(n.group)join(n.group,n.id);for(const e of edges)join(e.from,e.to);
  const parts=new Map(),order=new Map();items.forEach((n,i)=>{const r=find(n.id);if(!parts.has(r)){parts.set(r,{items:[],boxes:[],edges:[]});order.set(r,i)}parts.get(r).items.push(n)});
  for(const x of boxes)parts.get(find(x.id)).boxes.push(x);for(const e of edges)parts.get(find(e.from)).edges.push(e);
  const flat=dir==='LR'||dir==='RL',done=[...parts.values()].map(p=>dgLayers(p.items,p.boxes,p.edges,dir,ctx));
  if(done.length===1)return done[0];
  const wide=p=>flat?p.h:p.w,high=p=>flat?p.w:p.h,area=done.reduce((a,p)=>a+(p.w+24)*(p.h+24),0),most=Math.max(...done.map(wide),flat?300:Math.min(900,Math.max(430,Math.sqrt(area)*1.5)),flat?Math.sqrt(area):0);
  const marks=[];let x=0,y=0,row=0,far=0;
  for(const p of done){
    if(x&&x+wide(p)>most){y+=row+26;x=0;row=0}
    dgShift(marks,p.marks,flat?y:x,flat?x:y);x+=wide(p)+26;far=Math.max(far,x-26);row=Math.max(row,high(p));
  }
  return flat?{w:y+row,h:far,marks}:{w:far,h:y+row,marks};
}
function dgShift(out,marks,dx,dy){
  for(const m of marks){
    const c={...m};if(c.pts)c.pts=c.pts.map(([k,...v])=>[k,...v.map((q,i)=>q+(i%2?dy:dx))]);
    if(c.x!==undefined){c.x+=dx;c.y+=dy}if(c.cx!==undefined){c.cx+=dx;c.cy+=dy}if(c.ends)c.ends=c.ends.map(e=>({...e,x:e.x+dx,y:e.y+dy}));out.push(c);
  }
}
/* 1: which arrows go against the rest */
function dgAcyclic(ids,links){
  const out=new Map(ids.map(i=>[i,[]])),into=new Map(ids.map(i=>[i,0]));for(const l of links){out.get(l.a).push(l);into.set(l.b,into.get(l.b)+1)}
  const state=new Map(),walk=start=>{const stack=[[start,0]];state.set(start,1);while(stack.length){const top=stack.at(-1),list=out.get(top[0]);if(top[1]>=list.length){state.set(top[0],2);stack.pop();continue}const l=list[top[1]++],s=state.get(l.b);if(s===1)l.back=true;else if(!s){state.set(l.b,1);stack.push([l.b,0])}}};
  for(const i of ids)if(!into.get(i)&&!state.get(i))walk(i);for(const i of ids)if(!state.get(i))walk(i);
  for(const l of links)if(l.back)[l.a,l.b]=[l.b,l.a];
}
/* 2: a layer for every box: as early as its arrows allow, then pulled towards what it is joined to */
function dgRanks(ids,links){
  const rank=new Map(),into=new Map(ids.map(i=>[i,[]])),out=new Map(ids.map(i=>[i,[]]));for(const l of links){into.get(l.b).push(l);out.get(l.a).push(l)}
  const left=new Map(ids.map(i=>[i,into.get(i).length])),line=ids.filter(i=>!left.get(i));
  for(let k=0;k<line.length;k++){const i=line[k];rank.set(i,Math.max(0,...into.get(i).map(l=>rank.get(l.a)+l.len)));for(const l of out.get(i)){left.set(l.b,left.get(l.b)-1);if(!left.get(l.b))line.push(l.b)}}
  for(let turn=0;turn<8;turn++){
    let moved=false;
    for(const i of turn%2?line:[...line].reverse()){
      const a=into.get(i),b=out.get(i);if(!a.length&&!b.length)continue;
      const lo=a.length?Math.max(...a.map(l=>rank.get(l.a)+l.len)):-Infinity,hi=b.length?Math.min(...b.map(l=>rank.get(l.b)-l.len)):Infinity,pull=b.reduce((s,l)=>s+l.pull,0)-a.reduce((s,l)=>s+l.pull,0);
      const to=pull>0?hi:pull<0?lo:rank.get(i);if(isFinite(to)&&to>=lo&&to<=hi&&to!==rank.get(i)){rank.set(i,to);moved=true}
    }
    if(!moved)break;
  }
  const low=Math.min(...rank.values());for(const i of ids)rank.set(i,rank.get(i)-low);return rank;
}
function dgLayers(items,boxes,edges,dir,ctx){
  const flat=dir==='LR'||dir==='RL',{measure,clock}=ctx,by=new Map(items.map(n=>[n.id,n])),box=new Map(boxes.map(b=>[b.id,b]));
  const up=id=>{const out=[];let p=by.has(id)?by.get(id).group:(box.get(id)||{}).up;while(p){out.push(p);p=box.get(p).up}return out};
  const members=new Map(boxes.map(b=>[b.id,[]]));for(const n of items)for(const p of up(n.id))members.get(p).push(n);
  for(const n of items){n.across=flat?n.h:n.w;n.along=flat?n.w:n.h;n.loops=[]}
  const lines=[];
  for(const e of edges){
    const l={...e,say:e.text?dgWrap(e.text,DG_SMALL,450,180,measure):null};
    if(e.from===e.to){by.get(e.from).loops.push(l);continue}lines.push(l);
  }
  for(const n of items){   // an arrow back to its own box runs beside it
    n.more=0;if(!n.loops.length)continue;const words=[...new Set(n.loops.map(l=>l.text).filter(Boolean))].join('\n');n.ring=words?dgWrap(words,DG_SMALL,450,160,measure):null;n.more=30+(n.ring?(flat?n.ring.h:n.ring.w)+6:0);
    if(n.ring)n.along=Math.max(n.along,flat?n.ring.w:n.ring.h);
  }
  // 1 and 2
  const links=[],ids=items.map(n=>n.id);let extra=0;
  for(const l of lines){
    const A=box.has(l.from)?members.get(l.from).map(n=>n.id):[l.from],B=box.has(l.to)?members.get(l.to).map(n=>n.id):[l.to];
    if(A.length===1&&B.length===1){links.push({a:A[0],b:B[0],len:l.len,pull:1,line:l});continue}
    const mid='\n'+(++extra);ids.push(mid);for(const a of A)links.push({a,b:mid,len:0,pull:.1});for(const b of B)links.push({a:mid,b,len:l.len,pull:.1});
  }
  for(const b of boxes){   // many boxes in a group with no arrows at all: a few to a row
    const alone=members.get(b.id).filter(n=>n.group===b.id&&!lines.some(l=>l.from===n.id||l.to===n.id)),k=alone.length<9?4:Math.ceil(Math.sqrt(alone.length*1.5));if(alone.length>5)for(let i=k;i<alone.length;i++)links.push({a:alone[i-k].id,b:alone[i].id,len:1,pull:.1});
  }
  dgAcyclic(ids,links);const rank=dgRanks(ids,links);
  for(const b of boxes){const mine=members.get(b.id),tied=mine.filter(n=>links.some(l=>l.a===n.id||l.b===n.id));if(tied.length&&tied.length<mine.length){const low=Math.min(...tied.map(n=>rank.get(n.id)));for(const n of mine)if(!tied.includes(n))rank.set(n.id,low)}}
  const levels=[...new Set(items.map(n=>rank.get(n.id)))].sort((a,b)=>a-b),level=new Map(levels.map((r,i)=>[r,i]));for(const n of items)n.r=level.get(rank.get(n.id));
  for(const b of boxes){const r=members.get(b.id).map(n=>n.r);b.r0=Math.min(...r);b.r1=Math.max(...r);b.deep=up(b.id).length}
  // which way every arrow runs through the layers, and where an arrow to a whole group touches it
  const doors=[],said=new Set();
  for(const l of lines){
    const span=id=>box.has(id)?[box.get(id).r0,box.get(id).r1]:[by.get(id).r,by.get(id).r],a=span(l.from),b=span(l.to);
    l.turned=a[0]>b[1]||!(a[1]<b[0])&&a[0]+a[1]>b[0]+b[1];l.top=l.turned?l.to:l.from;l.end=l.turned?l.from:l.to;
    if(box.has(l.top))l.topDoor=true;if(box.has(l.end))l.endDoor=true;
  }
  // 3: the layers: doors into groups, the boxes, doors out of them, and between two the words of arrows
  const layers=[],at=[],heads=[],feet=[];
  const need=(list,r,deep)=>{list[r]=list[r]||new Set();list[r].add(deep)};
  for(const l of lines){
    const T=box.get(l.top),E=box.get(l.end),beside=T&&E?false:T?by.get(l.end).r<=T.r1:E?by.get(l.top).r>=E.r0:false;l.beside=beside;
    if(T){if(beside)need(heads,T.r0,T.deep);else need(feet,T.r1,T.deep)}if(E)if(beside&&!T)need(feet,E.r1,E.deep);else need(heads,E.r0,E.deep);
    const from=T?(beside?T.r0-1:T.r1):by.get(l.top).r,to=E?(beside&&!T?E.r1+1:E.r0):by.get(l.end).r;
    if(l.say){let r=l.turned?to-1:from;for(let k=from;k<to;k++)if(said.has(k)){r=k;break}l.gap=Math.max(from,Math.min(to-1,r));said.add(l.gap)}
  }
  const headAt=new Map(),footAt=new Map(),wordsAt=new Map();
  const add=kind=>{layers.push({kind,items:[]});return layers.length-1};
  if(said.has(-1))wordsAt.set(-1,add('words'));
  for(let r=0;r<levels.length;r++){
    for(const d of [...(heads[r]||[])].sort((a,b)=>a-b))headAt.set(r+' '+d,add('door'));
    at[r]=add('boxes');
    for(const d of [...(feet[r]||[])].sort((a,b)=>b-a))footAt.set(r+' '+d,add('door'));
    if(said.has(r))wordsAt.set(r,add('words'));
  }
  for(const n of items){n.l=at[n.r];layers[n.l].items.push(n)}
  for(const b of boxes){b.lo=at[b.r0];b.hi=at[b.r1]}
  const door=(b,head,l)=>{const d={door:true,head,group:b.id,across:16,along:0,more:0,l:(head?headAt:footAt).get((head?b.r0:b.r1)+' '+b.deep)};d.of=l;layers[d.l].items.push(d);doors.push(d);for(let p=b;p;p=box.get(p.up)){p.lo=Math.min(p.lo,d.l);p.hi=Math.max(p.hi,d.l)}return d};
  for(const l of lines){
    const T=box.get(l.top),E=box.get(l.end);l.a=T?door(T,l.beside,l):by.get(l.top);l.b=E?door(E,!(l.beside&&!T),l):by.get(l.end);
    if(l.a.l>l.b.l){[l.a,l.b]=[l.b,l.a];[l.top,l.end]=[l.end,l.top];l.turned=!l.turned}
  }
  let count=0;
  for(const l of lines){
    const ga=l.a.door?[l.a.group,...up(l.a.group)]:up(l.a.id),gb=l.b.door?[l.b.group,...up(l.b.group)]:up(l.b.id),both=ga.find(x=>gb.includes(x))||null;l.way=[l.a];
    let sayAt=l.say?wordsAt.get(l.gap):-1;if(l.say&&(sayAt===undefined||sayAt<=l.a.l||sayAt>=l.b.l))sayAt=l.b.l-l.a.l>1?l.a.l+1:-1;
    for(let k=l.a.l+1;k<l.b.l;k++){
      let own=null;for(const x of ga){if(gb.includes(x))break;if(box.get(x).hi>=k){own=x;break}}
      if(!own)for(const x of gb){if(ga.includes(x))break;if(box.get(x).lo<=k){own=x;break}}
      const w=k===sayAt,d={part:true,group:own||both,l:k,across:w?(flat?l.say.h:l.say.w)+12:0,along:w?(flat?l.say.w:l.say.h)+6:0,more:0,words:w?l:null};
      layers[k].items.push(d);l.way.push(d);if(++count>12000)dgStop('The arrows of this diagram are too long and too many to draw here.');
    }
    l.way.push(l.b);l.lost=l.say&&sayAt<0;
  }
  if(items.length>1)for(const n of items){   // a box as wide as the arrows on one side of it need
    if(!/^(rect|round|stadium|sub|cyl|class|entity|note|group)$/.test(n.shape))continue;
    const room=(near,end)=>lines.reduce((s,l)=>s+(l[near]===n?((w=>w?measure(w,DG_SMALL,450)+16:ctx.ends?18:13)(end?(l.turned?l.far:l.near):(l.turned?l.near:l.far))):0),0),want=Math.min(Math.max(room('b',false),room('a',true))+10,flat?170:420);
    if(want>n.across){n.across=want;if(flat)n.h=want;else n.w=want}
  }
  dgOrder(layers,boxes,lines,clock);
  const {cross,fits}=dgAcross(layers,boxes,lines,flat,clock);
  // along the arrows
  const tops=[],bottoms=[],capped=b=>flat||!b.cap?0:b.cap.h+8,sky=[],floor=[];
  layers.forEach((L,i)=>{L.high=Math.max(0,...L.items.map(n=>n.along))});
  const nestTop=b=>DG_PAD+capped(b)+Math.max(0,...boxes.filter(c=>c.up===b.id&&c.lo===b.lo).map(nestTop)),nestEnd=b=>DG_PAD+Math.max(0,...boxes.filter(c=>c.up===b.id&&c.hi===b.hi).map(nestEnd));
  layers.forEach((L,i)=>{sky[i]=Math.max(0,...boxes.filter(b=>b.lo===i).map(nestTop));floor[i]=Math.max(0,...boxes.filter(b=>b.hi===i).map(nestEnd))});
  const both=new Set(lines.filter(l=>l.near&&l.far&&l.way.length===2).map(l=>l.b.l));   // "1" and "*" at the two ends of a short line
  const place=()=>{
    let y=0;layers.forEach((L,i)=>{
      if(i){
        const P=layers[i-1];let bend=0;for(const l of lines)for(let k=1;k<l.way.length;k++)if(l.way[k].l===i)bend=Math.max(bend,Math.abs(l.way[k].x-l.way[k-1].x));
        const plain=P.kind==='boxes'&&L.kind==='boxes',ends=ctx.ends;y+=floor[i-1]+(P.kind==='door'&&L.kind==='door'?20:plain?(flat?46:38)+(ends||0):(P.kind==='words'||L.kind==='words'?20:16)+(P.kind==='boxes'||L.kind==='boxes'?(ends||0):0))+Math.min(44,bend*.09)+(both.has(i)?(flat?40:20):0)+sky[i];
      }else y+=sky[0];
      tops[i]=y;y+=L.high;bottoms[i]=y;
    });
    return y+floor[layers.length-1];
  };
  let long=place();
  if(flat)for(const b of [...boxes].sort((a,c)=>c.deep-a.deep))if(b.cap){const have=bottoms[b.hi]-tops[b.lo]+2*DG_PAD-24,miss=b.cap.w-have;if(miss>0){layers[b.r0===b.r1?at[b.r0]:b.hi].high+=miss;long=place()}}
  for(const n of layers.flatMap(L=>L.items))n.y=(tops[n.l]+bottoms[n.l])/2;
  for(const b of boxes){b.y0=tops[b.lo]-nestTop(b);b.y1=bottoms[b.hi]+nestEnd(b)}
  // turned to the direction asked for
  const W=flat?long:cross,H=flat?cross:long,to=(x,y)=>dir==='LR'?[y,x]:dir==='RL'?[W-y,x]:dir==='BT'?[x,H-y]:[x,y];
  const side={top:{TB:'top',BT:'bottom',LR:'left',RL:'right'}[dir],end:{TB:'bottom',BT:'top',LR:'right',RL:'left'}[dir]},marks=[];
  for(const b of [...boxes].sort((a,c)=>a.deep-c.deep)){
    const [x1,y1]=to(b.x0,b.y0),[x2,y2]=to(b.x1,b.y1),m={t:'box',shape:'area',id:b.id,x:Math.min(x1,x2),y:Math.min(y1,y2),w:Math.abs(x2-x1),h:Math.abs(y2-y1),tone:b.tone,area:true};marks.push(m);b.m=m;
  }
  dgDoors(items,lines,side,ctx);
  for(const l of lines){const parts=l.way.filter(p=>p.part);if(parts.length)for(const t of [l.pb,l.pa])if(parts.every(p=>Math.abs(p.x-t)<24&&fits(p,t))){for(const p of parts)fits(p,t,true);break}}
  for(const l of lines){   // no small steps next to a box
    const n=l.way.length,a=n===2?l.pb:l.way[1].x,z=n===2?l.pa:l.way[n-2].x;
    if(!l.a.door&&Math.abs(l.pa-a)<7&&Math.abs(a-l.a.x)<=dgReach(l.a,side.end)+3)l.pa=a;else if(!l.b.door&&Math.abs(l.pb-z)<7&&Math.abs(z-l.b.x)<=dgReach(l.b,side.top)+3)l.pb=z;
    if(n>2&&!l.b.door&&Math.abs(l.pb-l.way[n-2].x)<7&&Math.abs(l.way[n-2].x-l.b.x)<=dgReach(l.b,side.top)+3)l.pb=l.way[n-2].x;
  }
  const drawn=dgPaths(lines,{tops,bottoms,sky,floor,box,to,side,by},ctx);
  for(const b of boxes)if(b.cap)dgCapPlace(b,drawn,marks,measure);
  marks.push(...drawn.map(d=>d.mark));
  for(const n of items){[n.cx,n.cy]=to(n.x,n.y);dgBoxMarks(marks,n,ctx)}
  for(const n of items)if(n.loops.length)dgLoop(marks,n,flat,measure);
  for(const d of drawn)marks.push(...d.after);
  for(const l of lines)for(const d of l.way)if(d.words){const [x,y]=to(d.x,d.y);marks.push({t:'box',shape:'words',x:x-l.say.w/2-5,y:y-l.say.h/2-1,w:l.say.w+10,h:l.say.h+2,words:true});dgSay(marks,l.say,x,y,{cls:'dg-said',measure})}
  return {w:W,h:H,marks};
}
/* 4: the order within the layers */
function dgOrder(layers,boxes,lines,clock){
  const box=new Map(boxes.map(b=>[b.id,b])),kids=new Map([[null,[]],...boxes.map(b=>[b.id,[]])]);for(const b of boxes)kids.get(b.up||null).push(b);
  for(const L of layers)for(const n of L.items){n.before=[];n.after=[]}
  for(const l of lines)for(let k=1;k<l.way.length;k++){l.way[k-1].after.push(l.way[k]);l.way[k].before.push(l.way[k-1])}
  const inGroup=(n,b)=>{for(let p=n.group;p;p=box.get(p).up)if(p===b.id)return true;return false};
  // sets the order of a layer from keys: groups stay whole, and two groups never change places between layers
  const arrange=(L,i,key)=>{
    const walk=up=>{
      const list=[];for(const n of L.items)if((n.group||null)===up)list.push({k:key(n),n});
      const areas=kids.get(up).filter(b=>b.lo<=i&&b.hi>=i).map(b=>{const got=walk(b.id),ks=got.flatMap(x=>x.n?[x.k]:[]);return {b,got,k:ks.length?ks.reduce((a,c)=>a+c,0)/ks.length:b.key}}).sort((a,c)=>a.b.key-c.b.key);
      const pools=[];for(const a of areas){pools.push({s:a.k,c:1,m:[a]});while(pools.length>1&&pools.at(-2).s/pools.at(-2).c>pools.at(-1).s/pools.at(-1).c){const p=pools.pop();pools.at(-1).s+=p.s;pools.at(-1).c+=p.c;pools.at(-1).m.push(...p.m)}}
      for(const p of pools)for(const a of p.m)a.k=p.s/p.c;
      const all=[...list,...areas].map((x,j)=>({x,j}));
      // equal keys: as they stand now, groups among themselves in their fixed order
      all.sort((a,c)=>a.x.k-c.x.k||(a.x.b&&c.x.b?a.x.b.key-c.x.b.key:0)||a.j-c.j);
      const line=[];for(const {x} of all)if(x.b)line.push({open:x.b,k:x.k},...x.got,{shut:x.b,k:x.k});else line.push(x);return line;
    };
    L.line=walk(null);L.items=L.line.filter(x=>x.n).map(x=>x.n);L.items.forEach((n,j)=>{n.p=j;n.c=j+.5-L.items.length/2});
  };
  const mean=(list,n)=>{if(!list.length)return n.c;const a=list.map(x=>x.c).sort((x,y)=>x-y),m=a.length>>1;return a.length%2?a[m]*.75+.25*a.reduce((s,x)=>s+x,0)/a.length:(a[m-1]+a[m])/2};
  const crossings=()=>{
    let sum=0;
    for(let i=1;i<layers.length;i++){
      const n=layers[i].items.length;if(!n)continue;const tree=new Array(n+1).fill(0);let seen=0;
      for(const a of layers[i-1].items){const ps=a.after.map(x=>x.p).sort((x,y)=>x-y);for(const p of ps){let k=p+1,low=0;while(k>0){low+=tree[k];k-=k&-k}sum+=seen-low}for(const p of ps){seen++;let k=p+1;while(k<=n){tree[k]++;k+=k&-k}}}
    }
    return sum;
  };
  const rekey=()=>{for(const b of boxes){let s=0,c=0;for(let i=b.lo;i<=b.hi;i++)for(const n of layers[i].items)if(inGroup(n,b)){s+=n.c;c++}if(c)b.key=s/c}};
  const swap=()=>{   // two neighbours of the same group change places when fewer arrows cross then
    const cross=(u,v)=>{let c=0;for(const side of ['before','after'])for(const a of u[side])for(const b of v[side])if(a.p>b.p)c++;return c};
    for(let turn=0;turn<4;turn++){
      let better=false;
      for(const L of layers){
        if(!clock())return;const at=new Map();L.line.forEach((x,k)=>{if(x.n)at.set(x.n,k)});
        for(let j=1;j<L.items.length;j++){
          const u=L.items[j-1],v=L.items[j],a=at.get(u);if(u.group!==v.group||at.get(v)!==a+1||cross(u,v)<=cross(v,u))continue;
          [L.line[a],L.line[a+1]]=[L.line[a+1],L.line[a]];at.set(v,a);at.set(u,a+1);L.items[j-1]=v;L.items[j]=u;[u.c,v.c]=[v.c,u.c];u.p=j;v.p=j-1;better=true;
        }
      }
      if(!better)break;
    }
  };
  let best=null,least=Infinity;
  const keep=()=>{const c=crossings();if(c<least){least=c;best=layers.map(L=>L.line);return true}return false};
  const start=order=>{layers.forEach(L=>L.items.forEach((n,j)=>{n.c=order(n,j)}));boxes.forEach((b,j)=>{b.key=0});rekey();const ks=boxes.map(b=>b.key);boxes.forEach((b,j)=>{b.key=ks[j]+j*1e-6});layers.forEach((L,i)=>arrange(L,i,n=>n.c));};
  const seen=new Map();let k=0;   // the second start: along the arrows from the first box
  const walk=n=>{const stack=[n];while(stack.length){const x=stack.pop();if(seen.has(x))continue;seen.set(x,k++);for(const y of [...x.after].reverse())if(!seen.has(y))stack.push(y)}};
  for(const L of layers)for(const n of L.items)if(!n.before.length)walk(n);
  const size=layers.reduce((a,L)=>a+L.items.length,0),other=q=>(n,j)=>(Math.imul((seen.get(n)??j)+7,q*2654435+40503)>>>8)%1009;   // a small tangled one is tried from a few more starts, always the same ones
  for(const order of [n=>seen.get(n)??1e6,(n,j)=>n.id!==undefined||n.door?j:1e4+j,...(size<250?[1,2,3,4,5,6,7,8].map(other):[])]){
    start(order);swap();keep();let same=0;
    for(let turn=0;turn<18&&same<5&&least>0&&clock();turn++){
      if(turn%2)for(let i=layers.length-2;i>=0;i--)arrange(layers[i],i,n=>mean(n.after,n));else for(let i=1;i<layers.length;i++)arrange(layers[i],i,n=>mean(n.before,n));
      rekey();swap();same=keep()?0:same+1;
    }
    if(!least)break;
  }
  layers.forEach((L,i)=>{L.line=best[i];L.items=L.line.filter(x=>x.n).map(x=>x.n)});
}
/* 5: places across the layers: least squares under "stay apart" (Hildreth's method), then a last pass that makes every distance true */
function dgAcross(layers,boxes,lines,flat,clock){
  const vars=[],rules=new Map(),v=o=>{o.v=vars.length;vars.push(o);return o.v};
  for(const b of boxes){b.L=vars.push({edge:b})-1;b.R=vars.push({edge:b,right:true})-1}
  for(const L of layers)for(const n of L.items)v(n);
  const rule=(a,b,gap)=>{const k=a*100003+b,was=rules.get(k);if(!was)rules.set(k,{a,b,gap,f:0});else if(gap>was.gap)was.gap=gap};
  const head=b=>flat&&b.cap?b.cap.h+8:0;
  for(const L of layers){
    let last=null;
    for(const x of L.line){
      const v=x.n?x.n.v:x.open?x.open.L:x.shut.R;
      if(last){
        const a=last,half=(a.n?a.n.across/2+a.n.more:0)+(x.n?x.n.across/2:0);let gap;
        if(a.n&&x.n)gap=a.n.part&&x.n.part&&!a.n.words&&!x.n.words?16:a.n.part||x.n.part||a.n.door||x.n.door?18:flat?22:30;
        else if(a.open)gap=DG_PAD+head(a.open);else if(x.shut)gap=DG_PAD;else gap=24;
        rule(a.n?a.n.v:a.open?a.open.L:a.shut.R,v,half+gap);
      }
      last=x;
    }
  }
  for(const b of boxes)if(b.cap&&!flat)rule(b.L,b.R,b.cap.w+2*DG_PAD-8);else rule(b.L,b.R,2*DG_PAD);
  const all=[...rules.values()],n=vars.length,x=new Array(n).fill(0),pull=Array.from({length:n},()=>[]);
  const into=new Array(n).fill(0),out=Array.from({length:n},()=>[]);for(const r of all){into[r.b]++;out[r.a].push(r)}
  const line=[];for(let i=0;i<n;i++)if(!into[i])line.push(i);for(let k=0;k<line.length;k++)for(const r of out[line[k]])if(!--into[r.b])line.push(r.b);
  if(line.length<n)dgStop('The groups of this diagram cross each other in a way that cannot be drawn here.');
  const settle=()=>{for(const i of line)for(const r of out[i])if(x[r.b]<x[i]+r.gap)x[r.b]=x[i]+r.gap};
  for(const l of lines)for(let k=1;k<l.way.length;k++){const a=l.way[k-1],b=l.way[k],w=a.part&&b.part?6:a.part||b.part?2.5:1;pull[a.v].push([b.v,w]);pull[b.v].push([a.v,w])}
  for(const b of boxes){pull[b.L].push([b.R,.02]);pull[b.R].push([b.L,.02])}
  settle();for(const L of layers){const c=L.items;if(!c.length||boxes.length)continue;const mid=(x[c[0].v]+x[c.at(-1).v])/2;for(const i of c)x[i.v]-=mid}
  const rounds=n>2500?12:n>900?24:50;
  for(let turn=0;turn<rounds&&(!turn||clock());turn++){
    const want=x.slice();for(let i=0;i<n;i++){let s=0,w=0;for(const [j,k] of pull[i]){s+=x[j]*k;w+=k}if(w)want[i]=vars[i].edge?x[i]*.98+.02*s/w:s/w*.9+x[i]*.1}
    for(let i=0;i<n;i++)x[i]=want[i];for(const r of all){x[r.a]-=r.f;x[r.b]+=r.f}
    for(let k=0,most=1;k<(n>900?20:40)&&most>.05&&(k<8||clock());k++){most=0;for(const r of all){const d=Math.max(-r.f,(r.gap-x[r.b]+x[r.a])/2);if(d){r.f+=d;x[r.a]-=d;x[r.b]+=d;most=Math.max(most,Math.abs(d))}}}
  }
  settle();
  const lo=Array.from({length:n},()=>[]),hi=Array.from({length:n},()=>[]);for(const r of all){lo[r.b].push(r);hi[r.a].push(r)}
  const low=i=>Math.max(-Infinity,...lo[i].map(r=>x[r.a]+r.gap)),high=i=>Math.min(Infinity,...hi[i].map(r=>x[r.b]-r.gap));
  const tight=()=>{for(const b of [...boxes].sort((a,c)=>c.deep-a.deep)){const h=high(b.L),l=low(b.R);if(isFinite(h))x[b.L]=Math.max(x[b.L],h);if(isFinite(l))x[b.R]=Math.min(x[b.R],l)}};
  tight();
  // long arrows run straight where there is room, and a box moves over or under the one it is joined to
  for(let turn=0;turn<3;turn++)for(const l of lines){
    const parts=l.way.filter(p=>p.part);if(!parts.length)continue;const a=Math.max(...parts.map(p=>low(p.v))),b=Math.min(...parts.map(p=>high(p.v)));
    if(a<=b){const ends=[x[l.a.v],x[l.b.v]],t=Math.min(b,Math.max(a,ends[1]>=a&&ends[1]<=b?ends[1]:ends[0]>=a&&ends[0]<=b?ends[0]:parts.reduce((s,p)=>s+x[p.v],0)/parts.length));for(const p of parts)x[p.v]=t}
  }
  for(let turn=0;turn<2;turn++)for(const L of layers)for(const i of L.items){if(i.part||pull[i.v].length!==1)continue;const j=pull[i.v][0][0],t=Math.min(high(i.v),Math.max(low(i.v),x[j]));if(Math.abs(t-x[i.v])<40)x[i.v]=t}
  tight();
  let a=Infinity,z=-Infinity;for(const L of layers)for(const i of L.items){a=Math.min(a,x[i.v]-i.across/2);z=Math.max(z,x[i.v]+i.across/2+i.more)}for(const b of boxes){a=Math.min(a,x[b.L]);z=Math.max(z,x[b.R])}
  for(const L of layers)for(const i of L.items)i.x=x[i.v]-a;for(const b of boxes){b.x0=x[b.L]-a;b.x1=x[b.R]-a}
  return {cross:z-a,fits:(i,t,set)=>{const v=t+a;if(set){x[i.v]=v;i.x=t;return true}return v>=low(i.v)-.01&&v<=high(i.v)+.01}};
}
/* 6: where on a box an arrow ends */
function dgDoors(items,lines,side,ctx){
  const use=new Map(items.map(n=>[n,{top:[],end:[]}]));
  for(const l of lines){l.pa=l.a.x;l.pb=l.b.x;if(!l.a.door)use.get(l.a).end.push({l,k:'pa',to:l.way[1].x});if(!l.b.door)use.get(l.b).top.push({l,k:'pb',to:l.way.at(-2).x})}
  for(const which of ['top','end'])for(const [n,u] of use){
    const list=u[which];if(!list.length)continue;const reach=dgReach(n,side[which]);
    if(which==='end')for(const p of list)if(p.l.way.length===2&&!p.l.b.door)p.to=p.l.pb;   // the other end is settled by now
    list.sort((a,b)=>a.to-b.to);
    const room=p=>{const l=p.l,near=p.k==='pa'?(l.turned?l.far:l.near):(l.turned?l.near:l.far);return near?ctx.measure(near,DG_SMALL,450)+16:ctx.ends?18:13};
    const step=Math.min(1,2*reach/Math.max(1,list.slice(1).reduce((s,p)=>s+room(p),0)));
    const x=list.map(p=>Math.min(reach,Math.max(-reach,(p.to-n.x)*(list.length>1||Math.abs(p.to-n.x)<=Math.min(reach,14)?1:Math.abs(p.to-n.x)<=reach?1:.35))));
    for(let turn=0;turn<30;turn++)for(let i=1;i<x.length;i++){const d=room(list[i-1])*step-(x[i]-x[i-1]);if(d>.1){x[i-1]-=d/2;x[i]+=d/2}if(x[i]>reach)x[i]=reach;if(x[i-1]<-reach)x[i-1]=-reach}
    for(let i=1;i<x.length;i++)x[i]=Math.max(x[i],Math.min(reach,x[i-1]+1));
    list.forEach((p,i)=>{p.l[p.k]=n.x+x[i]});
  }
}
function dgPaths(lines,o,ctx){
  const {tops,bottoms,sky,floor,box,to,side}=o,out=[];
  for(const l of lines){
    const pts=[],go=(k,...v)=>{const t=[];for(let i=0;i<v.length;i+=2)t.push(...to(v[i],v[i+1]));pts.push([k,...t])};
    const odd=(n,which)=>n.door&&n.head!==(which==='top'),cuts=[odd(l.a,'end')&&[l.a,false],odd(l.b,'top')&&[l.b,true]].filter(Boolean);   // it leaves a group at the side
    const edge=(n,which,x)=>n.door?(odd(n,which)?tops[n.l]:which==='end'?box.get(n.group).y1:box.get(n.group).y0):n.y+(which==='end'?1:-1)*dgOutline(n,side[which],x-n.x);
    let x=l.pa,y=edge(l.a,'end',x),first=[x,y];go('M',x,y);
    for(let k=1;k<l.way.length;k++){
      const d=l.way[k],i=d.l,last=k===l.way.length-1,nx=last?l.pb:d.x,y1=bottoms[i-1]+floor[i-1],y2=tops[i]-sky[i];
      const bent=Math.abs(nx-x)>.4;if(bent){if(y1>y+.5)go('L',x,y1);const a=Math.max(y,y1),h=y2-a;go('C',x,a+h*.55,nx,y2-h*.55,nx,y2)}
      x=nx;y=last?edge(l.b,'top',x):bottoms[i];if(!bent||!last||y>y2+.5)go('L',x,y);
    }
    let last=[x,y],run=pts,ends,cut=null;
    if(cuts.length){let c=dgPoints(pts);for(const [n,end] of cuts)c=dgOutside(c,box.get(n.group).m,end);c=c.filter((p,i)=>!i||Math.hypot(p[0]-c[i-1][0],p[1]-c[i-1][1])>.3);if(c.length<2)c.push([c[0][0]+1,c[0][1]]);run=c.map((p,i)=>[i?'L':'M',...p]);if(cuts[0][0]===l.a)first=null;if(cuts.at(-1)[1])last=null;cut=c}
    const u=to(0,1),z=to(0,0),dx=u[0]-z[0],dy=u[1]-z[1],q=cut?cut.length:0;   // at a box straight in or out, at the side of a group as the line comes
    ends=[first?(([x,y])=>({x,y,dx:-dx,dy:-dy}))(to(...first)):{x:cut[0][0],y:cut[0][1],dx:cut[0][0]-cut[1][0],dy:cut[0][1]-cut[1][1]},last?(([x,y])=>({x,y,dx,dy}))(to(...last)):{x:cut[q-1][0],y:cut[q-1][1],dx:cut[q-1][0]-cut[q-2][0],dy:cut[q-1][1]-cut[q-2][1]}];
    for(const e of ends){const n=Math.hypot(e.dx,e.dy)||1;e.dx/=n;e.dy/=n}
    // ends[0] is where the arrow begins as it was written
    if(l.turned)ends.reverse();
    ends[0].id=l.from;ends[1].id=l.to;ends[0].kind=l.tail||'none';ends[1].kind=l.head||'none';
    const mark={t:'line',pts:run,line:l.line,ends,note:!!l.note},after=[];
    for(const [e,s] of [[ends[0],l.near],[ends[1],l.far]])if(s){   // "1" and "*" of classes, beside their end of the line
      const w=ctx.measure(s,DG_SMALL,450),level=Math.abs(e.dx)>.5;after.push({t:'text',s,x:level?e.x-e.dx*(20+w/2):e.x+7,y:level?e.y-10:e.y-e.dy*22,size:DG_SMALL,weight:450,left:!level,cls:'dg-said',w});
    }
    if(l.lost&&l.say){const p=dgPoints(run),m=p[p.length>>1];after.push({t:'box',shape:'words',x:m[0]-l.say.w/2-5,y:m[1]-l.say.h/2-1,w:l.say.w+10,h:l.say.h+2,words:true});dgSay(after,l.say,m[0],m[1],{cls:'dg-said',measure:ctx.measure})}
    out.push({mark,after});
  }
  return out;
}
/** A path as points, for what has to look at it. */
function dgPoints(pts){
  const out=[];let x=0,y=0;
  for(const [k,...v] of pts){if(k==='C'){for(let i=1;i<=14;i++){const t=i/14,u=1-t;out.push([u*u*u*x+3*u*u*t*v[0]+3*u*t*t*v[2]+t*t*t*v[4],u*u*u*y+3*u*u*t*v[1]+3*u*t*t*v[3]+t*t*t*v[5]])}}else out.push([v.at(-2),v.at(-1)]);x=v.at(-2);y=v.at(-1)}
  return out;
}
function dgOutside(p,b,last){   // the part of a line outside a group's outline, cut at the outline
  const inside=q=>q[0]>b.x&&q[0]<b.x+b.w&&q[1]>b.y&&q[1]<b.y+b.h,list=last?[...p].reverse():p;let i=list.length-1;while(i>0&&!inside(list[i-1]))i--;
  if(!i){return p}let a=list[i-1],c=list[i];for(let k=0;k<24;k++){const m=[(a[0]+c[0])/2,(a[1]+c[1])/2];if(inside(m))a=m;else c=m}
  const cut=[c,...list.slice(i)];if(cut.length<2)cut.push([c[0]+1,c[1]]);return last?cut.reverse():cut;
}
/** A group's name at the top of it: at the left, or where no arrow runs through it. */
function dgCapPlace(b,drawn,marks,measure){
  const m=b.m,y=m.y+7,w=b.cap.w+12,h=b.cap.h+4,lines=drawn.map(d=>dgPoints(d.mark.pts)),free=x=>!lines.some(p=>p.some((q,i)=>{if(!i)return false;const a=p[i-1];return Math.max(a[0],q[0])>x&&Math.min(a[0],q[0])<x+w&&Math.max(a[1],q[1])>y&&Math.min(a[1],q[1])<y+h}));
  const from=m.x+8,to=m.x+m.w-w-8;let x=from;for(const t of [from,to,(from+to)/2,from+(to-from)/4,from+(to-from)*.75])if(t>=from-.5&&free(t)){x=t;break}
  const at=drawn.length?drawn[0].after:marks,over=free(x)?marks:at;   // over an arrow it cannot avoid it has a ground of its own
  if(over===at&&at!==marks)over.push({t:'box',shape:'words',x,y,w,h,words:true,cap:true});dgSay(over,b.cap,x+6,y+h/2,{left:true,cls:'dg-cap',of:b.id,measure});
}
function dgBoxMarks(marks,n,ctx){
  const x=n.cx-n.w/2,y=n.cy-n.h/2,{measure}=ctx;
  marks.push({t:'box',shape:n.shape==='group'?'area':n.shape,id:n.id,x,y,w:n.w,h:n.h,tone:n.tone||'',area:n.shape==='group'});
  if(n.shape==='group'){if(n.cap)dgSay(marks,n.cap,x+DG_PAD,y+DG_PAD-2+n.cap.h/2,{left:true,cls:'dg-cap',of:n.id,measure});dgShift(marks,n.own.marks,x+(n.w-n.own.w)/2,y+DG_PAD+n.strip);return}
  if(n.parts){
    let at=y+7;if(n.sign){dgSay(marks,n.sign,n.cx,at+n.sign.h/2,{cls:'dg-said',of:n.id,measure});at+=n.sign.h}dgSay(marks,n.name,n.cx,at+n.name.h/2,{of:n.id,measure});at=y+n.head;
    for(const g of n.parts){marks.push({t:'rule',x,y:at,w:n.w,of:n.id});at+=5;for(const r of g){r.forEach((s,k)=>{if(s)marks.push({t:'text',s,x:x+13+n.cols[k],y:at+n.row/2,size:DG_SMALL,weight:k===2?600:400,left:true,cls:n.shape==='entity'&&k!==1?'dg-said':'',of:n.id,w:measure(s,DG_SMALL,k===2?600:400)})});at+=n.row}at+=5}
    return;
  }
  if(n.say)dgSay(marks,n.say,n.cx+({flag:6,cyl:0}[n.shape]||0),n.cy+(n.shape==='cyl'?5:0),{of:n.id,measure});
}
function dgLoop(marks,n,flat,measure){
  const l=n.loops[0],side=flat?'bottom':'right',d=Math.min(9,dgReach(n,side)||4),a=dgOutline(n,side,-d),b=dgOutline(n,side,d),p=flat?[[n.cx-d,n.cy+a],[n.cx+d,n.cy+b]]:[[n.cx+a,n.cy-d],[n.cx+b,n.cy+d]],o=24,c=flat?[p[0][0]-6,p[0][1]+o*1.25,p[1][0]+6,p[1][1]+o*1.25]:[p[0][0]+o*1.25,p[0][1]-6,p[1][0]+o*1.25,p[1][1]+6];
  const way=flat?{dx:0,dy:-1}:{dx:-1,dy:0};
  marks.push({t:'line',pts:[['M',...p[0]],['C',...c,...p[1]]],line:l.line,ends:[{x:p[0][0],y:p[0][1],...way,id:n.id,kind:l.tail||'none'},{x:p[1][0],y:p[1][1],...way,id:n.id,kind:l.head||'none'}]});
  if(n.ring)dgSay(marks,n.ring,flat?n.cx:n.cx+n.w/2+28+n.ring.w/2,flat?n.cy+n.h/2+28+n.ring.h/2:n.cy,{cls:'dg-said',measure});
}
/* ---- sequence: lifelines side by side, steps from top to bottom ---- */
function dgSeqLay(d,ctx){
  const {measure}=ctx,wrap=(t,max=190,size=DG_FONT,weight=500)=>dgWrap(t,size,weight,max,measure),who=d.who.map(w=>({...w,say:wrap(w.text,150),busy:[],bars:[]})),at=new Map(who.map((w,i)=>[w.id,i])),n=who.length;
  for(const w of who){w.w=Math.max(70,w.say.w+26);w.h=w.say.h+18+(w.actor?26:0)}
  const head=Math.max(...who.map(w=>w.h)),space=[];   // the room between neighbours, from the words that have to fit in it
  for(let i=1;i<n;i++)space[i]=Math.max(110,(who[i-1].w+who[i].w)/2+24);
  const steps=d.steps.map(s=>({...s})),wants=[];let left=who[0].w/2,right=who[n-1].w/2;
  for(const s of steps){
    if(s.t==='say'){s.a=at.get(s.from);s.b=at.get(s.to);s.box=wrap(s.text,Math.abs(s.a-s.b)>1?320:220,DG_SMALL,450);const w=s.box.w+(s.n!==null?26:0)+34;if(s.a===s.b)wants.push([s.a,s.a+1,s.box.w+62]);else wants.push([Math.min(s.a,s.b),Math.max(s.a,s.b),w])}
    if(s.t==='note'){const k=s.at.map(x=>at.get(x));s.i=Math.min(...k);s.j=Math.max(...k);s.box=wrap(s.text,200,DG_SMALL,400);const w=s.box.w+24;if(s.side==='left')wants.push([s.i-1,s.i,w+24]);else if(s.side==='right')wants.push([s.j,s.j+1,w+24]);else if(s.i===s.j){wants.push([s.i-1,s.i,w/2+14],[s.i,s.i+1,w/2+14])}else wants.push([s.i,s.j,w-20])}
  }
  for(const [a,b,w] of wants.sort((x,y)=>x[1]-x[0]-(y[1]-y[0]))){
    if(a<0){left=Math.max(left,w);continue}if(b>=n){right=Math.max(right,w);continue}
    let have=0;for(let i=a+1;i<=b;i++)have+=space[i];if(have<w)for(let i=a+1;i<=b;i++)space[i]+=(w-have)/(b-a);
  }
  let deep=0,most=0;for(const s of steps){if(s.t==='open')most=Math.max(most,++deep);if(s.t==='shut')deep--}
  const edge=10+most*8,boxed=d.boxes.length>0;let x=left+edge;who.forEach((w,i)=>{if(i)x+=space[i];w.x=x});const wide=x+right+edge;
  const bx=d.boxes.map(b=>({...b,cap:b.title?wrap(b.title,220,DG_SMALL,650):null})),capH=boxed?Math.max(0,...bx.map(b=>b.cap?b.cap.h:0))+14:0;
  const top=capH,marks=[],under=[],lines=[],words=[],frames=[];let y=top+head+18,num=0;
  const barAt=(w,side)=>{const k=who[w].busy.length;return k?side*5+(k-1)*4:0};
  for(const s of steps){
    if(s.t==='busy'){who[at.get(s.who)].busy.push(s.y??y-6);continue}
    if(s.t==='rest'){const w=who[at.get(s.who)],from=w.busy.pop();if(from!==undefined)w.bars.push([from,Math.max(from+12,y-6),w.busy.length]);continue}
    if(s.t==='open'){const b=s.text?wrap(s.text,280,DG_SMALL,450):null,tag=DG_FRAMES[s.frame];frames.push({y,s,b,tag,i:n,j:-1,cuts:[],deep:frames.length});y+=s.frame==='rect'?10:Math.max(24,(b?b.h:0)+8)+6;continue}
    if(s.t==='next'){const f=frames.at(-1),b=s.text?wrap(s.text,280,DG_SMALL,450):null;f.cuts.push([y,b,s.word]);y+=Math.max(20,(b?b.h:0)+6)+8;continue}
    if(s.t==='shut'){
      const f=frames.pop();if(f.i>f.j){f.i=0;f.j=n-1}const back=8*Math.max(0,most-f.deep),x0=Math.min(f.x0??Infinity,who[f.i].x-Math.min(who[f.i].w/2,46)-back/2),tagW=f.tag?measure(f.tag,DG_SMALL,650)+16:0;
      let x1=Math.max(f.x1??-Infinity,who[f.j].x+Math.min(who[f.j].w/2,46)+back/2);for(const b of [f.b,...f.cuts.map(c=>c[1])])if(b)x1=Math.max(x1,x0+tagW+b.w+22);
      f.x0=x0;f.x1=x1;y+=4;under.push({t:'box',shape:f.s.frame==='rect'?'wash':'frame',x:x0,y:f.y,w:x1-x0,h:y-f.y,tone:f.s.tone||'',frame:true,deep:f.deep});
      if(f.tag){words.push({t:'box',shape:'tag',x:x0,y:f.y,w:tagW,h:20,words:true});words.push({t:'text',s:f.tag,x:x0+8,y:f.y+10,size:DG_SMALL,weight:650,left:true,cls:'dg-cap',w:tagW-16})}
      if(f.b)dgSay(words,f.b,x0+tagW+8,f.y+3+f.b.h/2+1,{left:true,cls:'dg-said dg-lead',measure});
      for(const [cy,b] of f.cuts){under.push({t:'cut',x:x0,y:cy,w:x1-x0});if(b)dgSay(words,b,x0+10,cy+4+b.h/2,{left:true,cls:'dg-said dg-lead',measure})}
      const p=frames.at(-1);if(p){p.i=Math.min(p.i,f.i);p.j=Math.max(p.j,f.j);p.x0=Math.min(p.x0??Infinity,x0-8);p.x1=Math.max(p.x1??-Infinity,x1+8)}y+=12;continue;
    }
    const grow=(i,j,a,b)=>{for(const f of frames){f.i=Math.min(f.i,i);f.j=Math.max(f.j,j);if(a!==undefined)f.x0=Math.min(f.x0??Infinity,a);if(b!==undefined)f.x1=Math.max(f.x1??-Infinity,b)}};
    if(s.t==='note'){
      const w=s.side==='over'&&s.i!==s.j?Math.max(who[s.j].x-who[s.i].x+50,s.box.w+22):s.box.w+22,h=s.box.h+12,cx=s.side==='left'?who[s.i].x-14-w/2:s.side==='right'?who[s.j].x+14+w/2:(who[s.i].x+who[s.j].x)/2;
      words.push({t:'box',shape:'note',id:'note '+words.length,x:cx-w/2,y,w,h,tone:'',small:true});dgSay(words,s.box,cx,y+h/2,{of:words.at(-1).id,measure});grow(s.i,s.j,cx-w/2-8,cx+w/2+8);y+=h+14;continue;
    }
    const a=who[s.a],b=who[s.b],number=s.n!==null;if(s.box.lines.some(Boolean))y+=s.box.h+2;else y+=6;
    if(s.a===s.b){
      const x0=a.x+barAt(s.a,1),x1=x0+34,yy=y-s.box.h/2;dgSay(words,s.box,x1+8,yy+2,{left:true,cls:'dg-said',measure});y=Math.max(y,yy+14)+2;
      lines.push({t:'line',pts:[['M',x0,yy-6],['C',x1+8,yy-8,x1+8,yy+12,x0,yy+10]],line:s.line,ends:[{x:x0,y:yy-6,dx:-1,dy:0,kind:'none',id:s.from},{x:x0,y:yy+10,dx:-1,dy:0,kind:s.head,id:s.to}],loose:true});
      if(number)words.push({t:'num',s:String(s.n),x:x0,y:yy-6});grow(s.a,s.a,undefined,x1+s.box.w+16);y+=14;
    }else{
      const side=s.b>s.a?1:-1,x0=a.x+barAt(s.a,side),next=steps[steps.indexOf(s)+1],opens=next&&next.t==='busy'&&next.who===s.to,x1=b.x+(opens?(b.busy.length?-side*5+b.busy.length*4:-side*5):barAt(s.b,-side)),mid=(x0+x1)/2+(number?6:0);
      dgSay(words,s.box,mid,y-s.box.h/2-3,{cls:'dg-said',measure});if(opens)next.y=y;
      lines.push({t:'line',pts:[['M',x0,y],['L',x1,y]],line:s.line,ends:[{x:x0,y,dx:-side,dy:0,kind:s.tail||'none',id:s.from},{x:x1,y,dx:side,dy:0,kind:s.head,id:s.to}],loose:true});
      if(number)words.push({t:'num',s:String(s.n),x:x0,y});const pad=s.box.w>Math.abs(x1-x0)?(s.box.w-Math.abs(x1-x0))/2+8:undefined;grow(Math.min(s.a,s.b),Math.max(s.a,s.b),pad&&Math.min(x0,x1)-pad,pad&&Math.max(x0,x1)+pad);y+=16;
    }
  }
  for(const w of who)while(w.busy.length){const from=w.busy.pop();w.bars.push([from,y,w.busy.length])}
  y+=6;const twice=y-top>560,foot=twice?y:y,end=twice?y+head+6:y;
  for(const b of bx){const mine=who.filter(w=>w.box&&d.boxes[bx.indexOf(b)]===w.box),x0=Math.min(...mine.map(w=>w.x-w.w/2))-8,x1=Math.max(...mine.map(w=>w.x+w.w/2),x0+(b.cap?b.cap.w+16:0))+8;marks.push({t:'box',shape:'wash',x:x0,y:0,w:x1-x0,h:end+(twice?4:0),tone:b.tone||'',frame:true});if(b.cap)words.push(...(()=>{const o=[];dgSay(o,b.cap,(x0+x1)/2,b.cap.h/2+5,{cls:'dg-cap',measure});return o})())}
  marks.push(...under.reverse());
  for(const w of who){marks.push({t:'life',x:w.x,y:top+head,h:foot-top-head});for(const [a,b,k] of w.bars.sort((p,q)=>p[2]-q[2]))marks.push({t:'box',shape:'bar',x:w.x-5+k*4,y:a,w:10,h:b-a,bar:true})}
  const heads=yy=>{for(const w of who){
    const h=w.actor?w.h-26:w.h,by=yy+head-h;if(w.actor)marks.push({t:'person',x:w.x,y:yy+head-w.h});
    marks.push({t:'box',shape:w.actor?'plain':'rect',id:w.id+(yy>top?' again':''),x:w.x-w.w/2,y:by,w:w.w,h,tone:'',who:true});dgSay(marks,w.say,w.x,by+h/2,{of:w.id+(yy>top?' again':''),measure});
  }};
  heads(top);if(twice)heads(foot+6);
  marks.push(...lines,...words);let lo=0,hi=wide;for(const m of marks){if(m.t==='box'){lo=Math.min(lo,m.x);hi=Math.max(hi,m.x+m.w)}if(m.t==='text'){lo=Math.min(lo,m.left?m.x:m.x-m.w/2);hi=Math.max(hi,m.left?m.x+m.w:m.x+m.w/2)}}
  const out=[];dgShift(out,marks,-lo,0);return {w:hi-lo,h:end+(twice?0:2),marks:out};
}
/* ---- pie ---- */
function dgPieLay(d,ctx){
  const {measure}=ctx,r=96,marks=[],sum=d.parts.reduce((a,p)=>a+p.v,0),num=v=>String(Math.round(v*100)/100);let a=-Math.PI/2;
  const rows=d.parts.map((p,i)=>({p,i,say:dgWrap(p.text,DG_FONT,500,220,measure),share:p.v/sum})),val=x=>{const s=x.share*100;return (s>0&&s<1?s.toFixed(1):Math.round(s))+'%'+(d.show?` (${num(x.p.v)})`:'')},wide=Math.max(...rows.map(x=>measure(val(x),DG_SMALL,450)));
  const high=rows.reduce((s,x)=>s+Math.max(24,x.say.h+6),0),h=Math.max(2*r+8,high),cx=r+4,cy=h/2;
  for(const x of rows){const b=a+x.share*2*Math.PI;if(x.share>0)marks.push({t:'slice',cx,cy,r,a,b,k:x.i%8});a=b}
  let y=(h-high)/2;const lx=2*r+36,tw=Math.max(...rows.map(x=>x.say.w));
  for(const x of rows){const rh=Math.max(24,x.say.h+6);marks.push({t:'swatch',x:lx,y:y+rh/2-6,k:x.i%8});dgSay(marks,x.say,lx+20,y+rh/2,{left:true,measure});marks.push({t:'text',s:val(x),x:lx+20+tw+16,y:y+rh/2,size:DG_SMALL,weight:450,left:true,cls:'dg-said',w:measure(val(x),DG_SMALL,450)});y+=rh}
  return {w:lx+20+tw+16+wide,h,marks};
}
/* ---- gantt ---- */
const DG_MONTHS=['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'];
function dgTicks(a,b,room){   // round places on a line of time: [[when, words], ...]
  const H=3600000,p=n=>String(n).padStart(2,'0'),span=b-a,steps=[[60000,'m'],[300000,'m'],[900000,'m'],[1800000,'m'],[H,'m'],[3*H,'m'],[6*H,'m'],[12*H,'m'],[DG_DAY,'d'],[2*DG_DAY,'d'],[7*DG_DAY,'d'],[14*DG_DAY,'d'],[30*DG_DAY,'M',1],[91*DG_DAY,'M',3],[182*DG_DAY,'M',6],[365*DG_DAY,'y',1],[1826*DG_DAY,'y',5],[3652*DG_DAY,'y',10],[18262*DG_DAY,'y',50]];
  const [step,kind,k]=steps.find(s=>span/s[0]<=room)||steps.at(-1),out=[];
  if(kind==='m'||kind==='d'){const from=step===7*DG_DAY||step===14*DG_DAY?Math.ceil((a-4*DG_DAY)/step)*step+4*DG_DAY:Math.ceil(a/step)*step;for(let t=from;t<=b&&out.length<60;t+=step){const x=new Date(t),day=x.getUTCDate()+' '+DG_MONTHS[x.getUTCMonth()];out.push([t,kind==='d'?day:span>DG_DAY&&!(t%DG_DAY)?day:p(x.getUTCHours())+':'+p(x.getUTCMinutes())])}}
  else{const x=new Date(a);let y=x.getUTCFullYear(),m=kind==='y'?0:Math.floor(x.getUTCMonth()/k)*k;if(kind==='y')y=Math.floor(y/k)*k;for(let i=0;i<80;i++){const t=Date.UTC(y,m,1);if(t>b)break;if(t>=a)out.push([t,kind==='y'?String(y):DG_MONTHS[m]+(m===0||!out.length?' '+y:'')]);if(kind==='y')y+=k;else{m+=k;if(m>11){m-=12;y++}}}}
  return out;
}
function dgGanttLay(d,ctx){
  const {measure}=ctx,marks=[],names=new Map(d.tasks.map(t=>[t,dgWrap(t.text,DG_SMALL,500,190,measure)])),caps=new Map(d.sections.map(s=>[s,dgWrap(s,DG_SMALL,650,190,measure)])),lx=Math.max(60,...[...names.values(),...caps.values()].map(b=>b.w))+26,plot=560,at=t=>lx+(t-d.from)/(d.to-d.from)*plot;
  let y=30;const back=[];let section=null,k=0,start=y;const strip=()=>{if(y>start)back.push({t:'box',shape:'band',x:0,y:start,w:lx+plot+14,h:y-start,frame:true,odd:k%2===1})};
  for(const t of d.tasks){
    if(t.section!==section){strip();start=y;k++;section=t.section;if(section){const c=caps.get(section);dgSay(marks,c,8,y+4+c.h/2,{left:true,cls:'dg-cap',measure});y+=c.h+6}}
    const b=names.get(t),h=Math.max(26,b.h+8),cy=y+h/2;dgSay(marks,b,14,cy,{left:true,measure});
    if(t.stone)marks.push({t:'stone',x:at(t.from),y:cy,crit:t.crit,done:t.done});
    else{const x=at(t.from);marks.push({t:'box',shape:'task',x,y:cy-8,w:Math.max(3,at(t.to)-x),h:16,state:t.crit?'crit':t.done?'done':t.active?'active':'',done:t.done,frame:true})}
    y+=h;
  }
  strip();const wide=measure('30 Sep 2026',DG_SMALL,400)+14,ticks=dgTicks(d.from,d.to,Math.floor(plot/Math.max(48,wide*.75))),grid=[];let last=-Infinity;
  for(const [t,s] of ticks){const x=at(t),w=measure(s,DG_SMALL,400);grid.push({t:'grid',x,y:24,h:y-24});if(x-w/2>last+6){grid.push({t:'text',s,x,y:12,size:DG_SMALL,weight:400,left:false,cls:'dg-said',w});last=x+w/2}}
  return {w:lx+plot+24,h:y,marks:[...back,...grid,...marks]};
}
/* ---- mind map: to the right, or to both sides when it is large ---- */
function dgMindLay(d,ctx){
  const {measure}=ctx,marks=[],leaves=n=>n.kids.length?n.kids.reduce((a,k)=>a+leaves(k),0):1;let id=0;
  const size=(n,deep)=>{n.id='m'+(id++);n.deep=deep;dgSize(Object.assign(n,{shape:deep===0?(n.shape==='rect'?'rect':'stadium'):n.shape}),{measure});n.kids.forEach(k=>size(k,deep+1));n.high=Math.max(n.h,n.kids.reduce((a,k)=>a+k.high+12,-12))};size(d.root,0);
  const kids=d.root.kids,all=leaves(d.root),right=[],left=[];
  if(all>8&&kids.length>3){const sum=kids.reduce((a,k)=>a+k.high,0);let a=0;for(const k of kids){if(a<sum/2){right.push(k);a+=k.high}else left.push(k)}}else right.push(...kids);
  const place=(list,side,parent,tone)=>{
    let y=parent.cy-list.reduce((a,k)=>a+k.high+12,-12)/2;
    list.forEach((k,i)=>{k.cx=parent.cx+side*(parent.w/2+44+k.w/2);k.cy=y+k.high/2;y+=k.high+12;k.tone=tone??['blue','green','orange','purple','teal','pink','yellow','red'][k.at%8];
      const x0=parent.cx+side*parent.w/2,x1=k.cx-side*k.w/2,m=(x0+x1)/2;marks.push({t:'line',pts:[['M',x0,parent.cy],['C',m,parent.cy,m,k.cy,x1,k.cy]],line:'solid',tone:k.tone,ends:[{x:x0,y:parent.cy,dx:-side,dy:0,kind:'none',id:parent.id},{x:x1,y:k.cy,dx:side,dy:0,kind:'none',id:k.id}]});place(k.kids,side,k,k.tone)});
  };
  kids.forEach((k,i)=>{k.at=i});d.root.cx=0;d.root.cy=0;place(right,1,d.root);place(left,-1,d.root);
  const each=n=>{dgBoxMarks(marks,n,ctx);n.kids.forEach(each)};each(d.root);
  let a=0,b=0,c=0,e=0;for(const m of marks)if(m.t==='box'){a=Math.min(a,m.x);b=Math.min(b,m.y);c=Math.max(c,m.x+m.w);e=Math.max(e,m.y+m.h)}
  const out=[];dgShift(out,marks,-a,-b);return {w:c-a,h:e-b,marks:out};
}
/* ---- timeline: from top to bottom, so it fits any width ---- */
function dgTimeLay(d,ctx){
  const {measure}=ctx,marks=[],when=d.times.map(t=>dgWrap(t.at,DG_FONT,650,150,measure)),lx=Math.max(...when.map(b=>b.w))+24,tones=['blue','green','orange','purple','teal','pink','yellow','red'];let y=0,k=-1,section=null,first=null,last=0,wide=0;
  d.times.forEach((t,i)=>{
    if(t.section!==section||i===0){section=t.section;k++;if(section){const c=dgWrap(section,DG_SMALL,650,320,measure);dgSay(marks,c,lx+24,y+c.h/2+2,{left:true,cls:'dg-cap',measure});wide=Math.max(wide,lx+24+c.w);y+=c.h+10}}
    const tone=tones[(t.section?k:i)%8],top=y,b=when[i];let yy=y;
    t.what.forEach((s,j)=>{const w=dgWrap(s,DG_SMALL,450,320,measure),h=w.h+14,id=`e${i} ${j}`;marks.push({t:'box',shape:'round',id,x:lx+24,y:yy,w:w.w+28,h,tone});dgSay(marks,w,lx+38+w.w/2,yy+h/2,{of:id,measure});wide=Math.max(wide,lx+52+w.w);yy+=h+6});
    const h=Math.max(yy-6-top,b.h+8),cy=top+Math.min(h,30)/2;dgSay(marks,b,lx-8-b.w,Math.max(cy,top+b.h/2),{left:true,measure});marks.push({t:'dot',x:lx+6,y:cy,tone});first??=cy;last=cy;y=top+h+18;
  });
  marks.unshift({t:'life',x:lx+6,y:first,h:last-first,plain:true});return {w:Math.max(wide,lx+14),h:y-18,marks};
}
/* ---- all of them ---- */
/** measure(words, size, weight) gives a width; clock() is false once there is no more time for tidying. */
function dgLay(d,measure,clock=()=>true){
  const kept=new Map(),ctx={measure:(s,size,weight)=>{const k=size+' '+weight+' '+s;let w=kept.get(k);if(w===undefined){w=measure(s,size,weight)+1;kept.set(k,w)}return w},clock,ends:d.what==='Class diagram'?14:d.what==='Entity diagram'?14:0};
  const got={graph:dgGraphLay,seq:dgSeqLay,pie:dgPieLay,gantt:dgGanttLay,mind:dgMindLay,time:dgTimeLay}[d.kind](d,ctx),edge=8,marks=[];
  let w=got.w,h=got.h,top=0;
  if(d.title){const t=dgWrap(d.title,16,650,Math.max(260,w),ctx.measure);top=t.h+14;const wide=Math.max(w,t.w);dgSay(marks,t,edge+wide/2,edge+t.h/2,{cls:'dg-title',measure:ctx.measure});dgShift(marks,got.marks,edge+(wide-w)/2,edge+top);w=wide}
  else dgShift(marks,got.marks,edge,edge);
  return {w:Math.ceil(w+2*edge),h:Math.ceil(h+top+2*edge),marks};
}
if(typeof module!=='undefined'&&module.exports)module.exports={dgLay,dgPoints,dgOutline,dgWrap,dgTicks};
