import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import aihub


class SelectivePush(unittest.TestCase):
    def test_session_identity_and_explicit_override(self):
        with patch.dict(os.environ, {"CODEX_THREAD_ID": "session"}, clear=True):
            self.assertEqual(aihub.push_agent(), "Codex")
            os.environ["CLAUDECODE"] = "1"
            self.assertEqual(aihub.push_agent(), "CLI")
            self.assertEqual(aihub.push_agent("Codex"), "Codex")
            with self.assertRaises(RuntimeError):
                aihub.push_agent("bad\nlabel")

    def test_offline_checkpoint_is_immutable_and_keeps_later_edits(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            state = root / ".aihub/state.json"
            aihub.save(state, dict(project="test", revision=1, manifest={}))
            working = root / "notes.md"
            working.write_bytes(b"queued")
            with patch.object(aihub, "api") as api, patch.object(aihub, "secrets_guard"):
                aihub.push(root, "offline", offline=True, model="Codex")
                api.assert_not_called()
                working.write_bytes(b"newer")
                with self.assertRaisesRegex(RuntimeError, "pending"):
                    aihub.push(root, "duplicate", offline=True)
                def upload(source, record):
                    self.assertEqual((source / "notes.md").read_bytes(), b"queued")
                    self.assertEqual(record["meta"]["model"], "Codex")
                    return {"revision": 2}
                with patch.object(aihub, "send_checkpoint", side_effect=upload):
                    aihub.finish_pending(root, aihub.load(state))
                self.assertEqual(working.read_bytes(), b"newer")
                self.assertNotEqual(aihub.load(state)["manifest"]["notes.md"], aihub.sha256_file(working))
                self.assertFalse(list((root / ".aihub").glob("queued-*")))


    def test_preview_is_read_only_and_matches_selection(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            state = root / ".aihub/state.json"
            base = {"edited": "old", "removed": "old"}
            aihub.save(state, dict(project="test", revision=3, manifest=base))
            (root / "edited").write_bytes(b"edit")
            (root / "added").write_bytes(b"add")
            with patch.object(aihub, "project_rule", return_value=False), patch.object(aihub, "api") as api:
                self.assertEqual(aihub.preview(root), {
                    "base_revision": 3, "pending": False, "added": ["added"],
                    "modified": ["edited"], "deleted": ["removed"], "changed_bytes": 7,
                })
                selected = aihub.preview(root, ["./added", "added"])
                self.assertEqual(selected["changed_bytes"], 3)
                self.assertEqual(selected["modified"], [])
                self.assertEqual(selected["deleted"], [])
                with self.assertRaises(RuntimeError):
                    aihub.preview(root, ["removed"])
                api.assert_not_called()
            self.assertEqual(aihub.load(state)["manifest"], base)
            self.assertFalse((root / ".aihub/pending.json").exists())

    def test_doctor_reports_dns_failure_without_configuration(self):
        with patch.object(aihub, "load", return_value={"url": "https://example.invalid", "token": "private"}), \
             patch.object(aihub.socket, "getaddrinfo", side_effect=OSError("private")), \
             patch.object(aihub, "api") as api:
            with self.assertRaisesRegex(RuntimeError, "DNS lookup failed") as failure:
                aihub.doctor()
            self.assertNotIn("private", str(failure.exception))
            api.assert_not_called()

    def test_selection_keeps_other_edits_and_deletions_pending(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            (root / ".aihub").mkdir()
            state = root / ".aihub/state.json"
            base = {"other": "old", "removed": "old", "src/a": "old"}
            aihub.save(state, dict(project="test", revision=1, manifest=base))
            current = {"src/a": "new", "other": "changed", "new": "new"}
            with patch.object(aihub, "project_rule", return_value=False), \
                 patch.object(aihub, "scan", return_value=current), \
                 patch.object(aihub, "secrets_guard") as guard, \
                 patch.object(aihub, "api_opt", side_effect=lambda *a, **k: dict(revision=aihub.load(state)["revision"], manifest=dict(aihub.load(state)["manifest"]))), \
                 patch.object(aihub, "send_checkpoint", return_value={"revision": 2}) as send:
                with self.assertRaises(RuntimeError):
                    aihub.push(root, "bad", only=["src/a", "missing"])
                send.assert_not_called()
                aihub.push(root, "selected", only=[r"src\a", "./new", "new"])
                record = send.call_args.args[1]
                self.assertEqual(record["changed"], ["new", "src/a"])
                self.assertEqual(record["deleted"], [])
                guard.assert_called_once_with(root, record["changed"])
                self.assertEqual(aihub.load(state)["manifest"], {**base, "src/a": "new", "new": "new"})
                aihub.push(root, "unchanged", only=["src/a"])
                send.assert_called_once()
                aihub.push(root, "remaining")
                self.assertEqual(send.call_args.args[1]["changed"], ["other"])
                self.assertEqual(send.call_args.args[1]["deleted"], ["removed"])
