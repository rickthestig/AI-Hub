/* Bring in, the reading half (hub 1.250.0; docs/bring-in.md): turns rule files and chat exports into pieces a person picks from. Pure: text or a file
   in, plain objects out, no page and no hub. static/js/bring-in.js draws them; portal_tests/bring_in_read_test.js tests this in node.
   A chat export can be hundreds of megabytes and holds private life, so it is read here, in the browser, in a worker of its own when there is one
   (the last lines of this file: the same script is that worker), and only what a person ticks goes anywhere.
   Everything read here was written by somebody, perhaps not by the person: it is data. Nothing here decides to save anything.
   Every top-level name starts with bringIn or BRING_IN. */
const BRING_IN_TEXT_MAX=12000,BRING_IN_NAME_MAX=80,BRING_IN_PIECES_MAX=2000,BRING_IN_FILE_MAX=5e6,BRING_IN_UNPACK_MAX=200e6,BRING_IN_WISH_MAX=300,BRING_IN_WISHES_MAX=100;
const BRING_IN_KIT=['<!-- AI-HUB-KIT:BEGIN -->','<!-- AI-HUB-KIT:END -->'];   // what the Agent Kit writes into these files itself (builtin/agent-kit/install_kit.py)

/* ---- small things ---- */
/** The first n characters, never half an emoji. */
function bringInCut(text,n){if(text.length<=n)return text;let end=n;const c=text.charCodeAt(end-1);if(c>=0xD800&&c<=0xDBFF)end--;return text.slice(0,end)}
/** A lone half of an emoji cannot be stored: a text cut by another program may hold one. */
function bringInWhole(text){return typeof text.toWellFormed==='function'?text.toWellFormed():[...text].map(c=>c.length===1&&c>=String.fromCharCode(0xD800)&&c<=String.fromCharCode(0xDFFF)?String.fromCharCode(0xFFFD):c).join('')}
const BRING_IN_BOM=new RegExp('^'+String.fromCharCode(0xFEFF));
const bringInChar=n=>String.fromCodePoint(n),bringInRange=(a,b)=>bringInChar(a)+(a===b?'':'-'+bringInChar(b));
/* What nobody sees on a page: the characters hubstore/planted.py names, without the joiners emoji and Persian or Indic writing need. */
const BRING_IN_UNSEEN=new RegExp('['+[[0xAD,0xAD],[0x34F,0x34F],[0x61C,0x61C],[0x115F,0x1160],[0x17B4,0x17B5],[0x180B,0x180E],[0x200B,0x200B],[0x200E,0x200F],[0x202A,0x202E],[0x2060,0x206F],[0x3164,0x3164],[0xFEFF,0xFEFF],[0xFFA0,0xFFA0],[0xE0000,0xE01EF]].map(x=>bringInRange(...x)).join('')+']','gu');
/** The text with what nobody sees written out: [U+200B]. */
function bringInSeen(text){return text.replace(BRING_IN_UNSEEN,c=>'[U+'+c.codePointAt(0).toString(16).toUpperCase().padStart(4,'0')+']')}
function bringInBare(text){return text.replace(BRING_IN_UNSEEN,'')}
function bringInFlat(text){return text.replace(/\s+/g,' ').trim()}

/* ---- secrets: hubstore/redact.py's patterns, in its order (KE[Y] and the like only keep portal_tests/private_names_test.js from taking a word
   for a call; hub_tests/bring_in_cases.py holds the two together) ---- */
const BRING_IN_MARK='[redacted]',BRING_IN_SECRETS=[
  [/-----BEGIN [A-Z0-9 ]*PRIVATE KE[Y](?: BLOCK)?-----[\s\S]*?(?:-----END [A-Z0-9 ]*PRIVATE KE[Y](?: BLOCK)?-----|$(?![\s\S]))/g,'[redacted private key]'],
  [/\b(authorization|proxy-authorization)(\s*[:=]\s*)(?:(bearer|basic|token|digest)\s+)?[^\s,;'"]+/gi,(m,a,b,c)=>a+b+(c?c+' ':'')+BRING_IN_MARK],
  [/\b(bearer)\s+[A-Za-z0-9._~+/=-]{8,}/gi,(m,a)=>a+' '+BRING_IN_MARK],
  ...[/\baih_[A-Za-z0-9_-]{16,}/g,/\b(?:gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,})/g,/\bglpat-[A-Za-z0-9_-]{20,}/g,/\bsk-[A-Za-z0-9_-]{20,}/g,/\b[sr]k_(?:live|test)_[A-Za-z0-9]{16,}/g,
    /\bxox[abposr]-[A-Za-z0-9-]{10,}/g,/https:\/\/hooks\.slack\.com\/services\/[A-Za-z0-9]+\/[A-Za-z0-9]+\/[A-Za-z0-9]{8,}/g,/https:\/\/(?:canary\.|ptb\.)?discord(?:app)?\.com\/api\/webhooks\/\d+\/[A-Za-z0-9_-]{20,}/g,
    /\b(?:AKIA|ASIA)[0-9A-Z]{16}/g,/\bAIza[0-9A-Za-z_-]{35}/g,/\bGOCSPX-[A-Za-z0-9_-]{20,}/g,/\bnpm_[A-Za-z0-9]{36}/g,/\bhf_[A-Za-z0-9]{30,}/g,/\bSG\.[A-Za-z0-9_-]{16,200}\.[A-Za-z0-9_-]{16,}/g,
    /\b\d{8,10}:AA[A-Za-z0-9_-]{33}\b/g,/\beyJ[A-Za-z0-9_-]{8,4000}\.eyJ[A-Za-z0-9_-]{8,8000}\.[A-Za-z0-9_-]{8,}/g].map(p=>[p,BRING_IN_MARK]),
  [/\b([a-z][a-z0-9+.-]{0,30}:\/\/)[^/\s:@]+:[^/\s@]+@/gi,(m,a)=>a+BRING_IN_MARK+'@'],
  [/((?:password|passwd|passphrase|secret|token|api[_-]?key|access[_-]?key|private[_-]?key|client[_-]?secret|credentials?)[A-Za-z0-9_.-]{0,100})(\s*[:=]\s*)(["']?)(?!\[redacted)([^\s"',;)}\]]{4,})/gi,(m,a,b,c)=>a+b+c+BRING_IN_MARK]];
/** The text with everything that looks like a password or a key taken out. */
function bringInBlank(text){for(const [p,to] of BRING_IN_SECRETS)text=text.replace(p,to);return text}

/* ---- rule files: Markdown and the little that comes in front of it ---- */
function bringInUnquote(v){v=v.trim();const m=/^(["'])([\s\S]*)\1$/.exec(v);return m?m[2]:v}
/** The lines between --- and --- at the top (.mdc, .instructions.md): {body, meta}. Only plain names, values and short lists are read. */
function bringInFront(text){
  const m=/^---[ \t]*\n([\s\S]*?)\n---[ \t]*(?:\n|$)/.exec(text);
  if(!m||!/^[\w-]+[ \t]*:/m.test(m[1]))return {body:text,meta:{}};
  const meta=Object.create(null);let last='';
  for(const line of m[1].split('\n')){
    const kv=/^([\w-]+)[ \t]*:[ \t]*(.*)$/.exec(line),item=/^[ \t]*-[ \t]+(.+)$/.exec(line);
    if(kv){last=kv[1].toLowerCase();meta[last]=/^\[.*\]$/.test(kv[2].trim())?kv[2].trim().slice(1,-1).split(',').map(bringInUnquote).filter(Boolean):bringInUnquote(kv[2])}
    else if(item&&last){if(!Array.isArray(meta[last]))meta[last]=meta[last]?[meta[last]]:[];meta[last].push(bringInUnquote(item[1]))}
  }
  return {body:text.slice(m[0].length),meta};
}
/** The hub's own block leaves: the hub writes it, and it is in every agent's rules already. */
function bringInNoKit(text){
  let cut=0;
  for(;;){
    const a=text.indexOf(BRING_IN_KIT[0]);if(a<0)return {text,cut};
    const b=text.indexOf(BRING_IN_KIT[1],a);
    text=text.slice(0,a)+(b<0?'':text.slice(b+BRING_IN_KIT[1].length));cut++;
  }
}
const BRING_IN_FENCE=/^ {0,3}(`{3,}|~{3,})(.*)$/;
/** Which lines are inside a fenced block (the fence lines too), so a # or a - in code is not taken for a heading or a list. */
function bringInFenced(lines){
  const inside=[];let open='';
  for(const l of lines){
    const m=BRING_IN_FENCE.exec(l);
    if(open){inside.push(true);if(m&&m[1][0]===open[0]&&m[1].length>=open.length&&!m[2].trim())open=''}
    else if(m&&!(m[1][0]==='`'&&m[2].includes('`'))){open=m[1];inside.push(true)}
    else inside.push(false);
  }
  return inside;
}
const BRING_IN_PLAIN_HEAD=/^(?:the |our |my |general |project )*(?:rules?|notes?|guidelines?|instructions?|agents?|claude|gemini|cursor ?rules?|copilot|codex|memor(?:y|ies)|readme|overview)(?:[ .:-]*(?:md|for .*|code|instructions|rules))?$/i;
const bringInHeadText=t=>bringInFlat(t.replace(/\s+#+\s*$/,'').replace(/[*_`]+/g,'').replace(/\[([^\]]*)\]\([^)]*\)/g,'$1'));
/** The text by headings: [{heads: [the headings above it, outermost first], lines, fenced, line: its first line's number}]. */
function bringInSections(text){
  const lines=text.split('\n'),fenced=bringInFenced(lines),out=[],heads=[];
  let cur={heads:[],lines:[],fenced:[],line:1};
  const start=(level,title,at)=>{
    out.push(cur);heads.length=Math.min(heads.length,level-1);while(heads.length<level-1)heads.push('');heads.push(bringInHeadText(title));
    cur={heads:heads.filter(Boolean),lines:[],fenced:[],line:at+1};
  };
  for(let i=0;i<lines.length;i++){
    const l=lines[i],m=!fenced[i]&&/^ {0,3}(#{1,6})(?:[ \t]+(.*))?$/.exec(l);
    if(m){start(m[1].length,m[2]||'',i+1);continue}
    const under=!fenced[i]&&/^ {0,3}(=+|-{2,})[ \t]*$/.exec(l),n=cur.lines.length;   // a heading with a line under it: one line of plain text over = or -
    if(under&&n&&cur.lines[n-1].trim()&&!cur.fenced[n-1]&&(n===1||!cur.lines[n-2].trim())&&!/^ {0,3}(?:[-*+>|]|\d+[.)])/.test(cur.lines[n-1])){
      const title=cur.lines.pop();cur.fenced.pop();start(under[1][0]==='='?1:2,title,i+1);continue;
    }
    cur.lines.push(l);cur.fenced.push(!!fenced[i]);
  }
  out.push(cur);return out;
}
const BRING_IN_ITEM=/^( {0,3})(?:[-*+]|(\d{1,9})[.)])(?:[ \t]+(.*))?$/;
const bringInTrimLines=ls=>{let a=0,b=ls.length;while(a<b&&!ls[a].trim())a++;while(b>a&&!ls[b-1].trim())b--;return ls.slice(a,b)};
/** A section as blocks: {items: true, numbered, list: [[lines of an item]]} and {lines} for what stands between lists. */
function bringInBlocks(sec){
  const blocks=[];let list=null,text=[];
  const flush=()=>{const t=bringInTrimLines(text);if(t.length)blocks.push({lines:t});text=[]};
  for(let i=0;i<sec.lines.length;i++){
    const l=sec.lines[i],m=!sec.fenced[i]&&BRING_IN_ITEM.exec(l),rule=!sec.fenced[i]&&/^ {0,3}([-*_])(?:[ \t]*\1){2,}[ \t]*$/.test(l);
    if(m&&!rule&&(!list||m[1].length<=list.indent+1)){
      if(!list){flush();list={items:true,numbered:m[2]!==undefined,indent:m[1].length,list:[]};blocks.push(list)}
      list.list.push([m[3]||'']);continue;
    }
    if(list){
      const last=list.list[list.list.length-1],blank=!last[last.length-1].trim();
      if(!l.trim()||sec.fenced[i]||/^[ \t]{2,}/.test(l)||(!blank&&!rule)){last.push(l.replace(/^(?: {2,4}|\t)/,''));continue}
      list=null;
    }
    if(rule)flush();else text.push(l);
  }
  flush();
  for(const b of blocks)if(b.items)b.list=b.list.map(x=>bringInTrimLines(x)).filter(x=>x.length);
  return blocks;
}
const BRING_IN_COMMAND=/^(?:[$>#]\s+)?(?:sudo\s+)?(?:\.{1,2}\/[\w./-]+|(?:npm|npx|pnpm|yarn|bun|node|deno|python3?|pip3?|uv|poetry|pytest|make|cmake|cargo|go|git|gh|docker|docker-compose|podman|kubectl|helm|terraform|cd|ls|cp|mv|rm|mkdir|cat|echo|export|source|curl|wget|ssh|scp|rsync|brew|apt|apt-get|bundle|rake|rails|php|composer|mvn|gradle|dotnet|swift|flutter|dart|just|task|tox|ruff|black|eslint|tsc|vite|jest|psql|sqlite3|systemctl|chmod|sh|bash|zsh)\b)[^.!?]*(?:[.!?](?=\S)[^.!?]*)*$/;
const BRING_IN_TREE=/^\s*(?:[│├└─|`+ \t]*[├└]|[│|]\s|[\w.@-]+\/(?:\s|$)|[\w@-]+\.[a-z]{1,5}(?:\s+#.*)?$)/;
/** Over four lines of nothing but commands, or a tree of files: better kept in the file, where the agent that works there reads it. */
function bringInCommands(body){
  const lines=body.split('\n'),fenced=bringInFenced(lines);let hits=0,prose=0;
  lines.forEach((l,i)=>{
    const t=l.trim();if(!t||(fenced[i]&&BRING_IN_FENCE.test(l)))return;
    const item=t.replace(/^(?:[-*+]|\d+[.)])\s+/,''),code=/^`[^`]+`/.exec(item);
    if(fenced[i]?(BRING_IN_COMMAND.test(t)||BRING_IN_TREE.test(l)||/^#/.test(t)):(code||BRING_IN_COMMAND.test(item)||BRING_IN_TREE.test(l)))hits++;
    else if(fenced[i]||!/:$/.test(t))prose++;
  });
  return hits>4&&prose===0;
}
/** A name from a text: its first words, without list marks and Markdown. */
function bringInName(text){
  const line=bringInBare(text).split('\n').map(l=>bringInFlat(l.replace(/^\s*(?:[-*+>]|\d+[.)]|#{1,6}|`{3,}.*|~{3,}.*)\s*/,'').replace(/[*_`]{1,3}/g,'').replace(/\[([^\]]*)\]\([^)]*\)/g,'$1'))).find(Boolean)||'';
  const first=/^(.{12,}?[^.\d][.!?])(?:\s|$)/.exec(line),s=(first?first[1]:line).replace(/[.:;,\s]+$/,'');
  if(s.length<=BRING_IN_NAME_MAX)return s;
  const cut=bringInCut(s,BRING_IN_NAME_MAX-1),at=cut.lastIndexOf(' ');return (at>40?cut.slice(0,at):cut).replace(/[.:;,\s]+$/,'')+String.fromCharCode(0x2026);
}
/** Names made unlike each other: with the heading they stood under, else a number. pieces: {name, heading, place} changed in place. */
function bringInUnlike(pieces){
  const key=(p,n)=>JSON.stringify([p.place||'',n.toLowerCase()]),used=new Map();
  for(const p of pieces)used.set(key(p,p.name),(used.get(key(p,p.name))||0)+1);
  const taken=new Set();
  for(const p of pieces){
    let n=p.name;
    if(used.get(key(p,n))>1&&p.heading&&!n.toLowerCase().startsWith(p.heading.toLowerCase()))n=bringInCut(p.heading+': '+n,150);
    const base=n;for(let i=2;taken.has(key(p,n));i++)n=base+' ('+i+')';
    taken.add(key(p,n));p.name=n;
  }
  return pieces;
}
/** A text over the limit in parts: at an empty line, else at a line, else at a character. */
function bringInParts(text,max){
  const out=[];
  while(text.length>max){
    const head=bringInCut(text,max);let at=head.lastIndexOf('\n\n');if(at<max/3)at=head.lastIndexOf('\n');if(at<max/3)at=head.lastIndexOf(' ');if(at<max/3)at=head.length;
    out.push(text.slice(0,at).trimEnd());text=text.slice(at).replace(/^\s+/,'');
  }
  if(text.trim())out.push(text);
  return out;
}
/* One rule file as pieces: {pieces: [{name, body, heading, line, commands}], imports: [files it names, not followed], kit: the hub's own blocks left
   out, more: pieces over the limit}. A section is one piece; six or more bullets with something to say each are one piece each, with the line that
   introduces them and the heading they stood under. A numbered list is steps, so it stays whole. */
function bringInPieces(source){
  let text=bringInWhole(String(source||'')).replace(BRING_IN_BOM,'').replace(/\r\n?/g,'\n');
  const kit=bringInNoKit(text),front=bringInFront(kit.text),meta=front.meta,out=[],imports=new Set();
  text=front.body;
  const only=m=>typeof m==='string'?m:Array.isArray(m)?m.join(', '):'';
  const globs=only(meta.globs)||only(meta.glob)||only(meta.applyto)||only(meta.paths),lasts=[];
  if(globs&&globs!=='**'&&globs!=='*')lasts.push('For files: '+globs);
  const secs=bringInSections(text).map(s=>({...s,lines:s.lines,has:s.lines.some(l=>l.trim())})),full=secs.filter(s=>s.has);
  const one=secs.filter(s=>s.heads.length===1).length,title=one===1&&secs.some(s=>s.heads.length>1);   // one heading over everything says what the file is, not what a rule is about
  const plain=h=>BRING_IN_PLAIN_HEAD.test(h);
  const add=(name,body,heading,line,under)=>{
    const tail=[...(under&&under.length?['Under: '+under.join(', ')]:[]),...lasts].join('\n'),room=BRING_IN_TEXT_MAX-(tail?tail.length+2:0);
    const parts=bringInParts(body,room);
    parts.forEach((b,i)=>out.push({name:i?bringInCut(name,BRING_IN_NAME_MAX-10)+' (part '+(i+1)+')':name,body:tail?b+'\n\n'+tail:b,heading,line,commands:bringInCommands(b)}));
  };
  for(const s of full){
    for(let i=0;i<s.lines.length;i++)if(!s.fenced[i])for(const m of s.lines[i].matchAll(/(?:^|\s)@((?:~|\.{1,2})?\/?[\w./-]*[\w-]\.(?:md|mdc|txt))\b/g))imports.add(m[1]);
    const above=s.heads.filter((h,i)=>!(i===0&&title&&s.heads.length>1)&&!plain(h)),own=s.heads[s.heads.length-1]||'',heading=above[above.length-1]||'';
    const blocks=bringInBlocks(s),lists=blocks.filter(b=>b.items&&!b.numbered),items=lists.flatMap(b=>b.list);
    const says=items.filter(x=>x.join(' ').split(/\s+/).filter(w=>/[\p{L}\p{N}]/u.test(w)).length>=3).length;
    const whole=bringInTrimLines(s.lines).join('\n');
    if(items.length>=6&&says>=items.length*0.8&&!bringInCommands(whole)){
      blocks.forEach((b,i)=>{
        if(b.items&&!b.numbered){
          const intro=i&&blocks[i-1].lines&&/:\s*$/.test(blocks[i-1].lines[blocks[i-1].lines.length-1])?blocks[i-1].lines[blocks[i-1].lines.length-1].trim():'';
          for(const x of b.list){const body=x.join('\n').trimEnd();if(body.trim())add(bringInName(body),intro?intro+'\n'+body:body,heading,s.line,above)}
          return;
        }
        const next=blocks[i+1],lines=b.items?b.list.map((x,n)=>(n+1)+'. '+x.join('\n   ')):next&&next.items&&!next.numbered&&/:\s*$/.test(b.lines[b.lines.length-1])?b.lines.slice(0,-1):b.lines;
        const body=bringInTrimLines(lines).join('\n');if(body.trim())add(bringInName(body),body,heading,s.line,above);
      });
      continue;
    }
    if(/^(?:@\S+\s*)+$/.test(whole.trim()))continue;   // nothing but names of other files
    const name=(full.length===1&&only(meta.description))||(own&&!plain(own)?own:'')||bringInName(whole);
    add(bringInCut(bringInFlat(name),BRING_IN_NAME_MAX)||'Rule',whole,heading===own?above[above.length-2]||'':heading,s.line,above.filter(h=>h!==own));
  }
  const more=Math.max(0,out.length-BRING_IN_PIECES_MAX);
  return {pieces:out.slice(0,BRING_IN_PIECES_MAX),imports:[...imports],kit:kit.cut,more};
}

/* ---- what a text is ---- */
/** 'memories': this hub's own export (memory-keep.js imports it). 'chats': JSON or JSON lines. 'rules': anything else. */
function bringInKind(text){
  const s=text.slice(0,4000).replace(BRING_IN_BOM,'').trimStart();
  if(/^\{\s*"format"\s*:\s*"ai-hub-memories"/.test(s)||(/^# Memories\n/.test(s.replace(/\r/g,''))&&/^- Scope: (?:hub-wide|project )/m.test(s)))return 'memories';
  return /^[{[]\s*(?:["{[\]}]|$)/.test(s)?'chats':'rules';
}

/* ---- chats: by shape, never by name. A field that is missing skips its message, never the file. ---- */
const bringInIs=o=>!!o&&typeof o==='object'&&!Array.isArray(o);
function bringInWhen(t){
  if(typeof t==='number'&&isFinite(t)&&t>0)return t>1e11?t/1000:t;
  if(typeof t==='string'){const n=Date.parse(t);if(isFinite(n))return n/1000}
  return 0;
}
const bringInSaid=(text,at)=>({text:bringInWhole(text).trim(),at:bringInWhen(at)});
/** ChatGPT: a tree of messages; only the branch that is shown (current_node up to the root). */
function bringInTree(chat,keep){
  const map=chat.mapping,mine=[],seen=new Set();let id=typeof chat.current_node==='string'&&bringInIs(map[chat.current_node])?chat.current_node:'';
  if(!id){let best=-1;for(const k of Object.keys(map)){const n=map[k],t=bringInIs(n)&&bringInIs(n.message)?bringInWhen(n.message.create_time):0;if(bringInIs(n)&&!(Array.isArray(n.children)&&n.children.length)&&t>=best){best=t;id=k}}}
  while(id&&bringInIs(map[id])&&!seen.has(id)){
    seen.add(id);const n=map[id],m=n.message;id=typeof n.parent==='string'?n.parent:'';
    if(!bringInIs(m)||!bringInIs(m.author)||m.author.role!=='user'||!bringInIs(m.content))continue;
    if(m.content.content_type==='user_editable_context'){   // the settings called custom instructions, which every chat repeats
      for(const [k,name] of [['user_instructions','How ChatGPT was asked to answer'],['user_profile','What ChatGPT was told about you']])if(typeof m.content[k]==='string'&&m.content[k].trim())keep(name,m.content[k]);
      continue;
    }
    if(bringInIs(m.metadata)&&m.metadata.is_visually_hidden_from_conversation)continue;
    const text=(Array.isArray(m.content.parts)?m.content.parts:[m.content.text]).filter(x=>typeof x==='string'&&x.trim()).join('\n');   // a picture is an object here, and is left out
    if(text)mine.push(bringInSaid(text,m.create_time));
  }
  return mine.reverse();
}
/** Claude: a list of messages; when they name their parents, only the branch that is shown. */
function bringInLine(chat){
  let list=chat.chat_messages.filter(bringInIs);const by=new Map(list.filter(m=>typeof m.uuid==='string').map(m=>[m.uuid,m]));
  if(typeof chat.current_leaf_message_uuid==='string'&&by.has(chat.current_leaf_message_uuid)){
    const way=[];for(let m=by.get(chat.current_leaf_message_uuid);m&&!way.includes(m);m=by.get(m.parent_message_uuid))way.push(m);
    list=way.reverse();
  }
  const mine=[];
  for(const m of list){
    if(m.sender!=='human')continue;
    const blocks=Array.isArray(m.content)?m.content.filter(b=>bringInIs(b)&&b.type==='text'&&typeof b.text==='string').map(b=>b.text).join('\n'):'';
    const text=blocks.trim()||(typeof m.text==='string'?m.text:'');   // files that came along are other people's words as often as not: left out
    if(text.trim())mine.push(bringInSaid(text,m.created_at));
  }
  return mine;
}
const BRING_IN_NOT_SAID=/^\s*<(?:command-|local-command|system-reminder|environment_context|user_instructions|permissions|task-notification|INSTRUCTIONS)|^# AGENTS\.md instructions|^Caveat: The messages below|^\[Request interrupted/;
/** One session of Claude Code or Codex: what the person typed, without what the program or a hook put in their mouth. */
function bringInSession(rows){
  const mine=[],plain=[];let title='',at=0,codex=false,known=false;
  for(const r of rows){
    if(!bringInIs(r))continue;
    const p=bringInIs(r.payload)?r.payload:null;at=at||bringInWhen(r.timestamp);
    if(r.type==='session_meta'||(p&&(r.type==='response_item'||r.type==='event_msg')))known=codex=true;
    if(r.type==='summary'&&typeof r.summary==='string'){title=title||r.summary;known=true}
    if(p&&r.type==='event_msg'&&p.type==='user_message'&&typeof p.message==='string')mine.push(bringInSaid(p.message,r.timestamp));
    else if(p&&r.type==='response_item'&&p.type==='message'&&p.role==='user'&&Array.isArray(p.content))for(const b of p.content)if(bringInIs(b)&&typeof b.text==='string')plain.push(bringInSaid(b.text,r.timestamp));
    if((r.type==='user'||r.type==='assistant')&&bringInIs(r.message)&&(r.sessionId||r.uuid)){
      known=true;if(r.type!=='user'||r.isMeta||r.isSidechain||r.isCompactSummary)continue;
      const c=r.message.content,texts=typeof c==='string'?[c]:Array.isArray(c)?c.filter(b=>bringInIs(b)&&b.type==='text'&&typeof b.text==='string').map(b=>b.text):[];
      for(const t of texts)mine.push(bringInSaid(t,r.timestamp));
    }
  }
  if(!known)return null;
  const said=(mine.length||!codex?mine:plain).filter(m=>m.text&&!BRING_IN_NOT_SAID.test(m.text));
  return {title:title||bringInName(said.length?said[0].text:'')||'A session',at:at||(said[0]||{at:0}).at,mine:said};
}
/** What a program kept as its own memories, when an export has them: [{name, text}]. */
function bringInKept(data,keep){
  for(const o of Array.isArray(data)?data:[data]){
    if(!bringInIs(o))continue;
    if(typeof o.conversations_memory==='string'&&o.conversations_memory.trim())keep('What Claude remembered',o.conversations_memory);
    if(bringInIs(o.project_memories))for(const v of Object.values(o.project_memories))if(typeof v==='string'&&v.trim())keep('What Claude remembered in a project',v);
    for(const list of [o.memories,o.saved_memories])if(Array.isArray(list))for(const m of list){const t=typeof m==='string'?m:bringInIs(m)&&[m.content,m.memory,m.text].find(x=>typeof x==='string');if(t&&t.trim())keep('',t)}
  }
}
/** One JSON value (or the rows of a .jsonl) as {chats: [{title, at, mine: [{text, at}]}], kept: [{name, text}], known}. */
function bringInChats(data,into){
  const out=into||{chats:[],kept:[],known:false},had=new Set(out.kept.map(k=>k.text));
  const keep=(name,text)=>{out.known=true;text=bringInWhole(text).trim();if(!had.has(text)){had.add(text);out.kept.push({name,text})}};
  const list=Array.isArray(data)?data:bringInIs(data)&&Array.isArray(data.conversations)?data.conversations:[data];
  let session=false;
  for(const c of list){
    if(!bringInIs(c))continue;
    const tree=bringInIs(c.mapping);
    if(tree||Array.isArray(c.chat_messages)){
      out.known=true;let mine;try{mine=tree?bringInTree(c,keep):bringInLine(c)}catch(e){continue}
      out.chats.push({title:bringInFlat(bringInWhole(String((tree?c.title:c.name)||'')))||bringInName(mine.length?mine[0].text:'')||'Untitled',at:bringInWhen(tree?c.update_time||c.create_time:c.updated_at||c.created_at)||(mine[0]||{at:0}).at,mine});
    }else if(typeof c.type==='string'&&(c.payload||c.message||c.sessionId||c.type==='summary'))session=true;
  }
  if(session){const s=bringInSession(list);if(s){out.known=true;if(s.mine.length)out.chats.push(s)}}
  bringInKept(data,keep);
  return out;
}
/** A chat file's text. JSON lines are read line by line: half a line at the end is skipped. null: not a chat export the hub knows. */
function bringInChatText(text,into){
  const src=text.replace(BRING_IN_BOM,'');let data;
  try{data=JSON.parse(src)}catch(e){
    data=[];let from=0;
    while(from<src.length){let to=src.indexOf('\n',from);if(to<0)to=src.length;const l=src.slice(from,to).trim();from=to+1;if(l.startsWith('{')){try{data.push(JSON.parse(l))}catch(x){}}}
    if(!data.length)return null;
  }
  const out=bringInChats(data,into);return out.known?out:null;
}

/* ---- what a person said about how they work, without a model ---- */
/* Words of a lasting wish, per language: add a list to teach another one. */
const BRING_IN_WISHES={en:/\b(?:always|never|from now on|going forward|in (?:the )?future|remember[ ](?:that|to)|keep in mind|i (?:\w+ )?(?:prefer|like|want|hate|dislike) (?!to know\b)|please (?:don't|do not|stop)|don't (?:ever|use|add|make|write|touch)|do not (?:ever|use|add|make|write|touch)|we (?:always |only |usually )?use|(?:make sure|be sure) (?:to|you|that)|every time|by default|instead of|no matter what)\b/i};
const BRING_IN_SENTENCE=/[^\s][\s\S]*?(?:[.!?](?=["')\]]*(?:\s|$))["')\]]*|$)/g;
/** The sentences of chats [{title, mine}] that hold a lasting wish: [{text, times, from: titles, at}], most said first, 100 at most. */
function bringInWishes(chats){
  const found=new Map(),tests=Object.values(BRING_IN_WISHES);
  for(const c of chats)for(const m of c.mine){
    let text=m.text;if(!tests.some(t=>t.test(text)))continue;
    const lines=text.split(/\r?\n/),fenced=bringInFenced(lines);
    for(let i=0;i<lines.length;i++){
      const l=lines[i].trim();if(!l||fenced[i]||l.startsWith('>')||l.length>4000||!tests.some(t=>t.test(l)))continue;   // code, quotes and pasted walls of text are not how somebody asks for something
      for(const [raw] of l.matchAll(BRING_IN_SENTENCE)){
        const s=bringInFlat(raw).replace(/^(?:[-*+]|\d+[.)])\s+/,'');
        if(s.endsWith('?')||s.split(' ').length<3||!tests.some(t=>t.test(s)))continue;
        const key=s.toLowerCase().replace(/[^\p{L}\p{N}]+/gu,' ').trim(),had=found.get(key);
        if(had){had.times++;had.at=Math.max(had.at,m.at);if(!had.from.includes(c.title)&&had.from.length<5)had.from.push(c.title)}
        else found.set(key,{text:bringInCut(s,BRING_IN_WISH_MAX),times:1,from:[c.title],at:m.at});
      }
    }
  }
  return [...found.values()].sort((a,b)=>b.times-a.times||b.at-a.at).slice(0,BRING_IN_WISHES_MAX);
}

/* ---- a zip, read by hand: its list at the end, then only the .json files in it ---- */
const bringInSize=n=>n>=1e6?Math.round(n/1e6)+' MB':Math.max(1,Math.round(n/1e3))+' KB';
/** The entries of a zip in a Blob: [{name, at, packed, how}]. Throws in plain words when it is not one it can read. */
async function bringInZipList(blob){
  const from=Math.max(0,blob.size-65557),tail=new DataView(await blob.slice(from).arrayBuffer());let e=tail.byteLength-22;
  while(e>=0&&tail.getUint32(e,true)!==0x06054b50)e--;
  if(e<0)throw Error('This zip is not whole. Download it again, or unpack it and choose conversations.json.');
  const count=tail.getUint16(e+10,true),size=tail.getUint32(e+12,true),start=tail.getUint32(e+16,true);
  if(count===0xFFFF||size===0xFFFFFFFF||start===0xFFFFFFFF||size>5e7||start+size>blob.size)throw Error('This zip is too large to open here. Unpack it and choose conversations.json.');
  const dir=new DataView(await blob.slice(start,start+size).arrayBuffer()),names=new TextDecoder(),out=[];
  for(let i=0,p=0;i<count&&p+46<=dir.byteLength;i++){
    if(dir.getUint32(p,true)!==0x02014b50)break;
    const n=dir.getUint16(p+28,true),name=names.decode(new Uint8Array(dir.buffer,p+46,Math.min(n,dir.byteLength-p-46)));
    out.push({name,locked:!!(dir.getUint16(p+8,true)&1),how:dir.getUint16(p+10,true),packed:dir.getUint32(p+20,true),at:dir.getUint32(p+42,true)});
    p+=46+n+dir.getUint16(p+30,true)+dir.getUint16(p+32,true);
  }
  return out;
}
/** One entry's text. left: how many bytes may still be unpacked: what a zip says about its own sizes is not believed, so it stops there. */
async function bringInZipRead(blob,entry,left,raw){   // raw (1.331.0, static/js/bring-work-read.js): its bytes as a Blob instead
  const head=new DataView(await blob.slice(entry.at,entry.at+30).arrayBuffer());
  if(entry.locked||head.byteLength<30||head.getUint32(0,true)!==0x04034b50||(entry.how!==0&&entry.how!==8))throw Error('This zip cannot be opened here. Unpack it and choose conversations.json.');
  const at=entry.at+30+head.getUint16(26,true)+head.getUint16(28,true),packed=blob.slice(at,at+entry.packed);let stream=packed.stream();
  if(entry.how===8){
    let un;try{un=new DecompressionStream('deflate-raw')}catch(e){throw Error('This browser cannot open zip files. Unpack it and choose conversations.json.')}
    stream=stream.pipeThrough(un);
  }
  const reader=stream.getReader(),text=new TextDecoder(),parts=[];let got=0;
  for(;;){
    let r;try{r=await reader.read()}catch(e){throw Error('This zip is damaged. Download it again.')}
    if(r.done)break;
    got+=r.value.byteLength;
    if(got>left){reader.cancel().catch(()=>{});throw Error(`This zip unpacks to over ${bringInSize(BRING_IN_UNPACK_MAX)}, more than can be read here. Unpack it and choose one of its files.`)}
    parts.push(raw?r.value:text.decode(r.value,{stream:true}));
  }
  if(raw)return {blob:new Blob(parts),bytes:got};
  parts.push(text.decode());return {text:parts.join(''),bytes:got};
}
/** A chat file (a File or Blob, zipped or not) as bringInChats gives it. Throws in plain words when it is none. */
async function bringInOpen(blob,limit){
  const max=limit||BRING_IN_UNPACK_MAX,sign=new Uint8Array(await blob.slice(0,4).arrayBuffer()),no='This file is not a chat export the hub knows.';let out=null;
  if(sign[0]===0x50&&sign[1]===0x4B){
    const list=(await bringInZipList(blob)).filter(e=>/\.jsonl?$/i.test(e.name)&&!/(?:^|\/)(?:__MACOSX\/|\._)/.test(e.name)),main=e=>/conversations[^/]*\.json$/i.test(e.name)?0:/memor/i.test(e.name)?1:2;let left=max;
    list.sort((a,b)=>main(a)-main(b)||(a.name<b.name?-1:1));
    for(const e of list){
      if(left<=0)break;
      let got;try{got=await bringInZipRead(blob,e,left)}catch(x){if(out&&main(e)===2)continue;throw x}   // some other file in it: the chats are in hand
      left-=got.bytes;out=bringInChatText(got.text,out||undefined)||out;
    }
  }else{
    if(blob.size>max)throw Error(`This file is over ${bringInSize(max)}, more than can be read here.`);
    out=bringInChatText(await blob.text());
  }
  if(!out)throw Error(no);
  out.chats.sort((a,b)=>b.at-a.at);return out;
}

/* ---- the same script as a worker: it holds the chats, the page asks for the list and for what was said in the ticked ones ---- */
/** Answer one question about the chats opened so far. held: {chats}. */
async function bringInAnswer(held,ask){
  if(ask.do==='open'){
    const got=await bringInOpen(ask.file);held.chats=ask.more?held.chats.concat(got.chats):got.chats;   // more: another file beside the ones that are open
    return {kept:got.kept,chats:held.chats.map((c,i)=>({id:i,title:bringInCut(c.title,200),at:c.at,said:c.mine.length}))};
  }
  const some=(ask.ids||[]).map(i=>held.chats[i]).filter(Boolean);
  if(ask.do==='wishes')return bringInWishes(some);
  if(ask.do==='said')return some.map(c=>({title:c.title,at:c.at,mine:c.mine}));
  throw Error('Unknown question');
}
if(typeof WorkerGlobalScope!=='undefined'&&self instanceof WorkerGlobalScope){
  const held={chats:[]};
  self.onmessage=async e=>{try{self.postMessage({id:e.data.id,ok:await bringInAnswer(held,e.data)})}catch(x){self.postMessage({id:e.data.id,error:x&&x.message||'This file could not be read.'})}};
}
if(typeof module!=='undefined')module.exports={bringInCut,bringInSeen,bringInBare,bringInBlank,bringInPieces,bringInUnlike,bringInName,bringInKind,bringInCommands,bringInChatText,bringInWishes,bringInOpen,bringInZipList,bringInAnswer,BRING_IN_TEXT_MAX,BRING_IN_KIT};
