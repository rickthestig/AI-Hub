# FIPS mode

How to run the hub with its cryptography in a FIPS 140-validated module, what that covers and what it does not. Hub 1.281.0 and later.
Code: [`hubstore/fips.py`](../hubstore/fips.py) and the image in `deploy/fips/`. What is encrypted at all is in [encryption.md](encryption.md).

**FIPS mode is off unless you switch images.** It is for people who need FedRAMP, or a customer's rule, that names FIPS 140. The ordinary image is
no weaker for everyone else.

## Two different things

- **Approved algorithms:** AES, SHA-2, HMAC, PBKDF2, ECDSA and the like, whoever computes them.
- **A validated module:** the exact build of a library that a laboratory tested and NIST's CMVP gave a certificate. This is what FIPS 140 asks
  for. [CMVP](https://csrc.nist.gov/projects/cryptographic-module-validation-program) says that cryptography outside a validated module is viewed
  as no protection at all.

The ordinary image uses approved algorithms almost everywhere and **no validated module**. The FIPS image is made to run on one.

Nothing here makes a hub certified, compliant or authorized. That is said of a whole system, by an assessor. The hub shows what it runs on.

## The module

The FIPS image builds the **OpenSSL FIPS Provider 3.5.9** from OpenSSL's own release and checks the source's SHA-256 first.

| | |
|---|---|
| Certificate | [CMVP #5586](https://csrc.nist.gov/projects/cryptographic-module-validation-program/certificate/5586), FIPS 140-3, level 1, active until 2031-11-12 (read on 2026-12-24) |
| Tested on | Debian 11 and 12, Ubuntu 22.04 and 24.04, FreeBSD, Windows, macOS. **Not** Debian 13, which the image is based on |
| The rest of OpenSSL | The base image's own, with its security fixes. OpenSSL allows a validated provider under a newer OpenSSL 3 |
| Older modules | Every FIPS 140-2 certificate became historical on 2026-09-21. 3.1.2 (#4985) is active until 2030-03-10; the image does not use it |

Before you rely on it, somebody who answers for your system has to:

1. compare the build steps in `deploy/fips/Dockerfile` with section 11 of the module's
   [security policy](https://csrc.nist.gov/CSRC/media/projects/cryptographic-module-validation-program/documents/security-policies/140sp5586.pdf).
   We followed OpenSSL's README-FIPS.md and could not read that section;
2. decide whether a system that is not on the tested list is acceptable to your assessor;
3. name the source of randomness: the policy wants an SP 800-90B source outside the module, which is the server's kernel and processor;
4. look the certificate up again. Its state can change.

## What the hub uses, and in what

"FIPS image" says what does the work there. "Gap" means that no validated module does it.

| Use | Algorithm | Ordinary image | FIPS image |
|---|---|---|---|
| HTTPS to the hub, with the FIPS gateway | TLS 1.2 and 1.3, AES-GCM, P-256, P-384 | No HTTPS of its own | The module |
| HTTPS to the hub, with your own proxy or Cloudflare | Theirs | Gap | **Gap**, unless theirs is validated |
| HTTPS from the hub (webhooks, sign-in providers, Git, buckets, syslog) | TLS 1.2 and up | Approved with most servers | The module; a server that offers only ChaCha20 or X25519 is refused |
| Password | scrypt (not approved); PBKDF2-HMAC-SHA-256 after **Get ready** | Gap | The module, PBKDF2 with 600,000 rounds |
| Authenticator app codes | HMAC-SHA-1 | Approved | The module. SHA-1 leaves the approved list after 2030 |
| Passkeys, sign-in providers | ECDSA P-256, RSA, Ed25519 | Approved | The module |
| Keys and tokens | Random, kept as SHA-256 | Approved, from the kernel's generator | The module's generator and hash |
| Stored secrets, backups, off-disk copies | AES-256-GCM, HKDF-SHA-256 | Approved, but the hub makes the GCM nonce | The module, AES-256-CCM for everything new; older GCM values still open |
| Signatures on saves and commits | Ed25519, ECDSA, RSA | Approved | The module |
| Signatures on the audit trail (hub 1.284.0) | Ed25519 | Approved | The module. With one that has no Ed25519, entries are written without a signature and the check says so |
| Webhooks, chat, trackers | HMAC-SHA-256 | Approved | The module |
| Phone and browser alerts (Web Push) | AES-128-GCM with a derived nonce | Gap | Refused: the standard leaves no approved way |
| Carrying a conversation between computers | X25519, SHAKE256 | Gap | Refused |
| PostgreSQL sign-in | SCRAM-SHA-256; md5 | md5 is a gap | The module at the hub's end; md5 refused |
| Checksums for sync, Git ids and file differences | SHA-256, SHA-1, BLAKE2 | Not for protection | Not for protection |

## Outside the hub's reach

FIPS mode covers the hub's container and its gateway. These stay **gaps** until you close them yourself:

- **The agents' own programs.** Claude Code, Codex, OpenCode and other apps bring their own cryptography, and so do browsers.
- **Each computer's client.** `aihub.py` uses that computer's Python and OpenSSL, and signs saves in plain Python. It connects as before.
- **Your proxy and Cloudflare**, if traffic passes through them.
- **The server:** its kernel, its randomness and its disk. The database and project files are only as encrypted as the disk under them.
- **The network between the gateway and the hub's container**, which is plain HTTP inside one Docker network on one computer.
- **PostgreSQL, the updater, worker containers and the desktop app.**

## Switching

Everybody's keys, connected apps and computers stay as they are. Take a [backup](full-backups.md) first.

1. **Settings, Security, Encryption, FIPS mode** lists what to do first and what will stop. If your password is kept with scrypt, press
   **Get ready**, sign out and sign in once with the password. The line goes away. From then on a hub older than 1.281.0 does not take the
   password, so this step alone already rules out going further back, unless you have a passkey. **Without this step, and with no passkey, you cannot sign in
   after the switch.**
2. Build and start the FIPS image.
   - **The packaged hub, with its gateway doing HTTPS.** Put `fullchain.pem` and `privkey.pem` in a folder outside the hub's. In `.env`, set:

     ```sh
     COMPOSE_FILE=compose.yaml:deploy/fips/compose.yaml
     AI_HUB_TLS_DIR=/path/to/that/folder
     AI_HUB_ORIGIN=https://the.address.people.use
     AI_HUB_PORT=443
     ```

     On Windows, write `;` in place of `:` in `COMPOSE_FILE`. Then run `docker compose up -d --build`. `COMPOSE_FILE` is what keeps every later
     command, `start.sh` and `update.py` on the FIPS image: with it missing, the next update starts the ordinary image again, without HTTPS.
     This needs Docker Compose 2.24 or later. `deploy/fips/compose.yaml` runs the hub and the gateway on the module, and
     `deploy/fips/openssl-fips.cnf` is the OpenSSL setting that both use.
   - **A compose file of your own, behind your own proxy.** Under the hub's service, in place of `build: .`:

     ```yaml
     build: {context: ., dockerfile: deploy/fips/Dockerfile, target: hub}
     ```

     The proxy in front stays a gap. If `deploy/home-deploy.py` deploys the hub, it builds the image itself and does not read that line: set
     `AI_HUB_IMAGE_FILE=deploy/fips/Dockerfile` and `AI_HUB_IMAGE_TARGET=hub` for it instead, with the script of 1.281.0 or later.
3. **Settings, Security, Encryption** now says **FIPS mode: on** and names the module, its version and its certificate.
4. Sign in, and check one computer and one connected app.

The first build compiles OpenSSL's module and the cryptography package. It needs internet access and some minutes.

If the module fails its own tests, or some part of the hub's cryptography is not using it, **the hub does not start** and its log says why. It never
runs in FIPS mode in name only. The module tests itself each time the container starts.

The FIPS image has no `git` command: Debian's uses another library for HTTPS. The hub's Git link does not need it.

## Going back

Start the ordinary image again. Hub 1.281.0 and later reads everything a hub in FIPS mode wrote, and the password works on both.
**An older hub does not**: do not go back below 1.281.0 after switching or after Get ready, and open encrypted copies with the `deploy/restore_backup.py` of 1.281.0
or later.

## Checking a change

- `python -m unittest test_hub.FipsModuleTests test_hub.FipsSealingTests test_hub.FipsPasswordTests test_hub.FipsRefusalTests`
- A new use of cryptography goes through `hubstore/fips.py` (`box_seal`, `box_open`, `hkdf`) or the `cryptography` package, never another library,
  and gets a row in the table above.
- For another module version, change `FIPS_CERTIFICATES`, the version and the SHA-256 in `deploy/fips/Dockerfile`, and this page together.
