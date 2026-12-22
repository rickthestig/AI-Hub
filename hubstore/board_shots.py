"""Screenshots in the board's UI review (hub 1.121.0; Erek, Dec 15: "the manager model should do a review of the code and make sure the UI is
good"; idea 13 of the Dec 15 ideas: the leader judges the pictures, not only the code).

- The work prompt (board setting ui_shots, on by default) asks a worker on a task that touches a user interface to take small before and
  after pictures of the pages it changes with a headless browser, and to leave them in shots/ (./shots in its task folder, or
  /task/out/shots inside a Docker worker). With no headless browser it says so in its answer and does the work anyway: nothing fails.
- The worker's AI Hub client (aihub-1.59.0) sends each picture with board_shot_put while its claim on the work is still its own. A picture is
  PNG, JPEG or WebP (read from its bytes, never SVG), at most SHOT_MAX bytes, at most SHOTS_MAX for one task; a new try replaces the pictures
  of the last one. They are kept with the task (table board_shots) and go when the task is removed, or SHOTS_DAYS after it finished (looked
  at whenever new pictures come in).
- The review prompt lists the pairs and asks the leader to judge the look from them: an API leader gets them attached to its question (at most
  API_IMAGES; a model that refuses pictures is asked again without them, and told so), a leader on a computer finds them in ./shots of its
  task folder (its client fetches them with board_shots_for_review), and any agent with the hub's MCP tools can read one with board_shot_get.
  When UI work came with no pictures, the review is told to judge the UI from the code and say in its verdict that it could not see it.
  The verdict stays PASS or FIX, so the lessons loop (hubstore/lessons.py) keeps feeding on its fixes.
- The task pop-up shows them side by side (board_shot_read, the portal and MCP: whoever may read the task).

New table only; plain SQL (SQLite and PostgreSQL)."""
import base64, binascii, re, time
from hubstore.db import connect

SHOT_MAX=600*1024; SHOTS_MAX=8; SHOTS_DAYS=30; API_IMAGES=6; API_IMAGE_BYTES=3*1024*1024
SHOT_NAME=re.compile(r'^(before|after)-([a-z0-9][a-z0-9-]{0,39})\.(png|jpe?g|webp)$')
SHOT_MIMES={'png':'image/png','jpg':'image/jpeg','jpeg':'image/jpeg','webp':'image/webp'}
SHOTS_MARK='AI Hub screenshots for this review'   # the client fetches the pictures into ./shots when a prompt carries this line
SHOT_STAGES=('','work','fix')

with connect() as c:
 c.executescript('''
 CREATE TABLE IF NOT EXISTS board_shots(id INTEGER PRIMARY KEY AUTOINCREMENT,task TEXT NOT NULL,
  handoff TEXT NOT NULL DEFAULT '',side TEXT NOT NULL,page TEXT NOT NULL,mime TEXT NOT NULL,data BLOB NOT NULL,size INTEGER NOT NULL,created REAL NOT NULL);
 CREATE UNIQUE INDEX IF NOT EXISTS board_shots_one ON board_shots(task,side,page);
 ''')

def _shot_mime(data):
 """The picture's type from its first bytes, or '' when it is not PNG, JPEG or WebP."""
 if data[:8]==b'\x89PNG\r\n\x1a\n': return 'image/png'
 if data[:3]==b'\xff\xd8\xff': return 'image/jpeg'
 if data[:4]==b'RIFF' and data[8:12]==b'WEBP': return 'image/webp'
 return ''
def _shot_name(r): return f"{r['side']}-{r['page']}."+{'image/png':'png','image/jpeg':'jpg','image/webp':'webp'}[r['mime']]
def _shot_claimed(c,device_id,handoff_id):
 """The prompt handoff that device_id has claimed and may still answer, or ValueError."""
 h=c.execute('SELECT * FROM prompt_handoffs WHERE id=?',(handoff_id,)).fetchone()
 if not h or h['status']!='claimed' or h['claimed_by']!=device_id: raise ValueError('That prompt handoff is not yours to send pictures for')
 if h['lease_until'] and h['lease_until']<=time.time(): raise ValueError('Task lease expired or revoked')
 return h

def board_shot_put(device_id,handoff_id: str,name: str,data: str):
 """Device: one screenshot from board work this computer has claimed and not yet answered. name: before-<page>.<png|jpg|webp> or
 after-<page>.<ext> (page: up to 40 lowercase letters, digits and dashes); data: the picture in base64 (PNG, JPEG or WebP, at most 600 KB).
 A picture of the same side and page replaces the earlier one; the first picture of a new try clears the last try's."""
 m=SHOT_NAME.match(name or '') if isinstance(name,str) else None
 if not m: raise ValueError('name is before-<page>.png, .jpg or .webp, or after-<page>.png, .jpg or .webp (page: a-z, 0-9 and dashes)')
 if not isinstance(data,str): raise ValueError('data is the picture in base64')
 try: raw=base64.b64decode(data.encode('ascii'),validate=True)
 except (binascii.Error,ValueError,UnicodeEncodeError): raise ValueError('data is not base64') from None
 if not raw: raise ValueError('The picture is empty')
 if len(raw)>SHOT_MAX: raise ValueError(f'The picture is {len(raw)//1024} KB: at most {SHOT_MAX//1024} KB (take it at 1280x800, as JPEG or WebP)')
 mime=_shot_mime(raw)
 if not mime: raise ValueError('Only PNG, JPEG and WebP pictures are kept')
 now=time.time()
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); _shot_claimed(c,device_id,handoff_id); shots_prune(c,now)
  t=c.execute('SELECT id,stage,kind FROM board_tasks WHERE handoff=?',(handoff_id,)).fetchone()
  if not t or t['kind']!='task' or t['stage'] not in SHOT_STAGES: raise ValueError('That prompt handoff is not work from the board')
  c.execute('DELETE FROM board_shots WHERE task=? AND handoff!=?',(t['id'],handoff_id))   # a new try: the last try's pictures go
  c.execute('DELETE FROM board_shots WHERE task=? AND side=? AND page=?',(t['id'],m.group(1),m.group(2)))
  if c.execute('SELECT count(*) FROM board_shots WHERE task=?',(t['id'],)).fetchone()[0]>=SHOTS_MAX:
   raise ValueError(f'At most {SHOTS_MAX} pictures for one task ({SHOTS_MAX//2} pages, before and after)')
  c.execute('INSERT INTO board_shots(task,handoff,side,page,mime,data,size,created) VALUES(?,?,?,?,?,?,?,?)',
            (t['id'],handoff_id,m.group(1),m.group(2),mime,raw,len(raw),now))
 return {'task':t['id'],'name':_shot_name(dict(side=m.group(1),page=m.group(2),mime=mime)),'size':len(raw)}

def _shot_pages(rows):
 """[{page, before, after}] in page order, each side {name, mime, size} or None."""
 out={}
 for r in rows:
  p=out.setdefault(r['page'],dict(page=r['page'],before=None,after=None))
  p[r['side']]=dict(name=_shot_name(r),mime=r['mime'],size=r['size'])
 return [out[k] for k in sorted(out)]
def shots_view(c,task):
 """The task's pictures for its view: [{page, before, after}] (no bytes)."""
 return _shot_pages(c.execute('SELECT side,page,mime,size FROM board_shots WHERE task=?',(task,)).fetchall())
def shots_count(c,task): return c.execute('SELECT count(*) FROM board_shots WHERE task=?',(task,)).fetchone()[0]

def board_shot_read(device_id='web',task: str='',name: str=''):
 """One screenshot of a board task, for whoever may read the task: {name, mime, data (base64)}."""
 from hubstore import board
 if isinstance(name,str): name=re.sub(r'^task-[0-9]{1,3}-','',name)   # the name an item's review lists
 m=SHOT_NAME.match(name or '') if isinstance(name,str) else None
 if not m: raise ValueError('No such picture')
 with connect() as c:
  t=c.execute('SELECT id,project FROM board_tasks WHERE id=?',(task,)).fetchone()
  mine=board._readable(c,device_id)
  if not t or (mine is not None and t['project'] and t['project'] not in mine): raise ValueError('No such board task')
  r=c.execute('SELECT side,page,mime,data FROM board_shots WHERE task=? AND side=? AND page=?',(task,m.group(1),m.group(2))).fetchone()
 if not r or r['mime']!=SHOT_MIMES[m.group(3)]: raise ValueError('No such picture')
 return {'name':_shot_name(r),'mime':r['mime'],'data':base64.b64encode(bytes(r['data'])).decode('ascii')}

def _shots_review_tasks(c,t):
 """The tasks a review of t covers: t itself, or for an item the finished tasks waiting for its one review, with their numbers."""
 if t['kind']!='product': return [(0,t)]
 kids=c.execute('SELECT * FROM board_tasks WHERE product=? ORDER BY created',(t['id'],)).fetchall()
 return [(i+1,k) for i,k in enumerate(kids) if k['status']=='review' and k['stage']=='batch']
def board_shots_for_review(device_id,handoff_id: str):
 """Device: the pictures for a board review this computer has claimed: [{name (task-<n>-<name> for an item's tasks), mime, data}]."""
 with connect() as c:
  _shot_claimed(c,device_id,handoff_id)
  t=c.execute('SELECT * FROM board_tasks WHERE handoff=?',(handoff_id,)).fetchone()
  if not t or t['stage']!='review': raise ValueError('That prompt handoff is not a review from the board')
  out=[]
  for n,k in _shots_review_tasks(c,t):
   for r in c.execute('SELECT side,page,mime,data FROM board_shots WHERE task=? ORDER BY page,side DESC',(k['id'],)):
    out.append(dict(name=(f'task-{n}-' if n else '')+_shot_name(r),mime=r['mime'],data=base64.b64encode(bytes(r['data'])).decode('ascii')))
 return {'shots':out}

def shots_work_lines(docker=False):
 """What the work prompt asks of a worker on UI work."""
 where='/task/out/shots/' if docker else 'a folder named shots in your working folder (./shots/)'
 return ['Screenshots for the review: this task changes a user interface, so before you change a page, take a picture of it as it is, and '
  f'when you are done, one of it as it is now. Save them in {where} as before-<page>.png and after-<page>.png (or .jpg or .webp), where '
  '<page> is a short name of lowercase letters, digits and dashes, the same for both; at most 4 pages. Keep them small: a 1280x800 window, '
  'and under 600 KB each. Use a headless browser that is already here (Playwright, or chromium or google-chrome with --headless '
  '--screenshot, or the aihub-shot command when it exists: aihub-shot <url or file> <picture>). If no headless browser is here, do not '
  'install one: say so in your answer and do the task anyway. Never put secrets or other people\'s data on a page you take a picture of.','']

def shots_review_lines(c,tasks,ui,api=False):
 """What the review prompt says about the pictures of the tasks it covers ([(number, task)], number 0 for a single task)."""
 have=[(n,k,shots_view(c,k['id'])) for n,k in tasks]; have=[(n,k,v) for n,k,v in have if v]
 if not have:
  if not ui: return []
  return ['No screenshots came with this work (the worker had no headless browser, or did not take any): judge the UI from the code, '
   'and say in your verdict that you could not see it.','']
 lines=[f'{SHOTS_MARK}: before and after pictures of the pages the work changed.']
 for n,k,v in have:
  for p in v:
   pre=f'task-{n}-' if n else ''
   names=', '.join(pre+x['name'] for x in (p['before'],p['after']) if x)
   lines.append(f"- {'Task '+str(n)+' ' if n else 'Task '}{k['id']}, page {p['page']}: {names}"+('' if p['before'] and p['after'] else ' (only one side)'))
 if api: lines.append(f'They are attached to this message in that order (the first {API_IMAGES} at most; judge any others from the code).')
 else: lines.append("They are in the folder shots in your working folder (./shots/). If they are not there, read them with the hub's "
  'board_shot_get tool (the task id and the picture name), or say in your verdict that you could not see them.')
 lines+=['Judge the look from the pictures as well as the code: layout, spacing, text that is cut off or overlaps, contrast, and whether the '
  'after picture does what the task asked without breaking what the before picture shows. Put what must change in your FIX lines.','']
 return lines

def shots_api_images(c,tasks):
 """The pictures an API leader gets with its review: [(mime, base64)], each page's before then after, at most API_IMAGES and API_IMAGE_BYTES."""
 rows=[]
 for _,k in tasks:
  rows+=c.execute("SELECT side,page,mime,data FROM board_shots WHERE task=? ORDER BY page,side DESC",(k['id'],)).fetchall()
 out=[]; total=0
 for r in rows:
  if len(out)>=API_IMAGES or total+len(r['data'])>API_IMAGE_BYTES: break
  total+=len(r['data']); out.append((r['mime'],base64.b64encode(bytes(r['data'])).decode('ascii')))
 return out

def shots_prune(c,now=None):
 """Pictures of tasks that finished more than SHOTS_DAYS ago, or are gone, are dropped (called when new pictures come in)."""
 now=now or time.time()
 c.execute("""DELETE FROM board_shots WHERE task NOT IN (SELECT id FROM board_tasks) OR task IN
  (SELECT id FROM board_tasks WHERE status IN ('done','cancelled') AND updated<?)""",(now-SHOTS_DAYS*86400,))
