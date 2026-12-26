# Client updates that you sign

Hub 1.283.0 with client aihub-1.100.0. Off until you switch it on, on each computer by itself.

The hub hands out the program that runs on your computers (`aihub.py` and its parts, the Agent Kit, the files of the Docker workers). Each file is checked by its hash, but the
hub also says what the hash should be. Whoever takes over the hub could hand out another program. With signed updates a computer takes a new client only after **a key of yours**
signed it, and the hub never has that key.

## Switch it on

1. On the computer where you will sign, once: `python aihub.py signed-updates key`. It makes an SSH key with `ssh-keygen`, which asks for a passphrase. To use a key you have,
   add its path. A security key works too: make one with `ssh-keygen -t ed25519-sk` and give its path; it has to be touched for every signature.
2. Sign what the hub carries now: `python aihub.py signed-updates sign`. It says which files changed since the client on this computer, and since
   you signed the Agent Kit and the Docker files last; `--show` shows every changed line. Then it asks.
3. On every other computer: `python aihub.py signed-updates trust`. It shows the key that the hub has a signature of. **Compare its fingerprint** with the one that step 1 printed:
   this is the moment the hub is not taken at its word. Or put the whole key line behind `trust`.

From then on every new client waits until you signed it. `python aihub.py signed-updates` says how a computer stands.

## With each new client

An alert says "aihub-1.101.0 waits for your signature", and Computers says which computers wait. Look at the changes and sign on the computer with your key. Computers that
[update by themselves](updates-by-themselves.md) then follow, one first; the others take it with `aihub.py update` or **Update all computers**. Until then they keep the client they
have, and everything else goes on: a computer that waits still syncs, takes work and answers. It is no failed update, and the round does not stop for it. The alert is about the client; a computer whose
kit or Docker files alone wait says so in its own answer and in `worker-stack status`.

On a hub for more than one person, each person has keys and signatures of their own. Signatures by the hub owner's computers are given to everyone, and count only for those who trust that key.

## What it holds for

| Part | Without the signature |
| --- | --- |
| `aihub.py`, `modelswitch.py` and their modules | the computer keeps the version it has |
| modules missing on the computer | they are not fetched |
| the Agent Kit that comes with the hub | its installer does not run |
| the Agent Kit from a project (`kit_project`) | it is left as it is: anyone who may save to the project could change it |
| the files of the Docker workers | the worker keeps the files and the image it has |

A computer takes no client from the hub that is older than the one it has, or that was signed before it. To go back, use `aihub.py update --rollback`, which uses the copy on the
computer; a copy from before aihub-1.100.0 asks for no signatures, so it is refused until you ran `signed-updates off`. When a new client does not work, the computer puts the one
before back by itself: that one was signed too.

## What it does not do

- **The first install** comes from the hub: the ZIP for a new computer, and `trust` itself. Install from a hub you trust, then switch this on.
- **Another program of your own user** on the computer could change `aihub.py` or `update-keys.json` directly. This keeps the hub out, not somebody who is on the computer.
- **Skills, prompts and tasks** that agents get from the hub are not covered. Nor is a project's own code: see [settings for agents that a project carries](project-agent-settings.md).
- **The kit and the Docker files of a computer that just started** to ask for signatures have no version of their own. It knows which signature is newest after its next look at the hub.
- It is as good as your look at the changes. The hub cannot see whether you read them.

## Keys

`python aihub.py signed-updates off` lets a computer take unsigned clients again, `off FINGERPRINT` takes one key off. Both, and `key`, `trust` and `sign`, need a person at a
terminal: an agent is turned away. What you do not get yourself cannot be signed: `sign` says when the Agent Kit is not part of it. Up to three keys can be trusted; one signature is enough. Lost the key? Make a new one and run `trust` on each
computer. The file with the trusted keys that cannot be read stops updates, and says so.

`sign` needs `ssh-keygen` (OpenSSH 8.1 or newer, 8.2 for a security key; Windows has it as an optional feature). Checking needs nothing.

For scripts: `client_signature_put`, `client_signatures` (a computer's own key). Code: `client/aihubclient/update_signing.py`, `hubstore/client_signatures.py`; tests:
`client/tests/test_update_signing.py`, `hub_tests/client_signatures_cases.py`.
