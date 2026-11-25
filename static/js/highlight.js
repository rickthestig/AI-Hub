/* Syntax highlighting for file previews: language rules (SYN), the tokenizer (synInto) and syntaxFor(name). Tested by portal_tests/syntax_test.js. */
/* ---- Syntax highlighting (1.13.0): Python, web (HTML/XML/SVG, CSS, JavaScript/TypeScript, JSON), PowerShell, Bash ----
   A small rule-based tokenizer, no library (the portal has no dependencies and the CSP allows only its own scripts). Each language is an ordered
   list of [kind, regex source] joined into one regex with a named group per rule, so the first rule that matches at a position wins. Output is
   text nodes inside <span class="syn-KIND">: file content is never parsed as HTML. */
const kw=words=>`(?<![\\w$-])(?:${words.trim().split(/\s+/).join('|')})(?![\\w$-])`;
function synLang(rules,flags=''){return{re:new RegExp(rules.map(([,s],i)=>`(?<t${i}>${s})`).join('|'),'gm'+flags),kinds:rules.map(r=>r[0])}}
function synInto(out,text,L){
  let end=0;
  for(const m of text.matchAll(L.re)){
    if(!m[0])continue;
    let i=0;while(m.groups['t'+i]===undefined)i++;
    out.append(text.slice(end,m.index));
    const kind=L.kinds[i];
    if(typeof kind==='function')kind(out,m[0]);else out.append(el('span',m[0],'syn-'+kind));
    end=m.index+m[0].length;
  }
  out.append(text.slice(end));
}
const NUM=String.raw`(?<![\w.])(?:0[xX][\da-fA-F_]+|0[bB][01_]+|0[oO][0-7_]+|(?:\d[\d_]*(?:\.\d[\d_]*)?|\.\d[\d_]*)(?:[eE][+-]?\d+)?[jJnLl]?)(?![\w.])`;
const SYN={};
SYN.python=synLang([
  ['comment',String.raw`#.*`],
  ['string',String.raw`(?<!\w)[rRbBuUfF]{0,2}(?:"""[\s\S]*?(?:"""|(?![\s\S]))|'''[\s\S]*?(?:'''|(?![\s\S])))`],
  ['string',String.raw`(?<!\w)[rRbBuUfF]{0,2}(?:"(?:\\.|[^"\\\n])*"?|'(?:\\.|[^'\\\n])*'?)`],
  ['meta',String.raw`(?<=^[ \t]*)@[A-Za-z_][\w.]*`],
  ['def',String.raw`(?<=\b(?:def|class)[ \t]+)[A-Za-z_]\w*`],
  ['keyword',kw('False None True and as assert async await break class continue def del elif else except finally for from global if import in is lambda nonlocal not or pass raise return try while with yield match case')],
  ['builtin',kw('self cls print len range open str int float bool list dict set tuple bytes object type isinstance issubclass super enumerate zip map filter sorted reversed min max sum abs any all iter next getattr setattr hasattr callable repr format input id hash vars dir round divmod Exception ValueError TypeError KeyError IndexError RuntimeError OSError FileNotFoundError PermissionError StopIteration NotImplementedError AttributeError ImportError __name__ __file__ __init__')],
  ['number',NUM],
  ['call',String.raw`(?<![\w$])[A-Za-z_]\w*(?=\s*\()`],
]);
SYN.js=synLang([
  ['comment',String.raw`\/\/.*|\/\*[\s\S]*?(?:\*\/|(?![\s\S]))`],
  ['string',String.raw`"(?:\\.|[^"\\\n])*"?|'(?:\\.|[^'\\\n])*'?|` + '`' + String.raw`(?:\\[\s\S]|[^\\` + '`' + String.raw`])*` + '`?'],
  ['def',String.raw`(?<=\b(?:function\*?|class|interface|type|enum)[ \t]+)[A-Za-z_$][\w$]*`],
  ['meta',String.raw`(?<![\w$])@[A-Za-z_$][\w$.]*`],
  ['keyword',kw('break case catch class const continue debugger default delete do else export extends finally for function if import in instanceof let new return super switch this throw try typeof var void while with yield async await of static get set from as null undefined true false NaN Infinity interface type enum implements private public protected readonly abstract declare namespace keyof infer satisfies')],
  ['builtin',kw('console document window globalThis Math JSON Promise Array Object String Number Boolean Symbol BigInt Map Set WeakMap Date RegExp Error TypeError fetch require module exports process setTimeout clearTimeout any unknown never string number boolean')],
  ['number',NUM],
  ['call',String.raw`(?<![\w$])[A-Za-z_$][\w$]*(?=\s*\()`],
]);
SYN.json=synLang([
  ['comment',String.raw`\/\/.*|\/\*[\s\S]*?(?:\*\/|(?![\s\S]))`],
  ['attr',String.raw`"(?:\\.|[^"\\\n])*"(?=\s*:)`],
  ['string',String.raw`"(?:\\.|[^"\\\n])*"?`],
  ['keyword',kw('true false null')],
  ['number','-?'+NUM],
]);
SYN.css=synLang([
  ['comment',String.raw`\/\*[\s\S]*?(?:\*\/|(?![\s\S]))`],
  ['string',String.raw`"(?:\\.|[^"\\\n])*"?|'(?:\\.|[^'\\\n])*'?`],
  ['keyword',String.raw`@[\w-]+|!important`],
  ['attr',String.raw`(?<=[{;]\s*)-{0,2}[A-Za-z][\w-]*(?=\s*:(?:[^;{}"']|"[^"]*"|'[^']*')*[;}])`],
  ['number',String.raw`#[\da-fA-F]{3,8}(?![\w-])(?=[^{]*[;}])|(?<![\w-])-?(?:\d+\.?\d*|\.\d+)(?:%|[A-Za-z]+)?`],
  ['def',String.raw`(?<![\w-])[.#][A-Za-z_-][\w-]*(?=[^;{}]*\{)`],
  ['call',String.raw`(?<![\w-])[A-Za-z-]+(?=\()`],
]);
const SYN_TAG=synLang([
  ['tag',String.raw`(?<=^<\/?)[^\s\/>]+`],
  ['string',String.raw`"[^"]*"|'[^']*'`],
  ['attr',String.raw`[^\s"'=<>\/]+`],
]);
function synTag(out,text){const s=el('span',undefined,'syn-punct');synInto(s,text,SYN_TAG);out.append(s)}
function synEmbedded(lang){return(out,text)=>{
  const open=text.match(/^<(?:[^>"']|"[^"]*"|'[^']*')*>/)[0],close=text.match(/<\/[^>]*>$/)?.[0]||'';
  synTag(out,open);synInto(out,text.slice(open.length,text.length-close.length),SYN[lang]);if(close)synTag(out,close);
}}
SYN.markup=synLang([
  ['comment',String.raw`<!--[\s\S]*?(?:-->|(?![\s\S]))`],
  ['meta',String.raw`<!\[CDATA\[[\s\S]*?\]\]>|<![A-Za-z][^>]*>|<\?[\s\S]*?\?>`],
  [synEmbedded('js'),String.raw`<script\b(?:[^>"']|"[^"]*"|'[^']*')*>[\s\S]*?(?:<\/script\s*>|(?![\s\S]))`],
  [synEmbedded('css'),String.raw`<style\b(?:[^>"']|"[^"]*"|'[^']*')*>[\s\S]*?(?:<\/style\s*>|(?![\s\S]))`],
  [synTag,String.raw`<\/?[A-Za-z][^\s\/>]*(?:[^>"']|"[^"]*"|'[^']*')*>`],
  ['meta',String.raw`&(?:#\d+|#x[\da-fA-F]+|\w+);`],
]);
SYN.powershell=synLang([
  ['comment',String.raw`<#[\s\S]*?(?:#>|(?![\s\S]))|#.*`],
  ['string',String.raw`@"[\s\S]*?^"@|@'[\s\S]*?^'@`],
  ['string',String.raw`"(?:` + '`' + String.raw`[\s\S]|""|[^"` + '`' + String.raw`])*"?|'(?:''|[^'])*'?`],
  ['var',String.raw`\$(?:\{[^}]*\}|[\w:]+|[$?^_])`],
  ['type',String.raw`\[[A-Za-z][\w.]*(?:\[\])?\](?=\s*[$\w(\[:]|::)`],
  ['keyword',kw('begin break catch class continue data define do dynamicparam else elseif end enum exit filter finally for foreach from function hidden if in param process return static switch throw trap try until using var while workflow')],
  ['keyword',String.raw`(?<![\w-])-(?:c|i)?(?:eq|ne|gt|ge|lt|le|like|notlike|match|notmatch|contains|notcontains|in|notin|replace|split|join|is|isnot|as)(?![\w-])|(?<![\w-])-(?:and|or|not|xor|band|bor|bxor|bnot|shl|shr|f)(?![\w-])`],
  ['def',String.raw`(?<=\b(?:function|filter|workflow|class|enum)[ \t]+)[A-Za-z_][\w-]*`],
  ['call',String.raw`(?<![\w$-])[A-Za-z]+-[A-Za-z]\w*(?![\w-])`],
  ['attr',String.raw`(?<=[\s(])-[A-Za-z]\w*`],
  ['number',String.raw`(?<![\w.$-])(?:0x[\da-f]+|\d+(?:\.\d+)?(?:e[+-]?\d+)?)(?:[kmgtp]b)?(?![\w.])`],
],'i');
SYN.bash=synLang([
  ['comment',String.raw`(?<![^\s;|&(])#.*`],
  ['string',String.raw`<<-?[ \t]*(?<hq>['"]?)(?<hd>\w+)\k<hq>[^\n]*\n[\s\S]*?^[ \t]*\k<hd>$`],
  ['string',String.raw`\$'(?:\\.|[^'\\])*'?|"(?:\\[\s\S]|[^"\\])*"?|'[^']*'?`],
  ['var',String.raw`\$(?:\{[^}]*\}|[A-Za-z_]\w*|[@*#?$!0-9-])`],
  ['def',String.raw`^[ \t]*(?:function[ \t]+)?[A-Za-z_][\w-]*(?=[ \t]*\([ \t]*\))|(?<=\bfunction[ \t]+)[A-Za-z_][\w-]*`],
  ['keyword',kw('if then else elif fi case esac for select while until do done in function time coproc return exit break continue local export readonly declare typeset unset shift source trap eval exec set shopt alias')],
  ['call',kw('echo printf cd pwd read test grep egrep sed awk find xargs cat head tail less sort uniq wc cut tr tee ls rm cp mv mkdir rmdir touch chmod chown ln curl wget tar gzip zip unzip ssh scp rsync git docker systemctl journalctl sudo apt dnf pacman pip python python3 node npm kill ps env which date sleep basename dirname mktemp true false')],
  ['attr',String.raw`(?<=[\s(])--?[A-Za-z][\w-]*`],
  ['number',String.raw`(?<![\w.-])\d+(?![\w.])`],
]);
const SYN_EXT={py:'python',pyw:'python',pyi:'python',js:'js',mjs:'js',cjs:'js',jsx:'js',ts:'js',tsx:'js',mts:'js',cts:'js',json:'json',jsonc:'json',webmanifest:'json',
  html:'markup',htm:'markup',xhtml:'markup',xml:'markup',svg:'markup',vue:'markup',css:'css',scss:'css',less:'css',ps1:'powershell',psm1:'powershell',psd1:'powershell',
  sh:'bash',bash:'bash',zsh:'bash',ksh:'bash',bats:'bash',bashrc:'bash',zshrc:'bash',profile:'bash',bash_profile:'bash',bash_aliases:'bash'};
function syntaxFor(name,text){
  const base=name.split('/').pop().toLowerCase(),lang=SYN_EXT[fileExt(base)]||SYN_EXT[base.replace(/^\./,'')];
  if(lang)return lang;
  const bang=/^#!.*/.exec(text)?.[0]||'';
  return /\b(?:ba|z|k|da)?sh\b/.test(bang)?'bash':/python/.test(bang)?'python':/pwsh|powershell/i.test(bang)?'powershell':/\bnode\b/.test(bang)?'js':'';
}
