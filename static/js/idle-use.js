/* How long ago someone last did something in this page (docs/signin-rules.md). The portal asks the hub for news by itself, and that alone would keep a forgotten
   browser signed in. So every request to the hub's own API says how many seconds ago a key, a click, a touch or a scroll was; the hub looks at
   it only when its owner turned that rule on (hubstore/signin_rules.py). Nothing else about what was done is kept or sent. */
(()=>{
  let last=Date.now();
  const used=()=>{last=Date.now()};
  for(const kind of ['pointerdown','pointermove','keydown','wheel','touchstart','aihub-used'])   // 1.310.0, aihub-used: a press inside a plugin's screen (static/js/plugin-host.js)
    addEventListener(kind,used,{capture:true,passive:true});
  const real=window.fetch;if(!real)return;
  window.fetch=function(input,init){
    const url=typeof input==='string'?input:'';
    if(!/^(\.\.\/|\/)?([\w-]+\/)*api\//.test(url))return real.call(this,input,init);
    const headers=new Headers((init||{}).headers||{});headers.set('X-AI-Idle',String(Math.max(0,Math.round((Date.now()-last)/1000))));
    return real.call(this,input,Object.assign({},init,{headers}));
  };
})();
