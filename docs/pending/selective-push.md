# Selective client push - 2026-12-12 (Codex)

Added push --only for existing project-relative files. Keeps other local edits and deletions for later and stops on conflicts. Fixed a Windows newline mismatch in a client test fixture. Checked selection, missing paths, unchanged files, subsequent full push and client module loading locally. Next verify a live selective checkpoint and compare server and local revisions.
