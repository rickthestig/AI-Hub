"""The hosted service's few HTML pages: the sign-up form, the check page and the operator page. Plain HTML with no scripts from elsewhere;
every value shown is escaped."""
from html import escape as e

STYLE=('body{font:16px/1.5 system-ui,sans-serif;max-width:40rem;margin:3rem auto;padding:0 1rem;color:#1d2433}h1{font-size:1.5rem}'
       'label{display:block;margin:.8rem 0 .2rem}input{width:100%;padding:.5rem;font:inherit;box-sizing:border-box}'
       'button{margin-top:1rem;padding:.55rem 1.1rem;font:inherit;cursor:pointer}.note{color:#555}.err{color:#a40000}'
       'table{border-collapse:collapse;width:100%}td,th{border-bottom:1px solid #ddd;padding:.3rem;text-align:left;font-size:.9rem}'
       'pre{white-space:pre-wrap;background:#f4f5f7;padding:.6rem}')
def page(title,body):
 return (f'<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
         f'<meta name="referrer" content="no-referrer"><title>{e(title)}</title><style>{STYLE}</style></head><body>{body}</body></html>')
def closed(name):
 return page(name,f'<h1>{e(name)}</h1><p>Sign-up is closed. Ask the people who run this service for a team.</p>')
def form(name,mode,error='',values=None):
 v=values or {}
 invite=(f'<label for="invite">Invite code</label><input id="invite" name="invite" required value="{e(v.get("invite",""))}" autocomplete="off">'
         if mode=='invite' else '')
 err=f'<p class="err" role="alert">{e(error)}</p>' if error else ''
 return page(name,f'''<h1>Make a team on {e(name)}</h1>{err}
<form method="post" action="/signup">
<label for="email">Your email address</label><input id="email" name="email" type="email" required maxlength="254" value="{e(v.get("email",""))}">
<label for="team_name">Team name</label><input id="team_name" name="team_name" required maxlength="60" value="{e(v.get("team_name",""))}">
<label for="slug">Team address</label><input id="slug" name="slug" required pattern="[a-z][a-z0-9-]{{2,30}}[a-z0-9]" maxlength="32" value="{e(v.get("slug",""))}">
<p class="note">4 to 32 lowercase letters, numbers and dashes. It is the name in your hub's address.</p>{invite}
<button type="submit">Send me a link</button></form>
<p class="note">We send a link to check your address. Your team gets its own hub, with its own data, keys and storage.</p>''')
def message(name,text,error=False):
 return page(name,f'<h1>{e(name)}</h1><p class="{"err" if error else ""}">{e(text)}</p>')
def check(name,token,info):
 if not info: return message(name,'This link has been used or has run out.',True)
 return page(name,f'''<h1>Make {e(info["team_name"])}</h1>
<p>Team address: <b>{e(info["slug"])}</b><br>Owner: {e(info["email"])}</p>
<form method="post" action="/signup/check"><input type="hidden" name="t" value="{e(token)}"><button type="submit">Make my team</button></form>''')
def made(name,code,waiting):
 if waiting:
  return message(name,'Thanks. Your address is checked and your team waits for the people who run this service to approve it. We will mail you when it is ready.')
 return page(name,f'''<h1>Your team is being made</h1><p>We mailed you its address. On its first page, enter this setup code to make your owner account.
It works once and is shown only here and in that mail.</p><pre>{e(code)}</pre>''')
OPERATOR=page('Hosted hub: operator','''<h1>Hosted hub: operator</h1>
<p class="note">This page talks to the operator API on this same address. Paste the operator token (the file operator-token in the service's data
folder); it stays in this tab only.</p>
<label for="tok">Operator token</label><input id="tok" type="password" autocomplete="off">
<button id="load" type="button">Show</button>
<div id="out"></div>
<script src="/operator.js"></script>''')
OPERATOR_JS=r'''
const out=document.getElementById('out'),tok=document.getElementById('tok');
tok.value=sessionStorage.getItem('hostedOp')||'';
function esc(s){return String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))}
async function api(path,body){
 const r=await fetch('/api/'+path,{method:body?'POST':'GET',headers:{'Authorization':'Bearer '+tok.value,'Content-Type':'application/json'},body:body?JSON.stringify(body):undefined});
 const j=await r.json().catch(()=>({error:'Bad answer'})); if(!r.ok) throw new Error(j.error||r.status); return j}
function table(rows,cols){return '<table><tr>'+cols.map(c=>'<th>'+esc(c)+'</th>').join('')+'</tr>'+rows.map(r=>'<tr>'+cols.map(c=>'<td>'+esc(typeof r[c]==='object'?JSON.stringify(r[c]):r[c])+'</td>').join('')+'</tr>').join('')+'</table>'}
async function show(){
 sessionStorage.setItem('hostedOp',tok.value);
 try{
  const [s,t,w,o]=await Promise.all([api('settings'),api('teams'),api('signups'),api('outbox')]);
  out.innerHTML='<h2>Settings</h2><pre>'+esc(JSON.stringify(s,null,1))+'</pre><h2>Teams</h2>'+table(t.teams,['slug','name','plan','state','state_note','origin','owner_email','usage','limits'])
   +'<h2>Sign-ups waiting</h2>'+table(w.waiting,['id','email','team_name','slug','invite'])+'<h2>Outbox</h2>'+table(o.outbox,['to_addr','subject','kind'])
   +'<p class="note">Change things with the operator API or the command line (python -m hosted). See docs/hosted-hub.md.</p>';
 }catch(err){out.innerHTML='<p class="err">'+esc(err.message)+'</p>'}}
document.getElementById('load').addEventListener('click',show);
'''
