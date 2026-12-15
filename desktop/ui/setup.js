/* The app's own setup page (desktop/src-tauri/src/main.rs): asks for the hub's address and hands it to the app, which checks it and opens
   the hub in this window. Only this page, served by the app itself, may call the app's commands. */
'use strict';
(function(){
 const invoke=window.__TAURI__&&window.__TAURI__.core&&window.__TAURI__.core.invoke;
 const $=id=>document.getElementById(id);
 function fail(text){$('error').textContent=text;$('error').hidden=!text}
 if(!invoke){fail('This page only works inside the AI Hub app.');$('go').disabled=true;return}
 invoke('setup_info').then(info=>{
  if(info.hub){$('hub').value=info.hub;$('back').hidden=false}
  $('version').textContent='AI Hub app '+info.version;
  $('hub').focus();$('hub').select();
 }).catch(e=>fail(String(e)));
 $('form').addEventListener('submit',async e=>{
  e.preventDefault();fail('');$('go').disabled=true;
  try{await invoke('set_hub',{hub:$('hub').value})}
  catch(x){fail(String(x));$('go').disabled=false}
 });
 $('back').addEventListener('click',()=>invoke('back_to_hub').catch(e=>fail(String(e))));
})();
