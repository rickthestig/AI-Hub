"""The receiver on the desktop: asking the person at this computer a yes/no question or showing a note (Windows message box, a notification
with actions, zenity or kdialog), taking a question down again when nobody answers or it no longer waits, and borrowing the desktop session's
display from a service. Part of receiver.py until client aihub-1.57.0; receiver.py and aihub.py still offer every name below.

Every function takes `hub`, the running aihub program, and reads its settings and helpers through it (hub.CONFIG, hub.api, ...).
"""
import contextlib
import html
import os
import shutil
import subprocess
import sys
import threading
import time


def receiver_options(hub):
 options=getattr(hub,'agent_settings',hub.agent_config)().get('handoffs') or {}
 if not isinstance(options,dict) or options.get('mode','notify') not in ('notify','auto','off'): raise RuntimeError('agent.json handoffs.mode must be notify, auto or off')
 return options

def receiver_gui_env(hub):
 """A systemd user service (lingering) can start before the graphical session: borrow that session's display variables so dialogs and xdg-open reach the desktop."""
 if not sys.platform.startswith('linux') or os.environ.get('DISPLAY') or os.environ.get('WAYLAND_DISPLAY') or not shutil.which('systemctl'): return
 with contextlib.suppress(OSError,subprocess.SubprocessError):
  r=subprocess.run(['systemctl','--user','show-environment'],capture_output=True,text=True,timeout=5,stdin=subprocess.DEVNULL)
  for line in r.stdout.splitlines():
   key,sep,value=line.partition('=')
   if sep and key in ('DISPLAY','WAYLAND_DISPLAY','XAUTHORITY','XDG_CURRENT_DESKTOP','XDG_SESSION_TYPE','DBUS_SESSION_BUS_ADDRESS') and key not in os.environ: os.environ[key]=value

def receiver_can_ask(hub):
 """Whether receiver_message can put a question on a screen here: Windows, or a Linux desktop session (its display found, even from a service)
 with notify-send, zenity or kdialog. A server with no desktop cannot ask anyone (aihub-1.23.0)."""
 if sys.platform=='win32': return True
 hub.receiver_gui_env()
 if not (os.environ.get('DISPLAY') or os.environ.get('WAYLAND_DISPLAY')): return False
 return any(shutil.which(t) for t in ('notify-send','zenity','kdialog'))

def close_note(hub,note_id):
 """Take a desktop notification down by the id notify-send -p printed (org.freedesktop.Notifications.CloseNotification), with whichever D-Bus
 tool is here (client aihub-1.33.0): notify-send has no way to take one down, and a critical one stays on a GNOME screen until it is."""
 note_id=str(note_id or '').strip()
 if not note_id.isdigit(): return False
 dest,path='org.freedesktop.Notifications','/org/freedesktop/Notifications'
 for argv in (['gdbus','call','--session','--dest',dest,'--object-path',path,'--method',dest+'.CloseNotification',note_id],
              ['busctl','--user','call',dest,path,dest,'CloseNotification','u',note_id],
              ['dbus-send','--session','--type=method_call','--dest='+dest,path,dest+'.CloseNotification','uint32:'+note_id]):
  if not shutil.which(argv[0]): continue
  with contextlib.suppress(OSError,subprocess.SubprocessError):
   if subprocess.run(argv,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=10).returncode==0: return True
 return False

def receiver_message(hub,text,question=False,still_waiting=None,wait=None,check=None):
 """YES/NO question or an error message, shown on the desktop. A question answers True (yes), False (no) or None (dismissed, timed out, withdrawn,
 or no way to ask here): only a real no stops the receiver asking again. A question comes down by itself after `wait` seconds (hub.QUESTION_WAIT)
 with no answer, and as soon as still_waiting() (checked every `check` seconds, hub.QUESTION_CHECK) says what it asks about no longer waits
 here (client aihub-1.33.0): the notification is closed or the dialog ended, so nothing is left on screen to answer."""
 wait=hub.QUESTION_WAIT if wait is None else wait; check=hub.QUESTION_CHECK if check is None else check
 def answered(ended):
  """'done' once ended(seconds) says the question closed, 'timeout' after `wait` seconds, 'withdrawn' as soon as still_waiting() says no
  (a failing check counts as still waiting)."""
  deadline=time.monotonic()+wait
  while True:
   left=deadline-time.monotonic()
   if left<=0: return 'timeout'
   if ended(min(check,left)): return 'done'
   if still_waiting is not None:
    try: waiting=still_waiting()
    except Exception: waiting=True
    if not waiting: return 'withdrawn'
 def exited(p):
  def ended(seconds):
   try: p.wait(timeout=seconds); return True
   except subprocess.TimeoutExpired: return False
  return ended
 def down(p,how):
  with contextlib.suppress(OSError,subprocess.SubprocessError):
   if p.poll() is None: p.kill()
   p.wait(timeout=5)
  hub.log('A question came down unanswered: '+('nobody answered it in time' if how=='timeout' else 'what it asked about no longer waits here'))
 if sys.platform=='win32':
  import ctypes
  flags=(0x00000004 | 0x00000020 if question else 0x00000010) | 0x00010000  # foreground
  if not question: return ctypes.windll.user32.MessageBoxW(None,text,'AI Hub handoff',flags)==6
  # The box runs in a thread of this helper, so that a question nobody answers, or one about a task that no longer waits, ends with the helper.
  box={}
  shown=threading.Thread(target=lambda:box.setdefault('yes',ctypes.windll.user32.MessageBoxW(None,text,'AI Hub handoff',flags)==6),daemon=True)
  shown.start()
  def ended(seconds):
   shown.join(seconds); return not shown.is_alive()
  return box.get('yes') if answered(ended)=='done' else None
 if not question:
  with contextlib.suppress(OSError,subprocess.SubprocessError):
   if shutil.which('notify-send'):
    subprocess.run(['notify-send','-a','AI Hub','-u','critical','--','AI Hub handoff',html.escape(text,quote=False)],capture_output=True,text=True,timeout=10,stdin=subprocess.DEVNULL)
  return False
 # A notification with an Open button where the notification service supports actions, else a dialog. "default" is what a click on the
 # notification itself does: mako (Omarchy, Sway) and others offer no buttons and act only on that one; GNOME and KDE show Open as well (aihub-1.23.0).
 # -p prints the notification's id first, so that it can be taken down; a notify-send too old for -p is asked again without it.
 safe_text=html.escape(text,quote=False)
 actions={'default':True,'open':True,'later':False}
 note=['-a','AI Hub','-u','critical','--wait','--action=default=Open','--action=open=Open','--action=later=Not now','--','AI Hub handoff',safe_text]
 if shutil.which('notify-send'):
  for with_id in (True,False):
   try: p=subprocess.Popen(['notify-send',*(['-p'] if with_id else []),*note],stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,text=True)
   except OSError: break
   lines=[]
   def read(out=p.stdout,into=lines):
    with contextlib.suppress(OSError,ValueError,TypeError):
     for line in out: into.append(line.strip())
   reader=threading.Thread(target=read,daemon=True); reader.start()
   how=answered(exited(p))
   if how!='done':
    if with_id: hub.close_note(next((x for x in lines if x.isdigit()),''))
    down(p,how); return None
   reader.join(5)
   if p.returncode==0:
    words=[x for x in lines if x]
    if with_id and words and words[0].isdigit(): words=words[1:]
    return actions.get(words[-1] if words else '')
  # an old notify-send without --action falls through to a dialog
 for argv in (['zenity','--question','--no-markup','--title=AI Hub handoff','--text='+text],['kdialog','--title','AI Hub handoff','--yesno',safe_text]):
  if not shutil.which(argv[0]): continue
  try: p=subprocess.Popen(argv,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
  except OSError: continue
  how=answered(exited(p))
  if how!='done': down(p,how); return None
  return p.returncode==0  # anything else is a no
 hub.log('No way to ask on this desktop (notify-send with actions, zenity or kdialog). Run: modelswitch.py pickup (a project) or aihub.py task list (a task)')
 return None

def alert_options(hub):
 options=getattr(hub,'agent_settings',hub.agent_config)().get('alerts') or {}
 return options if isinstance(options,dict) else {}

def receiver_notice(hub,text):
 """A plain desktop note that never blocks the polling loop: a detached helper on Windows (its message box waits for OK), a notification on Linux."""
 with contextlib.suppress(Exception):
  if sys.platform=='win32': hub.receiver_spawn(hub.receiver_argv('notice','--text',text))
  else: hub.receiver_gui_env(); hub.receiver_message(text)

def show_alerts(hub):
 """Show each hub alert (failed backup, low disk space, a silent home device, failed tasks) once on this computer. agent.json "alerts": {"mode": "off"} disables."""
 if hub.alert_options().get('mode','notify')=='off': return
 try: current=hub.api('alerts_pending',_retries=False,_timeout=20)
 except RuntimeError as e:
  if 'Unknown operation' in str(e): return  # older hub
  raise
 path=hub.CONFIG.with_name('alerts-seen.json')
 try: seen=set(hub.load(path))
 except (FileNotFoundError,ValueError,TypeError): seen=set()
 current=[a for a in current if isinstance(a,dict) and a.get('id') and a.get('text')]; ids={a['id'] for a in current}
 for a in current:
  if a['id'] not in seen: hub.log('hub alert: '+a['text']); hub.receiver_notice('AI Hub: '+a['text'])
 if ids!=seen: hub.save(path,sorted(ids))  # an alert that cleared and comes back is shown again
