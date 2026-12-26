/* JSON you can open and close, and folds for YAML and TOML (hub 1.302.0, docs/easier-to-read.md). fvKind and fvShow in file-views.js ask here.
   - rdJson reads the text itself and keeps places in it, never values: what shows is always a piece of the file, so a long number, a name given twice
     and the order of the names stay as they are (JSON.parse changes the first two). It takes comments and a comma too many, as settings files have them.
     A file of JSON lines is one list, each line by its number. What cannot be read stays Raw text, with the line and the reason.
   - Only rows that are open are drawn, 200 at a time. One row is chosen: its path and its value can be copied. Arrow keys move, open and close.
   - Find goes over the whole text and lists each place with its path.
   - YAML and TOML keep the text as it was, in the same <pre>, with a button at each part that can be closed; the buttons hold no text, so copying and
     picking lines for a note work as before.
   Files are untrusted: text nodes only. rdJson and rdFoldEnds have no page in them. Every top-level name starts with rd or RD. */
const RD_JSON_NODES=600000,RD_JSON_DEPTH=1000,RD_JSON_KIDS=200,RD_JSON_CUT=400,RD_JSON_FIRST=80,RD_JSON_VIEW='aihub.json.view',RD_JSON_HITS=50,RD_FOLD_LINES=6000;
/** 'json' or 'lines' (one value a line), 'fold' (YAML, TOML), 'log' (static/js/long-text.js), or ''. */
function rdKind(path){
  const name=String(path).split('/').pop().toLowerCase(),e=fileExt(name);
  return /^(json|jsonc|json5|geojson|webmanifest|har|sarif)$/.test(e)?'json':/^(jsonl|ndjson)$/.test(e)?'lines':/^(ya?ml|toml)$/.test(e)?'fold':/^(log|out|err)$/.test(e)||/\.log\.\d+$/.test(name)?'log':'';
}
/** Draw it, or answer false: then the preview goes on as before. */
function rdShow(box,file,text,words,kind){
  if(kind==='log'&&typeof rdLog==='function')return rdLog(box,file,text,words);
  if(kind==='json'||kind==='lines')return rdTree(box,file,text,words,kind);
  if(kind==='fold')return rdFolds(box,file,text,words);
  return false;
}
/* ---- Reading JSON ---- */
/** Where a place in the text is, in words. */
function rdWhere(text,at){const before=text.slice(0,at),line=before.split('\n').length;return `line ${line}, column ${at-before.lastIndexOf('\n')}`}
/** {root, all, loose} or {why, at}. A node: {t: { [ s n w (true, null) or x (a line that cannot be read), k, kz: where its name stands (-1: none), a, z: where it
    stands, up, i: its number among its neighbours, d: how deep, kids}. all: every node in the order of the text. */
function rdJson(text,from=0,to=text.length,all=[],up=null){
  const stop=(why,at)=>({why,at}),number=/-?(?:\d+(?:\.\d+)?(?:[eE][+-]?\d+)?|Infinity)|[A-Za-z]+/y,first=all.length;
  let i=text.charCodeAt(from)===0xFEFF?from+1:from,cur=null,root=null,k=-1,kz=-1,need=false,loose=false;
  const inside=(s,j)=>{const k=text.slice(j,to).indexOf(s);return k<0?-1:j+k};   // never past this value's own part: a file of many broken lines would be read through again for each
  const quoted=j=>{for(let x=j+1;x<to;x++){const c=text.charCodeAt(x);if(c===92)x++;else if(c===34)return x+1;else if(c===10||c===13)return -1}return -1};
  const put=n=>{const top=cur||up;n.k=k;n.kz=kz;n.up=top;n.i=top?top.kids.length:0;n.d=top?top.d+1:0;if(top)top.kids.push(n);all.push(n);if(!cur)root=n;k=kz=-1;return n};
  for(;;){
    for(;;){   // white space and comments
      while(i<to&&/\s/.test(text[i]))i++;
      if(text[i]==='/'&&i<to){
        const e=text[i+1]==='/'?text.indexOf('\n',i):text[i+1]==='*'?inside('*/',i+2):-2;
        if(e===-2)return stop('a / that is not a comment',i);if(e<0&&text[i+1]==='*')return stop('a comment that is not closed',i);loose=true;i=e<0?to:text[i+1]==='/'?e:e+2;continue;
      }
      break;
    }
    if(i>=to)break;
    const c=text[i];
    if(!cur&&root)return stop('more text after the end',i);
    if(c==='}'||c===']'){
      if(!cur||(cur.t==='{')!==(c==='}'))return stop(`a ${c} that closes nothing`,i);if(k>=0)return stop('a name without a value',i);
      if(!need&&cur.kids.length)loose=true;cur.z=++i;cur=cur.up===up?null:cur.up;need=true;continue;
    }
    if(c===','){if(!cur||!need)return stop('a comma that is not expected here',i);need=false;i++;continue}
    if(cur&&need)return stop('a comma is missing',i);
    if(cur&&cur.t==='{'&&k<0){
      if(c!=='"')return stop('a name in double quotes is expected',i);const e=quoted(i);if(e<0)return stop('a text that is not closed',i);
      k=i;kz=e;i=e;while(i<to&&/\s/.test(text[i]))i++;if(text[i]!==':'||i>=to)return stop('a colon is missing',i);i++;continue;
    }
    if(all.length>=RD_JSON_NODES)return stop('big',i);
    if(c==='{'||c==='['){const n=put({t:c,a:i,z:to,kids:[]});if(n.d>RD_JSON_DEPTH)return stop('it goes deeper than can be shown',i);cur=n;need=false;i++;continue}
    if(c==='"'){const e=quoted(i);if(e<0)return stop('a text that is not closed',i);put({t:'s',a:i,z:e,kids:null});i=e;need=true;continue}
    number.lastIndex=i;const m=number.exec(text);
    if(!m||/^[A-Za-z]/.test(m[0])&&!/^(true|false|null|NaN|Infinity)$/.test(m[0])||i+m[0].length<to&&/[\w.+-]/.test(text[i+m[0].length]))return stop('something that is not JSON',i);
    put({t:/^-?\d/.test(m[0])?'n':'w',a:i,z:i+m[0].length,kids:null});i+=m[0].length;need=true;
  }
  if(cur)return stop(`the ${cur.t==='{'?'}':']'} at the end is missing${up?'':`, for the ${cur.t} in ${rdWhere(text,cur.a)}`}`,to);
  return root?{root,all,loose}:stop('nothing in it',from);
}
/** One value a line. Lines that cannot be read stay as they are, but not when there are more of them than of the others. */
function rdJsonLines(text){
  const root={t:'l',k:-1,kz:-1,a:0,z:text.length,up:null,i:0,d:0,kids:[]},all=[root];let at=0,bad=0,line=0,loose=false;
  while(at<text.length){
    let e=text.indexOf('\n',at);if(e<0)e=text.length;line++;
    if(text.slice(at,e).trim()){
      const n=all.length,had=root.kids.length,r=rdJson(text,at,e,all,root);if(r.why==='big')return r;
      if(r.why){all.length=n;root.kids.length=had;const x={t:'x',k:-1,kz:-1,a:at,z:text[e-1]==='\r'?e-1:e,up:root,i:had,d:1,kids:null};root.kids.push(x);all.push(x);bad++}else loose=loose||r.loose;
      root.kids[had].line=line;
    }
    at=e+1;
  }
  return !root.kids.length?{why:'nothing in it',at:0}:bad*2>=root.kids.length?{why:'its lines are not JSON',at:0}:{root,all,loose,bad};
}
/** A text without its quotes; as it stands when its backslashes are wrong. */
function rdPlainText(token){try{return JSON.parse(token)}catch(e){return token.slice(1,-1)}}
/** The path to a node as JavaScript, jq and Python write it, more or less: scenarios[3].name, ["odd name"]. */
function rdPath(text,n){
  const parts=[];for(;n&&n.up;n=n.up){if(n.k<0)parts.push(`[${n.i}]`);else{const name=rdPlainText(text.slice(n.k,n.kz));parts.push(/^[A-Za-z_$][\w$]*$/.test(name)?'.'+name:'['+text.slice(n.k,n.kz)+']')}}
  return parts.reverse().join('').replace(/^\./,'');
}
/** A node's own text, set out with two spaces: its tokens as they are in the file. */
function rdTidy(text,n,pad=''){
  if(!n.kids)return text.slice(n.a,n.z);
  if(n.t==='l')return n.kids.map(k=>rdTidy(text,k)).join('\n');
  if(!n.kids.length)return n.t+(n.t==='{'?'}':']');
  const p=pad+'  ';return n.t+'\n'+n.kids.map(k=>p+(k.k<0?'':text.slice(k.k,k.kz)+': ')+rdTidy(text,k,p)).join(',\n')+'\n'+pad+(n.t==='{'?'}':']');
}
/** The nodes whose name or value holds q, in the order of the file. */
function rdFindIn(text,all,q){
  const out=[],re=new RegExp(q.replace(/[.*+?^${}()|[\]\\]/g,'\\$&'),'gi'),start=n=>n.k<0?n.a:n.k;let m,last=null;
  while((m=re.exec(text))){
    let lo=0,hi=all.length-1,at=-1;while(lo<=hi){const mid=lo+hi>>1;if(start(all[mid])<=m.index){at=mid;lo=mid+1}else hi=mid-1}
    const n=all[at];if(n&&n!==last&&(n.k>=0&&m.index<n.kz||!n.kids&&m.index>=n.a&&m.index<n.z)){out.push(n);last=n}
    if(!m[0])re.lastIndex++;
  }
  return out;
}
/* ---- Showing it ---- */
function rdCount(n){const c=n.kids.length;return n.t==='{'?countNoun(c,'name'):n.t==='l'?countNoun(c,'line'):countNoun(c,'item')}
function rdJsonView(){return rdGet(RD_JSON_VIEW)==='raw'?'raw':'tidy'}
function rdTree(box,file,text,words,kind){
  let got=kind==='lines'?rdJsonLines(text):rdJson(text);
  if(got.why==='more text after the end'){const l=rdJsonLines(text);if(!l.why&&!l.bad&&l.root.kids.length>1)got=l}   // JSON lines under another name
  if(got.why){
    if(!text.trim())return false;
    const why=got.why==='big'?'This file holds too many values to set out here.':`Shown as it is: ${kind==='lines'&&!got.at?got.why:`${got.why} (${rdWhere(text,got.at)})`}.`;
    box.replaceChildren(el('p',why,'muted small-note rd-why'),fvRaw(file,text,words));return true;
  }
  const body=el('div',undefined,'fv-body'),raw=()=>body.replaceChildren(fvRaw(file,text,words)),tidy=()=>body.replaceChildren(...rdTreeView(file,text,got,words));
  box.replaceChildren(fvBar([['tidy','Tidy'],['raw','Raw text']],rdJsonView(),k=>{rdSet(RD_JSON_VIEW,k);k==='raw'?raw():tidy()},'How this file shows'),body);
  rdJsonView()==='raw'?raw():tidy();return true;
}
/** [the line with Find, the chosen place with its buttons, the finds, the tree]. */
function rdTreeView(file,text,got,words){
  const {root,all}=got,rows=new Map(),tree=el('div',undefined,'rd-tree');let chosen=null;
  tree.setAttribute('role','tree');tree.setAttribute('aria-label',file.path);
  const pick=el('div',undefined,'rd-pick'),where=el('code','','rd-path'),acts=el('span',undefined,'rd-acts'),done=(what,ok)=>notice(ok?what+' copied.':'Could not copy. Select the text and copy it yourself.',!ok);
  const button=(label,fn)=>{const b=el('button',label,'sm');b.type='button';b.onclick=run(fn);acts.append(b);return b};
  button('Copy path',async()=>done('Path',await copyText(rdPath(text,chosen))));button('Copy value',async()=>done('Value',await copyText(chosen.t==='s'?rdPlainText(text.slice(chosen.a,chosen.z)):rdTidy(text,chosen))));
  pick.append(where,acts);
  const choose=(row,focus)=>{
    const was=rows.get(chosen);if(was){was.classList.remove('rd-on');was.setAttribute('aria-selected','false')}
    for(const r of tree.querySelectorAll('.rd-row[tabindex="0"]'))r.tabIndex=-1;
    chosen=row._n;row.tabIndex=0;row.classList.add('rd-on');row.setAttribute('aria-selected','true');
    const path=rdPath(text,chosen);where.textContent=path||'The whole file';acts.children[0].hidden=!path;if(focus)row.focus({preventScroll:true});
  };
  const value=(n,row)=>{
    if(n.kids){row.append(el('span',n.t==='l'?'':n.t==='{'?'{ }':'[ ]','syn-punct'),el('span',' '+rdCount(n),'muted'));return}
    const t=text.slice(n.a,n.z),long=t.length>RD_JSON_CUT,v=el('span',long?t.slice(0,RD_JSON_CUT)+'…':t,'rd-value '+({s:'syn-string',n:'syn-number',w:'syn-keyword',x:'rd-odd'})[n.t]);row.append(v);
    if(n.t==='x')row.append(el('span',' not JSON','muted'));
    if(long){const m=el('span',` ${t.length.toLocaleString()} characters`,'muted rd-chars');row.append(m);row._whole=()=>{const on=v.textContent.length<=RD_JSON_CUT+1;v.textContent=on?t:t.slice(0,RD_JSON_CUT)+'…'}}
  };
  const line=n=>{
    const wrap=el('div',undefined,'rd-n'),row=el('div',undefined,'rd-row');wrap.setAttribute('role','none');row._n=n;row.tabIndex=-1;row.setAttribute('role','treeitem');row.setAttribute('aria-level',String(n.d+1));row.setAttribute('aria-selected','false');
    if(n.up){row.setAttribute('aria-setsize',String(n.up.kids.length));row.setAttribute('aria-posinset',String(n.i+1))}
    if(n.kids&&n.kids.length)row.setAttribute('aria-expanded','false');
    const mark=el('span',undefined,'rd-mark');mark.setAttribute('aria-hidden','true');row.append(mark);
    if(n.k>=0)row.append(el('span',text.slice(n.k,n.kz),'syn-attr'),': ');else if(n.line)row.append(el('span','Line '+n.line,'syn-attr'),' ');else if(n.up)row.append(el('span',String(n.i),'rd-index'),' ');
    value(n,row);wrap.append(row);rows.set(n,row);
    return wrap;
  };
  /* Rows of a part that are not drawn yet stand there as a button; it draws the next ones, or those around a find far down. */
  const gap=(n,from,to)=>{
    const b=el('button',`Show ${Math.min(to-from,RD_JSON_KIDS)} more of ${(to-from).toLocaleString()}`,'sm rd-more');b.type='button';b._from=from;b._to=to;
    b.onclick=()=>{fill(n,b,from,Math.min(to,from+RD_JSON_KIDS));choose(rows.get(n.kids[from]),true)};return b;
  };
  const fill=(n,b,from,to)=>b.replaceWith(...(from>b._from?[gap(n,b._from,from)]:[]),...n.kids.slice(from,to).map(line),...(to<b._to?[gap(n,to,b._to)]:[]));
  const open=(n,on)=>{
    const row=rows.get(n);if(!row||!n.kids||!n.kids.length||(row.getAttribute('aria-expanded')==='true')===on)return;
    row.setAttribute('aria-expanded',String(on));let g=row._group;
    if(on&&!g){g=row._group=el('div',undefined,'rd-kids');g.setAttribute('role','group');const b=gap(n,0,n.kids.length);g.append(b);fill(n,b,0,Math.min(n.kids.length,RD_JSON_KIDS));row.after(g)}
    if(g)g.hidden=!on;
  };
  /** Open the way to a node, choose it and bring it into view. */
  const show=(n,focus=true)=>{
    const way=[];for(let x=n.up;x;x=x.up)way.unshift(x);
    way.forEach((x,i)=>{open(x,true);const at=(way[i+1]||n).i,b=[...rows.get(x)._group.children].find(c=>c._from<=at&&c._to>at);if(b)fill(x,b,Math.max(b._from,at-20),Math.min(b._to,at-20+RD_JSON_KIDS))});
    const row=rows.get(n);choose(row,focus);if(row.scrollIntoView)row.scrollIntoView({block:'center'});
  };
  tree.append(line(root));open(root,true);
  // What fits is opened, the upper levels first, so a small file stands there whole.
  let count=1+Math.min(root.kids?root.kids.length:0,RD_JSON_KIDS);
  for(let level=root.kids?root.kids.slice(0,RD_JSON_KIDS):[];level.length&&count<RD_JSON_FIRST;){const next=[];for(const n of level)if(n.kids&&count+n.kids.length<=RD_JSON_FIRST){open(n,true);count+=n.kids.length;next.push(...n.kids)}level=next}
  choose(rows.get(root),false);
  const turn=row=>{const n=row._n;if(n.kids)open(n,row.getAttribute('aria-expanded')!=='true');else if(row._whole)row._whole()};
  tree.addEventListener('click',e=>{const row=e.target.closest('.rd-row');if(!row||typeof getSelection==='function'&&!getSelection().isCollapsed)return;choose(row,true);turn(row)});
  tree.addEventListener('keydown',e=>{
    const row=e.target;if(!row._n||e.ctrlKey||e.metaKey||e.altKey)return;
    const n=row._n,seen=()=>[...tree.querySelectorAll('.rd-row')].filter(r=>r.offsetParent!==null),near=step=>{const l=seen();return l[l.indexOf(row)+step]};let to=null;
    if(e.key==='ArrowDown')to=near(1);else if(e.key==='ArrowUp')to=near(-1);else if(e.key==='Home')to=rows.get(root);else if(e.key==='End')to=seen().pop();
    else if(e.key==='ArrowRight'){if(row.getAttribute('aria-expanded')==='false')open(n,true);else to=near(1)}
    else if(e.key==='ArrowLeft'){if(row.getAttribute('aria-expanded')==='true')open(n,false);else to=rows.get(n.up)}
    else if(e.key==='Enter'||e.key===' ')turn(row);else return;
    e.preventDefault();e.stopPropagation();if(to){choose(to,true);to.scrollIntoView({block:'nearest'})}
  });
  /* Find */
  const top=el('div',undefined,'rd-top'),find=el('input'),said=el('span','','muted small-note'),hits=el('ol',undefined,'rd-hits');hits.hidden=true;let timer=0,shown=0,list=[];
  find.type='search';find.placeholder='Find a name or a value';find.setAttribute('aria-label','Find a name or a value in this file');find.autocomplete='off';said.setAttribute('role','status');top.append(find,said);
  const part=()=>{
    const end=hits.querySelector('.rd-hits-more');if(end)end.remove();
    for(const n of list.slice(shown,shown+RD_JSON_HITS)){const li=el('li'),b=el('button',undefined,'rd-hit'),v=n.kids?rdCount(n):text.slice(n.a,Math.min(n.z,n.a+160))+(n.z>n.a+160?'…':'');b.type='button';b.append(el('code',rdPath(text,n)||'The whole file'),el('span',v,'muted'));b.onclick=()=>show(n);li.append(b);hits.append(li)}
    shown+=RD_JSON_HITS;
    if(shown<list.length){const li=el('li',undefined,'rd-hits-more'),b=el('button',`Show more of ${(list.length-shown).toLocaleString()}`,'sm');b.type='button';b.onclick=()=>{const n=shown;part();const h=hits.children[n];if(h&&h.firstElementChild)h.firstElementChild.focus()};li.append(b);hits.append(li)}
  };
  const look=()=>{
    clearTimeout(timer);const q=find.value.trim();hits.replaceChildren();shown=0;list=q?rdFindIn(text,all,q):[];hits.hidden=!list.length;said.textContent=q?list.length?list.length.toLocaleString()+' found':'Not found':'';if(list.length)part();
  };
  find.oninput=()=>{clearTimeout(timer);timer=setTimeout(look,200)};find.onkeydown=e=>{if(e.key==='Enter'){e.preventDefault();look();if(list.length)show(list[0])}else if(e.key==='Escape'&&find.value){e.preventDefault();e.stopPropagation();find.value='';look()}};
  if(words&&words.length){const n=words.map(w=>rdFindIn(text,all,w)[0]).find(Boolean);if(n)requestAnimationFrame(()=>show(n,false))}   // opened from a search
  return [top,...(got.loose?[el('p','Comments in this file show in Raw text only.','muted small-note')]:[]),hits,pick,tree];
}
/* ---- YAML and TOML ---- */
/** For each line the last line of the part it starts (its own number: nothing to close). Deeper lines belong to the line before them; in YAML so do the
    items of a list that stand as deep as its name, in TOML the lines under a [name]. */
function rdFoldEnds(lines,toml){
  const deep=lines.map(l=>/^\s*(#.*)?$/.test(l)?-1:/^[ \t]*/.exec(l)[0].length),ends=lines.map((_,i)=>i),open=[];
  const close=(n,to)=>{while(open.length&&(n===null||open[open.length-1].n>=n)){const o=open.pop();let e=to;while(e>o.i&&deep[e]<0)e--;ends[o.i]=e}};
  lines.forEach((l,i)=>{
    if(deep[i]<0)return;
    let n=deep[i]*2+(toml?/^\s*\[/.test(l)?-1:1:/^\s*-(\s|$)/.test(l)?1:0);if(toml&&n<0)n=0;
    close(n,i-1);open.push({i,n});
  });
  close(null,lines.length-1);return ends;
}
function rdFolds(box,file,text,words){
  if(typeof wwSplit!=='function'||text.length>HIGHLIGHT_MAX)return false;
  const lines=text.split('\n');if(lines.length>RD_FOLD_LINES)return false;
  const ends=rdFoldEnds(lines,/\.toml$/i.test(file.path)),parts=ends.filter((e,i)=>e>i).length;if(parts<2)return false;
  const from=el('pre');codeInto(from,file.path,text);const hit=markWords(from,words),nodes=wwSplit(from,()=>el('span',undefined,'rd-line')),pre=el('pre',undefined,'preview-text rd-folds'),all=[],stack=[{to:lines.length,at:pre}];
  nodes.forEach((n,i)=>{
    while(stack[stack.length-1].to<i)stack.pop();
    const at=stack[stack.length-1].at;
    if(ends[i]>i&&nodes[i+1]){
      const b=el('button',undefined,'rd-turn'),inner=el('span',undefined,'rd-inner'),set=on=>{inner.hidden=!on;b.setAttribute('aria-expanded',String(on));b.dataset.lines=on?'':String(ends[i]-i)};
      b.type='button';b.setAttribute('aria-label',`Line ${i+1}, ${lines[i].trim().slice(0,60)}: ${ends[i]-i} lines`);b.onclick=()=>set(inner.hidden);set(true);all.push(set);
      n.prepend(b);at.append(n,inner);stack.push({to:ends[i],at:inner});
    }else at.append(n);
  });
  const bar=el('div',undefined,'md-bar');for(const [t,on] of [['Close all',false],['Open all',true]]){const b=el('button',t,'chip sm');b.type='button';b.onclick=()=>{for(const set of all)set(on)};bar.append(b)}
  box.replaceChildren(bar,pre);if(hit){const mark=pre.querySelector('mark');if(mark)requestAnimationFrame(()=>mark.scrollIntoView({block:'center'}))}
  return true;
}
if(typeof module!=='undefined'&&module.exports)module.exports={rdJson,rdJsonLines,rdPath,rdTidy,rdFindIn,rdFoldEnds,rdWhere};
