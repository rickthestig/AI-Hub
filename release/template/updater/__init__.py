"""Self-update for a standalone AI Workspace Hub install: see UPDATING.md. Python standard library only.

Modules, in the order an update uses them:
  config          settings (config.default.json + optional update.json)
  web, github     what GitHub publishes (latest release, else the default branch) and the downloads
  versions        which build is newer (server VERSION, then hub revision)
  package         safe unpacking, the MANIFEST.sha256 check and the verified package (Staged)
  archive_source  install over a ZIP-extracted folder; git_source  install into a Git checkout
  stack           Docker Compose: images, volumes, start/stop, health
  host_stack      the same for a hub that runs without Docker (deploy/host/host.py)
  snapshot        what is saved before an update, rollback, history
  flows           check / apply / rollback / status
"""
