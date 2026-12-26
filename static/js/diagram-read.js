/* Diagrams in Markdown (hub 1.303.0, docs/diagrams.md): the text of a ```mermaid block as a small tree. No page in it: portal_tests/diagram_read_test.js runs
   it in node. static/js/diagram-lay.js gives every part its place, static/js/diagram-draw.js puts it on the page.
   - dgRead(text) gives {kind, what, title, ...}, or throws one sentence that names the line. There is never half a diagram: a line that says something
     about the picture and cannot be read stops it, and the page shows the text instead.
   - It is forgiving where agents are loose: brackets and quotes inside words, -> for -->, words with <br/>, semicolons, comments, front matter.
   - What would act (click, links, callbacks), themes and pictures are left out. Colours become one of eight tints of the hub's own theme (dgTone).
   Every top-level name in the three scripts starts with dg or DG. */
const DG_TEXT=60000,DG_LINE=5000,DG_BOXES=300,DG_LINES=600,DG_WORDS=600;
const DG_KINDS={graph:'flow',flowchart:'flow','flowchart-elk':'flow',sequencediagram:'seq',statediagram:'state','statediagram-v2':'state',classdiagram:'class','classdiagram-v2':'class',erdiagram:'er',pie:'pie',gantt:'gantt',mindmap:'mind',timeline:'time'};
const DG_OTHERS={gitgraph:'Git graphs',journey:'User journeys',quadrantchart:'Quadrant charts',requirementdiagram:'Requirement diagrams',sankey:'Sankey diagrams',xychart:'XY charts',block:'Block diagrams',packet:'Packet diagrams',architecture:'Architecture diagrams',kanban:'Kanban boards',
  radar:'Radar charts',treemap:'Tree maps',zenuml:'ZenUML diagrams',c4context:'C4 diagrams',c4container:'C4 diagrams',c4component:'C4 diagrams',c4dynamic:'C4 diagrams',c4deployment:'C4 diagrams',info:'Info diagrams'};
function dgStop(why,line){const e=Error((line?`Line ${line}: `:'')+why);e.dg=true;throw e}
function dgCut(s,n){const c=[...String(s)];return c.length>n?c.slice(0,n-1).join('')+'…':String(s)}
function dgOdd(s,line){dgStop(`"${dgCut(String(s).trim().replace(/\s+/g,' '),60)}" could not be read.`,line)}
/* ---- words ---- */
const DG_TAG=/<\/?(?:b|i|u|s|em|strong|small|big|sub|sup|span|div|p|font|code|center|tt|mark|a|img|ul|ol|li|h[1-6])(?:\s[^<>]*)?\/?>/gi;
/** A label as a person reads it: no quotes, tags or icon names, line breaks as real ones. */
function dgWords(s){
  let t=String(s??'').trim();
  const q=/^"([\s\S]*)"$/.exec(t);if(q)t=q[1].trim();
  const m=/^`([\s\S]*)`$/.exec(t);if(m)t=m[1].replace(/(\*\*|__)(?=\S)([\s\S]*?\S)\1/g,'$2').replace(/(^|\s)[*_](?=\S)([^*_\n]*\S)[*_](?=\s|$)/g,'$1$2').trim();
  t=t.replace(/<br\s*\/?\s*>/gi,'\n').replace(/\\n/g,'\n').replace(DG_TAG,'').replace(/(^|\s)fa[bklrs]?:fa-[\w-]+/g,'$1');
  t=t.replace(/#(\d{1,7});/g,(x,n)=>+n>31&&+n<0x110000&&!(+n>=0xD800&&+n<0xE000)?String.fromCodePoint(+n):x)
    .replace(/&#(\d{1,7});/g,(x,n)=>+n>31&&+n<0x110000&&!(+n>=0xD800&&+n<0xE000)?String.fromCodePoint(+n):x)
    .replace(/[#&](quot|amp|lt|gt|nbsp|apos|semi|colon|num);/g,(x,n)=>({quot:'"',amp:'&',lt:'<',gt:'>',nbsp:' ',apos:"'",semi:';',colon:':',num:'#'})[n]);
  t=t.split('\n').map(l=>l.replace(/\s+/g,' ').trim()).join('\n').replace(/^\n+|\n+$/g,'').replace(/\n{3,}/g,'\n\n');
  return dgCut(t,DG_WORDS);
}
/* ---- colours: a tint of the theme, never the colour itself, so the words on it stay readable in light, dark and every theme ---- */
const DG_NAMED={red:0,crimson:348,tomato:9,salmon:6,lightcoral:0,coral:16,darkred:0,firebrick:0,indianred:0,maroon:0,orange:39,darkorange:33,orangered:16,gold:51,yellow:60,lightyellow:60,khaki:54,beige:60,wheat:39,moccasin:38,peachpuff:28,bisque:33,green:120,lightgreen:120,darkgreen:120,lime:120,limegreen:120,
  seagreen:146,mediumseagreen:147,forestgreen:120,palegreen:120,springgreen:150,olive:60,teal:180,cyan:180,aqua:180,lightcyan:180,turquoise:174,aquamarine:160,blue:240,lightblue:195,skyblue:197,lightskyblue:203,steelblue:207,dodgerblue:210,royalblue:225,navy:240,darkblue:240,cornflowerblue:219,aliceblue:208,
  powderblue:187,purple:300,violet:300,indigo:275,lavender:240,plum:300,orchid:302,mediumpurple:260,blueviolet:271,thistle:300,magenta:300,fuchsia:300,pink:350,lightpink:351,hotpink:330,deeppink:328};
function dgTone(c){
  let s=String(c||'').trim().toLowerCase(),h=null,m;
  if(Object.hasOwn(DG_NAMED,s))h=DG_NAMED[s];
  else if((m=/^#([0-9a-f]{3,8})$/.exec(s))||(m=/^rgba?\(([^)]*)\)$/.exec(s))){
    const x=m[1],rgb=s[0]==='#'?(x.length<6?[...x.slice(0,3)].map(y=>parseInt(y+y,16)):[0,2,4].map(i=>parseInt(x.slice(i,i+2),16))):x.split(/[\s,/]+/).slice(0,3).map(Number);
    if(rgb.length<3||rgb.some(v=>!isFinite(v)))return '';
    const [r,g,b]=rgb,hi=Math.max(r,g,b),lo=Math.min(r,g,b),d=hi-lo;if(d<14)return '';   // grey, white, black: the plain box
    h=hi===r?((g-b)/d+6)%6:hi===g?(b-r)/d+2:(r-g)/d+4;h*=60;
  }else if((m=/^hsla?\(\s*(-?[\d.]+)(?:deg)?[\s,]+([\d.]+)/.exec(s))){if(+m[2]<8)return '';h=((+m[1])%360+360)%360}
  if(h===null)return '';
  return h<12||h>=346?'red':h<44?'orange':h<70?'yellow':h<158?'green':h<192?'teal':h<248?'blue':h<292?'purple':'pink';
}
function dgStyleTone(css){const o={};for(const p of String(css||'').split(/[,;](?![^(]*\))/)){const m=/^\s*([\w-]+)\s*:\s*(.+?)\s*$/.exec(p);if(m)o[m[1].toLowerCase()]=m[2].replace(/\s*!important$/i,'')}return dgTone(o.fill||o['background-color']||o.background)||dgTone(o.stroke)}
/* ---- the text: front matter, directives and comments out, the kind found ---- */
function dgLines(text){
  let s=String(text??'').replace(/\r\n?/g,'\n');if(s.charCodeAt(0)===0xFEFF)s=s.slice(1);
  if(s.length>DG_TEXT)dgStop(`This diagram is longer than ${DG_TEXT.toLocaleString('en-US')} characters, too long to draw here.`);
  s=s.replace(/%%\{[\s\S]*?\}%%/g,m=>m.replace(/[^\n]/g,''));
  const lines=s.split('\n').map((t,i)=>({n:i+1,s:t.replace(/\t/g,'    ')}));let title='';
  let i=lines.findIndex(l=>l.s.trim());
  if(i>=0&&lines[i].s.trim()==='---'){
    const end=lines.findIndex((l,k)=>k>i&&l.s.trim()==='---');
    if(end>0){for(const l of lines.slice(i+1,end)){const m=/^\s*title\s*:\s*(.+)$/.exec(l.s);if(m)title=dgWords(m[1].trim().replace(/^'(.*)'$/,'$1'))}lines.splice(0,end+1)}
  }
  const long=lines.find(l=>l.s.length>DG_LINE);if(long)dgStop(`This line is longer than ${DG_LINE.toLocaleString('en-US')} characters, too long to read here.`,long.n);
  const out=[];let hidden=false;
  for(const l of lines){
    if(hidden){if(l.s.includes('}'))hidden=false;continue}
    if(/^\s*%%/.test(l.s)||!l.s.trim())continue;
    if(/^\s*accDescr\s*\{/.test(l.s)){hidden=!l.s.includes('}');continue}
    if(/^\s*acc(Title|Descr)\s*:/.test(l.s))continue;
    const at=l.s.search(/\s%%(?!\{)/);   // a comment after a line
    out.push(at>0&&(l.s.slice(0,at).split('"').length%2)?{n:l.n,s:l.s.slice(0,at)}:l);
  }
  return {lines:out,title};
}
function dgRead(text){
  const {lines,title}=dgLines(text);
  if(!lines.length)dgStop('This diagram is empty.');
  const first=lines[0],m=/^\s*([A-Za-z][\w-]*)\s*:?(.*)$/.exec(first.s),word=m?m[1].toLowerCase():'';
  const kind=Object.hasOwn(DG_KINDS,word)?DG_KINDS[word]:'';
  if(!kind){
    const other=Object.keys(DG_OTHERS).find(k=>word===k||word===k+'-beta');
    dgStop(other?`${DG_OTHERS[other]} are not drawn here yet.`:`"${dgCut(first.s.trim(),40)}" is not a kind of diagram the hub knows.`);
  }
  const d={flow:dgFlow,seq:dgSeq,state:dgState,class:dgClass,er:dgEr,pie:dgPie,gantt:dgGantt,mind:dgMind,time:dgTime}[kind](lines.slice(1),m[2],first.n);
  if(title&&!d.title)d.title=title;
  if(d.kind==='graph')dgSettle(d);
  return d;
}
/* ---- a graph under construction, shared by flowcharts, states, classes and entities ---- */
function dgGraph(what,dir){return {kind:'graph',what,title:'',dir:dir||'TB',nodes:[],groups:[],edges:[],by:new Map(),tones:new Map(),toned:[]}}
function dgDir(s){return {TB:'TB',TD:'TB',LR:'LR',RL:'RL',BT:'BT','>':'LR','<':'RL','^':'BT',V:'TB'}[String(s||'').trim().toUpperCase()]||''}
function dgNode(g,id,scope,o={}){
  let n=g.by.get(id);
  if(!n){n={id,text:null,shape:'rect',group:scope||null,tone:''};g.by.set(id,n);g.nodes.push(n);if(g.nodes.length>DG_BOXES)dgStop(`This diagram has more than ${DG_BOXES} boxes, too many to draw here.`)}
  else if(scope&&!n.group)n.group=scope;
  if(o.text!==undefined)n.text=o.text;if(o.shape)n.shape=o.shape;
  return n;
}
function dgEdge(g,from,to,o){g.edges.push({from,to,text:'',line:'solid',head:'arrow',tail:'',len:1,...o});if(g.edges.length>DG_LINES)dgStop(`This diagram has more than ${DG_LINES} arrows, too many to draw here.`)}
function dgGroup(g,id,title,scope,line){
  if(g.groups.length>=100)dgStop('This diagram has more than 100 groups, too many to draw here.');
  const was=g.groups.find(x=>x.id===id);if(was)id=id+' '+(g.groups.length+1);   // the same name again is a group of its own
  let deep=1,p=scope;while(p){deep++;const up=g.groups.find(x=>x.id===p);p=up&&up.parent}if(deep>12)dgStop('The groups are nested too deep to draw.',line);
  g.groups.push({id,title,parent:scope||null,dir:'',tone:''});return id;
}
/** After reading: a name that is a group's is the group; a group without anything in it is a box; words and colours are put where they belong. */
function dgSettle(g){
  const groups=new Map(g.groups.map(x=>[x.id,x]));
  for(const n of [...g.nodes])if(groups.has(n.id)){g.by.delete(n.id);g.nodes.splice(g.nodes.indexOf(n),1);if(n.text&&!groups.get(n.id).title)groups.get(n.id).title=n.text}
  for(let again=true;again;){again=false;for(const x of [...g.groups]){
    if(g.nodes.some(n=>n.group===x.id)||g.groups.some(y=>y.parent===x.id))continue;
    again=true;groups.delete(x.id);g.groups.splice(g.groups.indexOf(x),1);
    const n={id:x.id,text:x.title||x.id,shape:'rect',group:x.parent,tone:x.tone};g.by.set(n.id,n);g.nodes.push(n);
  }}
  for(const [id,name] of g.toned){const t=g.tones.has(name)?g.tones.get(name):'',n=g.by.get(id)||groups.get(id);if(t&&n)n.tone=t}
  for(const n of g.nodes)if(n.text===null||n.text==='')n.text=['start','end','fork','choice'].includes(n.shape)?'':n.id;
  const inside=(id,up)=>{let p=g.by.has(id)?g.by.get(id).group:(groups.get(id)||{}).parent;while(p){if(p===up)return true;p=(groups.get(p)||{}).parent}return false};
  for(const e of g.edges)for(const [a,b] of [[e.from,e.to],[e.to,e.from]])if(groups.has(a)&&(a===b||inside(b,a)))dgStop(`An arrow joins "${dgCut(groups.get(a).title||a,40)}" with something inside it.`,e.at);
  if(!g.nodes.length)dgStop('There is nothing in this diagram yet.');
  delete g.toned;delete g.tones;return g;
}
/* ---- flowchart ---- */
const DG_CLOSE={'[':']','(':')','{':'}'};
/** The end of the bracket that opens at s[i]: past nested ones and past quoted words that begin right after the opening. -1 when it never closes. */
function dgBracket(s,i){
  const open=s[i],shut=open==='>'?']':DG_CLOSE[open];let k=i+1;
  while(k<s.length&&'[({/\\'.includes(s[k]))k++;
  while(s[k]===' '||s[k]==='\n')k++;
  let from=i+1,deep=0;
  if(s[k]==='"'){const e=s.indexOf('"',k+1);if(e<0)return -1;from=e+1;for(const c of s.slice(i+1,k))if(c===open)deep++}   // the second half of [[ or ((
  for(k=from;k<s.length;k++){if(s[k]===open&&open!=='>')deep++;else if(s[k]===shut){if(!deep)return k;deep--}}
  return s.indexOf(shut,i+1);   // brackets that do not pair up in the words: the first one that closes
}
function dgShape(s,i,line){   // the shape at s[i]: {text, shape, end}
  const end=dgBracket(s,i);if(end<0)dgStop(`A bracket is opened and never closed: "${dgCut(s.slice(i).trim(),40)}".`,line);
  const c=s[i];let t=s.slice(i+1,end).trim(),shape='rect';
  const wraps=(a,b)=>t.length>1&&t[0]===a&&t.at(-1)===b&&dgBracket(t,0)===t.length-1;
  const peel=x=>{shape=x;t=t.slice(1,-1).trim()};
  if(c==='['){if(wraps('[',']'))peel('sub');else if(wraps('(',')'))peel('cyl');else{const m=/^([/\\])([\s\S]+)([/\\])$/.exec(t);if(m){shape=m[1]==='/'?(m[3]==='/'?'lean':'trap'):(m[3]==='\\'?'back':'trapflip');t=m[2].trim()}}}
  else if(c==='('){if(wraps('(',')')){peel('circle');if(wraps('(',')'))peel('dbl')}else if(wraps('[',']'))peel('stadium');else shape='round'}
  else if(c==='{'){if(wraps('{','}'))peel('hex');else shape='diamond'}
  else shape='flag';
  return {text:dgWords(t),shape,end:end+1};
}
const DG_NEW_SHAPES={rounded:'round',event:'round',stadium:'stadium',pill:'stadium',terminal:'stadium','fr-rect':'sub',subprocess:'sub',subroutine:'sub',framed:'sub',cyl:'cyl',cylinder:'cyl',database:'cyl',db:'cyl',circle:'circle',circ:'circle','sm-circ':'circle',start:'circle','dbl-circ':'dbl',stop:'dbl','framed-circle':'dbl',
  diam:'diamond',decision:'diamond',diamond:'diamond',question:'diamond',hex:'hex',hexagon:'hex',prepare:'hex','lean-r':'lean','in-out':'lean','lean-l':'back','out-in':'back','trap-b':'trap',priority:'trap','trap-t':'trapflip',manual:'trapflip',odd:'flag',doc:'note',document:'note',note:'note',comment:'note'};
const DG_ARROW=/^([<xo]?)(?:(--+)([>xo]?)|(==+)([>xo]?)|-(\.+)-([>xo]?)|(~{3,})())/;
/** The arrow at the start of s, with the words written in it: {line, head, tail, len, text, end}, or null. */
function dgArrow(s,line){
  const skip=/^\s*/.exec(s)[0].length;let t=s.slice(skip),m,at;
  const id=/^[\w-]+@(?=[<xo]?(--|==|-\.))/.exec(t);if(id){t=t.slice(id[0].length)}
  const base=skip+(id?id[0].length:0),heads={'>':'arrow',x:'cross',o:'circle','':'none'},tails={'<':'arrow',x:'cross',o:'circle','':''};
  if((m=/^(->|→|=>|–>|—>)(?!>)/.exec(t)))at={line:m[1]==='=>'?'thick':'solid',head:'arrow',tail:'',len:1,text:'',end:base+m[1].length};   // a slip that is easy to read
  if(!at&&!/^[<xo]?(--|==|-\.|~~~)/.test(t))return null;
  if(!at&&(m=DG_ARROW.exec(t))){
    let head=m[3]||m[5]||m[7]||m[9]||'',end=m[0].length;
    if((head==='x'||head==='o')&&/^[\p{L}\p{N}_]/u.test(t.slice(end))){head='';end--}   // A---order: an arrow and a name, not a circle
    const kind=m[8]?'none':m[2]?'solid':m[4]?'thick':'dotted',run=m[2]?m[2].length:m[4]?m[4].length:m[6]?m[6].length:0;
    if(head||kind==='none'||kind==='dotted'||run>2)at={line:kind,head:kind==='none'?'none':heads[head],tail:tails[m[1]],len:Math.max(1,Math.min(6,kind==='none'?1:kind==='dotted'?run:head?run-1:run-2)),text:'',end:base+end};
  }
  if(!at){   // -- words --> , == words ==> , -. words .->
    m=/^([<xo]?)(--|==|-\.)([\s\S]*)$/.exec(t);const rest=m[3],q=/^\s*"([^"]*)"\s*/.exec(rest),from=q?q[0].length:0;
    const close=(m[2]==='--'?/(--+)([>xo](?![\p{L}\p{N}_])|>)|-{3,}/u:m[2]==='=='?/(==+)([>xo](?![\p{L}\p{N}_])|>)|={3,}/u:/(\.+)-([>xo]?)/).exec(rest.slice(from));
    if(!close)dgOdd(s,line);
    at={line:m[2]==='--'?'solid':m[2]==='=='?'thick':'dotted',head:heads[close[2]||''],tail:tails[m[1]],len:Math.max(1,Math.min(6,m[2]==='-.'?close[1].length:close[1]?close[1].length-1:close[0].length-2)),text:dgWords(q?'"'+q[1]+'"':rest.slice(0,close.index)),
      end:base+m[1].length+2+from+close.index+close[0].length};
  }
  m=/^\s*\|\s*("[^"]*"|[^|]*)\s*\|/.exec(s.slice(at.end));if(m){at.text=dgWords(m[1]);at.end+=m[0].length}
  return at;
}
const DG_ID=/^(?:(?!--|==|-\.|~~~|->|[-–—]>|→|:::|@\{)[^\s[\](){}<>|&;"'`,→])+/;
function dgFlow(lines,rest,n0){
  const g=dgGraph('Flowchart','TB'),stack=[];rest=rest.replace(/^\s+/,'');
  const m=/^(TB|TD|LR|RL|BT|[<>^v])(?=[\s;]|$)\s*;?/i.exec(rest);if(m){g.dir=dgDir(m[1]);rest=rest.slice(m[0].length)}
  if(rest.trim()&&rest.trim()!==';')lines=[{n:n0,s:rest},...lines];
  // words in quotes may go on over several lines
  const joined=[];for(let i=0;i<lines.length;i++){
    let {n,s}=lines[i];const odd=t=>t.split('"').length%2===0;
    if(odd(s)){let t=s,k=i;while(++k<lines.length&&k<i+20){t+='\n'+lines[k].s;if(odd(lines[k].s))break}if(k<lines.length&&!odd(t)){s=t;i=k}}
    joined.push({n,s});
  }
  const scope=()=>stack.at(-1)||null;
  for(const {n,s:raw} of joined){
    let s=raw.trim();
    while(s){
      let w;
      if((w=/^subgraph\b\s*([^\n]*)/i.exec(s))){
        const t=w[1].replace(/;\s*$/,'').trim();let id=t,title='';const b=/^([^\s["(]+)\s*(?=[[(])/.exec(t);
        if(b&&t.length>b[0].length){const sh=dgShape(t,b[0].length,n);id=b[1];title=sh.text}
        else if(/^"/.test(t)||/^\[/.test(t)){title=dgWords(t.replace(/^\[([\s\S]*)\]$/,'$1'));id=title}
        else title=dgWords(t);
        stack.push(dgGroup(g,id||'group '+(g.groups.length+1),title,scope(),n));break;
      }
      if((w=/^end\s*(?:;|$)/i.exec(s))){if(!stack.length)dgStop('"end" closes a subgraph that was never opened.',n);stack.pop();s=s.slice(w[0].length).trim();continue}
      if((w=/^direction\s+(\w+)\s*;?/i.exec(s))&&dgDir(w[1])){const at=g.groups.find(x=>x.id===scope());if(at)at.dir=dgDir(w[1]);else g.dir=dgDir(w[1]);s=s.slice(w[0].length).trim();continue}
      if((w=/^(classDef|class|style|linkStyle|click|href|link|callback|title)\s+([^\n]*)$/.exec(s))&&!/^\s*(--|==|-\.|\[|\()/.test(w[2])){
        const cut=w[1]==='click'||w[1]==='href'?w[2]:w[2].replace(/;.*$/,'');
        if(w[1]==='title'){if(!g.title)g.title=dgWords(w[2]);break}
        const p=/^([^\s,]+(?:\s*,\s*[^\s,]+)*)\s+(.+)$/.exec(cut);
        if(p){const names=p[1].split(',').map(x=>x.trim());
          if(w[1]==='classDef')for(const x of names)g.tones.set(x,dgStyleTone(p[2]));
          else if(w[1]==='class')for(const x of names)g.toned.push([x,p[2].trim()]);
          else if(w[1]==='style')for(const x of names){g.tones.set('style '+x,dgStyleTone(p[2]));g.toned.push([x,'style '+x])}}
        break;
      }
      s=dgChain(g,s,n,scope());
    }
  }
  if(stack.length)dgStop(`${stack.length===1?'A subgraph is':stack.length+' subgraphs are'} opened and never closed with "end".`);
  return g;
}
/** One statement of a flowchart: boxes joined by arrows, with & between boxes. Gives what is left after a semicolon. */
function dgChain(g,s,line,scope){
  let i=0;const ws=()=>{while(i<s.length&&/\s/.test(s[i]))i++};
  const one=()=>{
    ws();let id='',m,o={};
    if((m=/^"([^"]+)"/.exec(s.slice(i)))){id=dgWords(m[1]);i+=m[0].length}   // a name in quotes, without a box round it
    else{m=DG_ID.exec(s.slice(i));if(!m)dgOdd(s.slice(i)||s,line);id=m[0];i+=id.length}
    if('[({>'.includes(s[i]||' ')){const sh=dgShape(s,i,line);o={text:sh.text,shape:sh.shape};i=sh.end}
    else if((m=/^\s+(?=[[({])/.exec(s.slice(i)))){const sh=dgShape(s,i+m[0].length,line);o={text:sh.text,shape:sh.shape};i=sh.end}   // A [words]
    if((m=/^@\{([^}]*)\}/.exec(s.slice(i)))){
      i+=m[0].length;const get=k=>{const v=new RegExp('(?:^|[,\\s])'+k+'\\s*:\\s*("[^"]*"|[^,\\n]+)').exec(m[1]);return v?dgWords(v[1]):undefined},l=get('label'),sh=get('shape');
      if(l===undefined&&sh===undefined&&/\banimat/.test(m[1]))return null;   // about an arrow, not a box
      if(l!==undefined)o.text=l;if(sh!==undefined)o.shape=DG_NEW_SHAPES[sh]||'rect';
    }
    while((m=/^:::([\w-]+)/.exec(s.slice(i)))){g.toned.push([id,m[1]]);i+=m[0].length}
    dgNode(g,id,scope,o);return id;
  };
  const several=()=>{const out=[];for(;;){const x=one();if(x)out.push(x);ws();if(s[i]!=='&')return out;i++}};
  let from=several();
  for(;;){
    ws();if(i>=s.length)return '';
    if(s[i]===';')return s.slice(i+1).trim();
    const a=dgArrow(s.slice(i),line);
    if(!a){if(/\n/.test(s.slice(0,i).match(/\s*$/)[0]))return s.slice(i);dgOdd(s.slice(i),line)}
    i+=a.end;ws();if(i>=s.length||s[i]===';')dgStop('An arrow leads nowhere.',line);
    const to=several();delete a.end;for(const f of from)for(const t of to)dgEdge(g,f,t,{...a,at:line});from=to;
  }
}
/* ---- states ---- */
function dgState(lines){
  const g=dgGraph('State diagram','TB'),stack=[],scope=()=>stack.at(-1)||null;let note=null;
  const star=side=>{const id=(scope()||'')+' '+side;dgNode(g,id,scope(),{text:'',shape:side});return id};
  const name=(s,n)=>{const m=/^("?)([^":]+?)\1(?::::([\w-]+))?$/.exec(s.trim());if(!m)dgOdd(s,n);if(m[3])g.toned.push([m[2],m[3]]);return m[2]};
  const remark=(to,text)=>{const id='note '+(g.nodes.length+1)+' '+to,at=g.by.get(to);dgNode(g,id,at?at.group:scope(),{text:dgWords(text),shape:'note'});dgEdge(g,id,to,{line:'dotted',head:'none',note:true})};
  for(const {n,s:raw} of lines){
    const s=raw.trim().replace(/;$/,'');let m;
    if(note){if(/^end\s*note$/i.test(s)){remark(note.to,note.text.join('\n'));note=null}else note.text.push(s);continue}
    if(/^(hide empty description|scale\b.*|--|\[\*\])$/i.test(s))continue;
    if((m=/^direction\s+(\w+)$/i.exec(s))&&dgDir(m[1])){const at=g.groups.find(x=>x.id===scope());if(at)at.dir=dgDir(m[1]);else g.dir=dgDir(m[1]);continue}
    if((m=/^classDef\s+(\S+)\s+(.+)$/.exec(s))){for(const x of m[1].split(','))g.tones.set(x,dgStyleTone(m[2]));continue}
    if((m=/^class\s+(.+?)\s+(\S+)$/.exec(s))&&!/-->/.test(s)){for(const x of m[1].split(','))g.toned.push([x.trim(),m[2]]);continue}
    if((m=/^style\s+(\S+)\s+(.+)$/.exec(s))){g.tones.set('style '+m[1],dgStyleTone(m[2]));g.toned.push([m[1],'style '+m[1]]);continue}
    if(/^(click|href|link)\s/.test(s)&&!/-->/.test(s))continue;
    if((m=/^note\s+(?:right|left)\s+of\s+([^:]+?)\s*(?::\s*(.*))?$/i.exec(s))){dgNode(g,m[1],scope());if(m[2]!==undefined)remark(m[1],m[2]);else note={to:m[1],text:[]};continue}
    if((m=/^note\s+"([^"]*)"\s+as\s+(\S+)$/i.exec(s))){dgNode(g,m[2],scope(),{text:dgWords(m[1]),shape:'note'});continue}
    if(s==='}'){if(!stack.length)dgStop('"}" closes a state that was never opened.',n);stack.pop();continue}
    if((m=/^state\s+(?:"([^"]*)"\s+as\s+)?("[^"]*"|[^\s{<[]+)\s*(?:<<(\w+)>>|\[\[(\w+)\]\])?\s*(\{)?\s*$/i.exec(s))&&!/-->/.test(s)){
      const id=dgWords(m[2]),kind=(m[3]||m[4]||'').toLowerCase(),text=m[1]!==undefined?dgWords(m[1]):undefined;
      if(m[5]){const was=g.by.get(id);stack.push(dgGroup(g,id,text||(was&&was.text)||id,scope(),n))}
      else dgNode(g,id,scope(),{text:kind?'':text,shape:kind==='choice'?'choice':kind==='fork'||kind==='join'?'fork':undefined});
      continue;
    }
    if((m=/^(.+?)\s*(-->|->|→)\s*(.+?)(?:\s*(?<!:):(?!:)\s*(.*))?$/.exec(s))){
      const a=/^\[\*\]/.test(m[1])?star('start'):name(m[1],n),b=/^\[\*\]/.test(m[3])?star('end'):name(m[3],n);
      if(!g.by.has(a))dgNode(g,a,scope());if(!g.by.has(b))dgNode(g,b,scope());
      dgEdge(g,a,b,{text:dgWords(m[4]||''),at:n});continue;
    }
    if((m=/^([^:]+?)\s*(?<!:):(?!:)\s*(.+)$/.exec(s))){const id=name(m[1],n),was=dgNode(g,id,scope());was.shape='round';was.text=was.text?was.text+'\n'+dgWords(m[2]):dgWords(m[2]);continue}
    if((m=/^[^\s:]+(?::::[\w-]+)?$/.exec(s))){dgNode(g,name(s,n),scope());continue}
    dgOdd(s,n);
  }
  if(note)dgStop('A note is opened and never closed with "end note".');
  if(stack.length)dgStop(`The state "${dgCut(stack.at(-1),40)}" is opened and never closed with "}".`);
  for(const x of g.nodes)if(x.shape==='rect')x.shape='round';
  return g;
}
/* ---- classes ---- */
const DG_CLASS='`[^`]+`|[\\p{L}\\p{N}_.$]+(?:-(?![-.|*o>])[\\p{L}\\p{N}_.$]+)*(?:~[^\\s:"]*~)?';
const DG_REL=new RegExp('^('+DG_CLASS+')\\s*(?:"([^"]*)")?\\s*(<\\||\\*|o(?=[-.])|<|\\(\\))?(--|\\.\\.)(\\|>|\\*|o(?![\\p{L}\\p{N}_])|>|\\(\\))?\\s*(?:"([^"]*)")?\\s*('+DG_CLASS+')\\s*(?::::[\\w-]+)?\\s*(?::\\s*(.*))?$','u');
function dgGeneric(s){const t=String(s),n=t.split('~').length-1;if(n<2)return t;const a=[...t];let left=Math.floor(n/2);return a.map(c=>c!=='~'?c:left-->0?'<':'>').join('')}
function dgClass(lines){
  const g=dgGraph('Class diagram','TB'),spaces=[];let open=null,note=0;const scope=()=>spaces.at(-1)||null;
  const bare=s=>s.replace(/`/g,'').replace(/~.*$/,'');
  const cls=s=>{const id=bare(s),was=g.by.get(id),n=dgNode(g,id,scope());if(!was){n.shape='class';n.rows=[];n.acts=[];n.mark='';n.text=dgGeneric(s.replace(/`/g,''))}else if(/~/.test(s)&&!/</.test(n.text))n.text=dgGeneric(s.replace(/`/g,''));return n};
  const member=(n,s)=>{const t=s.trim().replace(/;$/,'');if(!t)return;const a=/^<<(.+)>>$/.exec(t);if(a){n.mark=dgWords(a[1]);return}const w=dgWords(dgGeneric(t.replace(/[$*]$/,'').replace(/\)[$*]/,')')).replace(/\)\s*(?=[^\s:){])/,') '));(/\(.*\)/.test(t)?n.acts:n.rows).push(w)};
  for(const {n,s:raw} of lines){
    const s=raw.trim();let m;
    if(open){if(s==='}'){open=null;continue}const end=/^(.*?)\}\s*$/.exec(s);if(end&&!/\{/.test(end[1])){member(open,end[1]);open=null}else member(open,s);continue}
    if(/^(link|click|callback|linkStyle)\s/.test(s))continue;
    if((m=/^direction\s+(\w+)$/i.exec(s))&&dgDir(m[1])){g.dir=dgDir(m[1]);continue}
    if((m=/^classDef\s+(\S+)\s+(.+)$/.exec(s))){for(const x of m[1].split(','))g.tones.set(x,dgStyleTone(m[2]));continue}
    if((m=/^cssClass\s+"([^"]*)"\s+(\S+)$/.exec(s))){for(const x of m[1].split(','))g.toned.push([x.trim(),m[2]]);continue}
    if((m=/^style\s+(\S+)\s+(.+)$/.exec(s))){g.tones.set('style '+m[1],dgStyleTone(m[2]));g.toned.push([m[1],'style '+m[1]]);continue}
    if((m=/^note(?:\s+for\s+(\S+))?\s+"([^"]*)"$/.exec(s))){const id='note '+(++note);dgNode(g,id,scope(),{text:dgWords(m[2]),shape:'note'});if(m[1]){cls(m[1]);dgEdge(g,id,bare(m[1]),{line:'dotted',head:'none',note:true})}continue}
    if((m=/^namespace\s+(\S+)\s*\{$/.exec(s))){spaces.push(dgGroup(g,'namespace '+m[1],m[1],scope(),n));continue}
    if(s==='}'){if(!spaces.length)dgStop('"}" closes something that was never opened.',n);spaces.pop();continue}
    if((m=new RegExp('^class\\s+('+DG_CLASS+')\\s*(?:\\["?([^\\]]*?)"?\\])?\\s*(?::::([\\w-]+))?\\s*(?:<<([^>]+)>>)?\\s*(?:\\{(.*?)(\\})?)?\\s*$','u').exec(s))){
      const c=cls(m[1]);if(m[2])c.text=dgWords(m[2]);if(m[3])g.toned.push([c.id,m[3]]);if(m[4])c.mark=dgWords(m[4]);
      if(m[5]!==undefined){for(const x of m[5].split(';'))member(c,x);if(!m[6])open=c}continue;
    }
    if((m=/^<<(.+?)>>\s*(\S+)$/.exec(s))){cls(m[2]).mark=dgWords(m[1]);continue}
    if((m=DG_REL.exec(s))){
      const a=cls(m[1]),b=cls(m[7]),end=x=>({'<|':'tri','|>':'tri','*':'full','o':'hollow','<':'arrow','>':'arrow','()':'circle'})[x]||'';
      dgEdge(g,a.id,b.id,{tail:end(m[3]),head:end(m[5])||'none',line:m[4]==='..'?'dotted':'solid',text:dgWords(m[8]||''),near:dgWords(m[2]||''),far:dgWords(m[6]||''),at:n});continue;
    }
    if((m=new RegExp('^('+DG_CLASS+')\\s*:\\s*(.+)$','u').exec(s))){member(cls(m[1]),m[2]);continue}
    if((m=new RegExp('^('+DG_CLASS+')$','u').exec(s))){cls(m[1]);continue}
    dgOdd(s,n);
  }
  if(open)dgStop(`The class "${dgCut(open.text,40)}" is opened and never closed with "}".`);
  if(spaces.length)dgStop('A namespace is opened and never closed with "}".');
  return g;
}
/* ---- entities ---- */
const DG_CARD={'||':'one','|o':'maybe','o|':'maybe','}|':'many','|{':'many','}o':'any','o{':'any'},DG_CARD_WORDS={one:'exactly one',maybe:'none or one',many:'one or more',any:'any number'};
function dgEr(lines){
  const g=dgGraph('Entity diagram','TB'),name='"[^"]+"|[\\p{L}\\p{N}_][\\p{L}\\p{N}_.$-]*?';let open=null;
  const rel=new RegExp('^('+name+')\\s*(\\|\\||\\|o|\\}\\||\\}o)\\s*(--|\\.\\.|-\\.|\\.-)\\s*(\\|\\||o\\||\\|\\{|o\\{)\\s*('+name.replace('*?','*')+')\\s*(?::\\s*(.*))?$','u');
  const ent=s=>{const id=dgWords(s),was=g.by.get(id),n=dgNode(g,id,null);if(!was){n.shape='entity';n.fields=[]}return n};
  const field=(e,s,n)=>{const m=/^(\S+)\s+(\S+?)(?:\s+((?:PK|FK|UK)(?:\s*,\s*(?:PK|FK|UK))*))?(?:\s+"([^"]*)")?\s*$/.exec(s);if(m)e.fields.push([dgWords(m[1]),dgWords(m[2]),(m[3]||'').replace(/\s/g,''),dgWords(m[4]||'')]);else if(/^\S+$/.test(s))e.fields.push(['',dgWords(s),'','']);else dgOdd(s,n)};
  for(const {n,s:raw} of lines){
    const s=raw.trim();let m;
    if(open){if(s==='}'){open=null;continue}field(open,s.replace(/;$/,''),n);continue}
    if((m=/^direction\s+(\w+)$/i.exec(s))&&dgDir(m[1])){g.dir=dgDir(m[1]);continue}
    if((m=/^classDef\s+(\S+)\s+(.+)$/.exec(s))){for(const x of m[1].split(','))g.tones.set(x,dgStyleTone(m[2]));continue}
    if((m=/^class\s+(\S+)\s+(\S+)$/.exec(s))&&m[2]!=='{'){for(const x of m[1].split(','))g.toned.push([x,m[2]]);continue}
    if((m=/^style\s+(\S+)\s+(.+)$/.exec(s))){g.tones.set('style '+m[1],dgStyleTone(m[2]));g.toned.push([m[1],'style '+m[1]]);continue}
    if((m=/^title\s+(.+)$/.exec(s))){g.title=dgWords(m[1]);continue}
    if((m=rel.exec(s))){const a=ent(m[1]),b=ent(m[5]);dgEdge(g,a.id,b.id,{tail:DG_CARD[m[2]],head:DG_CARD[m[4]],line:m[3]==='--'?'solid':'dotted',text:dgWords(m[6]||''),at:n});continue}
    if((m=new RegExp('^('+name.replace('*?','*')+')\\s*(?:\\[\\s*("[^"]*"|[^\\]]*)\\s*\\])?\\s*(?::::[\\w-]+)?\\s*(\\{)?\\s*(.*?)\\s*(\\})?$','u').exec(s))&&(m[3]||!m[4]&&!m[5])){
      const e=ent(m[1]);if(m[2])e.text=dgWords(m[2]);if(m[3]){if(m[4])field(e,m[4],n);if(!m[5])open=e}continue;
    }
    dgOdd(s,n);
  }
  if(open)dgStop(`The entity "${dgCut(open.id,40)}" is opened and never closed with "}".`);
  return g;
}
/* ---- sequence ---- */
const DG_SAYS=[['<<-->>','dotted','arrow','arrow'],['<<->>','solid','arrow','arrow'],['-->>','dotted','arrow'],['->>','solid','arrow'],['--x','dotted','cross'],['-x','solid','cross'],['--)','dotted','open'],['-)','solid','open'],['-->','dotted','none'],['->','solid','none']];
const DG_FRAMES={loop:'Loop',alt:'Either',opt:'Only if',par:'At the same time',critical:'Critical',break:'Break',rect:''},DG_FRAME_NEXT={else:'alt',and:'par',option:'critical'};
function dgSeq(lines){
  const d={kind:'seq',what:'Sequence diagram',title:'',who:[],steps:[],boxes:[]},by=new Map(),stack=[];let box=null,count=0,number=null;
  const who=(id,o={})=>{id=dgWords(id);let w=by.get(id);if(!w){w={id,text:id,actor:false,box:null};by.set(id,w);d.who.push(w);if(d.who.length>40)dgStop('This diagram has more than 40 lifelines, too many to draw here.')}if(o.text)w.text=o.text;if(o.actor)w.actor=true;if(box&&o.said)w.box=box;return id};
  const step=x=>{d.steps.push(x);if(d.steps.length>DG_LINES)dgStop(`This diagram has more than ${DG_LINES} steps, too many to draw here.`)};
  for(const {n,s:raw} of lines){
    const s=raw.trim().replace(/;$/,'').trim();let m;if(!s)continue;
    if((m=/^(create\s+)?(participant|actor)\s+(.+?)(?:@\{[^}]*\})?(?:\s+as\s+(.+))?$/i.exec(s))){who(m[3],{text:m[4]?dgWords(m[4]):'',actor:m[2].toLowerCase()==='actor',said:true});continue}
    if((m=/^(?:destroy|links?|properties|details)\s+/i.test(s)&&!/->|-x|-\)/.test(s)))continue;
    if((m=/^title\s*:?\s*(.+)$/i.exec(s))&&!/->>?|-x/.test(s)){d.title=dgWords(m[1]);continue}
    if((m=/^autonumber(?:\s+(off|\d+))?(?:\s+(\d+))?$/i.exec(s))){number=m[1]==='off'?null:{at:+(m[1]||1),by:+(m[2]||1)};continue}
    if((m=/^(de)?activate\s+(.+)$/i.exec(s))){step({t:m[1]?'rest':'busy',who:who(m[2])});continue}
    if((m=/^note\s+(?:(left|right)\s+of|over)\s+([^:]+?)\s*:\s*(.*)$/i.exec(s))){const at=m[2].split(',').map(x=>who(x.trim()));step({t:'note',side:(m[1]||'over').toLowerCase(),at,text:dgWords(m[3])});continue}
    if((m=/^box\b\s*(.*)$/i.exec(s))){if(box)dgStop('A box stands inside another box.',n);const p=/^(rgba?\([^)]*\)|hsla?\([^)]*\)|#[0-9a-f]{3,8}\b|transparent\b|[a-z]+\b)?\s*(.*)$/i.exec(m[1]),colour=p[1]&&(/[#(]/.test(p[1])||p[1].toLowerCase()==='transparent'||dgTone(p[1]));box={title:dgWords(colour?p[2]:m[1]),tone:colour?dgTone(p[1]):''};d.boxes.push(box);stack.push('box');continue}
    if((m=/^(loop|alt|opt|par|critical|break|rect|par_over)\b\s*(.*)$/i.exec(s))&&!/^\S*\s*(-?->>?|-x|-\))/.test(s)){const k=m[1].toLowerCase()==='par_over'?'par':m[1].toLowerCase();stack.push(k);if(stack.length>12)dgStop('The parts are nested too deep to draw.',n);step({t:'open',frame:k,text:k==='rect'?'':dgWords(m[2].replace(/^\[(.*)\]$/,'$1')),tone:k==='rect'?dgTone(m[2]):''});continue}
    if((m=/^(else|and|option)\b\s*(.*)$/i.exec(s))&&!/^\S+\s*(-?->>?)/.test(s)){if(stack.at(-1)!==DG_FRAME_NEXT[m[1].toLowerCase()])dgStop(`"${m[1]}" stands outside of ${DG_FRAME_NEXT[m[1].toLowerCase()]}.`,n);step({t:'next',word:m[1].toLowerCase(),text:dgWords(m[2].replace(/^\[(.*)\]$/,'$1'))});continue}
    if(/^end$/i.test(s)){const k=stack.pop();if(!k)dgStop('"end" closes something that was never opened.',n);if(k==='box')box=null;else step({t:'shut'});continue}
    const colon=s.indexOf(':'),head=colon<0?s:s.slice(0,colon);let hit=null;
    for(const a of DG_SAYS){const i=head.indexOf(a[0]);if(i>0&&(!hit||i<hit.i&&a[0].length>=hit.a[0].length||i===hit.i&&a[0].length>hit.a[0].length))hit=hit&&hit.a[0].includes('>>')&&!a[0].includes('>>')?hit:{i,a}}
    if(hit){
      const from=who(head.slice(0,hit.i).trim()),r=/^\s*([+-]?)\s*(.+?)\s*$/.exec(head.slice(hit.i+hit.a[0].length));if(!r)dgOdd(s,n);
      const to=who(r[2]);step({t:'say',from,to,text:dgWords(colon<0?'':s.slice(colon+1)),line:hit.a[1],head:hit.a[2],tail:hit.a[3]||'',n:number?(number.at+=number.by)-number.by:null});count++;
      if(r[1]==='+')step({t:'busy',who:to});if(r[1]==='-')step({t:'rest',who:from});continue;
    }
    dgOdd(s,n);
  }
  if(stack.length)dgStop(`"${stack.at(-1)}" is opened and never closed with "end".`);
  if(!d.who.length)dgStop('There is nothing in this diagram yet.');
  d.boxes=d.boxes.filter(b=>d.who.some(w=>w.box===b));
  if(d.boxes.length)d.who=dgTogether(d.who);
  d.count=count;return d;
}
function dgTogether(who){const out=[];for(const w of who){if(out.includes(w))continue;out.push(w);if(w.box)for(const x of who)if(x.box===w.box&&!out.includes(x))out.push(x)}return out}   // a box holds neighbours
/* ---- pie ---- */
function dgPie(lines,rest,n0){
  const d={kind:'pie',what:'Pie chart',title:'',show:false,parts:[]};let head=rest.trim(),m;
  if((m=/^showData\b\s*/i.exec(head))){d.show=true;head=head.slice(m[0].length)}
  if((m=/^title\s+(.+)$/i.exec(head)))d.title=dgWords(m[1]);else if(head)lines=[{n:n0,s:head},...lines];
  for(const {n,s:raw} of lines){
    const s=raw.trim().replace(/;$/,'');
    if((m=/^title\s+(.+)$/i.exec(s))){d.title=dgWords(m[1]);continue}
    if(/^showData$/i.test(s)){d.show=true;continue}
    m=/^(?:"([^"]*)"|'([^']*)'|([^:"]+?))\s*:\s*([\d.,]+)\s*%?$/.exec(s);if(!m)dgOdd(s,n);
    const v=Number(m[4].replace(/,(?=\d{3}\b)/g,'').replace(',','.'));if(!isFinite(v)||v<0)dgOdd(s,n);
    d.parts.push({text:dgWords(m[1]??m[2]??m[3]),v});if(d.parts.length>40)dgStop('This pie has more than 40 parts, too many to draw here.');
  }
  if(!d.parts.length||!d.parts.some(p=>p.v>0))dgStop('There is nothing in this pie yet.');
  return d;
}
/* ---- gantt: days as numbers of milliseconds, always UTC, so no clock change moves a bar ---- */
const DG_DAY=86400000;
function dgDate(s,format){
  const at={y:1970,M:1,d:1,h:0,m:0,s:0,ms:0};let i=0,p=0,m;const months=['jan','feb','mar','apr','may','jun','jul','aug','sep','oct','nov','dec'];s=String(s).trim();
  if(format==='X'||format==='x')return /^\d+$/.test(s)?+s*(format==='X'?1000:1):null;
  const T={YYYY:[/^\d{4}/,v=>{at.y=+v}],YY:[/^\d{2}/,v=>{at.y=2000+ +v}],MMMM:[/^[A-Za-z]+/,v=>{at.M=months.indexOf(v.slice(0,3).toLowerCase())+1}],MMM:[/^[A-Za-z]{3}/,v=>{at.M=months.indexOf(v.toLowerCase())+1}],MM:[/^\d{1,2}/,v=>{at.M=+v}],M:[/^\d{1,2}/,v=>{at.M=+v}],DD:[/^\d{1,2}/,v=>{at.d=+v}],D:[/^\d{1,2}/,v=>{at.d=+v}],Do:[/^\d{1,2}(?:st|nd|rd|th)?/,v=>{at.d=parseInt(v,10)}],
    HH:[/^\d{1,2}/,v=>{at.h=+v}],H:[/^\d{1,2}/,v=>{at.h=+v}],hh:[/^\d{1,2}/,v=>{at.h=+v}],mm:[/^\d{1,2}/,v=>{at.m=+v}],ss:[/^\d{1,2}/,v=>{at.s=+v}],SSS:[/^\d{1,3}/,v=>{at.ms=+v}]};
  while(p<format.length){const k=['YYYY','MMMM','MMM','SSS','YY','MM','DD','Do','HH','hh','mm','ss','M','D','H'].find(x=>format.startsWith(x,p));if(k){m=T[k][0].exec(s.slice(i));if(!m)return null;T[k][1](m[0]);i+=m[0].length;p+=k.length}else{if(s[i]!==format[p])return null;i++;p++}}
  if(i<s.length||at.M<1||at.M>12||at.d<1||at.d>31||at.h>24||at.m>59)return null;
  const v=Date.UTC(at.y,at.M-1,at.d,at.h,at.m,at.s,at.ms);return isFinite(v)?v:null;
}
function dgSpan(s,from){   // 3d, 2w, 4h, 30m, 1M, 1y: where it ends
  const m=/^(\d+(?:\.\d+)?)\s*(ms|s|m|h|d|w|M|y)$/.exec(s);if(!m)return null;const v=+m[1];
  if(m[2]==='M'||m[2]==='y'){const d=new Date(from);d.setUTCMonth(d.getUTCMonth()+Math.round(v*(m[2]==='y'?12:1)));return d.getTime()}
  return from+v*{ms:1,s:1000,m:60000,h:3600000,d:DG_DAY,w:7*DG_DAY}[m[2]];
}
function dgGantt(lines,rest,n0){
  const d={kind:'gantt',what:'Plan with dates',title:'',tasks:[],sections:[],clock:false},by=new Map();let format='YYYY-MM-DD',section=null,last=null,off=new Set(),inclusive=false;
  if(rest.trim())lines=[{n:n0,s:rest},...lines];const wait=[];
  for(const {n,s:raw} of lines){
    const s=raw.trim().replace(/;$/,'');let m;
    if((m=/^title\s+(.+)$/i.exec(s))){d.title=dgWords(m[1]);continue}
    if((m=/^dateFormat\s+(.+)$/i.exec(s))){format=m[1].trim();continue}
    if((m=/^excludes\s+(.+)$/i.exec(s))){for(const x of m[1].toLowerCase().split(/[\s,]+/))if(x)off.add(x);continue}
    if(/^inclusiveEndDates$/i.test(s)){inclusive=true;continue}
    if(/^(axisFormat|tickInterval|todayMarker|weekday|weekend|includes|topAxis|displayMode|click|href)\b/i.test(s))continue;
    if((m=/^section\s+(.+)$/i.exec(s))){section=dgWords(m[1]);d.sections.push(section);continue}
    m=/^(.+?)\s+:\s*(.*)$/.exec(s)||/^([^:]+?)\s*:\s*(.*)$/.exec(s);if(!m)dgOdd(s,n);   // Milestone: proposal :milestone, ...
    const t={text:dgWords(m[1]),section,done:false,active:false,crit:false,stone:false,id:'',n};let bits=m[2].split(',').map(x=>x.trim()).filter(Boolean);
    while(bits.length&&/^(done|active|crit|milestone|vert)$/i.test(bits[0])){const k=bits.shift().toLowerCase();t[k==='milestone'||k==='vert'?'stone':k]=true}
    if(bits.length===3||bits.length===2&&dgDate(bits[0],format)===null&&!/^\d+[-\/.:]\d/.test(bits[0])&&!/^after\s/i.test(bits[0])&&!/^until\s/i.test(bits[0]))t.id=bits.shift();
    if(bits.length>2)dgOdd(s,n);
    t.start=bits.length===2?bits[0]:null;t.end=bits.length?bits.at(-1):null;t.before=last;last=t;d.tasks.push(t);wait.push(t);if(t.id)by.set(t.id,t);
    if(d.tasks.length>DG_BOXES)dgStop(`This plan has more than ${DG_BOXES} lines, too many to draw here.`);
  }
  if(!wait.length)dgStop('There is nothing in this plan yet.');
  d.clock=!/D/.test(format)||/H/.test(format);
  const week=['sunday','monday','tuesday','wednesday','thursday','friday','saturday'].map((d,i)=>off.has(d)||off.has('weekends')&&(i===0||i===6)),dates=new Set([...off].filter(x=>/^\d{4}-\d\d-\d\d$/.test(x)).map(x=>Math.floor(Date.parse(x)/DG_DAY)));let looked=0;
  if(week.every(Boolean))dgStop('Every day of the week is excluded, so nothing can be planned.');
  const free=x=>{const k=Math.floor(x/DG_DAY);return week[((k+4)%7+7)%7]||dates.has(k)};   // the first day of 1970 was a Thursday
  const far=t=>!(t>-62e12&&t<253402300800000);   // years 1 to 9999: a clock cannot say others
  let left=wait;const asked=(e,back)=>{let v=null;for(const x of e.split(/\s+/)){const o=by.get(x);if(!o)return undefined;if(o.to===undefined)return null;v=v===null?(back?o.from:o.to):back?Math.min(v,o.from):Math.max(v,o.to)}return v};
  while(left.length){
    const next=[];
    for(const t of left){
      let from,m;
      if(t.start===null&&t.end!==null&&(m=/^after\s+(.+)$/i.exec(t.end))){t.start=t.end;t.end='1d'}
      if(t.start===null){if(t.before&&t.before.to===undefined){next.push(t);continue}from=t.before?t.before.to:null}
      else if((m=/^after\s+(.+)$/i.exec(t.start))){from=asked(m[1]);if(from===undefined)dgStop(`"${dgCut(t.text,40)}" comes after "${dgCut(m[1],40)}", which is not in the plan.`,t.n);if(from===null){next.push(t);continue}}
      else{from=dgDate(t.start,format);if(from===null)dgStop(`"${dgCut(t.start,40)}" is not a date in the form ${format}.`,t.n)}
      if(from===null){from=dgDate(t.end||'',format);if(from===null)dgStop(`"${dgCut(t.text,40)}" has no start.`,t.n)}
      let to;if(t.end===null)to=from+DG_DAY;
      else if((m=/^until\s+(.+)$/i.exec(t.end))){to=asked(m[1],true);if(to===undefined)dgStop(`"${dgCut(m[1],40)}" is not in the plan.`,t.n);if(to===null){next.push(t);continue}}
      else{
        to=dgSpan(t.end,from);
        if(to!==null){if(off.size&&/[dw]$/.test(t.end)&&to>from&&to-from<4000*DG_DAY){let days=Math.ceil((to-from)/DG_DAY),x=from;while(days>0){if(++looked>300000)dgStop('This plan leaves out too many days to be worked out here.');if(!free(x))days--;x+=DG_DAY}to=x}}
        else{to=dgDate(t.end,format);if(to===null)dgStop(`"${dgCut(t.end,40)}" is neither a date in the form ${format} nor a length like 3d.`,t.n);if(inclusive)to+=DG_DAY}
      }
      if(far(from)||far(to))dgStop(`"${dgCut(t.text,40)}" lies too far from today to be drawn.`,t.n);
      if(to<from)dgStop(`"${dgCut(t.text,40)}" ends before it starts.`,t.n);
      t.from=from;t.to=to;
    }
    if(next.length===left.length)dgStop(`"${dgCut(next[0].text,40)}" waits for a line that waits for it.`,next[0].n);
    left=next;
  }
  for(const t of d.tasks){delete t.before;delete t.start;delete t.end}
  const a=Math.min(...d.tasks.map(t=>t.from)),b=Math.max(...d.tasks.map(t=>t.to));if(b-a>200*366*DG_DAY)dgStop('This plan spans more than 200 years.');
  d.from=a;d.to=Math.max(b,a+(d.clock?60000:DG_DAY));return d;
}
/* ---- mindmap ---- */
function dgMind(lines,rest,n0){
  if(rest.trim())lines=[{n:n0,s:' '+rest.trim()},...lines];
  const stack=[];let root=null,count=0;
  for(const {n,s:raw} of lines){
    const deep=/^ */.exec(raw)[0].length,s=raw.trim().replace(/;$/,'');
    if(/^:::|^::icon/.test(s))continue;
    let text=s.replace(/\s*(?:::icon\([^)]*\)|:::[\w -]+)\s*$/,''),shape='round';const m=/^([^\s[({)]*)((?:\)\)|\)|\(\(|\(|\[|\{\{)[\s\S]*)$/.exec(text);
    if(m){const b=m[2];let k;for(const [a,z,sh] of [['((','))','circle'],['{{','}}','hex'],['))','((','flag'],[')','(','cloud'],['[',']','rect'],['(',')','round']])if(b.startsWith(a)&&b.endsWith(z)&&b.length>=a.length+z.length){k=[b.slice(a.length,-z.length),sh];break}if(k){text=k[0];shape=k[1]}}
    const node={text:dgWords(text),shape:shape==='flag'||shape==='cloud'?'round':shape,kids:[]};if(!node.text)node.text='…';
    if(++count>DG_BOXES)dgStop(`This mind map has more than ${DG_BOXES} parts, too many to draw here.`);
    while(stack.length&&stack.at(-1).deep>=deep)stack.pop();
    if(!stack.length){if(root)dgStop(`"${dgCut(text,40)}" stands beside the root. A mind map has one root.`,n);root=node}else stack.at(-1).node.kids.push(node);
    stack.push({deep,node});if(stack.length>30)dgStop('This mind map is nested too deep to draw.',n);
  }
  if(!root)dgStop('There is nothing in this mind map yet.');
  return {kind:'mind',what:'Mind map',title:'',root,count};
}
/* ---- timeline ---- */
function dgTime(lines,rest,n0){
  const d={kind:'time',what:'Timeline',title:'',times:[]};let section='',count=0;if(rest.trim())lines=[{n:n0,s:rest},...lines];
  for(const {n,s:raw} of lines){
    const s=raw.trim().replace(/;$/,'');let m;
    if((m=/^title\s+(.+)$/i.exec(s))){d.title=dgWords(m[1]);continue}
    if((m=/^section\s+(.+)$/i.exec(s))){section=dgWords(m[1]);continue}
    if(/^(direction|disableMulticolor)\b/i.test(s))continue;
    const bits=s.split(/\s*:(?=\s|$)\s*|\s+:\s*/).map(x=>x.trim());
    if(!bits[0]){if(!d.times.length)dgOdd(s,n);d.times.at(-1).what.push(...bits.slice(1).filter(Boolean).map(dgWords))}
    else d.times.push({at:dgWords(bits[0]),section,what:bits.slice(1).filter(Boolean).map(dgWords)});
    count+=bits.length;if(count>DG_BOXES)dgStop(`This timeline has more than ${DG_BOXES} entries, too many to draw here.`);
  }
  if(!d.times.length)dgStop('There is nothing in this timeline yet.');
  return d;
}
if(typeof module!=='undefined'&&module.exports)module.exports={dgRead,dgWords,dgTone,dgDate,dgArrow,dgLines};
