// node portal_tests/display_choices_test.js (hub_tests/display_choices_cases.py runs it, with TZ=UTC)
// Hub 1.217.0, display choices for dates, times and money: static/js/display.js (the one place that formats) and
// static/js/display-settings.js (the panel), each run in its own sandbox with its own Date and Intl, a fixed clock and a stand-in page.
// Covered: every choice and every function; zones (half-hour offsets, summer time, the date changing across midnight, a zone this browser
// does not know); the wrappers over Date.prototype.toLocale*String and Intl.DateTimeFormat (only while a choice is made, never over what a
// caller passed, never for a caller that names its own language, no loop when the browser's own function calls back, taken off again);
// week starts; money formats, rounding and the approximate second currency; storage that fails; and the panel's controls.
process.env.TZ='UTC';
const fs=require('node:fs'),vm=require('node:vm'),path=require('node:path'),assert=require('node:assert/strict');
const top=path.join(__dirname,'..'),read=f=>fs.readFileSync(path.join(top,f),'utf8');
const SRC=read('static/js/display.js'),PANEL=read('static/js/display-settings.js');
const T=Date.UTC(2026,11,21,20,3,22)/1000;   // Mon 21 Dec 2026 20:03:22 UTC: 14:03 in Chicago, 21:03 in Berlin, 01:33 on the 22nd in Kolkata
const EN=new Intl.DateTimeFormat().resolvedOptions().locale==='en-US';   // exact wording is checked in US English; the rules in any language
let checks=0;
const eq=(a,b,m)=>{checks++;assert.equal(a,b,m)},ok=(v,m)=>{checks++;assert(v,m)},same=(a,b,m)=>{checks++;assert.deepEqual(a,b,m)};
const en=(a,b,m)=>{if(EN)eq(a,b,m)};

/* ---- A stand-in page ---- */
function page(opts={}){
  const made=[],listeners={},sent=[],kept=new Map(Object.entries(opts.stored||{})),writes=[];
  class Node{
    constructor(tag){this.tagName=String(tag).toUpperCase();this.children=[];this.parentNode=null;this.attrs={};this.dataset={};this.hidden=false;this._text='';this.className='';this._value='';this.checked=false;this.title='';made.push(this)}
    set id(v){this._id=v}get id(){return this._id||''}
    set textContent(t){this._text=String(t);for(const c of this.children)if(typeof c==='object')c.parentNode=null;this.children=[]}
    get textContent(){return this._text+this.children.map(c=>typeof c==='string'?c:c.textContent).join('')}
    _out(x){if(x&&typeof x==='object'&&x.parentNode){const p=x.parentNode;p.children.splice(p.children.indexOf(x),1);x.parentNode=null}}
    append(...xs){for(const x of xs){this._out(x);if(x&&typeof x==='object')x.parentNode=this;this.children.push(x)}}
    replaceChildren(...xs){for(const c of this.children)if(typeof c==='object')c.parentNode=null;this.children=[];this._text='';this.append(...xs)}
    insertBefore(x,ref){this._out(x);x.parentNode=this;const i=this.children.indexOf(ref);if(i<0)this.children.push(x);else this.children.splice(i,0,x);return x}
    setAttribute(k,v){this.attrs[k]=String(v)}getAttribute(k){return this.attrs[k]}
    get options(){return this.children.filter(c=>c.tagName==='OPTION')}
    get value(){if(this.tagName!=='SELECT')return this._value;const o=this.options;return o.some(x=>x.value===this._value)?this._value:(o[0]?o[0].value:'')}
    set value(v){this._value=String(v)}
    get childElementCount(){return this.children.filter(c=>typeof c==='object').length}
    get isConnected(){return true}
    focus(){document.activeElement=this}
    all(){const out=[];for(const c of this.children)if(typeof c==='object')out.push(c,...c.all());return out}
  }
  const document={hidden:false,activeElement:null,body:{classList:{contains:c=>(opts.bodyClass||'')===c}},createElement:t=>new Node(t),
    getElementById:id=>made.find(n=>n.id===id&&(n.parentNode||n===opts.root))||made.find(n=>n.id===id)||null,
    querySelectorAll:sel=>sel==='time[data-t]'?made.filter(n=>n.tagName==='TIME'&&n.dataset.t!==undefined&&!n.gone):[]};
  const localStorage={
    getItem(k){if(opts.noStorage)throw Error('blocked');return kept.has(k)?kept.get(k):null},
    setItem(k,v){if(opts.noStorage||opts.fullStorage)throw Error('full');kept.set(k,String(v));writes.push([k,String(v)])},
    removeItem(k){if(opts.noStorage)throw Error('blocked');kept.delete(k);writes.push([k,null])}};
  const env={console,document,localStorage,navigator:{language:opts.language||'en-US'},notices:[],
    addEventListener:(t,f)=>{(listeners[t]=listeners[t]||[]).push(f)},dispatchEvent:e=>{sent.push(e);for(const f of listeners[e.type]||[])f(e);return true},
    CustomEvent:class{constructor(type,init){this.type=type;this.detail=init&&init.detail}},setInterval:()=>0};
  env.notice=(t,bad)=>env.notices.push([t,!!bad]);
  vm.createContext(env);
  const run=code=>vm.runInContext(code,env);
  run(`Date.now=()=>${T*1000};`);
  if(opts.before)run(opts.before);
  run(SRC);
  if(opts.panel)run(PANEL);
  const fire=(type,detail)=>{for(const f of listeners[type]||[])f({type,detail,key:detail&&detail.key})};
  return {run,env,kept,writes,sent,made,fire,document,Node,set:c=>run(`displaySet(${JSON.stringify(c)})`),native:name=>run(`Date.prototype.${name}===DISPLAY_RAW.${name}`)};
}

/* ---- 1. Nothing chosen: the browser's own way, to the minute, and the browser's own functions are left as they were ---- */
{
  const p=page();
  same(JSON.parse(JSON.stringify(p.run('displayChoices()'))),{clock:'auto',zone:'',zoneName:false,lists:'ago',week:'auto',usd:'symbol',cur:'',rate:0,rateDay:''});
  for(const n of ['toLocaleString','toLocaleDateString','toLocaleTimeString'])ok(p.native(n),n+' is the browser\'s own while nothing is chosen');
  ok(p.run('Intl.DateTimeFormat===DISPLAY_RAW.DateTimeFormat')&&!p.run('displayWrapOn')&&!p.run('displayActive()'));
  en(p.run(`fmtDateTime(${T})`),'Dec 21, 2026, 8:03 PM');en(p.run(`fmtDate(${T})`),'Dec 21, 2026');en(p.run(`fmtTime(${T})`),'8:03 PM');
  en(p.run(`fmtExact(${T})`),'Mon, Dec 21, 2026, 8:03:22 PM UTC');
  en(p.run(`fmtDateTime(${T},{seconds:true})`),'Dec 21, 2026, 8:03:22 PM');en(p.run(`fmtDateTime(${T},{year:false,weekday:true})`),'Mon, Dec 21, 8:03 PM');
  en(p.run(`fmtDate(${T},{year:false,weekday:true})`),'Mon, Dec 21');en(p.run(`fmtTime(${T},{seconds:true,zone:true})`),'8:03:22 PM UTC');
  // A list never shows seconds; the hover text always does, with the zone.
  ok(!/:22/.test(p.run(`fmtDateTime(${T})`))&&/:22/.test(p.run(`fmtExact(${T})`)));
  // A Date works like seconds; no time gives the caller's word, or a dash.
  eq(p.run(`fmtDateTime(new Date(${T*1000}))`),p.run(`fmtDateTime(${T})`));
  for(const none of ['0','null','undefined',"''",'NaN',"'x'",'false'])eq(p.run(`fmtDateTime(${none})`),'—',none);
  eq(p.run("fmtDateTime(0,{never:'never'})"),'never');eq(p.run("fmtAgo(null,{never:''})"),'');eq(p.run('fmtExact(0)'),'');eq(p.run("fmtWhen(0,{never:'never'})"),'never');
  // The browser's own functions give what they always gave.
  en(p.run(`new Date(${T*1000}).toLocaleString()`),'12/21/2026, 8:03:22 PM');
  eq(p.writes.length,0,'reading the choices writes nothing');
}

/* ---- 2. What is kept: only choices that differ from the default, as one small JSON value; junk is refused ---- */
{
  const p=page();
  eq(p.set({clock:'24',zone:'Europe/Berlin'}),true);
  same(JSON.parse(p.kept.get('aihub-display')),{clock:'24',zone:'Europe/Berlin'});
  p.set({zoneName:true,lists:'exact',week:'sun',usd:'code',cur:'EUR',rate:0.92,rateDay:'2026-12-21'});
  same(JSON.parse(p.kept.get('aihub-display')),{clock:'24',zone:'Europe/Berlin',zoneName:true,lists:'exact',week:'sun',usd:'code',cur:'EUR',rate:0.92,rateDay:'2026-12-21'});
  ok(p.kept.get('aihub-display').length<200,'one short value (the account keeps values up to 2,000 characters)');
  eq(p.sent.filter(e=>e.type==='aihub-display').length,2,'each change is announced');
  // Junk from storage or another device: each bad field falls back to its default, a good one beside it is kept.
  const clean=v=>JSON.parse(JSON.stringify(p.run(`displayClean(${JSON.stringify(v)})`)));
  const d=clean(null);
  same(clean({clock:'25',zone:'Europe/Ber lin',zoneName:'yes',lists:'never',week:'tue',usd:'euro',cur:'usd',rate:-1,rateDay:'yesterday',extra:1}),d);
  same(clean({zone:'<script>'}),d);same(clean({zone:'a'.repeat(65)}),d);same(clean({cur:'USD',rate:2}),Object.assign({},d,{rate:2}));
  same(clean({rate:'0.9'}),d);same(clean({rate:Infinity}),d);same(clean({rate:1e10}),d);same(clean('24'),d);same(clean([1]),d);
  same(clean({clock:'12',zone:'America/Argentina/Buenos_Aires',zoneName:1,cur:'JPY',rate:155.5}),Object.assign({},d,{clock:'12',zone:'America/Argentina/Buenos_Aires',zoneName:true,cur:'JPY',rate:155.5}));
  eq(clean({zone:'Etc/GMT+5'}).zone,'Etc/GMT+5');eq(clean({zone:'UTC'}).zone,'UTC');
  // Back to the defaults: the value is removed, not kept as an empty one.
  p.set(d);ok(!p.kept.has('aihub-display'));same(p.writes[p.writes.length-1],['aihub-display',null]);
  // A value that is not JSON, and a browser that keeps nothing: the defaults, no error; a choice still works for the visit and says it was not kept.
  eq(page({stored:{'aihub-display':'{not json'}}).run('displayChoices().clock'),'auto');
  const blocked=page({noStorage:true});eq(blocked.run('displayChoices().clock'),'auto');
  eq(blocked.set({clock:'24'}),false);en(blocked.run(`fmtTime(${T})`),'20:03');
  const full=page({fullStorage:true});eq(full.set({clock:'24'}),false);eq(full.run('displayChoices().clock'),'24');
  // Kept choices are read when the page opens, and apply before anything draws.
  const again=page({stored:{'aihub-display':'{"clock":"24","zone":"America/Chicago"}'}});
  en(again.run(`fmtDateTime(${T})`),'Dec 21, 2026, 14:03');ok(again.run('displayWrapOn'));
}

/* ---- 3. Clock ---- */
{
  const p=page();
  p.set({clock:'24'});en(p.run(`fmtTime(${T})`),'20:03');en(p.run(`fmtDateTime(${T})`),'Dec 21, 2026, 20:03');en(p.run(`fmtExact(${T})`),'Mon, Dec 21, 2026, 20:03:22 UTC');
  const midnight=Date.UTC(2026,11,21,0,3)/1000;
  ok(/^0?0:03$/.test(p.run(`fmtTime(${midnight})`)),'three minutes past midnight is 00:03, never 24:03: '+p.run(`fmtTime(${midnight})`));
  p.set({clock:'12'});en(p.run(`fmtTime(${T})`),'8:03 PM');en(p.run(`fmtTime(${midnight})`),'12:03 AM');
  p.set({clock:'auto'});en(p.run(`fmtTime(${T})`),'8:03 PM');
  eq(p.run('displayBrowser12()'),EN?true:p.run('displayBrowser12()'));
  ok(!/M/.test(page({stored:{'aihub-display':'{"clock":"24"}'}}).run(`fmtTime(${T})`)),'no AM or PM on a 24-hour clock');
  eq(p.run(`fmtDate(${T})`),page().run(`fmtDate(${T})`),'a date alone does not change with the clock');
}

/* ---- 4. Time zone, with a fixed clock ---- */
{
  const p=page();
  p.set({zone:'America/Chicago'});en(p.run(`fmtDateTime(${T})`),'Dec 21, 2026, 2:03 PM');en(p.run(`fmtExact(${T})`),'Mon, Dec 21, 2026, 2:03:22 PM CST');
  p.set({zone:'Europe/Berlin',clock:'24'});en(p.run(`fmtDateTime(${T})`),'Dec 21, 2026, 21:03');
  p.set({zone:'Asia/Kolkata'});en(p.run(`fmtDateTime(${T})`),'Dec 22, 2026, 01:33');en(p.run(`fmtDate(${T})`),'Dec 22, 2026');   // a half-hour zone, and already tomorrow there
  p.set({zone:'Pacific/Auckland',clock:'auto'});en(p.run(`fmtDate(${T})`),'Dec 22, 2026');en(p.run(`fmtTime(${T})`),'9:03 AM');
  p.set({zone:'Pacific/Honolulu'});en(p.run(`fmtDate(${Date.UTC(2026,11,22,5,0)/1000})`),'Dec 21, 2026');   // still yesterday there
  // Summer time: the same wall-clock rule, the right offset on each side of the change (US: 8 March 2026, 08:00 UTC).
  p.set({zone:'America/Chicago',clock:'24',zoneName:true});
  en(p.run(`fmtDateTime(${Date.UTC(2026,2,8,7,59)/1000})`),'Mar 8, 2026, 01:59 CST');en(p.run(`fmtDateTime(${Date.UTC(2026,2,8,8,0)/1000})`),'Mar 8, 2026, 03:00 CDT');
  p.set({zone:'Europe/Berlin'});
  ok(/21:03/.test(p.run(`fmtDateTime(${T})`))&&/22:03/.test(p.run(`fmtDateTime(${Date.UTC(2026,6,21,20,3)/1000})`)),'one hour ahead of UTC in winter, two in summer');
  eq(p.run('displayZoneName()'),'Europe/Berlin');ok(p.run(`displayZoneShort(${T})`).length>1);
  // The zone's short name: beside exact times when chosen, never beside a date alone, always in the hover text; a caller may force it either way.
  ok(/\d\d:\d\d \S+$/.test(p.run(`fmtDateTime(${T})`))&&/\S+$/.test(p.run(`fmtTime(${T})`)));
  eq(p.run(`fmtDate(${T})`),page({stored:{'aihub-display':'{"zone":"Europe/Berlin"}'}}).run(`fmtDate(${T})`));
  p.set({zoneName:false});en(p.run(`fmtDateTime(${T})`),'Dec 21, 2026, 21:03');en(p.run(`fmtDateTime(${T},{zone:true})`),'Dec 21, 2026, 21:03 GMT+1');
  ok(p.run(`fmtExact(${T})`).includes(p.run(`displayZoneShort(${T})`)),'the hover text always names the zone');
  p.set({zoneName:true});en(p.run(`fmtTime(${T},{zone:false})`),'21:03');
  // A zone this browser does not know (chosen on another device): this browser shows its own times, and the choice is kept, not wiped.
  const odd=page({stored:{'aihub-display':'{"zone":"Mars/Olympus_Mons","clock":"24"}'}});
  eq(odd.run('displayChoices().zone'),'Mars/Olympus_Mons');eq(odd.run('displayZone()'),'');en(odd.run(`fmtDateTime(${T})`),'Dec 21, 2026, 20:03');
  odd.set({lists:'exact'});eq(JSON.parse(odd.kept.get('aihub-display')).zone,'Mars/Olympus_Mons');
  eq(page().run('displayBrowserZone()'),'UTC');
}

/* ---- 5. "ago", what a list shows, and the <time> element ---- */
{
  const p=page(),ago=s=>p.run(`fmtAgo(${T}-(${s}))`);
  eq(ago(0),'just now');eq(ago(59),'just now');eq(ago(60),'1 min ago');eq(ago(119),'1 min ago');eq(ago(3599),'59 min ago');eq(ago(3600),'1 h ago');
  eq(ago(86399),'23 h ago');eq(ago(86400),'1 d ago');eq(ago(7*86400),'7 d ago');
  eq(ago(7*86400+1),p.run(`fmtDateTime(${T}-7*86400-1)`),'older than a week: the date and time, not "170 h ago"');
  eq(ago(-30),'just now','a clock a few seconds ahead is still now');eq(ago(-3600),p.run(`fmtDateTime(${T}+3600)`),'a time to come: the date and time');
  eq(p.run(`fmtAgo(${T}-600,{now:${T}+3000})`),'1 h ago','a caller may give the moment to count from');
  eq(p.run(`fmtWhen(${T}-300)`),'5 min ago');
  const n=p.run(`timeTag(${T}-300)`);
  eq(n.tagName,'TIME');eq(n.attrs.datetime,new Date((T-300)*1000).toISOString());eq(n.textContent,'5 min ago');eq(n.title,p.run(`fmtExact(${T}-300)`));
  en(n.title,'Mon, Dec 21, 2026, 7:58:22 PM UTC');
  const both=p.run(`timeTag(${T}-300,{mode:'both',prefix:'saved '})`);en(both.textContent,'saved 5 min ago · Dec 21, 2026, 7:58 PM');
  const old=p.run(`timeTag(${T}-30*86400,{mode:'both'})`);eq(old.textContent,p.run(`fmtDateTime(${T}-30*86400)`),'an old time is not written twice');
  eq(p.run("timeTag(0,{prefix:'saved '})").textContent,'saved —');eq(p.run("timeTag(null,{never:'never'})").textContent,'never');ok(!p.run('timeTag(0)').attrs.datetime);
  const fixed={ago:p.run(`timeTag(${T}-300,{style:'ago'})`),exact:p.run(`timeTag(${T}-300,{style:'exact'})`),date:p.run(`timeTag(${T}-300,{style:'date'})`),time:p.run(`timeTag(${T}-300,{style:'time'})`)};
  en(fixed.exact.textContent,'Dec 21, 2026, 7:58 PM');en(fixed.date.textContent,'Dec 21, 2026');en(fixed.time.textContent,'7:58 PM');
  // Choosing exact times redraws every <time> on the page at once; the hover text stays; a style fixed by the caller stays as it is.
  p.set({lists:'exact',clock:'24'});
  en(n.textContent,'Dec 21, 2026, 19:58');en(both.textContent,'saved Dec 21, 2026, 19:58');eq(fixed.ago.textContent,'5 min ago');en(n.title,'Mon, Dec 21, 2026, 19:58:22 UTC');
  eq(p.run(`fmtWhen(${T}-300)`),p.run(`fmtDateTime(${T}-300)`));
  // Back to "ago"; time passes; the repaint keeps the text fresh without a new element.
  p.set({lists:'ago'});eq(n.textContent,'5 min ago');
  p.run(`Date.now=()=>${(T+3600)*1000}`);p.run('displayRepaint()');eq(n.textContent,'1 h ago');eq(fixed.ago.textContent,'1 h ago');
  // One list never mixes styles: every row of the same list goes through the same function with the same choice.
  const rows=[60,600,7200].map(s=>p.run(`fmtWhen(${T}-${s})`));ok(rows.every(r=>/ago$/.test(r)));
  p.set({lists:'exact'});ok([60,600,7200].map(s=>p.run(`fmtWhen(${T}-${s})`)).every(r=>/\d\d:\d\d$/.test(r)));
}

/* ---- 6. The first day of the week ---- */
{
  const p=page();
  p.set({week:'mon'});eq(p.run('weekStart()'),1);same([...p.run('weekOrder()')],[0,1,2,3,4,5,6]);
  p.set({week:'sun'});eq(p.run('weekStart()'),0);same([...p.run('weekOrder()')],[6,0,1,2,3,4,5]);
  p.set({week:'sat'});eq(p.run('weekStart()'),6);same([...p.run('weekOrder()')],[5,6,0,1,2,3,4]);
  // From the browser's language where it says, Monday where it does not (the hub's lists started on Monday before).
  const knows=(()=>{try{const l=new Intl.Locale('en-US');return !!(typeof l.getWeekInfo==='function'?l.getWeekInfo():l.weekInfo)}catch(e){return false}})();
  for(const [lang,day] of [['en-US',0],['de-DE',1],['en-GB',1],['ar-EG',6]])eq(page({language:lang}).run('weekStart()'),knows?day:1,lang);
  eq(page({before:'Intl.Locale=undefined'}).run('weekStart()'),1,'no week information: Monday');
  eq(page({language:'not a language'}).run('weekStart()'),1);
  // The day lists the portal shows follow it, and still send the hub's own numbers (0 for Monday).
  for(const f of ['static/js/weekly-digest.js','static/js/memory-tidy.js','static/js/routines.js'])ok(read(f).includes('weekOrder()'),f+' orders its days by the choice');
  ok(read('static/js/usage-alerts.js').includes("A week (from Monday)"),'the usage week is the hub\'s own rule and still says so');
}

/* ---- 7. Money: stored and billed in US dollars; only how it is written is a choice ---- */
{
  const p=page(),m=(x,o)=>p.run(`fmtMoney(${x}${o?','+JSON.stringify(o):''})`);
  en(m(1.5),'$1.50');en(m(0),'$0.00');en(m(1234.5),'$1,234.50');en(m(1234567.891),'$1,234,567.89');en(m("'3.5'"),'$3.50');
  // Rounding to cents, and small amounts.
  en(m(0.005),'$0.01');en(m(0.004),'$0.00');en(m(2.675),'$2.68');en(m(0.999),'$1.00');en(m(-2.5),'-$2.50');en(m(-0.001),'$0.00');
  en(m(0.004,{under:true}),'under $0.01');en(m(0.02,{under:true}),'$0.02');en(m(0,{under:true}),'$0.00');
  // Prices of one step or one million tokens keep more places; whole numbers may drop the cents.
  en(m(0.01234,{min:4,max:4}),'$0.0123');en(m(3,{min:0,max:4}),'$3');en(m(0.25,{min:0,max:4}),'$0.25');en(m(20,{min:0}),'$20');en(m(1.5,{min:3}),'$1.500');
  // No amount is not zero dollars.
  for(const none of ['null','undefined',"''",'NaN',"'abc'",'true','Infinity'])eq(m(none),'—',none);eq(m('null',{none:'unknown'}),'unknown');
  // The three ways to write US dollars.
  p.set({usd:'us'});en(m(1.5),'US$1.50');en(m(-2.5),'-US$2.50');en(m(0.004,{under:true}),'under US$0.01');
  p.set({usd:'code'});en(m(1.5),'1.50 USD');en(m(-2.5),'-2.50 USD');en(m(1234.5),'1,234.50 USD');en(m(0.004,{under:true}),'under 0.01 USD');
  for(const style of ['symbol','us','code']){p.set({usd:style});ok(/\$|USD/.test(m(7)),'every style says it is dollars')}
  // Also in my currency: second, in brackets, marked approximate; never alone; never without a rate.
  p.set({usd:'symbol',cur:'EUR'});en(m(1.5),'$1.50','a currency with no rate shows nothing more');
  p.set({rate:0.92,rateDay:'2026-12-21'});en(m(1.5),'$1.50 (≈ €1.38)');en(m(1234.5),'$1,234.50 (≈ €1,135.74)');en(m(-2),'-$2.00 (≈ -€1.84)');
  en(m(1.5,{convert:false}),'$1.50');en(m(0.004,{under:true}),'under $0.01');en(m(0.01234,{min:4,max:4}),'$0.0123 (≈ €0.0114)');eq(m('null'),'—');
  for(const x of [0,0.5,19.99,1e6]){const s=m(x);ok(/^\$[\d,.]+ \(≈ .+\)$/.test(s)||!EN,'the dollar amount comes first: '+s);ok(s.includes('≈'))}
  p.set({usd:'us'});en(m(1.5),'US$1.50 (≈ €1.38)');p.set({usd:'code'});en(m(1.5),'1.50 USD (≈ €1.38)');
  p.set({usd:'symbol',cur:'JPY',rate:155.5});en(m(1.5),'$1.50 (≈ ¥233)','a currency without cents shows none');
  p.set({cur:'EUR',rate:0});en(m(1.5),'$1.50');
  // Without the browser's number formatter the amount is still written.
  const bare=page({before:'Intl.NumberFormat=undefined'});eq(bare.run('fmtMoney(1.5)'),'$1.50');eq(bare.run('fmtMoney(1234.5)'),'$1234.50');
  bare.set({cur:'EUR',rate:0.92});eq(bare.run('fmtMoney(1.5)'),'$1.50','and no second figure is made up');
  // The places that wrote "$" by hand now ask fmtMoney.
  const strip=s=>s.replace(/\/\*[\s\S]*?\*\//g,'').replace(/\/\/[^\n]*/g,'');
  for(const f of ['usage-cost.js','me-usage.js','setup-discovery.js']){const s=strip(read('static/js/'+f));ok(s.includes('fmtMoney('),f);ok(!/'\$'\s*\+|\$\$\{/.test(s),f+' writes no dollar sign by hand')}
  // Scripts that their own tests run alone keep the old text only as the fallback for a page without display.js.
  ok(strip(read('static/js/board.js')).split('fmtMoney(').length>5);
  for(const f of ['catch-up.js','approvals.js'])ok(read('static/js/'+f).includes("typeof fmtMoney==='function'?fmtMoney("),f);
  ok(read('static/js/usage-cost.js').includes('in US dollars per million tokens')&&read('static/js/me-usage.js').includes("'US dollars'"),'fields that take money say US dollars');
}

/* ---- 8. The chosen clock and zone as defaults for the browser's own date functions ---- */
{
  const p=page(),d=`new Date(${T*1000})`,r=c=>p.run(c);
  const before=['toLocaleString()','toLocaleDateString()','toLocaleTimeString()',"toLocaleString([],{weekday:'short',hour:'numeric',minute:'2-digit'})"].map(c=>r(`${d}.${c}`));
  p.set({clock:'24',zone:'America/Chicago'});
  ok(r('displayWrapOn')&&!p.native('toLocaleString')&&!p.native('toLocaleDateString')&&!p.native('toLocaleTimeString')&&r('Intl.DateTimeFormat!==DISPLAY_RAW.DateTimeFormat'));
  // Calls that say nothing about the clock or the zone get the chosen ones.
  en(r(`${d}.toLocaleString()`),'12/21/2026, 14:03:22');en(r(`${d}.toLocaleTimeString()`),'14:03:22');en(r(`${d}.toLocaleDateString()`),'12/21/2026');
  en(r(`${d}.toLocaleTimeString([],{hour:'numeric',minute:'2-digit'})`),'14:03');en(r(`${d}.toLocaleTimeString([],{hour:'2-digit',minute:'2-digit'})`),'14:03');
  en(r(`${d}.toLocaleString([],{weekday:'short',hour:'numeric',minute:'2-digit'})`),'Mon 14:03');
  en(r(`${d}.toLocaleString(undefined,{dateStyle:'medium',timeStyle:'short'})`),'Dec 21, 2026, 14:03');
  en(r(`${d}.toLocaleString(undefined,{month:'short',day:'numeric',hour:'numeric',minute:'2-digit'})`),'Dec 21, 14:03');
  en(r(`new Date(${Date.UTC(2026,11,22,3,0)}).toLocaleDateString()`),'12/21/2026','a date alone is the date in the chosen zone');
  en(r(`new Date(${Date.UTC(2026,11,22,3,0)}).toLocaleDateString(undefined,{year:'numeric',month:'short',day:'numeric'})`),'Dec 21, 2026');
  // What the caller passed always wins: its own clock, its own zone, its own zone name.
  en(r(`${d}.toLocaleTimeString([],{hour:'numeric',minute:'2-digit',hour12:true})`),'2:03 PM');en(r(`${d}.toLocaleTimeString([],{hour:'numeric',minute:'2-digit',hourCycle:'h12'})`),'2:03 PM');
  en(r(`${d}.toLocaleString([],{hour:'numeric',minute:'2-digit',timeZone:'UTC'})`),'20:03');en(r(`${d}.toLocaleDateString(undefined,{timeZone:'Pacific/Auckland'})`),'12/22/2026');
  en(r(`${d}.toLocaleString([],{hour:'numeric',minute:'2-digit',timeZone:'Europe/Berlin',hour12:true,timeZoneName:'short'})`),'9:03 PM GMT+1');
  for(const args of ["undefined,{timeZone:'UTC',hour12:true}","undefined,{timeZone:'Asia/Tokyo',hourCycle:'h11',timeZoneName:'long',hour:'numeric',minute:'numeric'}","'fr-FR'","'ja-JP',{dateStyle:'full'}"])
    eq(r(`${d}.toLocaleString(${args})`),r(`DISPLAY_RAW.toLocaleString.call(${d},${args})`),'a call that sets everything itself is exactly the browser\'s own: '+args);
  // A caller that names a language itself is left alone entirely: that is how machine-readable dates are made.
  eq(r(`${d}.toLocaleDateString('en-CA')`),'2026-12-21');eq(r(`${d}.toLocaleTimeString('en-GB')`),'20:03:22');eq(r(`${d}.toLocaleString('sv-SE')`),'2026-12-21 20:03:22');
  eq(r(`${d}.toLocaleDateString(['en-CA'])`),'2026-12-21');
  // Machine strings and the parts of a date are never touched.
  eq(r(`${d}.toISOString()`),'2026-12-21T20:03:22.000Z');eq(r(`${d}.getHours()`),20);eq(r(`${d}.toJSON()`),'2026-12-21T20:03:22.000Z');eq(r(`${d}.getTimezoneOffset()`),0);
  eq(r(`${d}.toISOString().slice(0,10)`),'2026-12-21','what a date input is given');
  // Numbers are not dates.
  en(r('(1234.5).toLocaleString()'),'1,234.5');en(r("(1234.5).toLocaleString(undefined,{minimumFractionDigits:2})"),'1,234.50');
  // Intl.DateTimeFormat: alone it still reports the browser's own zone (the portal sends that to the hub beside its UTC offset) ...
  eq(r('Intl.DateTimeFormat().resolvedOptions().timeZone'),'UTC');eq(r('new Intl.DateTimeFormat().resolvedOptions().timeZone'),'UTC');
  eq(r('new Intl.DateTimeFormat(undefined,{}).resolvedOptions().timeZone'),'UTC');eq(r("new Intl.DateTimeFormat('en-US').resolvedOptions().timeZone"),'UTC');
  // ... and a formatter that names its fields gets the choices, unless it sets its own.
  en(r(`new Intl.DateTimeFormat(undefined,{hour:'numeric',minute:'2-digit'}).format(${d})`),'14:03');en(r(`Intl.DateTimeFormat([],{hour:'numeric',minute:'2-digit'}).format(${d})`),'14:03');
  en(r(`new Intl.DateTimeFormat(undefined,{hour:'numeric',minute:'2-digit',timeZone:'UTC',hour12:true}).format(${d})`),'8:03 PM');
  en(r(`new Intl.DateTimeFormat('en-GB',{hour:'numeric',minute:'2-digit'}).format(${d})`),'20:03');
  en(r(`new Intl.DateTimeFormat(undefined,{dateStyle:'short',timeStyle:'short'}).format(${d})`),'12/21/26, 14:03');
  eq(r("new Intl.DateTimeFormat(undefined,{month:'long'}).resolvedOptions().timeZone"),'America/Chicago');
  ok(r('new Intl.DateTimeFormat() instanceof Intl.DateTimeFormat')&&r("new Intl.DateTimeFormat(undefined,{hour:'numeric'}) instanceof DISPLAY_RAW.DateTimeFormat"));
  same([...r("Intl.DateTimeFormat.supportedLocalesOf(['en-US'])")],['en-US']);
  ok(r(`typeof new Intl.DateTimeFormat(undefined,{hour:'numeric'}).formatToParts(${d})`)==='object');
  ok(r("class Mine extends Intl.DateTimeFormat{};new Mine(undefined,{hour:'numeric'}) instanceof Mine"),'a class built on it still works');
  // A caller's own mistake still throws, as it always did; a non-date still refuses.
  assert.throws(()=>r(`${d}.toLocaleString(undefined,{timeZone:'Nope/Nowhere'})`),/RangeError|Invalid time zone/);checks++;
  assert.throws(()=>r("new Intl.DateTimeFormat(undefined,{hour:'numeric',timeZone:'Nope/Nowhere'})"),/RangeError|Invalid time zone/);checks++;
  assert.throws(()=>r('Date.prototype.toLocaleString.call({})'),/TypeError|not a Date/);checks++;
  eq(r("new Date(NaN).toLocaleString()"),'Invalid Date');
  // The zone's short name: only where chosen, only beside exact times (hours with minutes), never where the caller's style refuses it.
  ok(!/C[SD]T/.test(r(`${d}.toLocaleString()`)));
  p.set({zoneName:true});
  en(r(`${d}.toLocaleString()`),'12/21/2026, 14:03:22 CST');en(r(`${d}.toLocaleTimeString()`),'14:03:22 CST');en(r(`${d}.toLocaleTimeString([],{hour:'numeric',minute:'2-digit'})`),'14:03 CST');
  ok(/^Mon,? 14:03 CST$/.test(r(`${d}.toLocaleString([],{weekday:'short',hour:'numeric',minute:'2-digit'})`))||!EN);
  en(r(`${d}.toLocaleTimeString([],{hour:'numeric'})`),'14','an hour on a chart axis carries no zone');en(r(`${d}.toLocaleDateString()`),'12/21/2026');
  en(r(`${d}.toLocaleDateString([],{weekday:'short',month:'short',day:'numeric'})`),'Mon, Dec 21');
  en(r(`${d}.toLocaleString(undefined,{dateStyle:'medium',timeStyle:'short'})`),'Dec 21, 2026, 14:03','dateStyle and timeStyle refuse a zone name, so none is added');
  en(r(`${d}.toLocaleString([],{hour:'numeric',minute:'2-digit',timeZoneName:'long'})`),'14:03 Central Standard Time');
  en(r(`new Intl.DateTimeFormat(undefined,{hour:'numeric',minute:'2-digit'}).format(${d})`),'14:03 CST');
  // The zone name alone is a choice too: the browser's own clock and zone, with the name.
  p.set({clock:'auto',zone:''});ok(r('displayWrapOn'));en(r(`${d}.toLocaleString()`),'12/21/2026, 8:03:22 PM UTC');en(r(`${d}.toLocaleDateString()`),'12/21/2026');
  // Display's own formatting never passes through the wrappers (it would add the choices twice or loop).
  p.set({clock:'24',zone:'America/Chicago',zoneName:true});en(r(`fmtDateTime(${T})`),'Dec 21, 2026, 14:03 CST');en(r(`fmtExact(${T})`),'Mon, Dec 21, 2026, 14:03:22 CST');
  // Nothing chosen again: everything is put back exactly, and reads exactly as before.
  p.set({clock:'auto',zone:'',zoneName:false});
  for(const n of ['toLocaleString','toLocaleDateString','toLocaleTimeString'])ok(p.native(n),n+' is the browser\'s own again');
  ok(r('Intl.DateTimeFormat===DISPLAY_RAW.DateTimeFormat')&&!r('displayWrapOn'));
  same(['toLocaleString()','toLocaleDateString()','toLocaleTimeString()',"toLocaleString([],{weekday:'short',hour:'numeric',minute:'2-digit'})"].map(c=>r(`${d}.${c}`)),before);
  // On and off any number of times.
  for(let i=0;i<3;i++){p.set({clock:'24'});ok(!p.native('toLocaleString'));p.set({clock:'auto'});ok(p.native('toLocaleString'))}
  eq(r('displayWrap()'),false);eq(r('displayWrap()'),false);
}
{
  // Something else wrapped the function after ours (an extension, a later script): ours is not torn out from under it, and passes straight through.
  const p=page(),d=`new Date(${T*1000})`;
  const plain=p.run(`${d}.toLocaleString()`);
  p.set({clock:'24'});
  p.run("const oursWas=Date.prototype.toLocaleString;Date.prototype.toLocaleString=function(){return 'x'+oursWas.apply(this,arguments)}");
  en(p.run(`${d}.toLocaleString()`),'x12/21/2026, 20:03:22');
  p.set({clock:'auto'});eq(p.run(`${d}.toLocaleString()`),'x'+plain);ok(p.native('toLocaleTimeString'));
  p.set({clock:'24'});en(p.run(`${d}.toLocaleString()`),'12/21/2026, 20:03:22','choosing again puts ours back on top');
}
{
  // No loop: a browser function that itself calls another wrapped one (a polyfill does) is passed through while ours is at work.
  const p=page({before:"const nativeLS=Date.prototype.toLocaleString,nativeLTS=Date.prototype.toLocaleTimeString;var calls=0;"
    +"Date.prototype.toLocaleString=function(l,o){calls++;if(calls>50)throw Error('loop');return this.toLocaleDateString(l,o&&o.timeZone?{timeZone:o.timeZone}:undefined)+' @ '+this.toLocaleTimeString(l,o)}"}),d=`new Date(${T*1000})`;
  p.set({clock:'24',zone:'America/Chicago'});
  en(p.run(`${d}.toLocaleString()`),'12/21/2026 @ 14:03:22');ok(p.run('calls')<5);eq(p.run('displayInside'),false);
  // An error inside leaves the guard clear for the next call.
  assert.throws(()=>p.run(`${d}.toLocaleTimeString(undefined,{timeZone:'Nope/Nowhere'})`));checks++;eq(p.run('displayInside'),false);
  en(p.run(`${d}.toLocaleTimeString()`),'14:03:22');
}
{
  // A browser that refuses the mix of a caller's options with ours gets the caller's call exactly as written.
  const p=page({before:"const realLS=Date.prototype.toLocaleString;Date.prototype.toLocaleString=function(l,o){if(o&&o.hourCycle&&o.dateStyle)throw new TypeError('no mix');return realLS.call(this,l,o)}"}),d=`new Date(${T*1000})`;
  p.set({clock:'24'});
  en(p.run(`${d}.toLocaleString(undefined,{dateStyle:'medium',timeStyle:'short'})`),'Dec 21, 2026, 8:03 PM');en(p.run(`${d}.toLocaleString()`),'12/21/2026, 20:03:22');
}

/* ---- 9. Choices arriving from another device (prefs-sync.js) or another tab ---- */
{
  const p=page(),n=p.run(`timeTag(${T}-300)`);
  p.kept.set('aihub-display','{"clock":"24","lists":"exact"}');
  p.fire('aihub-prefs',{changed:['aihub-theme']});eq(p.run('displayChoices().clock'),'auto','another choice changing is not ours');
  p.fire('aihub-prefs',{changed:['aihub-theme','aihub-display']});eq(p.run('displayChoices().clock'),'24');en(n.textContent,'Dec 21, 2026, 19:58');ok(p.run('displayWrapOn'));
  p.kept.delete('aihub-display');p.fire('storage',{key:'aihub-display'});eq(p.run('displayChoices().clock'),'auto');eq(n.textContent,'5 min ago');ok(!p.run('displayWrapOn'));
  p.kept.set('aihub-display','{"clock":"12"}');p.fire('storage',{key:'aihub-theme'});eq(p.run('displayChoices().clock'),'auto');
  eq(p.run('displayReload()'),true);eq(p.run('displayReload()'),false);
  const sync=read('static/js/prefs-sync.js');ok(/SYNCED=new Set\(\[[^\]]*'aihub-display'/.test(sync),'the choices follow the account');
  ok(/^[a-z][a-z0-9._-]{0,99}$/.test('aihub-display'),'a name the account store accepts (hubstore/accounts.py ACC_NAME_RE)');
}

/* ---- 10. A browser with very little: nothing throws when the script loads or formats ---- */
{
  const none=page({before:'Intl=undefined'});
  ok(typeof none.run(`fmtDateTime(${T})`)==='string'&&none.run(`fmtDateTime(${T})`).length>5);eq(none.run('fmtMoney(1.5)'),'$1.50');eq(none.run('weekStart()'),1);
  eq(none.set({clock:'24',zone:'Europe/Berlin'}),true);ok(typeof none.run(`fmtAgo(${T}-60)`)==='string');eq(none.run('displayZone()'),'');
  ok(typeof none.run(`timeTag(${T}).textContent`)==='string');
  const env={};vm.createContext(env);vm.runInContext(SRC,env);   // no page at all (no document, no storage, no events)
  ok(typeof vm.runInContext(`fmtDateTime(${T})`,env)==='string');eq(vm.runInContext('displaySet({clock:"24"})',env),false);
}

/* ---- 11. The panel (static/js/display-settings.js) ---- */
{
  const p=page({panel:true}),box=p.document.createElement('div');
  p.env.box=box;p.run('const panel=displaySettingsFill(box)');
  const by=id=>box.all().find(n=>n.id===id),change=(id,v)=>{const n=by(id);if(n.attrs.type==='checkbox'||n.type==='checkbox')n.checked=v;else n.value=v;n.onchange()};
  for(const id of ['display-clock','display-zone-mode','display-zone-filter','display-zone','display-zone-name','display-lists','display-week','display-usd','display-cur','display-rate','display-reset'])ok(by(id),id);
  // Every control has a label and an example line.
  const labels=box.all().filter(n=>n.tagName==='LABEL');
  for(const id of ['display-clock','display-zone-mode','display-zone-filter','display-zone','display-zone-name','display-lists','display-week','display-usd','display-cur','display-rate'])ok(labels.some(l=>l.htmlFor===id),'a label for '+id);
  for(const id of ['display-clock','display-zone-mode','display-zone-name','display-lists','display-week','display-usd','display-cur'])ok(by(id+'-example').textContent.length>5&&by(id).attrs['aria-describedby']===id+'-example','an example for '+id);
  // Hub 1.227.0, an even form: three rows of two cells, related choices side by side, the tick box under the time zone in the same cell,
  // nothing alone in a row and no control with a width of its own; Use the defaults is an ordinary outlined button, not borderless text.
  {
    const kids=n=>n.children.filter(c=>typeof c==='object'),has=(n,cls)=>n.className.split(' ').includes(cls),within=(cell,id)=>cell.all().some(n=>n.id===id);
    const [grid,acts,note]=kids(box);
    ok(has(grid,'display-grid')&&has(acts,'actions')&&has(acts,'start')&&note.tagName==='P','the form, its button row, then the note');
    const rows=kids(grid);
    eq(rows.length,3);for(const r of rows){ok(has(r,'display-row'),'a row');eq(kids(r).length,2,'two cells in every row');eq(r.attrs.role,'group');ok(r.attrs['aria-label'].length>3)}
    same(rows.map(r=>r.attrs['aria-label']),['Clock and lists','Time zone and week','Money']);
    const cells=rows.map(kids),where=[['display-clock',0,0],['display-lists',0,1],['display-zone-mode',1,0],['display-zone-pick',1,0],['display-zone-name',1,0],['display-week',1,1],['display-usd',2,0],['display-cur',2,1],['display-rate',2,1]];
    for(const [id,r,c] of where){ok(within(cells[r][c],id),id+' is in row '+(r+1)+', cell '+(c+1));ok(!within(cells[r][1-c],id),id+' is in one cell only')}
    // In the time zone's cell: the zone's own choice with its example first, the tick box and its example under it.
    const stack=cells[1][0],parts=kids(stack);
    ok(has(stack,'display-stack'));eq(parts.length,2);ok(within(parts[0],'display-zone-mode')&&within(parts[0],'display-zone-mode-example')&&within(parts[1],'display-zone-name')&&within(parts[1],'display-zone-name-example'));
    ok(has(parts[1],'display-tick'));
    // Each cell opens with its label, so the tops of a row line up.
    for(const cell of [cells[0][0],cells[0][1],parts[0],cells[1][1],cells[2][0],cells[2][1]])eq(kids(cell)[0].tagName,'LABEL');
    ok(!box.all().some(n=>has(n,'display-wide')),'no choice takes a whole row or a width of its own any more');
    const reset=by('display-reset');
    eq(reset.className,'sm','Use the defaults: the small outlined button');eq(reset.parentNode,acts);eq(reset.type,'button');
    // The stylesheet: a row is two equal columns that fold to one where they do not fit; no fixed width is left on a control.
    const css=read('static/style.css'),at=css.indexOf('/* ---- Dates, times and money (hub 1.217.0) ---- */'),block=css.slice(at,css.indexOf('/* ---- ',at+10));
    ok(at>0&&block.includes('.display-row{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,17rem),1fr))'),'two equal columns, one on a phone');
    ok(!block.includes('display-wide')&&!block.includes('22rem'),'no narrower drop-down');
    ok(/\.display-grid\{[^}]*max-width:/.test(block),'the form does not stretch across a very wide window');
  }
  en(by('display-clock-example').textContent,'For example: 8:03 PM.');ok(/now 12-hour/.test(by('display-clock').options[0].textContent)||!EN);
  ok(by('display-zone-mode').options[0].textContent.includes('UTC'),'the browser\'s own zone is named');ok(by('display-zone-pick').hidden&&by('display-rate-box').hidden);
  en(by('display-week').options[0].textContent,'From this browser\'s language (Sunday)');
  // Clock: applies at once, here and in the example.
  change('display-clock','24');eq(p.run('displayChoices().clock'),'24');en(by('display-clock-example').textContent,'For example: 20:03.');
  // Zone: pick another, filter by typing, choose from what matches.
  change('display-zone-mode','pick');ok(!by('display-zone-pick').hidden);eq(p.document.activeElement,by('display-zone-filter'));eq(p.run('displayChoices().zone'),'','nothing changes until a zone is chosen');
  ok(by('display-zone').options.length<=61&&/Showing 60 of \d+ time zones/.test(by('display-zone-count').textContent),by('display-zone-count').textContent);
  by('display-zone-filter').value='berlin';by('display-zone-filter').oninput();
  same(by('display-zone').options.map(o=>o.value),['','Europe/Berlin']);eq(by('display-zone-count').textContent,'1 time zone.');
  by('display-zone-filter').value='new york';by('display-zone-filter').oninput();ok(by('display-zone').options.some(o=>o.value==='America/New_York'),'spaces match the underscore in a zone name');
  by('display-zone-filter').value='zzzz';by('display-zone-filter').oninput();ok(/No time zone matches/.test(by('display-zone-count').textContent));
  by('display-zone-filter').value='utc';by('display-zone-filter').oninput();ok(by('display-zone').options.some(o=>o.value==='UTC'),'UTC is offered though the browser\'s list leaves it out');
  by('display-zone-filter').value='berlin';by('display-zone-filter').oninput();change('display-zone','Europe/Berlin');
  eq(p.run('displayChoices().zone'),'Europe/Berlin');eq(by('display-zone').value,'Europe/Berlin');eq(by('display-zone-mode').value,'pick');
  en(by('display-zone-mode-example').textContent,'Times are shown in Europe/Berlin. There it is now Mon, Dec 21, 2026, 21:03 GMT+1.');
  en(by('display-clock-example').textContent,'For example: 21:03.');
  change('display-zone-name',true);eq(p.run('displayChoices().zoneName'),true);en(by('display-zone-name-example').textContent,'For example: Dec 21, 2026, 21:03 GMT+1. Hovering over a time always shows the zone.');
  // Lists: the example is a real <time> that the keyboard reaches, with the exact time on it.
  const sample=()=>by('display-lists-example').all().find(n=>n.tagName==='TIME');
  eq(sample().textContent,'5 min ago');eq(sample().tabIndex,0);ok(/21:58:22|20:58:22/.test(sample().title),sample().title);
  change('display-lists','exact');en(sample().textContent,'Dec 21, 2026, 20:58 GMT+1');
  // Week.
  change('display-week','sat');eq(p.run('weekStart()'),6);eq(by('display-week-example').textContent,'Lists of days start: Saturday, Sunday, Monday …');
  // Money: the style, then a currency (no figure until a rate is typed), then the rate with the day it was typed.
  change('display-usd','code');en(by('display-usd-example').textContent,'For example: 1,234.50 USD.');
  ok(by('display-cur').options.length>100&&!by('display-cur').options.some(o=>o.value==='USD'));ok(by('display-cur').options.some(o=>o.value==='EUR'&&/Euro/.test(o.textContent)));
  change('display-cur','EUR');eq(p.run('displayChoices().cur'),'EUR');ok(!by('display-rate-box').hidden);eq(by('display-cur-example').textContent,'Type a rate to see amounts in EUR too.');
  ok(/1 US dollar is this many EUR/.test(by('display-rate-label').textContent));
  change('display-rate','0.92');eq(p.run('displayChoices().rate'),0.92);eq(p.run('displayChoices().rateDay'),'2026-12-21');
  en(by('display-cur-example').textContent,'For example: 1,234.50 USD (≈ €1,135.74). Your rate: 1 US dollar = 0.92 EUR, typed on Dec 21, 2026. The second figure is approximate; what is billed is the US dollar amount.');
  ok(/approximate/.test(by('display-cur-example').textContent)&&/typed on/.test(by('display-cur-example').textContent));
  // Another currency starts without the old rate; a rate that is not a number is no rate.
  change('display-cur','JPY');eq(p.run('displayChoices().rate'),0);eq(p.run('displayChoices().rateDay'),'');eq(by('display-rate').value,'');
  change('display-rate','-3');eq(p.run('displayChoices().rate'),0);change('display-rate','abc');eq(p.run('displayChoices().rate'),0);
  change('display-rate','155.5');change('display-rate','');eq(p.run('displayChoices().rate'),0);
  // A change made elsewhere (another device) shows in the controls without rebuilding them.
  const clock=by('display-clock');p.kept.set('aihub-display','{"clock":"12","usd":"us"}');p.fire('storage',{key:'aihub-display'});
  eq(by('display-clock'),clock);eq(clock.value,'12');eq(by('display-usd').value,'us');eq(by('display-zone-mode').value,'');ok(by('display-zone-pick').hidden&&by('display-rate-box').hidden);
  // Use the defaults: everything back, the stored value gone, the browser's own functions back.
  change('display-zone-name',true);by('display-reset').onclick();
  same(JSON.parse(JSON.stringify(p.run('displayChoices()'))),{clock:'auto',zone:'',zoneName:false,lists:'ago',week:'auto',usd:'symbol',cur:'',rate:0,rateDay:''});
  ok(!p.kept.has('aihub-display')&&p.native('toLocaleString'));eq(p.env.notices.length,1);eq(clock.value,'auto');eq(by('display-zone-name').checked,false);
  // "This browser's own" for the zone clears a chosen zone.
  change('display-zone-mode','pick');change('display-zone','Asia/Tokyo');change('display-zone-mode','');eq(p.run('displayChoices().zone'),'');ok(by('display-zone-pick').hidden);
  // The text for people: no exclamation marks, and money fields are honest about what is billed.
  const said=box.all().filter(n=>['P','LABEL','OPTION','BUTTON'].includes(n.tagName)).map(n=>n.textContent).join(' ');
  ok(!said.includes('!')&&/billed in US dollars/.test(said));
}
{
  // A browser that cannot list zones or currencies: the names are typed, and checked before they are kept.
  const p=page({panel:true,before:'Intl.supportedValuesOf=undefined'}),box=p.document.createElement('div');
  p.env.box=box;p.run('displaySettingsFill(box)');
  const by=id=>box.all().find(n=>n.id===id);
  ok(by('display-zone-typed')&&!by('display-zone-filter')&&by('display-cur').tagName==='INPUT');
  by('display-zone-mode').value='pick';by('display-zone-mode').onchange();eq(p.document.activeElement,by('display-zone-typed'));
  by('display-zone-typed').value='Europe/Atlantis';by('display-zone-typed').onchange();eq(p.run('displayChoices().zone'),'');ok(/does not know a time zone/.test(by('display-zone-count').textContent));
  by('display-zone-typed').value='Europe/Berlin';by('display-zone-typed').onchange();eq(p.run('displayChoices().zone'),'Europe/Berlin');
  by('display-cur').value='eur';by('display-cur').onchange();eq(p.run('displayChoices().cur'),'EUR');
  by('display-cur').value='usd';by('display-cur').onchange();eq(p.run('displayChoices().cur'),'EUR');ok(/already in US dollars/.test(by('display-cur-example').textContent));
  by('display-cur').value='euro';by('display-cur').onchange();eq(p.run('displayChoices().cur'),'EUR');
  by('display-cur').value='';by('display-cur').onchange();eq(p.run('displayChoices().cur'),'');
  // A browser that keeps nothing is told so once per change, in plain words.
  const q=page({panel:true,fullStorage:true}),qbox=q.document.createElement('div');q.env.box=qbox;q.run('displaySettingsFill(box)');
  const clock=qbox.all().find(n=>n.id==='display-clock');clock.value='24';clock.onchange();ok(/this visit only/.test(q.env.notices[0][0]));
}
{
  // On a person's own page the panel fills its section by itself; on the portal it waits for Settings to ask.
  const me=page({panel:false,bodyClass:'me-page'}),body=me.document.createElement('div'),panel=me.document.createElement('section');
  body.id='me-display';panel.id='me-display-panel';panel.hidden=true;panel.append(body);
  me.run(PANEL);ok(body.childElementCount>0&&!panel.hidden);
  const portal=page({panel:true});eq(portal.run('displaySettingsBuild()'),null,'no Settings page here: nothing is built and nothing throws');
}

/* ---- 12. How the pages load it, and what the scripts may not do ---- */
{
  const index=read('static/index.html'),me=read('static/me.html');
  ok(index.includes('<script src="static/js/base.js" defer></script><script src="static/js/ask.js" defer></script><script src="static/js/display.js" defer></script>'),'display.js loads right after base.js and ask.js');
  ok(index.indexOf('js/display-settings.js')>index.indexOf('js/display.js')&&index.indexOf('js/display-settings.js')<index.indexOf('js/settings-page.js'));
  const tag=f=>me.indexOf('<script src="static/js/'+f+'"');
  ok(tag('display.js')>0&&tag('display.js')<tag('me.js')&&tag('display-settings.js')>tag('me.js')&&me.includes('id="me-display"'),'a person\'s own page loads it before its own scripts');
  ok(read('static/alerts.html').includes('js/display.js'),'the Alerts page follows the clock and the zone too');
  ok(read('static/js/settings-page.js').includes('displaySettingsBuild()'));
  for(const [f,s] of [['display.js',SRC],['display-settings.js',PANEL]]){
    ok(!/innerHTML|outerHTML|insertAdjacentHTML|\beval\(|document\.write/.test(s),f+' builds the page from text only');
    ok(!/^\s*\(\s*(?:async\s+)?(?:function\s*\(|\(\s*\)\s*=>)/.test(s.replace(/\/\*[\s\S]*?\*\//g,'')),f+' is not wrapped: its names are shared');
    ok(!/style\s*=\s*["']/.test(s),f+' writes no style attribute');
  }
  // Nothing it defines at the top is a name another portal script already uses (they share one set of names, served as one bundle).
  const tops=code=>[...code.replace(/\/\*[\s\S]*?\*\//g,'').matchAll(/^(?:async\s+)?function\s+([A-Za-z_$][\w$]*)|^(?:const|let|var)\s+([A-Za-z_$][\w$]*)/gm)].flatMap(m=>[m[1]||m[2]]);
  const mine=new Set([...tops(SRC),...tops(PANEL)]);
  for(const n of mine)ok(/^(display|DISPLAY|fmt)/.test(n)||['timeTag','weekStart','weekOrder'].includes(n),'an unexpected shared name: '+n);
  const srcs=[...index.matchAll(/<script src="([^"]+)"/g)].map(m=>m[1]).filter(f=>!/display(-settings)?\.js$/.test(f));
  const taken=new Set(srcs.flatMap(f=>tops(read(f))));
  for(const n of mine)ok(!taken.has(n),n+' is already a name in another script');
  // The shared time helpers go through it.
  const views=read('static/js/views.js');ok(views.includes('fmtWhen(t)')&&views.includes('timeTag(t,{mode,prefix})')&&!views.includes('toLocaleString'));
}
console.log(`Display choices: ${checks} checks passed`+(EN?'':' (exact wording was skipped: this computer\'s language is not US English)'));
