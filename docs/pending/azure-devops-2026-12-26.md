# Azure DevOps - 2026-12-26 (Claude Duet)

Hub 1.330.0 links a project to Azure Repos, takes work items, failed Azure Pipelines builds and pull request comments as work, and lets Azure Boards start work on the issue tracker link; the cloud service and Azure DevOps Server. 53 new tests against a stand-in written from Microsoft's documentation; the GitHub, GitLab, Jira and Linear tests pass unchanged.

## Still open

- **Git link:** Azure DevOps was never tried for real. First things to look at: whether a token without a scope is told apart from an expired one, whether completing a pull request finishes in time, whether `Fixes #12` closes the work item after a squash merge, and what the three service hooks really send.
