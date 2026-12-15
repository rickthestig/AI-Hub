/* The hub's service worker, served at the portal's own address as sw.js (server.py) so it may act for every portal page. It shows the alerts this
   hub pushes (hubstore/notify_send.py) and opens the portal when one is tapped. It caches nothing and answers no requests, so the portal always
   comes fresh from the hub, and it holds no key: a pushed alert is a short title and line, names and states only. Hub 1.72.0: a removal alert
   may carry an Allow button (hubstore/allow_links.py). It only opens the hub's page at that ask (#allow/<token> on the portal, me#allow/<token>
   on a person's own page), where the yes is given signed in; tapping the alert itself opens the same page. Hub 1.109.0: a tapped alert opens
   its own page on the portal (open: #board, #approvals, #project/<id>...); alerts with the same tag replace each other; and in the phone's
   quiet hours (quiet, HH:MM-HH:MM in this device's own time) an alert arrives without a sound or buzz, unless it is an admin alert (loud). */
const ALLOW_RE=/^(me)?#allow\/[A-Za-z0-9_-]{16,64}$/;
const OPEN_RE=/^#[A-Za-z0-9_.\/%-]{1,160}$/,TAG_RE=/^[a-z_]{1,24}:[0-9a-f]{12}$/,QUIET_RE=/^([01]\d|2[0-3]):([0-5]\d)-([01]\d|2[0-3]):([0-5]\d)$/;
function quietNow(q,now){   // whether now falls in HH:MM-HH:MM (the end not included; it may cross midnight)
 const m=typeof q==='string'?QUIET_RE.exec(q):null;
 if(!m)return false;
 const from=m[1]*60+ +m[2],to=m[3]*60+ +m[4],t=now.getHours()*60+now.getMinutes();
 return from<to?t>=from&&t<to:from>to?t>=from||t<to:false;
}
self.addEventListener('install',()=>self.skipWaiting());
self.addEventListener('activate',e=>e.waitUntil(self.clients.claim()));
self.addEventListener('push',e=>{
 let d={};
 try{d=e.data?e.data.json():{}}catch(x){d={}}
 const title=typeof d.title==='string'&&d.title?d.title.slice(0,80):'Alert';
 const body=typeof d.body==='string'?d.body.slice(0,300):'';
 const allow=typeof d.allow==='string'&&ALLOW_RE.test(d.allow)?d.allow:'';
 const open=typeof d.open==='string'&&OPEN_RE.test(d.open)&&!d.open.includes('..')?d.open:'';
 const options={body,icon:'app-icon/icon-192.png',badge:'app-icon/badge-96.png',data:{event:String(d.event||'').slice(0,40),allow,open}};
 if(typeof d.tag==='string'&&TAG_RE.test(d.tag)){options.tag=d.tag;options.renotify=true}
 if(d.loud!==true&&quietNow(d.quiet,new Date()))options.silent=true;
 if(allow)options.actions=[{action:'allow',title:'Allow'}];   // where the system shows buttons; elsewhere tapping the alert opens the same page
 e.waitUntil(self.registration.showNotification(title,options));
});
self.addEventListener('notificationclick',e=>{
 e.notification.close();
 const home=self.registration.scope;   // the portal
 const data=e.notification.data||{},ev=data.event,approvals=ev==='approvals'||ev==='removal_asked';   // hub 1.43.0: open Settings, Approvals
 const allow=typeof data.allow==='string'&&ALLOW_RE.test(data.allow)?data.allow:'';
 e.waitUntil(self.clients.matchAll({type:'window',includeUncontrolled:true}).then(list=>{
  if(allow){   // 1.72.0: the ask's own page, in a window already open on that page if there is one
   const page=home+(allow.startsWith('me')?'me':'');
   for(const c of list)if(c.url.split('#')[0]===page&&'focus' in c){c.postMessage({allow});return c.focus()}
   return self.clients.openWindow(home+allow);
  }
  const open=typeof data.open==='string'&&OPEN_RE.test(data.open)&&!data.open.includes('..')?data.open:approvals?'#approvals':'';
  for(const c of list)if(c.url.split('#')[0].split('?')[0]===home&&'focus' in c){   // the portal already open: show the page there (static/js/route.js)
   if(open)c.postMessage(approvals&&open==='#approvals'?{open:'approvals'}:{route:open});
   return c.focus();
  }
  return self.clients.openWindow(home+open);
 }));
});
