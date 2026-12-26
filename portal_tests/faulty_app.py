"""A small app with known faults, for the app tester (hub 1.322.0; portal_tests/layout_check.py tester_pass runs the real browser part against it).
Its faults: Add with an empty field does nothing; Clear all says that it cleared and clears nothing; /about answers 500; the list is wider than a phone; a script error on
Sort; a total that shows NaN; a dialog whose Close lies under a cover. Python's own library only."""
import http.server, json, threading, urllib.parse

HEAD = '<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Notes</title></head><body>'
PAGE = HEAD + '''<h1>Notes</h1><nav><a href="/">Notes</a> <a href="/about">About</a> <a href="/other" target="_blank">In a new tab</a></nav>
<form id="f"><label>New note <input id="t" name="t"></label> <label>Kind <select id="k"><option>Home</option><option>Work</option></select></label> <button>Add</button></form>
<p id="say" role="status"></p><ul id="list"></ul><p>Notes with a number: <span id="n">0</span></p><p id="total"></p>
<button id="sort" type="button">Sort</button> <button id="clear" type="button">Clear all</button> <button id="box" type="button">Help</button> <button id="sure" type="button">Ask me</button>
<label>Added <input type="checkbox" id="c"></label><table style="width:600px"><tr><td>A wide table</td></tr></table>
<dialog id="d"><p>How it works.</p><button id="x" type="button">Close help</button><div style="position:absolute;inset:0"></div></dialog>
<div id="far" style="margin-top:1600px"><button id="low" type="button">At the end</button></div>
<script>const $=i=>document.getElementById(i),draw=async()=>{const a=await (await fetch('/api/notes')).json();$('list').replaceChildren(...a.map(x=>{const l=document.createElement('li');l.textContent=x;return l}));$('n').textContent=a.length};
$('f').onsubmit=async e=>{e.preventDefault();if(!$('t').value)return;await fetch('/api/notes',{method:'POST',body:JSON.stringify($('k').value+': '+$('t').value)});$('t').value='';$('say').textContent='Added';$('total').textContent='Total: '+(1*'x');await draw()};
$('sort').onclick=()=>{undefinedThing.sort()};$('clear').onclick=()=>{$('say').textContent='All notes are cleared'};$('box').onclick=()=>$('d').showModal();$('x').onclick=()=>$('d').close();$('sure').onclick=()=>{$('say').textContent=confirm('Are you sure?')?'You said yes':'You said no'};
$('low').onclick=()=>{$('say').textContent='Pressed at the end'};$('t').addEventListener('keydown',e=>{if(e.key==='Escape'){$('t').value='';$('say').textContent='Emptied with Escape'}});draw()</script></body></html>'''


def start():
    """(server, its port). shutdown() and server_close() end it."""
    notes = ['Home: Buy milk']

    class H(http.server.BaseHTTPRequestHandler):
        def say(self, status, body, kind='text/html; charset=utf-8'):
            data = body.encode(); self.send_response(status); self.send_header('Content-Type', kind); self.send_header('Content-Length', str(len(data))); self.end_headers(); self.wfile.write(data)

        def do_GET(self):
            path = urllib.parse.urlsplit(self.path).path
            if path == '/': self.say(200, PAGE)
            elif path == '/other': self.say(200, HEAD + '<h1>The other page</h1><a href="/">Back to the notes</a></body></html>')
            elif path == '/api/notes': self.say(200, json.dumps(notes), 'application/json')
            elif path == '/about': self.say(500, HEAD + '<h1>Internal error</h1></body></html>')
            else: self.say(404, HEAD + '<h1>Not found</h1></body></html>')

        def do_POST(self):
            notes.append(json.loads(self.rfile.read(int(self.headers.get('Content-Length') or 0)))); self.say(200, '{}', 'application/json')

        def log_message(self, *a): pass
    srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, srv.server_address[1]
