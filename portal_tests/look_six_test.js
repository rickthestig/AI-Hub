// node portal_tests/look_six_test.js (hub_tests/look_six_cases.py runs it)
// Faults seen on the live hub 1.280.0: another section of Settings starts at its top, a plan's reading from before its reset is not shown as
// what is left now, and a computer with two keys is not compared with itself.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {env,settle}=require('./portal_data_env.js');
const read=f=>fs.readFileSync(path.join(__dirname,'..','static',f),'utf8'),between=(s,a,b)=>{const i=s.indexOf(a);assert(i>=0,a);return s.slice(i,s.indexOf(b,i))};
let done=false;process.on('exit',()=>{if(!done)process.exitCode=1});
(async()=>{
  { const p=env([],{pre:`var moved=[],bar='';getComputedStyle=()=>({getPropertyValue:()=>bar});scrollBy=o=>moved.push(o.top)`});
    p.run(between(read('js/settings-page.js'),'function settingsToTop(','function settingsBuild('));
    const to=(top,width=800)=>{p.run('moved.length=0');p.run(`settingsToTop({offsetWidth:${width},getBoundingClientRect:()=>({top:${top}})})`);return [...p.run('moved')]};
    assert.deepEqual(to(-900),[-918],'up to its top');assert.deepEqual(to(120),[],'its top is in sight: nothing moves');assert.deepEqual(to(-900,0),[],'not on the page');
    p.run(`bar='60px'`);assert.deepEqual(to(20),[-58],'clear of the bar on a phone');p.run('settingsToTop(null)');
    const s=read('js/settings-page.js');assert.match(s,/if\(changed\)settingsToTop\(v\)/);assert.match(s,/if\(changed\)settingsToTop\(pane\)/);
  }
  { const p=env(['js/plan-room.js'],{ids:{box:'div'},pre:`function portalMay(){return true}function timeEl(){return el('time','Dec 11')}`});p.run('var now=Date.now()/1000');p.run(`roomDraw(document.getElementById('box'),{plans:[{id:'a',name:'Old',ticked:false,at:now-9e5,state:'stale',words:'',windows:[{meter:'seven_day',left:0,resets:now-8e5}]},
      {id:'b',name:'New',ticked:false,at:now,state:'low',words:'',windows:[{meter:'seven_day',left:40,resets:now+9e4}]}],ranges:{from_left:[1,99],long_hours:[1,99],short_hours:[1,99],most_day:[1,99],keep:[1,99]},from_left:30,long_hours:20,short_hours:1,most_day:5,keep:10,hours:null,waiting:0,days:[],marked:[],state:[],plans_state:[]})`.replace(/\n\s*/g,''));
    const t=p.flat('box');assert.match(t,/Old.*Week: has reset since, so what is left is not known/);assert.doesNotMatch(t,/ 0 percent left/);assert.match(t,/New.*Week: 40 percent left, resets /);
  }
  done=true;console.log('look six: all checks passed');
})();
