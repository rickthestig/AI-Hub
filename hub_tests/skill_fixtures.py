"""Sample skills and a sample git repository shared by the skill tests."""
from hub_tests.fixtures import *  # noqa: F401,F403  (the shared namespace test_hub.py used to have)

SKILL_MD='---\nname: %s\ndescription: %s\n---\n# Body\nUse the helper.\n'
def skill_files(name,desc='Turns widgets into gadgets. Use when asked to gadgetize.',extra=None): return {'SKILL.md':SKILL_MD%(name,desc),**(extra or {})}
import io, tarfile, gzip, urllib.error
def make_tar(entries, comment=None):
 """entries: {path: str|bytes|('symlink', target)} under a top-level folder 'repo-main/'."""
 buf=io.BytesIO()
 with tarfile.open(fileobj=buf,mode='w:gz',format=tarfile.PAX_FORMAT,pax_headers={'comment':comment} if comment else None) as tf:
  for path,body in entries.items():
   if isinstance(body,tuple): ti=tarfile.TarInfo(path); ti.type=tarfile.SYMTYPE; ti.linkname=body[1]; tf.addfile(ti); continue
   data=body.encode() if isinstance(body,str) else body; ti=tarfile.TarInfo(path); ti.size=len(data); tf.addfile(ti,io.BytesIO(data))
 return buf.getvalue()
REPO={'repo-main/README.md':'# repo','repo-main/skills/alpha/SKILL.md':SKILL_MD%('alpha','Alpha does alpha things. Use for alpha.'),'repo-main/skills/alpha/run.py':'print(1)\n',
 'repo-main/skills/alpha/blob.bin':b'\xff\xfe\x00\x01','repo-main/skills/alpha/link':('symlink','/etc/passwd'),'repo-main/skills/alpha/nested/SKILL.md':SKILL_MD%('inner','Inner skill nested in alpha.'),
 'repo-main/skills/alpha/nested/x.md':'inner file','repo-main/skills/beta/SKILL.md':SKILL_MD%('beta','Beta does beta things.'),'repo-main/skills/bad/SKILL.md':'no frontmatter',
 'repo-main/../escape/SKILL.md':SKILL_MD%('escape','Never imported.'),'repo-main/.git/SKILL.md':SKILL_MD%('gitdir','Never imported.'),'repo-main/other/SKILL.md':SKILL_MD%('other','Outside the chosen folder.')}
COMMIT='a'*40
