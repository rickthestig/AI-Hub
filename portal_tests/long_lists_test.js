// node portal_tests/long_lists_test.js (hub_tests/portal_data_cases.py runs it)
// Hub 1.231.0: Projects has a filter by name (from nine on, with a count) and, in the default look, the sort menu of the Animated look under
// the same key; Skills draws 60 cards at a time.
const assert=require('node:assert/strict'),fs=require('node:fs');
const {env,settle}=require('./portal_data_env.js');
const read=f=>fs.readFileSync(__dirname+'/../static/js/'+f,'utf8'),between=(s,a,b)=>s.slice(s.indexOf(a),s.indexOf(b));
const names=p=>p.walk(p.nodes['project-list']).filter(n=>n.tag==='h2').map(n=>n.textContent).join();
function projectsPage(pre='',stored){
  const ids={'project-list':'div','toggle-archived':'button',search:'input','search-kind':'select','search-history-row':'div'};
  const p=env([],{pre,ids});if(stored)p.local.setItem('aihub-project-sort',stored);
  p.run(`var searched=[];async function runSearch(){searched.push([$('search').value,$('search-kind').value])}async function openProject(){}`+between(read('projects.js'),'let showArchived=false','/* ---- Search: results follow'));
  p.type=v=>{const f=p.nodes['project-filter'];f.value=v;f.oninput()};
  return p;
}
const list=n=>`projects=[...Array.from({length:${n}},(_,i)=>({id:'p-'+i,name:'Project '+i,description:i===2?'the Lab gateway':'',revision:i===5?99:i,updated:100-i})),{id:'old-1',name:'Old lab',archived:true,revision:1,updated:1}]`;
(async()=>{
  { // Few projects: no extra row. Nine: a filter, in the hub's own order.
    const p=projectsPage();p.run(list(8)+';renderProjects(false)');assert.equal(p.nodes['project-list-tools'].hidden,true);
    p.run(list(12)+';renderProjects(false)');assert.equal(p.nodes['project-list-tools'].hidden,false);assert.equal(names(p),Array.from({length:12},(_,i)=>'Project '+i).join());
    p.type('PROJECT 1');assert.equal(names(p),'Project 1,Project 10,Project 11');assert.equal(p.nodes['project-filter-count'].textContent,'3 of 12');
    p.type('gateway project');assert.equal(names(p),'Project 2','every word, in any order, the description too');p.type('p-7');assert.equal(names(p),'Project 7');
    // Fewer than nine because of the filter: the box stays while it is in use.
    p.run(list(8)+';renderProjects(false)');assert.equal(p.nodes['project-list-tools'].hidden,false);p.run(list(12));
    // Archived ones that match are offered, and nothing found offers the search through everything.
    p.type('lab');assert.equal(names(p),'Project 2');p.button('project-list','Show 1 in archived').onclick();assert.equal(names(p),'Project 2,Old lab');p.run('showArchived=false');
    p.type('nowhere');assert.match(p.flat('project-list'),/No project here is called that/);p.button('project-list','Search everything for "nowhere"').onclick();await settle();
    assert.deepEqual([...p.run('searched[0]')],['nowhere','search_everything']);
    p.type('');assert.equal(p.nodes['project-filter-count'].textContent,'');assert.equal(p.walk(p.nodes['project-list']).filter(n=>n.tag==='h2').length,12);
    // The sort menu, kept under the Animated look's key.
    const s=p.nodes['project-sort-plain'];assert.equal(s.value,'updated');s.value='saves';s.onchange();assert(names(p).startsWith('Project 5,Project 11,Project 10'));assert.equal(p.local.getItem('aihub-project-sort'),'"saves"');
    s.value='name';s.onchange();assert(names(p).startsWith('Project 0,Project 1,Project 2'));
    assert.equal(p.walk(p.main).filter(n=>n.id==='project-list-tools').length,1);
  }
  { // The choice made in either look opens with it; the Animated look keeps its own menu, and its order.
    const p=projectsPage('','"name"');p.run(list(12)+';projects[0].name="Zed";renderProjects(false)');assert(names(p).endsWith('Zed'));
    const a=p.make('div');a.id='project-order';p.main.append(a);p.run('renderProjects(false)');assert(names(p).startsWith('Zed'),'ui/project-order.js puts them in order');assert.equal(p.nodes['project-sort-plain'].parentNode.hidden,true);
    assert.match(fs.readFileSync(__dirname+'/../static/ui/project-order.js','utf8'),/SORT_KEY = 'aihub-project-sort'/);
  }
  { // Skills
    const ids={'skill-list':'div','skill-filter':'input','skill-sort':'select','skill-count':'span'};
    const p=env([],{ids,pre:`var similar=[];function searchSimilarInto(b,q){similar.push(q)}async function showSkill(){}`});p.nodes['skill-sort'].value='name';
    const src=read('skills.js');p.run(read('word-match.js'));p.run(between(src,'let skillList=[]','function renderSkillTags')+between(src,'const SKILL_PAGE','async function skills'));
    p.run(src.split('\n').find(l=>l.startsWith("$('skill-filter').oninput")));
    p.run(`skillList=Array.from({length:364},(_,i)=>({name:(i%2?'web-':'lab-')+String(i).padStart(3,'0'),description:'d',version:1,author:'a',bytes:10,uses:i}))`);
    const cards=()=>p.nodes['skill-list'].children.length,more=()=>p.button(p.main,/^Show \d+ more$/);
    p.run('renderSkills(false)');assert.equal(cards(),60);assert.equal(p.nodes['skill-count'].textContent,'364 skills');assert.match(p.flat('skill-more'),/Showing 60 of 364/);
    more().onclick();assert.equal(cards(),120);assert.equal(p.document.activeElement,p.nodes['skill-list'].children[60]);assert.equal(p.run('similar.length'),1,'the search by meaning is not asked again');
    p.run('renderSkills(false)');assert.equal(cards(),120,'a reload of the list keeps what was opened');
    // Typing waits a moment, then starts at the first 60.
    const f=p.nodes['skill-filter'];for(const v of ['w','we','web-']){f.value=v;f.oninput()}assert.equal(cards(),120);await p.advance(130);
    assert.equal(cards(),60);assert.equal(p.nodes['skill-count'].textContent,'182 of 364');assert.equal(p.run('similar.length'),3);
    more().onclick();more().onclick();more().onclick();assert.equal(cards(),182);assert.equal(more(),undefined);
    p.nodes['skill-sort'].value='uses';p.run('renderSkills(false)');assert.equal(cards(),60);
    f.value='zzz';p.run('renderSkills(false)');assert.equal(more(),undefined);assert.match(p.flat('skill-list'),/No skills match/);
  }
  console.log('long lists: ok');
})().catch(e=>{console.error(e);process.exit(1)});
