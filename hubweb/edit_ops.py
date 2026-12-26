"""The portal editor's own read (hub 1.304.0; static/js/editor-tools.js, docs/file-editor.md).

OPS, with the rights of read_file: where somebody else changed the same lines as the person at the editor, file_edit_regions cuts the file into what is settled
and the places a person has to choose. It uses merge_regions, the code of the clash screen, so what it calls a clash is what the save refuses. It changes and
keeps nothing; the text that comes back is saved by patch_files on the revision named here, under every rule of a save."""
from hubstore.db import connect
from hubstore.file_edit import EDIT_MAX
from hubstore.formats import clean_path
from hubstore.lookups import project
from hubstore.revisions import _manifest, _stored_text
from hubstore.textpatch import merge_regions

def file_edit_regions(project_id: str,path: str,base_revision: int,text: str):
 """Portal editor: text was written on top of base_revision of a file that others changed since. Answers revision and hash (the latest), latest (its text) and
 pieces in file order: {same} (settled), or {clash: [first, last] lines of the base, base, mine, theirs}. deleted: the file is not there any more. pieces is
 null when the file repeats itself too much to be cut into places."""
 path=clean_path(path)
 if isinstance(base_revision,bool) or not isinstance(base_revision,int): raise ValueError('Integer base_revision required')
 if not isinstance(text,str) or len(text)>EDIT_MAX: raise ValueError(f'text is the file as text, at most {EDIT_MAX} characters')
 with connect() as c:
  p=project(c,project_id); rev=p['revision']; base=_manifest(c,project_id,base_revision); now=_manifest(c,project_id,rev)
  if path not in now: return dict(project_id=project_id,path=path,revision=rev,deleted=True)
  old,cur=_stored_text(c,base.get(path)),_stored_text(c,now[path])
 if old is None or cur is None: raise ValueError('This is not a text file any more')
 if len(cur)>EDIT_MAX: raise ValueError('The file has grown too large to edit here')
 pieces=merge_regions(old,cur,text)
 if pieces is not None: pieces=[p if 'same' in p else dict(clash=p['clash'],base=p['base'],theirs=p['ours'],mine=p['theirs']) for p in pieces]
 return dict(project_id=project_id,path=path,revision=rev,hash=now[path],latest=cur,pieces=pieces)

OPS={'file_edit_regions':file_edit_regions}
