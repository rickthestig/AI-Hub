// node portal_tests/browser_look_fixes_test.js (hub_tests/browser_look_fixes_cases.py runs it)
// Hub 1.227.0, fixes from a look at the live portal in a real browser:
//   1. Connect devices, Computers: each computer's id has the portal's Copy button beside it (static/js/connections.js connComputerId,
//      static/js/copy.js), in Details since 1.291.0. The button is made with the id, so every redraw has it; its name says whose id it copies.
//   2. Buttons that read as plain text are ordinary small outlined buttons now: Edit name and description by a project's heading; File
//      explorer, Refresh and New task on Home; and the borderless buttons of a project's Settings tab.
// The Dates, times and money form is checked in display_choices_test.js and the provider forms in worker_providers_test.js.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {page,STATIC}=require('./smalls_env.js');
const read=f=>fs.readFileSync(path.join(STATIC,f),'utf8');
const settle=async()=>{for(let i=0;i<60;i++)await Promise.resolve()};
const cut=(src,from,to)=>{const a=src.indexOf(from),b=src.indexOf(to,a+1);assert(a>=0&&b>a,'cannot find '+from);return src.slice(a,b)};
const CONN=read('js/connections.js'),HEAD=cut(CONN,'function connComputerId(','\nasync function connections('),COUNT=cut(read('js/helpers.js'),'function countNoun(','\n');

let finished=false;
process.on('exit',()=>{if(!finished){console.error('The test stopped before its end: something it waited for never came.');process.exitCode=1}});
(async()=>{
/* ---- 1. A Copy button beside each computer's id ---- */
{
  const p=page();
  p.env.copyNoStart=true;
  const clip=[];p.env.navigator.clipboard={writeText:async t=>{clip.push(t)}};
  p.run(COUNT);p.run(HEAD);p.load('js/copy.js');   // the page's order: connections.js early, copy.js late; the heading reaches it when it is drawn
  const els=n=>n.children.filter(c=>c.tag!=='#text');
  const PCS=[{id:'pc-0a1b2c3d4e5f',name:'Desk PC'},{id:'pc-ffee00112233',name:'Laptop <b>two</b>'}];
  const draw=()=>{const heads=PCS.map((pc,i)=>{const d=p.document.createElement('div');d.append(p.run('connComputerHead')(pc,2-i),p.run('connComputerId')(pc));return d});p.main.replaceChildren(...heads);return heads};
  const [a,b]=draw();
  // The heading: the name, then how many clients. In Details: the id with its button.
  const top=h=>els(els(h)[0]);assert.equal(els(a)[0].className,'computer-head');
  assert.deepEqual(top(a).map(n=>[n.tag,n.className]),[['strong',''],['small','muted']]);assert.equal(els(a)[1].className,'computer-id small-note');
  assert.equal(top(a)[0].textContent,'Desk PC');assert.equal(top(a)[1].textContent,'2 clients');assert.equal(top(b)[1].textContent,'1 client');
  const idBox=h=>els(h)[1],button=h=>els(idBox(h))[1];
  assert.deepEqual(els(idBox(a)).map(n=>n.tag),['small','button'],'the id, then Copy, kept together');
  assert.equal(els(idBox(a))[0].textContent,'pc-0a1b2c3d4e5f');assert.equal(els(idBox(a))[0].className,'muted');
  // The portal's own Copy button, named for the computer it belongs to.
  assert.equal(button(a).textContent,'Copy');assert.equal(button(a).type,'button');assert(button(a).classList.contains('copy-btn'));
  assert.equal(button(a).getAttribute('aria-label'),'Copy computer id of Desk PC');
  assert.equal(button(b).getAttribute('aria-label'),'Copy computer id of Laptop <b>two</b>');
  assert.equal(p.walk(b).filter(n=>n.tag==='b').length,0,'a name is shown as text only');
  // Each copies its own id, and says so to a screen reader.
  p.fire(button(a),'click');await settle();p.fire(button(b),'click');await settle();
  assert.deepEqual(clip,['pc-0a1b2c3d4e5f','pc-ffee00112233']);
  assert.equal(button(b).textContent,'Copied');
  await p.advance(40);assert.equal(p.body.children.find(n=>n.className==='copy-said sr-only').textContent,'Copied computer id of Laptop <b>two</b>.');
  await p.advance(1800);assert.equal(button(b).textContent,'Copy');
  // The list is drawn again every so often: each new heading has its own button at once, and the sweep for marked elements adds no second one.
  for(let i=0;i<3;i++){
    const heads=draw();
    assert.equal(p.run('copyDecorate(document)'),0);
    for(const h of heads)assert.equal(p.walk(h).filter(n=>n.tag==='button'&&n.classList.contains('copy-btn')).length,1,'one Copy per computer after redraw '+(i+1));
    assert.equal(p.walk(p.main).filter(n=>n.tag==='button').length,2);
  }
  clip.length=0;p.fire(button(p.main.children[0]),'click');await settle();assert.deepEqual(clip,['pc-0a1b2c3d4e5f'],'the new button works');
  // A page where copy.js did not load still shows the id.
  const bare=page();bare.run(COUNT);bare.run(HEAD);
  const plain=bare.run('connComputerId')(PCS[0]);
  assert.deepEqual(bare.walk(plain).filter(n=>n.tag==='button').length,0);assert(bare.text(plain).includes('pc-0a1b2c3d4e5f'));
  // The list uses it, with the guard on a computer without clients kept; the heading wraps on a phone and the id stays with its button.
  assert(CONN.includes('if(pc.id&&members.length){const head=connComputerHead(pc,members.length);members[0].groupHead=head;'));
  const css=read('style.css');
  assert(css.includes('.computer-head{flex-wrap:wrap;row-gap:2px}'));
  assert(css.includes('.computer-id{display:inline-flex;align-items:baseline;white-space:nowrap}'));
  assert(css.includes('.computer-head>strong{min-width:0;overflow-wrap:anywhere}'),'a long name breaks instead of pushing the page sideways');
}

/* ---- 2. Buttons that read as buttons ---- */
{
  const css=read('style.css'),index=read('index.html');
  // The ordinary button is outlined on a raised surface; .sm only makes it smaller; .ghost is the borderless one. None of the three changed.
  assert(css.includes('button,.button{display:inline-flex;align-items:center;justify-content:center;gap:7px;border:1px solid var(--line-2);background:var(--surface-2);'));
  assert(css.includes('.ghost{background:transparent;border-color:transparent;color:var(--text-2)}'));
  assert(css.includes('.sm{min-height:30px;padding:5px 10px;font-size:12.5px}'));
  // Home: New task beside New project, and Refresh; File explorer is put beside Refresh by its own script.
  assert(index.includes('<button id="home-task" type="button" hidden>New task</button><button id="new-project" class="primary" type="button">'),'New task: outlined, second to the solid New project');
  assert(index.includes('<button class="ghost sm" id="home-refresh" type="button">Refresh</button>'));
  assert(read('js/file-explorer.js').includes("const b=el('button','File explorer','chip');b.id='home-explorer'"));
  // A project's heading: Edit name and description.
  assert(read('js/project-rename.js').includes("meta.append(prButton('project-edit','sm'));"));
  // A project's Settings tab: no borderless button is left in the scripts that fill it (a red-outlined danger-ghost has a border; a
  // link-button is a link inside a sentence).
  const tab=['handoffs.js','removal-guard.js','change-review.js','git-link.js','peer-hubs.js','share-links.js','readme-refresh.js','deps.js','live-checks.js','project-templates.js',
    'project-secrets.js','secret-checks.js','project-rename.js','locks.js','scratchpad.js'];
  const quiet=/(['" ])ghost(['" ])/;   // the class ghost alone, not danger-ghost
  for(const f of tab){
    const made=read('js/'+f).split('\n').filter(l=>/el\('button'|Button\('/.test(l)&&quiet.test(l)&&!/Cancel/.test(l));
    assert.deepEqual(made,[],f+' still makes a borderless button');
  }
  const templates=read('js/project-templates.js');
  for(const label of ["Keep this project\\'s setup as a template",'Keep the pasted template','Export','Remove this template','Roll back'])
    assert(templates.includes("el('button','"+label+"','sm')"),label);
  assert(read('js/share-links.js').includes("shareLinksButton('Views','',async()=>{"));
  assert(read('js/detail.js').includes("el('button','Ask controller to choose a profile','sm')"));
  // Dates, times and money: Use the defaults.
  assert(read('js/display-settings.js').includes("displaySettingsEl('button','Use the defaults','sm')"));
}
finished=true;
console.log('browser look fixes: ok');
})().catch(e=>{console.error(e);process.exit(1)});
