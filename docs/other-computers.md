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

## Checking a computer's connection

`python3 aihub.py doctor` on that computer tries the name, the connection, its key and the agents' path (MCP), and says which of them fails and
what to do.

## Plain HTTP on your own network

`setup --allow-http` connects a computer to a hub at a private address with no certificate. The computer's key then travels unencrypted, the hub
warns about it (Settings, Security, Encryption), and browsers on other computers cannot sign in to the portal that way. Use it only on a network
where you trust everyone.
