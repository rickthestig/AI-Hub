"""Hosted mode (hub 1.135.0, docs/hosted-hub.md): one service that runs a separate hub for each team that signs up.

Off by default. Nothing here runs unless someone starts the control plane on purpose (python -m hosted serve, with AI_HOSTED=1), and the
ordinary hub never imports this package. Every hub that runs today, single-user or multi-user, is unchanged.

How teams are kept apart: each team gets its OWN hub, a separate process (or container) with its own data folder, database, web token,
setup code, keys, encryption key and backups. Nothing is shared between two teams' hubs but the program code. A team's people, projects,
skills, memories and audit trail live only in that team's hub, so the hub's existing access checks never have to tell teams apart.

The control plane (this package) keeps only what it needs to run the service, in its own SQLite file (registry.py): the teams, their plans
and limits, sign-ups waiting for the email check, invite codes, a mail outbox, usage readings, billing records and its own audit log.

- config.py     every setting, read from AI_HOSTED_* variables each time (so tests can change them)
- registry.py   the control plane's database and audit log
- plans.py      plans and the limits each gives a team (projects, people, storage, computers' keys)
- billing.py    the billing provider interface, with a test provider that charges nothing and a "none" provider
- mailer.py     the mail outbox: messages are kept for the operator, never sent (no mail server is built in)
- provision.py  making a team's folder and starting or stopping its hub (plan only, a local process, or Docker Compose)
- teams.py      creating, changing, suspending, closing and purging teams
- signup.py     sign-up (closed until the operator opens it), invite codes, email checks, rate limits
- usage.py      reading each team's usage and writing the limits file its hub enforces (hubstore/hosted_limits.py)
- front.py      the web front: the sign-up pages and the operator's page and API, on 127.0.0.1 unless made public on purpose
- __main__.py   the command line"""
