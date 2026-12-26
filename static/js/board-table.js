/* The board as a table (hub 1.244.0; docs/agent-board.md, "The board as a table"): a third way to see the board, beside Board and List. Loaded
   after board-filter.js. It wraps boardDraw (board.js) and bvSetMode (board-views.js), and leaves the filter, Select with its bulk actions, the
   task's pop-up and the links to those scripts: a row is a node with data-id and the same tick box a card has.
   - Every open task is a row, and each item too; grouped by item, the item is the heading of its tasks. Finished work stays under Completed.
   - Columns: which ones show, in which order and how wide; press a heading to sort by it, again for the other way round, a third time for the
     board's own order. Drag a heading's right edge to resize it, or use the arrow keys on it; Enter gives the usual width back.
   - The layout is kept like the named views: with your account when its choices are synced, else in this browser under your account. A view
     saved while the table shows keeps the layout with it (board-filter.js).
   - Runs, cost and tokens are asked of the hub (board_figures) only while one of those columns shows; a cost nobody reported says so.
   - A row is built again only when its words changed, so a long board stays quick. On a phone a row is two lines: the title, and the next columns.
   Every top-level name here starts with bt. Nothing here uses innerHTML. */
const BT_KEY='aihub.board.table',BT_MIN=60,BT_MAX=900,BT_STEP=16,BT_SHOWN=400,BT_FIGURES=60000;
const btPlain=n=>typeof n==='number'?n.toLocaleString():'';
// each: name, w (its usual width), text(t): what a cell says, sort(t): what it is sorted by ('' or null goes last), num: figures on the right
const BT_COLS={
  title:{name:'Title',w:320,min:160,text:t=>t.title,sort:t=>t.title.toLowerCase()},
  state:{name:'State',w:230,text:t=>bvStatus(t).text,sort:t=>btStateAt(t)},
  project:{name:'Project',w:150,text:t=>bvProject(t),sort:t=>bvProject(t).toLowerCase()},
  item:{name:'Item',w:180,text:t=>btItem(t),sort:t=>btItem(t).toLowerCase()},
  priority:{name:'Priority',w:90,text:t=>btPriority(t),sort:t=>t.priority||2},
  agent:{name:'Agent',w:140,text:t=>[...bfWho(t).agents].join(', '),sort:t=>[...bfWho(t).agents].join(', ').toLowerCase()},
  computer:{name:'Computer',w:140,text:t=>[...bfWho(t).computers].join(', '),sort:t=>[...bfWho(t).computers].join(', ').toLowerCase()},
  waits:{name:'Waits for',w:180,text:t=>btWaits(t).join(', '),sort:t=>btWaits(t).length||null},
  changed:{name:'Changed',w:110,text:t=>String(t.updated||''),sort:t=>t.updated?-t.updated:null},   // pressed once: the newest first
  runs:{name:'Runs',w:70,num:true,figure:true,text:t=>btPlain(btFigure(t).runs),sort:t=>btFigure(t).runs??null},
  cost:{name:'Cost',w:90,num:true,figure:true,text:t=>btCost(t),sort:t=>btFigure(t).cost??null},
  tokens:{name:'Tokens',w:100,num:true,figure:true,text:t=>btPlain(btFigure(t).tokens),sort:t=>btFigure(t).tokens??null}
};
const BT_USUAL=['title','state','project','agent','priority','changed'],BT_GROUPS={item:'Item',project:'Project',agent:'Agent',state:'State'};
const BT_STATE_ORDER=['needs_you','review','underway','todo'];   // what needs you first
let btLay=btClean({}),btAsked=false,btTouched=0,btKeepTimer=0,btFigures=null,btFiguresAt=0,btFiguresBusy=false,btAll=false,btBefore=null;
const btRows=new Map(),btShut=new Set();   // task id -> {sig, tr}; the groups you folded, for this visit
/* ---- the layout ---- */
function btClean(l){   // only what is known: an account or a view may hold anything
  l=l&&typeof l==='object'?l:{};
  let c=(Array.isArray(l.c)?l.c:[]).filter((k,i,a)=>Object.hasOwn(BT_COLS,k)&&a.indexOf(k)===i);
  if(!c.length)c=[...BT_USUAL];if(!c.includes('title'))c.unshift('title');
  const w={};for(const [k,n] of Object.entries(l.w&&typeof l.w==='object'?l.w:{}))if(Object.hasOwn(BT_COLS,k)&&Number.isFinite(+n))w[k]=btWide(k,+n);
  const s=Array.isArray(l.s)&&Object.hasOwn(BT_COLS,l.s[0])?[l.s[0],l.s[1]===-1?-1:1]:null;
  return {c,w,s,g:Object.hasOwn(BT_GROUPS,l.g)?l.g:''};
}
function btWide(k,n){return Math.round(Math.max(BT_COLS[k].min||BT_MIN,Math.min(BT_MAX,n)))}
/* The layout as a short text, for a named view: c=title,state&w=title.300&s=-changed&g=item */
function btText(l=btLay){
  const p=new URLSearchParams();p.set('c',l.c.join());
  const w=Object.entries(l.w).filter(([k])=>l.c.includes(k)).map(([k,n])=>k+'.'+n);if(w.length)p.set('w',w.join());
  if(l.s)p.set('s',(l.s[1]<0?'-':'')+l.s[0]);if(l.g)p.set('g',l.g);
  return p.toString();
}
function btRead(text){
  const p=new URLSearchParams(String(text||'').slice(0,600)),s=p.get('s')||'';
  return btClean({c:(p.get('c')||'').split(','),w:Object.fromEntries((p.get('w')||'').split(',').map(x=>x.split('.')).filter(x=>x.length===2)),s:s?[s.replace(/^-/,''),s[0]==='-'?-1:1]:null,g:p.get('g')||''});
}
function btOn(){return $('board-panel')?.dataset.view==='table'}
function btSet(change){btLay=btClean({...btLay,...change});btKeep();btDraw();if(typeof bfViewsDraw==='function')bfViewsDraw()}
function btKeep(){   // here at once, with the account a moment later: a drag or a held key is one save
  btTouched++;prefSet(BT_KEY,btText());clearTimeout(btKeepTimer);
  btKeepTimer=setTimeout(()=>{bfAccount({[BT_KEY]:btText()}).catch(()=>{})},900);
}
async function btLoad(){   // once: this browser's, then the account's unless you changed something meanwhile
  if(btAsked)return;btAsked=true;
  const own=prefGet(BT_KEY,'');if(typeof own==='string'&&own)btLay=btRead(own);
  const at=btTouched,kept=await bfAccount();
  if(at===btTouched&&kept&&typeof kept[BT_KEY]==='string'&&kept[BT_KEY]!==btText()){btLay=btRead(kept[BT_KEY]);prefSet(BT_KEY,btText());btDraw()}
}
/* ---- what the cells say ---- */
function btItem(t){return t.kind==='product'?'':t.product?boardTasks.get(t.product)?.title||'An item':''}
function btPriority(t){return BOARD_PRIORITY.find(p=>p[0]===String(t.priority))?.[1]||''}
function btWaits(t){return (t.depends||[]).map(id=>boardTasks.get(id)).filter((d,i)=>!d||!['done','cancelled'].includes(d.status)).map(d=>d?d.title:'A task outside this view')}
function btFigure(t){return btFigures?.[t.id]||{}}
function btCost(t){const f=btFigure(t);return f.cost===null||f.cost===undefined?'':fmtMoney(f.cost,{under:true})+(f.known<f.runs||f.unpriced?'+':'')}
function btCostWhy(t){
  const f=btFigure(t);if(!f.runs)return 'It has not been sent out yet';
  if(!f.known)return 'No run of it reported a cost';
  return 'At list prices, '+(f.known<f.runs?`from the ${f.known} of its ${f.runs} runs that reported one`:'from '+(f.runs===1?'its one run':'all its runs'))+(f.unpriced?`. ${btPlain(f.unpriced)} tokens have no price and are not in it`:'');
}
function btStateAt(t){return BT_STATE_ORDER.indexOf(t.status)*10+(t.kind==='product'?0:1)}
/* ---- the rows, sorted and grouped ---- */
function btTasks(){   // what the filter lets through, in the board's own order: what needs you first, and To do as it goes out
  const b=boardLast||{},on=typeof bfOn==='function'&&bfOn(),pick=l=>(l||[]).filter(t=>BT_STATE_ORDER.includes(t.status)&&(!on||bfFits(t)));
  const items=pick(b.items),out=[];
  for(const k of BT_STATE_ORDER)out.push(...items.filter(t=>t.status===k),...(k==='todo'?boardInLine(pick(b.columns?.[k])):pick(b.columns?.[k])));
  return out;
}
function btSorted(rows){
  if(!btLay.s)return rows;
  const [k,way]=btLay.s,of=BT_COLS[k].sort,none=v=>v===''||v===null||v===undefined;
  return rows.map((t,i)=>[of(t),i,t]).sort((a,b)=>none(a[0])-none(b[0])||(none(a[0])?0:way*(typeof a[0]==='string'?a[0].localeCompare(b[0],undefined,{numeric:true}):a[0]-b[0]))||a[1]-b[1]).map(x=>x[2]);
}
function btParts(rows){   // [{key, name, item, rows}]: one without a name when nothing is grouped
  const g=btLay.g;if(!g)return [{key:'',name:'',rows}];
  const all=new Map(),add=(key,name,t,item)=>{let p=all.get(key);if(!p)all.set(key,p={key,name,item:null,rows:[]});if(item)p.item=item;if(t)p.rows.push(t)};
  for(const t of rows){
    if(g==='item'){if(t.kind==='product')add(t.id,t.title,null,t);else add(t.product||'-',btItem(t)||'Tasks on their own',t,t.product&&boardTasks.get(t.product)||null)}
    else if(g==='state')add(t.status,BOARD_COLS.find(c=>c[0]===t.status)[1],t);
    else{const v=g==='project'?bvProject(t)||(t.project?t.project:''):[...bfWho(t).agents][0]||'';add(v||'-',v||(g==='project'?'No project':'Nobody yet'),t)}
  }
  const out=[...all.values()];
  if(g==='project'||g==='agent')out.sort((a,b)=>(a.key==='-')-(b.key==='-')||a.name.localeCompare(b.name));
  if(g==='item')out.sort((a,b)=>(a.key==='-')-(b.key==='-'));
  return out;
}
/* ---- drawing ---- */
function btTick(t){   // the box of a card (board-views.js), so Select, a run of them with Shift and the bulk bar work as they are
  const label=el('label',undefined,'board-select'),box=el('input');box.type='checkbox';box.checked=bvSelected.has(t.id);box.setAttribute('aria-label','Select '+t.title);
  box.onchange=()=>{box.checked?bvSelected.add(t.id):bvSelected.delete(t.id);bvLastTick=t.id;bvBulkBar()};
  box.onclick=e=>{if(e&&e.shiftKey)bvRange(t.id,box.checked)};label.append(box);return label;
}
function btLink(t,cls){   // a real link, so it opens in a new tab too; a plain press opens the pop-up here
  const a=el('a',t.title,cls);a.href='#board/task/'+encodeURIComponent(t.id);if(cls==='bt-open')a.dataset.id=t.id;
  const open=run(()=>boardOpen(t.id),true);a.onclick=e=>{if(e.ctrlKey||e.metaKey||e.shiftKey||e.altKey)return;open(e)};return a;
}
function btCell(k,t){
  const text=BT_COLS[k].text(t);
  if(k==='title'){const n=el('span',undefined,'bt-title');n.append(btLink(t,'bt-open'));if(t.kind==='product')n.append(' ',el('small','Item','bt-item-mark'));return [n,t.title]}
  if(k==='state'){const s=bvStatus(t);return [bvChip(s.text,s.kind),s.text]}
  if(k==='item'&&text&&boardTasks.has(t.product))return [btLink(boardTasks.get(t.product),'bt-to'),text];
  if(k==='changed')return [t.updated?timeEl(t.updated):null,''];
  if(k==='project'&&text&&typeof pgBefore==='function')return [pgBefore(el('span',text),t.project),text];   // 1.295.0
  if(k==='waits'&&text)return [el('span',(btWaits(t).length>1?btWaits(t).length+': ':'')+text),text];
  if(k==='cost')return [el('span',text||'–',text?undefined:'muted'),btCostWhy(t)];
  return [text?el('span',text):el('span','–','muted'),text];
}
function btRow(t){
  const cols=btLay.c,sig=JSON.stringify([cols,t.kind,cols.map(k=>k==='waits'?btWaits(t):k==='state'?[bvStatus(t).text,bvStatus(t).kind]:k==='cost'?[btCost(t),btCostWhy(t)]:BT_COLS[k].text(t))]),old=btRows.get(t.id);
  if(old&&old.sig===sig)return old.tr;
  const tr=el('tr',undefined,'bt-row');tr.dataset.id=t.id;tr.setAttribute('role','row');
  const tick=el('td',undefined,'bt-tick');tick.setAttribute('role','cell');tick.append(btTick(t));tr.append(tick);
  cols.forEach((k,i)=>{
    const [node,why]=btCell(k,t),td=el(k==='title'?'th':'td',undefined,'bt-c bt-c-'+k+(BT_COLS[k].num?' bt-num':'')+(cols.filter(x=>x!=='title').indexOf(k)>2?' bt-rest':''));
    if(k==='title')td.scope='row';td.setAttribute('role',k==='title'?'rowheader':'cell');td.dataset.name=BT_COLS[k].name;if(why)td.title=why;if(node)td.append(node);tr.append(td);
  });
  btRows.set(t.id,{sig,tr});return tr;
}
function btHeadRow(p){   // a group's heading: folds it, and for an item opens it and says where it stands
  const tr=el('tr',undefined,'bt-group');tr.setAttribute('role','row');
  const tick=el('td',undefined,'bt-tick');tick.setAttribute('role','cell');if(p.item)tick.append(btTick(p.item));
  const th=el('th',undefined,'bt-group-head');th.colSpan=btLay.c.length;th.scope='rowgroup';th.setAttribute('role','rowheader');
  const shut=btShut.has(btLay.g+':'+p.key),fold=el('button',undefined,'bt-fold');fold.type='button';fold.setAttribute('aria-expanded',String(!shut));fold._bt='fold';
  const arrow=el('span',shut?'▸':'▾','bt-arrow');arrow.setAttribute('aria-hidden','true');fold.append(arrow,el('span',p.name,'bt-group-name'),' ',el('span',String(p.rows.length),'board-count'));
  fold.setAttribute('aria-label',p.name+', '+countNoun(p.rows.length,'task'));
  fold.onclick=()=>{const k=btLay.g+':'+p.key;btShut.has(k)?btShut.delete(k):btShut.add(k);btDraw()};
  th.append(fold);
  if(p.item){tr.dataset.id=p.item.id;const s=bvStatus(p.item),open=btLink(p.item,'bt-to');open.textContent='Open item';open.setAttribute('aria-label','Open '+p.item.title);th.append(' ',bvChip(s.text,s.kind),' ',open)}
  tr.append(tick,th);return tr;
}
function btFrame(){   // the bar and the empty table, once
  let box=$('board-table');if(box)return box;
  const panel=$('board-panel');box=el('div',undefined,'bt-box');box.id='board-table';
  const bar=el('div',undefined,'bt-bar'),pick=(label,options,fn)=>{const s=el('select');s.append(...options.map(([v,t])=>new Option(t,v)));s.setAttribute('aria-label',label);s.onchange=()=>fn(s.value);return s};
  const group=pick('Group by',[['','No groups'],...Object.entries(BT_GROUPS).map(([k,t])=>[k,'By '+t.toLowerCase()])],v=>btSet({g:v}));group.id='bt-group';
  const sort=pick('Sort by',[['','Board order'],...Object.entries(BT_COLS).map(([k,c])=>[k,'Sort: '+c.name])],v=>btSet({s:v?[v,1]:null}));sort.id='bt-sort';   // where the headings do not show
  const turn=bButton('Reverse','sm',()=>btSet({s:[btLay.s[0],-btLay.s[1]]}));turn.id='bt-turn';
  const said=el('span','','muted small-note');said.id='bt-said';said.setAttribute('role','status');
  bar.append(group,sort,turn,bButton('Columns','sm',()=>btColumns()),bButton('Export CSV','sm',()=>btExport()),said);
  const wrap=el('div',undefined,'bt-wrap'),table=el('table',undefined,'bt-table');table.id='bt-table';table.setAttribute('role','table');table.setAttribute('aria-label','Tasks on the board');
  wrap.append(table);box.append(bar,wrap);
  const cols=$('board-cols')||panel.querySelector('.board-cols');cols?cols.before(box):panel.append(box);
  return box;
}
function btHead(){
  const tr=el('tr');tr.setAttribute('role','row');
  const tick=el('th',undefined,'bt-tick'),all=el('input');tick.setAttribute('role','columnheader');all.type='checkbox';all.id='bt-all';all.setAttribute('aria-label','Select every task the table shows');
  all.onchange=()=>{const ids=btTasks().map(t=>t.id);for(const id of ids)all.checked?bvSelected.add(id):bvSelected.delete(id);bvTicks();bvBulkBar()};
  const l=el('label',undefined,'bt-all');l.append(all);tick.append(l);tr.append(tick);
  for(const k of btLay.c){
    const c=BT_COLS[k],th=el('th',undefined,'bt-h'+(c.num?' bt-num':'')),on=btLay.s&&btLay.s[0]===k,b=el('button',undefined,'bt-sort-by');
    th.scope='col';th.setAttribute('role','columnheader');th.dataset.col=k;th.setAttribute('aria-sort',on?(btLay.s[1]>0?'ascending':'descending'):'none');
    const arrow=el('span',on?(btLay.s[1]>0?'▲':'▼'):'','bt-arrow');arrow.setAttribute('aria-hidden','true');
    b.type='button';b.title=on&&btLay.s[1]<0?'Press for the board\'s own order':'Press to sort by it';b.append(el('span',c.name),arrow);b._bt='sort:'+k;
    b.onclick=()=>btSet({s:!on?[k,1]:btLay.s[1]>0?[k,-1]:null});
    const edge=el('span',undefined,'bt-edge');edge.setAttribute('role','separator');edge.setAttribute('aria-orientation','vertical');edge.tabIndex=0;edge.setAttribute('aria-label','Width of '+c.name);
    edge.setAttribute('aria-valuemin',String(c.min||BT_MIN));edge.setAttribute('aria-valuemax',String(BT_MAX));edge.setAttribute('aria-valuenow',String(btLay.w[k]||c.w));edge._bt='edge:'+k;
    edge.title='Drag to resize. With the keys: the arrows, and Enter for the usual width';
    edge.onpointerdown=e=>btHold(e,k,th,edge);edge.ondblclick=()=>btWidth(k,0);
    edge.onkeydown=e=>{
      const by={ArrowLeft:-1,ArrowRight:1}[e.key];
      if(by){e.preventDefault();btWidth(k,(btLay.w[k]||th.offsetWidth||c.w)+by*BT_STEP*(e.shiftKey?4:1))}
      else if(e.key==='Enter'||e.key===' '){e.preventDefault();btWidth(k,0)}
    };
    th.append(b,edge);tr.append(th);
  }
  return tr;
}
/* The widths: a column has its own or the usual one, and one of them takes what is left over: the title until you gave it a width, else the last. */
/* A wide window's spare room goes to all columns alike (hub 1.307.0: the Title took it all, and project names were cut), until you drag one: then to the Title. */
function btWidths(table,lay=btLay){
  const free=!Object.keys(lay.w).length?'':!lay.w.title?'title':lay.c.at(-1),of=k=>lay.w[k]||BT_COLS[k].w,cg=el('colgroup'),tick=el('col',undefined,'bt-tick');cg.append(tick);let sum=0;
  for(const k of lay.c){const col=el('col');if(k!==free)col.style.width=of(k)+'px';sum+=of(k);cg.append(col)}
  const old=table.querySelector('colgroup');old?old.replaceWith(cg):table.prepend(cg);table.style.width=sum+'px';
}
function btWidth(k,n){   // 0: the usual one
  const w={...btLay.w};if(n)w[k]=btWide(k,n);else delete w[k];btLay=btClean({...btLay,w});btWidths($('bt-table'));
  const edge=[...$('bt-table').querySelectorAll('.bt-edge')].find(x=>x._bt==='edge:'+k);if(edge)edge.setAttribute('aria-valuenow',String(w[k]||BT_COLS[k].w));
  btKeep();if(typeof bfViewsDraw==='function')bfViewsDraw();
}
let btHeld=null;
function btHold(e,k,th,edge){
  if(e.button||btHeld)return;e.preventDefault();
  const from=e.clientX,was=th.offsetWidth||BT_COLS[k].w,table=$('bt-table');btHeld=k;let now=0;
  try{edge.setPointerCapture(e.pointerId)}catch(x){}
  edge.classList.add('is-held');
  const base=Object.keys(btLay.w).length?btLay.w:Object.fromEntries([...table.querySelectorAll('.bt-edge')].map(x=>[String(x._bt).slice(5),x.closest('th')?.offsetWidth||0]).filter(([c,n])=>c!=='title'&&n>BT_COLS[c]?.w).map(([c,n])=>[c,btWide(c,n)]));   // 1.307.0: the first drag leaves the others as wide as they stand
  const move=x=>{if(x.pointerId!==e.pointerId||Math.abs(x.clientX-from)<3&&!now)return;now=btWide(k,was+x.clientX-from);btWidths(table,{...btLay,w:{...base,[k]:now}})};
  const end=keep=>{
    btHeld=null;edge.classList.remove('is-held');removeEventListener('pointermove',move);removeEventListener('pointerup',up);removeEventListener('pointercancel',stop);removeEventListener('keydown',esc,true);
    if(keep&&now){btLay={...btLay,w:{...base}};btWidth(k,now)}else btWidths(table);btDraw();
  },up=x=>{if(x.pointerId===e.pointerId)end(true)},stop=x=>{if(x.pointerId===e.pointerId)end(false)},esc=x=>{if(x.key==='Escape'){x.preventDefault();x.stopPropagation();end(false)}};
  addEventListener('pointermove',move);addEventListener('pointerup',up);addEventListener('pointercancel',stop);addEventListener('keydown',esc,true);
}
function btKeepFocus(table,fn){   // what had the focus has it after: the same control of the same row, else the row that took its place
  const at=document.activeElement;if(!at||!table.contains(at)){fn();return}
  const name=at._bt,row=at.closest('[data-id]')?.dataset.id,lines=()=>[...table.querySelectorAll('.bt-row,.bt-group')],i=lines().indexOf(at.closest('tr')),press=r=>r?[...r.querySelectorAll('a,button,input')]:[],n=press(at.closest('tr')).indexOf(at);
  fn();
  if(document.activeElement===at&&table.contains(at))return;
  const all=lines(),same=row&&all.find(r=>r.dataset.id===row),to=name&&name!=='fold'?[...table.querySelectorAll('button,span')].find(x=>x._bt===name):press(same||all[Math.min(Math.max(i,0),all.length-1)])[same||name==='fold'?Math.max(n,0):0];
  if(to)try{to.focus({preventScroll:true})}catch(e){}
}
function btDraw(){
  if(!btOn()||!boardLast||btHeld)return;
  btLoad();btFrame();btFetch();
  const table=$('bt-table'),rows=btTasks(),parts=btParts(btSorted(rows)),live=new Set(rows.map(t=>t.id));
  for(const id of btRows.keys())if(!live.has(id))btRows.delete(id);
  let room=btAll?Infinity:BT_SHOWN,left=0;
  btKeepFocus(table,()=>{
    btWidths(table);
    let head=table.querySelector('thead');const sig=JSON.stringify([btLay.c,btLay.s]);
    if(!head||head._sig!==sig){const h=el('thead');h.setAttribute('role','rowgroup');h._sig=sig;h.append(btHead());head?head.replaceWith(h):table.append(h);head=h}
    const bodies=parts.map(p=>{
      const body=el('tbody',undefined,'bt-rows');body.setAttribute('role','rowgroup');if(p.name)body.append(btHeadRow(p));
      if(!btShut.has(btLay.g+':'+p.key)){const show=p.rows.slice(0,Math.max(0,room));room-=show.length;left+=p.rows.length-show.length;body.append(...show.map(btRow))}
      return body;
    });
    if(!rows.length){const body=el('tbody'),tr=el('tr'),td=el('td',typeof bfOn==='function'&&bfOn()?'None match.':'No open tasks. Press Add to put something on the board.','bt-none muted');td.colSpan=btLay.c.length+1;tr.append(td);body.append(tr);bodies.splice(0,bodies.length,body)}
    for(const b of [...table.children])if(b!==head&&!/^colgroup$/i.test(b.tagName||b.tag||''))b.remove();
    table.append(...bodies);
  });
  let more=$('bt-more');
  if(left&&!more){more=bButton('','sm',()=>{btAll=true;btDraw()});more.id='bt-more';$('board-table').append(more)}
  if(more){more.hidden=!left;more.textContent='Show the other '+left}
  $('bt-group').value=btLay.g;$('bt-sort').value=btLay.s?btLay.s[0]:'';$('bt-turn').hidden=!btLay.s;
  const said=countNoun(rows.length,'row')+(left?', the first '+(rows.length-left)+' shown':'');if($('bt-said').textContent!==said)$('bt-said').textContent=said;
  btAllTick();
  if(typeof tpMark==='function'&&typeof routeTask==='string')tpMark(routeTask);
}
function btAllTick(){
  const all=$('bt-all');if(!all||!btOn())return;
  const ids=btTasks().map(t=>t.id),n=ids.filter(id=>bvSelected.has(id)).length;all.checked=!!n&&n===ids.length;all.indeterminate=!!n&&n<ids.length;
}
/* Runs, cost and tokens: asked once a minute at most, and only for a table that shows one of them. */
async function btFetch(){
  if(btFiguresBusy||!btLay.c.some(k=>BT_COLS[k].figure)&&!(btLay.s&&BT_COLS[btLay.s[0]].figure)||Date.now()-btFiguresAt<BT_FIGURES)return;
  if(typeof portalMay==='function'&&!portalMay('board_figures'))return;
  btFiguresBusy=true;btFiguresAt=Date.now();
  try{const got=await api('board_figures');btFigures=got.figures||{};btDraw()}catch(e){}finally{btFiguresBusy=false}   // an older hub, or a read that failed: the cells stay empty and the next draw after a minute asks again
}
/* ---- which columns, in which order ---- */
function btColumns(){
  let d=$('bt-columns');
  if(!d){d=el('dialog');d.id='bt-columns';d.setAttribute('aria-labelledby','bt-columns-title');d.addEventListener('cancel',e=>{e.preventDefault();shut(d)});document.body.append(d)}
  const draw=focus=>{
    const h=el('h2','Columns');h.id='bt-columns-title';const list=el('ol',undefined,'bt-pick'),rest=Object.keys(BT_COLS).filter(k=>!btLay.c.includes(k)),out=[];
    for(const k of [...btLay.c,...rest]){
      const li=el('li'),on=btLay.c.includes(k),[l,i]=bCheck(BT_COLS[k].name,on),at=btLay.c.indexOf(k);
      i.disabled=k==='title';i._bt='on:'+k;i.onchange=()=>{btSet({c:i.checked?[...btLay.c,k]:btLay.c.filter(x=>x!==k)});draw('on:'+k)};out.push(i);li.append(l);
      if(on){
        const move=(by,name)=>{const b=el('button',name,'sm ghost');b.type='button';b._bt=name+':'+k;b.setAttribute('aria-label','Move '+BT_COLS[k].name+' '+name.toLowerCase());b.disabled=at+by<0||at+by>=btLay.c.length;
          b.onclick=()=>{const c=[...btLay.c];[c[at],c[at+by]]=[c[at+by],c[at]];btSet({c});draw(name+':'+k)};out.push(b);return b};
        const acts=el('span',undefined,'row-actions');acts.append(move(-1,'Up'),move(1,'Down'));li.append(acts);
      }
      list.append(li);
    }
    const acts=el('div',undefined,'actions'),usual=el('button','Usual columns','ghost'),close=el('button','Close','primary');usual.type=close.type='button';
    usual.onclick=()=>{btSet({c:[...BT_USUAL],w:{},s:null});draw();notice('The table has its usual columns and widths.')};close.onclick=()=>shut(d);acts.append(usual,close);
    d.replaceChildren(h,el('p','The first one is the first column. On a phone the title and the next three show.','muted small-note'),list,acts);
    if(focus){const b=out.find(x=>x._bt===focus),other=b&&b.disabled?out.find(x=>x._bt===(focus.startsWith('Up')?'Down:':'Up:')+focus.split(':')[1]):null;(other||b)?.focus()}
  };
  draw();openDialog(d);
}
/* ---- the rows as a file ---- */
function btCsvCell(v){   // quoted where it must be; a text that a spreadsheet would take for a formula gets a ' in front
  let s=v===null||v===undefined?'':String(v);if(typeof v!=='number'&&/^[=+\-@\t\r]/.test(s))s="'"+s;
  return /[",\r\n]/.test(s)?'"'+s.replace(/"/g,'""')+'"':s;
}
function btCsv(){   // the columns on show, every row the filter lets through (folded groups too), in the order of the table
  const cols=btLay.c,raw={changed:t=>t.updated?new Date(t.updated*1000).toISOString():'',runs:t=>btFigure(t).runs??'',cost:t=>btFigure(t).cost??'',tokens:t=>btFigure(t).tokens??'',waits:t=>btWaits(t).join('; ')};
  const by=btLay.g,line=(p,t)=>[...(by?[p.name]:[]),...cols.map(k=>(raw[k]||BT_COLS[k].text)(t)),t.id].map(btCsvCell).join();
  const out=[[...(by?['Group: '+BT_GROUPS[by]]:[]),...cols.map(k=>k==='cost'?'Cost (US dollars)':BT_COLS[k].name),'Task id'].map(btCsvCell).join()];
  for(const p of btParts(btSorted(btTasks())))for(const t of [...(p.item&&by==='item'?[p.item]:[]),...p.rows])out.push(line(p,t));
  return out.join('\r\n')+'\r\n';
}
function btExport(){
  const n=btTasks().length;if(!n)throw Error('There is nothing in the table to export.');
  const url=URL.createObjectURL(new Blob([String.fromCharCode(0xfeff)+btCsv()],{type:'text/csv;charset=utf-8'})),a=el('a');   // the mark at the start: a spreadsheet then reads the letters right
  a.href=url;a.download='board-'+new Date().toISOString().slice(0,10)+'.csv';document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),1000);
  notice(countNoun(n,'row')+' exported.');
}
/* ---- a named view's layout (board-filter.js) ---- */
function btViewText(){return btOn()?btText():''}
function btViewShow(text){   // show a view's layout; '' goes back to what was there before the view
  const box=$('board-panel');if(!box)return;
  if(text){if(!btBefore)btBefore={mode:box.dataset.view,lay:btText()};btLay=btRead(text);btKeep();if(btOn())btDraw();else bvSetMode(box,'table',true);return}
  const b=btBefore;btBefore=null;if(!b)return;
  btLay=btRead(b.lay);btKeep();if(b.mode!=='table')bvSetMode(box,b.mode,true);else btDraw();
}
{
  const wrap=(name,fn)=>{const f=window[name];if(typeof f==='function')window[name]=fn(f)};
  wrap('boardDraw',f=>function(...a){
    if(!btOn())return f.apply(this,a);
    const b=boardLast,on=typeof bfOn==='function'&&bfOn(),pick=l=>on?(l||[]).filter(bfFits):l||[];
    boardRunsDraw(on&&b.repeating?{...b.repeating,open:pick(b.repeating.open),open_all:(b.repeating.open||[]).length}:b.repeating);boardDependenciesDraw();
    btDraw();if(typeof bfDrawn==='function')bfDrawn();
  });
  wrap('bvSetMode',f=>function(box,mode,save){
    const was=box.dataset.view;f.call(this,box,mode,save);
    if(was===mode||!boardLast)return;
    // The cards of the way before go, so a tick box is never there twice; the ones of this way are drawn from what is loaded.
    if(mode==='table')for(const l of box.querySelectorAll('.board-cols .board-list,.board-item-list'))l.replaceChildren();
    else if(was==='table'){btRows.clear();$('bt-table')?.replaceChildren()}
    if(mode==='table'||was==='table')boardDraw();
    bvTicks();bvBulkBar();
  });
  wrap('bvBulkBar',f=>function(...a){const r=f.apply(this,a);btAllTick();return r});
}
