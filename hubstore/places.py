"""Where an alert opens (hub 1.262.0; docs/phone-alerts.md): the address of the one thing it is about, as static/js/route.js reads it. Pure text.

A place is '#' and up to 160 letters of a safe set (notify_send.NT_OPEN_RE); one that does not fit is '', and the alert then opens its event's page
(NT_ROUTES). The page itself says "That is already settled" and shows the list when the thing is gone, so nothing here asks whether it exists."""
import re
from urllib.parse import quote
_PL_RE=re.compile(r'#[A-Za-z0-9_./%-]{1,160}')
def place(*parts):
 """The address of these parts, or ''. place('board','task',id): #board/task/<id>."""
 if not parts or any(p is None or p=='' for p in parts): return ''
 got='#'+'/'.join(quote(str(p),safe='').replace('~','%7E') for p in parts)
 return got if _PL_RE.fullmatch(got) and '..' not in got else ''
def place_task(id): return place('board','task',id)
def place_decision(item):
 """One thing that waits for a yes, by its id in Approvals (deploy:..., change:..., clash:...): its review page (hubstore/decision_inbox.py)."""
 return place('decision',item)
def place_project(id,tab='',panel=''):
 """A project, one of its tabs (files, history, handoff, settings), and a panel in it by its id in the page."""
 return place('project',id,*([tab,*(['at',panel] if panel else [])] if tab else []))
def place_wrong(problem): return place('status','wrong',problem) or '#status/wrong'
class AlertLine(str):
 """A line of alerts_tick with the place it opens (place), for whoever sends it on; to everybody else it is the text it always was."""
 place=''; told=False
def alert_line(text,to=''):
 line=AlertLine(text); line.place=to if isinstance(to,str) else ''; return line
