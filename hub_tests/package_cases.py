"""What a downloaded copy carries (release/build_package.py): every file the portal pages load is shipped, and the Server monitor link,
which points at /fleet/ on the original installation only, is taken out. Links are read the way a browser resolves them: index.html (and
/classic, made from it) is served at the hub's root, and a page it links resolves its own links from its own folder.
Read-only: these tests only read source files. A package does not ship release/, so there the build-script tests are skipped."""
import hashlib
import importlib.util
import re
import unittest
from pathlib import Path

__all__=['PackageFilesTests']
ROOT=Path(__file__).resolve().parents[1]
BUILD=ROOT/'release/build_package.py'
PAGES=('static/index.html','static/me.html')   # served at the hub's root (/ and /me), so their links resolve from ROOT; /classic is the same page without look.js
FILE_TYPES=('.html','.js','.css','.png','.svg','.webp','.ico','.json','.py','.md')   # links to these are files; anything else is a route or a folder
LEGAL=('LICENSE','NOTICE.md','SECURITY.md')   # every build ships them from release/template; a package carries them at its root
AGPL_SHA256='8486a10c4393cee1c25392769ddd3b2d6c242d6ec7928e1414efff7dfb2f07ef'   # the GNU AGPL v3 text exactly as the FSF publishes it (gnu.org/licenses/agpl-3.0.txt), so GitHub recognises the license
# Routes a page links that serve a file from static/ (hubweb/oauth_page.ASSETS reads them at start): since 1.50.0 every page takes the tab
# icon from oauth/assets/, which answers with the owner's own icon when they set one and with these files otherwise.
ROUTED={'oauth/assets/'+name:'static/'+name for name in ('favicon.svg','favicon-32.png','apple-touch-icon.png')}

def linked_files(page,base,seen=None):
    """Repository paths of the local files a page links, following the pages it links."""
    seen=set() if seen is None else seen
    for ref in re.findall(r'(?:src|href)="([^"#?]+)',(ROOT/page).read_text(encoding='utf-8')):
        if ref.startswith(('/','http:','https:','data:','mailto:')) or Path(ref).suffix.lower() not in FILE_TYPES: continue
        path=(base/ref).resolve(); rel=path.relative_to(ROOT).as_posix()   # a link out of the hub's folder fails here
        if rel in ROUTED: rel=ROUTED[rel]; path=ROOT/rel
        if rel in seen: continue
        seen.add(rel)
        if rel.endswith('.html') and path.is_file(): linked_files(rel,path.parent,seen)
    return seen

def legal_file(name):
    """LICENSE, NOTICE.md or SECURITY.md: in release/template in the hub's source, at the root of a package."""
    for path in (ROOT/'release/template'/name,ROOT/name):
        if path.is_file(): return path
    return None

def build_script():
    spec=importlib.util.spec_from_file_location('build_package_under_test',BUILD)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    return module

class PackageFilesTests(unittest.TestCase):
    def test_every_file_the_portal_pages_load_exists(self):
        for page in PAGES:
            found=linked_files(page,ROOT)
            if page=='static/index.html': self.assertIn('static/login-setup.js',found,page)   # the Sign-in and passkeys page's own links were followed
            for rel in sorted(found): self.assertTrue((ROOT/rel).is_file(),f'{page} links {rel}, which is missing')

    def test_recovery_line_names_no_installs_container(self):
        text=(ROOT/'static/login-setup.html').read_text(encoding='utf-8')
        self.assertIn('python -m hubweb.recover',text);self.assertNotIn('docker exec ai-hub ',text)   # container names differ per install

    @unittest.skipUnless(BUILD.is_file(),'a package does not ship its build script')
    def test_the_package_ships_every_file_the_portal_pages_load(self):
        files=set(build_script().FILES)
        for page in PAGES:
            self.assertIn(page,files)
            self.assertEqual(sorted(linked_files(page,ROOT)-files),[],f'{page} links files release/build_package.py leaves out (add them to FILES)')

    @unittest.skipUnless(BUILD.is_file(),'a package does not ship its build script')
    def test_the_package_drops_the_server_monitor_link(self):
        portal_page=build_script().portal_page
        for page in PAGES:
            text=(ROOT/page).read_text(encoding='utf-8');out=portal_page(text)
            self.assertNotIn('href="/fleet/"',out,page)
            self.assertEqual(out.count('<a '),text.count('<a ')-text.count('href="/fleet/"'),page)   # only that link goes
        self.assertEqual(portal_page('<nav>\n<a href="/fleet/" class="nav"><span>Monitor</span></a>\n<a href="#x">X</a></nav>'),'<nav>\n<a href="#x">X</a></nav>')
        self.assertEqual(portal_page('<nav><a href="#x">X</a></nav>'),'<nav><a href="#x">X</a></nav>')   # nothing to take out is fine

    def test_the_license_notice_and_security_policy_ship(self):
        for name in LEGAL: self.assertIsNotNone(legal_file(name),f'{name} is missing (release/template/{name} in the source)')
        notice=legal_file('NOTICE.md').read_text(encoding='utf-8')
        self.assertIn('GNU Affero General Public License, version 3 only',notice);self.assertIn('commercial license',notice)   # dual licensing: AGPL, or a paid license
        self.assertIn('Report a vulnerability',legal_file('SECURITY.md').read_text(encoding='utf-8'))   # reports go through the GitHub Security tab

    def test_the_license_is_the_unchanged_agpl_text(self):
        text=legal_file('LICENSE').read_text(encoding='utf-8').replace('\r\n','\n')
        self.assertTrue(text.lstrip().startswith('GNU AFFERO GENERAL PUBLIC LICENSE\n                       Version 3, 19 November 2007\n'),text[:80])
        self.assertEqual(hashlib.sha256(text.encode('utf-8')).hexdigest(),AGPL_SHA256,'LICENSE must stay the AGPL v3 text unchanged; put copyright and licensing notes in NOTICE.md')

    @unittest.skipUnless(BUILD.is_file(),'a package does not ship its build script')
    def test_the_build_ships_the_license_files(self):
        self.assertEqual(tuple(build_script().LEGAL),LEGAL)
