"""The verbs and options of aihub.py (build_parser) and the split of a command line between aihub.py and a verb's own module (split_verb).
Part of cli.py since client aihub-1.57.0. The command line is public: people, docs, agent settings and installers call these exact verbs and
options, so they are grouped here, never removed or renamed."""
import argparse
from pathlib import Path

OWN_OPTIONS = ('lock', 'unlock', 'locks', 'scratchpad', 'secrets', 'worker-stack', 'plan-login', 'worker-timings', 'deploys', 'rehearse', 'answers', 'undo', 'tools', 'find', 'talks', 'unsaved', 'signed-updates', 'project-settings')  # verbs whose options all belong to their module (argparse's REMAINDER drops a leading option)

MODULE_VERBS = (('lock', 'claim files, folders or sections of a project so others do not change them meanwhile (aihub.py lock -h)'),
                ('unlock', 'release your locks (aihub.py unlock -h)'),
                ('locks', 'who holds which locks in a project (aihub.py locks -h)'),
                ('scratchpad', 'read or post to a project\'s scratchpad: intents, notes, questions, done, and the collision check (aihub.py scratchpad -h)'),
                ('secrets', 'keys and passwords this computer keeps for projects; the hub lists names only (aihub.py secrets -h)'))

def build_parser(hub):
    """The command line: one verb and its few options (the settings themselves live in the device config files)."""
    p = argparse.ArgumentParser(description=hub.PROGRAM_DOC)
    p.add_argument('--config', type=Path, help='device config path (never uploaded)')
    sub = p.add_subparsers(dest='cmd', required=True)
    _connection_verbs(sub, hub)
    _update_verb(sub)
    _agent_verbs(sub)
    _receiver_verbs(sub)
    _project_verbs(sub)
    _module_verbs(sub, hub.STATUS_HOOKS)
    return p

def _connection_verbs(sub, hub):
    setup = sub.add_parser('setup')
    setup.add_argument('--url', **hub.SETUP_URL)   # kept in aihub.py, where the hub points it at itself (device_bundle.pointed_here)
    setup.add_argument('--key-file', help='Read the device token from the downloaded KEY.txt')
    setup.add_argument('--paste', action='store_true', help='type a key from the portal instead of approving this computer in the portal')
    setup.add_argument('--agent', default='', help='agent this client serves (codex, claude, opencode)')
    setup.add_argument('--allow-http', action='store_true', help='allow plain http to a hub on your local network (the key is then sent unencrypted)')
    ep = sub.add_parser('enroll', help='enroll this client under its computer on the hub')
    ep.add_argument('--agent', default='', help='agent this client serves (codex, claude, opencode)')
    sub.add_parser('computers', help='list computers and their clients (handoff targets)')
    sub.add_parser('list'); sub.add_parser('whoami')
    sub.add_parser('rotate-key', help="replace this computer's hub key with a new one (the old one stops soon after)")
    sub.add_parser('doctor', help='check connectivity, authentication, client version and project access').add_argument('--docker', action='store_true', help='check the local Docker development runtime')

def _update_verb(sub):
    up = sub.add_parser('update', help='install the client version the hub carries (aihub.py, modelswitch.py), then pull and reinstall the Agent Kit')
    up.add_argument('--check', action='store_true', help='only say whether an update is available')
    up.add_argument('--no-kit', action='store_true', help='update the client only, not the Agent Kit')
    up.add_argument('--kit-only', action='store_true', help='update the Agent Kit only')
    up.add_argument('--kit-project', default='', metavar='PROJECT', help='pin and use this hub project ID for the Agent Kit')
    up.add_argument('--force-kit', action='store_true', help='update the Agent Kit even when this computer is pinned to a client version')
    up.add_argument('--versions', action='store_true', help='list the client versions saved by earlier updates')
    up.add_argument('--rollback', nargs='?', const='', metavar='VERSION', help='put back a saved client version (the newest when none is named)')
    up.add_argument('--pin', nargs='?', const='', metavar='VERSION', help='stay on the installed client version (or put back a saved one and stay on it): updates leave the client alone')
    up.add_argument('--unpin', action='store_true', help='follow the hub again: the next update installs the client the hub carries')
    up.add_argument('--keep-mine', action='store_true', help='where a file was changed here and on the hub on the same lines, keep this computer\'s version')
    up.add_argument('--take-hub', action='store_true', help='where a file was changed here and on the hub on the same lines, install the hub\'s (yours stays in .client-versions/)')

def _agent_verbs(sub):
    sub.add_parser('mcp').add_argument('--agent', default='', help='the agent this bridge serves (claude, codex, opencode): it signs in with that agent\'s own key')
    ip = sub.add_parser('install')
    ip.add_argument('client', choices=['codex', 'claude', 'opencode', 'agy', 'agent'])
    ip.add_argument('--handoff-mode', choices=['notify', 'auto'], default='notify')

def _receiver_verbs(sub):
    ap = sub.add_parser('agent')
    ap.add_argument('--once', action='store_true'); ap.add_argument('--interval', type=int, default=30)
    ap.add_argument('--background', action='store_true')
    rp = sub.add_parser('receive')
    rp.add_argument('--id', required=True); rp.add_argument('--ask', action='store_true'); rp.add_argument('--headless', action='store_true')
    host = sub.add_parser('docker-host', help='Check or prepare this receiver for Docker board work')
    host.add_argument('--setup', action='store_true', help='pull approved build images and enable reporting without granting automatic execution')
    host.add_argument('--disable', action='store_true', help='stop advertising Docker placement on this receiver')
    sub.add_parser('notice').add_argument('--text', required=True)

def _project_verbs(sub):
    init = sub.add_parser('init'); init.add_argument('project'); init.add_argument('--create', action='store_true')
    pull = sub.add_parser('pull', help='bring this folder to the hub\'s latest revision; refuses to overwrite local edits (sync combines them)')
    pull.add_argument('--after-restore', action='store_true', help='the hub was put back from a backup: take its version; files here that differ are first copied to .aihub/kept')
    sub.add_parser('status'); sub.add_parser('unlink')
    sub.add_parser('repair', help='rebuild a damaged .aihub/state.json from this folder and the hub, changing no file of the project').add_argument('project', nargs='?', default='')
    sub.add_parser('retry').add_argument('--wait', action='store_true', help='retry transient connection failures until the checkpoint is sent')
    lp = sub.add_parser('link')
    lp.add_argument('--after-pull', action='append', default=[], metavar='CMD'); lp.add_argument('--action', action='append', default=[], metavar='NAME=CMD')
    ck = sub.add_parser('checks', help='in a project folder: the checks this computer runs before a revision goes live: list, add NAME "COMMAND", remove NAME')
    ck.add_argument('action', choices=['list', 'add', 'remove']); ck.add_argument('name', nargs='?', default=''); ck.add_argument('commands', nargs='*', metavar='COMMAND')
    hl = sub.add_parser('headless', help='in a project folder: handoffs for this project run unattended on this computer (no question; the agent does the task, saves and reports)')
    hl.add_argument('state', choices=['on', 'off'])
    preview = sub.add_parser('preview', help='show local changes since the last sync without uploading')
    preview.add_argument('--only', nargs='+', action='extend', metavar='FILE', help='use push --only selection rules')
    pushp = sub.add_parser('push')
    pushp.add_argument('--agent', help='agent label for this save, overriding session detection')
    pushp.add_argument('--offline', action='store_true', help='queue a local snapshot for retry without contacting the hub')
    pushp.add_argument('--only', nargs='+', action='extend', metavar='FILE', help='push only these existing project-relative files, without deletions or automatic merging')
    pushp.add_argument('--summary', required=True); pushp.add_argument('--prompt', default=''); pushp.add_argument('--next-steps', default='')
    pushp.add_argument('--allow-empty', action='store_true', help='save a checkpoint even if no files changed')
    pushp.add_argument('--no-merge', action='store_true', help='fail when the hub has newer work instead of merging it in')
    pushp.add_argument('--after-restore', action='store_true', help='the hub was put back from a backup: send this folder\'s version as a new save')
    pushp.add_argument('--remove-ignored', nargs='*', metavar='FILE', help='also delete files this folder ignores from the hub: the ones named (a folder ends in /), or every one; the copies here stay')
    sy = sub.add_parser('sync', help='combine newer work on the hub with local edits (three-way merge); pull refuses when there are local edits')
    how = sy.add_mutually_exclusive_group()
    how.add_argument('--mine', nargs='*', metavar='FILE', help='settle files changed on both sides: keep this folder\'s version')
    how.add_argument('--theirs', nargs='*', metavar='FILE', help='settle files changed on both sides: take the hub\'s version (yours is copied to .aihub/kept first)')
    how.add_argument('--resolved', nargs='*', metavar='FILE', help='settle files changed on both sides: you merged the hub\'s version (.aihub/conflicts/hub/) into them')
    sy.add_argument('--all', action='store_true', help='with --mine, --theirs or --resolved: every waiting file')

def _module_verbs(sub, status_hooks):
    """Verbs whose own options belong to their module (aihub.py task -h, skills -h, ...)."""
    for verb, text in (('task', 'prompt handoffs: send a task to another computer or a connector and get its answer back (aihub.py task -h)'),
                       ('skills', 'hub skills on this computer: sync the ones it follows, list, follow, unfollow (aihub.py skills -h)'),
                       ('backups', 'off-disk copies of the hub: fetch the encrypted copies the hub keeps for this computer, by hand or by itself (aihub.py backups -h)'),
                       ('worker-stack', 'Docker workers: bring the OpenCode stack folder and worker image up to date, or show how the last update went (aihub.py worker-stack -h)'),
                       ('deploys', 'Docker deploys: let the hub\'s owner deploy projects into Docker stacks on this computer, or stop it (aihub.py deploys docker on|off|status); let previews here be opened on other devices (aihub.py deploys previews on|off|status)'),
                       ('answers', 'answer the agents on this computer from any browser you are signed in to: their questions, and the commands they want to run (aihub.py answers on|off|status)'),
                       ('wake', 'let the hub have this computer woken when work waits for it, and let it wake your other computers on this network (aihub.py wake on|off|status)'),
                       ('undo', 'files back as they were before an agent worked in this folder: this computer keeps such moments for some days (aihub.py undo, undo show N, undo N, undo on|off|status)'),
                       ('unsaved', 'what is not saved yet in the project folders here, as the hub hears it: counts and times (aihub.py unsaved, unsaved on, unsaved off)'),
                       ('tools', 'the hub\'s list of tool servers and permissions, and the agents on this computer: what would change, and nothing without your yes here (aihub.py tools, tools apply, tools undo, tools report on|off, tools check, tools off)'),
                       ('signed-updates', 'take a client from the hub only when a key of yours signed it: key and sign on one computer, trust on the others (aihub.py signed-updates -h)'),
                       ('project-settings', 'the settings for coding agents that a project carries (hooks, tool servers, permissions): left out when an agent runs alone, until you allow them here (aihub.py project-settings -h)'),
                       ('find', 'an old conversation with an agent on this computer, by its words (aihub.py find WORDS, find open MARK); let the portal search here too: find on|off|status'),
                       ('talks', 'read the conversations with agents on this computer in Talk on the hub, and write back from any browser you are signed in to (aihub.py talks on|off|status)'),
                       ('rehearse', 'look at this computer as a setup would need it, in a blank folder, changing nothing; offline lets no connection leave it (aihub.py rehearse [--online] [--json])'),
                       ('plan-login', "Docker workers: sign Codex in with a device code, a ChatGPT sign-in of the worker's own kept on the hub (aihub.py plan-login -h)"),
                       ('worker-timings', 'Docker workers: how long attempts here spent in each step, median and 95th percentile (aihub.py worker-timings -h)'),
                       ('usage', 'token usage: backfill past Claude Code and Codex transcripts to the hub (aihub.py usage -h)')):
        sub.add_parser(verb, help=text).add_argument('rest', nargs=argparse.REMAINDER)
    for verb, text in MODULE_VERBS:
        sub.add_parser(verb, help=text, add_help=False).add_argument('rest', nargs=argparse.REMAINDER)
    hp = sub.add_parser('hook')
    hp.add_argument('client', choices=['claude', 'claude-prompt', 'codex', 'opencode', *status_hooks]); hp.add_argument('payload', nargs='?')

def split_verb(hub, argv):
    """(argv for build_parser, the verb's own arguments or None). For the verbs in OWN_OPTIONS everything after the verb goes to its module as
    written, so `aihub.py locks --mine` and `aihub.py lock -h` reach aihubclient/teamwork.py."""
    i = 0
    while i < len(argv):
        a = argv[i]
        if a == '--config': i += 2; continue
        if a.startswith('--config='): i += 1; continue
        return (argv[:i + 1], argv[i + 1:]) if a in OWN_OPTIONS else (argv, None)
    return argv, None
