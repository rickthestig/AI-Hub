# Running the AI Hub with your own domain

`compose.standalone.yaml` runs the hub with its own HTTPS gateway (Caddy, with automatic Let's Encrypt certificates). The machine is reached through port forwarding on your router. The hub's code is the same in every install; `compose.yaml` beside it is another stack and is not used here.

```
internet ──80/443──▶ router (port forward) ──▶ gateway (Caddy, TLS) ──▶ ai-hub:8790 (internal network only)
```

## What you need
- Docker with the Compose plugin.
- A domain or dynamic-DNS name (for example `myhub.duckdns.org`) that points to your public IP. Passkeys only work with a name, not a bare IP address.
- Router port forwards to this machine: **TCP 80**, **TCP 443** and (optional, for HTTP/3) **UDP 443**. Let's Encrypt checks the standard ports, so the outside ports must be 80/443. The inside ports can differ (`AI_HUB_HTTP_PORT`, `AI_HUB_HTTPS_PORT`).
- If your ISP blocks 80/443 or you are behind CGNAT, port forwarding will not work. Use a tunnel or a VPS instead.

## Start: create your sign-in first
`python setup.py domain` (on Linux, `python3`) asks for the domain, writes `.env`, prepares updates and offers to start it. By hand, from the hub's folder:
```
cp deploy/standalone/env.example .env        # set AI_HUB_DOMAIN and AI_HUB_ORIGIN
docker compose -f compose.standalone.yaml up -d --build --wait
docker compose -f compose.standalone.yaml run --rm init show
```
`init show` prints a one-time setup code. Open `https://<your domain>/ai/`: it goes straight to **Set up AI Hub**. Enter the code, then create a passkey, or a password with an authenticator app. The hub then requires that sign-in for the portal and sends you to sign in with it once. Nothing else in the portal opens before this, and there is no default login or password. Once you are in, write down the recovery key (Settings, Security, Encryption, **Show the recovery key**) and keep it somewhere other than this server: without it, encrypted backups cannot be opened if the server is lost. The first start can take a minute while the certificate is issued (`docker compose -f compose.standalone.yaml logs gateway`).

- The setup code only works until your sign-in exists. Five wrong codes from one address lock that address out for ten minutes (thirty from anywhere lock everyone out for ten minutes).
- To replace the code before you use it (for example if someone saw it): `docker compose -f compose.standalone.yaml run --rm init new-code`.
- Add a second way to sign in later in the portal under Settings → Sign-in and passkeys. Portal sign-in always stays on here, because nothing else stands in front of the portal.

Locked out (lost the passkey and the password)? Run `docker compose -f compose.standalone.yaml exec ai-hub python -m hubweb.recover --reset-factors`. That removes every sign-in method and opens first-run setup again; `init show` prints the code.

Upgrading from hub 1.16 or earlier (the Basic login stage): `AI_HUB_PORTAL_SIGNIN` and `AI_HUB_LOGIN_USER` are no longer used and can be removed from `.env`. If you had already enrolled a sign-in, the hub turns portal sign-in on when it starts; otherwise it opens first-run setup.

## Connecting devices and connectors
- Device clients: the device ZIP from the portal points at this hub (`aihub.py`'s setup default, SETUP.md and the README come from `AI_HUB_ORIGIN`). A copy of `aihub.py` taken from anywhere else needs `setup --url https://<domain>/ai`.
- MCP connectors (Claude and similar): `https://<domain>/ai/mcp`. Open the 10-minute registration window in the portal first (Settings → Sign-in and passkeys → **Allow a new app**).

## Notes
- Data is kept in the Docker volume `hub-data`. You can set `AI_HUB_DATA` to an absolute folder instead (for example a large disk). Secrets (web token, setup code) are kept in the `secrets` volume, never in the project folder. Certificates are kept in `caddy-data`.
- Only the gateway publishes ports. The hub port 8790 is never exposed.
- Local test without TLS: `AI_HUB_DOMAIN=http://localhost`, `AI_HUB_ORIGIN=http://localhost:18080`, `AI_HUB_HTTP_PORT=18080`, `AI_HUB_HTTPS_PORT=18443`, `AI_HUB_BIND=127.0.0.1`. The sign-in cookie is marked Secure, so use a browser that treats `http://localhost` as a secure address.
- Updating: `python update.py apply` (see [UPDATING.md](../../UPDATING.md)). `setup.py domain` prepares it; a hub set up by hand says it once with `python update.py configure --kind domain`. With `AI_HUB_DATA` set to a folder, make a full backup first: the update's snapshot copies Docker volumes only.
