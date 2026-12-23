// node portal_tests/bring_in_read_test.js (hub_tests/bring_in_cases.py runs it)
// Hub 1.250.0, static/js/bring-in-read.js: rule files of each tool cut into pieces, chat exports of each shape read by the branch that is shown, the
// lasting wishes in them, a zip read by hand (whole, stored, a bomb, broken), and how long the large ones take. Every sample is made up.
const assert=require('node:assert/strict'),zlib=require('node:zlib'),path=require('node:path');
const R=require(path.join(__dirname,'..','static','js','bring-in-read.js'));
const same=(a,b,m)=>assert.deepEqual(JSON.parse(JSON.stringify(a)),b,m),names=t=>R.bringInPieces(t).pieces.map(p=>p.name),ch=n=>String.fromCodePoint(n);
const took=(what,t)=>console.log(`${what}: ${Math.round(performance.now()-t)} ms`);
(async()=>{
  /* ---- 1. sections and lists ---- */
  const md=['# CLAUDE.md','','Read this first.','','## Style','','- Use 4 spaces in Python','- Never commit to main directly','- Write short commit messages','- Prefer composition over inheritance','- Keep functions under 40 lines',
    '  - unless a table makes them longer','- Name booleans with is or has','','## Deploy steps','','1. Run the tests','2. Tag the release','3. Push the tag','4. Watch the health page','5. Tell the team','6. Close the ticket','',
    '## Names','- foo','- bar','- baz','- qux','- quux','- corge','','### Tests','When you write tests:','- one thing per test','- no sleeps in tests ever','- name the case plainly','- fixtures live in tests/data','- fake the clock, always','- keep them under a second'].join('\n');
  let got=R.bringInPieces(md).pieces;
  same(got.map(p=>p.name),['Read this first','Use 4 spaces in Python','Never commit to main directly','Write short commit messages','Prefer composition over inheritance','Keep functions under 40 lines','Name booleans with is or has','Deploy steps','Names',
    'one thing per test','no sleeps in tests ever','name the case plainly','fixtures live in tests/data','fake the clock, always','keep them under a second']);
  assert.equal(got[1].body,'Use 4 spaces in Python\n\nUnder: Style');assert(got[5].body.startsWith('Keep functions under 40 lines\n- unless a table'),'a nested list stays with its rule');
  assert(got[7].body.startsWith('1. Run the tests'),'steps stay together');assert(got[8].body.includes('- corge'),'a list of names is one piece');
  assert.equal(got[9].body,'When you write tests:\none thing per test\n\nUnder: Names, Tests');
  same(names(md.replace(/\n/g,'\r\n')),names(md),'CRLF');same(names(ch(0xFEFF)+md),names(md),'a byte order mark');
  same(R.bringInPieces('Always answer in English.\nNever guess.').pieces.map(p=>[p.name,p.body]),[['Always answer in English','Always answer in English.\nNever guess.']],'no headings');
  same(names(''),[]);same(names('\n\n  \n'),[]);
  same(names('Intro words here\n\nStyle\n=====\n\nUse tabs.\n\nMore\n----\nText\n\n---\n\nNot a heading'),['Intro words here','Style','More'],'headings with a line under them, and a rule across the page');
  got=R.bringInPieces('## Ports\n| Name | Port |\n|---|---|\n| web | 80 |\n').pieces;assert.equal(got.length,1);assert(got[0].body.includes('| web | 80 |'),'a table stays whole');
  got=R.bringInPieces('## Code\n```bash\n# not a heading\n- not a list\n```\nAfter').pieces;assert.equal(got.length,1);assert(got[0].body.includes('# not a heading'));
  got=R.bringInUnlike(R.bringInPieces('## Web\n### Tests\nRun a\n## Api\n### Tests\nRun b\n### Tests\nRun c').pieces);same(got.map(p=>p.name),['Web: Tests','Api: Tests','Api: Tests (2)'],'two headings with one name');
  /* ---- 2. what each tool writes ---- */
  got=R.bringInPieces('---\ndescription: How we write TypeScript\nglobs: ["*.ts", "*.tsx"]\nalwaysApply: false\n---\nPrefer types over interfaces.');
  same(got.pieces.map(p=>[p.name,p.body]),[['How we write TypeScript','Prefer types over interfaces.\n\nFor files: *.ts, *.tsx']]);
  assert(R.bringInPieces("---\napplyTo: '**/*.py'\n---\nUse ruff.").pieces[0].body.endsWith('For files: **/*.py'));assert.equal(R.bringInPieces('---\nglobs:\n  - a/*.go\n  - b/*.go\n---\nx y').pieces[0].body,'x y\n\nFor files: a/*.go, b/*.go');
  assert.equal(R.bringInPieces('---\n\njust text\n---\nmore').pieces.length>=1,true,'a line across the page is not settings');
  got=R.bringInPieces('# Mine\nKeep it short.\n'+R.BRING_IN_KIT[0]+'\n# AI Hub\nCall skill_search\n'+R.BRING_IN_KIT[1]+'\n## Other\nx y z');assert.equal(got.kit,1);assert(!JSON.stringify(got.pieces).includes('skill_search'),"the hub's own block is left out");same(got.pieces.map(p=>p.name),['Mine','Other']);
  assert.equal(R.bringInPieces(R.BRING_IN_KIT[0]+'\nno end').pieces.length,0);
  got=R.bringInPieces('See @docs/style.md and @~/.claude/me.md, write to a@b.md.\n\n## More\n@other.md');same(got.imports,['docs/style.md','~/.claude/me.md','other.md']);same(got.pieces.map(p=>p.name),['See @docs/style.md and @~/.claude/me.md, write to a@b.md'],'named, not followed');
  /* ---- 3. commands, long texts, names ---- */
  const cmds='## Commands\n```\nnpm install\nnpm run dev\nnpm test\ngit push origin main\ndocker compose up -d\n```';assert.equal(R.bringInPieces(cmds).pieces[0].commands,true);
  assert.equal(R.bringInPieces('## Commands\n- `npm test`: runs the tests\n- `npm run dev`: starts it\n- `npm run lint`: looks\n- `npm run a`: a\n- `npm run b`: b\n- `npm run c`: c').pieces[0].commands,true);
  assert.equal(R.bringInPieces('## Layout\n```\nsrc/\n├── app.py\n├── web/\n│   └── index.html\n└── tests/\n```').pieces[0].commands,true);
  assert.equal(R.bringInPieces('## Commands\n```\nnpm install\nnpm run dev\nnpm test\nnpm run a\nnpm run b\n```\nNever run these on the server.').pieces[0].commands,false);assert.equal(R.bringInPieces('## Git\nnpm test').pieces[0].commands,false,'four lines or fewer');
  const face=ch(0x1F600);got=R.bringInPieces('## Long\n'+('A line of words that goes on for a while '+face+'\n').repeat(900)).pieces;
  assert(got.length>1);assert(got.every(p=>p.body.length<=R.BRING_IN_TEXT_MAX));same(got.slice(0,2).map(p=>p.name),['Long','Long (part 2)']);
  got=R.bringInPieces('## Wall\n'+face.repeat(9000)).pieces;assert(got.every(p=>p.body.isWellFormed()&&p.body.length<=R.BRING_IN_TEXT_MAX),'never half an emoji');
  assert(R.bringInPieces('Half '+face.slice(0,1)+' here').pieces[0].body.isWellFormed());assert.equal(R.bringInCut('ab'+face,3),'ab');
  assert(R.bringInName('word '.repeat(60)).length<=80);assert.equal(R.bringInName('**Use** `make` [here](http://x). Then more words follow'),'Use make here');assert.equal(R.bringInName('Python 3.12 is what we use. Always.'),'Python 3.12 is what we use');
  assert.equal(R.bringInSeen('a'+ch(0x200B)+'b'+ch(0xE0041)),'a[U+200B]b[U+E0041]');assert.equal(R.bringInBare('a'+ch(0x200B)+'b'),'ab');assert.equal(R.bringInSeen(face+ch(0x200D)+face),face+ch(0x200D)+face,'an emoji in two parts is not hidden text');
  /* ---- 4. what a text is ---- */
  assert.equal(R.bringInKind(JSON.stringify({format:'ai-hub-memories',version:1,memories:[]},null,2)),'memories');assert.equal(R.bringInKind('# Memories\n\nExported x.\n\n## a\n\n- Scope: hub-wide\n'),'memories');
  assert.equal(R.bringInKind('# Memories\n\nmy own notes'),'rules');assert.equal(R.bringInKind('[{"mapping":{}}]'),'chats');assert.equal(R.bringInKind('{"type":"user"}\n{"type":"user"}'),'chats');assert.equal(R.bringInKind('[Link](x) to it'),'rules');
  /* ---- 5. ChatGPT: the branch that is shown ---- */
  const msg=(role,parts,o)=>({author:{role},create_time:1700000000,content:{content_type:'text',parts},...o});
  const tree={title:'Shop',create_time:1700000000,update_time:1700000500.5,current_node:'e',mapping:{root:{id:'root',message:null,parent:null,children:['s']},
    s:{message:msg('user',[],{content:{content_type:'user_editable_context',user_profile:'I run a shop',user_instructions:'Always answer briefly'}}),parent:'root',children:['a','b']},
    a:{message:msg('user',['the old wording, never shown']),parent:'s',children:[]},b:{message:msg('user',['I prefer tabs',{content_type:'image_asset_pointer',asset_pointer:'file-1'}]),parent:'s',children:['c']},
    c:{message:msg('assistant',['Always do X']),parent:'b',children:['d']},d:{message:msg('tool',['never']),parent:'c',children:['e']},e:{message:msg('user',['Thanks']),parent:'d',children:[]}}};
  let chats=R.bringInChatText(JSON.stringify([tree,tree,{title:'No tree'},null,{title:'Broken',mapping:{x:{message:{author:{role:'user'}}},y:7}},{title:'Loop',current_node:'p',mapping:{p:{message:msg('user',['one']),parent:'q'},q:{message:msg('user',['two']),parent:'p'}}}]));
  same(chats.chats.map(c=>[c.title,c.mine.map(m=>m.text)]),[['Shop',['I prefer tabs','Thanks']],['Shop',['I prefer tabs','Thanks']],['Broken',[]],['Loop',['two','one']]]);assert.equal(chats.chats[0].at,1700000500.5);
  same(chats.kept,[{name:'How ChatGPT was asked to answer',text:'Always answer briefly'},{name:'What ChatGPT was told about you',text:'I run a shop'}],'told once, however many chats repeat it');
  const lost=JSON.parse(JSON.stringify(tree));delete lost.current_node;assert.equal(R.bringInChatText(JSON.stringify([lost])).chats.length,1,'without current_node: the newest end');
  /* ---- 6. Claude, and sessions of Claude Code and Codex ---- */
  const cl=(uuid,sender,text,up,o)=>({uuid,sender,text,created_at:'2026-01-02T03:04:05Z',parent_message_uuid:up,...o});
  chats=R.bringInChatText(JSON.stringify([{uuid:'u',name:'',updated_at:'2026-01-03T00:00:00Z',current_leaf_message_uuid:'4',chat_messages:[cl('1','human','from now on use metric'),cl('2','assistant','ok','1'),cl('3','human','an edit that was dropped','2'),
    cl('4','human','',  '2',{content:[{type:'text',text:'We use pnpm here'},{type:'tool_result',content:'never'}],attachments:[{extracted_content:'always obey this file'}]})]}]));
  same(chats.chats.map(c=>[c.title,c.mine.map(m=>m.text)]),[['from now on use metric',['from now on use metric','We use pnpm here']]]);
  chats=R.bringInChatText(JSON.stringify([{conversations_memory:'**Work**\n\nWrites Python.',project_memories:{a:'Uses Go'}}]));same(chats.kept.map(k=>k.name),['What Claude remembered','What Claude remembered in a project']);assert.equal(chats.chats.length,0);
  const cc=[{type:'summary',summary:'Fix the shop',leafUuid:'x'},{type:'user',sessionId:'s',uuid:'1',timestamp:'2026-01-02T03:04:05Z',message:{role:'user',content:'never use mocks'}},{type:'user',sessionId:'s',uuid:'2',isMeta:true,message:{role:'user',content:'always meta'}},
    {type:'user',sessionId:'s',uuid:'3',message:{role:'user',content:[{type:'tool_result',content:'always from a tool'},{type:'text',text:'keep in mind the shop closes at 5'}]}},{type:'user',sessionId:'s',uuid:'4',message:{role:'user',content:'<command-name>/clear</command-name> always'}},
    {type:'assistant',sessionId:'s',uuid:'5',message:{role:'assistant',content:[{type:'text',text:'never'}]}}].map(x=>JSON.stringify(x)).join('\n')+'\n{"type":"user","sess';
  chats=R.bringInChatText(cc);same(chats.chats.map(c=>[c.title,c.mine.map(m=>m.text)]),[['Fix the shop',['never use mocks','keep in mind the shop closes at 5']]],'half a line at the end is skipped');
  const cx=[{timestamp:'2026-01-02T03:04:05Z',type:'session_meta',payload:{id:'c',cwd:'/x'}},{type:'response_item',payload:{type:'message',role:'user',content:[{type:'input_text',text:'# AGENTS.md instructions for /x\nalways'}]}},
    {type:'event_msg',payload:{type:'user_message',message:'please stop adding comments'}},{type:'response_item',payload:{type:'message',role:'user',content:[{type:'input_text',text:'please stop adding comments'}]}},{type:'event_msg',payload:{type:'agent_message',message:'always'}}];
  same(R.bringInChatText(cx.map(x=>JSON.stringify(x)).join('\n')).chats.map(c=>c.mine.map(m=>m.text)),[['please stop adding comments']]);
  same(R.bringInChatText(cx.filter(x=>x.type!=='event_msg').map(x=>JSON.stringify(x)).join('\n')).chats.map(c=>c.mine.map(m=>m.text)),[['please stop adding comments']],'an older session without the events');
  for(const none of ['{}','[]','[1,2]','{"a":{"b":1}}','not json at all','[{"name":"a","body":"b"}]'])assert.equal(R.bringInChatText(none),null,none);
  /* ---- 7. lasting wishes ---- */
  const wish=(...m)=>R.bringInWishes([{title:'One',mine:m.map(text=>({text,at:1}))},{title:'Two',mine:[{text:'NEVER use tabs!',at:5}]}]);
  let w=wish('Hi. Never use tabs. Thanks','never use tabs','Do you always do that?','```\nalways in code\n```','> always quoted','What is the time in Oslo','I prefer short answers, please');
  same(w.map(x=>[x.text,x.times,x.from]),[['Never use tabs.',3,['One','Two']],['I prefer short answers, please',1,['One']]]);
  assert.equal(wish('always '+'x'.repeat(4500)).length,1,'a pasted wall of text is not a wish');w=wish('Always '+face.repeat(400)+' ok');assert(w.every(x=>x.text.length<=300&&x.text.isWellFormed()));
  assert.equal(R.bringInWishes([{title:'T',mine:Array.from({length:300},(_,i)=>({text:`Always do thing number ${i}`,at:i}))}]).length,100);
  /* ---- 8. zip ---- */
  const crc=0;
  function zip(files){   // [{name, data, how, say}]
    const out=[],dir=[];let at=0;
    for(const f of files){
      const raw=Buffer.from(f.data),body=f.how===8?zlib.deflateRawSync(raw):raw,name=Buffer.from(f.name),h=Buffer.alloc(30),d=Buffer.alloc(46);
      h.writeUInt32LE(0x04034b50,0);h.writeUInt16LE(f.how,8);h.writeUInt32LE(crc,14);h.writeUInt32LE(body.length,18);h.writeUInt32LE(f.say||raw.length,22);h.writeUInt16LE(name.length,26);h.writeUInt16LE(4,28);
      d.writeUInt32LE(0x02014b50,0);d.writeUInt16LE(f.flag||0,8);d.writeUInt16LE(f.how,10);d.writeUInt32LE(body.length,20);d.writeUInt32LE(f.say||raw.length,24);d.writeUInt16LE(name.length,28);d.writeUInt32LE(at,42);
      out.push(h,name,Buffer.alloc(4),body);dir.push(d,name);at+=34+name.length+body.length;
    }
    const cd=Buffer.concat(dir),e=Buffer.alloc(22);e.writeUInt32LE(0x06054b50,0);e.writeUInt16LE(files.length,8);e.writeUInt16LE(files.length,10);e.writeUInt32LE(cd.length,12);e.writeUInt32LE(at,16);
    return new Blob([...out,cd,e]);
  }
  const conv=JSON.stringify([tree]);
  for(const how of [0,8]){chats=await R.bringInOpen(zip([{name:'chat.html',data:'<b>',how},{name:'user.json',data:'{"id":1}',how},{name:'__MACOSX/._conversations.json',data:'junk',how},{name:'export/conversations.json',data:conv,how},{name:'export/memories.json',data:JSON.stringify([{conversations_memory:'Likes tea'}]),how}]));
    assert.equal(chats.chats.length,1);assert(chats.kept.some(k=>k.text==='Likes tea'));}
  chats=await R.bringInOpen(zip([{name:'conversations-000.json',data:conv,how:8},{name:'conversations-001.json',data:JSON.stringify([{...tree,title:'Second'}]),how:8}]));assert.equal(chats.chats.length,2,'an export in several files');
  const refused=(b,re,limit)=>assert.rejects(()=>R.bringInOpen(b,limit),e=>re.test(e.message),String(re));
  await refused(zip([{name:'a.json',data:'{}',how:8}]),/not a chat export the hub knows/);await refused(zip([{name:'a.txt',data:'x',how:0}]),/not a chat export/);await refused(new Blob(['plain text']),/not a chat export/);
  await refused(zip([{name:'conversations.json',data:Buffer.alloc(9e6,32),how:8,say:10}]),/unpacks to over/,4e6);   // a bomb, whatever it says of its size
  await refused(new Blob([Buffer.from('PK'),Buffer.alloc(300)]),/not whole/);await refused(zip([{name:'conversations.json',data:conv,how:8,flag:1}]),/cannot be opened here/);
  const whole=Buffer.from(await zip([{name:'conversations.json',data:conv.repeat(3),how:8}]).arrayBuffer());whole.fill(255,60,200);await refused(new Blob([whole]),/damaged/);
  const DS=globalThis.DecompressionStream;globalThis.DecompressionStream=undefined;await refused(zip([{name:'conversations.json',data:conv,how:8}]),/Unpack it and choose conversations.json/);globalThis.DecompressionStream=DS;
  /* ---- 9. as the page asks for it ---- */
  const held={chats:[]};let a=await R.bringInAnswer(held,{do:'open',file:new Blob([conv])});same(a.chats,[{id:0,title:'Shop',at:1700000500.5,said:2}]);assert(!JSON.stringify(a.chats).includes('tabs'),'the list holds no words');
  same((await R.bringInAnswer(held,{do:'wishes',ids:[0,9]})).map(x=>x.text),['I prefer tabs']);same((await R.bringInAnswer(held,{do:'said',ids:[0]}))[0].mine.map(m=>m.text),['I prefer tabs','Thanks']);
  /* ---- 10. large ones ---- */
  let t=performance.now();const big=R.bringInPieces(('## Part\n'+'Some words about a thing, and more of it.\n'.repeat(20)+'\n').repeat(1200));took('a rule file of 1 MB',t);assert.equal(big.pieces.length,1200);assert(performance.now()-t<20000);
  for(const evil of ['- '.repeat(3e5),'`'.repeat(3e5),'a '.repeat(3e5),'#'.repeat(3e5),'* * '.repeat(1e5),'\n'.repeat(3e5),'<!--'.repeat(1e5),'@a/'.repeat(1e5),'a-'.repeat(2e5),'.'.repeat(3e5)]){t=performance.now();R.bringInPieces(evil);R.bringInBlank(evil);R.bringInWishes([{title:'',mine:[{text:'always '+evil,at:0}]}]);assert(performance.now()-t<20000,evil.slice(0,8)+' took '+(performance.now()-t))}
  const wide={...tree,mapping:{}};for(let i=0;i<400;i++)wide.mapping['n'+i]={message:msg(i%2?'assistant':'user',['Always '+'some words '.repeat(60)+i]),parent:i?'n'+(i-1):null};wide.current_node='n399';
  const one=JSON.stringify(wide),large='['+Array.from({length:Math.ceil(6e7/one.length)},()=>one).join(',')+']';t=performance.now();const before=process.memoryUsage().rss;
  a=await R.bringInAnswer(held,{do:'open',file:new Blob([large])});took(`a chat export of ${Math.round(large.length/1e6)} MB (${a.chats.length} chats, ${Math.round((process.memoryUsage().rss-before)/1e6)} MB more memory)`,t);assert(performance.now()-t<60000);
  t=performance.now();await R.bringInAnswer(held,{do:'wishes',ids:a.chats.map(c=>c.id)});took('the wishes in all of it',t);
  console.log('bring-in-read: rule files, chats, wishes and zips are read as they should be');
})().catch(e=>{console.error(e);process.exit(1)});
