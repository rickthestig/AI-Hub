/* Settings has one menu (hub 1.286.0): the pages, and under the open page its parts (static/js/settings-page.js, settingsSubs). On a wide window it stands
   beside the panels. On a narrower one it is folded into a button that says where you are, such as "Security, Access and API"; pressing it opens the
   same menu, and choosing closes it. Until 1.285 the tabs filled a phone's first screen, the parts had a second menu, and "Show settings by area" was a third.
   Every top-level name here starts with sg. Nothing here uses innerHTML. */
function sgPart(t){const b=t&&t.buttons.find(x=>x.dataset.tab===t.current);return b?b.textContent:''}
function sgWhere(){   // what the button says; exported for the node test
  if(typeof settingsTabs==='undefined'||!settingsTabs)return '';
  const sub=settingsSubBars[settingsTabs.current];
  return [sgPart(settingsTabs),sub&&sub.buttons.filter(b=>!b.hidden).length>1?sgPart(sub):''].filter(Boolean).join(', ');
}
function sgOpen(on){
  const b=$('settings-where');if(!b||!settingsTabs)return;
  settingsTabs.wrap.classList.toggle('is-open',!!on);b.setAttribute('aria-expanded',String(!!on));
}
function sgDraw(){
  if(typeof settingsTabs==='undefined'||!settingsTabs)return;
  let b=$('settings-where');
  if(!b){
    b=el('button',undefined,'settings-where');b.id='settings-where';b.type='button';b.append(el('span','Settings page: ','sr-only'),el('span'));
    b.onclick=()=>sgOpen(b.getAttribute('aria-expanded')!=='true');
    settingsTabs.wrap.prepend(b);sgOpen(false);
    settingsTabs.wrap.addEventListener('click',e=>{   // a page without parts, or a part: that was the choice
      const tab=e.target.closest&&e.target.closest('[role=tab]');if(!tab)return;
      if(tab.closest('.settings-subnav')||!settingsSubBars[tab.dataset.tab])sgOpen(false);
    });
    settingsTabs.wrap.addEventListener('keydown',e=>{if(e.key==='Escape'&&b.getAttribute('aria-expanded')==='true'&&!e.target.matches('input')){sgOpen(false);b.focus()}});
  }
  const text=sgWhere();if(b.children[1].textContent!==text)b.children[1].textContent=text;
}
