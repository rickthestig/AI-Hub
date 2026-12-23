/* Markdown previews (hub 1.103.0). A .md file in a project is untrusted, so it is never handed to innerHTML: mdParse() turns the text into a
   small tree of plain objects, and mdBuild() makes DOM nodes from it with createElement and text nodes only. Raw HTML in the file stays text.
   Links open only for http, https and mailto (in a new tab, without a referrer); a relative link to a file of the same project opens that file
   in the hub; #anchors scroll to the heading. Images show only from the same project (read through read_file, as data: URLs of the
   IMAGE_TYPES allowlist in files.js) or from a data: URL of a plain bitmap type; other images become links. The Rendered and Source buttons
   switch between this view and the highlighted source; the choice is kept in this browser. mdParse has no DOM, so
   portal_tests/markdown_test.js runs it in node. */
const MD_MAX=400000,MD_DEPTH=12,MD_INLINE_MAX=20000;
function mdIs(path){return /\.(md|markdown|mdown|mkd)$/i.test(path)}
/* ---- Parser: text -> blocks ---- */
function mdParse(text){
  let lines=String(text).replace(/\r\n?/g,'\n').replace(/\t/g,'    ').split('\n');
  const out=[];
  if(lines[0]==='---'){
    const end=lines.indexOf('---',1);const end2=end<0?lines.indexOf('...',1):end;
    if(end2>0&&end2<200){out.push({t:'front',text:lines.slice(1,end2).join('\n')});lines=lines.slice(end2+1)}
  }
  out.push(...mdBlocks(lines,0));
  return out;
}
const MD_FENCE=/^ {0,3}(`{3,}|~{3,})\s*([^`\s]*)[^`]*$/,MD_HR=/^ {0,3}([-*_])(?:[ ]*\1){2,}[ ]*$/,MD_ATX=/^ {0,3}(#{1,6})(?:[ ]+(.*?))?(?:[ ]+#+)?[ ]*$/,
  MD_ITEM=/^( {0,12})([-*+]|\d{1,9}[.)])( +|$)(.*)$/,MD_QUOTE=/^ {0,3}> ?(.*)$/,MD_TSEP=/^ {0,3}\|?[ ]*:?-+:?[ ]*(\|[ ]*:?-+:?[ ]*)*\|?[ ]*$/;
function mdBlank(s){return !s||!s.trim()}
function mdStarts(line){return MD_FENCE.test(line)||MD_HR.test(line)||MD_ATX.test(line)||MD_QUOTE.test(line)||MD_ITEM.test(line)&&!/^ {4}/.test(line)}
function mdCells(line){
  let s=line.trim();if(s.startsWith('|'))s=s.slice(1);if(s.endsWith('|')&&!s.endsWith('\\|'))s=s.slice(0,-1);
  const cells=[];let cur='';
  for(let i=0;i<s.length;i++){
    if(s[i]==='\\'&&s[i+1]==='|'){cur+='|';i++;continue}
    if(s[i]==='|'){cells.push(cur.trim());cur='';continue}
    cur+=s[i];
  }
  cells.push(cur.trim());return cells;
}
function mdBlocks(lines,depth){
  const out=[];let i=0;
  if(depth>MD_DEPTH)return[{t:'p',text:lines.join('\n')}];
  while(i<lines.length){
    const line=lines[i];
    if(mdBlank(line)){i++;continue}
    let m;
    if((m=MD_FENCE.exec(line))){
      const fence=m[1],body=[];i++;
      while(i<lines.length&&!new RegExp('^ {0,3}'+fence[0]+'{'+fence.length+',}[ ]*$').test(lines[i]))body.push(lines[i++]);
      i++;out.push({t:'code',lang:m[2].toLowerCase(),text:body.join('\n')});continue;
    }
    if((m=MD_ATX.exec(line))){out.push({t:'h',level:m[1].length,text:m[2]||''});i++;continue}
    if(MD_HR.test(line)){out.push({t:'hr'});i++;continue}
    if(MD_QUOTE.test(line)){
      const body=[];
      while(i<lines.length&&!mdBlank(lines[i])){const q=MD_QUOTE.exec(lines[i]);body.push(q?q[1]:lines[i]);i++}
      out.push({t:'quote',kids:mdBlocks(body,depth+1)});continue;
    }
    if(/^ {4}/.test(line)){
      const body=[];
      while(i<lines.length&&(/^ {4}/.test(lines[i])||mdBlank(lines[i])&&i+1<lines.length&&/^ {4}/.test(lines[i+1]))){body.push(lines[i].slice(4));i++}
      out.push({t:'code',lang:'',text:body.join('\n')});continue;
    }
    if((m=MD_ITEM.exec(line))){const r=mdList(lines,i,depth);out.push(r.block);i=r.next;continue}
    if(line.includes('|')&&i+1<lines.length&&MD_TSEP.test(lines[i+1])&&lines[i+1].includes('-')){
      const head=mdCells(line),align=mdCells(lines[i+1]).map(c=>/^:-+:$/.test(c)?'center':/-+:$/.test(c)?'right':/^:/.test(c)?'left':'');
      const rows=[];i+=2;
      while(i<lines.length&&!mdBlank(lines[i])&&lines[i].includes('|')&&!mdStarts(lines[i]))rows.push(mdCells(lines[i++]));
      out.push({t:'table',head,align,rows});continue;
    }
    const para=[line];i++;
    while(i<lines.length&&!mdBlank(lines[i])){
      const l=lines[i];
      if(/^ {0,3}=+[ ]*$/.test(l)){out.push({t:'h',level:1,text:para.join(' ').trim()});para.length=0;i++;break}
      if(/^ {0,3}-+[ ]*$/.test(l)){out.push({t:'h',level:2,text:para.join(' ').trim()});para.length=0;i++;break}
      if(mdStarts(l)&&!(MD_ITEM.exec(l)&&/^\d/.test(MD_ITEM.exec(l)[2])&&!/^1[.)]/.test(MD_ITEM.exec(l)[2])))break;
      para.push(l);i++;
    }
    if(para.length)out.push({t:'p',text:para.map(s=>s.replace(/^ +/,'')).join('\n')});
  }
  return out;
}
function mdList(lines,start,depth){
  const first=MD_ITEM.exec(lines[start]);
  const indent=first[1].length,ordered=/\d/.test(first[2]),items=[];
  let i=start,loose=false,gap=false;
  while(i<lines.length){
    const m=MD_ITEM.exec(lines[i]);
    if(!m||m[1].length<indent||m[1].length>indent+1||/\d/.test(m[2])!==ordered)break;
    if(gap&&items.length)loose=true;gap=false;
    const pad=m[1].length+m[2].length+(m[4]?Math.min(m[3].length,4):1);
    const body=[m[4]];i++;
    while(i<lines.length){
      const l=lines[i];
      if(mdBlank(l)){
        let j=i;while(j<lines.length&&mdBlank(lines[j]))j++;
        if(j<lines.length&&/^ */.exec(lines[j])[0].length>=pad){for(;i<j;i++)body.push('');continue}
        gap=true;i=j;break;
      }
      const lead=/^ */.exec(l)[0].length;
      if(lead>=pad){body.push(l.slice(pad));i++;continue}
      const im=MD_ITEM.exec(l);
      if(im&&im[1].length<=indent+1)break;
      if(mdStarts(l))break;
      body.push(l.trim());i++;   // a lazy continuation of the item's paragraph
    }
    if(body.slice(0,-1).some((b,k)=>mdBlank(b)&&!mdBlank(body[k+1])))loose=true;
    let task=null;const tm=/^\[([ xX])\][ ]+/.exec(body[0]);
    if(tm){task=tm[1]!==' ';body[0]=body[0].slice(tm[0].length)}
    items.push({task,kids:mdBlocks(body,depth+1)});
    if(gap){let j=i;const nm=j<lines.length&&MD_ITEM.exec(lines[j]);if(!nm||nm[1].length!==indent||/\d/.test(nm[2])!==ordered)break}
  }
  const startNum=ordered?parseInt(first[2],10):1;
  return{block:{t:'list',ordered,start:startNum,loose,items},next:i};
}
/* ---- Inline: text -> spans ---- */
const MD_INLINE=new RegExp([
  '\\\\([!-/:-@\\[-`{-~])',                                                  // 1 escape
  '(`+)([^`]|[^`][\\s\\S]*?[^`])\\2(?!`)',                                     // 2,3 code span
  '!\\[([^\\]]*)\\]\\(\\s*<?((?:[^\\s()<>]|\\([^\\s()<>]*\\))*)>?(?:\\s+"([^"]*)")?\\s*\\)',             // 4,5,6 image
  '\\[((?:[^\\[\\]]|\\[[^\\]]*\\])*)\\]\\(\\s*<?((?:[^\\s()<>]|\\([^\\s()<>]*\\))*)>?(?:\\s+"([^"]*)")?\\s*\\)', // 7,8,9 link
  '<((?:https?:\\/\\/|mailto:)[^\\s<>]+)>',                                     // 10 autolink
  '(\\*\\*|__)(?=\\S)([\\s\\S]*?\\S)\\11',                                       // 11,12 strong
  '(\\*|_)(?=[^\\s*_])([\\s\\S]*?[^\\s])\\13',                                   // 13,14 emphasis
  '~~(?=\\S)([\\s\\S]*?\\S)~~',                                                // 15 strike
  '(https?:\\/\\/[^\\s<>()]*[^\\s<>().,:;!?"\'\\]])',                           // 16 bare link
  '( {2,}|\\\\)\\n'                                                          // 17 hard break
].join('|'),'g');
function mdInline(text,depth=0){
  const out=[];let last=0;const s=String(text);
  if(depth>MD_DEPTH||s.length>MD_INLINE_MAX)return[s];   // a huge paragraph stays plain: some patterns cost time that grows with its square
  const push=x=>{if(typeof x==='string'&&typeof out[out.length-1]==='string')out[out.length-1]+=x;else out.push(x)};
  const re=new RegExp(MD_INLINE.source,'g');let m;   // its own copy: the nested calls below would move a shared lastIndex
  while((m=re.exec(s))){
    const before=s[m.index-1]||'';
    if(m[13]==='_'&&/\w/.test(before)||m[11]==='__'&&/\w/.test(before)||m[13]==='_'&&/\w/.test(s[m.index+m[0].length]||'')){
      re.lastIndex=m.index+1;continue;
    }
    if(m[16]&&/[\w/]/.test(before)){re.lastIndex=m.index+m[0].length;continue}
    push(s.slice(last,m.index));last=m.index+m[0].length;
    if(m[1]!==undefined)push(m[1]);
    else if(m[2])push({t:'code',text:m[3].replace(/^ (.*) $/s,'$1').replace(/\n/g,' ')});
    else if(m[5]!==undefined)push({t:'img',alt:m[4],src:m[5],title:m[6]||''});
    else if(m[8]!==undefined)push({t:'a',href:m[8],title:m[9]||'',kids:mdInline(m[7],depth+1)});
    else if(m[10])push({t:'a',href:m[10],title:'',kids:[m[10].replace(/^mailto:/,'')]});
    else if(m[12])push({t:'strong',kids:mdInline(m[12],depth+1)});
    else if(m[14])push({t:'em',kids:mdInline(m[14],depth+1)});
    else if(m[15])push({t:'del',kids:mdInline(m[15],depth+1)});
    else if(m[16])push({t:'a',href:m[16],title:'',kids:[m[16]]});
    else if(m[17])push({t:'br'});
  }
  push(s.slice(last));
  return out.filter(x=>x!=='');
}
function mdPlain(spans){return spans.map(x=>typeof x==='string'?x:x.kids?mdPlain(x.kids):x.text||x.alt||'').join('')}
function mdSlug(text){return mdPlain(mdInline(text)).trim().toLowerCase().replace(/[^\p{L}\p{N}\s_-]/gu,'').replace(/\s/g,'-')}
/* Where a link in a file points: 'anchor', 'web' (http, https, mailto), 'file' (a path in the same project, resolved), 'data' or 'none'. */
function mdTarget(href,from){
  const h=String(href||'').trim();
  if(!h)return{kind:'none'};
  if(h.startsWith('#'))return{kind:'anchor',anchor:decodeURIComponent(h.slice(1)).toLowerCase()};
  if(/^(https?:\/\/|mailto:)/i.test(h))return{kind:'web',href:h};
  if(/^data:image\/(png|jpeg|gif|webp);base64,[A-Za-z0-9+/=]+$/i.test(h))return{kind:'data',href:h};
  if(/^[a-z][a-z0-9+.-]*:/i.test(h)||h.startsWith('//'))return{kind:'none'};
  let path=h.split('#')[0].split('?')[0],anchor=h.includes('#')?h.slice(h.indexOf('#')+1).toLowerCase():'';
  try{path=decodeURIComponent(path)}catch{}
  const parts=path.startsWith('/')?[]:String(from||'').split('/').slice(0,-1);
  for(const p of path.split('/')){if(!p||p==='.')continue;if(p==='..'){if(!parts.length)return{kind:'none'};parts.pop()}else parts.push(p)}
  return parts.length?{kind:'file',path:parts.join('/'),anchor}:{kind:'none'};
}
/* ---- DOM builder ---- */
function mdBuild(blocks,ctx){
  const root=el('div',undefined,'md-body');ctx.slugs=new Map();ctx.root=root;
  for(const b of blocks)root.append(mdBlock(b,ctx,true));
  return root;
}
/* 1.258.1: a project's own page inside a panel (the Overview): rendered, without the hub's marker lines (<!-- aihub:start -->). */
function mdInto(box,text){
  const t=String(text||'').replace(/^[ \t]*<!-- \/?aihub:[^\n]*?-->[ \t]*(\n|$)/gm,'');
  try{box.replaceChildren(mdBuild(mdParse(t),{has:()=>false}))}catch(e){box.textContent=t}
}
function mdBlock(b,ctx,top){
  switch(b.t){
    case 'front':{const n=el('pre',b.text,'md-front');n.title='Front matter';return n}
    case 'h':{
      const n=el('h'+Math.min(6,b.level+1));mdSpans(n,mdInline(b.text),ctx);
      let slug=mdSlug(b.text)||'section';const seen=ctx.slugs.get(slug)||0;ctx.slugs.set(slug,seen+1);if(seen)slug+='-'+seen;
      n.dataset.anchor=slug;n.className='md-h md-h'+b.level;return n;
    }
    case 'hr':return el('hr');
    case 'code':{
      const pre=el('pre',undefined,'preview-text md-code');
      const ext={javascript:'js',typescript:'ts',python:'py',shell:'sh',bash:'sh',zsh:'sh',console:'sh',powershell:'ps1',ps:'ps1',yml:'yaml',html:'html',xml:'xml'}[b.lang]||b.lang;
      if(typeof codeInto==='function'&&ext)codeInto(pre,'snippet.'+ext,b.text);else pre.textContent=b.text;
      return pre;
    }
    case 'quote':{const n=el('blockquote');for(const k of b.kids)n.append(mdBlock(k,ctx));return n}
    case 'list':{
      const n=el(b.ordered?'ol':'ul');if(b.ordered&&b.start!==1)n.start=b.start;
      for(const it of b.items){
        const li=el('li');
        if(it.task!==null){const c=el('input');c.type='checkbox';c.checked=it.task;c.disabled=true;li.className='md-task';li.append(c,' ')}
        for(const k of it.kids){
          if(!b.loose&&k.t==='p'){const span=el('span');mdSpans(span,mdInline(k.text),ctx);li.append(span)}
          else li.append(mdBlock(k,ctx));
        }
        n.append(li);
      }
      return n;
    }
    case 'table':{
      const wrap=el('div',undefined,'md-table'),t=el('table'),head=el('thead'),hr=el('tr'),body=el('tbody');
      const cell=(tag,text,k)=>{const c=el(tag);if(b.align[k])c.style.textAlign=b.align[k];mdSpans(c,mdInline(text||''),ctx);return c};
      b.head.forEach((h,k)=>hr.append(cell('th',h,k)));head.append(hr);
      for(const r of b.rows){const tr=el('tr');b.head.forEach((_,k)=>tr.append(cell('td',r[k],k)));body.append(tr)}
      t.append(head,body);wrap.append(t);return wrap;
    }
    default:{const p=el('p');mdSpans(p,mdInline(b.text),ctx);return p}
  }
}
function mdSpans(parent,spans,ctx){
  for(const s of spans){
    if(typeof s==='string'){parent.append(s);continue}
    if(s.t==='br'){parent.append(el('br'));continue}
    if(s.t==='code'){parent.append(el('code',s.text,'md-inline-code'));continue}
    if(s.t==='strong'||s.t==='em'||s.t==='del'){const n=el(s.t);mdSpans(n,s.kids,ctx);parent.append(n);continue}
    if(s.t==='img'){parent.append(mdImage(s,ctx));continue}
    if(s.t==='a'){parent.append(mdLink(s,ctx));continue}
  }
}
function mdLink(s,ctx){
  const to=mdTarget(s.href,ctx.path);
  if(to.kind==='web'){
    const a=el('a');a.href=to.href;a.target='_blank';a.rel='noopener noreferrer';a.referrerPolicy='no-referrer';
    a.title=s.title||to.href;mdSpans(a,s.kids,ctx);return a;
  }
  if(to.kind==='anchor'||to.kind==='file'&&to.path===ctx.path){
    const b=el('button',undefined,'md-link');b.type='button';mdSpans(b,s.kids,ctx);
    b.onclick=()=>mdScrollTo(ctx.root,to.anchor);return b;
  }
  if(to.kind==='file'&&ctx.has&&ctx.has(to.path)){
    const b=el('button',undefined,'md-link');b.type='button';b.title='Open '+to.path;mdSpans(b,s.kids,ctx);
    b.onclick=run(()=>ctx.open(to.path,to.anchor));return b;   // the heading too (hub 1.225.0: the guides in Help open at it)
  }
  const span=el('span',undefined,'md-deadlink');span.title=to.kind==='file'?'Not in this revision: '+to.path:'Link not opened here: '+s.href;
  mdSpans(span,s.kids,ctx);return span;
}
function mdImage(s,ctx){
  const to=mdTarget(s.src,ctx.path);
  const img=()=>{const i=el('img',undefined,'md-img');i.alt=s.alt;i.title=s.title||s.alt;i.decoding='async';i.loading='lazy';return i};
  if(to.kind==='data'){const i=img();i.src=to.href;return i}
  const type=to.kind==='file'&&typeof IMAGE_TYPES!=='undefined'&&IMAGE_TYPES[fileExt(to.path)];
  if(type&&ctx.has&&ctx.has(to.path)&&ctx.image){
    const i=img();i.classList.add('loading');
    ctx.image(to.path).then(url=>{if(url){i.src=url;i.classList.remove('loading')}else i.replaceWith(mdImageLink(s,to,ctx))},()=>i.replaceWith(mdImageLink(s,to,ctx)));
    return i;
  }
  return mdImageLink(s,to,ctx);
}
function mdImageLink(s,to,ctx){
  return mdLink({href:s.src,title:s.title||'Image: '+(s.alt||s.src),kids:['🖼 '+(s.alt||'image')]},ctx);
}
function mdScrollTo(root,anchor){
  if(!anchor){root.scrollIntoView?.({block:'start'});return}
  const want=anchor.replace(/[^\p{L}\p{N}_-]/gu,'');
  const h=[...root.querySelectorAll('[data-anchor]')].find(n=>n.dataset.anchor===anchor||n.dataset.anchor===want);
  if(h)h.scrollIntoView({block:'start',behavior:motionOK()?'smooth':'auto'});
}
/* ---- The preview: Rendered or Source, used by renderPreview() in files.js for Markdown files ---- */
const MD_VIEW_KEY='aihub.md.view';
function mdManifest(file){
  if(current&&current.id===file.project_id&&current.selected_revision===file.revision)return{manifest:current.manifest,sizes:fileInfo.sizes,parts:fileInfo.parts};
  return typeof fxCached==='function'?fxCached(file.project_id,file.revision):null;
}
function mdPreview(box,file,text,words=[]){
  const info=mdManifest(file);
  const fileAt=path=>({project_id:file.project_id,revision:file.revision,path,hash:info.manifest[path],size:info.sizes?info.sizes[path]:undefined,parts:!!(info.parts&&info.parts.has(path))});
  const ctx={
    path:file.path,
    has:path=>!!(info&&info.manifest[path]),
    open:async path=>{
      if(box.id==='file-pane-body'&&info&&current&&current.id===file.project_id){
        const row=[...$('files').querySelectorAll('.file')].find(x=>x.dataset.path===path);
        if(typeof fxProjectMark==='function')fxProjectMark(path);
        return selectFile(path,row);
      }
      if(typeof box._open==='function')return box._open(path);
      return openFileDialog(fileAt(path));
    },
    image:async path=>{
      const f=fileAt(path);
      if(f.parts||f.size!=null&&f.size>PREVIEW_IMAGE_MAX)return null;
      const r=await api('read_file',{project_id:file.project_id,path,revision:file.revision,include_text:false});
      return r.content_base64?`data:${IMAGE_TYPES[fileExt(path)]};base64,${r.content_base64}`:null;
    }
  };
  const bar=el('div',undefined,'md-bar'),body=el('div',undefined,'md-view');
  const rendered=el('button','Rendered','chip sm'),source=el('button','Source','chip sm');
  rendered.type=source.type='button';bar.setAttribute('role','group');bar.setAttribute('aria-label','Markdown view');
  bar.append(rendered,source);
  const big=text.length>MD_MAX;
  let mode=big?'source':(localStorage.getItem(MD_VIEW_KEY)||'rendered');
  function show(next,save){
    mode=next;if(save&&!big)try{localStorage.setItem(MD_VIEW_KEY,next)}catch{}
    rendered.setAttribute('aria-pressed',String(mode==='rendered'));source.setAttribute('aria-pressed',String(mode==='source'));
    if(mode==='rendered'){
      let node;
      try{node=mdBuild(mdParse(text),ctx)}catch(err){node=el('p','This file could not be rendered: '+err.message,'muted')}
      body.replaceChildren(node);
    }else{const pre=el('pre',undefined,'preview-text');codeInto(pre,file.path,text);body.replaceChildren(pre)}
    const hit=markWords(body,words);if(hit)requestAnimationFrame(()=>hit.scrollIntoView({block:'center'}));
  }
  rendered.disabled=big;if(big)rendered.title='Too long to render here: showing the source.';
  rendered.onclick=()=>show('rendered',true);source.onclick=()=>show('source',true);
  box.replaceChildren(bar,body);show(mode,false);
}
if(typeof module!=='undefined'&&module.exports)module.exports={mdParse,mdInline,mdTarget,mdSlug,mdIs};
