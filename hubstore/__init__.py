"""The AI Hub store, one module per area. Use it through store.py (`import store`), which imports the modules and re-exports everything.

Importing this package on its own does nothing, on purpose: `unittest discover` imports every package it walks past before
it loads test_hub.py, and the store must not open its database before the tests point AI_DATA at a temporary folder.

Module map, in import order (each imports only modules above it, so there are no import cycles):
  settings   tunables and limits, read once from AI_* environment variables
  db         SQLite connection and the core schema
  formats    pure value helpers (paths, trimming, checkpoint briefs, client info)
  lookups    small single-row lookups shared by the areas below
  search     full-text index of current files, search operations
  blobs      content-addressed file storage and garbage collection
  parts      files stored in numbered parts
  projects   list, create and read projects and files
  tasks      per-device task queue
  revisions  checkpoints, diffs, restore, prune, archive, delete
  memory     project and hub-wide memories
  access     protected projects, restricted keys, authorize()
  backups    verified database backups
  alerts     what needs the owner's attention
  status     health, disk use, hub status
  modes      per-computer handoff and launch modes
  tokens     client keys
  activity   usage reports, admin audit log, retention
  computers  computers, enrollment, home devices
  handoffs   continue a project on another computer
  skills     shared skill store

Importing a module runs its schema statements, in the same order the single-file store ran them.
"""
