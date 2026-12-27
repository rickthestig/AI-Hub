# Portable profiles (hub 1.151.0)

A profile is one JSON file that says how a hub is set up to work. You can move it to another hub, preview what it would change, load it
all at once and roll it back. It is section 5 of [the generalization plan](orchestration-roadmap.md), part 1.

Where: Settings, General, Profiles. Owners only. Loading and rolling back need a fresh sign-in.

## What a profile holds

- **Board:** how board work runs: review, fixes, check-ins, work at once, how agents are picked, uptime levels, failover, UI review and
  screenshots, skill hints, alerts for work nobody took.
- **Routing:** the rules for where work goes, for the hub and for each project ([setup and routing](setup-discovery.md)).
- **Local AI limits:** each computer's limits on local AI work: paused, quiet hours, idle unload, largest download.

Never in a profile: keys, passwords, device ids, private paths, the board leaders (their host, model and key belong to the hub), who may
add work, whether people need a yes, whether the board runs, and each person's appearance (theme, colours, layout).

## Computers on another hub

A computer is written as `host:<its hostname>`. Loading finds each computer by hostname. When a hostname is not on this hub, Check shows a
box to name one of yours instead, so a profile made on a Linux server loads on a Windows desktop. A computer left unnamed is dropped with a
warning. A list of allowed computers that would end up empty is refused, because an empty list means any computer: Check says so and shows
the boxes, and Load appears once you have named a computer.

Projects are found by id, then by a name only one project has.

## What a profile never does

- It never loosens a limit this hub set: a hub or project that keeps data off cloud services keeps it, a list of allowed computers is
  not widened to any computer, and board changes that land without review are not turned back on. Each is skipped with a warning; you
  change it in its own place.
- Leader, multi-user and unknown settings are refused with the reason.

## Starters

- **Personal use:** the leader reviews finished work together, two pieces of work at a time, failover on.
- **Development team:** code and UI review with screenshots, skill hints, four at a time, alerts after 10 minutes.
- **Research:** the stronger agent reviews each task, up to three fixes, no UI review, work goes where most usage is left.
- **Offline:** routing keeps all data off cloud services and the board never falls back to any agent.

## Loading and rolling back

Check shows each change (before and after), what is skipped and why. Load sets each change through the setting's own operation, so
every check those make still applies. If one fails, everything the load touched is put back and nothing is loaded. A load refuses a
file that changed since you checked it.

Each load keeps the settings as they were just before it. Loaded versions lists them; Roll back puts any earlier state back and is kept
as a version of its own, so a rollback can be rolled back.

Operations: `profile_starters`, `profile_export`, `profile_check`, `profile_apply`, `profile_versions`, `profile_rollback`.

## Not built yet (rest of section 5)

Forms for Home widgets, navigation, task templates, notifications, locale and accessibility; showing inherited defaults next to local
overrides at each scope; reset per scope; settings forms for declarative plugins.
