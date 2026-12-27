"""The operations of Say what you want to make (hub 1.331.0; hubstore/first_plans.py, static/js/first-plan.js, docs/say-what-you-want.md).

ADMIN, owners only (no narrower admin role has them, deny by default): the hub's own account and each co-owner with ideas of their own (_actor says whose). Reading
is not audited; having a plan written, stopping, throwing away and making it are (never the words). None is for a key: an agent can't start a project this way."""
from hubstore import first_plans as fp

def _of(_actor): return (_actor or {}).get('user') or ''
def first_plan_look(_actor=None):
 """Admin (portal), owners: the questions, who could write a plan now, and the idea you left halfway."""
 return fp.first_plan_look(_of(_actor))
def first_plan_write(answers: dict,writer: dict,id: str='',_actor=None):
 """Admin (portal), owners: have one writer ({computer, agent, model}, from first_plan_look) make a plan from your answers ({what, kind, whom, done}). Makes nothing else."""
 return fp.first_plan_write(_of(_actor),answers,writer,id)
def first_plan_plain(answers: dict,id: str='',_actor=None):
 """Admin (portal), owners: a plan from your answers with no model. Makes nothing else."""
 return fp.first_plan_plain(_of(_actor),answers,id)
def first_plan_get(id: str,_actor=None):
 """Admin (portal), owners: an idea of yours and its plan."""
 return fp.first_plan_get(_of(_actor),id)
def first_plan_stop(id: str,_actor=None):
 """Admin (portal), owners: stop the plan that is being written."""
 return fp.first_plan_stop(_of(_actor),id)
def first_plan_forget(id: str,_actor=None):
 """Admin (portal), owners: throw an idea of yours away. A project made of it stays."""
 return fp.first_plan_forget(_of(_actor),id)
def first_plan_make(id: str,name: str,goal: str,steps: list,usd: float,start: bool,_actor=None):
 """Admin (portal), owners: make the project, its first files and one board item with these steps ([{title, detail, check}]). usd: about how many US dollars all of
 it may use before it stops and asks you. start: whether agents may begin now; false leaves it paused."""
 return fp.first_plan_make(_of(_actor),id,name,goal,steps,usd,start)
def first_plan_after(id: str,_actor=None):
 """Admin (portal), owners: what came of it so far, and why nobody would take work now."""
 return fp.first_plan_after(_of(_actor),id)
ADMIN={f.__name__:f for f in (first_plan_look,first_plan_write,first_plan_plain,first_plan_get,first_plan_stop,first_plan_forget,first_plan_make,first_plan_after)}
UNAUDITED=('first_plan_look','first_plan_get','first_plan_after')
