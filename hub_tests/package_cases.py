"""What a downloaded copy carries (release/build_package.py): every file the portal pages load is shipped, and the Server monitor link,
which points at /fleet/ on the original installation only, is taken out. Links are read the way a browser resolves them: index.html and
classic.html are served at the hub's root, and a page they link resolves its own links from its own folder.
Read-only: these tests only read source files. A package does not ship release/, so there the build-script tests are skipped."""
import importlib.util
import re
import unittest
from pathlib import Path

__all__=['PackageFilesTests']
ROOT=Path(__file__).resolve().parents[1]
BUILD=ROOT/'release/build_package.py'
PAGES=('static/index.html','static/classic.html')   # served at the hub's root, so their links resolve from ROOT
FILE_TYPES=('.html','.js','.css','.png','.svg','.webp','.ico','.json','.py','.md')   # links to these are files; anything else is a route or a folder

def linked_files(page,base,seen=None):
    """Repository paths of the local files a page links, following the pages it links."""
    seen=set() if seen is None else seen
    for ref in re.findall(r'(?:src|href)="([^"#?]+)',(ROOT/page).read_text(encoding='utf-8')):
        if ref.startswith(('/','http:','https:','data:','mailto:')) or Path(ref).suffix.lower() not in FILE_TYPES: continue
        path=(base/ref).resolve(); rel=path.relative_to(ROOT).as_posix()   # a link out of the hub's folder fails here
        if rel in seen: continue
        seen.add(rel)
        if rel.endswith('.html') and path.is_file(): linked_files(rel,path.parent,seen)
    return seen

def build_script():
    spec=importlib.util.spec_from_file_location('build_package_under_test',BUILD)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    return module

class PackageFilesTests(unittest.TestCase):
    def test_every_file_the_portal_pages_load_exists(self):
        for page in PAGES:
            found=linked_files(page,ROOT)
            self.assertIn('static/login-setup.js',found,page)   # the Sign-in and passkeys page's own links were followed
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
