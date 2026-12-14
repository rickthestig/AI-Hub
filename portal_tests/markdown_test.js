// Markdown preview parser tests: node portal_tests/markdown_test.js static/js/markdown.js (hub_tests/portal_cases.py runs it when node is installed).
// mdParse and mdInline build plain objects, so no DOM is needed; mdTarget decides where a link may go.
const path=require('path');
const md=require(path.resolve(process.argv[2]||'static/js/markdown.js'));
let fails=0;
function eq(got,want,what){const g=JSON.stringify(got),w=JSON.stringify(want);if(g!==w){fails++;console.log('FAIL',what,'\n  got: ',g,'\n  want:',w)}}
function kinds(text){return md.mdParse(text).map(b=>b.t)}
eq(kinds('# Title\n\nSome *text* here.\n\n---\n\n- a\n- b\n\n1. one\n2. two\n\n> quote\n\n```js\nconst x=1;\n```\n\n| a | b |\n|---|:-:|\n| 1 | 2 |\n'),
  ['h','p','hr','list','list','quote','code','table'],'block kinds');
eq(md.mdParse('Title\n=====\nSub\n---')[0],{t:'h',level:1,text:'Title'},'setext h1');
eq(md.mdParse('Title\n=====\nSub\n---')[1],{t:'h',level:2,text:'Sub'},'setext h2');
eq(md.mdParse('---\ntitle: x\n---\n# H')[0],{t:'front',text:'title: x'},'front matter');
const code=md.mdParse('```python\nprint(1)\n\n# not a heading\n```\nafter');
eq(code[0],{t:'code',lang:'python',text:'print(1)\n\n# not a heading'},'fenced code keeps its body');
eq(code[1].t,'p','text after a fence');
eq(md.mdParse('    indented\n    code')[0],{t:'code',lang:'',text:'indented\ncode'},'indented code');
const list=md.mdParse('- [ ] todo\n- [x] done\n  - nested\n- last')[0];
eq([list.ordered,list.items.length,list.items[0].task,list.items[1].task,list.items[2].task],[false,3,false,true,null],'task list');
eq(list.items[1].kids.map(k=>k.t),['p','list'],'nested list inside an item');
eq(md.mdParse('3. three\n4. four')[0].start,3,'ordered list start');
eq(md.mdParse('- a\n\n- b')[0].loose,true,'loose list');
eq(md.mdParse('- a\n- b')[0].loose,false,'tight list');
const t=md.mdParse('| a | b \\| c |\n|:--|--:|\n| 1 | 2 |\n| 3 |')[0];
eq([t.head,t.align,t.rows],[['a','b | c'],['left','right'],[['1','2'],['3']]],'table cells, escaped pipe and alignment');
eq(md.mdParse('> # Inside\n> text')[0].kids.map(k=>k.t),['h','p'],'blockquote holds blocks');
eq(md.mdParse('<div onclick="x()">hi</div>')[0],{t:'p',text:'<div onclick="x()">hi</div>'},'raw HTML stays text');
// Inline
eq(md.mdInline('a **b** *c* ~~d~~ `e`'),['a ',{t:'strong',kids:['b']},' ',{t:'em',kids:['c']},' ',{t:'del',kids:['d']},' ',{t:'code',text:'e'}],'inline styles');
eq(md.mdInline('snake_case_name and _em_'),['snake_case_name and ',{t:'em',kids:['em']}],'no emphasis inside words');
eq(md.mdInline('[x](docs/a.md "T") ![p](img/a.png)'),[{t:'a',href:'docs/a.md',title:'T',kids:['x']},' ',{t:'img',alt:'p',src:'img/a.png',title:''}],'links and images');
eq(md.mdInline('see https://example.com/a.b, ok'),['see ',{t:'a',href:'https://example.com/a.b',title:'',kids:['https://example.com/a.b']},', ok'],'bare link without trailing comma');
eq(md.mdInline('\\*not em\\*'),['*not em*'],'escapes');
eq(md.mdInline('`a <b> **c**`'),[{t:'code',text:'a <b> **c**'}],'code span is literal');
eq(md.mdInline('line  \nnext'),['line',{t:'br'},'next'],'hard break');
eq(md.mdSlug('Hello, World! `x`'),'hello-world-x','heading slug');
// Where links may go
eq(md.mdTarget('javascript:alert(1)','a.md'),{kind:'none'},'javascript: never opens');
eq(md.mdTarget('JaVaScRiPt:alert(1)','a.md'),{kind:'none'},'javascript: in any case');
eq(md.mdTarget('data:text/html;base64,PGI+','a.md'),{kind:'none'},'data: HTML never opens');
eq(md.mdTarget('data:image/png;base64,iVBORw0=','a.md').kind,'data','data: PNG may show');
eq(md.mdTarget('//evil.example/x','a.md'),{kind:'none'},'protocol-relative never opens');
eq(md.mdTarget('https://x.org/a','a.md'),{kind:'web',href:'https://x.org/a'},'web link');
eq(md.mdTarget('../b/c.md#Part','docs/a/x.md'),{kind:'file',path:'docs/b/c.md',anchor:'part'},'relative file with anchor');
eq(md.mdTarget('/README.md','docs/a.md'),{kind:'file',path:'README.md',anchor:''},'root-relative file');
eq(md.mdTarget('../../x.md','a.md'),{kind:'none'},'cannot climb out of the project');
eq(md.mdTarget('#Usage','a.md'),{kind:'anchor',anchor:'usage'},'anchor');
eq(md.mdIs('docs/A.MD')&&md.mdIs('x.markdown')&&!md.mdIs('x.mdx'),true,'which files are Markdown');
// Speed and nesting on hostile input
for(const [name,text] of [['nested quotes','>'.repeat(5000)+' x'],['nested lists',Array.from({length:400},(_,i)=>' '.repeat(i%12)+'- x').join('\n')],
  ['stars','*a '.repeat(20000)],['stars under the cap','*a '.repeat(6600)],['images under the cap','![a]('.repeat(3900)],['brackets','['.repeat(20000)+'x'+']'.repeat(20000)],['backticks','`'.repeat(30000)],['big doc','# h\n\ntext **b** [l](x.md)\n\n- a\n- b\n\n'.repeat(8000)]]){
  const t0=Date.now();const blocks=md.mdParse(text);(function walk(bs){for(const b of bs){if(b.text!==undefined&&b.t!=='code'&&b.t!=='front')md.mdInline(b.text);if(b.kids)walk(b.kids);if(b.items)for(const it of b.items)walk(it.kids)}})(blocks);
  const ms=Date.now()-t0;console.log('perf',name,ms+'ms');if(ms>2000)fails++,console.log('FAIL too slow',name);
}
console.log(fails?'FAILURES '+fails:'ALL OK');process.exit(fails?1:0);
