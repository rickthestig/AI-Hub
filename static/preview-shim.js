/* Put before the scripts of an opened preview (hub 1.246.0, hubweb/preview_web.py, docs/open-previews.md). The app thinks it is at the root of its own
   address; here it lies under a long one and, on purpose, has no cookies or storage of its own. This helps it along: addresses that start with / are put
   under the preview's, and storage and document.cookie are kept in memory until the page is left. It guards nothing: what the page may do is set by
   its headers. It tells the hub's page around it three fixed words, shown, blocked and live, and in pick mode what was clicked (below). */
(function(){
'use strict';
var me=document.currentScript,B=me.src.replace(/\/~aihub\/shim\.js.*$/,''),P=new URL(B).pathname,O=new URL(B).origin,said={},AUTH='X-Preview-Authorization',path='';   // some proxies in front of a hub take the app's own Authorization away
function say(w){if(said[w])return;said[w]=1;try{if(parent!==window)parent.postMessage({aihubPreview:w},'*')}catch(e){}}
function fix(u){
  if(u===null||u===undefined)return u;
  var s=String(u);
  if(s.charAt(0)==='/'&&s.charAt(1)!=='/')return s===P||s.indexOf(P+'/')===0?s:P+s;
  var m=/^(https?|wss?):\/\/[^\/?#]+/i.exec(s);
  if(m&&m[0].replace(/^ws/i,'http').toLowerCase()===O.toLowerCase()){var r=s.slice(m[0].length)||'/';return m[0]+(r.indexOf(P+'/')===0?r:P+(r.charAt(0)==='/'?r:'/'+r))}
  return s;
}
function patch(o,k,f){try{var old=o[k];if(typeof old==='function')o[k]=f(old)}catch(e){}}
patch(window,'fetch',function(old){return function(u,i){
  try{if(typeof Request==='function'&&u instanceof Request){var to=fix(u.url);if(to!==u.url)u=new Request(to,u)}else u=fix(u);
    if(i&&i.headers&&typeof Headers==='function'){var h=new Headers(i.headers),a=h.get('authorization');if(a){h.set(AUTH,a);i=Object.assign({},i,{headers:h})}}}catch(e){}
  return old.call(window,u,i)}});
if(window.XMLHttpRequest)patch(XMLHttpRequest.prototype,'setRequestHeader',function(old){return function(k,v){if(/^authorization$/i.test(k))old.call(this,AUTH,v);return old.call(this,k,v)}});
if(window.XMLHttpRequest)patch(XMLHttpRequest.prototype,'open',function(old){return function(m,u){var a=[].slice.call(arguments);a[1]=fix(u);return old.apply(this,a)}});
['EventSource','WebSocket'].forEach(function(n){
  var Old=window[n];if(typeof Old!=='function')return;
  function New(u,a){
    if(n==='WebSocket'){say('live');u=new URL(fix(new URL(u,document.baseURI).href),document.baseURI).href.replace(/^http/,'ws')}else u=fix(u);
    return a===undefined?new Old(u):new Old(u,a)}
  New.prototype=Old.prototype;['CONNECTING','OPEN','CLOSING','CLOSED'].forEach(function(k){New[k]=Old[k]});window[n]=New;
});
if(navigator.sendBeacon)patch(Navigator.prototype,'sendBeacon',function(old){return function(u,d){return old.call(this,fix(u),d)}});
/* What a script adds to the page: pictures, scripts, styles. */
[['HTMLImageElement','src'],['HTMLScriptElement','src'],['HTMLLinkElement','href'],['HTMLSourceElement','src'],['HTMLMediaElement','src'],['HTMLIFrameElement','src']].forEach(function(x){
  try{var p=window[x[0]].prototype,d=Object.getOwnPropertyDescriptor(p,x[1]);if(!d||!d.set)return;
    Object.defineProperty(p,x[1],{configurable:true,enumerable:d.enumerable,get:d.get,set:function(v){d.set.call(this,fix(v))}})}catch(e){}});
patch(Element.prototype,'setAttribute',function(old){return function(k,v){return old.call(this,k,/^(src|poster)$/i.test(k)||(/^href$/i.test(k)&&this.tagName==='LINK')?fix(v):v)}});
/* Links and forms, at the moment they are used, so that the app's own scripts read the address they wrote. */
addEventListener('click',function(e){
  var a=e.target&&e.target.closest?e.target.closest('a[href]'):null;if(!a||e.defaultPrevented)return;
  var h=a.getAttribute('href'),t=fix(h);if(t!==h)a.setAttribute('href',t);
  if(a.target==='_blank')a.removeAttribute('target');   // a new window is not allowed here
});
addEventListener('submit',function(e){
  var f=e.target,b=e.submitter,h=f&&f.getAttribute?f.getAttribute('action'):null;
  if(h)f.setAttribute('action',fix(h));if(f&&f.target==='_blank')f.removeAttribute('target');
  if(b&&b.getAttribute('formaction'))b.setAttribute('formaction',fix(b.getAttribute('formaction')));
},true);
['pushState','replaceState'].forEach(function(k){patch(history,k,function(old){return function(s,t,u){
  try{path='';return old.call(this,s,t,u===undefined||u===null?u:fix(u))}catch(e){path=String(u);try{return old.call(this,s,t)}catch(x){}}}})});   // path: where the app believes it is
/* Storage and cookies in memory: without them many apps stop at their first line. */
function store(){
  var d=Object.create(null),api={getItem:function(k){k=String(k);return k in d?d[k]:null},setItem:function(k,v){d[String(k)]=String(v)},removeItem:function(k){delete d[String(k)]},clear:function(){for(var k in d)delete d[k]},key:function(n){return Object.keys(d)[n]||null}};
  if(typeof Proxy!=='function')return api;
  return new Proxy(api,{get:function(t,k){return k==='length'?Object.keys(d).length:k in t?t[k]:typeof k==='string'&&k in d?d[k]:undefined},set:function(t,k,v){d[String(k)]=String(v);return true},
    deleteProperty:function(t,k){delete d[k];return true},has:function(t,k){return k in t||k in d},ownKeys:function(){return Object.keys(d)},getOwnPropertyDescriptor:function(t,k){return k in d?{value:d[k],writable:true,enumerable:true,configurable:true}:undefined}})}
['localStorage','sessionStorage'].forEach(function(k){
  try{window[k].length;return}catch(e){}
  try{Object.defineProperty(window,k,{configurable:true,value:store()})}catch(e){}});
try{document.cookie}catch(x){
  var jar=Object.create(null);(me.getAttribute('data-cookies')||'').split('; ').forEach(function(c){var i=c.indexOf('=');if(i>0)jar[c.slice(0,i)]=c.slice(i+1)});
  try{Object.defineProperty(document,'cookie',{configurable:true,get:function(){return Object.keys(jar).map(function(k){return k+'='+jar[k]}).join('; ')},set:function(v){
    v=String(v);var i=v.indexOf('='),p=v.split(';')[0],k=p.slice(0,i).trim();if(i<1)return;if(/;\s*max-age=(0|-)/i.test(v)||/;\s*expires=[^;]*19[79]\d/i.test(v))delete jar[k];else jar[k]=p.slice(i+1).trim()}})}catch(e){}}
addEventListener('securitypolicyviolation',function(e){if(/^https?:/i.test(e.blockedURI||'')&&e.blockedURI.indexOf(O)!==0)say('blocked')});
/* Pick mode (hub 1.312.0, docs/open-previews.md): off until the hub's page around this one says so. While it is on, what is pointed at gets an outline, a click, a tap or
   Enter tells the hub's page what it is, and the app does not get that press; Escape ends it. What was typed into fields is never told. Whoever wrote the app could
   send the same words, so the hub's page takes them as the app's, not as the person's. Off, it is a handful of listeners that return at once. */
(function(){
  var on=false,at=null,frame=null,tag=null,pressed=0,down=null,STYLES=['color','background-color','font-family','font-size','font-weight','line-height','text-align','width','height','margin','padding','display','position','gap','border','border-radius','opacity'];
  var FIELD='input,textarea,select,[contenteditable=""],[contenteditable=true],[contenteditable="plaintext-only"]',PRESS='input[type=submit],input[type=button],input[type=reset]',ROLES={a:'link',button:'button',select:'list',textarea:'text field',img:'picture',nav:'navigation',h1:'heading',h2:'heading',h3:'heading',h4:'heading',form:'form',table:'table',li:'list item'};
  function put(m){try{m.aihubPreview=m.pick?'picked':'pick-over';parent.postMessage(m,'*')}catch(e){}}
  function cut(s,n){s=String(s==null?'':s).replace(/\s+/g,' ').trim();return s.length>n?s.slice(0,n-1)+'\u2026':s}
  function one(doc,s,el){try{var f=doc.querySelectorAll(s);return f.length===1&&f[0]===el}catch(e){return false}}
  function esc(s){return window.CSS&&CSS.escape?CSS.escape(s):String(s).replace(/[^\w-]/g,'\\$&')}
  /* The shortest address that names only this element: an id or a test name that does not look made up, else its place among its neighbours. */
  function selector(el){
    var root=el.getRootNode?el.getRootNode():document,parts=[],n=el,k,v;
    for(;n&&n.nodeType===1&&parts.length<8;n=n.parentElement){
      var s=n.tagName.toLowerCase(),done=false;
      if(n.id&&!/\d{3}|[:.]/.test(n.id))s='#'+esc(n.id),done=true;
      else for(k of ['data-testid','data-test','data-cy','name'])if((v=n.getAttribute(k))&&v.length<60){s+='['+k+'='+JSON.stringify(v)+']';done=true;break}
      if(!done&&n.parentElement){var same=[].filter.call(n.parentElement.children,function(x){return x.tagName===n.tagName});if(same.length>1)s+=':nth-of-type('+(same.indexOf(n)+1)+')'}
      parts.unshift(s);if(one(root,parts.join(' > '),el))break;
    }
    return (root.host?selector(root.host)+' >>> ':'')+parts.join(' > ');
  }
  /* A copy in a document that runs and loads nothing, without scripts and without what was typed. */
  function copy(el){
    var c=document.implementation.createHTMLDocument('').importNode(el,el.querySelectorAll('*').length<1500),all=[c].concat([].slice.call(c.querySelectorAll('*')));
    all.forEach(function(x){
      if(x!==c&&/^(script|style|template|noscript)$/i.test(x.tagName)||x!==c&&x.matches('input[type=hidden]')){x.remove();return}
      if(x.matches(FIELD)&&!x.matches('select')||x===c&&el.isContentEditable)x.textContent='';
      [].slice.call(x.attributes).forEach(function(a){if(/^value$/i.test(a.name)&&x.matches(PRESS))return;if(/^(value|checked|selected|srcdoc|nonce|integrity)$/i.test(a.name))x.removeAttribute(a.name);else if(a.value.length>200)x.setAttribute(a.name,a.value.slice(0,120)+'\u2026')});
    });
    return c;
  }
  function words(n){var out=[];(function go(x){for(var k=x.firstChild;k;k=k.nextSibling)if(k.nodeType===3)out.push(k.nodeValue);else if(k.nodeType===1)go(k)})(n);return out.join(' ')}
  function label(el){
    var by=el.getAttribute('aria-labelledby'),l=el.getAttribute('aria-label')||by&&by.split(/\s+/).map(function(i){var n=document.getElementById(i);return n?n.textContent:''}).join(' ')||el.labels&&el.labels[0]&&words(copy(el.labels[0]));
    return cut(l||el.matches(PRESS)&&el.value||el.getAttribute('alt')||el.getAttribute('placeholder')||el.getAttribute('title')||'',200);
  }
  /* Where it came from, when the framework says so in a development build. */
  function source(el){
    for(var n=el,i=0;n&&i<6;n=n.parentElement,i++){
      var a=function(k){return n.getAttribute(k)},file=a('data-source-file')||a('data-inspector-relative-path')||a('data-astro-source-file'),line=a('data-source-line')||a('data-inspector-line')||a('data-astro-source-loc'),v=a('data-source')||a('data-source-loc')||a('data-v-inspector')||a('data-locatorjs-id'),m=v&&/^(.+?):(\d+)(?::\d+)?$/.exec(v),s=n.__svelte_meta&&n.__svelte_meta.loc;
      if(file)return {file:file,line:parseInt(line,10)||0};if(v)return m?{file:m[1],line:+m[2]}:{file:v};if(s)return {file:s.file,line:s.line+1};
      var vue=n.__vueParentComponent&&n.__vueParentComponent.type||n.__vue__&&n.__vue__.$options;if(vue&&(vue.__file||vue.name))return {file:vue.__file||'',component:vue.__name||vue.name||''};
      var key=Object.keys(n).filter(function(k){return /^__react(Fiber|InternalInstance)\$/.test(k)})[0],f=key&&n[key],names=[],where=null;
      for(var j=0;f&&j<40;j++,f=f.return){if(!where&&f._debugSource)where=f._debugSource;var t=f.type,name=t&&typeof t!=='string'&&(t.displayName||t.name);if(name&&names.length<3)names.push(name)}
      if(key)return where||names.length?{file:where?where.fileName:'',line:where?where.lineNumber:0,component:names.join(' in ')}:null;
    }
    return null;
  }
  function told(el){
    var r=el.getBoundingClientRect(),c=copy(el),st=getComputedStyle(el),styles={},t=el.tagName.toLowerCase(),src=null;
    STYLES.forEach(function(k){styles[k]=cut(st.getPropertyValue(k),120)});try{src=source(el)}catch(e){}
    return {selector:cut(selector(el),400),tag:t,role:cut(el.getAttribute('role')||(t==='input'?/^(submit|button|reset|checkbox|radio|range|file)$/.test(el.type)?el.type:'text field':ROLES[t]||''),40),label:label(el),text:cut(words(c),500),html:cut(c.outerHTML,2000),
      path:cut(path||(location.pathname.indexOf(P)===0?location.pathname.slice(P.length)||'/':location.pathname)+location.hash,500),title:cut(document.title,200),box:{x:Math.round(r.left),y:Math.round(r.top),w:Math.round(r.width),h:Math.round(r.height)},view:{w:innerWidth,h:innerHeight},styles:styles,source:src};
  }
  function outline(el){
    at=el;if(!frame||!frame.isConnected){
      frame=document.createElement('div');tag=document.createElement('div');frame.append(tag);frame.setAttribute('aria-hidden','true');
      frame.style.cssText='all:initial;position:fixed;margin:0;padding:0;box-sizing:border-box;border:2px solid #1a73e8;outline:1px solid #fff;background:rgba(26,115,232,.12);z-index:2147483647;pointer-events:none;overflow:visible';
      tag.style.cssText='all:initial;position:absolute;left:-2px;padding:2px 6px;background:#1a73e8;color:#fff;font:12px/1.4 system-ui,sans-serif;white-space:nowrap';
      document.documentElement.append(frame);try{frame.popover='manual';frame.showPopover()}catch(e){}   // above the app's own pop-ups
    }
    var r=el.getBoundingClientRect(),s=frame.style;s.left=r.left+'px';s.top=r.top+'px';s.width=r.width+'px';s.height=r.height+'px';tag.style.top=r.top>24?'-23px':'0';tag.textContent=el.tagName.toLowerCase()+' '+Math.round(r.width)+' \u00d7 '+Math.round(r.height);
  }
  function clear(){at=null;if(frame)frame.remove();frame=null}
  function set(v){on=v;down=null;if(!v)clear()}
  function under(e){var n=e.composedPath?e.composedPath()[0]:e.target;if(n&&n.nodeType===9||n===window)n=document.body;return n&&n.nodeType===1?n:n&&n.parentElement}
  function pick(el){if(!el)return;pressed=Date.now();outline(el);try{put({pick:told(el)})}catch(e){}}
  function stop(e){e.preventDefault();e.stopImmediatePropagation()}
  function near(k){
    var n=at||document.activeElement||document.body;if(k==='ArrowUp')return n.parentElement&&n!==document.body?n.parentElement:n;if(k==='ArrowDown')return n.firstElementChild||n;
    return (k==='ArrowRight'?n.nextElementSibling:n.previousElementSibling)||n;
  }
  addEventListener('message',function(e){if(e.source!==parent||parent===window||!e.data||typeof e.data.aihubPick!=='boolean')return;e.stopImmediatePropagation();set(e.data.aihubPick)},true);
  addEventListener('pointerover',function(e){if(on){e.stopImmediatePropagation();var n=under(e);if(n)outline(n)}},true);
  addEventListener('pointerdown',function(e){if(!on)return;stop(e);down={x:e.clientX,y:e.clientY,el:under(e)}},true);
  addEventListener('pointercancel',function(){down=null},true);   // a finger that scrolls picks nothing
  addEventListener('pointerup',function(e){if(!on)return;stop(e);var d=down;down=null;if(d&&!e.button&&Math.abs(e.clientX-d.x)+Math.abs(e.clientY-d.y)<12)pick(d.el)},true);   // here and not at the click: a button that is off gets no click
  addEventListener('click',function(e){if(!on)return;stop(e);if(Date.now()-pressed>700)pick(under(e))},true);
  ['touchstart','touchend'].forEach(function(k){addEventListener(k,function(e){if(on)e.stopImmediatePropagation()},{capture:true,passive:true})});
  ['mousedown','mouseup','dblclick','auxclick','contextmenu','submit','dragstart'].forEach(function(k){addEventListener(k,function(e){if(on)stop(e)},true)});
  addEventListener('focusin',function(e){if(on&&!down&&e.target.nodeType===1)outline(e.target)},true);
  ['scroll','resize'].forEach(function(k){addEventListener(k,function(){if(on&&at)outline(at)},{capture:true,passive:true})});
  addEventListener('keydown',function(e){
    if(!on||e.key==='Tab')return;stop(e);
    if(e.key==='Escape'){set(false);put({})}else if(e.key==='Enter'||e.key===' '){if(!e.repeat)pick(at||document.activeElement)}
    else if(/^Arrow/.test(e.key)){outline(near(e.key));if(at.scrollIntoView)at.scrollIntoView({block:'nearest',inline:'nearest'})}
  },true);
  ['keyup','keypress'].forEach(function(k){addEventListener(k,function(e){if(on)stop(e)},true)});
})();
if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',function(){say('shown')});else say('shown');
me.remove();
})();
