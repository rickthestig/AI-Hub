/* The HTML people write in Markdown (hub 1.306.0; docs/easier-to-read.md). A README often starts with a centred picture, a row of links and a part that opens:
   <p align="center">, <img width>, <details>, a small <table>, <br>, <kbd>. They showed as code. A few tags are read here and become the same plain
   objects as Markdown (static/js/markdown.js), so nothing of the file ever reaches innerHTML: a tag gives at most an alignment, a width, an address that goes
   through mdTarget like any other link, and whether a part starts open. Every other attribute is dropped, every other tag stays the text it is, and so does a
   tag that is never closed. Comments are not shown. Every top-level name starts with mh. Loaded before markdown.js. */
const MH_TAGS='a|b|strong|i|em|u|ins|s|del|strike|sub|sup|kbd|samp|code|small|span|center|summary',MH_KINDS={b:'strong',strong:'strong',i:'em',em:'em',u:'u',ins:'u',s:'del',del:'del',strike:'del',sub:'sub',sup:'sup',kbd:'kbd',small:'small',span:'span',center:'span',summary:'span'};
const MH_INLINE=['<!--[\\s\\S]*?-->',
  '<(br|img|wbr|source|\\/?picture|\\/?font)\\b([^<>]*)>',                                      // 21,22 a tag that holds nothing, or says nothing here
  '<('+MH_TAGS+')((?:\\s[^<>]*)?)>([\\s\\S]*?)<\\/\\23\\s*>',                                     // 23,24,25 a pair
  '&(amp|lt|gt|quot|apos|nbsp|copy|reg|trade|middot|bull|hellip|ndash|mdash|larr|rarr|times|check|#\\d{2,6}|#x[0-9a-fA-F]{2,5});'].join('|');   // 26
const MH_CHARS={amp:'&',lt:'<',gt:'>',quot:'"',apos:"'",nbsp:'\u00a0',copy:'©',reg:'®',trade:'™',middot:'·',bull:'•',hellip:'…',ndash:'–',mdash:'—',larr:'←',rarr:'→',times:'×',check:'✓'};
const MH_OPEN=/^ {0,3}<(p|div|center|h[1-6]|details|table)(\s[^<>]*)?>/i,MH_START=/^ {0,3}<(?:\/?(?:p|div|center|h[1-6]|details|table)(?:\s[^<>]*)?>|!--|hr\s*\/?>)/i,MH_SHUT=/^ {0,3}<\/(?:p|div|center|h[1-6]|details|table)\s*>[ ]*$/i,MH_LINES=3000,MH_MISSES=40;
function mhStarts(line){return line.includes('<')&&MH_START.test(line)}
/** The value of an attribute, or ''. The first of that name counts, and words inside another attribute's quotes are not one. */
function mhAttr(attrs,name){
  for(const m of (attrs||'').matchAll(/([^\s"'>/=]+)(?:\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s"'>]+)))?|"[^"]*"|'[^']*'/g))if(m[1]&&m[1].toLowerCase()===name)return mhText(m[2]??m[3]??m[4]??'').trim();
  return'';
}
function mhHas(attrs,name){return !!attrs&&attrs.replace(/"[^"]*"|'[^']*'/g,'""').toLowerCase().split(/[\s=]+/).includes(name)}
/** The lines of a cell or a heading as one. */
function mhOne(s){return s.split('\n').map(x=>x.trim()).filter(Boolean).join(' ')}
function mhAlign(attrs){const a=mhAttr(attrs,'align').toLowerCase();return a==='center'||a==='right'?a:''}
function mhWidth(attrs){const m=/^(\d{1,4})(%|px)?$/.exec(mhAttr(attrs,'width'));return m&&+m[1]?(m[2]==='%'?Math.min(100,+m[1])+'%':+m[1]+'px'):''}
function mhChar(name){
  if(name[0]!=='#')return MH_CHARS[name]||'&'+name+';';
  const n=name[1]==='x'?parseInt(name.slice(2),16):+name.slice(1);return n<32||n>0x10ffff||n>=0xd800&&n<0xe000?'':String.fromCodePoint(n);
}
function mhText(s){return s.includes('&')?s.replace(/&(#\d{2,6}|#x[0-9a-fA-F]{2,5}|[a-z]{2,6});/g,(m,n)=>n[0]==='#'||MH_CHARS[n]?mhChar(n):m):s}
/** What a match of MH_INLINE becomes in the row of an inline text. */
function mhSpan(m,depth){
  if(m[26])return mhChar(m[26]);
  if(m[21]){
    if(m[21]==='br')return{t:'br'};
    if(m[21]!=='img')return'';
    const src=mhAttr(m[22],'src'),w=mhWidth(m[22]);return src?{t:'img',alt:mhAttr(m[22],'alt'),src,title:mhAttr(m[22],'title'),...(w?{width:w}:{})}:'';
  }
  const tag=m[23];if(!tag)return'';   // a comment
  if(tag==='code'||tag==='samp')return{t:'code',text:mhText(m[25].replace(/<[^<>]*>/g,'')).replace(/\s+/g,' ')};
  const kids=mdInline(tag==='a'?m[25].trim():m[25],depth+1);
  if(tag!=='a')return{t:MH_KINDS[tag],kids};
  const href=mhAttr(m[24],'href'),name=mhAttr(m[24],'id')||mhAttr(m[24],'name');
  return href?{t:'a',href,title:mhAttr(m[24],'title'),kids}:{t:'span',kids,...(name?{anchor:name.toLowerCase()}:{})};
}
/** Lines without the spaces they all start with (all: without any). */
function mhLeft(lines,all){
  if(all)return lines.map(l=>l.replace(/^ +/,''));
  const n=Math.min(12,...lines.filter(l=>!mdBlank(l)).map(l=>/^ */.exec(l)[0].length));return n>0&&n<=12?lines.map(l=>l.slice(n)):lines;
}
/** Where the tag opened at the start of text is closed: [start of the closing tag, its end], or null. Tags in a fenced block or in `code` don't count. */
function mhClose(text,tag){
  const re=new RegExp('(^|\\n) {0,3}(`{3,}|~{3,})[\\s\\S]*?\\n {0,3}\\2[^\\n]*|`[^`\\n]*`|<(\\/?)'+tag+'(?:\\s[^<>]*)?>','gi');let n=0,m;
  while((m=re.exec(text))){if(m[3]===undefined)continue;n+=m[3]?-1:1;if(n<=0)return[m.index,re.lastIndex];if(n>MD_DEPTH)return null}
  return null;
}
/** An HTML table as a Markdown one, or null: no table in it, and only simple cells. */
function mhTable(inner){
  if(/<table\b/i.test(inner))return null;
  const rows=[];let head=null,align=[];
  for(const r of inner.matchAll(/<tr\b[^<>]*>([\s\S]*?)(?:<\/tr\s*>|(?=<tr\b)|$)/gi)){
    const cells=[...r[1].matchAll(/<(td|th)\b([^<>]*)>([\s\S]*?)(?:<\/\1\s*>|(?=<t[dh]\b)|$)/gi)].map(c=>({th:c[1].toLowerCase()==='th',align:mhAlign(c[2]),text:mhOne(c[3].replace(/<\/?(?:p|div)(?:\s[^<>]*)?>/gi,' '))}));
    if(!cells.length)continue;
    if(!rows.length&&!head){align=cells.map(c=>c.align);if(cells.every(c=>c.th)){head=cells.map(c=>c.text);continue}}
    rows.push(cells.map(c=>c.text));
  }
  if(!rows.length&&!head)return null;
  const n=Math.min(60,Math.max(head?head.length:0,...rows.map(r=>r.length))),wide=a=>Array.from({length:n},(_,i)=>a[i]||'');
  return{t:'table',head:wide(head||[]),align:wide(align),rows,...(head?{}:{bare:true})};
}
/** The HTML that starts at line i: {blocks, next}, or null when these lines are not one of ours. seen: what is kept while one text is read. */
function mhBlock(lines,i,depth,seen){
  const line=lines[i];
  if(!mhStarts(line))return null;
  if(/^ {0,3}<hr\s*\/?>[ ]*$/i.test(line))return{blocks:[{t:'hr'}],next:i+1};
  if(MH_SHUT.test(line))return{blocks:[],next:i+1};   // the end of something that was not opened: nothing to see
  const rest=(s,next)=>mdBlank(s)?{blocks:[],next}:{blocks:mdBlocks([s.trim()],depth+1),next};
  if(/^ {0,3}<!--/.test(line)){
    if(seen.comment!==undefined&&i>=seen.comment)return null;
    for(let j=i;j<lines.length;j++){const at=lines[j].indexOf('-->',j===i?line.indexOf('<!--')+4:0);if(at>=0)return rest(lines[j].slice(at+3),j+1)}
    seen.comment=i;return null;   // none below ends either
  }
  const m=MH_OPEN.exec(line);if(!m||(seen.miss||0)>=MH_MISSES)return null;
  const tag=m[1].toLowerCase(),part=n=>lines.slice(i,i+n).join('\n').replace(/^ +/,'');
  let text=part(30),at=mhClose(text,tag);   // most end soon; with code before the end, the rest is needed to tell where that code ends
  if(!at||/[`~]/.test(text.slice(0,at[1]))){text=part(MH_LINES);at=mhClose(text,tag)}
  if(!at){seen.miss=(seen.miss||0)+1;return null}
  const start=m[0].trimStart().length,inner=text.slice(start,at[0]),stop=text.indexOf('\n',at[1]),next=i+text.slice(0,stop<0?text.length:stop).split('\n').length,after=rest(text.slice(at[1],stop<0?text.length:stop),next),attrs=m[2]||'';
  const done=b=>({blocks:[...b,...after.blocks],next});
  if(tag==='table'){const t=mhTable(inner),cap=!/<\/caption/i.test(inner)?'':mhOne((/<caption\b[^<>]*>([\s\S]*?)<\/caption\s*>/i.exec(inner)||['',''])[1]);return t?done([...(cap?[{t:'p',text:cap}]:[]),t]):null}
  if(/^h[1-6]$/.test(tag)){const a=mhAlign(attrs),t=mhOne(inner);return done(t?[{t:'h',level:+tag[1],text:t,...(a?{align:a}:{})}]:[])}
  if(tag==='details'){   // its summary is what it begins with: one further down may be an example in a code block
    const s=/^\s*(?:<!--(?:(?!-->)[\s\S])*-->\s*)*<summary(?:\s[^<>]*)?>([\s\S]*?)<\/summary\s*>/i.exec(inner),body=s?inner.slice(0,s.index)+inner.slice(s.index+s[0].length):inner;
    return done([{t:'more',text:s?s[1].replace(/<\/?(?:h[1-6]|p|div)(?:\s[^<>]*)?>/gi,' ').replace(/\s+/g,' ').trim():'',open:mhHas(attrs,'open'),kids:mdBlocks(mhLeft(body.split('\n')),depth+1)}]);
  }
  const kids=mdBlocks(mhLeft(inner.split('\n'),tag!=='div'),depth+1),a=tag==='center'?'center':mhAlign(attrs);
  return done(a&&kids.length?[{t:'box',align:a,kids}]:kids);
}
/** A part that opens, or parts that stand in the middle. */
function mhBuild(b,ctx){
  if(b.t==='more'){const n=el('details',undefined,'md-more'),s=el('summary');n.open=b.open;mdSpans(s,mdInline(b.text||'More'),ctx);n.append(s);for(const k of b.kids)n.append(mdBlock(k,ctx));return n}
  const n=el('div',undefined,'md-box');n.style.textAlign=b.align;for(const k of b.kids)n.append(mdBlock(k,ctx));return n;
}
if(typeof module!=='undefined'&&module.exports)module.exports={MH_INLINE,mhStarts,mhBlock,mhSpan,mhBuild};
