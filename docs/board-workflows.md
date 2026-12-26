# Repeatable workflows

## Scheduled project tests

In Connect devices > Tasks, create a routine and choose a worker that has the checkout and test tools. Pick a schedule such as `weekdays 07:30` in the browser's time zone. Give the agent a precise working folder and command.

> Run the test suite in the designated checkout without changing tracked files. Report the revision, pass count, skipped tests and first failure. Stop if the checkout is missing.

Use **Send now** to verify a first result. Check **Runs** for history. A scheduled quick task does not inherit board dependencies, Docker placement or board review. Use a board item for work that needs those controls.

## Review a chain of work

1. Add a project item to the Board. Define a testable result in its detail.
2. Add a second item and select the first under **Waits for these**. Independent work can proceed up to the parallel limit.
3. Expand the dependency preview to find blocked work. A prerequisite may count as ready while waiting for the parent item's shared review. This dependency rule alone cannot enforce human sign-off.
4. For human review, require a proposal or protected pull request before merging. Inspect the tests and diff. Ask for fixes on the board and approve the final change only after the checks pass.

## Interrupted workers

For repeatable tasks, enable worker leases in Settings, Tasks and board and verify another eligible receiver is online. An expired attempt can be reassigned from the latest saved project state. Unsaved edits and running processes stay on the original machine. A patch already saved without a successful reply goes to **Needs you**. Check external effects before retrying.
