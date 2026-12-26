// node portal_tests/four_changes_test.js (hub_tests/four_changes_cases.py runs it)
// Hub 1.269.0: a link to a panel of Settings, General lands on it although Setup and routing fills in above it, unless the person went on
// meanwhile (static/js/settings-page.js, setup-discovery.js), and Approvals says what can wait there in at most two sentences (approvals.js).
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {env,settle}=require('./portal_data_env.js');
const read=f=>fs.readFileSync(path.join(__dirname,'..','static',f),'utf8'),between=(s,a,b)=>{const i=s.indexOf(a);assert(i>=0,a);return s.slice(i,s.indexOf(b,i))};
let done=false;process.on('exit',()=>{if(!done)process.exitCode=1});
(async()=>{
  { // openHubSettings: there at once, and there again once what fills in above it has come
    const page=(away)=>{
      const p=env([],{ids:{'settings-search':'input','settings-thinking':'article','settings-usage':'article'}});p.env.scrollY=0;
      p.run(`var scrolls=[],came,settingsTabs={current:'general',select(t){settingsTabs.current=t;settingsTabs.loading=Promise.resolve();settingsTabs.growing=new Promise(r=>{came=r})}};function revealIn(){}function run(f){return f}`);
      p.run(between(read('js/settings-page.js'),'function openHubSettings(','settingsBuild();'));
      for(const id of ['settings-thinking','settings-usage']){const h=p.document.createElement('h3');h.scrollIntoView=()=>p.env.scrolls.push(id);p.nodes[id].append(h);p.nodes[id].querySelector=()=>h}
      return p};
    let p=page();p.run(`openHubSettings('general','settings-thinking')`);await settle();assert.deepEqual([...p.env.scrolls],['settings-thinking']);assert(p.document.activeElement===p.nodes['settings-thinking'].children[0]);
    p.run('came()');await settle();assert.deepEqual([...p.env.scrolls],['settings-thinking','settings-thinking']);
    p=page();p.run(`openHubSettings('general','settings-thinking')`);await settle();p.env.scrollY=300;p.run('came()');await settle();assert.equal(p.env.scrolls.length,1,'scrolled on meanwhile: left alone');
    p=page();p.run(`openHubSettings('general','settings-thinking')`);await settle();p.document.activeElement=p.document.body;p.run('came()');await settle();assert.equal(p.env.scrolls.length,1,'pressed something else meanwhile');
    p=page();p.run(`openHubSettings('usage','settings-usage')`);await settle();p.run('came()');await settle();assert.equal(p.env.scrolls.length,1,'other tabs do not fill in like that');
  }
  { // whoever waits for Setup and routing waits for its rules too
    const p=env(['js/setup-discovery.js'],{ids:{'settings-pane-general':'div'},pre:`function portalMay(op){return ['setup_discovery','setup_route_rules'].includes(op)}var fmtMoney=n=>'$'+n;setTimeout=f=>{Promise.resolve().then(f)};
      function settingsPanel(tab,id,title,about){const n=el('article');n.id=id;document.getElementById('settings-pane-'+tab).append(n);return n}
      auto=op=>op==='setup_discovery'?{checklist:[],roles:[],machines:[],complete:true,note:'',took_ms:1,fixture:null,fixtures:[]}:undefined`});
    let over=false;const load=p.run('setupDiscoveryLoad()').then(()=>{over=true});await settle();assert(p.nodes['setup-discovery-rules']);assert.equal(over,false);
    p.run('held.setup_route_rules')[0].y({hub:{},effective:{data_text:'may go anywhere',computers:[],caps:{}},roles:[],caps:[],today:{}});await load;assert.match(p.flat('setup-discovery-rules'),/may go anywhere/);
  }
  { // Approvals: the words over what waits
    const p=env([],{ids:{'settings-pane-approvals':'div'},pre:`function settingsPanel(tab,id,title,about){const n=el('article');n.id=id;n.append(el('h3',title),el('p',about));document.getElementById('settings-pane-'+tab).append(n);return n}`});
    p.load('js/approvals.js');p.run('approvalsBuild()');const about=p.nodes['settings-approvals-waiting'].children[1].textContent;
    assert(about.split(/[.](?:\s|$)/).filter(Boolean).length<=2,about);console.log('WAITS '+about);
  }
  done=true;console.log('four changes: ok');
})().catch(e=>{console.error(e);process.exit(1)});
