/* Dates, times and money: the panel where a person makes their display choices (hub 1.217.0; static/js/display.js keeps and applies
   them, docs/releases/1.217.0.md). On the portal it is a panel on Settings, General, under Appearance (settings-page.js calls
   displaySettingsBuild); on a person's own page it fills the "Dates, times and money" section (static/me.html). Each choice is an ordinary
   select, box or field with a live example under it; a change is kept at once (display.js writes it to this browser, prefs-sync.js copies
   it to the account) and every time on the page is redrawn. The choices are personal: nothing here calls the hub or changes what it stores.
   It uses only display.js and the page itself, so it works on both pages. Every top-level name starts with displaySettings or DISPLAY_SETTINGS.
   Hub 1.227.0: the choices stand in three rows of two (the clock beside times in lists; the time zone, with its tick box under it, beside
   the week's first day; the two money choices), every control as wide as its column, in one column on a phone. */
const DISPLAY_SETTINGS_DAYS=['Monday','Tuesday','Wednesday','Thursday','Friday','Saturday','Sunday'];
const DISPLAY_SETTINGS_ZONE_MAX=60;   // options shown at once in the zone list; the filter narrows it
function displaySettingsEl(tag,text,cls){const n=document.createElement(tag);if(text!==undefined&&text!==null)n.textContent=text;if(cls)n.className=cls;return n}
function displaySettingsSelect(id,options){
  const s=document.createElement('select');s.id=id;
  for(const [value,text] of options){const o=document.createElement('option');o.value=value;o.textContent=text;s.append(o)}
  return s;
}
// One choice: a label, its control and the example line under it.
function displaySettingsChoice(label,control,cls){
  const box=displaySettingsEl('div',undefined,'display-choice'+(cls?' '+cls:'')),l=displaySettingsEl('label',label),ex=displaySettingsEl('p','','muted small-note display-example');
  l.htmlFor=control.id;ex.id=control.id+'-example';control.setAttribute('aria-describedby',ex.id);
  box.append(l,control,ex);
  return {box,example:ex};
}
function displaySettingsList(kind){   // the zones or currencies this browser knows, or [] where it cannot say
  try{
    const list=typeof Intl==='object'&&typeof Intl.supportedValuesOf==='function'?Intl.supportedValuesOf(kind):[];
    return Array.isArray(list)?list.filter(x=>typeof x==='string'):[];
  }catch(e){return []}
}
let displaySettingsNames=null;
function displaySettingsCurrencyName(code){
  try{
    if(!displaySettingsNames)displaySettingsNames=new Intl.DisplayNames(undefined,{type:'currency'});
    const n=displaySettingsNames.of(code);return n&&n!==code?code+' · '+n:code;
  }catch(e){return code}
}
function displaySettingsToday(){const d=new Date(Date.now()),p=n=>String(n).padStart(2,'0');return d.getFullYear()+'-'+p(d.getMonth()+1)+'-'+p(d.getDate())}
function displaySettingsDay(day){   // a kept YYYY-MM-DD as a date for people; the day itself, whatever zone is chosen
  const d=new Date(day+'T12:00:00Z');
  return isNaN(d.getTime())?day:displayFormat(d,{year:'numeric',month:'short',day:'numeric',timeZone:'UTC'});
}
function displaySettingsSay(text,bad){if(typeof notice==='function')notice(text,bad)}
function displaySettingsKeep(changes){
  if(!displaySet(changes))displaySettingsSay('This browser does not keep settings, so your choice lasts for this visit only.');
}
/* The examples say the time of now: drawn again every half minute (displayRepaint) and when Settings, General opens (1.307.0). */
let displaySettingsAgain=null;
/* Build the controls into box. Returns {refresh}: refresh() sets every control and example from the choices as they are now (after a change
   here, in another tab or on another device), without rebuilding, so the keyboard focus stays where it is. */
function displaySettingsFill(box){
  const zones=displaySettingsList('timeZone'),currencies=displaySettingsList('currency').filter(c=>c!=='USD');
  if(zones.length&&!zones.includes('UTC'))zones.unshift('UTC');
  const grid=displaySettingsEl('div',undefined,'display-grid');
  // Clock
  const clock=displaySettingsSelect('display-clock',[['auto',''],['12','12-hour, such as 2:03 PM'],['24','24-hour, such as 14:03']]);
  const clockC=displaySettingsChoice('Clock',clock);
  clock.onchange=()=>displaySettingsKeep({clock:clock.value});
  // Time zone: the browser's own, or one from the list the browser knows (a typed name where it has no list)
  const zoneMode=displaySettingsSelect('display-zone-mode',[['',''],['pick','Another time zone']]);
  const zoneC=displaySettingsChoice('Time zone',zoneMode);
  const zonePick=displaySettingsEl('div',undefined,'display-zone-pick');zonePick.id='display-zone-pick';zonePick.hidden=true;
  const filter=document.createElement('input'),zone=document.createElement('select'),typed=document.createElement('input'),count=displaySettingsEl('p','','muted small-note');
  filter.id='display-zone-filter';filter.type='search';filter.maxLength=64;filter.autocomplete='off';filter.spellcheck=false;filter.placeholder='Type a city or region, such as Berlin';
  zone.id='display-zone';count.id='display-zone-count';zone.setAttribute('aria-describedby','display-zone-count');
  typed.id='display-zone-typed';typed.maxLength=64;typed.autocomplete='off';typed.spellcheck=false;typed.placeholder='Europe/Berlin';
  const filterL=displaySettingsEl('label','Filter the list'),zoneL=displaySettingsEl('label','Time zones that match'),typedL=displaySettingsEl('label','Time zone name, such as Europe/Berlin or America/New_York');
  filterL.htmlFor=filter.id;zoneL.htmlFor=zone.id;typedL.htmlFor=typed.id;
  const pair=(l,c)=>{const d=displaySettingsEl('div',undefined,'display-field');d.append(l,c);return d};
  if(zones.length)zonePick.append(pair(filterL,filter),pair(zoneL,zone),count);else zonePick.append(pair(typedL,typed),count);
  zoneC.box.insertBefore(zonePick,zoneC.example);
  const words=s=>String(s).toLowerCase().replace(/[_\/]+/g,' ').trim();
  function zoneOptions(){
    const want=words(filter.value).split(' ').filter(Boolean),chosen=displayChoices().zone;
    const hits=zones.filter(z=>{const w=words(z);return want.every(x=>w.includes(x))});
    const show=hits.slice(0,DISPLAY_SETTINGS_ZONE_MAX);
    if(chosen&&zones.includes(chosen)&&!show.includes(chosen)&&(!want.length||hits.includes(chosen)))show.unshift(chosen);
    const opts=[];
    if(!chosen||!show.includes(chosen)){const o=document.createElement('option');o.value='';o.textContent=show.length?'Choose a time zone':'No time zone matches';opts.push(o)}
    for(const z of show){const o=document.createElement('option');o.value=z;o.textContent=z.replace(/_/g,' ');opts.push(o)}
    zone.replaceChildren(...opts);zone.value=chosen&&show.includes(chosen)?chosen:'';
    count.textContent=!hits.length?'No time zone matches. Try a city or a region, such as Tokyo or Europe.':hits.length>show.length?`Showing ${show.length} of ${hits.length} time zones. Type more to narrow the list.`:`${hits.length} time zone${hits.length===1?'':'s'}.`;
  }
  filter.oninput=zoneOptions;
  zone.onchange=()=>{if(zone.value)displaySettingsKeep({zone:zone.value})};
  typed.onchange=()=>{
    const z=typed.value.trim();
    if(!z)return;
    if(!displayKnows('zone',z)){count.textContent='This browser does not know a time zone called "'+z+'". Check the spelling, for example Europe/Berlin.';return}
    count.textContent='';displaySettingsKeep({zone:z});
  };
  let picking=false,zoneWas='';   // picking: the list is open though no zone is chosen yet
  zoneMode.onchange=()=>{
    if(zoneMode.value===''){picking=false;displaySettingsKeep({zone:''});return}
    picking=true;zonePick.hidden=false;
    if(zones.length){zoneOptions();filter.focus()}else typed.focus();
  };
  // The zone's short name beside exact times
  const named=document.createElement('input');named.type='checkbox';named.id='display-zone-name';
  const namedBox=displaySettingsEl('div',undefined,'display-choice display-tick'),namedL=displaySettingsEl('label'),namedEx=displaySettingsEl('p','','muted small-note display-example');
  namedL.htmlFor=named.id;namedL.append(named,' Show the time zone beside exact times');namedEx.id='display-zone-name-example';named.setAttribute('aria-describedby',namedEx.id);
  namedBox.append(namedL,namedEx);
  named.onchange=()=>displaySettingsKeep({zoneName:named.checked});
  // Lists: ago or exact
  const lists=displaySettingsSelect('display-lists',[['ago','How long ago, such as 5 min ago'],['exact','The exact date and time']]);
  const listsC=displaySettingsChoice('Times in lists',lists);
  lists.onchange=()=>displaySettingsKeep({lists:lists.value});
  // First day of the week
  const week=displaySettingsSelect('display-week',[['auto',''],['mon','Monday'],['sun','Sunday'],['sat','Saturday']]);
  const weekC=displaySettingsChoice('Week starts on',week);
  week.onchange=()=>displaySettingsKeep({week:week.value});
  // Money: how US dollars are written, and an approximate figure in the person's own currency
  const usd=displaySettingsSelect('display-usd',[['symbol','$1.50'],['us','US$1.50'],['code','1.50 USD']]);
  const usdC=displaySettingsChoice('US dollars are written',usd);
  usd.onchange=()=>displaySettingsKeep({usd:usd.value});
  let cur;
  if(currencies.length)cur=displaySettingsSelect('display-cur',[['','No: US dollars only'],...currencies.map(c=>[c,displaySettingsCurrencyName(c)])]);
  else{cur=document.createElement('input');cur.id='display-cur';cur.maxLength=3;cur.autocomplete='off';cur.spellcheck=false;cur.placeholder='EUR'}
  const curC=displaySettingsChoice(currencies.length?'Also show amounts in my currency':'Also show amounts in my currency (its three-letter code, or empty)',cur);
  const rate=document.createElement('input');rate.id='display-rate';rate.type='number';rate.min='0';rate.step='any';rate.inputMode='decimal';
  const rateL=displaySettingsEl('label','');rateL.htmlFor=rate.id;rateL.id='display-rate-label';
  const rateBox=displaySettingsEl('div',undefined,'display-rate');rateBox.id='display-rate-box';rateBox.hidden=true;rateBox.append(rateL,rate);
  curC.box.insertBefore(rateBox,curC.example);
  cur.onchange=()=>{
    const code=String(cur.value||'').trim().toUpperCase();
    if(code&&(code==='USD'||!/^[A-Z]{3}$/.test(code)||!displayKnows('currency',code))){curC.example.textContent=code==='USD'?'Amounts are already in US dollars.':'This browser does not know a currency with the code "'+code+'".';return}
    if(code!==displayChoices().cur)displaySettingsKeep({cur:code,rate:0,rateDay:''});   // a rate belongs to its currency: another currency starts without one
  };
  rate.onchange=()=>{
    const r=Number(rate.value);
    if(rate.value.trim()===''||!(r>0)||!isFinite(r)||r>1e9){displaySettingsKeep({rate:0,rateDay:''});return}
    displaySettingsKeep({rate:r,rateDay:displaySettingsToday()});
  };
  // All back to the browser's own way
  const reset=displaySettingsEl('button','Use the defaults','sm');reset.type='button';reset.id='display-reset';
  reset.onclick=()=>{displaySettingsKeep({clock:'auto',zone:'',zoneName:false,lists:'ago',week:'auto',usd:'symbol',cur:'',rate:0,rateDay:''});filter.value='';displaySettingsSay('Dates, times and money are shown the default way again.')};
  const acts=displaySettingsEl('div',undefined,'actions start');acts.append(reset);
  const yours=displaySettingsEl('p','These choices are yours alone: other people on this hub keep their own. They follow you to your other browsers while your account syncs its choices. Nothing here changes what the hub stores: times are kept the same for everyone, and amounts are kept, entered and billed in US dollars.','muted small-note');
  // Three rows of two; the tick box belongs to the time zone, so it stands under it in the same column.
  const row=(name,...cells)=>{const r=displaySettingsEl('div',undefined,'display-row');r.setAttribute('role','group');r.setAttribute('aria-label',name);r.append(...cells);return r};
  const zoneCol=displaySettingsEl('div',undefined,'display-stack');zoneCol.append(zoneC.box,namedBox);
  grid.append(row('Clock and lists',clockC.box,listsC.box),row('Time zone and week',zoneCol,weekC.box),row('Money',usdC.box,curC.box));
  box.replaceChildren(grid,acts,yours);

  displaySettingsAgain=()=>{if(box.isConnected!==false&&!box.contains(document.activeElement))refresh()};
  const listTime=()=>Date.now()/1000-5*60;
  function refresh(){
    const c=displayChoices(),now=new Date(Date.now()),own=displayBrowserZone();
    clock.options[0].textContent='This browser\'s own (now '+(displayBrowser12()?'12-hour':'24-hour')+')';clock.value=c.clock;
    clockC.example.textContent='For example: '+fmtTime(now,{zone:false})+'.';
    zoneMode.options[0].textContent='This browser\'s own'+(own?' ('+own.replace(/_/g,' ')+')':'');
    if(zoneWas&&!c.zone)picking=false;   // the zone was cleared (here, by Use the defaults, or on another device): the list closes
    zoneWas=c.zone;
    const open=!!c.zone||picking;
    zoneMode.value=open?'pick':'';zonePick.hidden=!open;
    if(open){if(zones.length)zoneOptions();else if(document.activeElement!==typed)typed.value=c.zone}
    const known=!c.zone||displayKnows('zone',c.zone);
    zoneC.example.textContent=known?'Times are shown in '+displayZoneName().replace(/_/g,' ')+'. There it is now '+fmtDateTime(now,{weekday:true,zone:true})+'.'
      :'This browser does not know the time zone '+c.zone+', which you chose on another device, so it shows its own times.';
    named.checked=c.zoneName;
    namedEx.textContent='For example: '+fmtDateTime(now)+'. Hovering over a time always shows the zone.';
    lists.value=c.lists;
    const sample=timeTag(listTime());sample.tabIndex=0;
    listsC.example.replaceChildren('For example: ',sample,c.lists==='ago'?'. Hover over it, or move to it with the Tab key, for the exact time.':'.');
    week.options[0].textContent='From this browser\'s language ('+DISPLAY_SETTINGS_DAYS[(displayBrowserWeek()+6)%7]+')';
    week.value=c.week;
    weekC.example.textContent='Lists of days start: '+weekOrder().slice(0,3).map(i=>DISPLAY_SETTINGS_DAYS[i]).join(', ')+' …';
    usd.value=c.usd;
    usdC.example.textContent='For example: '+fmtMoney(1234.5,{convert:false})+'.';
    if(document.activeElement!==cur)cur.value=c.cur;
    rateBox.hidden=!c.cur;
    rateL.textContent=c.cur?'1 US dollar is this many '+c.cur+' (you type the rate; the hub does not look it up)':'';
    if(document.activeElement!==rate)rate.value=c.rate>0?String(c.rate):'';
    if(!c.cur)curC.example.textContent='Amounts are shown in US dollars only.';
    else if(!displayKnows('currency',c.cur))curC.example.textContent='This browser does not know the currency '+c.cur+', which you chose on another device, so it shows US dollars only.';
    else if(!(c.rate>0))curC.example.textContent='Type a rate to see amounts in '+c.cur+' too.';
    else curC.example.textContent='For example: '+fmtMoney(1234.5)+'. Your rate: 1 US dollar = '+c.rate+' '+c.cur+(c.rateDay?', typed on '+displaySettingsDay(c.rateDay):'')+'. The second figure is approximate; what is billed is the US dollar amount.';
  }
  refresh();
  if(typeof addEventListener==='function')addEventListener('aihub-display',()=>{if(box.isConnected!==false)refresh()});
  return {refresh};
}
// The portal: a panel on Settings, General (settings-page.js calls this right after Appearance).
function displaySettingsBuild(){
  if(document.getElementById('settings-display')||!document.getElementById('settings-pane-general')||typeof settingsPanel!=='function')return null;
  const p=settingsPanel('general','settings-display','Dates, times and money','How dates, times and amounts of money are written for you: your clock, your time zone, and how US dollars read. Each choice applies as soon as you make it.');
  const body=displaySettingsEl('div');body.id='display-settings';p.append(body);
  try{displaySettingsFill(body)}catch(e){body.replaceChildren(displaySettingsEl('p','These choices could not be shown in this browser.','muted small-note'))}
  return p;
}
// A person's own page: the section is in static/me.html.
function displaySettingsStart(){
  const body=document.getElementById('me-display');
  if(!body||body.childElementCount)return;
  try{displaySettingsFill(body);const panel=document.getElementById('me-display-panel');if(panel)panel.hidden=false}catch(e){}
}
try{if(typeof document!=='undefined'&&document.body&&document.body.classList&&document.body.classList.contains('me-page'))displaySettingsStart()}catch(e){}
