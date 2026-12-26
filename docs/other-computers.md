# Using the hub from other computers

A hub starts out reachable from its own computer only. To connect a second computer, that computer needs an address it can open, and the
address should be HTTPS: passkeys, the portal's sign-in cookie and `aihub.py setup` all expect it, and a computer's key would otherwise cross
the network unencrypted.

Pick one:

| You want | Use |
|---|---|
| Your own computers and phone, at home or away, nothing open to the internet | [A private network with Tailscale](#a-private-network-with-tailscale), below |
| Anyone with an account on your hub, from anywhere | Your own domain: `python setup.py domain` ([guide](../deploy/standalone/README.md)) |
| You already run a reverse proxy | Point it at the hub and set the hub's address to the proxy's ([below](#your-own-reverse-proxy)) |

## A private network with Tailscale

Tailscale joins your computers in a private network and gives each one a name with a real certificate. It is a service of its own with its own
account and terms; nothing in the hub depends on it.

1. Install Tailscale on the hub's computer and on each computer that should reach it, and sign in to the same account.
2. In Tailscale's admin page, under DNS, turn on **MagicDNS** and **HTTPS Certificates**.
3. On the hub's computer, pass its private name on to the hub. The full name, such as `my-pc.tail1234.ts.net`, is on Tailscale's Machines page:

   ```sh
   tailscale serve --bg 8790      # a hub without Docker; for the Docker package use its port, 8080
   ```

4. Tell the hub its address and restart it:
   - Without Docker, in `~/.ai-hub/config.json`:

     ```json
     {"origin": "https://my-pc.tail1234.ts.net"}
     ```

   - The Docker package, in `.env`: `AI_HUB_ORIGIN=https://my-pc.tail1234.ts.net`, then `docker compose up -d --wait`.
5. Open `https://my-pc.tail1234.ts.net/ai/`. A passkey you made at `localhost` does not work under the new name: sign in with your password and
   authenticator app, then add a passkey there (Settings, Your account, Sign-in and passkeys). If a passkey is your only way in, add a password
   at the old address **before** step 4.
6. On the other computer, open the portal, go to **Connect devices, Add a computer**, download the client and run `setup` as the page says.

Leave the hub listening on this computer only (`"host": "127.0.0.1"`, the default): Tailscale passes requests on from there. To undo it, run
`tailscale serve reset` and take the address out again.

## Your own reverse proxy

Pass the whole of `/ai/` and `/.well-known/` on to the hub, with the caller's `Host` header, and set the hub's address to the one people type:
`origin` without Docker, `AI_HUB_ORIGIN` in Docker. The path `/ai/mcp` must go through as well: agents use it.

## Agents are refused under another name (421)

The hub takes requests from agents only under names it knows: its own address and `localhost`. That keeps a web page in someone's browser from
reaching a hub on the same network. So a computer that was set up with another name for the same hub, such as `http://nas.lan:8790/ai`, can
save and fetch projects, while its agents get "421". `aihub.py doctor` on that computer says so.

The best fix is to use the hub's own address there: `python3 aihub.py setup --url https://ADDRESS/ai`. To keep the other name, add it on the
hub's computer and restart the hub:

- Without Docker, in `~/.ai-hub/config.json`: `{"extra_hosts": ["nas.lan", "192.168.1.5"]}`
- In Docker, in `.env`: `AI_EXTRA_HOSTS=nas.lan,192.168.1.5`

A name without a port counts on every port. Wildcards are not taken. This adds names and nothing else: every request still needs a key, and who can
reach the hub is up to where it listens and your network. It is empty by default.

## Always on, or comes and goes

Hub 1.262.0. Say for each computer how it is used: **Computers**, **Details**, **This computer is**. On a hub for more than one person, people do it for their own computers on their own page; one
that holds a key of somebody else too is for an owner to say.

| | Always on (as installed) | Comes and goes |
| --- | --- | --- |
| Meant for | a server, or a desktop that stays on | a laptop, or a computer that is switched off at night |
| It is silent | an alert after 15 minutes, when it is a project's home computer | nothing |
| Work waits for it | as above | an alert once a deploy, a quick task or another task has waited an hour, with what waits |
| On Status | red | "off for 2 hours, comes and goes" |

When a computer that is always on goes silent, its line on Status has the button **This computer comes and goes**. After the hub was restarted, or its own computer slept, every computer gets
15 minutes to check in before anything is said. A new key changes nothing, and what you said goes when the computer's last key is revoked. Board work is not counted here: the board says itself
when nobody takes a task.

For scripts: `computer_uses`, `computer_use_set` (portal, owners) and the same with `me_`. Code: `hubstore/computer_use.py`; tests: `hub_tests/true_alerts_cases.py`.

## Update by themselves

Hub 1.265.0. After a hub release with a newer client your computers can follow by themselves, one first and then the others: [Computers that update by themselves](updates-by-themselves.md).

## Wake a computer when work waits

Hub 1.258.0, client aihub-1.97.0. A computer that sleeps can be woken when work waits for it: another of your computers on the same network sends it a wake signal. Off everywhere until you
switch it on at the computers themselves.

1. On the computer that sleeps, in a terminal: `python aihub.py wake on`. It says which network card it found. This is yours to do: an agent cannot switch it on by itself.
2. On one that is on all the time, such as a small server at home: `python aihub.py wake on --only send`. Without `--only` a computer may both be woken and wake others.
3. In the portal, **Computers** (on a hub for more than one person also your own page) now shows **Wake it** under a computer that sleeps, and what became of it: "Signal sent from
   server. Waiting for laptop", then "Awake, it took 48 seconds" or "No answer after 3 minutes". Try this once by hand before you let the hub do it.

**When work waits** says who wakes it: *ask me* (as installed), or *wake it by itself*, except in the hours you give. By itself the hub wakes a computer only for work sent to that very
computer that has waited two minutes: scheduled tests, actions, the steps of a deploy, and quick tasks.

- Only work that came after the computer was last awake. What it had a chance to take and left, or what its key may not take, does not wake it again and again.
- Quick tasks count only from senders whose tasks that computer runs without asking (`"tasks": {"mode": "auto", "from": [...]}` in its `agent.json`). As installed it asks first, and a
  question on a screen with nobody there is no reason to wake it. The button works for all of them.
- A [scheduled test](scheduled-tests.md) goes to a sleeping computer of its list when none of them is on and the hub may wake that one now.
- Not for file syncs (a home computer that only pulls new saves), client updates or board work, which goes to computers that are awake. Not while the stop switch is on or the project's
  automation is paused.
- At most three signals, five minutes apart, then not again before the computer was awake or you pressed the button, and at most six tries a day. If none of them helped and work still
  waits, one line in [What is wrong](hub-health.md) says so. Work that waits a day for a computer that can be woken has the button there too.

`aihub.py wake status` shows how it stands. `aihub.py wake off` ends it for the whole computer: the hub forgets its hardware address and your choice, also what an earlier key or another AI
Hub client on that computer said (that client switches itself off at its next check-in). A client that is simply gone is forgotten too, once that computer was on for some days without it.

**What can work, and what can't.** The signal is a small packet that only machines on the same network hear.

- Another of *your* computers on that network has to be on. The hub itself never sends one: it often runs in a container that cannot. On a hub for more than one person, nobody's computer
  wakes somebody else's.
- It works best over a cable. Few computers wake over Wi-Fi.
- *Wake on LAN* has to be on in the computer's BIOS or UEFI, and in the settings of its network card. On Linux `wake status` says whether the system has it armed.
- From switched off it works only where the BIOS allows it, and a laptop with an empty battery stays asleep. It does not work through a VPN or over the internet.
  A computer that reaches the hub through a VPN is woken over its real network card, when it has one.
- A virtual machine (WSL too) can't be woken this way. It can wake others, where it is on the same network as they are.
- The hub can't see whether the signal arrived, only that the computer asks for work again. So the AI Hub receiver has to run there. On Windows a receiver
  that was already running when the client was updated goes on as the older one until you sign out and in: until then it sends no signals, and the hub says so.
- Two different networks with the same numbers (many home routers use 192.168.1.0/24) look like one to the hub. Then a sender in the wrong place is tried, and the next try goes to another.

**Staying awake.** A computer woken with nobody at it soon falls asleep again. So while a job from the hub runs on a computer that may be woken, the client keeps it awake, and lets go when
the job ends, whatever way it ends: `systemd-inhibit` on Linux, `caffeinate` on a Mac, Windows' own call. Where that is not possible, `wake status` says so and jobs run as before.

For scripts: `computer_wakes`, `computer_wake`, `computer_wake_set` (portal, owners) and the same with `me_` for a person's own computers. Code: `hubstore/wake_up.py`,
`client/aihubclient/wake.py`; tests: `hub_tests/wake_up_cases.py`, `client/tests/test_wake.py`.

## Files back as they were before an agent worked there

Each computer keeps copies of its project folders for some days, for itself alone, so that work an agent wiped can be had back: [Undo on a computer](undo-on-a-computer.md).

## What is not saved yet

Each computer says how many files in its project folders are not on the hub yet, and you can have it save them from here: [Not saved yet](not-saved-yet.md).

## Checking a computer's connection

`python3 aihub.py doctor` on that computer tries the name, the connection, its key and the agents' path (MCP), and says which of them fails and
what to do.

## Plain HTTP on your own network

`setup --allow-http` connects a computer to a hub at a private address with no certificate. The computer's key then travels unencrypted, the hub
warns about it (Settings, Security, Encryption), and browsers on other computers cannot sign in to the portal that way. Use it only on a network
where you trust everyone.
