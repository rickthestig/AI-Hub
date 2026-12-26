// node portal_tests/files_found_test.js (hub_tests/smalls_cases.py runs it)
// Hub 1.307.0: what a drive through projects and files in a real browser found. The resume prompt and the card go on from the newest real work; the way back from an older
// revision; which version of a file is on screen; the numbers after a ticked box; a line brought into view without moving the page; whose lock it is and whom it stops; a hit on a
// checkpoint opens History; the new project form says what the choice does.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {env,settle}=require('./portal_data_env.js');
const read=f=>fs.readFileSync(path.join(__dirname,'..','static','js',f),'utf8'),cut=(f,a,b)=>{const s=read(f),i=s.indexOf(a);assert(i>=0,a);const j=s.indexOf(b,i);assert(j>i,b);return s.slice(i,j)};
(async()=>{
  { // Continue this project
    const p=env([]);p.run(cut('views.js','function resumeParts(','// The main menu'));
    p.run("current={id:'p',name:'Shop',selected_revision:9,checkpoint:{summary:'Start page: brought up to date',prompt:'',next_steps:''},work:{done:{revision:8,text:'Add the basket'},prompt:{revision:7,text:'Build it'},next:{revision:5,text:'Test it'}}}");
    let t=p.run('resumeText()');assert.match(t,/revision 9\./);assert.match(t,/Last prompt \(from revision 7\):\nBuild it/);assert.match(t,/Completed \(from revision 8\):\nAdd the basket/);assert.match(t,/Next steps \(from revision 5\):\nTest it/);assert.doesNotMatch(t,/Start page/);
    p.run("current.work.next=null;current.work.prompt=null");t=p.run('resumeText()');assert.match(t,/Next steps:\nReview the project/);assert.match(t,/Last prompt:\nNo prompt/);
    p.run("delete current.work;current.checkpoint={summary:'Done',prompt:'Ask',next_steps:'Go on'}");assert.match(p.run('resumeText()'),/Last prompt:\nAsk\n\nCompleted:\nDone\n\nNext steps:\nGo on\n/);
  }
  { // The way back from an older revision, and a version of one file
    const p=env([],{ids:{'historical-banner':'div','file-pane-body':'div'},pre:'var opened=[];async function openProject(...a){opened.push(a)}'});
    for(const id of ['restore-revision','compare-latest','archive-project','archived-badge']){const n=p.make('button');n.id=id;p.main.append(n)}
    p.run('function projectMenu(){}'+cut('actions.js','function renderProjectActions(','// Restore: first a preview'));
    p.run("current={id:'p',revision:9,selected_revision:3};renderProjectActions()");const go=p.button('historical-banner','Go to the latest');assert(go);go.onclick();await settle();assert.deepEqual(JSON.parse(p.run('JSON.stringify(opened)')),[['p']]);
    p.run("current.selected_revision=9;renderProjectActions()");assert.equal(p.nodes['historical-banner'].hidden,true);
    p.run("var seen=[];async function renderPreview(b,f){seen.push(f.revision)}"+cut('files.js','function fileHistoryLine(',"fileHistoryButton($('file-pane-download')"));
    p.run("auto=()=>({complete:true,versions:[{revision:3,op:'change',created:5,by:'Laptop',session:'cse_0123456789',hash:'h',size:1}]});showFileHistory($('file-pane-body'),{project_id:'p',path:'a.md',revision:9})");await settle();
    assert.doesNotMatch(p.flat('file-pane-body'),/cse_/);const which=p.walk(p.nodes['file-pane-body']).find(n=>n.className==='file-version');assert.equal(which.hidden,true);
    p.button('file-pane-body','View').onclick();await settle();assert.equal(which.hidden,false);assert.equal(which.textContent,'Revision 3, d');p.button('file-pane-body','Back to history').onclick();assert.equal(which.hidden,true);
  }
  { // After a ticked box the page says the new revision
    const ids={};for(const i of ['revision','project-meta','resume','revision-zip','files-note','count-files','count-history'])ids[i]='span';
    const p=env([],{ids,pre:"function resumeText(){return 'r'+current.revision}function renderHistory(){}var fileMeta=()=>'',paneFile=null,dialogFile=null"});
    p.run(cut('detail.js','function projectRevisionSaid(','function renderDetail(')+cut('md-ticks.js','async function mtMoved(',"if(typeof document!=='undefined'"));
    p.run("current={id:'p',revision:1,selected_revision:1,manifest:{a:'1'},history_total:1};projectRevisionSaid()");assert.equal(p.nodes['files-note'].textContent,'1 file in revision 1');
    p.run("auto=()=>({id:'p',revision:2,selected_revision:2,manifest:{a:'2'},history_total:2});mtMoved({project_id:'p',path:'a',revision:1},{revision:2},false,null)");await settle();
    assert.deepEqual(['revision','files-note','count-history','resume'].map(i=>p.nodes[i].textContent),['Revision 2 · latest','1 file in revision 2','2','r2']);
  }
  { // Into view inside the part that scrolls: the page stays
    const p=env([]);p.run("function getComputedStyle(n){return {overflowY:n.flow||'visible'}}");
    const pane=p.make('div'),row=p.make('span');pane.flow='auto';pane.append(row);p.main.append(pane);Object.defineProperty(row,'parentElement',{get:()=>row.parentNode});Object.assign(pane,{scrollHeight:2000,clientHeight:400,clientTop:0,scrollTop:0});
    let y=1000;const asked=[];pane.getBoundingClientRect=()=>({top:100});row.getBoundingClientRect=()=>({top:100+y-pane.scrollTop,height:20});row.scrollIntoView=o=>asked.push(o.block);p.env.row_=row;
    p.run('paneShow(row_)');assert.equal(pane.scrollTop,810,'in the middle of the pane');assert.deepEqual(asked,['nearest'],'the page moves only when the line is still out of sight');
    y=820;p.run("paneShow(row_,'nearest')");assert.equal(pane.scrollTop,810,'seen already: nothing moves');
    pane.scrollHeight=400;asked.length=0;p.main.parentNode.parentElement=null;Object.defineProperty(pane,'parentElement',{get:()=>p.document.body});p.run('paneShow(row_)');assert.deepEqual(asked,['center'],'no part of its own scrolls: the page does');
  }
  { // A lock somebody else holds
    const p=env([]);p.run(cut('file-editor.js','/** 1.307.0: is a save over',"/** Why a file can't be edited here"));
    assert.deepEqual([{locks:'enforce',locks_refuse:true},{locks:'enforce',locks_refuse:false},{locks:'enforce'},{locks:'warn',locks_refuse:false}].map(a=>{p.env.a_=a;return p.run('edLockRefuses(a_)')}),[true,false,true,false],'an older hub does not say: as before');
    p.env.ci_={locks:[{path:'a.md',expires:5,note:'busy',holder:{label:'Laptop',session:'cse_01'}}],reasons:['a.md is locked by Laptop, session cse_01 until 2026-12-26 10:00 UTC: busy (a save that touches it is refused)','Codex intends to change a.md (intent i1): x']};
    assert.deepEqual([...p.run("edReasons(ci_,'a.md')")],['Laptop holds a lock on this file until then: busy.','Codex intends to change a.md (intent i1): x']);
    assert.match(read('canvas-edit.js'),/edLockRefuses\(st\.access\)/);assert.match(read('file-manage.js'),/edLockRefuses\(access\)/);
  }
  { // New file is not offered on an older revision; after a save the file keeps its mark in the Explorer
    const p=env([],{ids:{files:'div'},pre:"var g_={id:'p',revision:3,manifest:{}},marked=[];async function edAccess(){return {may_edit:true,archived:false}}async function openProject(){}function narrowFiles(){return false}async function selectFile(){}function fxProjectMark(x){marked.push(x)}"});
    p.run(cut('file-editor.js','function edNewFileButton(','function edInit(')+cut('file-editor.js','async function edAfterSave(','async function edDeployNote(')+';window.b_=edNewFileButton(()=>g_)');
    await p.run('b_._refresh()');assert.equal(p.env.b_.hidden,false);p.run('g_.old=true');await p.run('b_._refresh()');assert.equal(p.env.b_.hidden,true);
    const row=p.make('button');row.className='file';row.dataset.path='docs/a.md';p.nodes.files.append(row);p.run("current={id:'p'};edAfterSave({project_id:'p',path:'docs/a.md'})");await settle();assert.deepEqual([...p.run('marked')],['docs/a.md']);
  }
  { // A hit on a checkpoint's notes
    const p=env([],{pre:"var shown=[];function showPane(n){shown.push(n)}async function openProject(id,r){current={id,selected_revision:r}}"});p.run(cut('search-all.js','async function openFoundNote(','/** Open a hit where it lives'));
    p.run("openFoundNote('p',4)");await settle();assert.deepEqual([p.run('current.selected_revision'),[...p.run('shown')]],[4,['history']]);
    assert.match(read('search-all.js'),/kind==='notes'\)return openFoundNote/);
  }
  { // New project: the words follow the choice
    const p=env([],{ids:{'create-form':'form'}});const f=p.nodes['create-form'],acts=p.make('div');acts.className='actions';f.append(acts);p.env.creationField=p.make('label');
    p.run(cut('projects.js','const projectStarters=','/* 1.203.0 (UX-12)')+';window.starter_=starter;window.hint_=starterHint');
    assert.match(p.env.hint_.textContent,/^Starts empty: nothing is saved/);p.env.starter_.value='course';p.env.starter_.onchange();assert.match(p.env.hint_.textContent,/^Creates README\.md and AI_CONTEXT\.md/);
    p.env.starter_.value='';p.fire(f,'reset');await p.advance(10);assert.match(p.env.hint_.textContent,/^Starts empty/);
  }
  console.log('what the drive through projects and files found: ok');
})().catch(e=>{console.error(e);process.exit(1)});
