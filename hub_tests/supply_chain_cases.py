"""Hub 1.57.0: the security overview (docs/security-overview.md) and the release workflow that publishes signed images with SBOMs
(.github/workflows/release.yml of a package; release/template/.github/workflows/ in the hub's source). Since the build-and-release change, a
push to main is tested and built, and released when server.py's VERSION has no release yet (.github/workflows/build-and-release.yml).

The overview's links must resolve, so it cannot point at code that moved; the workflows must test first, release a version only once, sign by
digest and keep expressions out of shell scripts. Read-only: these tests only read source files. They work in the hub's source, where the
package's root files are in release/template, and in a package, where they are at the root."""
import re
import unittest
from pathlib import Path

from hub_tests.package_cases import BUILD, build_script

__all__=['SecurityOverviewTests','ReleaseWorkflowTests','BuildAndReleaseWorkflowTests']
ROOT=Path(__file__).resolve().parents[1]
TEMPLATE=ROOT/'release/template'
OVERVIEW=ROOT/'docs/security-overview.md'
ACTION_OWNERS=('actions/','docker/','sigstore/','anchore/','github/codeql-action/','pypa/gh-action-pip-audit@')   # the publishers whose actions the workflows may use
WORKFLOWS=('build-and-release.yml','release.yml','tests.yml','desktop.yml','security-scan.yml')   # desktop.yml: hub 1.111.0's desktop apps; security-scan.yml: 1.282.0

def package_file(name):
    """A file as a package carries it: release/template's copy, which the build lays over the hub's root, or else the root's."""
    for path in (TEMPLATE/name,ROOT/name):
        if path.is_file(): return path
    return None

def workflow(name): return package_file('.github/workflows/'+name)

def triggers(text):
    """The on: block of a workflow."""
    return text[text.index('\non:'):text.index('\npermissions:')]

def job(text,name):
    """One job of a workflow, from its name to the next job."""
    start=text.index(f'\n  {name}:');end=re.search(r'\n  [\w-]+:\n',text[start+1:])
    return text[start:start+1+end.start()] if end else text[start:]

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

    def test_the_overview_links_the_license_files_and_the_release_workflows(self):
        text=OVERVIEW.read_text(encoding='utf-8')
        for name in ('../LICENSE','../NOTICE.md','../SECURITY.md','../.github/workflows/release.yml','../.github/workflows/build-and-release.yml'):
            self.assertIn(f']({name})',text)
        self.assertIn('## Known gaps',text);self.assertIn('cosign verify',text)

    def test_the_verify_commands_accept_both_ways_a_release_is_signed(self):
        """A release published by hand is signed from its tag; one released by build-and-release.yml from main, through release.yml."""
        text=OVERVIEW.read_text(encoding='utf-8')
        section=text[text.index('## Release integrity'):]
        self.assertEqual(section.count("release.yml@refs/(tags/.+|heads/main)$'"),2)
        self.assertNotIn("release.yml@refs/tags/'",section)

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

    def test_it_runs_for_published_releases_and_when_build_and_release_calls_it(self):
        on=triggers(self.text)
        self.assertIn('release:',on);self.assertIn('types: [published]',on)
        self.assertIn('workflow_call:',on);self.assertIn('tag:',on);self.assertIn('tested:',on)
        for trigger in ('pull_request','push:','workflow_run','issue_comment','workflow_dispatch'): self.assertNotIn(trigger,on)

    def test_the_tests_run_first(self):
        self.assertIn('uses: ./.github/workflows/tests.yml',self.text);self.assertIn('needs: tests',self.text)
        self.assertIn('workflow_call:',workflow('tests.yml').read_text(encoding='utf-8'))
        self.assertIn('if: ${{ !inputs.tested }}',job(self.text,'tests'))   # skipped only when the caller says it ran them
        image=job(self.text,'image')
        self.assertIn("needs.tests.result == 'success' || (needs.tests.result == 'skipped' && inputs.tested)",image)

    def test_only_the_image_job_may_write(self):
        top=self.text[self.text.index('\npermissions:'):self.text.index('\nconcurrency:')]
        self.assertEqual(re.findall(r'^\s+(\S+): (\w+)',top,re.M),[('contents','read')])
        image=job(self.text,'image')
        for grant in ('contents: write','packages: write','id-token: write'): self.assertIn(grant,image)

    def test_it_signs_the_image_by_digest_and_publishes_signed_sboms(self):
        for part in ('cosign sign --yes "${IMAGE}@${DIGEST}"','cosign attest --yes --type spdxjson','cosign sign-blob --yes --bundle',
                     'format: spdx-json','format: cyclonedx-json','sbom: true','provenance: mode=max','gh release upload'):
            self.assertIn(part,self.text)

    def test_the_sboms_go_to_the_release_or_to_build_and_release(self):
        self.assertIn("if: github.event_name == 'release'",self.text)   # a release published by hand gets them now
        self.assertIn("if: github.event_name != 'release'",self.text)   # build-and-release.yml publishes them with its release
        self.assertIn('name: sboms-${{ env.TAG }}',self.text)

    def test_the_image_is_tagged_with_the_version_on_a_push_too(self):
        """A push to main carries no Git tag, so the version tags must come from the tag input, not from the event."""
        self.assertIn('TAG: ${{ inputs.tag || github.event.release.tag_name }}',self.text)
        for tag in ('type=semver,pattern={{version}},value=${{ env.TAG }}','type=semver,pattern={{major}}.{{minor}},value=${{ env.TAG }}'):
            self.assertIn(tag,self.text)
        self.assertNotIn('type=ref,event=tag',self.text)

    def test_registry_writes_are_tried_again(self):   # ghcr.io refused 1.58.0's first signature write with a 403 a minute after the push
        for part in ('retry cosign sign --yes','retry cosign attest --yes'): self.assertIn(part,self.text)
        self.assertIn('retry() {',self.text)

    def test_actions_come_from_known_publishers_at_a_version(self):
        for name in WORKFLOWS:
            for uses in re.findall(r'uses:\s*(\S+)',workflow(name).read_text(encoding='utf-8')):
                if uses.startswith('./.github/workflows/'): continue
                self.assertTrue(uses.startswith(ACTION_OWNERS),f'{name} uses {uses}')
                self.assertRegex(uses,r'@[0-9a-f]{40}$',f'{name}: name an outside action by its commit, which nobody can move, with the version beside it (hub 1.282.0)')

    def test_the_version_stands_beside_each_commit_and_one_action_has_one_commit(self):
        seen={}
        for name in WORKFLOWS:
            for action,sha,version in re.findall(r'uses: ([\w-]+/[\w-]+)(?:/[\w/-]+)?@([0-9a-f]{40})([^\n]*)',workflow(name).read_text(encoding='utf-8')):
                self.assertRegex(version,r'^   # v\d+\.\d+\.\d+',f'{name}: {action}')
                self.assertEqual(seen.setdefault(action,sha),sha,f'{name}: {action}')
        self.assertGreater(len(seen),12)

    def test_the_scan_holds_up_no_release_and_writes_only_findings(self):
        text=workflow('security-scan.yml').read_text(encoding='utf-8'); on=triggers(text)
        for trigger in ('push:','schedule:','workflow_dispatch:'): self.assertIn(trigger,on)
        for trigger in ('pull_request','workflow_run','workflow_call'): self.assertNotIn(trigger,on)
        self.assertEqual(set(re.findall(r'([\w-]+): write',text)),{'security-events'})
        self.assertNotIn('secrets.',text); self.assertEqual(text.count('persist-credentials: false'),3)
        for name in ('release.yml','build-and-release.yml'): self.assertNotIn('security-scan',workflow(name).read_text(encoding='utf-8'))

    def test_shell_scripts_take_values_from_the_environment(self):
        for name in WORKFLOWS:
            scripts=run_scripts(workflow(name).read_text(encoding='utf-8'))
            self.assertGreaterEqual(len(scripts),{'build-and-release.yml':3,'security-scan.yml':1}.get(name,5),name)
            for script in scripts: self.assertNotIn('${{',script,f'{name}: expressions go through env: so a value cannot change the script')

class BuildAndReleaseWorkflowTests(unittest.TestCase):
    def setUp(self):
        self.path=workflow('build-and-release.yml');self.assertIsNotNone(self.path,'build-and-release.yml is missing')
        self.text=self.path.read_text(encoding='utf-8')

    def test_it_runs_for_pushes_to_main_and_by_hand_only(self):
        on=triggers(self.text)
        self.assertIn('push:\n    branches: [main]',on);self.assertIn('workflow_dispatch:',on)
        for trigger in ('pull_request','workflow_run','issue_comment','release:','workflow_call'): self.assertNotIn(trigger,on)

    def test_main_is_not_tested_twice(self):
        tests=triggers(workflow('tests.yml').read_text(encoding='utf-8'))
        self.assertIn('branches-ignore: [main]',tests);self.assertIn('pull_request:',tests);self.assertIn('workflow_call:',tests)

    def test_one_run_at_a_time_and_none_cut_short(self):
        top=self.text[self.text.index('\nconcurrency:'):self.text.index('\njobs:')]
        self.assertIn('cancel-in-progress: false',top)

    def test_it_tests_and_builds_before_it_decides_and_releases_after_the_image(self):
        self.assertIn('uses: ./.github/workflows/tests.yml',job(self.text,'tests'))
        build=job(self.text,'build');self.assertIn('docker/build-push-action@',build);self.assertIn('push: false',build)
        self.assertIn('needs: [tests, build]',job(self.text,'version'))
        image=job(self.text,'image')
        for part in ('needs: version',"if: needs.version.outputs.release == 'true'",'uses: ./.github/workflows/release.yml','tested: true'):
            self.assertIn(part,image)
        release=job(self.text,'release')
        for part in ('needs: [version, image]',"if: needs.version.outputs.release == 'true'",'gh release create','--target "$GITHUB_SHA"'):
            self.assertIn(part,release)

    def test_a_version_is_released_once_and_never_backwards(self):
        decide=job(self.text,'version')
        for part in ("VERSION='",'git/ref/tags/$version','HTTP 404','releases/latest','sort -V','refs/heads/main'):
            self.assertIn(part,decide)

    def test_the_tag_is_the_version_the_updater_reads(self):
        """The release is tagged with server.py's VERSION, the same line update.py reads, so both agree on what a release holds."""
        server=package_file('server.py')
        if server is None: self.skipTest('no server.py')
        found=re.search(r"^VERSION='([^']*)'",server.read_text(encoding='utf-8'),re.M)
        self.assertIsNotNone(found,'server.py has no VERSION line')
        self.assertRegex(found.group(1),r'^\d+\.\d+\.\d+$')   # the version job refuses anything else
        updater=package_file('updater/versions.py')
        if updater: self.assertIn("VERSION_LINE = re.compile(r\"^VERSION='([^']+)'\", re.M)",updater.read_text(encoding='utf-8'))

    def test_only_the_image_and_release_jobs_may_write(self):
        top=self.text[self.text.index('\npermissions:'):self.text.index('\nconcurrency:')]
        self.assertEqual(re.findall(r'^\s+(\S+): (\w+)',top,re.M),[('contents','read')])
        for name in ('tests','build','version'): self.assertNotIn('write',job(self.text,name),name)
        self.assertIn('contents: write',job(self.text,'release'))
        for grant in ('contents: write','packages: write','id-token: write'): self.assertIn(grant,job(self.text,'image'))

    def test_the_root_and_template_copies_match(self):
        """In the hub's source the Git link sends the root's .github to GitHub and packages carry release/template's: keep them the same."""
        for name in WORKFLOWS:
            root,template=ROOT/'.github/workflows'/name,TEMPLATE/'.github/workflows'/name
            if root.is_file() and template.is_file():
                self.assertEqual(root.read_text(encoding='utf-8'),template.read_text(encoding='utf-8'),name)
