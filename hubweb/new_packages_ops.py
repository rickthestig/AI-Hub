"""The operations of New packages (hub 1.272.0; hubstore/new_packages.py, static/js/new-packages.js, docs/new-packages.md).

ADMIN: the portal's. new_packages_get only reads (auditors and security admins too); a security admin may switch it in a project and say yes, as for the other checks before
going live. The switch for many projects and the two lists for every project are an owner's. No operation for a key and no MCP tool: an agent never says yes to a package."""
from hubstore import new_packages as np
from hubstore.admins import admin_name

def new_packages_get(project_id: str):
 """Admin (portal): whether new packages are looked at in this project, what was found lately, the yeses kept, and the two lists for every project."""
 return np.new_packages_get(project_id)
def new_packages_set(project_id: str,on: bool,mode: str='hold',days: int=3):
 """Admin (portal): switch the look at new packages on or off in a project. mode: hold (what is found waits for a yes) or say (it is only shown); days: how old a package must be."""
 return np.new_packages_set(project_id,on,mode,days)
def new_packages_everywhere(mode: str='hold',days: int=3):
 """Admin (portal), owners: switch it on in every project whose dependency checks are on. Answers how many."""
 return np.new_packages_everywhere(mode,days)
def new_packages_yes(project_id: str,look: str,_actor=None):
 """Admin (portal): say yes to what one look found (look: its id). It is remembered for the project, and what waited goes on."""
 np.np_yes(project_id,look,admin_name(_actor) if _actor else 'You (portal)'); return np.new_packages_get(project_id)
def new_packages_forget(project_id: str,ecosystem: str,name: str,what: str=''):
 """Admin (portal): take a kept yes back; the package is looked at again when it is new again."""
 return np.new_packages_forget(project_id,ecosystem,name,what)
def new_packages_names_set(kind: str,names: list):
 """Admin (portal), owners: set one of the lists for every project: fine (always fine) or private (never asked about)."""
 return np.new_packages_names_set(kind,names)
ADMIN={f.__name__:f for f in (new_packages_get,new_packages_set,new_packages_everywhere,new_packages_yes,new_packages_forget,new_packages_names_set)}
UNAUDITED=('new_packages_get',)
