/* The graph around one change (hub 1.209.0; UX-GRAPH and UX-22 in docs/orchestration-roadmap.md).
   grFocus(view, opts) keeps, from a project's graph, the nodes within opts.hops steps (default one) of the files or folders in opts.focus,
   and only the kinds ticked in opts.kinds; the drawing and the accessible list of edges both use the result, so they always agree. Without a
   focus the whole graph shows as before. Nothing hidden from you is ever added: it only removes from what graph_view returned.
   grFocusBar draws the choice (One hop, Two hops, Everything, and a box per kind). gfOpen(projectId, paths) opens the graph around those
   files in its own pop-up, from the review page's Changes; closing it returns to the same file there. Top-level names start with gf or gr. */
function grFocus(v,opts){
  opts=opts||{};
  const focus=(opts.focus||[]).filter(Boolean),hops=opts.hops==null?1:opts.hops,kinds=opts.kinds?new Set(opts.kinds):null;
  let keep=null;
  if(focus.length&&hops>0){
    const start=v.nodes.filter(n=>focus.some(f=>f.endsWith('/')?String(n.path||n.label||'').startsWith(f):(n.path||n.label)===f)).map(n=>n.id);
    keep=new Set(start);let edge=new Set(start);
    for(let i=0;i<hops;i++){const next=new Set();for(const e of v.edges){if(edge.has(e.source)&&!keep.has(e.target))next.add(e.target);if(edge.has(e.target)&&!keep.has(e.source))next.add(e.source)}for(const x of next)keep.add(x);edge=next}
  }
  const nodes=v.nodes.filter(n=>(!keep||keep.has(n.id))&&(!kinds||kinds.has(n.kind)||(keep&&focus.length&&(opts.focus||[]).includes(n.path))));
  const ids=new Set(nodes.map(n=>n.id));
  const edges=v.edges.filter(e=>ids.has(e.source)&&ids.has(e.target));
  const counts={};for(const n of nodes)counts[n.kind]=(counts[n.kind]||0)+1;
  return Object.assign({},v,{nodes,edges,counts,focused:!!keep,focus_found:keep?keep.size>0:true});
}
function grFocusBar(whole,shown,opts,redo){
  const bar=el('div',undefined,'actions start gr-focus');
  if((opts.focus||[]).length){
    bar.append(el('span','Around '+opts.focus.join(', ')+':','small-note'));
    for(const [h,label] of [[1,'One hop'],[2,'Two hops'],[0,'Everything']]){
      const b=el('button',label,'sm'+((opts.hops==null?1:opts.hops)===h?' primary':' ghost'));b.type='button';b.setAttribute('aria-pressed',String((opts.hops==null?1:opts.hops)===h));b.onclick=()=>redo({hops:h});bar.append(b);
    }
    if(!shown.focus_found){   // 1.307.0: and no empty drawing under it
      const n=opts.focus.length;bar.append(el('p',`The graph of revision ${whole.revision} does not know ${n===1?'this file':'these files'}. ${n===1?'A new file comes':'New files come'} in once the change is approved.`,'note small-note'));return bar}
  }
  const kinds=[...new Set(whole.nodes.map(n=>n.kind))];
  if(kinds.length>1){
    const on=new Set(opts.kinds||kinds);
    for(const k of kinds){const l=el('label',' '+((typeof GR_WORDS!=='undefined'&&GR_WORDS[k])||k));const cb=el('input');cb.type='checkbox';cb.checked=on.has(k);
      cb.onchange=()=>{const next=kinds.filter(x=>x===k?cb.checked:on.has(x));redo({kinds:next.length===kinds.length?null:next})};l.prepend(cb);bar.append(l)}
  }
  bar.append(el('span',`Showing ${shown.nodes.length} of ${whole.nodes.length} and the ${shown.edges.length} edges between them, in the drawing and the list alike.`,'muted small-note'));
  return bar;
}
function gfOpen(projectId,paths){
  let d=$('gf-dialog');
  if(!d){d=el('dialog',undefined,'wide');d.id='gf-dialog';d.setAttribute('aria-labelledby','gf-title');document.body.append(d)}
  const h=el('h2','The graph around '+paths.join(', ')),head=el('div',undefined,'dialog-head');h.id='gf-title';head.append(h);
  const out=el('div',undefined,'dialog-body');
  const back=el('button','Back to the review');back.type='button';back.onclick=()=>d.close();
  const acts=el('div',undefined,'actions');acts.append(back);
  d.replaceChildren(head,out,acts);if(!d.open)(typeof openDialog==='function'?openDialog(d):d.showModal());
  if(typeof wlGraph==='function')return run(()=>wlGraph(out,projectId,{focus:paths,hops:1}))();
}
