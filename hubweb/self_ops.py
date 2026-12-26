"""The operations of Runs by itself (hub 1.276.0; hubstore/self_runs.py, static/js/self-runs.js, docs/runs-by-itself.md): the portal's alone. Owners read all of it, security
admins and auditors the parts their role reads elsewhere. Making a flow and the two switches are owners', like routines and flows. No key and no MCP tool."""
from hubstore import self_runs as sr

def self_runs(project_id: str='',_actor=None):
 """Admin (portal): everything that runs by itself in a project, or in the whole hub: flows, routines, rules, addresses from outside, scheduled tests, dependency checks, README
 refresh, work from Git and repeating board work, each with on or off, what starts it, its last run, the next one and the operations that switch or run it; holds: what
 holds all of it back now. Changes nothing."""
 return sr.self_runs_of(_actor,project_id)
def flow_new(project_id: str,name: str,steps: list):
 """Admin (portal), owners: a new flow for a project, by its name and steps (as recipe_flow_set takes them). The routine it belongs to is made with it. It runs when you press Run now,
 until you say when it starts by itself."""
 return sr.flow_new_of(project_id,name,steps)
def self_routine_switch(id: str,on: bool):
 """Admin (portal), owners: turn a routine on or off, with everything else as it is now."""
 return sr.self_routine_switch_of(id,on)
def self_flow_switch(id: str,on: bool,_actor=None):
 """Admin (portal), owners: let a flow start by itself again as it was set, or stop that."""
 return sr.self_flow_switch_of(id,on,_actor)
ADMIN={f.__name__:f for f in (self_runs,flow_new,self_routine_switch,self_flow_switch)}
UNAUDITED=('self_runs',)
