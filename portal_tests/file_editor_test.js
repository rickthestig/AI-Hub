// Code editor text helpers: node portal_tests/file_editor_test.js static/js/file-editor.js (hub_tests/file_edit_cases.py runs it when node is installed).
// Only the pure helpers between the markers in file-editor.js are loaded, so no DOM is needed.
const fs=require('fs'),path=require('path'),vm=require('vm');
const src=fs.readFileSync(path.resolve(process.argv[2]||'static/js/file-editor.js'),'utf8');
const a=src.indexOf('/* ---- Editor text helpers'),b=src.indexOf('/* ---- end of editor text helpers ---- */');
if(a<0||b<a){console.log('FAIL the helper markers are missing');process.exit(1)}
const ctx={IMAGE_TYPES:{png:'image/png',jpg:'image/jpeg'},fileExt:p=>String(p).split('.').pop().toLowerCase(),fmtBytes:n=>Math.round(n/1024)+' KB'};
vm.createContext(ctx);
vm.runInContext(src.slice(a,b)+'\n;Object.assign(globalThis,{edEol,edToEditor,edFromEditor,edDefaultIndent,edIndent,edTab,edEnter,edApply,edLineCount,edGutter,edPos,edRefusal,edEditable,ED_HIGHLIGHT_MAX});',ctx);
let fails=0;
function eq(got,want,what){const g=JSON.stringify(got),w=JSON.stringify(want);if(g!==w){fails++;console.log('FAIL',what,'\n  got: ',g,'\n  want:',w)}}
// Line endings
eq(ctx.edEol('a\r\nb\r\n'),{eol:'\r\n',crlf:2,lf:0,cr:0,mixed:false},'Windows endings');
eq(ctx.edEol('a\nb\n').eol,'\n','Unix endings');
eq(ctx.edEol('a\r\nb\n').mixed,true,'mixed endings');
eq(ctx.edEol('a\rb').mixed,true,'old Mac endings');
eq(ctx.edEol('').eol,'\n','empty file');
eq(ctx.edToEditor('a\r\nb\rc\n'),'a\nb\nc\n','to the editor');
const win='x = 1\r\ny = 2\r\n';
eq(ctx.edFromEditor(ctx.edToEditor(win),'\r\n'),win,'Windows file comes back the same');
eq(ctx.edFromEditor('a\nb','\n'),'a\nb','Unix file comes back the same');
// Indentation
eq(ctx.edIndent('def f():\n    if x:\n        y\n','a.py'),'    ','four spaces');
eq(ctx.edIndent('{\n  a: {\n    b: 1\n  }\n}\n','a.json'),'  ','two spaces');
eq(ctx.edIndent('func f() {\n\tx\n\tif y {\n\t\tz\n\t}\n}\n','a.go'),'\t','tabs');
eq(ctx.edIndent('','a.py'),'    ','empty Python file uses its default');
eq(ctx.edIndent('','Makefile'),'\t','empty Makefile uses a tab');
eq(ctx.edIndent('one line','notes.txt'),'  ','no indentation: two spaces');
// Tab and Shift+Tab
const v='a\nb\nc';
eq(ctx.edTab(v,1,1,'  ',false),{from:1,to:1,text:'  ',start:3,end:3},'tab at the caret');
let r=ctx.edTab(v,0,3,'  ',false);   // lines a and b selected
eq([ctx.edApply(v,r),r.start,r.end],['  a\n  b\nc',0,7],'tab indents the selected lines');
r=ctx.edTab('  a\n  b\nc',0,7,'  ',true);
eq([ctx.edApply('  a\n  b\nc',r),r.start,r.end],['a\nb\nc',0,3],'shift+tab outdents them');
r=ctx.edTab('    x',4,4,'  ',true);
eq([ctx.edApply('    x',r),r.start],['  x',2],'shift+tab at the caret takes one step');
r=ctx.edTab('\tx',1,1,'\t',true);
eq([ctx.edApply('\tx',r),r.start],['x',0],'shift+tab takes a tab');
r=ctx.edTab('x',0,0,'  ',true);
eq(ctx.edApply('x',r),'x','shift+tab with nothing to take');
r=ctx.edTab('a\n\nb',0,4,'  ',false);
eq(ctx.edApply('a\n\nb',r),'  a\n\n  b','blank lines stay blank');
r=ctx.edTab('a\nb\n',0,4,'  ',false);   // selection ends at the start of the next line
eq(ctx.edApply('a\nb\n',r),'  a\n  b\n','a selection that ends on a line break leaves the next line');
// Enter
r=ctx.edEnter('    if x:',9,9);
eq([ctx.edApply('    if x:',r),r.start],['    if x:\n    ',14],'enter keeps the indentation');
r=ctx.edEnter('a',1,1);
eq(ctx.edApply('a',r),'a\n','enter on an unindented line');
// Counts and positions
eq(ctx.edLineCount(''),1,'one line in an empty file');
eq(ctx.edLineCount('a\nb\n'),3,'three lines');
eq(ctx.edGutter(3),'1\n2\n3\n','gutter numbers');
eq(ctx.edPos('ab\ncd',4),{line:2,col:2},'line and column');
eq(ctx.edPos('ab',0),{line:1,col:1},'start of the file');
// What can't be edited
eq(ctx.edRefusal({path:'a.py',size:10},1024),'','a small text file');
eq(ctx.edRefusal({path:'a.py',size:2048},1024)!=='',true,'too large');
eq(ctx.edRefusal({path:'a.py',parts:3},1024)!=='',true,'stored in parts');
eq(ctx.edRefusal({path:'logo.PNG',size:10},1024)!=='',true,'an image');
eq(ctx.edEditable('text'),true,'text is editable');
eq(ctx.edEditable('a\0b'),false,'binary is not');
eq(ctx.edEditable(undefined),false,'nothing is not');
// Speed: a long file stays quick
const big='    line\n'.repeat(50000);
let t=Date.now();ctx.edIndent(big,'a.py');ctx.edLineCount(big);ctx.edEol(big);ctx.edGutter(50000);
if(Date.now()-t>1000){fails++;console.log('FAIL helpers are slow on a 50,000 line file:',Date.now()-t,'ms')}
if(fails){console.log(fails+' failed');process.exit(1)}
console.log('file editor helpers ok');
