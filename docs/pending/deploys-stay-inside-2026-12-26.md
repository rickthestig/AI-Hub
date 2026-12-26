# Deploys stay inside the project - 2026-12-26 (Claude Duet)

Hub 1.327.0 with client aihub-1.105.0. Erek chose to refuse files from outside a project in Docker deploys and previews. Compose now gets a checked copy of the compose file (client/aihubclient/compose_source.py, [guide](../deploy-targets.md)).

Checks: the real Compose reads the copy exactly as the original for Jobsite, Little Shop, Book club, this project's own files and a made-up project of six files; Jobsite is the only project that deploys this way. In real Docker a redeploy keeps the containers that run. 6 new client tests, the hub's suite.

## Still open

- **Deploys:** A refused deploy and a preview on eg-server since client aihub-1.105.0; it was tried in a cloud copy with real Docker only.
