# AI Hub without Docker (host only)

Runs the hub directly on this computer as a Python program. The other ways are Docker on this computer (the package's `compose.yaml`) and Docker with your own domain (`compose.standalone.yaml`, [its guide](../standalone/README.md)). The same first-run setup applies: there is no default login. You create your own sign-in (passkey, or password plus authenticator app) with a one-time setup code that only someone on this computer can read.

## Start

`python setup.py host` (on Linux and macOS, `python3`) does all of this and writes down how to update it. By hand, from the hub's folder:

```
python -m venv .venv
.venv/bin/pip install -r requirements.txt        # Windows: .venv\Scripts\pip
.venv/bin/python deploy/host/host.py run         # Windows: .venv\Scripts\python
```

The first run creates the secrets and prints the setup code and the address (`http://localhost:8790/ai/`). Open it, enter the code, create your sign-in. Afterwards just sign in. Then write down the recovery key (Settings, Security, Encryption, **Show the recovery key**) and keep it somewhere other than this computer: without it, encrypted backups cannot be opened if this computer is lost. `host.py show` prints the address and code again (the code only works until your sign-in exists); `host.py new-code` replaces it.

## Settings

All in `deploy/host/config.default.json`. To change something, put just that key in `~/.ai-hub/config.json`, beside the data, where it stays when the hub's folder is replaced. Restart the hub after a change. `--config PATH` uses another file.

Before hub 1.232.0 the only place was `deploy/host/config.json` in the hub's folder. It still counts, and comes first when it is there; the hub then keeps a copy in `~/.ai-hub/config.json` (for a hub with a `data_dir` of its own: `ai-hub-config.json` beside that folder, to start with `--config`).

| key | default | meaning |
|---|---|---|
| host / port | 127.0.0.1 / 8790 | where it listens. 127.0.0.1 = this computer only |
| origin | empty | address typed in the browser; empty = `http://localhost:<port>`. Set it when you reach the hub by another name |
| extra_hosts | empty | more names agents on other computers use for this hub, such as `["nas.lan"]` ([why](../../docs/other-computers.md#agents-are-refused-under-another-name-421)) |
| data_dir | `~/.ai-hub/data` | the database and verified backups |
| secrets_dir | `~/.ai-hub/secrets` | `web-token` (internal) and `setup-code`; keep private, never upload |
| backup_hours / backup_keep | 24 / 7 | scheduled verified database backups |
| alert_webhook | empty | optional https URL for alerts |

On Linux and macOS the data folder is open to your user only (700), and the database and backups in it too (600); the hub sets this each time it starts.

## Start at sign-in

`python deploy/host/host.py service` writes a systemd user unit (Linux) or a `.cmd` launcher (Windows) and prints the one command that enables it. It never enables anything itself.

## Reaching it from other computers

Listening on `127.0.0.1` keeps it private to this machine. [Using the hub from other computers](../../docs/other-computers.md) has one easy HTTPS route and what to do with your own proxy. Passkeys and the secure session cookie need HTTPS (browsers treat `http://localhost` as secure). Do not bind `0.0.0.0` on plain HTTP across a network.

## How it works

`host.py` is the entry point. `config.py` merges settings, `secrets_files.py` makes the token and setup code, `serve.py` sets the environment the hub reads and starts uvicorn, `gateway_app.py` does in-process what nginx or Caddy do in the other installs (serve the hub under `/ai/`, map `/ai/mcp`, `/ai/remote/` and the two OAuth discovery paths, write the caller's address to `X-Real-IP`, 404 everything else), and `service.py` writes the start-at-sign-in entry. Recovery (locked out): from the hub's folder run `python -m hubweb.recover` with the environment variable `AI_DATA` set to your `data_dir` (it turns portal sign-in off; `--reset-factors` reopens first-run setup).

## Updates

From the hub's folder, `.venv/bin/python update.py apply` (Windows: `.venv\Scripts\python update.py apply`): it copies the data folder, installs the new version keeping your own changes, checks that it starts, and puts the old one back when it does not. `setup.py host` prepares this; a hub set up by hand says it once with `python update.py configure --kind host`. See [UPDATING.md](../../UPDATING.md).

By hand: stop the hub, replace its folder with the new version, install `requirements.txt` again and start it. Settings in `~/.ai-hub/config.json` and the data stay. Back up `data_dir` first.
