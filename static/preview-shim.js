/* Put before the scripts of an opened preview (hub 1.246.0, hubweb/preview_web.py, docs/open-previews.md). The app thinks it is at the root of its own
   address; here it lies under a long one and, on purpose, has no cookies or storage of its own. This helps it along: addresses that start with / are put
   under the preview's, and storage and document.cookie are kept in memory until the page is left. It guards nothing: what the page may do is set by
   its headers. It tells the hub's page around it three fixed words: shown, blocked and live. */
(function(){
'use strict';
var me=document.currentScript,B=me.src.replace(/\/~aihub\/shim\.js.*$/,''),P=new URL(B).pathname,O=new URL(B).origin,said={},AUTH='X-Preview-Authorization';   // some proxies in front of a hub take the app's own Authorization away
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
  try{return old.call(this,s,t,u===undefined||u===null?u:fix(u))}catch(e){try{return old.call(this,s,t)}catch(x){}}}})});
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
if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',function(){say('shown')});else say('shown');
me.remove();
})();
