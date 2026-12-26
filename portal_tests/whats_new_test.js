// node portal_tests/whats_new_test.js (hub_tests/smalls_cases.py runs it)
// Hub 1.224.0 (static/js/whats-new.js with the real static/js/markdown.js): after an update a card shows a few lines and the notes open
// drawn as Markdown, never as raw text or markup; it shows once per person (the seen version is a synced choice, and one seen elsewhere
// takes the card away here); someone new gets no backlog; a hub without notes, a refusal or a failed read shows nothing.
// Hub 1.269.0: the card is short: the version and only the names of up to four things, in one run of text.
// Hub 1.227.0 (section 8): the Settings menu has "What's new" just above Help for someone who may read release notes; focus goes back to
// the Settings button when the notes close, and Help can ask for the notes to wait until it has closed.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {page,STATIC}=require('./smalls_env.js');
const settle=async()=>{for(let i=0;i<60;i++)await Promise.resolve()};
const NOTE=v=>`# AI Hub ${v}\n\nA short opening line.\n\n## New\n\n- **A list of shortcuts.** Press ? to see every key.\n- **Jump to everywhere.** Also in the Classic look.\n\n## Fixed\n\n- A <script>alert(1)</script> typo and a [link](https://example.org/x).\n\n\`\`\`\n# not a heading\n\`\`\`\n`;
const answer=(after,version,versions)=>({version,after,available:true,more:0,
  notes:versions.map(v=>({version:v,title:'AI Hub '+v,text:NOTE(v),cut:false})),
  highlights:versions.slice(0,2).flatMap(v=>[{version:v,text:'**A list of shortcuts.** Press ? to see every key.'},{version:v,text:'**Jump to everywhere.** Also in the `Classic` look.'}]).slice(0,4)});
function make(opts={}){
  const p=page();
  const pane=p.make('div');pane.id='notes-new';p.main.append(pane);   // the top of the notification pane (static/js/recent-messages.js)
  p.env.whatsNewNoStart=true;p.env.asked=[];
  p.env.portalWho=async()=>opts.who===undefined?{role:'owner'}:opts.who;
  p.env.portalMay=()=>opts.may!==false;
  p.env.api=async(op,args)=>{p.env.asked.push([op,args.after]);if(opts.fail)throw Error('down');return opts.answer(args.after)};
  if(opts.sync)p.env.prefsSync={status:opts.sync};
  if(opts.seen!==undefined&&opts.seen!=='')p.local.setItem('aihub-seen-version',opts.seen);
  p.load('js/markdown.js');p.load('js/whats-new.js');
  return p;
}
const check=async p=>{const pr=p.run('whatsNewCheck()');await p.advance(9000);return pr};

let finished=false;
process.on('exit',()=>{if(!finished){console.error('The test stopped before its end: something it waited for never came.');process.exitCode=1}});
(async()=>{
// Versions are compared by their numbers.
let p=make({answer:()=>({})});
for(const [a,b,want] of [['1.9.0','1.10.0',-1],['1.10.0','1.9.0',1],['1.224.0','1.224.0',0],['2.0.0','1.999.9',1],['','1.0.0',-1],['junk','1.0.0',-1],['1.0.0','junk',1]]){p.env.a=a;p.env.b=b;assert.equal(p.run('whatsNewCompare(a,b)'),want,a+' vs '+b)}
assert.equal(p.run("whatsNewBefore('1.224.0')"),'1.223.0');assert.equal(p.run("whatsNewBefore('1.210.2')"),'1.210.1');assert.equal(p.run("whatsNewBefore('2.0.0')"),'1.0.0');assert.equal(p.run("whatsNewBefore('x')"),'');

// 1. Someone new: no backlog. They start at the running version and nothing shows.
p=make({seen:'',answer:after=>answer(after,'1.224.0',[])});
assert.equal(await check(p),'new');assert.equal(p.local.getItem('aihub-seen-version'),'1.224.0');assert.equal(p.document.getElementById('whats-new'),null);
assert.deepEqual(p.env.asked,[['release_notes','']]);

// 2. After an update: the card on top of the notification pane, with the names of up to four things and nothing of what they do. It is not a pop-up.
p=make({seen:'1.220.0',answer:after=>answer(after,'1.224.0',['1.224.0','1.223.0','1.222.0'])});
assert.equal(await check(p),'card');
const card=p.document.getElementById('whats-new');assert(card);assert.equal(card.tag,'section');assert.equal(card.parentNode.id,'notes-new');
assert.equal(card.getAttribute('aria-labelledby'),'whats-new-title');assert.equal(p.document.getElementById('whats-new-title').textContent,"What's new in version 1.224.0");
assert.equal(p.document.getElementById('whats-new-title').title,'You last saw version 1.220.0.');
assert.equal(card.querySelector('.whats-new-names').textContent,'A list of shortcuts · Jump to everywhere · A list of shortcuts · Jump to everywhere');
assert.deepEqual(p.walk(card).filter(n=>n.tag==='button').map(n=>n.textContent),['See all changes','Dismiss']);assert.equal(p.walk(card).filter(n=>['ul','li'].includes(n.tag)).length,0);
assert.equal(p.walk(p.body).filter(n=>n.tag==='dialog').length,0,'a card, not a pop-up');
assert.equal(p.local.getItem('aihub-seen-version'),'1.220.0','showing it is not seeing it: it stays until dismissed');
assert.deepEqual(p.env.asked,[['release_notes','1.220.0']]);
// 3. See all changes: the notes in a pop-up, drawn by the Markdown renderer, newest first; then the card is settled.
p.document.getElementById('whats-new-all').click();
const all=p.document.getElementById('whats-new-dialog');assert(all&&all.open);assert.equal(all.getAttribute('aria-labelledby'),'whats-new-all-title');
assert.equal(p.document.getElementById('whats-new-all-sub').textContent,'Version 1.224.0 runs now. These are the release notes after version 1.220.0, newest first.');
const notes=p.document.getElementById('whats-new-all-body').children;assert.equal(notes.length,3);
assert.deepEqual(notes.map(n=>n.children[0].textContent),['AI Hub 1.224.0','AI Hub 1.223.0','AI Hub 1.222.0']);assert.equal(notes[0].children[0].tag,'h3');
const body=notes[0].children[1];assert.equal(body.className,'md-body');
const tags=p.walk(body).map(n=>n.tag);
assert(!tags.includes('h1')&&!tags.includes('h2')&&!tags.includes('script'),'the title line is not repeated, headings sit under the pop-up\'s own, and markup in a note is text');
assert(tags.includes('h4')&&tags.includes('ul')&&tags.includes('strong')&&tags.includes('pre'));
assert(p.text(body).includes('<script>alert(1)</script>'),'markup shows as the words it is');
assert(p.walk(body).some(n=>n.tag==='pre'&&p.text(n).includes('# not a heading')),'a # inside a code block is left alone');
const a=p.walk(body).find(n=>n.tag==='a');assert.equal(a.href,'https://example.org/x');assert.equal(a.rel,'noopener noreferrer');
assert.equal(p.document.getElementById('whats-new'),null);assert.equal(p.local.getItem('aihub-seen-version'),'1.224.0');
// The name of a thing: its bold lead, or its first few words. No marks of Markdown, no full stop, and a long one ends at a word.
p=make({answer:()=>({})});
for(const [text,want] of [['**Going in circles.** An agent that repeats a step is paused.','Going in circles'],['**Messages say where the board\'s settings are:** Settings, Tasks and board.','Messages say where the board\'s settings are'],
  ['**Home, Deploys** shows the step a deploy is at.','Home, Deploys shows the step a deploy…'],['**On a phone** the menu row steps aside while you type.','On a phone the menu row steps…'],['**The `aihub.py undo` command.** It lists the moments.','The aihub.py undo command'],['**What changed?** See it.','What changed?'],
  ['In Setup and routing, **Change the rules** no longer touches the row below it.','In Setup and routing, Change the rules…'],['Two fixes, see [the guide](docs/x.md).','Two fixes, see the guide'],
  ['**A shared project no longer loses work when the other hub comes back from a backup.** More.','A shared project no longer loses work when the other…'],['<b>x</b> is text','<b>x</b> is text'],['','']]){p.env.t=text;assert.equal(p.run('whatsNewName(t)'),want)}
// Four long names still fit: 54 letters each at most (their widths: docs/pending/four-design-changes-2026-12-23.md).
p.env.t='**'+'word '.repeat(40)+'.** x';assert(p.run('whatsNewName(t)').length<=55);
// A version with nothing new says so before the names, or "Sub agents" would read as something new.
const only=(section,lines)=>{const text='# AI Hub 1.268.2\n\nMore small things put right.\n\n## '+section+'\n\n'+lines.map(l=>'- '+l).join('\n')+'\n\n## Updating\n\n- Nothing to set.\n';
  return {version:'1.268.2',after:'1.268.1',available:true,more:0,notes:[{version:'1.268.2',title:'AI Hub 1.268.2',text,cut:false}],highlights:lines.map(text=>({version:'1.268.2',text}))}};
const drawn=async r=>{const q=make({seen:'1.268.1',answer:()=>r});assert.equal(await check(q),'card');return q.document.getElementById('whats-new').querySelector('.whats-new-names')?.textContent};
assert.equal(await drawn(only('Changed',['**Messages say where the settings are:** x','**Sub agents** says why.'])),'Changed: Messages say where the settings are · Sub agents says why');
assert.equal(await drawn(only('Fixed',['**Home:** lessons.'])),'Fixed: Home');assert.equal(await drawn(only('New',['**Undo on a computer.** x'])),'Undo on a computer');
assert.equal(await drawn({...only('Changed',[]),highlights:[]}),undefined,'no names: the version and the buttons alone');
// 4. Dismiss settles it too; the next page load asks and shows nothing.
p=make({seen:'1.223.0',answer:after=>answer(after,'1.224.0',after==='1.223.0'?['1.224.0']:[])});
await check(p);p.document.getElementById('whats-new-dismiss').click();
assert.equal(p.document.getElementById('whats-new'),null);assert.equal(p.local.getItem('aihub-seen-version'),'1.224.0');
assert.equal(await check(p),'same');assert.equal(p.document.getElementById('whats-new'),null);
// 5. Once per person: the choice is one that prefs-sync.js copies to the account, the check waits for the account's choices, and a
//    version seen on another device takes the card away here.
assert(/SYNCED=new Set\(\[[^\]]*'aihub-seen-version'\]/s.test(fs.readFileSync(path.join(STATIC,'js/prefs-sync.js'),'utf8')),'the seen version follows the account');
let arrived=false;
p=make({seen:'',sync:()=>({on:true,account:arrived?'acct':''}),answer:after=>answer(after,'1.224.0',after?['1.224.0']:[])});
const waiting=p.run('whatsNewCheck()');await settle();await p.advance(1000);assert.deepEqual(p.env.asked,[],'it waits for the account\'s choices');
p.local.setItem('aihub-seen-version','1.223.0');arrived=true;await p.advance(600);
assert.equal(await waiting,'card','the version seen on the other device is used, not "someone new"');assert.deepEqual(p.env.asked,[['release_notes','1.223.0']]);
p.local.setItem('aihub-seen-version','1.224.0');p.run('whatsNewStart()');p.fire(p.env,'aihub-prefs',{detail:{changed:['aihub-seen-version']}});
assert.equal(p.document.getElementById('whats-new'),null,'dismissed elsewhere: gone here');
// syncing off, or a browser run by a script, does not wait; a sync that never answers is not waited for beyond a few seconds
p=make({seen:'1.223.0',sync:()=>({on:false}),answer:after=>answer(after,'1.224.0',['1.224.0'])});
const quick=p.run('whatsNewCheck()');await settle();assert.equal(p.env.asked.length,1);await quick;
p=make({seen:'1.223.0',sync:()=>({on:true,account:''}),answer:after=>answer(after,'1.224.0',['1.224.0'])});
const slow=p.run('whatsNewCheck()');await settle();await p.advance(7000);assert.equal(p.env.asked.length,0);await p.advance(1500);assert.equal(await slow,'card');
// 6. Nothing to show: an install without notes (and the version is remembered), a hub that went back a version, a refusal, a failed read.
p=make({seen:'1.220.0',answer:after=>({version:'1.224.0',after,notes:[],highlights:[],more:0,available:false})});
assert.equal(await check(p),'none');assert.equal(p.document.getElementById('whats-new'),null);assert.equal(p.local.getItem('aihub-seen-version'),'1.224.0');
p=make({seen:'1.224.0',answer:after=>answer(after,'1.223.0',[])});assert.equal(await check(p),'same');assert.equal(p.local.getItem('aihub-seen-version'),'1.224.0');
p=make({seen:'1.220.0',may:false,answer:()=>{throw Error('never asked')}});assert.equal(await check(p),'refused');assert.deepEqual(p.env.asked,[]);
p=make({seen:'1.220.0',who:null,answer:()=>({})});assert.equal(await check(p),'refused');
p=make({seen:'1.220.0',fail:true,answer:()=>({})});assert.equal(await check(p),'failed');assert.equal(p.local.getItem('aihub-seen-version'),'1.220.0','a failed read forgets nothing');assert.deepEqual(p.env.notices,[]);
p=make({seen:'1.220.0',answer:()=>({version:'nonsense'})});assert.equal(await check(p),'failed');
// a stored value that is not a version counts as none
p=make({seen:'<b>x</b>',answer:after=>answer(after,'1.224.0',[])});assert.equal(await check(p),'new');assert.deepEqual(p.env.asked,[['release_notes','']]);
// 7. Later, from Jump to: the notes of the running version again; a note that was cut, and older ones left out, say so.
p=make({seen:'1.224.0',answer:after=>({...answer(after,'1.224.0',['1.224.0']),more:3,notes:[{version:'1.224.0',title:'AI Hub 1.224.0',text:NOTE('1.224.0'),cut:true}]})});
p.run('whatsNewStart()');
assert.deepEqual([...p.env.jumpToExtras[0]().map(x=>x.label)],["What's new in this hub"]);
await check(p);p.env.asked.length=0;
assert.equal(await p.run('whatsNewAgain()'),true);assert.deepEqual(p.env.asked,[['release_notes','1.223.0']]);
const again=p.document.getElementById('whats-new-all-body');
assert(p.text(again).includes('This note is longer than fits here. The rest is in docs/releases/1.224.0.md.'));assert(p.text(again).includes('3 earlier versions are not shown here.'));
p=make({seen:'1.224.0',answer:after=>({version:'1.224.0',after,notes:[],highlights:[],more:0,available:false})});
await check(p);assert.equal(await p.run('whatsNewAgain()'),false);assert.equal(p.env.notices.pop()[0],'This hub was installed without its release notes.');
// 8. Hub 1.227.0: the notes again from the Settings menu. "What's new" sits just above Help, which stays last; only someone who may read
//    release notes sees it; pressing it closes the menu, and the Settings button has focus when the notes close.
p=make({seen:'1.224.0',answer:after=>answer(after,'1.224.0',['1.224.0'])});
const part=(tag,id)=>{const n=p.make(tag);n.id=id;return n};
const tog=part('button','settings-toggle'),menu=part('div','settings-menu'),allB=part('button','settings-all'),sepB=part('hr','settings-sep'),helpB=part('button','help-open'),keysB=part('button','shortcuts-open');
Object.defineProperty(menu,'lastElementChild',{get(){return menu.children[menu.children.length-1]||null}});
menu.hidden=true;menu.append(keysB,allB,sepB,helpB);p.body.append(tog,menu);
p.run('whatsNewStart()');assert.equal(p.document.getElementById('whats-new-open'),null,'it waits until the page is set up');
p.fire(p.document,'DOMContentLoaded');await settle();
const entry=p.document.getElementById('whats-new-open');
assert(entry&&entry.tag==='button'&&entry.textContent==="What's new"&&entry.className==='ghost sm'&&entry.type==='button'&&entry.getAttribute('aria-haspopup')==='dialog');
const order=()=>menu.children.map(x=>x.id).join(' ');
assert.equal(order(),'shortcuts-open settings-all settings-sep whats-new-open help-open','just above Help');assert.equal(entry.hidden,false);
p.fire(p.document,'DOMContentLoaded');p.fire(p.env,'load');assert.equal(menu.children.filter(x=>x.id==='whats-new-open').length,1,'added once');
// the menu puts its own entries in order each time it opens (static/app.js moves them to the end, Help follows): this one goes back above Help
menu.append(allB,sepB);p.fire(tog,'click');assert.equal(order(),'shortcuts-open settings-all settings-sep whats-new-open help-open');
menu.prepend(helpB);menu.prepend(entry);p.fire(tog,'click');assert.equal(order(),'shortcuts-open settings-all settings-sep whats-new-open help-open','Help stays last');
helpB.remove();menu.prepend(entry);p.fire(tog,'click');assert.equal(order(),'shortcuts-open settings-all settings-sep whats-new-open','without Help it is the last entry');menu.append(helpB);
// who may read release notes is asked each time the menu opens
p.env.portalMay=op=>op!=='release_notes';p.fire(tog,'click');assert.equal(entry.hidden,true,'not offered to someone who may not read release notes');
p.env.portalMay=()=>true;p.fire(tog,'click');assert.equal(entry.hidden,false);
// pressing it: the menu closes, the Settings button takes focus, the notes of the running version open
await check(p);p.env.asked.length=0;menu.hidden=false;tog.setAttribute('aria-expanded','true');
await entry.onclick({preventDefault(){}});
assert.equal(menu.hidden,true);assert.equal(tog.getAttribute('aria-expanded'),'false');assert.equal(tog.focused,true,'focus is not left on an entry of the closed menu');
assert.deepEqual(p.env.asked,[['release_notes','1.223.0']]);
const again2=p.document.getElementById('whats-new-dialog');assert(again2&&again2.open);assert.equal(again2.children[1].children.length,1);
// closing: the browser gives focus back itself when it can; when focus ended nowhere, the Settings button gets it
tog.focused=false;again2.close();await p.advance(50);assert.equal(tog.focused,true,'focus goes back to the Settings button');
// from Help (static/js/help.js passes what to wait for, and where focus goes): nothing opens until Help has closed
let helpClosed=false;const beforeHelp=()=>new Promise(r=>p.env.setTimeout(()=>{helpClosed=true;r()},200));
const fromHelp=p.run('whatsNewAgain')({from:tog,before:beforeHelp});await p.advance(100);assert.equal(again2.open,false,'it waits');
await p.advance(250);assert.equal(await fromHelp,true);assert(helpClosed&&again2.open);tog.focused=false;again2.close();await p.advance(50);assert.equal(tog.focused,true);
// opened from the card (which is gone afterwards) or from Jump to: focus goes to the page
p.main.focused=false;tog.focused=false;await p.run('whatsNewAgain()');assert(again2.open);again2.close();await p.advance(50);assert.equal(p.main.focused,true);assert.equal(tog.focused,false);
// no notes on this install: a message, and what was to be waited for is never started (Help stays open)
p=make({seen:'1.224.0',answer:after=>({version:'1.224.0',after,notes:[],highlights:[],more:0,available:false})});
let started=false;assert.equal(await p.run('whatsNewAgain')({before:async()=>{started=true}}),false);assert.equal(started,false);assert.equal(p.env.notices.pop()[0],'This hub was installed without its release notes.');
// a page without the Settings menu: nothing is added and nothing breaks
p.run('whatsNewStart()');p.fire(p.document,'DOMContentLoaded');assert.equal(p.run('whatsNewPlaces()'),null);
// the heading shift on its own
p.env.t='# Title\n\nText\n\n## New\n\n### Deep\n\n```\n## code\n```\n###### six';
assert.equal(p.run('whatsNewShift(t)'),'\nText\n\n### New\n\n#### Deep\n\n```\n## code\n```\n###### six');
assert(fs.readFileSync(path.join(STATIC,'index.html'),'utf8').includes('<script src="static/js/view-link.js" defer></script><script src="static/js/whats-new.js" defer></script><script src="static/app.js" defer></script>'));
finished=true;
console.log("What's new: a card once per person after an update, notes drawn as Markdown, no backlog for someone new, nothing without notes, and again from the Settings menu and Help");
})().catch(e=>{console.error(e);process.exit(1)});
