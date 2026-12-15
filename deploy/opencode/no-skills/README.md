# No skills

The receiver mounts this folder at /task/skills when it has no copy of the hub's skill store to give the worker (an older client, or
`tasks.worker_skills` set to false in agent.json). Client aihub-1.55.0 and later mount its own read-only copy of the store here instead.
