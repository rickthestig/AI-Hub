/* Display choices for dates, times and money (hub 1.217.0; docs/releases/1.217.0.md, docs/pending/display-choices-1.217.0-2026-12-21.md).
   ONE place that formats a date, a time, "5 min ago" and an amount of money, the way the signed-in person chose in Settings, General,
   "Dates, times and money" (static/js/display-settings.js; on a person's own page too): a 12-hour or 24-hour clock, a time zone, the zone's
   short name beside exact times, "ago" or exact times in lists, the first day of the week, how US dollars are written, and an approximate
   figure in their own currency at a rate they typed. The choices are one small JSON value in localStorage (aihub-display), which
   static/js/prefs-sync.js copies to the account, so they follow the person from one browser to the next and each person on a hub for
   more than one person keeps their own. Nothing here changes what is stored or sent to the hub: timestamps stay seconds since 1970 and
   amounts stay US dollars.

   Other scripts call: fmtDateTime(t), fmtDate(t), fmtTime(t), fmtExact(t), fmtAgo(t), fmtWhen(t) (what a list shows), timeTag(t) (a <time>
   with the exact time in title and datetime), fmtMoney(x), weekStart(), weekOrder(). t is seconds since 1970, as the hub sends it, or a Date.
   Many older call sites still write new Date(t*1000).toLocaleString(): so that the clock and the zone reach those too, displayWrap() gives
   Date.prototype.toLocaleString, toLocaleDateString, toLocaleTimeString and Intl.DateTimeFormat the chosen clock and zone as DEFAULTS.
   It is careful: installed only while a choice is made and taken off again when none is; an option the caller passed (hour12, hourCycle,
   timeZone, timeZoneName) always wins; a caller that names a language itself (the way machine-readable dates are made) is left alone;
   Intl.DateTimeFormat() with no fields keeps reporting the browser's own zone (the portal sends that to the hub with its UTC offset);
   toISOString, getHours and date inputs are never touched.

   Loaded right after base.js on the portal and before me.js on a person's own page; it uses nothing that loads later. NOT wrapped in a
   function on purpose (portal_tests/private_names_test.js): the names above are shared. Every other top-level name starts with display or
   DISPLAY. Everything shown is set as text, and nothing at the top level can throw (the portal's scripts are served as one bundle). */
const DISPLAY_KEY='aihub-display';
const DISPLAY_DEFAULT={clock:'auto',zone:'',zoneName:false,lists:'ago',week:'auto',usd:'symbol',cur:'',rate:0,rateDay:''};
const DISPLAY_CLOCKS=['auto','12','24'],DISPLAY_LISTS=['ago','exact'],DISPLAY_WEEKS=['auto','mon','sun','sat'],DISPLAY_USD=['symbol','us','code'];
const DISPLAY_FIELDS=['weekday','year','month','day','dayPeriod','hour','minute','second','fractionalSecondDigits'];   // what makes a format "have fields" (the browser adds its defaults when none is named)
const DISPLAY_INTL=typeof Intl==='object'&&Intl?Intl:null;
// The browser's own functions, kept before anything here wraps them: the formatters below always use these.
const DISPLAY_RAW={toLocaleString:Date.prototype.toLocaleString,toLocaleDateString:Date.prototype.toLocaleDateString,toLocaleTimeString:Date.prototype.toLocaleTimeString,
  DateTimeFormat:DISPLAY_INTL&&typeof DISPLAY_INTL.DateTimeFormat==='function'?DISPLAY_INTL.DateTimeFormat:null};
const displayCache=new Map(),displayKnown=new Map();
let displayChoice=Object.assign({},DISPLAY_DEFAULT),displayWrapOn=false,displayInside=false,displayTimer=0;

/* ---- The choices ---- */
// A value from storage or from another device, made safe: unknown words fall back to the default, a zone or currency only has to look like one
// (whether THIS browser knows it is asked when formatting, so a zone another browser chose is kept, not wiped, where it is unknown).
function displayClean(v){
  const o=v&&typeof v==='object'?v:{},out=Object.assign({},DISPLAY_DEFAULT);
  if(DISPLAY_CLOCKS.includes(o.clock))out.clock=o.clock;
  if(typeof o.zone==='string'&&o.zone.length<=64&&/^[A-Za-z][A-Za-z0-9_+\-]*(\/[A-Za-z0-9_+\-]+)*$/.test(o.zone))out.zone=o.zone;
  out.zoneName=o.zoneName===true||o.zoneName===1;
  if(DISPLAY_LISTS.includes(o.lists))out.lists=o.lists;
  if(DISPLAY_WEEKS.includes(o.week))out.week=o.week;
  if(DISPLAY_USD.includes(o.usd))out.usd=o.usd;
  if(typeof o.cur==='string'&&/^[A-Z]{3}$/.test(o.cur)&&o.cur!=='USD')out.cur=o.cur;
  if(typeof o.rate==='number'&&isFinite(o.rate)&&o.rate>0&&o.rate<=1e9)out.rate=o.rate;
  if(typeof o.rateDay==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(o.rateDay))out.rateDay=o.rateDay;
  return out;
}
function displayRead(){
  try{const s=localStorage.getItem(DISPLAY_KEY);return displayClean(s?JSON.parse(s):null)}catch(e){return displayClean(null)}
}
function displayChoices(){return Object.assign({},displayChoice)}
// Change some choices: kept in this browser (prefs-sync.js sends the value on to the account) and applied at once. True when the browser kept it.
function displaySet(changes){
  displayChoice=displayClean(Object.assign({},displayChoice,changes));
  const out={};
  for(const k of Object.keys(DISPLAY_DEFAULT))if(displayChoice[k]!==DISPLAY_DEFAULT[k])out[k]=displayChoice[k];
  let kept=true;
  try{if(Object.keys(out).length)localStorage.setItem(DISPLAY_KEY,JSON.stringify(out));else localStorage.removeItem(DISPLAY_KEY)}catch(e){kept=false}
  displayApply();
  return kept;
}
// After the choices changed (here, in another tab, or on another device): the wrappers follow, every <time> on the page is redrawn, and
// whoever listens for aihub-display (the settings panel) hears it.
function displayApply(){
  displayCache.clear();
  try{displayWrap()}catch(e){}
  try{displayRepaint()}catch(e){}
  try{if(typeof dispatchEvent==='function'&&typeof CustomEvent==='function')dispatchEvent(new CustomEvent('aihub-display',{detail:displayChoices()}))}catch(e){}
}
function displayReload(){
  const next=displayRead();
  if(JSON.stringify(next)===JSON.stringify(displayChoice))return false;
  displayChoice=next;displayApply();
  return true;
}
// Whether this browser knows a zone or a currency (asked once each).
function displayKnows(kind,name){
  const k=kind+':'+name;
  if(displayKnown.has(k))return displayKnown.get(k);
  let ok=false;
  try{
    if(kind==='zone'){new DISPLAY_RAW.DateTimeFormat(undefined,{timeZone:name});ok=true}
    else{new DISPLAY_INTL.NumberFormat(undefined,{style:'currency',currency:name});ok=true}
  }catch(e){ok=false}
  displayKnown.set(k,ok);
  return ok;
}
function displayZone(){const z=displayChoice.zone;return z&&displayKnows('zone',z)?z:''}   // the chosen zone, or '' for the browser's own
function displayBrowserZone(){try{return new DISPLAY_RAW.DateTimeFormat().resolvedOptions().timeZone||''}catch(e){return ''}}
function displayHourCycle(){return displayChoice.clock==='24'?'h23':displayChoice.clock==='12'?'h12':''}
// Whether the browser's own language uses a 12-hour clock (for the panel's "now 12-hour").
function displayBrowser12(){
  try{return !!new DISPLAY_RAW.DateTimeFormat(undefined,{hour:'numeric'}).resolvedOptions().hour12}catch(e){return false}
}

/* ---- Formatting ---- */
function displayDate(t){
  if(t===null||t===undefined||t===''||t===0||t===false)return null;
  const d=t instanceof Date?t:new Date(Number(t)*1000);
  return isNaN(d.getTime())?null:d;
}
// Format with explicit fields; the chosen clock and zone are added unless the fields set their own.
function displayFormat(d,fields){
  const o=Object.assign({},fields),cycle=displayHourCycle(),zone=displayZone();
  if(cycle&&o.hour!==undefined&&o.hour12===undefined&&o.hourCycle===undefined)o.hourCycle=cycle;
  if(zone&&o.timeZone===undefined)o.timeZone=zone;
  if(!DISPLAY_RAW.DateTimeFormat){try{return DISPLAY_RAW.toLocaleString.call(d)}catch(e){return String(d)}}
  const key=JSON.stringify(o);
  let f=displayCache.get(key);
  try{
    if(!f){f=new DISPLAY_RAW.DateTimeFormat(undefined,o);if(displayCache.size>60)displayCache.clear();displayCache.set(key,f)}
    return f.format(d);
  }catch(e){try{return DISPLAY_RAW.toLocaleString.call(d)}catch(x){return String(d)}}
}
function displayNever(o,d){return o&&o.never!==undefined?o.never:d}
function displayNamed(o){return o&&o.zone!==undefined?!!o.zone:displayChoice.zoneName}   // whether this text carries the zone's short name
// "Dec 21, 2026, 2:03 PM": a date and a time to the minute. opts: seconds, weekday, year:false, zone (true or false: the zone's short name), never.
function fmtDateTime(t,opts){
  const d=displayDate(t);if(!d)return displayNever(opts,'—');
  const o=opts||{},f={month:'short',day:'numeric',hour:'numeric',minute:'2-digit'};
  if(o.year!==false)f.year='numeric';
  if(o.weekday)f.weekday='short';
  if(o.seconds)f.second='2-digit';
  if(displayNamed(o))f.timeZoneName='short';
  return displayFormat(d,f);
}
// "Dec 21, 2026". opts: weekday, year:false, never.
function fmtDate(t,opts){
  const d=displayDate(t);if(!d)return displayNever(opts,'—');
  const o=opts||{},f={month:'short',day:'numeric'};
  if(o.year!==false)f.year='numeric';
  if(o.weekday)f.weekday='short';
  return displayFormat(d,f);
}
// "2:03 PM" or "14:03". opts: seconds, zone, never.
function fmtTime(t,opts){
  const d=displayDate(t);if(!d)return displayNever(opts,'—');
  const o=opts||{},f={hour:'numeric',minute:'2-digit'};
  if(o.seconds)f.second='2-digit';
  if(displayNamed(o))f.timeZoneName='short';
  return displayFormat(d,f);
}
// The exact time, to the second and always with the zone: what a hover, the keyboard and a screen reader get.
function fmtExact(t,opts){
  const d=displayDate(t);if(!d)return displayNever(opts,'');
  return displayFormat(d,{weekday:'short',year:'numeric',month:'short',day:'numeric',hour:'numeric',minute:'2-digit',second:'2-digit',timeZoneName:'short'});
}
// "just now", "5 min ago", "3 h ago", "2 d ago"; older than a week, or in the future, the date and time. opts: now (seconds, for tests), never.
function fmtAgo(t,opts){
  const d=displayDate(t);if(!d)return displayNever(opts,'—');
  const o=opts||{},now=typeof o.now==='number'?o.now:Date.now()/1000,s=Math.round(now-d.getTime()/1000);
  if(s<-90||s>7*86400)return fmtDateTime(d);
  if(s<60)return 'just now';
  if(s<3600)return Math.floor(s/60)+' min ago';
  if(s<86400)return Math.floor(s/3600)+' h ago';
  return Math.floor(s/86400)+' d ago';
}
// What a list shows for a time: "ago" (the default) or the exact date and time, as chosen.
function fmtWhen(t,opts){return displayChoice.lists==='exact'?fmtDateTime(t,opts):fmtAgo(t,opts)}
// The short name of the zone in use at a moment ("CET", "GMT+1"), and the zone's own name.
function displayZoneShort(t){
  const d=displayDate(t)||new Date(Date.now());
  try{
    const o={timeZoneName:'short',hour:'numeric'},zone=displayZone();if(zone)o.timeZone=zone;
    const part=new DISPLAY_RAW.DateTimeFormat(undefined,o).formatToParts(d).find(p=>p.type==='timeZoneName');
    return part?part.value:'';
  }catch(e){return ''}
}
function displayZoneName(){return displayZone()||displayBrowserZone()||'this browser\'s time zone'}
/* A <time> element: the list text (fmtWhen) with the exact time in title and the machine time in datetime, kept fresh by displayRepaint.
   opts: prefix (text before it), mode 'both' ("5 min ago · Dec 21, 2026, 2:03 PM"), style 'ago' | 'exact' | 'date' | 'time' to fix the text
   whatever the list choice, never (the text when there is no time). */
function timeTag(t,opts){
  const o=opts||{},n=document.createElement('time'),d=displayDate(t);
  if(!d){n.textContent=(o.prefix||'')+displayNever(o,'—');return n}
  n.setAttribute('datetime',d.toISOString());
  n.dataset.t=String(d.getTime()/1000);n.dataset.mode=o.mode||'';n.dataset.prefix=o.prefix||'';
  if(o.style)n.dataset.style=o.style;
  displayPaint(n);
  return n;
}
function displayPaint(n){
  const t=+n.dataset.t;if(!t||!isFinite(t))return;
  const style=n.dataset.style||'',prefix=n.dataset.prefix||'';
  let text;
  if(style==='date')text=fmtDate(t);
  else if(style==='time')text=fmtTime(t);
  else if(style==='exact')text=fmtDateTime(t);
  else{
    const rel=style==='ago'?fmtAgo(t):fmtWhen(t),exact=fmtDateTime(t);
    text=n.dataset.mode==='both'&&rel!==exact?rel+' · '+exact:rel;
  }
  n.textContent=prefix+text;
  n.title=fmtExact(t);
}
function displayRepaint(){
  if(typeof document==='undefined'||!document.querySelectorAll)return;
  for(const n of document.querySelectorAll('time[data-t]'))displayPaint(n);
  if(typeof displaySettingsAgain==='function')displaySettingsAgain();   // 1.307.0: "There it is now ..."
}

/* ---- Weeks ---- */
// The first day of the week as Date.getDay() counts (0 Sunday, 1 Monday, 6 Saturday): the choice, or the browser's language, or Monday.
function weekStart(){
  const w=displayChoice.week;
  return w==='mon'?1:w==='sun'?0:w==='sat'?6:displayBrowserWeek();
}
function displayBrowserWeek(){   // what the browser's language says, or Monday where it does not say
  try{
    const loc=new DISPLAY_INTL.Locale(typeof navigator!=='undefined'&&navigator.language||'en');
    const info=typeof loc.getWeekInfo==='function'?loc.getWeekInfo():loc.weekInfo;
    if(info&&info.firstDay>=1&&info.firstDay<=7)return info.firstDay%7;
  }catch(e){}
  return 1;
}
// Seven day numbers in the order a list shows them, counted the hub's way (0 Monday ... 6 Sunday): Monday first gives [0,1,2,3,4,5,6].
function weekOrder(){
  const first=(weekStart()+6)%7,out=[];
  for(let i=0;i<7;i++)out.push((first+i)%7);
  return out;
}

/* ---- Money: amounts are stored, entered and billed in US dollars; only how they are written is a choice ---- */
function displayNumber(x,min,max){
  try{return new DISPLAY_INTL.NumberFormat(undefined,{minimumFractionDigits:min,maximumFractionDigits:max}).format(x)}catch(e){return x.toFixed(Math.min(max,20))}
}
function displayUsd(x,min,max){
  const text=displayNumber(Math.abs(x),min,max),neg=x<0&&/[1-9]/.test(text)?'-':'',style=displayChoice.usd;   // -0.001 to two places is 0.00, not -0.00
  return style==='code'?neg+text+' USD':neg+(style==='us'?'US$':'$')+text;
}
// The same amount in the person's own currency at the rate they typed, or '' when they chose none (or this browser does not know the currency).
function displayConverted(x,max){
  const c=displayChoice;
  if(!c.cur||!(c.rate>0)||!displayKnows('currency',c.cur))return '';
  try{
    const o={style:'currency',currency:c.cur};
    if(max>2)o.maximumFractionDigits=max;
    return new DISPLAY_INTL.NumberFormat(undefined,o).format(x*c.rate);
  }catch(e){return ''}
}
/* An amount of US dollars as text: "$1.50", "US$1.50" or "1.50 USD", and with a currency chosen "$1.50 (≈ €1.38)": the converted figure is
   always second, in brackets and marked approximate, never alone. opts: min and max decimals (2 and 2; max 4 for prices of a single step),
   under (true: "under $0.01" for a positive amount that rounds to nothing), convert:false (never add the other currency), none (the text
   for no amount). */
function fmtMoney(x,opts){
  const o=opts||{};
  if(x===null||x===undefined||x===''||typeof x==='boolean')return displayNever({never:o.none},'—');
  const n=Number(x);if(!isFinite(n))return displayNever({never:o.none},'—');
  const min=Number.isInteger(o.min)&&o.min>=0?Math.min(o.min,8):2,max=Number.isInteger(o.max)&&o.max>=min?Math.min(o.max,8):Math.max(min,2);
  if(o.under&&n>0&&n<0.01)return 'under '+displayUsd(0.01,2,2);
  const usd=displayUsd(n,min,max);
  if(o.convert===false)return usd;
  const other=displayConverted(n,max);
  return other?usd+' (≈ '+other+')':usd;
}

/* ---- The chosen clock and zone as defaults for the browser's own date functions ---- */
function displayActive(){const c=displayChoice;return c.clock!=='auto'||!!displayZone()||c.zoneName}
function displayOwnLanguage(l){return l===undefined||l===null||(Array.isArray(l)&&!l.length)}   // the caller left the language to the browser
/* The caller's options with the chosen defaults added, for one kind of call: 'any' (toLocaleString), 'date' (toLocaleDateString), 'time'
   (toLocaleTimeString) or 'format' (Intl.DateTimeFormat). Only what the caller left out is added: the clock where the text has an hour,
   the zone, and the zone's short name where the text is an exact time (it has minutes) and the caller used no dateStyle or timeStyle
   (those refuse a zone name). */
function displayMerge(options,kind){
  if(options!==undefined&&(options===null||typeof options!=='object'))return options;
  const o=options||{},out=Object.assign({},o),c=displayChoice;
  const styled=o.dateStyle!==undefined||o.timeStyle!==undefined,named=DISPLAY_FIELDS.some(k=>o[k]!==undefined);
  let hasTime,exact;
  if(styled){hasTime=o.timeStyle!==undefined;exact=false}
  else if(kind==='time'){hasTime=true;exact=o.minute!==undefined||!['hour','minute','second','dayPeriod','fractionalSecondDigits'].some(k=>o[k]!==undefined)}
  else if(kind==='any'){hasTime=named?o.hour!==undefined:true;exact=named?o.hour!==undefined&&o.minute!==undefined:true}
  else{hasTime=o.hour!==undefined;exact=hasTime&&o.minute!==undefined}
  const cycle=displayHourCycle(),zone=displayZone();
  if(cycle&&hasTime&&o.hour12===undefined&&o.hourCycle===undefined)out.hourCycle=cycle;
  if(zone&&o.timeZone===undefined)out.timeZone=zone;
  if(c.zoneName&&exact&&o.timeZoneName===undefined)out.timeZoneName='short';
  return out;
}
function displayWrapped(name,kind){
  const raw=DISPLAY_RAW[name];
  const fn=function(locales,options){
    if(displayInside||!displayActive()||!displayOwnLanguage(locales))return raw.apply(this,arguments);
    let merged;
    try{merged=displayMerge(options,kind)}catch(e){return raw.apply(this,arguments)}
    displayInside=true;
    try{return raw.call(this,locales,merged)}
    catch(e){return raw.apply(this,arguments)}   // a browser that refuses the mix: as if nothing was chosen (the caller's own mistake throws again here)
    finally{displayInside=false}
  };
  return fn;
}
const DISPLAY_WRAPS=new Map();   // a Map on purpose: a plain object already answers to toLocaleString (its own, inherited one)
function displayFormatter(locales,options){
  const Raw=DISPLAY_RAW.DateTimeFormat;
  let o=options;
  // Only a formatter that names its fields gets the defaults: Intl.DateTimeFormat() alone is how the portal asks for the browser's own zone.
  if(!displayInside&&displayActive()&&displayOwnLanguage(locales)&&options&&typeof options==='object'
    &&(DISPLAY_FIELDS.some(k=>options[k]!==undefined)||options.dateStyle!==undefined||options.timeStyle!==undefined)){
    try{o=displayMerge(options,'format')}catch(e){o=options}
  }
  const make=opts=>new.target?Reflect.construct(Raw,[locales,opts],new.target===displayFormatter?Raw:new.target):Raw(locales,opts);
  try{return make(o)}catch(e){if(o===options)throw e;return make(options)}
}
// Put the wrappers on while a choice is made, and take them off again when none is. Safe to call any number of times.
function displayWrap(){
  const want=displayActive(),P=Date.prototype;
  if(want&&!displayWrapOn){
    for(const [name,kind] of [['toLocaleString','any'],['toLocaleDateString','date'],['toLocaleTimeString','time']]){
      if(typeof DISPLAY_RAW[name]!=='function')continue;
      if(!DISPLAY_WRAPS.has(name))DISPLAY_WRAPS.set(name,displayWrapped(name,kind));
      Object.defineProperty(P,name,{value:DISPLAY_WRAPS.get(name),writable:true,configurable:true,enumerable:false});
    }
    if(DISPLAY_RAW.DateTimeFormat){
      displayFormatter.prototype=DISPLAY_RAW.DateTimeFormat.prototype;   // instanceof Intl.DateTimeFormat still holds
      displayFormatter.supportedLocalesOf=DISPLAY_RAW.DateTimeFormat.supportedLocalesOf;
      Object.defineProperty(DISPLAY_INTL,'DateTimeFormat',{value:displayFormatter,writable:true,configurable:true,enumerable:false});
    }
    displayWrapOn=true;
  }else if(!want&&displayWrapOn){
    // Only what is still ours is put back: something wrapped over it later keeps working, and ours passes straight through while nothing is chosen.
    for(const [name,fn] of DISPLAY_WRAPS)if(P[name]===fn)Object.defineProperty(P,name,{value:DISPLAY_RAW[name],writable:true,configurable:true,enumerable:false});
    if(DISPLAY_RAW.DateTimeFormat&&DISPLAY_INTL.DateTimeFormat===displayFormatter)Object.defineProperty(DISPLAY_INTL,'DateTimeFormat',{value:DISPLAY_RAW.DateTimeFormat,writable:true,configurable:true,enumerable:false});
    displayWrapOn=false;
  }
  return displayWrapOn;
}

/* ---- Start: read the choices, wrap if one is made, keep <time> texts fresh, follow changes from other tabs and other devices ---- */
function displayStart(){
  displayChoice=displayRead();
  try{displayWrap()}catch(e){}
  if(typeof addEventListener==='function'){
    addEventListener('aihub-prefs',e=>{const ch=e&&e.detail&&e.detail.changed;if(!ch||ch.includes(DISPLAY_KEY))displayReload()});   // another device (prefs-sync.js)
    addEventListener('storage',e=>{if(!e||e.key===DISPLAY_KEY||e.key===null)displayReload()});   // another tab of this browser
  }
  if(typeof setInterval==='function'&&typeof document!=='undefined'){
    displayTimer=setInterval(()=>{if(!document.hidden)displayRepaint()},30000);
    if(displayTimer&&typeof displayTimer.unref==='function')displayTimer.unref();
  }
}
try{displayStart()}catch(e){}
