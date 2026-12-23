# The try-it demo hub (1.125.0)

A demo hub lets people try AI Hub without installing anything or signing in. It starts with three sample projects (a small web page, a
Python command line tool and a Markdown handbook) with a few revisions each, memories, a skill, board tasks and a scratchpad note. Anyone
who opens it can look around, edit files, save revisions, restore old ones, add memories and board tasks. Every night it goes back to its
starting state.

It is the normal hub with `AI_DEMO=1` (code: `hubstore/demo.py`; Guard and rpc in `server.py`).

## Run it on one machine

```sh
cd deploy/demo
sh init.sh                      # makes data/ (the demo's own folder) and web-token
docker compose up -d --build
```

Then open http://127.0.0.1:8791/ on that machine. The compose file publishes the port on 127.0.0.1 only and joins no proxy network, so
nothing outside the machine can reach it. From another computer, use an SSH tunnel: `ssh -L 8791:127.0.0.1:8791 <server>`.
`data/` and `web-token` stay out of this project's own saves, the Docker build and git (`.aihubignore`, `.dockerignore`,
`.gitignore`).

## What a visitor can and cannot do

A visitor is anyone who opens the demo without a key. They get the portal (Projects, Board, Skills, Memories and Status; Settings and
Connections are hidden) and only the calls on the demo's list (`VISITOR_READS` and `VISITOR_WRITES` in `hubstore/demo.py`):

- **Can:** read projects, files, revisions, diffs, search, memories, skills, the board, the impact map and the status page; create
  projects (25 at most), save and patch files, restore a revision, save memories, post to the scratchpad, take locks, add and move board
  tasks, write a start page.
- **Cannot:** make or see keys, sign in or change sign-in, read or set secrets, set up alerts, webhooks, chat, Git links, trackers, peer
  hubs, plugins or updates, see the audit trail or people, delete or archive anything, hand work to computers, run the board, add widgets,
  or change the hub's name, look or settings. Those calls answer "Not available in the demo hub".
- **Limits:** 1 MiB per request (so no large uploads), 120 changes an hour from one address, and 20 MiB of changes a day for the whole
  hub (`AI_DEMO_WRITES_PER_HOUR`, `AI_DEMO_BYTES_PER_DAY`, `AI_DEMO_MAX_PROJECTS`).
- **Paths:** only the portal, its files and downloads, `/api/rpc` and `/mcp` are served. Sign-in, setup, connectors (OAuth), team
  sign-in, SCIM, chat, tracker and desktop alert endpoints, share links, progress pages, the admin API and off-disk copies answer 404.
- A banner at the top says it is a demo, that anyone can see and change it, when it next resets, and not to put anything private in it.

## What else is different

- **No connections out.** Every connection to an address that is not the machine's own (loopback) is refused inside the hub process, so
  no alert, webhook, Git push, update check, dependency check or tracker call can leave it. `AI_DEMO_ALLOW_OUTBOUND=1` lifts this.
- **Background jobs that reach outside or hand out work do not run:** routines, integrations, Git links, the board, trackers,
  dependency checks, live checks and peer hubs. Housekeeping and the audit trail still run. No agents work on the board's tasks.
- **Its own folder only.** The demo starts only in an empty folder or one that holds its marker file `.aihub-demo`. A folder that holds a
  real hub is refused at start, with nothing changed, so pointing the demo at a real hub's data by mistake cannot wipe it.
- **SQLite only.** `AI_DB_URL` is refused.
- **The operator.** The web token still works as the hub's own account, so `curl -H "Authorization: Bearer $(cat web-token)"` on the
  machine can call any operation. Never let a proxy add the web token for the demo: that would make every visitor the owner.

## The nightly reset

At `AI_DEMO_RESET_AT` (HH:MM in UTC, default `09:00`, which is 3 AM in Chicago in winter and 4 AM in summer) the hub stops itself and
Docker's restart policy starts it again. At that start everything in the data folder but the marker is deleted and the sample data is
added again. If the hub was down at the reset time, the reset happens at its next start.

- Reset now: `docker compose exec demo python -m hubstore.demo reset`, then `docker compose restart demo`.
- See the state: `docker compose exec demo python -m hubstore.demo status`.

## Making it public (the owner's decision)

Nothing here makes the demo reachable from outside. When you decide to, the steps are:

1. Pick an address, such as a subdomain, and point its DNS at the server.
2. Set `PUBLIC_ORIGIN` in `deploy/demo/compose.yaml` to that address (for example `https://demo.example.com`) and add the demo to the
   proxy's network: under `services.demo` add `networks: {server: {aliases: [ai-hub-demo]}}`, and at the end
   `networks: {server: {external: true, name: YOUR_PROXY_NETWORK}}`. The `ports:` lines can then go.
3. Add a proxy site for it that passes requests to `http://ai-hub-demo:8790` with **no** `Authorization` header added (`proxy_set_header
   Authorization "";`), no basic login, and the same security headers as the hub's own site. Keep a request size limit of a few MiB.
4. Restart the demo (`docker compose up -d`) and the proxy, then open the address in a private window: you should see the demo banner,
   and Settings should not be there.

Things to know before going public: visitors share one account, so they see each other's changes until the reset; anything typed in can
be read by the next visitor; the per-address limit uses the address the proxy reports (X-Real-IP), so the daily limit is the backstop.
