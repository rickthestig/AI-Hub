# AI Workspace Hub standalone 2.1.0

State: COMPLETE. Source revision 69; upstream server 1.14.0, client aihub-1.11. Package version is independent of upstream versions.

Includes file previews/storage statistics, expanded highlighting, portal client/Kit updates, project folder registry and portal regression tests. Retains both built-in Hub and Agent Kit projects, all earlier features and the optional Git mirror. README contains no GitHub upload instructions. Private configuration and production data are excluded.

Validation: isolated Docker build and fresh-volume startup passed. 172 server/seed tests passed with two optional browser/Node checks skipped in the container; those checks passed separately on the host (40 browser views and tokenizer suite). Embedded Linux client suites, shell/JavaScript syntax and fresh-install smoke passed, including built-in projects/Kit installation, enrollment/update checks, MCP, checkpoints, skills and verified backup. Final manifest and ZIP integrity checks are required at packaging. Hosted CI and native Windows launchers were not run.
Next: use the refreshed upload folder, ZIP and checksums. Future builds must retain both built-in projects and the README policy.
