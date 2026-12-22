// The sums behind an arranged page (hub 1.236.0): node portal_tests/widget_grid_test.js static/js/widget-grid.js (run by test_hub.py when node
// is installed). Random pages on every kind of screen: widgets never overlap, never leave a hole above them, stay on the page, and reading
// order never changes where they sit; a widget lands where it is dropped, and the keys move it one step at a time and back.
const fs=require('fs'),vm=require('vm');
const c=vm.createContext({});vm.runInContext('var window=globalThis;'+fs.readFileSync(process.argv[2],'utf8'),c);
const G=c.AIHubGrid;let failed=0;
const say=(ok,what,more)=>{if(!ok){failed++;if(failed<20)console.log('FAIL '+what+(more===undefined?'':': '+JSON.stringify(more)))}};
let seed=11;const rnd=n=>{seed=(seed*1103515245+12345)&0x7fffffff;return seed%n};
const page=n=>Array.from({length:n},(_,i)=>{const w=3+rnd(10);return {id:'w'+i,place:rnd(9)?{x:rnd(13-w),w,h:0}:null,px:rnd(12)?40+rnd(500):0}});
const over=(a,b)=>a.x<b.x+b.w&&b.x<a.x+a.w;
function check(items,mode,what){
  const {at,height}=G.pack(items,mode),shown=items.filter(i=>i.px);
  for(const i of shown){
    const a=at[i.id];say(a.x>=0&&a.x+a.w<=12&&a.top+i.px<=height,what+': stays on the page',a);
    say(a.top===0||shown.some(j=>j!==i&&over(at[j.id],a)&&at[j.id].top+j.px===a.top),what+': nothing hangs in the air',a);
    for(const j of shown)if(j!==i)say(!over(a,at[j.id])||a.top+i.px<=at[j.id].top||at[j.id].top+j.px<=a.top,what+': no overlap',[a,at[j.id]]);
  }
}
for(let t=0;t<400;t++){
  const items=page(1+rnd(9));
  for(const mode of ['wide','mid','one']){
    check(items,mode,mode);
    const fixed=items.map(i=>({...i,place:i.place||{x:0,w:4,h:0}})),order=G.sorted(fixed,mode);
    if(mode!=='mid'){const see=l=>{const o={},a=G.pack(l,mode).at;for(const i of l)if(i.px)o[i.id]=a[i.id];return o};say(G.sameAt(see(fixed),see(order)),mode+': the reading order keeps every place')}
    const id=items[rnd(items.length)].id,me=fixed.find(i=>i.id===id),top=rnd(900),to=G.placeAt(me.place,rnd(12),mode),got=G.drop(fixed,id,to,top,mode);
    check(got,mode,mode+' after a drop');say(got.length===fixed.length&&new Set(got.map(i=>i.id)).size===got.length,'nothing is lost or doubled');
    say(to.w===me.place.w&&to.x+to.w<=12,'a move keeps the width');
    const down=G.step(fixed,id,1,mode);
    if(down&&me.px&&mode!=='mid'){say(G.pack(down,mode).at[id].top>G.pack(fixed,mode).at[id].top,'down goes down');const up=G.step(down,id,-1,mode);say(!!up&&G.pack(up,mode).at[id].top<G.pack(down,mode).at[id].top,'and up again')}
  }
}
const A=(id,x,w,px)=>({id,place:{x,w,h:0},px}),ids=l=>l.map(i=>i.id).join();
// A page as someone would make it: a wide one, two halves, a tall one beside two small ones.
const p=[A('wide',0,12,100),A('left',0,6,200),A('right',6,6,300),A('tall',0,8,400),A('s1',8,4,150),A('s2',8,4,150)];
const at=G.pack(p,'wide').at;
say(at.left.top===100&&at.right.top===100&&at.tall.top===400&&at.s1.top===400&&at.s2.top===550,'side by side, and two beside a tall one',at);
const d=G.pack(G.drop(p,'right',{x:0,w:6,h:0},90,'wide'),'wide').at;say(d.right.top===100&&d.right.x===0&&d.left.top===400&&d.s1.top===100,'dropped above the left one, which makes room, and the small ones move up into the gap',d);
say(G.pack(G.drop(p,'s2',{x:8,w:4,h:0},0,'wide'),'wide').at.s2.top===0,'to the very top');
say(G.pack(G.drop(p,'wide',{x:0,w:12,h:0},5000,'wide'),'wide').at.wide.top===700,'and to the end');
say(ids(G.step(p,'left',-1,'wide'))==='left,wide,right,tall,s1,s2'||G.pack(G.step(p,'left',-1,'wide'),'wide').at.left.top===0,'one step up');
say(G.step(p,'wide',-1,'wide')===null,'the first one goes no higher');
say(JSON.stringify(G.widen({x:8,w:4,h:0},7,'wide'))==='{"x":5,"w":7,"h":0}','wider at the right edge moves left',G.widen({x:8,w:4,h:0},7,'wide'));
say(G.widen({x:0,w:4,h:0},1,'wide').w===3&&G.widen({x:0,w:4,h:0},8,'mid').w===12&&G.tall(1)===2&&G.tall(99)===30&&G.tall(0)===0,'the limits');
const m=G.pack(p,'mid').at;say(m.left.x===0&&m.right.x===6&&m.tall.w===12&&m.s1.w===6&&m.s1.x===6,'halves on a tablet',m);
say(G.pack(p,'one').height===1300&&G.modeOf(390)==='one'&&G.modeOf(700)==='mid'&&G.modeOf(1100)==='wide','one column on a phone');
if(failed){console.log(failed+' failed');process.exit(1)}
console.log('widget grid ok');
