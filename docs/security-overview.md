# Security overview

The page a security review of AI Workspace Hub starts from: what the hub stores, where, how each secret is kept, what guards each request,
what is known to be weak, and how to check that a release image is the one this repository built. Every claim below was read from the code
it links, last checked against hub 1.57.0. To report a problem privately, follow [`SECURITY.md`](../SECURITY.md). The hub is dual-licensed:
the GNU AGPL v3 ([`LICENSE`](../LICENSE)) or a paid commercial license ([`NOTICE.md`](../NOTICE.md)).

## What runs where

- **The hub**: one Python web server (Starlette and Uvicorn) in a container ([`compose.yaml`](../compose.yaml)). It runs as user 1000 with a
  read-only root filesystem, every Linux capability dropped, `no-new-privileges` and `/tmp` in memory. An nginx gateway in front of it
  listens on `127.0.0.1:8080` by default. The hub does not terminate TLS: put an HTTPS reverse proxy in front before anyone else uses it.
- **Computers**: `aihub.py` on each computer holds one hub key and syncs projects, skills and handoffs ([`client/aihub.py`](../client/aihub.py)).
- **Connected apps**: AI apps connect to `/mcp` through OAuth 2.1 ([`hubweb/oauth_store.py`](../hubweb/oauth_store.py)).
- **People**: the owner signs in to the portal; on a multi-user hub, others sign in through the owner's identity provider (OIDC).

## Where data lives

| Place | What is there | Protection |
|---|---|---|
| `<data>/hub.sqlite3` ([`hubstore/settings.py`](../hubstore/settings.py)) | Everything: project files and every saved revision, memories, skills, scratchpad, handoffs, quick-task prompts and replies, people, keys (as hashes), sign-in settings, the audit trail, usage and costs, computers' reported names, platforms and user names | The data volume is owned by the hub's user, mode 700 ([`deploy/init.py`](../deploy/init.py)). **Not encrypted by the hub**: use disk encryption on the host. |
| `<data>/backups` ([`hubstore/backups.py`](../hubstore/backups.py)) | Verified copies of the database (by default every 24 hours, 7 kept) | Same disk, **not encrypted**. |
| Off-disk copies ([`hubstore/offsite.py`](../hubstore/offsite.py)) | Off by default. Copies of a backup in another folder, an S3-compatible bucket or another computer | AES-256-GCM in 1 MiB chunks, each chunk authenticated with its place in the file ([`hubstore/offsite_crypt.py`](../hubstore/offsite_crypt.py)). |
| The secrets volume ([`deploy/init.py`](../deploy/init.py)) | The web token, the setup code and the gateway's nginx.conf, written once at install | Files mode 444, mounted read-only into the hub and the gateway. |

## How each secret is kept

| Secret | How it is kept | Code |
|---|---|---|
| Computer and app keys (`aih_…`) | Shown once; only a SHA-256 hash is stored. A key can be read-only, limited to some projects, bound to one computer, given an expiry and limited to networks. | [`hubstore/tokens.py`](../hubstore/tokens.py), [`hubstore/key_hygiene.py`](../hubstore/key_hygiene.py) |
| Connected apps' OAuth tokens | Access (`aio_…`, 1 hour) and refresh (`aor_…`, 30 days, replaced on each use) tokens and sign-in codes (single use, 60 seconds) are stored as SHA-256 hashes. PKCE S256 is required. New apps can register only while the owner holds a 10-minute window open (3 registrations). | [`hubweb/oauth_store.py`](../hubweb/oauth_store.py), [`hubweb/portal_login.py`](../hubweb/portal_login.py) |
| Device sign-in codes | SHA-256 hashes, single use, 10 minutes. | [`hubweb/device_signin.py`](../hubweb/device_signin.py) |
| Portal password | scrypt (N=2^15, r=8, p=1, 16-byte random salt). Five wrong tries from one address, or thirty from anywhere, lock password sign-in for ten minutes. | [`hubweb/login_creds.py`](../hubweb/login_creds.py) |
| Authenticator-app (TOTP) secret | **Stored as is** in the database, because codes are checked against it. Shown only while enrolling; each code works once. | [`hubweb/login_creds.py`](../hubweb/login_creds.py) |
| Passkeys | Only the public key is stored. | [`hubweb/login_creds.py`](../hubweb/login_creds.py) |
| Portal sessions | Cookie `__Secure-aihub_session` (HttpOnly, Secure, SameSite=Strict); the server keeps only its SHA-256. Idle limit 2 hours, absolute 12 hours. Sensitive changes need a sign-in in the last 5 minutes. | [`hubweb/portal_login.py`](../hubweb/portal_login.py) |
| Web token | A file on the secrets volume, compared in constant time. The hub refuses to start when it is empty. While portal sign-in is on, it counts only for callers that did not come through the gateway. | [`server.py`](../server.py), [`hubweb/portal_login.py`](../hubweb/portal_login.py) |
| Setup code | A file on the secrets volume, accepted only while no sign-in method works yet, with the password lockout. | [`hubweb/first_run.py`](../hubweb/first_run.py) |
| Team sign-in (OIDC) client secret | **Stored as is** in the database (the hub must send it to the provider). Never returned to the portal. Sign-ins use state, nonce, PKCE and a browser binding cookie, and ID tokens are checked against the provider's published keys. | [`hubstore/sso.py`](../hubstore/sso.py), [`hubweb/oidc.py`](../hubweb/oidc.py) |
| Provisioning (SCIM) tokens | Shown once; only a SHA-256 hash is stored. | [`hubstore/scim.py`](../hubstore/scim.py) |
| Break-glass code | 160 random bits or more, shown once (whole or in two parts); only a salted HMAC is stored. Wrong codes lock the page. | [`hubstore/admins.py`](../hubstore/admins.py) |
| Off-disk copy key | 32 random bytes **in the database**; the owner keeps it as the recovery key. It protects copies that leave the hub's disk, not the hub itself. | [`hubstore/offsite_crypt.py`](../hubstore/offsite_crypt.py) |
| S3 bucket secret | **Stored as is** in the database; never returned to the portal. | [`hubstore/offsite_targets.py`](../hubstore/offsite_targets.py) |
| Web Push sender (VAPID) key | **Stored as is** in the database. | [`hubstore/notify.py`](../hubstore/notify.py), [`hubstore/webpush.py`](../hubstore/webpush.py) |
| Alert webhook addresses, the audit trail's webhook header | **Stored as is**; the portal shows them masked. | [`hubstore/notify.py`](../hubstore/notify.py), [`hubstore/audit_trail.py`](../hubstore/audit_trail.py) |
| A computer's own key | In the client's settings file, mode 600 on Linux and macOS. On Windows the file keeps the default permissions of the user's profile. | [`client/aihub.py`](../client/aihub.py) |

## What guards each request

- **One gate** ([`server.py`](../server.py), `Guard`): every request is a portal session, a person's session, the web token or a key, and is
  checked against what that caller may use. Browser requests that change anything must carry `X-AI-Request: 1` and the hub's own `Origin`.
  `/mcp` checks the Host and Origin headers against DNS rebinding. Request bodies are capped (72 MiB by default) and held in memory a few at
  a time.
- **Access settings**: read-only and no-publish keys, keys limited to projects, protected projects, guardrails, approvals for what the owner
  wants to see first, and networks a key may be used from ([`hubstore/access.py`](../hubstore/access.py),
  [`hubstore/guardrails.py`](../hubstore/guardrails.py), [`hubstore/approvals.py`](../hubstore/approvals.py)).
- **Paths**: files named like credentials (`.env*`, `id_rsa`, `*.pem`, `*.key`, `credentials.json`) and folders such as `.git` and `.ssh`
  are refused, including their Windows short-name forms ([`hubstore/formats.py`](../hubstore/formats.py)).
- **Secret checks**: saves, memories, scratchpad posts and handoffs are scanned for known key formats; the default is to warn, and the owner
  can turn it off or make it refuse. The value found is never stored ([`hubstore/secret_checks.py`](../hubstore/secret_checks.py)). Task
  output and deploy logs have known key formats removed ([`hubstore/redact.py`](../hubstore/redact.py)).
- **Audit trail**: every change and every refused call, with who, which key, from where and the outcome; no keys, passwords, file contents
  or prompts. Entries are hash-chained, so editing one breaks the chain; someone who can rewrite the database could rebuild it, so forward
  the trail to a syslog server or an HTTPS webhook ([`hubstore/audit_trail.py`](../hubstore/audit_trail.py)).

## Known gaps

Items marked *(open from the 1.38.1 audit)* wait on the owner's decision.

1. **Data at rest**: the database and local backups are not encrypted by the hub, and the secrets marked "stored as is" above are readable by
   anyone who has the database file or a backup.
2. **Projects that deploy run what is saved**: a computer set as a project's home applies every new revision with its own commands, so any
   key that can write that project can run code on that computer. Projects are not protected by default: protect a deploying project, grant
   it only the keys that deploy, and have its deploys wait for approval. A deploy check that runs the project's own test scripts with the
   host's interpreter runs that code before the tests pass. *(open from the 1.38.1 audit)*
3. **Unattended agents load project settings**: a computer that takes quick tasks or unattended handoffs runs an agent in the project's
   folder, and agents read config from it (`.claude/settings.json` hooks, `.mcp.json`, `opencode.json`), so anyone who can write a shared
   project can run commands there. *(open from the 1.38.1 audit)*
4. **Portal sessions survive a password or authenticator change.** *(open from the 1.38.1 audit)*
5. **Same-origin neighbours**: served under a path of a domain that hosts other sites, the portal shares their origin; give it a host name
   of its own. The main portal pages also send no Content-Security-Policy or frame-ancestors header (the sign-in, OAuth and break-glass pages
   do). *(open from the 1.38.1 audit)*
6. **Client updates are not signed**: computers check updated client files against SHA-256 hashes the hub sends, so a compromised hub can
   change the client on every computer that updates from it. Further client-side checks wait for client work in progress. *(open from the
   1.38.1 audit)*
7. **A computer's signature is reported by the computer** (a hash of its machine id): it keeps an honest client's key on one computer, but
   it is not hardware-backed proof.
8. **Syslog forwarding is not encrypted** (UDP or TCP); use the HTTPS webhook across untrusted networks.

## Release integrity

Each GitHub release that is published runs [`.github/workflows/release.yml`](../.github/workflows/release.yml). It runs the tests, builds the
container image for linux/amd64 and linux/arm64, pushes it to the GitHub Container Registry as `ghcr.io/<owner>/<repository>` (lower case),
and then:

- signs the image by its digest with Sigstore cosign, keyless: GitHub's OIDC token proves which workflow signed it, and the signature is
  recorded in Sigstore's public transparency log, so there is no signing key to keep or leak;
- attaches BuildKit's provenance and per-platform SBOM attestations, and a signed SPDX SBOM attestation;
- adds SPDX and CycloneDX SBOMs of the image to the release, each with a Sigstore bundle that verifies it.

The SBOM files describe the linux/amd64 image; each platform's own SBOM is in BuildKit's attestations. To check an image before you run it
(with `OWNER/REPO` the repository in lower case and `TAG` the release's tag):

```sh
cosign verify ghcr.io/OWNER/REPO:TAG \
  --certificate-oidc-issuer https://token.actions.githubusercontent.com \
  --certificate-identity-regexp '^https://github.com/OWNER/REPO/.github/workflows/release.yml@refs/tags/'
cosign verify-attestation --type spdxjson ghcr.io/OWNER/REPO:TAG \
  --certificate-oidc-issuer https://token.actions.githubusercontent.com \
  --certificate-identity-regexp '^https://github.com/OWNER/REPO/.github/workflows/release.yml@refs/tags/'
```

The certificate identity matches GitHub's repository name, whose case may differ from the image name. A release's SBOM file is checked with
`cosign verify-blob --bundle <file>.sigstore.json` and the same two certificate options. Packages built with `release/build_package.py` are
checked by their `MANIFEST.sha256` and `.zip.sha256` files, which are not signed.
