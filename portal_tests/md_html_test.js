// Hub 1.306.0: static/js/md-html.js with the real markdown.js and md-ticks.js: the HTML of a README becomes the same plain objects, anything else stays text, and nothing of
// the file reaches an attribute it should not. Run: node portal_tests/md_html_test.js
const fs=require('fs'),path=require('path'),vm=require('vm'),top=path.join(__dirname,'..'),assert=require('assert');
class Node{constructor(tag){this.tag=tag;this.kids=[];this.dataset={};this.style={};this.className=''}append(...x){this.kids.push(...x)}get classList(){return{add(){},remove(){}}}set textContent(t){this.kids=[t]}
  html(){const at=Object.entries({class:this.className,style:Object.entries(this.style).map(x=>x.join(':')).join(';'),anchor:this.dataset.anchor,href:this.href,src:this.src,open:this.open?'open':''}).filter(x=>x[1]).map(x=>` ${x[0]}="${x[1]}"`).join('');return `<${this.tag}${at}>`+this.kids.map(k=>typeof k==='string'?k.replace(/</g,'&lt;'):k.html()).join('')+`</${this.tag}>`}}
const env=vm.createContext({console,module:{},IMAGE_TYPES:{png:'image/png',svg:'image/svg+xml'},fileExt:p=>p.split('.').pop(),run:f=>f,document:{},addEventListener(){},
  el:(tag,text,cls)=>{const n=new Node(tag);if(text!==undefined)n.append(text);if(cls)n.className=cls;return n}});
const load=f=>vm.runInContext(fs.readFileSync(path.join(top,'static/js',f),'utf8').replace(/^document\.addEventListener.*$/gm,''),env,{filename:f});
load('md-html.js');load('markdown.js');load('md-ticks.js');env.has=p=>p.startsWith('docs/');
const parse=t=>{env.T=t;return JSON.parse(vm.runInContext('JSON.stringify(mdParse(T))',env))},draw=t=>{env.T=t;return vm.runInContext("mdBuild(mdParse(T),{path:'README.md',has,image:()=>Promise.resolve('data:image/png;base64,AA'),open(){}})",env).html()};
const kinds=t=>parse(t).map(b=>b.t);let n=0;const eq=(a,b,m)=>{n++;assert.deepStrictEqual(a,b,m)},has=(t,w,m)=>{n++;assert(t.includes(w),(m||'')+`\n  want: ${w}\n  in:   ${t}`)},not=(t,w)=>{n++;assert(!t.includes(w),`not wanted: ${w}\n  in: ${t}`)};

// The top of a README
let h=draw('<p align="center">\n  <img src="docs/images/hero.svg" alt="The hub" width="100%">\n</p>\n<p align="center">\n  <a href="#quick-start">Quick start</a> &middot;\n  <a href="https://example.com/a?b=1&amp;c=2">Site</a>\n</p>\n\n**Bold** follows.\n\n## Quick start');
has(h,'<div class="md-box" style="textAlign:center"><p><img','a centred picture');has(h,'style="width:100%"');has(h,'>Quick start</button>');has(h,'href="https://example.com/a?b=1&c=2"');has(h,'·');has(h,'<strong>Bold</strong>');not(h,'&lt;');
eq(parse('<h1 align="center">The <b>hub</b></h1>\ntext'),[{t:'h',level:1,text:'The <b>hub</b>',align:'center'},{t:'p',text:'text'}],'a heading, then the text right under it');
has(draw('<h2 id="x">Set up &amp; run</h2>'),'anchor="set-up--run"');has(draw('<a name="Top"></a>\n\n[up](#top)'),'<span anchor="top">','an anchor of its own');
eq(kinds('<div align="center">\n\n# Title\n\n- a\n- b\n\n</div>\nafter'),['box','p']);eq(parse('<div align="center">\n\n# Title\n\n- a\n\n</div>')[0].kids.map(k=>k.t),['h','list']);eq(kinds('<div>\n\none\n\ntwo\n\n</div>'),['p','p'],'a div that says nothing leaves its text');
eq(kinds('<center>\n<div>\n<p>deep</p>\n</div>\n</center>\nx'),['box','p'],'one in another');
eq(kinds('before\n<p align="center">mid</p>\nafter'),['p','box','p'],'right after a line of text');
// Parts that open, with boxes that can be ticked
let d=parse('<details open>\n<summary><h3>More of it</h3></summary>\n\n- [ ] one\n- [x] two\n\n```sh\necho "</details>"\n```\n</details>\nend');
eq([d.length,d[0].t,d[0].text,d[0].open,d[0].kids.map(k=>k.t),d[1]],[2,'more','More of it',true,['list','code'],{t:'p',text:'end'}],'a fence that says </details> does not close it');
has(draw('<details><summary>Say <b>it</b></summary>words</details>'),'<details class="md-more"><summary>Say <strong>it</strong></summary><p>words</p></details>');
env.T='- [ ] a\n\n<details>\n<summary>s</summary>\n\n- [ ] b\n\n</details>\n\n- [ ] c\n';eq(JSON.parse(vm.runInContext('JSON.stringify(mtTasks(mdParse(T)).map(t=>t.name))',env)),['a','b','c'],'boxes inside a part count in the order they are drawn');
eq(vm.runInContext('mtToggle(T,1,true)',env),env.T.replace('[ ] b','[x] b'),'and the right line is ticked');
// Tables
eq(parse('<table>\n<tr><th>A</th><th align="right">B</th></tr>\n<tr>\n  <td>1<br>x</td>\n  <td><img src="docs/a.png" width="40"></td>\n</tr>\n</table>'),[{t:'table',head:['A','B'],align:['','right'],rows:[['1<br>x','<img src="docs/a.png" width="40">']]}]);
eq([parse('<table><tr><td>a<td>b</tr></table>')[0].bare,draw('<table><tr><td>a<td>b</tr></table>').includes('<thead>')],[true,false],'no heading row, no empty one drawn');eq(kinds('<table><tr><td><table></table></td></tr></table>'),['p'],'a table in a table stays text');
// In a line
eq(draw('Press <kbd>Ctrl</kbd>+<kbd>K</kbd>, H<sub>2</sub>O<br/>next <code>a &lt; b</code> <!-- not shown -->end'),'<div class="md-body"><p>Press <kbd>Ctrl</kbd>+<kbd>K</kbd>, H<sub>2</sub>O<br></br>next <code class="md-inline-code">a &lt; b</code> end</p></div>');
eq(kinds('<!-- a note\nover lines\n\n# not a heading\n-->\n# A heading'),['h']);eq(parse('<!-- a --> text')[0].text,'text');eq(kinds('<!-- never closed\n\ntext'),['p','p']);
// What stays as it was
has(draw('`<b>x</b> &amp;` and a Map<K, V>, a < b, <T>, &unknown; AT&T'),'>&lt;b>x&lt;/b> &amp;</code> and a Map&lt;K, V>, a &lt; b, &lt;T>, &unknown; AT&T');eq(kinds('```html\n<p align="center">x</p>\n```'),['code']);eq(kinds('    <p>x</p>'),['code']);
has(draw('<p align="center">never closed\n\ntext'),'&lt;p align=');has(draw('<script>alert(1)</script>'),'&lt;script>alert(1)&lt;/script>');has(draw('<iframe src="https://x.y"></iframe>'),'&lt;iframe');
// Nothing slips through
for(const bad of ['<a href="javascript:alert(1)">x</a>','<a href="&#106;avascript:alert(1)">x</a>','<a href=" javascript:x">x</a>','<a href="data:text/html,x">x</a>','<img src="https://t.example/p.png" onerror="alert(1)">','<img src=x onerror=alert(1)>','<div onclick="x()" style="position:fixed" align="center;x">hi</div>','<p align="center" style="x">hi</p>','<img src="docs/a.png" width="9999999">','<img src="docs/a.png" width="1px;position:fixed">','<b onmouseover="x()">y</b>','<details ontoggle="x()"><summary onclick="y">s</summary>k</details>']){
  const g=draw(bad);n++;assert(!/javascript|onerror|onclick|position|ontoggle|onmouse|<img[^>]*src="http|href="data|width:9999999/.test(g.replace(/🖼[^<]*/g,'')),bad+'\n'+g)}
// Words inside another attribute's quotes are not an attribute; a summary is what a part begins with; a table's caption is not lost
eq(parse('<div title="a align=center">x</div>'),[{t:'p',text:'x'}]);has(draw('<a title="see href=https://evil.example/ now" href="https://good.example/">x</a>'),'href="https://good.example/"');not(draw('<a data-href="https://evil.example/" title=\'href="https://evil.example/"\'>x</a>'),'href=');
eq([parse('<details class="is open here">x</details>')[0].open,parse('<details class="x" open>x</details>')[0].open,parse('<details open="">x</details>')[0].open],[false,true,true]);
{const b=parse('<details>\nwords\n\n```html\n<summary>an example</summary>\n```\n</details>')[0];eq([b.text,b.kids[1].text],['','<summary>an example</summary>'],'the code keeps its line')}
eq(parse('<table><caption>What\n it is</caption><tr><td>a</td></tr></table>').map(b=>b.text||b.t),['What it is','table']);
// Quick on what is made to be slow
for(const [w,t] of [['open tags','<div>\n'.repeat(40000)],['open tags in a line','<b>'.repeat(6000)],['details','<details>\n'.repeat(9000)+'</details>\n'.repeat(9000)],['comments','<!--\n'.repeat(60000)],['p','<p>a\n\n'.repeat(30000)],['rows','<table>'+'<tr><td>'.repeat(20000)+'</table>'],['entities','&amp;'.repeat(4000)],['spaces in a cell','<table><tr><td>'+' '.repeat(300000)+'x</td></tr></table>'],['spaces in a heading','<h1>'+' '.repeat(300000)+'x</h1>'],['summaries','<details>'+'<summary>'.repeat(40000)+'</details>'],['captions','<table><tr><td>'+'<caption>'.repeat(40000)+'</table>'],['small parts','<div>\nx\n</div>\n'.repeat(26000)],['attributes','<img '+'a="b" '.repeat(3000)+'>'],['fences','<div>\n'+'```\n'.repeat(20001)+'</div>']]){
  const at=Date.now();parse(t);const ms=Date.now()-at;n++;assert(ms<2500,w+' took '+ms+' ms');if(ms>800)console.log('slow:',w,ms)}
const readme=parse(fs.readFileSync(path.join(top,'README.md'),'utf8'));eq(readme.some(b=>b.t==='p'&&/^<(p|div|details|table)\b/.test(b.text)),false,'the hub\'s own README has none of it left as text');
console.log('md html ok ('+n+')');
