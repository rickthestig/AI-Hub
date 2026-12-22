"""The verbs and options of modelswitch.py. Part of modelswitch.py until client aihub-1.57.0. The command line is public (the hooks, the
receiver and people call these exact verbs and options), so they are only grouped here, never removed or renamed."""
import argparse


def build_parser(description):
    """The command line. It is public (the hooks, the receiver and people call these exact verbs and options), so the options are only
    grouped here (client aihub-1.57.0), never removed."""
    p = argparse.ArgumentParser(description=description, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest='cmd', required=True)
    _switch_verbs(sub); _handoff_verbs(sub); _other_verbs(sub)
    return p


def _switch_verbs(sub):
    """Choosing agents and switching between them when one runs out of usage."""
    d = sub.add_parser('detect'); d.add_argument('--models', action='store_true'); d.add_argument('--json', action='store_true')
    c = sub.add_parser('choose'); c.add_argument('--set', metavar='AGENT[:MODEL],...')
    c.add_argument('--mode', choices=['auto', 'desktop', 'terminal'],
                   help='auto (default): desktop app where one is registered, else the CLI in a terminal; desktop or terminal: only that')
    i = sub.add_parser('install'); i.add_argument('agent'); i.add_argument('--uninstall', action='store_true')
    h = sub.add_parser('hook'); h.add_argument('agent'); h.add_argument('--dry-run', action='store_true')
    n = sub.add_parser('now'); n.add_argument('--from', dest='from_agent', default=''); n.add_argument('--dir')
    n.add_argument('--reason', default='manual switch'); n.add_argument('--ask', action='store_true')
    n.add_argument('--new-window', action='store_true'); n.add_argument('--dry-run', action='store_true')
    n.add_argument('--back-in', type=float, metavar='HOURS', help='offer to switch back to --from after this many hours')
    n.add_argument('--session', default='', help="--from's conversation id, so switching back reopens that same conversation")
    n.add_argument('--transcript', default='', help="--from's transcript file (tells whether it continued by itself after the reset)")
    b = sub.add_parser('back'); b.add_argument('--dir'); b.add_argument('--yes', action='store_true')
    b.add_argument('--new-window', action='store_true', help='for a stand-in agent handing the task back: do the switch back in a terminal window')


def _handoff_verbs(sub):
    """Handing a task to another computer and picking one up here."""
    bw = sub.add_parser('back-wait'); bw.add_argument('--key', required=True)
    sub.add_parser('sent')
    se = sub.add_parser('send'); se.add_argument('--to', default='', metavar='DEVICE'); se.add_argument('--note', default='')
    se.add_argument('--agent', default=''); se.add_argument('--dir'); se.add_argument('--from', dest='from_agent', default='')
    se.add_argument('--with-conversation', action='store_true', help="also send this computer's latest conversation on the project, sealed for that computer "
                    '(the project must allow it and that computer must accept conversations; docs/conversation-carry.md)')
    se.add_argument('--without-conversation', action='store_true', help='do not send the conversation, even with "carry_conversations": "always" in switch.json')
    ca = sub.add_parser('carry', help='conversations that travel with handoffs: carry accept on|off, carry status, carry send')
    ca.add_argument('what', choices=('accept', 'status', 'send')); ca.add_argument('value', nargs='?', default='')
    ca.add_argument('--handoff', default='', help='carry send: the handoff to attach it to (default: the latest one of this project still waiting)')
    ca.add_argument('--agent', default='', help="carry send: that agent's latest conversation here (default: the latest of any agent)"); ca.add_argument('--dir')
    pk = sub.add_parser('pickup'); pk.add_argument('--id'); pk.add_argument('--dir'); pk.add_argument('--agent')
    pk.add_argument('--no-launch', action='store_true')
    pk.add_argument('--new-conversation', action='store_true', help='start a new conversation instead of carrying on the last one this computer had on the project')
    pk.add_argument('--background', action='store_true', help='use the known/default project folder without prompting')
    pk.add_argument('--headless', action='store_true', help='run the task unattended with the agent\'s non-interactive mode, save the result and report it')
    ov = sub.add_parser('overflow', help='where tasks go when every model on this computer is out of usage')
    ov.add_argument('--to', metavar='COMPUTER'); ov.add_argument('--agent', default='opencode'); ov.add_argument('--off', action='store_true')
    hm = sub.add_parser('handoff-model', help='preferred models of an agent for handoffs arriving here, e.g. handoff-model opencode "mistral large 4" "deepseek 4.1 flash"')
    hm.add_argument('agent'); hm.add_argument('models', nargs='*')
    sub.add_parser('inbox')


def _other_verbs(sub):
    """Running an agent, the status line, the usage guard and this computer's usage."""
    r = sub.add_parser('run'); r.add_argument('agent'); r.add_argument('args', nargs=argparse.REMAINDER)
    la = sub.add_parser('launch'); la.add_argument('--dir', required=True); la.add_argument('--from', dest='from_agent', default='')
    la.add_argument('--entry', default=''); la.add_argument('--session', default='')
    sub.add_parser('statusline')
    g = sub.add_parser('guard'); g.add_argument('agent', nargs='?', default='claude'); g.add_argument('--event', default='')
    sub.add_parser('status')
    us = sub.add_parser('usage', help="this computer's own usage stats per agent; --report tells the AI Hub about the agents that are out")
    us.add_argument('--agent', default='', help='only this agent (claude, codex, opencode, ...)')
    us.add_argument('--report', action='store_true', help='tell the AI Hub (usage_limit_hit) about each agent these stats show as out of usage')
    us.add_argument('--json', action='store_true')
