/* Formulas (hub 1.302.0, docs/easier-to-read.md): common TeX to MathML, which browsers draw by themselves: no library, no font, nothing fetched.
   rdTex(text) reads the text and gives a tree [tag, attributes, children or text], or null when it holds anything that is not known here: then the
   formula stays as it was written. rdMath(text, display) makes the nodes, with createElementNS and text nodes only; a file is untrusted, so no
   address, no colour and no size from it is taken over. No page is needed to read a formula, so portal_tests/easier_to_read_test.js runs it in node.
   Every top-level name starts with rd or RD. */
const RD_TEX_MAX=6000,RD_TEX_DEPTH=40;
const rdPairs=s=>s.trim().split(/\s+/).map(x=>{const i=x.indexOf(':');return [x.slice(0,i),x.slice(i+1)]});
const RD_GREEK=new Map(rdPairs('alpha:α beta:β gamma:γ delta:δ epsilon:ϵ varepsilon:ε zeta:ζ eta:η theta:θ vartheta:ϑ iota:ι kappa:κ varkappa:ϰ lambda:λ mu:μ nu:ν xi:ξ omicron:ο pi:π varpi:ϖ rho:ρ varrho:ϱ sigma:σ varsigma:ς tau:τ upsilon:υ phi:ϕ varphi:φ chi:χ psi:ψ omega:ω Gamma:Γ Delta:Δ Theta:Θ Lambda:Λ Xi:Ξ Pi:Π Sigma:Σ Upsilon:Υ Phi:Φ Psi:Ψ Omega:Ω infty:∞ partial:∂ nabla:∇ ell:ℓ hbar:ℏ Re:ℜ Im:ℑ aleph:ℵ beth:ℶ wp:℘ emptyset:∅ varnothing:∅ imath:ı jmath:ȷ top:⊤ bot:⊥ angle:∠ triangle:△ square:□ Box:□ blacksquare:■ checkmark:✓ degree:° prime:′ dagger:† ddagger:‡ S:§ P:¶ pounds:£ clubsuit:♣ diamondsuit:♢ heartsuit:♡ spadesuit:♠ sharp:♯ flat:♭ natural:♮'));
const RD_OPS=new Map(rdPairs('times:× cdot:⋅ div:÷ pm:± mp:∓ ast:∗ star:⋆ circ:∘ bullet:∙ oplus:⊕ ominus:⊖ otimes:⊗ oslash:⊘ odot:⊙ cap:∩ cup:∪ uplus:⊎ sqcap:⊓ sqcup:⊔ wedge:∧ land:∧ vee:∨ lor:∨ setminus:∖ smallsetminus:∖ amalg:⨿ diamond:⋄ wr:≀ neg:¬ lnot:¬ forall:∀ exists:∃ nexists:∄ '
  +'leq:≤ le:≤ geq:≥ ge:≥ neq:≠ ne:≠ ll:≪ gg:≫ lll:⋘ ggg:⋙ leqslant:⩽ geqslant:⩾ lesssim:≲ gtrsim:≳ equiv:≡ sim:∼ simeq:≃ approx:≈ approxeq:≊ cong:≅ propto:∝ asymp:≍ doteq:≐ triangleq:≜ coloneqq:≔ prec:≺ succ:≻ preceq:⪯ succeq:⪰ '
  +'in:∈ notin:∉ ni:∋ subset:⊂ supset:⊃ subseteq:⊆ supseteq:⊇ subsetneq:⊊ supsetneq:⊋ nsubseteq:⊈ sqsubseteq:⊑ sqsupseteq:⊒ mid:∣ nmid:∤ parallel:∥ nparallel:∦ perp:⊥ vdash:⊢ dashv:⊣ models:⊨ vDash:⊨ Vdash:⊩ therefore:∴ because:∵ '
  +'to:→ rightarrow:→ leftarrow:← gets:← leftrightarrow:↔ Rightarrow:⇒ implies:⟹ Leftarrow:⇐ impliedby:⟸ Leftrightarrow:⇔ iff:⟺ longrightarrow:⟶ longleftarrow:⟵ longleftrightarrow:⟷ Longrightarrow:⟹ Longleftarrow:⟸ Longleftrightarrow:⟺ mapsto:↦ longmapsto:⟼ hookrightarrow:↪ hookleftarrow:↩ uparrow:↑ downarrow:↓ updownarrow:↕ Uparrow:⇑ Downarrow:⇓ nearrow:↗ searrow:↘ swarrow:↙ nwarrow:↖ rightharpoonup:⇀ rightharpoondown:⇁ leftharpoonup:↼ rightleftharpoons:⇌ leadsto:⇝ rightsquigarrow:⇝ '
  +'ldots:… dots:… dotsc:… dotsb:⋯ cdots:⋯ vdots:⋮ ddots:⋱ colon:: lbrace:{ rbrace:} lbrack:[ rbrack:] langle:⟨ rangle:⟩ lfloor:⌊ rfloor:⌋ lceil:⌈ rceil:⌉ vert:| lvert:| rvert:| Vert:‖ lVert:‖ rVert:‖ backslash:\\ surd:√'));
const RD_BIG=new Map(rdPairs('sum:∑ prod:∏ coprod:∐ bigcup:⋃ bigcap:⋂ bigsqcup:⨆ bigvee:⋁ bigwedge:⋀ bigoplus:⨁ bigotimes:⨂ bigodot:⨀ biguplus:⨄')),RD_INT=new Map(rdPairs('int:∫ iint:∬ iiint:∭ oint:∮ oiint:∯'));
const RD_FUNCS=new Set('sin cos tan cot sec csc arcsin arccos arctan sinh cosh tanh coth log ln lg exp deg dim ker hom arg'.split(' ')),RD_LIMS=new Map(rdPairs('lim:lim max:max min:min sup:sup inf:inf limsup:lim|sup liminf:lim|inf argmax:arg|max argmin:arg|min det:det gcd:gcd Pr:Pr'));
const RD_SPACE={',':.1667,':':.2222,'>':.2222,';':.2778,'!':-.1667,' ':.25,quad:1,qquad:2,enspace:.5,thinspace:.1667,medspace:.2222,thickspace:.2778,negthinspace:-.1667};
const RD_ACCENT=new Map(rdPairs('hat:^ widehat:^ bar:¯ overline:¯ vec:→ overrightarrow:→ overleftarrow:← dot:˙ ddot:¨ tilde:~ widetilde:~ check:ˇ breve:˘ acute:´ grave:` mathring:˚ overbrace:⏞')),RD_UNDER=new Map(rdPairs('underline:_ underbrace:⏟')),RD_WIDE=new Set('widehat overline overrightarrow overleftarrow widetilde overbrace underline underbrace'.split(' '));
const RD_FENCES={matrix:['',''],smallmatrix:['',''],pmatrix:['(',')'],bmatrix:['[',']'],Bmatrix:['{','}'],vmatrix:['|','|'],Vmatrix:['‖','‖'],cases:['{',''],rcases:['','}'],array:['','']};
const RD_LINES=new Set('aligned align align* alignat split gathered gather gather* equation equation* eqnarray eqnarray* multline multline*'.split(' '));
/* Letters of another kind are characters of their own in Unicode: [capital A, small a, zero], and the few that stand elsewhere. */
const RD_ALPHA={bf:[0x1D400,0x1D41A,0x1D7CE],bi:[0x1D468,0x1D482,0x1D7CE],bb:[0x1D538,0x1D552,0x1D7D8],cal:[0x1D49C,0x1D4B6,0],frak:[0x1D504,0x1D51E,0],sf:[0x1D5A0,0x1D5BA,0x1D7E2],tt:[0x1D670,0x1D68A,0x1D7F6]};
const RD_ODD={bb:{C:'ℂ',H:'ℍ',N:'ℕ',P:'ℙ',Q:'ℚ',R:'ℝ',Z:'ℤ'},cal:{B:'ℬ',E:'ℰ',F:'ℱ',H:'ℋ',I:'ℐ',L:'ℒ',M:'ℳ',R:'ℛ',e:'ℯ',g:'ℊ',o:'ℴ'},frak:{C:'ℭ',H:'ℌ',I:'ℑ',R:'ℜ',Z:'ℨ'}};
const RD_FONT={mathbf:'bf',boldsymbol:'bi',bm:'bi',mathbb:'bb',Bbb:'bb',mathcal:'cal',mathscr:'cal',mathfrak:'frak',mathsf:'sf',mathtt:'tt',mathrm:'rm',mathit:'it',mathnormal:'it'};
function rdLetter(ch,font){
  if(RD_ODD[font]&&RD_ODD[font][ch])return RD_ODD[font][ch];
  const a=RD_ALPHA[font];if(!a)return ch;const c=ch.charCodeAt(0);
  return ch.length>1?ch:c>=65&&c<=90?String.fromCodePoint(a[0]+c-65):c>=97&&c<=122?String.fromCodePoint(a[1]+c-97):c>=48&&c<=57&&a[2]?String.fromCodePoint(a[2]+c-48):ch;
}
/** The tree of one formula, ['mrow', {}, [...]], or null. */
function rdTex(text){
  const src=String(text);if(!src.trim()||src.length>RD_TEX_MAX)return null;
  const toks=src.match(/\\operatorname\*|\\[A-Za-z]+|\\[\s\S]|\d+(?:\.\d+)?|\s+|[\s\S]/gu)||[];let at=0;
  const no=()=>{throw null},peek=()=>{while(at<toks.length&&/^\s/.test(toks[at]))at++;return toks[at]},next=()=>{const t=peek();if(t===undefined)no();at++;return t};
  const mo=(t,o)=>['mo',o||{},t],row=l=>l.length===1?l[0]:['mrow',{},l];
  const raw=()=>{   // the words of \text{...}: as they stand, one level of braces, nothing else known in them
    if(next()!=='{')no();let s='',deep=1;
    for(;;){const t=toks[at++];if(t===undefined)no();if(t==='{')deep++;else if(t==='}'){if(!--deep)return s}else if(t[0]==='\\'){if(/^\\[ %$&#_{}]$/.test(t))s+=t[1];else no()}else if(t==='$')no();else s+=t.replace(/\s+/g,' ')}
  };
  const arg=(d,font)=>{const t=peek();if(t==='{'){at++;return row(list(d+1,'}',font))}if(t===undefined||/^[}&^_]$/.test(t))no();if(/^\d/.test(t)&&t.length>1){toks[at]=t.slice(1);return ['mn',{},rdLetter(t[0],font)]}return atom(d+1,font)};
  const delim=()=>{const t=next();if(t==='.')return '';if(/^[()[\]|/]$/.test(t))return t;if(t==='<')return '⟨';if(t==='>')return '⟩';if(t==='\\{')return '{';if(t==='\\}')return '}';if(t==='\\|')return '‖';const o=t[0]==='\\'&&RD_OPS.get(t.slice(1));if(o&&/^[{}[\]⟨⟩⌊⌋⌈⌉|‖\\↑↓↕⇑⇓]$/.test(o))return o;return no()};
  const env=(name,d)=>{
    if(name==='array'||name==='alignat'){if(peek()!=='{')no();while(next()!=='}');}
    const rows=[[]];
    for(;;){
      const cell=list(d+1,'cell');rows[rows.length-1].push(row(cell));const t=next();
      if(t==='&')continue;
      if(t==='\\\\'){if(peek()==='['&&/^\s*-?[\d.]+\s*(pt|em|ex|mm|cm)\]/.test(toks.slice(at+1,at+8).join('')))while(next()!==']');rows.push([]);continue}
      if(t==='\\end'){if(raw()!==name)no();break}
      no();
    }
    const last=rows[rows.length-1];if(rows.length>1&&last.length===1&&last[0][0]==='mrow'&&!last[0][2].length)rows.pop();
    const f=RD_FENCES[name],lines=RD_LINES.has(name),t=['mtable',{class:lines?'rd-lines'+(/^(gather|equation|multline)/.test(name)?' rd-mid':''):/cases$/.test(name)?'rd-cases':'',...(lines?{displaystyle:'true'}:{})},rows.map(r=>['mtr',{},r.map(c=>['mtd',{},[c]])])];
    return f&&(f[0]||f[1])?['mrow',{},[...(f[0]?[mo(f[0],{stretchy:'true'})]:[]),t,...(f[1]?[mo(f[1],{stretchy:'true'})]:[])]]:t;
  };
  const command=(c,d,font)=>{
    if(RD_GREEK.has(c)){const g=RD_GREEK.get(c);return ['mi',/^[A-Z]/.test(c)||font==='rm'?{mathvariant:'normal'}:{},g]}
    if(RD_OPS.has(c)){const o=RD_OPS.get(c);return mo(o,/^[{}[\]⟨⟩⌊⌋⌈⌉|‖]$/.test(o)?{stretchy:'false'}:{})}
    if(RD_BIG.has(c))return Object.assign(mo(RD_BIG.get(c),{movablelimits:'true',largeop:'true'}),{lims:true});
    if(RD_INT.has(c))return mo(RD_INT.get(c),{largeop:'true'});
    if(RD_FUNCS.has(c))return Object.assign(['mi',{},c],{func:true});
    if(RD_LIMS.has(c))return Object.assign(mo(RD_LIMS.get(c).replace('|',' '),{movablelimits:'true',form:'prefix',lspace:'0',rspace:'0'}),{lims:true,func:true});
    if(Object.hasOwn(RD_FONT,c)){const x=arg(d,RD_FONT[c]);return x}
    if(RD_ACCENT.has(c)||RD_UNDER.has(c)){
      const up=RD_ACCENT.has(c),x=arg(d,font),n=[up?'mover':'munder',up&&!/brace$/.test(c)?{accent:'true'}:{},[x,mo(up?RD_ACCENT.get(c):RD_UNDER.get(c),{stretchy:String(RD_WIDE.has(c))})]];
      return /brace$/.test(c)?Object.assign(n,{lims:true}):n;
    }
    if(Object.hasOwn(RD_SPACE,c))return ['mspace',{width:RD_SPACE[c]+'em'},[]];
    switch(c){
      case 'frac':case 'dfrac':case 'tfrac':case 'cfrac':{const a=arg(d,font),b=arg(d,font),f=['mfrac',{},[a,b]];return c==='frac'?f:['mstyle',{displaystyle:String(c!=='tfrac')},[f]]}
      case 'binom':case 'dbinom':case 'tbinom':{const a=arg(d,font),b=arg(d,font);return ['mrow',{},[mo('('),['mfrac',{linethickness:'0'},[a,b]],mo(')')]]}
      case 'sqrt':{let r=null;if(peek()==='['){at++;r=row(list(d+1,']',font))}const x=arg(d,font);return r?['mroot',{},[x,r]]:['msqrt',{},[x]]}
      case 'left':{
        const a=delim(),parts=[];for(;;){parts.push(...list(d+1,'right',font));const t=next();if(t==='\\middle'){parts.push(mo(delim(),{stretchy:'true'}));continue}if(t!=='\\right')no();break}
        const b=delim();return ['mrow',{},[...(a?[mo(a,{stretchy:'true',form:'prefix'})]:[]),...parts,...(b?[mo(b,{stretchy:'true',form:'postfix'})]:[])]];
      }
      case 'text':case 'textrm':case 'textnormal':case 'mbox':case 'textit':case 'textbf':case 'texttt':{const t=raw();return ['mtext',c==='textbf'?{class:'rd-b'}:c==='textit'?{class:'rd-i'}:{},t.replace(/^ | $/g,String.fromCharCode(160))]}
      case 'operatorname':case 'operatorname*':{const t=raw();if(!/^[\w\s-]+$/.test(t))no();return c.endsWith('*')?Object.assign(mo(t,{movablelimits:'true',form:'prefix',lspace:'0',rspace:'0'}),{lims:true,func:true}):Object.assign(['mi',{mathvariant:'normal'},t],{func:true})}
      case 'begin':{const n=raw();if(!Object.hasOwn(RD_FENCES,n)&&!RD_LINES.has(n))no();return env(n,d+1)}
      case 'overset':case 'stackrel':{const a=arg(d,font),b=arg(d,font);return ['mover',{},[b,a]]}
      case 'underset':{const a=arg(d,font),b=arg(d,font);return ['munder',{},[b,a]]}
      case 'xrightarrow':case 'xleftarrow':{const a=arg(d,font);return ['mover',{},[mo(c==='xrightarrow'?'→':'←',{stretchy:'true'}),['mpadded',{lspace:'.4em',width:'+.8em'},[a]]]]}
      case 'not':{const x=atom(d+1,font);if(x[0]!=='mo'||typeof x[2]!=='string')no();return mo(x[2]+String.fromCharCode(0x338))}
      case 'bmod':return mo('mod',{lspace:'.25em',rspace:'.25em'});
      case 'pmod':{const x=arg(d,font);return ['mrow',{},[['mspace',{width:'.6em'},[]],mo('('),['mi',{},'mod'],['mspace',{width:'.3em'},[]],x,mo(')')]]}
      case 'boxed':return ['mrow',{class:'rd-boxed'},[arg(d,font)]];
      case 'tag':return ['mtext',{class:'rd-tag'},String.fromCharCode(160,160)+'('+raw()+')'];
      case 'substack':{if(next()!=='{')no();const rows=[];for(;;){rows.push(row(list(d+1,'cell')));const t=next();if(t==='}')break;if(t!=='\\\\')no()}return ['mtable',{class:'rd-mid rd-stack'},rows.map(r=>['mtr',{},[['mtd',{},[r]]]])]}
    }
    const big=/^([bB]ig{1,2})[lrm]?$/.exec(c);if(big){const n={big:1.2,Big:1.8,bigg:2.4,Bigg:3}[big[1]],x=delim();return mo(x,{minsize:n+'em',maxsize:n+'em',stretchy:'true'})}
    return no();
  };
  const atom=(d,font)=>{
    if(d>RD_TEX_DEPTH)no();
    const t=next();
    if(t==='{')return row(list(d+1,'}',font));
    if(/^\d/.test(t))return ['mn',{},[...t].map(x=>rdLetter(x,font)).join('')];
    if(t[0]==='\\'&&t.length>1){
      if(/^\\[%$&#_]$/.test(t))return ['mi',{mathvariant:'normal'},t[1]];
      if(t==='\\{'||t==='\\}')return mo(t[1],{stretchy:'false'});if(t==='\\|')return mo('‖',{stretchy:'false'});
      if(/^\\\s$/.test(t))return ['mspace',{width:'.25em'},[]];
      return command(t.slice(1),d,font);
    }
    if(/^\p{L}$/u.test(t))return ['mi',font==='rm'?{mathvariant:'normal'}:{},rdLetter(t,font)];
    if(t==='~')return ['mspace',{width:'.33em'},[]];
    if(/^[}&^_$#\\]$/.test(t))return no();
    if(/^[()[\]|]$/.test(t))return mo(t,{stretchy:'false'});
    return mo(t==='-'?'−':t==='*'?'∗':t,t==='/'?{stretchy:'false',lspace:'0',rspace:'0'}:t===':'?{lspace:'.22em',rspace:'.22em'}:{});
  };
  /* Atoms with what stands above and below them, up to what ends this part: a bracket (taken), 'cell' (& \\ \end }, left there), 'right' or the end. */
  const list=(d,end,font)=>{
    if(d>RD_TEX_DEPTH)no();
    const out=[];let style=null;
    const done=()=>{if(!style)return out;return [...out.slice(0,style.at),['mstyle',{displaystyle:style.on},out.slice(style.at)]]};
    for(;;){
      const t=peek();
      if(t===undefined){if(end!=='')no();return done()}
      if(t===end){at++;return done()}
      if(end==='cell'&&(t==='&'||t==='\\\\'||t==='\\end'||t==='}'))return done();
      if(end==='right'&&(t==='\\right'||t==='\\middle'))return done();
      if(end===''&&t==='\\\\'&&d===0)return done();
      if(t==='\\displaystyle'||t==='\\textstyle'){at++;if(style)no();style={at:out.length,on:String(t==='\\displaystyle')};continue}
      if(t==='\\limits'||t==='\\nolimits')no();   // it belongs behind an operator, where it is taken below
      if(t==='\\nonumber'||t==='\\notag'||t==='\\hline'){at++;continue}
      let x=t==='^'||t==='_'?['mrow',{},[]]:t==="'"?no():atom(d,font),lims=!!x.lims,force=null,sub=null,sup=null;const func=!!x.func;
      for(;;){
        const s=peek();
        if(s==='\\limits'||s==='\\nolimits'){at++;force=s==='\\limits';continue}
        if(s==="'"){let n='';while(peek()==="'"){at++;n+='′'}if(sup)no();sup=mo(n);if(peek()==='^'){at++;sup=['mrow',{},[sup,arg(d+1,font)]]}continue}
        if(s==='^'&&!sup){at++;sup=arg(d+1,font);continue}
        if(s==='_'&&!sub){at++;sub=arg(d+1,font);continue}
        if(s==='^'||s==='_')no();
        break;
      }
      if(force!==null){if(x[0]!=='mo')no();lims=force;if(!force)delete x[1].movablelimits;else x[1].movablelimits='false'}
      if(sub||sup){const kids=[x,...(sub?[sub]:[]),...(sup?[sup]:[])];x=lims?[sub&&sup?'munderover':sub?'munder':'mover',{},kids]:[sub&&sup?'msubsup':sub?'msub':'msup',{},kids]}
      out.push(x);
      if(func){const n=peek();if(n!==undefined&&!/^[()[\]{}^_,;:.&=+\-|]$|^\\(\\|left|right|end|[,:;! ]|[bB]ig)/.test(n))out.push(['mspace',{width:'.1667em'},[]])}
    }
  };
  try{
    const rows=[];for(;;){rows.push(list(0,'',''));if(peek()===undefined)break;at++}
    if(rows.length>1&&!rows[rows.length-1].length)rows.pop();
    return rows.length===1?['mrow',{},rows[0]]:['mtable',{class:'rd-lines rd-mid',displaystyle:'true'},rows.map(r=>['mtr',{},[['mtd',{},[row(r)]]]])];
  }catch(e){if(e===null||e instanceof RangeError)return null;throw e}
}
const RD_MATHML='http://www.w3.org/1998/Math/MathML';
/** A formula as a <math> node, or null: not known here, or a browser that draws none. */
function rdMath(text,display){
  if(typeof MathMLElement==='undefined')return null;
  const tree=rdTex(text);if(!tree)return null;
  const make=([tag,attrs,kids])=>{
    const n=document.createElementNS(RD_MATHML,tag);for(const k of Object.keys(attrs))if(attrs[k])n.setAttribute(k,attrs[k]);
    if(typeof kids==='string')n.append(document.createTextNode(kids));else for(const k of kids)n.append(make(k));
    return n;
  };
  const m=make(['math',display?{display:'block',alttext:text.trim()}:{alttext:text.trim()},[tree]]);return m;
}
/** Words between two dollar signs, not a formula: "$5 and $" and the like. */
function rdProse(t){return /(^|\s)(and|or|to|for|per|the|of|is|was|with|from|plus|than|but|by|at|on|each|versus|vs\.?)(\s|$)/i.test(t.replace(/\\[A-Za-z]+\s*\{[^{}]*\}/g,' x '))||/^\s*\d[\d.,]*\s*[,;]\s/.test(t)}
if(typeof module!=='undefined'&&module.exports)module.exports={rdTex,rdProse};
