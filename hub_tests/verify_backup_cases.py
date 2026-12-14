"""Read-only recovery drills using only disposable SQLite data and random keys."""
import contextlib
from functools import partial
import io
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from deploy import verify_backup
from hubstore import offsite_crypt as crypt


class VerifyBackupTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.staging = self.root / 'scratch'
        self.staging.mkdir()
        self.db = self.root / 'sample.sqlite3'
        self.sealed = self.root / 'sample.sqlite3.aihb'
        self.key_file = self.root / 'key'
        self.key = crypt.new_key()
        self.key_file.write_text(crypt.recovery_text(self.key), encoding='utf8')
        with contextlib.closing(sqlite3.connect(self.db)) as c:
            c.executescript("""CREATE TABLE projects(name TEXT);
                            CREATE TABLE checkpoints(revision INTEGER);
                            INSERT INTO projects VALUES('private-name');
                            INSERT INTO checkpoints VALUES(1),(2);""")
        crypt.encrypt_file(self.db, self.sealed, self.key)

    def invoke(self, expected, *args):
        before = {f.name: f.read_bytes() for f in self.root.iterdir() if f.is_file()}
        captured = io.StringIO()
        with patch.object(verify_backup, 'TemporaryDirectory', partial(TemporaryDirectory, dir=self.staging)), \
                contextlib.redirect_stdout(captured), contextlib.redirect_stderr(captured):
            result = verify_backup.main([str(arg) for arg in args])
        output = captured.getvalue()
        self.assertEqual(result, expected, output)
        self.assertEqual(list(self.staging.iterdir()), [])
        self.assertEqual(before, {f.name: f.read_bytes() for f in self.root.iterdir() if f.is_file()})
        for private in (crypt.recovery_text(self.key), crypt.key_id(self.key).hex()[:8], 'private-name'):
            self.assertNotIn(private, output)
        return output

    def test_plain_and_encrypted_check_the_same_counts(self):
        plain = self.invoke(0, self.db, '--min-projects', 1, '--min-checkpoints', 2)
        self.assertIn('1 project and 2 checkpoints', plain)
        self.assertEqual(self.invoke(0, self.sealed, '--key-file', self.key_file), plain)
        with patch.object(verify_backup.getpass, 'getpass', return_value=crypt.recovery_text(self.key)):
            self.assertEqual(self.invoke(0, self.sealed), plain)
        self.assertIn('Below required', self.invoke(1, self.db, '--min-projects', 2))
        self.assertIn('Below required', self.invoke(1, self.sealed, '--key-file', self.key_file, '--min-checkpoints', 3))

    def test_wrong_key_and_damaged_copy_leave_nothing(self):
        with patch.object(verify_backup.getpass, 'getpass', return_value=crypt.recovery_text(crypt.new_key())):
            self.invoke(1, self.sealed)
        # Extra data causes decryption to fail after the plaintext has already been staged.
        with self.sealed.open('ab') as f:
            f.write(b'extra')
        self.invoke(1, self.sealed, '--key-file', self.key_file)

    def test_invalid_database_and_journal_are_refused(self):
        self.db.with_name(self.db.name + '-wal').touch()
        self.invoke(1, self.db)
        self.db.write_bytes(b'not a sqlite database')
        crypt.encrypt_file(self.db, self.sealed, self.key)
        self.invoke(1, self.sealed, '--key-file', self.key_file)
