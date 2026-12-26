/* Keyboard shortcuts and the quick tools (hub 1.220.0; Q-25 and feature idea 1 in docs/audits/qol-2026-12-21/usability.md).
   Loaded after polish.js and before app.js. Nothing here calls the hub. Every top-level name starts with shortcuts or hubTool.
   1. "?" opens a sheet that lists every keyboard shortcut the portal has, grouped by where it works, with the keys of this computer
      (⌘ on a Mac, Ctrl elsewhere). It is also in the sidebar's Settings menu and in Jump to, so it can be reached without a keyboard.
   2. Go-to keys: g then h Home, p Projects, b Board, c Connect devices, s Skills, m Memories, t Status, "," Settings.
   3. Ctrl+Enter (⌘ Enter on a Mac) in a multi-line box sends the form it belongs to (save a checkpoint, the board's Add, a memory, the
      handoff note).
   4. Jump to (static/ui/command-palette.js) in the Classic look too: static/js/look.js calls shortcutsJumpClassic when it does not add the
      Animated layers, and the /classic page, which has no look.js, calls it itself.
   5. The quick tools: a small row of icon buttons that later scripts add to (hubToolButton). On a phone, where the sidebar's foot is hidden,
      it holds Jump to and Theme, in the top bar beside the hub's name, so the menu strip under it stays one line.
   Single-key shortcuts (?, / and g then a key) never fire while typing in a field or while a pop-up is open, and can be turned off in the
   sheet (kept in this browser), because a single key is easy to hit by accident with speech input. */

/* ---- The quick tools ---- */
function hubToolIcon(paths){
  const NS='http://www.w3.org/2000/svg',s=document.createElementNS(NS,'svg');
  s.setAttribute('class','ico');s.setAttribute('viewBox','0 0 24 24');s.setAttribute('aria-hidden','true');
  for(const d of [].concat(paths||[])){const p=document.createElementNS(NS,'path');p.setAttribute('d',d);s.append(p)}
  return s;
}
function hubTools(){
  let box=document.getElementById('hub-tools');
  if(box)return box;
  const main=document.getElementById('main');
  if(!main)return null;
  box=el('div',undefined,'hub-tools');box.id='hub-tools';
  box.setAttribute('role','group');box.setAttribute('aria-label','Quick tools');
  main.prepend(box);
  document.body.classList.add('has-hub-tools');
  // The row sits in the empty space above the page's heading, so it must stay the first thing in the page: other scripts put their own
  // bars first too (who is signed in, answers still being checked), and those belong under it.
  if(typeof MutationObserver==='function')new MutationObserver(()=>{if(main.firstElementChild!==box)main.prepend(box)}).observe(main,{childList:true});
  return box;
}
/* One icon button in the quick tools: {id, label, paths (SVG path data), run, order (lower is further left), phone (only at phone width)}.
   Returns the button, or the one already there. */
function hubToolButton(o){
  const box=hubTools();
  if(!box||!o||!o.id)return null;
  let b=document.getElementById(o.id);
  if(b)return b;
  b=el('button',undefined,'hub-tool ghost'+(o.phone?' hub-tool-phone':''));
  b.id=o.id;b.type='button';b.dataset.order=String(o.order||50);
  b.setAttribute('aria-label',o.label);b.title=o.label;
  b.append(hubToolIcon(o.paths));
  if(typeof o.run==='function')b.onclick=o.run;
  const after=[...box.children].find(x=>+(x.dataset&&x.dataset.order||50)>+b.dataset.order);
  if(after)box.insertBefore(b,after);else box.append(b);
  return b;
}

/* ---- The keys ---- */
function shortcutsMac(nav){
  const n=nav||(typeof navigator==='object'?navigator:{});
  return /mac|iphone|ipad/i.test((n.userAgentData&&n.userAgentData.platform)||n.platform||n.userAgent||'');
}
const SHORTCUTS_KEY_NAMES={   // what a key is called: [shown, read out]
  Mod:m=>m?['⌘','Command']:['Ctrl','Control'],Alt:m=>m?['⌥','Option']:['Alt','Alt'],Shift:()=>['Shift','Shift'],
  Left:()=>['←','Left arrow'],Right:()=>['→','Right arrow'],Up:()=>['↑','Up arrow'],Down:()=>['↓','Down arrow'],
  Esc:()=>['Esc','Escape'],'?':()=>['?','Question mark'],'/':()=>['/','Slash'],',':()=>[',','Comma'],
};
/* 'Mod+K' is one press; 'g p' is g, then p; 'Left / Right' is either. Returns [[[{show,say},…],…],…]: choices, each a row of presses,
   each press a set of keys held together. */
function shortcutsParse(spec,mac){
  return String(spec).split(' / ').map(choice=>choice.split(' ').filter(Boolean).map(press=>press.split('+').map(k=>{
    const f=SHORTCUTS_KEY_NAMES[k],[show,say]=f?f(!!mac):[k,k.length===1?k.toUpperCase():k];
    return {show,say};
  })));
}
function shortcutsSay(spec,mac){
  return shortcutsParse(spec,mac).map(c=>c.map(p=>p.map(k=>k.say).join(' ')).join(', then ')).join(', or ');
}
const SHORTCUTS_GOTO=[['h','home','Home'],['p','projects','Projects'],['b','board','Board'],['a','talk','Talk'],['c','connections','Connect devices'],['s','skills','Skills'],['m','memories','Memories'],['t','status','Status'],[',','settings','Settings']];
function shortcutsCanGo(place){
  const b=document.getElementById(place+'-tab');
  if(!b||b.hidden)return false;
  return place!=='settings'||typeof openHubSettings==='function';
}
/* The whole list, as [group, [[keys, what it does], …]]. Lines for a place this person cannot open, or that only the Animated look has,
   are left out. Every line names a handler that exists: see the file named in each comment. */
function shortcutsGroups(){
  const layer=document.documentElement.classList.contains('ui-layer'),single=shortcutsSingleOn();
  const groups=[
    ['Everywhere',[
      ...(single?[['?','Show this list']]:[]),...(single&&typeof qnOpen==='function'?[['q','Write a quick note']]:[]),   // 1.292.0: quick-notes.js
      ['Mod+K','Open Jump to: go to a page, a setting, a project or a skill, or search your hub'],       // static/ui/command-palette.js
      ...(typeof wdHear==='function'?[['/','In a box where you write to an agent: put in words you keep (My words)']]:[]),   // 1.305.0: my-words.js
      ['Mod+Enter','Send the form you are typing in: save a checkpoint, add to the board, save a memory, send a handoff'],   // this file
      ['Esc','Close a pop-up or a menu. In a search box that has text, clear the text first'],          // base.js, access-keys.js
    ]],
    ...(single?[['Go to a page: press g, then a key',SHORTCUTS_GOTO.filter(r=>shortcutsCanGo(r[1])).map(r=>['g '+r[0],r[2]])]]:[]),
    ['Search and filters',[
      ...(single?[['/','Move to the search or filter box on Projects, Skills and Memories']]:[]),       // projects.js
      ['Enter','Search (Projects), or open the first match (Settings, Find a setting)'],                // projects.js, settings-page.js
    ]],
    ['Tabs: a project, Settings, Connect devices, Skills, the Board',[
      ['Left / Right','Move to the tab before or after (Up and Down in the Settings side menu)'],       // detail.js, settings-page.js
      ['Home / End','Move to the first or the last tab'],
    ]],
    ['Menus: New, More, a project\'s Tools',[['Up / Down','Move through the menu'],['Home / End','Move to the first or the last tool (Tools)'],['Esc','Close the menu']]],   // home-calm.js, nav-simple.js, project-tools.js
    ['A project\'s files',[
      ['Up / Down','Move through the rows of the file explorer'],                                       // file-explorer.js
      ['Backspace','Go up one folder'],
      ['Up / Down, Enter','In Who wrote this: move through the lines, open the card of one (Shift picks several in Ask for a change)'],   // who-wrote.js, file-notes.js
    ]],
    ...(single&&typeof nxNext==='function'?[['Going through what needs you',[['n','Go to the next one. In a change: the next file you have not read, and then the next one']]]]:[]),   // 1.301.0: go-through.js
    ['Reading a change',[                                                                               // guided-review.js
      ...(single?[['n / p','Go to the next or the previous file you have not read'],['r','Mark the open file as read and go on']]:[]),
      ['Up / Down','Move through the lines of a file'],['Enter','Write a note on the line'],
    ]],
    ['The file editor',[
      ['Mod+S','Review your changes before saving'],                                                    // file-editor.js
      ['Tab / Shift+Tab','Indent or outdent the selected lines'],
      ['Mod+F','Find and replace'],['Mod+G','Go to a line'],                                            // editor-tools.js
      ['Mod+B / Mod+I / Mod+K','In Markdown: bold, italic, a link'],
      ['Esc Tab','Leave the editor with the keyboard: Esc, then Tab moves on'],
    ]],
    ['Jump to',[['Up / Down','Move through the list'],['Enter','Open the highlighted line'],['Esc','Close']]],
  ];
  if(layer)groups.splice(groups.length-1,0,['Projects (Animated look)',[['Alt+Left / Alt+Right','Move a pinned project card, with the card in focus']]]);   // static/ui/project-order.js
  return groups.filter(g=>g[1].length);
}

/* ---- Single keys can be turned off ---- */
const SHORTCUTS_SINGLE_KEY='aihub-single-keys';
function shortcutsSingleOn(){try{return localStorage.getItem(SHORTCUTS_SINGLE_KEY)!=='off'}catch(e){return true}}
function shortcutsSingleSet(on){try{if(on)localStorage.removeItem(SHORTCUTS_SINGLE_KEY);else localStorage.setItem(SHORTCUTS_SINGLE_KEY,'off')}catch(e){}}

/* ---- The sheet ---- */
let shortcutsFrom=null;
function shortcutsKeysNode(spec,mac){
  const cell=el('span',undefined,'shortcuts-keys'),seen=el('span');
  seen.setAttribute('aria-hidden','true');
  shortcutsParse(spec,mac).forEach((choice,i)=>{
    if(i)seen.append(el('span','or','shortcuts-join'));
    choice.forEach((press,j)=>{
      if(j)seen.append(el('span','then','shortcuts-join'));
      press.forEach((k,n)=>{if(n&&!mac)seen.append(el('span','+','shortcuts-plus'));seen.append(el('kbd',k.show))});
    });
  });
  cell.append(seen,el('span',shortcutsSay(spec,mac),'sr-only'));
  return cell;
}
function shortcutsFill(d){
  const body=d.querySelector('.dialog-body'),mac=shortcutsMac();
  const groups=shortcutsGroups().map(([title,rows])=>{
    const sec=el('section',undefined,'shortcuts-group'),table=el('table',undefined,'shortcuts-table'),head=el('thead',undefined,'sr-only'),hr=el('tr'),tb=el('tbody');
    const k=el('th','Keys'),w=el('th','What it does');k.scope=w.scope='col';hr.append(k,w);head.append(hr);
    for(const [spec,does] of rows){const tr=el('tr'),th=el('th'),td=el('td',does);th.scope='row';th.append(shortcutsKeysNode(spec,mac));tr.append(th,td);tb.append(tr)}
    table.append(head,tb);sec.append(el('h3',title),table);
    return sec;
  });
  const label=el('label',undefined,'inline shortcuts-single'),box=el('input');
  box.type='checkbox';box.id='shortcuts-single';box.checked=shortcutsSingleOn();
  label.append(box,'Use single-key shortcuts (?, q, / and g then a key)');
  box.onchange=()=>{shortcutsSingleSet(box.checked);shortcutsFill(d);const again=document.getElementById('shortcuts-single');if(again)again.focus()};
  const why=el('p','Single keys never work while you type in a field or while a pop-up is open. Turn them off if they get in the way, for example with speech input. Kept in this browser.','muted small-note');
  body.replaceChildren(...groups,label,why);
}
function shortcutsOpen(){
  if(typeof document.querySelector==='function'&&document.querySelector('dialog[open]:not(.bs-held)'))return false;   // never over another pop-up
  let d=document.getElementById('shortcuts-dialog');
  if(!d){
    d=el('dialog',undefined,'wide shortcuts-dialog');d.id='shortcuts-dialog';d.setAttribute('aria-labelledby','shortcuts-title');
    const head=el('div',undefined,'dialog-head'),h=el('h2','Keyboard shortcuts');h.id='shortcuts-title';
    head.append(h,el('p','Every key the portal answers to, named the way this computer names them.','muted'));
    const body=el('div',undefined,'dialog-body'),acts=el('div',undefined,'actions'),close=el('button','Close');
    close.type='button';close.onclick=()=>shut(d);acts.append(close);
    d.append(head,body,acts);
    d.addEventListener('cancel',e=>{e.preventDefault();shut(d)});
    d.addEventListener('click',e=>{if(e.target===d)shut(d)});   // a click on the backdrop closes it
    d.addEventListener('close',()=>{
      const from=shortcutsFrom;shortcutsFrom=null;
      setTimeout(()=>{   // opened from the Settings menu, which closed behind the pop-up: hand focus to the Settings button instead
        const at=document.activeElement;
        if(at&&at!==document.body)return;
        const back=[from,document.getElementById('settings-toggle'),document.getElementById('main')].find(n=>n&&(n.offsetParent||n.id==='main'));
        if(back)try{back.focus({preventScroll:true})}catch(e){}
      },30);
    });
    document.body.append(d);
  }
  shortcutsFrom=document.activeElement;
  shortcutsFill(d);
  openDialog(d);
  return true;
}

/* ---- Going places, sending a form ---- */
function shortcutsGo(place){
  if(!shortcutsCanGo(place))return false;
  if(place==='settings'){openHubSettings();return true}
  document.getElementById(place+'-tab').click();
  return true;
}
const SHORTCUTS_SEND={'handoff-note':'handoff-send'};   // a multi-line box outside a form, and the button that sends it
function shortcutsSend(t){
  if(!t||t.tagName!=='TEXTAREA'||t.readOnly||t.disabled)return false;
  const form=t.form||(t.closest?t.closest('form'):null);
  if(form){
    const b=form.querySelector('button[type=submit],button:not([type]),input[type=submit]');
    if(b&&(b.disabled||b.getAttribute('aria-busy')==='true'))return true;   // already being sent: never twice
    if(typeof form.requestSubmit==='function'){if(b)form.requestSubmit(b);else form.requestSubmit()}
    else if(b)b.click();
    return true;
  }
  const b=document.getElementById(SHORTCUTS_SEND[t.id]||'');
  if(!b)return false;
  if(!b.hidden&&!b.disabled&&b.getAttribute('aria-busy')!=='true')b.click();
  return true;
}
function shortcutsTyping(t){return !!t&&(!!t.isContentEditable||/^(INPUT|TEXTAREA|SELECT)$/.test(t.tagName||''))}
const SHORTCUTS_G_MS=1500;
let shortcutsG=0;
/* The page's key handler. Returns what it did ('send', 'sheet', 'go', 'wait', 'quiet' or '') for the node test. */
function shortcutsKey(e,now=Date.now()){
  if(e.defaultPrevented||e.isComposing)return '';
  if(e.key==='Enter'&&(e.ctrlKey||e.metaKey)&&!e.altKey&&!e.shiftKey){
    if(!shortcutsSend(e.target))return '';
    e.preventDefault();return 'send';
  }
  if(e.ctrlKey||e.metaKey||e.altKey||shortcutsTyping(e.target)){shortcutsG=0;return ''}
  if(typeof document.querySelector==='function'&&document.querySelector('dialog[open]:not(.bs-held)')){shortcutsG=0;return ''}
  if(!shortcutsSingleOn()){shortcutsG=0;return ''}
  if(e.key==='?'){shortcutsG=0;e.preventDefault();shortcutsOpen();return 'sheet'}
  if(shortcutsG&&now-shortcutsG<=SHORTCUTS_G_MS){
    shortcutsG=0;
    const row=SHORTCUTS_GOTO.find(r=>r[0]===String(e.key).toLowerCase());
    if(row&&shortcutsGo(row[1])){e.preventDefault();return 'go'}
    return '';
  }
  if(e.key==='q'&&!e.shiftKey&&!e.repeat&&typeof qnOpen==='function'&&qnMay()){shortcutsG=0;e.preventDefault();qnOpen();return 'note'}   // 1.292.0
  if(e.key==='g'&&!e.shiftKey&&!e.repeat){shortcutsG=now;return 'wait'}
  shortcutsG=0;return '';
}
/* With single keys turned off, "/" (static/js/projects.js) is kept from its handler too. Nothing is prevented: the browser's own use of
   the key still works. */
function shortcutsQuiet(e){
  if(e.key!=='/'||e.ctrlKey||e.metaKey||e.altKey||shortcutsTyping(e.target)||shortcutsSingleOn())return false;
  e.stopPropagation();return true;
}

/* ---- Jump to in the Classic look, and on a phone ---- */
let shortcutsJumpAsked=false;
function shortcutsJumpClassic(){
  if(shortcutsJumpAsked||document.documentElement.classList.contains('ui-layer'))return false;
  shortcutsJumpAsked=true;
  const started=()=>{try{const U=window.AIHubUI;if(U&&typeof U.startCommandPalette==='function'){U.startCommandPalette();return true}}catch(e){}return false};
  if(started())return true;
  const v=window.__AIHUB_ASSET_V,s=document.createElement('script');
  s.src='static/ui/command-palette.js'+(v?'?v='+encodeURIComponent(v):'');s.async=false;
  s.onload=started;
  document.body.append(s);
  document.documentElement.classList.add('jump-classic');   // its styles for a page without the layer's stylesheet (static/style.css)
  return true;
}
function shortcutsJumpOpen(){
  const U=window.AIHubUI;
  if(U&&typeof U.openCommandPalette==='function'){U.openCommandPalette();return true}
  notice('Jump to is still loading. Try again in a moment.');
  return false;
}
function shortcutsTheme(){
  const t=document.getElementById('theme-toggle');
  if(!t)return;
  t.click();
  const b=document.getElementById('hub-tool-theme'),now=String(t.textContent||'').split('·').pop().trim();
  if(b){b.setAttribute('aria-label','Colour theme: '+now+'. Activate to change.');b.title='Colour theme: '+now}
  notice('Theme: '+now+'.');
}

/* ---- Wiring ---- */
function shortcutsStart(){
  document.addEventListener('keydown',shortcutsQuiet,true);
  document.addEventListener('keydown',shortcutsKey);
  // A multi-line box in a form says it can be sent from the keyboard.
  document.addEventListener('focusin',e=>{
    const t=e.target;
    if(!t||t.tagName!=='TEXTAREA'||t.readOnly||t.hasAttribute('aria-keyshortcuts'))return;
    if(t.form||SHORTCUTS_SEND[t.id])t.setAttribute('aria-keyshortcuts',shortcutsMac()?'Meta+Enter':'Control+Enter');
  });
  // The Settings menu at the foot of the sidebar: static/app.js puts its own entries in order each time it opens; this one goes above the line.
  const toggle=document.getElementById('settings-toggle'),menu=document.getElementById('settings-menu');
  if(toggle&&menu){
    const b=el('button','Keyboard shortcuts','ghost sm');b.id='shortcuts-open';b.type='button';
    b.onclick=()=>shortcutsOpen();
    const place=()=>{const sep=document.getElementById('settings-sep');if(sep&&sep.parentNode===menu)menu.insertBefore(b,sep);else menu.append(b)};
    place();toggle.addEventListener('click',place);
  }
  // Jump to lists it as well, with New task (static/ui/command-palette.js reads window.jumpToExtras).
  window.jumpToExtras=window.jumpToExtras||[];
  window.jumpToExtras.push(()=>{
    const out=[{label:'Keyboard shortcuts',hint:'Help',run:()=>shortcutsOpen()}];
    const board=document.getElementById('board-tab');
    if(typeof homeContinueProject==='function'&&board&&!board.hidden&&portalMay('board_task_add'))out.unshift({label:'New task',hint:'Action',run:run(()=>homeContinueProject())});
    return out;
  });
  hubToolButton({id:'hub-tool-jump',label:'Jump to',phone:true,order:10,run:()=>shortcutsJumpOpen(),paths:['M11 4.5a6.5 6.5 0 1 0 0 13a6.5 6.5 0 0 0 0-13z','m20 20-4.2-4.2']});
  hubToolButton({id:'hub-tool-theme',label:'Colour theme',phone:true,order:20,run:shortcutsTheme,paths:['M20 14.2A8 8 0 0 1 9.8 4a8 8 0 1 0 10.2 10.2z']});
  if(!document.getElementById('look-toggle'))shortcutsJumpClassic();   // the /classic page has no look.js and no Look switch
}
if(typeof document!=='undefined'&&typeof window!=='undefined'&&!window.shortcutsNoStart)shortcutsStart();
