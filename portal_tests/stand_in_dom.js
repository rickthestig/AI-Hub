// A small stand-in page for the portal's node tests (hub 1.195.0): elements with children, parents, siblings, classes and the few selectors
// the portal scripts use (.class, #id, tag, [data-id], descendant chains, comma lists). Not a browser: no layout, no events.
function standIn(){
const assert=require('node:assert/strict');
const nodes={};
function mk(tag,text,cls){
  const n={tag,nodeType:1,textContent:text===undefined?'':text,className:cls||'',children:[],dataset:{},style:{},attrs:{},parentNode:null,
    get firstChild(){return n.children[0]||null},
    get nextSibling(){const p=n.parentNode;if(!p)return null;const i=p.children.indexOf(n);return p.children[i+1]||null},
    get nextElementSibling(){return n.nextSibling},get lastChild(){return n.children[n.children.length-1]||null},
    classList:{add(...c){for(const x of c)if(!n.classList.contains(x))n.className=(n.className+' '+x).trim()},remove(...c){n.className=n.className.split(' ').filter(x=>!c.includes(x)).join(' ')},
      toggle(c,on){if(on===undefined)on=!n.classList.contains(c);on?n.classList.add(c):n.classList.remove(c)},contains:c=>n.className.split(' ').includes(c)},
    setAttribute(k,v){n.attrs[k]=String(v)},focus(){n.focused=true},getAttribute(k){return n.attrs[k]},removeAttribute(k){delete n.attrs[k]},addEventListener(){},remove(){n._detach(n);n.removed=true},
    _detach(x){if(x&&x.parentNode){const p=x.parentNode;p.children=p.children.filter(c=>c!==x);x.parentNode=null}},
    append(...xs){for(let x of xs){if(typeof x==='string')x=mk('#text',x);n._detach(x);x.parentNode=n;n.children.push(x)}},
    prepend(...xs){for(let x of xs.reverse()){if(typeof x==='string')x=mk('#text',x);n._detach(x);x.parentNode=n;n.children.unshift(x)}},
    insertBefore(x,ref){n._detach(x);x.parentNode=n;const i=ref?n.children.indexOf(ref):-1;if(i<0)n.children.push(x);else n.children.splice(i,0,x);return x},
    replaceChildren(...xs){for(const c of n.children)c.parentNode=null;n.children=[];n.append(...xs)},
    replaceWith(x){const p=n.parentNode;const i=p.children.indexOf(n);n._detach(x);p.children[i]=x;x.parentNode=p;n.parentNode=null},
    closest(sel){let c=n;while(c){if(c.matches&&c.matches(sel))return c;c=c.parentNode}return null},
    matches(sel){return sel.split(',').some(s=>{s=s.trim();if(s.startsWith('.'))return n.classList.contains(s.slice(1));if(s.startsWith('#'))return n.id===s.slice(1);if(s==='[data-id]')return !!n.dataset.id;return n.tag===s})},
    querySelector(sel){return n.querySelectorAll(sel)[0]||null},
    querySelectorAll(sel){
      const all=walk(n).slice(1).filter(x=>x.tag!=='#text');
      const parts=sel.split(',').map(s=>s.trim().split(/\s+/).filter(p=>!p.startsWith('#board-panel')));
      return all.filter(x=>parts.some(chain=>{
        const last=chain[chain.length-1],want=last.split(/(?=[.\[])/).filter(Boolean);
        const ok=want.every(w=>w.startsWith('.')?x.classList.contains(w.slice(1)):w==='[data-id]'?!!x.dataset.id:w==='[data-bv]'?!!x.dataset.bv:x.tag===w);
        if(!ok)return false;
        for(const up of chain.slice(0,-1)){if(!x.parentNode||!x.parentNode.closest(up))return false}
        return true;
      }));
    }};
  Object.defineProperty(n,'id',{get(){return n._id},set(v){n._id=v;nodes[v]=n}});
  return n;
}
function walk(n){return [n,...(n.children||[]).flatMap(walk)]}
const same=(a,b,m)=>assert.equal(JSON.stringify(a),JSON.stringify(b),m);
const text=n=>walk(n).map(x=>x.tag==='#text'?x.textContent:x.textContent||'').join(' ');
return {nodes,mk,walk,text,same};
}
module.exports=standIn;
