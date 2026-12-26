"""The operations of Experiments (hub 1.324.0; hubstore/experiments.py, static/js/experiments.js, docs/experiments.md).

ADMIN, owners only (no narrower admin role has them, deny by default). An experiment belongs to the project, so every owner sees it; it runs on the computers
and plans of the one who starts it (_actor says who), and only they can go on with it. Reading and checking a plan are not audited; saving, starting, stopping,
adding runs and deleting are, without the words of a plan. None is for a key: an agent can't start one."""
import base64
from hubstore import experiment_results as er, experiment_runs as ex, experiments as xp

def _of(_actor): return (_actor or {}).get('user') or ''
def experiment_list(project_id: str,_actor=None):
 """Admin (portal), owners: the experiments of a project, newest first, and what a new one could use now."""
 return dict(xp.xp_choices(_of(_actor),project_id),experiments=er.xp_heads(project_id))
def experiment_check(project_id: str,plan: dict,_actor=None):
 """Admin (portal), owners: what this plan would run, how many runs, and what they may cost. Saves and sends nothing."""
 return xp.xp_check(_of(_actor),project_id,plan)
def experiment_save(project_id: str,plan: dict,id: str='',_actor=None):
 """Admin (portal), owners: keep a draft (id: change that one). Returns {id}."""
 return dict(id=xp.xp_save(_of(_actor),project_id,plan,id))
def experiment_start(id: str,one: bool=False,_actor=None):
 """Admin (portal), owners: fix the plan and start. one: a single run first, then it waits."""
 ex.xp_start(_of(_actor),id,one is True); return er.xp_view(_of(_actor),id)
def experiment_get(id: str,_actor=None):
 """Admin (portal), owners: an experiment, where it stands and what its runs say."""
 return er.xp_view(_of(_actor),id)
def experiment_run_get(id: str,run: str,_actor=None):
 """Admin (portal), owners: one run whole, with what it printed or answered."""
 return er.xp_trial(id,run)
def experiment_stop(id: str,_actor=None):
 """Admin (portal), owners: send nothing more and call back what is out. What is done stays."""
 ex.xp_stop(id); return er.xp_view(_of(_actor),id)
def experiment_go_on(id: str,limits: dict | None=None,again: bool=False,_actor=None):
 """Admin (portal), owners: go on. limits: new ones ({usd, hours, no_usd}); again: also try once more what ended without a result."""
 ex.xp_go_on(_of(_actor),id,limits,again is True); return er.xp_view(_of(_actor),id)
def experiment_more(id: str,repeats: int,_actor=None):
 """Admin (portal), owners: add so many runs of every combination. The log says when results could be seen before."""
 ex.xp_more(_of(_actor),id,repeats); return er.xp_view(_of(_actor),id)
def experiment_copy(id: str,_actor=None):
 """Admin (portal), owners: a new draft with the same plan. Returns {id}."""
 return dict(id=xp.xp_copy(_of(_actor),id))
def experiment_remove(id: str,_actor=None):
 """Admin (portal), owners: delete an experiment with its runs."""
 ex.xp_remove(id); return dict(removed=True)
def experiment_export(id: str,_actor=None):
 """Admin (portal), owners: the tables, the figure and the raw data as a ZIP: {name, content_base64}."""
 name,data=er.xp_zip(_of(_actor),id); return dict(name=name,content_base64=base64.b64encode(data).decode())
ADMIN={f.__name__:f for f in (experiment_list,experiment_check,experiment_save,experiment_start,experiment_get,experiment_run_get,experiment_stop,experiment_go_on,experiment_more,experiment_copy,experiment_remove,experiment_export)}
UNAUDITED=('experiment_list','experiment_check','experiment_get','experiment_run_get')
