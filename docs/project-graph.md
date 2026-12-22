# The project knowledge graph (hub 1.170.0)

GRAPH, the third of the four requested priorities in the [next delivery sequence](orchestration-roadmap.md#next-delivery-sequence). It builds
on the [impact map](impact-map.md), the dependency tracker, the [checks before going live](live-checks.md), [scheduled tests](scheduled-tests.md)
and [impact links](impact-map.md#links). It needs no setup and stores nothing new: each graph is worked out from one revision.

## What is in it

| Node | Where it comes from |
|---|---|
| Project, package, folder | The packages the project publishes (pyproject.toml, package.json, Cargo.toml, go.mod, composer.json) and the folder each covers; the projects on this hub that use them and the ones it uses (their manifests and Settings, Dependencies); uses someone declared |
| Test, file | Test files (test_*.py, *_test.py, *.test.js, *.spec.ts, files under tests/ and the like) and the project's modules they import |
| Service | The services of the project's compose file and the folder each builds from (relative to the compose file) |
| Check | Its checks before going live and its scheduled tests, with the last revision each passed on |
| Release | Its home computers and the revision each runs |
| Item | Open requirements, decisions, defects and releases of the impact links, with the files they name |

Every edge carries its evidence: the file and the revision it was read from (`{project, path, revision}`), or the hub record behind it
(`{record, id}`), so the reason for an edge can always be opened.

## Using it

Work Log, pick the project, **Project graph**. The drawing has a column per kind; every node is a button reachable with Tab, and Enter or a
click on a file, folder or test traces from it. Under the drawing, **Every edge, with its evidence** lists the same graph in words.

- **Revision** shows the graph of an earlier revision.
- **Show** keeps this project and one related project.
- **Compare** lists the edges two revisions do not share (added and removed) and how many stayed the same.
- **Trace** follows changed files to the packages that hold them, the projects that use those packages, the tests that import the files, the
  services built from their folders (every service when the compose file itself changed), the checks that guard the project, where it
  deploys and the linked items that name the files. Each step names its evidence.

Calls (keys and the portal): `graph_view(project_id, revision, kinds, project_filter)`, `graph_trace(project_id, paths, revision)`,
`graph_compare(project_id, a, b)`.

## Who sees what

A project the caller may not read (a restricted key's, or another person's on a hub for more than one person) is left out entirely: its
node, its edges and the steps through it. No name, count or link of it shows through a view, a trace or a comparison.

## Limits

- Imports are read for Python (`import x`, `from x import y`) and JavaScript or TypeScript (relative `import` and `require`); at most 400
  test files and 8 MiB of them per revision. Go and Java tests are found by name, without their imports.
- A compose file is read with PyYAML when the hub has it, else line by line (services, `build:` and `build: context:`).
- The graph is cut at 1,500 nodes, and says so.
