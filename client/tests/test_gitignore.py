"""A folder without git follows its .gitignore files (client aihub-1.91.0, aihubclient/gitignore.py and sync_rules.py): the same answers as git
gives, nothing private is sent, what is shared already stays shared, and nobody's own file is overwritten or deleted."""
import json
import random
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from folder_hub import aihub  # noqa: E402
from aihubclient import gitignore, sync_rules  # noqa: E402
from test_folder_sync import Folders, files, write  # noqa: E402

LINES = ['data/', '*.log', '!keep.log', '/top.txt', 'a/b', 'a/**/z', '**/deep', 'x/**', '*.[oa]', '[!a]x', 'sp\\ ', 'trail  ', '\\#h', '\\!no', '# note', 'é*', 'one/', '!one/two', 'a**b', '[z-a]', 'open[',
         'CR.txt\r', '***/q', 'p/*/r', '?', '']


@unittest.skipUnless(shutil.which('git'), 'needs git to compare with')
class SameAsGit(unittest.TestCase):
    def test_the_answers_are_gits(self):
        rnd = random.Random(7); parts = ['a', 'b', 'data', 'x', 'one', 'two', 'p', 'z', 'é1', 'deep', 'q', 'r']
        leaves = parts + ['x.log', 'keep.log', 'top.txt', 'm.o', 'bx', 'sp ', 'trail', '#h', '!no', 'a-b', 'CR.txt', 'open[']
        if sys.platform == 'win32': leaves.remove('sp ')
        for turn in range(25):
            with tempfile.TemporaryDirectory() as folder:
                root = Path(folder); subprocess.run(['git', 'init', '-q', folder], check=True)
                names = set()
                for _ in range(40):
                    name = '/'.join([rnd.choice(parts) for _ in range(rnd.randint(0, 3))] + [rnd.choice(leaves)])
                    if (root / name).is_dir() or any((root / p).is_file() for p in Path(name).parents): continue
                    write(root, name, b''); names.add(name)
                for top in ('', rnd.choice(sorted({n.rpartition('/')[0] + '/' for n in names if '/' in n} | {''}))):
                    write(root, top + '.gitignore', '\n'.join(rnd.sample(LINES, 7)).encode()); names.add(top + '.gitignore')
                shown = set(subprocess.run(['git', 'ls-files', '--others', '--exclude-standard', '-z'], cwd=root, check=True, stdout=subprocess.PIPE).stdout.decode().split('\0')) - {''}
                mine = gitignore.GitIgnore(root)
                self.assertEqual({n for n in names if not mine.ignored(n)}, shown, turn)


class WithoutGit(Folders):
    def project(self):
        root = self.folder('a')
        write(root, '.gitignore', b'data/\n*.db\n!sample.db\nnotes.txt\n'); write(root, 'app.py', b'1'); write(root, 'data/people.csv', b'private')
        write(root, 'own.db', b'private'); write(root, 'sample.db', b's'); write(root, 'sub/.gitignore', b'/local\n'); write(root, 'sub/local', b'x'); write(root, 'sub/deep/local', b'y')
        return root

    def test_what_gitignore_leaves_out_is_not_sent_and_is_said_once(self):
        root = self.project()
        with self.hub.connected() as out: aihub.push(root, 'first'); aihub.push(root, 'again', allow_empty=True)
        self.assertEqual(set(self.hub.files()), {'.gitignore', 'app.py', 'sample.db', 'sub/.gitignore', 'sub/deep/local'})
        self.assertEqual(out.getvalue().count('because .gitignore leaves it out: data/, own.db, sub/local.'), 1)
        self.assertEqual(sync_rules.left_out_by_gitignore(aihub.HERE, root), ['data/', 'own.db', 'sub/local'])

    def test_a_line_with_an_exclamation_mark_in_aihubignore_sends_it_all_the_same(self):
        root = self.project(); write(root, '.aihubignore', b'!data/people.csv\n')
        self.assertIn('data/people.csv', aihub.scan(root)); self.assertNotIn('own.db', aihub.scan(root))

    def test_a_file_that_is_shared_already_stays_shared(self):
        root = self.project(); (root / '.gitignore').unlink()
        with self.hub.connected():
            aihub.push(root, 'before the file was there'); write(root, '.gitignore', b'data/\n*.db\n'); write(root, 'data/new.csv', b'n'); write(root, 'own.db', b'changed')
            aihub.push(root, 'after')
            self.assertEqual(self.hub.files()['own.db'], b'changed'); self.assertIn('data/people.csv', self.hub.files()); self.assertNotIn('data/new.csv', self.hub.files())
            self.assertEqual(sync_rules.on_hub_anyway(aihub.HERE, root, aihub.folder_state(root)['manifest']), ['data/people.csv', 'own.db', 'sample.db'])
            (root / 'own.db').unlink(); aihub.push(root, 'deleted here')
        self.assertNotIn('own.db', self.hub.files())   # a shared file that someone deletes is deleted, as in git

    def test_taking_one_off_the_hub_keeps_every_copy(self):
        one, two = self.folder('one'), self.folder('two')
        write(one, 'own.db', b'mine'); write(one, 'app.py', b'1')
        with self.hub.connected() as out:
            aihub.push(one, 'shared by mistake'); aihub.pull(two)
            write(one, '.gitignore', b'*.db\n'); aihub.push(one, 'rule')
            aihub.push(one, 'none by itself', remove_ignored=[]); self.assertIn('own.db', self.hub.files())
            aihub.push(one, 'take it off', remove_ignored=['own.db']); self.assertNotIn('own.db', self.hub.files())
            aihub.sync(one); aihub.push(one, 'nothing', allow_empty=True); aihub.pull(two)
        self.assertNotIn('own.db', self.hub.files())
        for root in (one, two): self.assertEqual((root / 'own.db').read_bytes(), b'mine', root)
        self.assertIn('No longer on the hub; the copy here stays, because it is ignored: own.db', out.getvalue())

    def test_the_hubs_file_comes_where_there_is_none_and_never_over_your_own(self):
        for fn in ('pull', 'sync'):
            with self.subTest(fn):
                self.hub = type(self.hub)(); root = self.folder(fn); write(root, 'config/local.json', b'mine')
                self.hub.save({'.gitignore': b'config/\nmade/\n', 'config/local.json': b'theirs', 'made/app.js': b'1'})
                write(root, '.gitignore', b'config/\nmade/\n')
                with self.hub.connected() as out:
                    getattr(aihub, fn)(root)
                    self.assertEqual((root / 'config/local.json').read_bytes(), b'mine'); self.assertEqual((root / 'made/app.js').read_bytes(), b'1')
                    self.assertIn('config/local.json', out.getvalue())
                    self.hub.save({'made/app.js': b'2', 'made/two.js': b'n'}); getattr(aihub, fn)(root)   # a deploy keeps getting what the project shares
                    self.assertEqual((root / 'made/app.js').read_bytes(), b'2'); self.assertEqual((root / 'made/two.js').read_bytes(), b'n')
                    write(root, 'made/app.js', b'3'); aihub.push(root, 'edited')
                self.assertEqual(self.hub.files()['made/app.js'], b'3'); self.assertEqual(self.hub.files()['config/local.json'], b'theirs')

    def test_status_names_both_kinds(self):
        root = self.project(); write(root, 'old.db', b'o'); state = {'project': 'p', 'revision': 1, 'manifest': {'old.db': 'x'}}; aihub.save(root / '.aihub/state.json', state); self.hub.save({'old.db': b'o'})
        with self.hub.connected() as out: aihub.client_part('cli').cmd_status(aihub.HERE, root, None)
        said = json.loads(out.getvalue().partition('Server revision')[0])
        self.assertEqual(said['left_out_by_gitignore'], ['data/', 'own.db', 'sub/local']); self.assertEqual(said['on_hub_although_in_gitignore'], ['old.db'])

    def test_a_new_file_that_stays_here_is_said_once(self):
        root = self.folder('one'); write(root, 'made/a.js', b'1')
        with self.hub.connected() as out:
            aihub.push(root, 'first'); write(root, '.gitignore', b'made/\n'); aihub.push(root, 'rule'); self.assertNotIn('Not sent', out.getvalue())
            write(root, 'made/b.js', b'2'); write(root, 'made/a.js', b'import b')   # an edit goes out that needs a file that does not
            aihub.push(root, 'edit'); self.assertIn('Not sent, because .gitignore leaves it out: made/b.js. To send one', out.getvalue())
            aihub.push(root, 'again', allow_empty=True); aihub.push(root, 'nothing'); self.assertEqual(out.getvalue().count('Not sent'), 1)
        self.assertEqual(self.hub.files()['made/a.js'], b'import b'); self.assertNotIn('made/b.js', self.hub.files())

    def test_a_repaired_folder_keeps_what_it_shares(self):
        root = self.project(); self.hub.save({'own.db': b'private', 'app.py': b'1'})
        (root / '.aihub/state.json').write_text('{"project": "p", ')
        with self.hub.connected(): aihub.repair(root)
        self.assertIn('own.db', aihub.folder_state(root)['manifest'])


if __name__ == '__main__': unittest.main()
