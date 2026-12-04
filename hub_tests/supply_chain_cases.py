"""Hub 1.57.0: the security overview (docs/security-overview.md) and the release workflow that publishes signed images with SBOMs
(.github/workflows/release.yml of a package; release/template/.github/workflows/ in the hub's source).

The overview's links must resolve, so it cannot point at code that moved; the workflow must run only for published releases, test first, sign
by digest and keep expressions out of shell scripts. Read-only: these tests only read source files. They work in the hub's source, where the
package's root files are in release/template, and in a package, where they are at the root."""
import re
import unittest
from pathlib import Path

from hub_tests.package_cases import BUILD, build_script

__all__=['SecurityOverviewTests','ReleaseWorkflowTests']
ROOT=Path(__file__).resolve().parents[1]
TEMPLATE=ROOT/'release/template'
OVERVIEW=ROOT/'docs/security-overview.md'
ACTION_OWNERS=('actions/','docker/','sigstore/','anchore/')   # the publishers whose actions the workflows may use

def package_file(name):
    """A file as a package carries it: release/template's copy, which the build lays over the hub's root, or else the root's."""
    for path in (TEMPLATE/name,ROOT/name):
        if path.is_file(): return path
    return None

def workflow(name): return package_file('.github/workflows/'+name)

def run_scripts(text):
    """The shell scripts of a workflow's run: steps, one string each."""
    scripts=[];lines=text.split('\n');i=0
    while i<len(lines):
        m=re.match(r'^(\s*)(- )?run:\s*(.*)$',lines[i])
        if not m: i+=1;continue
        key=len(m.group(1))+len(m.group(2) or '');value=m.group(3).strip();i+=1   # the column the run: key starts at
        if value in ('|','>','|-','>-'):
            body=[]
            while i<len(lines) and (not lines[i].strip() or len(lines[i])-len(lines[i].lstrip())>key):
                body.append(lines[i]);i+=1
            scripts.append('\n'.join(body))
        else: scripts.append(value)
    return scripts

class SecurityOverviewTests(unittest.TestCase):
    def test_every_link_in_the_overview_resolves(self):
        text=OVERVIEW.read_text(encoding='utf-8')
        links=[l for l in re.findall(r'\]\(([^)#\s]+)\)',text) if not l.startswith(('http:','https:','mailto:'))]
        self.assertGreater(len(links),20)
        for link in links:
            self.assertTrue(link.startswith('../'),link)   # docs/ links reach the package's root
            self.assertIsNotNone(package_file(link[3:]),f'docs/security-overview.md links {link}, which a package does not carry')

    def test_the_overview_links_the_license_files_and_the_release_workflow(self):
        text=OVERVIEW.read_text(encoding='utf-8')
        for name in ('../LICENSE','../NOTICE.md','../SECURITY.md','../.github/workflows/release.yml'): self.assertIn(f']({name})',text)
        self.assertIn('## Known gaps',text);self.assertIn('cosign verify',text)

    def test_the_readme_security_section_links_the_overview(self):
        readme=package_file('README.md').read_text(encoding='utf-8')
        section=readme[readme.index('## Security'):]
        section=section[:section.index('\n## ',1)]
        self.assertIn('](docs/security-overview.md)',section)

    @unittest.skipUnless(BUILD.is_file(),'a package does not ship its build script')
    def test_the_build_ships_the_overview(self):
        self.assertIn('docs/security-overview.md',build_script().FILES)

class ReleaseWorkflowTests(unittest.TestCase):
    def setUp(self):
        self.path=workflow('release.yml');self.assertIsNotNone(self.path,'release.yml is missing')
        self.text=self.path.read_text(encoding='utf-8')

    def test_it_runs_for_published_releases_only(self):
        on=self.text[self.text.index('\non:'):self.text.index('\npermissions:')]
        self.assertIn('release:',on);self.assertIn('types: [published]',on)
        for trigger in ('pull_request','push:','workflow_run','issue_comment','workflow_dispatch'): self.assertNotIn(trigger,on)

    def test_the_tests_run_first(self):
        self.assertIn('uses: ./.github/workflows/tests.yml',self.text);self.assertIn('needs: tests',self.text)
        self.assertIn('workflow_call:',workflow('tests.yml').read_text(encoding='utf-8'))

    def test_only_the_image_job_may_write(self):
        top=self.text[self.text.index('\npermissions:'):self.text.index('\nconcurrency:')]
        self.assertEqual(re.findall(r'^\s+(\S+): (\w+)',top,re.M),[('contents','read')])
        image=self.text[self.text.index('\n  image:'):]
        for grant in ('contents: write','packages: write','id-token: write'): self.assertIn(grant,image)

    def test_it_signs_the_image_by_digest_and_publishes_signed_sboms(self):
        for part in ('cosign sign --yes "${IMAGE}@${DIGEST}"','cosign attest --yes --type spdxjson','cosign sign-blob --yes --bundle',
                     'format: spdx-json','format: cyclonedx-json','sbom: true','provenance: mode=max','gh release upload'):
            self.assertIn(part,self.text)

    def test_actions_come_from_known_publishers_at_a_version(self):
        for name in ('release.yml','tests.yml'):
            for uses in re.findall(r'uses:\s*(\S+)',workflow(name).read_text(encoding='utf-8')):
                if uses.startswith('./.github/workflows/'): continue
                self.assertTrue(uses.startswith(ACTION_OWNERS),f'{name} uses {uses}')
                self.assertRegex(uses,r'@v\d+$|@[0-9a-f]{40}$')

    def test_shell_scripts_take_values_from_the_environment(self):
        scripts=run_scripts(self.text)
        self.assertGreaterEqual(len(scripts),5)
        for script in scripts: self.assertNotIn('${{',script,'expressions go through env: so a value cannot change the script')
