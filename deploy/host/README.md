# AI Hub without Docker (host only)

Runs the hub directly on this computer as a Python program. The third way to run it, next to the SWAG production stack and the two Docker packages (`compose.standalone.yaml`, `release/template`). The same first-run setup applies: there is no default login. You create your own sign-in (passkey, or password plus authenticator app) with a one-time setup code that only someone on this computer can read.

## Start

```
python -m venv .venv
.venv/bin/pip install -r requirements.txt        # Windows: .venv\Scripts\pip
.venv/bin/python deploy/host/host.py run         # Windows: .venv\Scripts\python
```

The first run creates the secrets and prints the setup code and the address (`http://localhost:8790/ai/`). Open it, enter the code, create your sign-in. Afterwards just sign in. `host.py show` prints the address and code again (the code only works until your sign-in exists); `host.py new-code` replaces it.

## Settings

All in `deploy/host/config.default.json`. To change something, put just that key in `deploy/host/config.json` (or any file, with `--config PATH`):

| key | default | meaning |
|---|---|---|
| host / port | 127.0.0.1 / 8790 | where it listens. 127.0.0.1 = this computer only |
| origin | empty | address typed in the browser; empty = `http://localhost:<port>`. Set it when you reach the hub by another name |
| data_dir | `~/.ai-hub/data` | the database and verified backups |
| secrets_dir | `~/.ai-hub/secrets` | `web-token` (internal) and `setup-code`; keep private, never upload |
| backup_hours / backup_keep | 24 / 7 | scheduled verified database backups |
| alert_webhook | empty | optional https URL for alerts |

## Start at sign-in

`python deploy/host/host.py service` writes a systemd user unit (Linux) or a `.cmd` launcher (Windows) and prints the one command that enables it. It never enables anything itself.

## Reaching it from other computers

Listening on `127.0.0.1` keeps it private to this machine. For other devices, put an HTTPS reverse proxy in front (the SWAG template, Caddy or nginx) and set `origin` to its public address; passkeys and the secure session cookie need HTTPS (browsers treat `http://localhost` as secure). Do not bind `0.0.0.0` on plain HTTP across a network.

## How it works

`host.py` is the entry point. `config.py` merges settings, `secrets_files.py` makes the token and setup code, `serve.py` sets the environment the hub reads and starts uvicorn, `gateway_app.py` does in-process what nginx or Caddy do in the other installs (serve the hub under `/ai/`, map `/ai/mcp`, `/ai/remote/` and the two OAuth discovery paths, write the caller's address to `X-Real-IP`, 404 everything else), and `service.py` writes the start-at-sign-in entry. Recovery (locked out): from the hub's folder run `python -m hubweb.recover` with the environment variable `AI_DATA` set to your `data_dir` (it turns portal sign-in off; `--reset-factors` reopens first-run setup).

Updates: replace the source folder (or pull the hub project with the sync client) and restart. Back up `data_dir`.
