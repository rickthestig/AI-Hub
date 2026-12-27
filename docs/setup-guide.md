# Setup guide

Moving an existing hub to a new install instead? Its first-run setup offers **Start from a saved backup** before any of this ([start-from-backup.md](start-from-backup.md)).

A new hub starts with settings that suit one person trying it out. The setup guide (hub 1.94.0) walks the owner through those choices once, so
the hub works the way they want instead of the way it was installed. It changes nothing by itself: each button calls the same setting the
portal's Settings pages change, with the same checks and the same fresh sign-in, and the guide only remembers which steps you kept, changed or
skipped.

## Where it is

- **On a fresh hub** the Projects page offers it in a small panel ("Set up your hub") until you finish the guide or press "Don't show this again".
- **Always** in Settings, General, Setup guide, which opens `static/setup-guide.html`.

It is about the hub's settings. To begin with a project instead, press [Say what you want to make](say-what-you-want.md) at its top or on Home: nothing in the guide has to
come first.

A hub that already had keys, people or projects of its own when it was updated to 1.94.0 is never offered the guide on its front page; the
owner can still open it from Settings. The built-in projects every hub gets do not count as in use.

## The steps

Every step shows what the setting is now, why it matters, and the other choices. **Keep as is** and **Skip for now** only note your answer.

For one person:

1. **Who uses this hub**: just me, or a team (switches the hub mode; going back to one person asks first, because it turns other people's keys off).
2. **Name and logo**: the hub's name, with a link to the logo, tab icon and sidebar links.
3. **How you sign in**: passkeys, a password with an authenticator app, portal sign-in, and your own sign-in provider (Keycloak, Authentik,
   Authelia, Google or Microsoft) linked to your one account.
4. **What new keys and apps may do**: *Open* (as installed: every key may do everything) or *Careful* (new keys and apps save but never publish
   skills, see only projects you grant, apps cannot hand work to your computers, only you publish skills, saves wait for your yes before they
   reach home computers). Settings, Security keeps every switch on its own.
5. **The agent board**: run in the background (as installed), ask on the computer before each piece of work, or off.
6. **Updates**: ask before installing (as installed) or install by itself; where updates come from is set on the hub's computer with
   `python update.py configure --source release|branch|auto`.
7. **Backups, the recovery key and alerts**: links to off-disk copies, to the recovery key (write it down: without it, encrypted backups, off-disk
   copies and the hub's encrypted secrets cannot be opened when the server is lost) and to alerts. It says whether you ticked it as written down.
8. **Linking a project to GitHub, GitLab or Azure DevOps**: what a new link does until you change it in the Link form.
9. **Agent Kit on your computers**: what the kit allows without asking, what the end-of-turn hook uploads, and how to turn each off.
10. **Keeping your own copy on GitHub**: the package's release-on-push workflow, how to turn it off, and checking history before going public.

A hub for a team adds:

- **People**: invites and provisioning from your identity provider (SCIM).
- **Hub admins and the break-glass code**.
- **What every person can read**: hub-wide memories and the whole skill store reach every person's agents; choose whether new skill versions
  and hub-wide memory changes wait for review (never, changes from people who are not maintainers, or every change).
- **How people share projects**: settings chosen while the hub was for one person carry over to the team; the guide shows those that differ
  from the team defaults and can put them back.
- **Records**: the audit trail and retention.

On a team hub, updates always wait for a yes, so the updates step asks who approves them instead.

## For admins and scripts

Portal operations (owners only): `setup_guide` (a read, not written to the older portal log), `setup_guide_mark(step, mark)` (kept, changed,
skipped or empty), `setup_guide_finish(state)` (done or open) and `setup_guide_offered`. The guide's state is one value in the `meta` table
(`setup_guide`); there is no new table.
