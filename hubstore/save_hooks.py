"""One place in the save path for every teamwork check and after-save step (docs/design-teamwork.md, "Save checks and save hooks").

hubstore/revisions._commit, which every way of saving goes through (checkpoint, patch_files, restore_revision), calls both lists:
- register_check(fn): fn(c, project_id, base_manifest, new_manifest, holder, settings) runs before the revision is written, inside the save's
  transaction. It returns a list of warnings (or nothing), or raises Refused to stop the save. Locks (subtask 2) register here.
- register_after(fn): fn(c, project_id, revision, old_manifest, new_manifest, holder) runs in the same transaction right after the revision is
  written. File versions (subtask 1, hubstore/file_versions.py), section re-anchoring (2) and closing intents (3) register here.
A module registers when it is imported; store.py imports them all. A save's answer gains `warnings` when a check warned, and whatever a
warning's `details` carry (answer_details: the secret checks add `secrets`).
APPROVED (hub 1.93.0) names the project whose proposed change someone just approved while it lands (hubstore/proposals.py): the review check
and the removal guard let that one save through, because a person saw it, removals included; every other check still runs."""

import contextvars
APPROVED=contextvars.ContextVar('approved_change',default='')   # hub 1.93.0: the project whose reviewed change is landing now (hubstore/proposals.py)

class Refused(ValueError):
 """A save (or merge) refused, with structured `details` for the caller. A ValueError, so the server answers it like any other refused save
 (409 when the message starts with "Conflict:") and adds `details` to the JSON answer."""
 def __init__(self,message,details=None):
  super().__init__(message); self.details=details or {}
CHECKS=[]; AFTER=[]
def register_check(fn):
 if fn not in CHECKS: CHECKS.append(fn)
 return fn
def register_after(fn):
 if fn not in AFTER: AFTER.append(fn)
 return fn
def run_checks(c,project_id,base_manifest,new_manifest,holder,settings):
 """Every registered check, in order. Returns their warnings (strings); a Refused from any of them stops the save."""
 warnings=[]
 for fn in CHECKS:
  got=fn(c,project_id,base_manifest,new_manifest,holder,settings)
  if isinstance(got,str): got=[got]
  warnings+=[w for w in got or () if w]
 return warnings
def answer_details(warnings):
 """What a save's answer gains from its checks: `warnings` (plain text) and, merged, the `details` a check's warning carries (the secret
 checks' `secrets`, hubstore/secret_checks.py). Empty when nothing warned."""
 if not warnings: return {}
 out={'warnings':[str(w) for w in warnings]}
 for w in warnings:
  for k,v in (getattr(w,'details',None) or {}).items():
   if k!='warnings': out[k]=out.get(k,[])+list(v) if isinstance(v,list) else v
 return out
def run_after(c,project_id,revision,old_manifest,new_manifest,holder):
 for fn in AFTER: fn(c,project_id,revision,old_manifest,new_manifest,holder)
# hub 1.96.0 (the clash screen, hubstore/clashes.py): a save with merge=true refused on clashing lines carries what it meant to save in its
# Refused's `keep` (never in the answer). After the save's transaction has ended, patch_files and checkpoint pass it to kept_clash, which lets a
# registered keeper store it for a person to settle and returns the refusal to raise (the same, with the kept clash named, or unchanged).
KEEPERS=[]
def register_keeper(fn):
 if fn not in KEEPERS: KEEPERS.append(fn)
 return fn
def kept_clash(err):
 keep=getattr(err,'keep',None)
 if not keep: return err
 for fn in KEEPERS:
  try: got=fn(err,keep)
  except Exception: got=None   # keeping is a courtesy: the save is refused either way
  if got is not None: return got
 return err
