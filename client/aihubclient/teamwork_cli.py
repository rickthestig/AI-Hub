"""`aihub.py lock`, `unlock`, `locks` and `scratchpad`: their options and what each verb does (see teamwork.py). Part of teamwork.py until
client aihub-1.57.0; teamwork.py still offers every name below. The options are public (people and agents type them), so they are only
grouped here, never removed or renamed."""
import argparse
import os


def common(p, with_holder=True, with_agent=True):
    p.add_argument('--project', default='', metavar='ID', help='the hub project (default: the project of this folder)')
    p.add_argument('--json', action='store_true', help="print the hub's answer as JSON")
    if with_holder:
        p.add_argument('--session', default=os.environ.get('AIHUB_SESSION', ''), help='your agent session id, as given to agent_status (default $AIHUB_SESSION, else none: the same holder as this computer\'s push)')
    if with_agent:
        p.add_argument('--agent', default=os.environ.get('AIHUB_AGENT', '') or 'terminal', help='the agent\'s name shown with your locks and entries (default $AIHUB_AGENT, else "terminal")')

def section_args(p):
    p.add_argument('--lines', metavar='START-END', help='a section of the one PATH by line numbers (or write PATH:START-END)')
    p.add_argument('--heading', metavar='TEXT', help='a Markdown heading\'s section of the one PATH')

def parser(verb):
    if verb == 'lock':
        p = argparse.ArgumentParser(prog='aihub.py lock', description='Claim files, folders (ending in /) or sections of the project so others '
                                    'don\'t change them while you work. All or nothing; taking a lock you hold renews it.')
        p.add_argument('paths', nargs='+', metavar='PATH', help='a file, a folder, or PATH:START-END for lines of a text file')
        section_args(p)
        p.add_argument('--note', default='', help='what you are doing, shown with the lock')
        p.add_argument('--minutes', type=float, help='how long (the hub\'s default and longest apply, 15 and 120 unless the owner changed them)')
        p.add_argument('--wait', type=float, default=0, metavar='SECONDS', help='when someone else holds it, keep trying this long (at most 3600)')
        common(p)
    elif verb == 'unlock':
        p = argparse.ArgumentParser(prog='aihub.py unlock', description='Release your own locks: on these paths, by id, or with neither every one you hold in the project.')
        p.add_argument('paths', nargs='*', metavar='PATH', help='release your locks on exactly this path (a file or a folder)')
        p.add_argument('--id', action='append', default=[], metavar='LOCK_ID', help='release this lock (aihub.py locks shows ids); may be repeated')
        common(p, with_agent=False)
    elif verb == 'locks':
        p = argparse.ArgumentParser(prog='aihub.py locks', description='Who holds what in the project. * marks your own.')
        p.add_argument('--mine', action='store_true', help='only your own locks')
        p.add_argument('--ended', action='store_true', help='also the locks that ended in the last 7 days')
        common(p, with_agent=False)
    else:
        p = argparse.ArgumentParser(prog='aihub.py scratchpad', description='The project\'s scratchpad, where agents and people sharing it say what '
                                    'they are about to change. With no command it is read.')
        sub = p.add_subparsers(dest='kind', required=True)
        r = sub.add_parser('read', help='read the scratchpad (the default: aihub.py scratchpad --open is aihub.py scratchpad read --open)')
        r.add_argument('--open', action='store_true', help='only open intents and unanswered questions')
        r.add_argument('--since', default='', metavar='ID', help='only entries after this one (an sp_ id)')
        r.add_argument('--limit', type=int, default=20, help='how many of the newest entries (1 to 200, default 20)')
        common(r)
        i = sub.add_parser('intent', help='say you are about to change PATH... (closes when you push a change to them, post done, or it expires)')
        i.add_argument('paths', nargs='+', metavar='PATH')
        i.add_argument('-m', '--message', required=True, help='what you are about to do (- reads standard input)')
        section_args(i)
        i.add_argument('--minutes', type=float, help='how long it stays open (the hub\'s default is 60)')
        i.add_argument('--base', type=int, metavar='REV', help='the revision your change starts from (default: this folder\'s revision)')
        i.add_argument('--keep-open', action='store_true', help='stay open across several pushes; post done at the end')
        common(i)
        for kind, help_text in (('note', 'post a note, about PATH... when given'), ('question', 'ask the others something; it stays open until answered')):
            n = sub.add_parser(kind, help=help_text)
            n.add_argument('paths', nargs='*', metavar='PATH')
            n.add_argument('-m', '--message', required=True, help='the text (- reads standard input)')
            section_args(n)
            common(n)
        a = sub.add_parser('answer', help='answer a question (or reply to any entry)')
        a.add_argument('entry', metavar='ENTRY_ID', help='the sp_ id of the entry you answer')
        a.add_argument('-m', '--message', required=True, help='the answer (- reads standard input)')
        common(a)
        d = sub.add_parser('done', help='say you finished: closes your open intents (on PATH... or --id, or all of yours here)')
        d.add_argument('paths', nargs='*', metavar='PATH')
        d.add_argument('-m', '--message', help='what you saved (default "Done"; - reads standard input)')
        d.add_argument('--id', default='', metavar='ENTRY_ID', help='close only this intent of yours')
        section_args(d)
        common(d)
        c = sub.add_parser('check', help='will my change collide? Others\' locks, intents and saves on PATH... since your base revision')
        c.add_argument('paths', nargs='*', metavar='PATH', help='what you will change (default: the files changed in this folder)')
        section_args(c)
        c.add_argument('--base', type=int, metavar='REV', help='the revision your change starts from (default: this folder\'s revision)')
        common(c)
    return p

def main(hub, verb, argv):
    """aihub.py lock|unlock|locks|scratchpad ARGS."""
    argv = list(argv)
    if verb == 'scratchpad' and (not argv or (argv[0].startswith('-') and argv[0] not in ('-h', '--help'))):
        argv.insert(0, 'read')   # reading is the default
    args = parser(verb).parse_args(argv)
    if verb == 'scratchpad' and not hasattr(args, 'paths'):
        args.paths = []
    if getattr(args, 'limit', 20) is not None and not 1 <= getattr(args, 'limit', 20) <= 200:
        raise ValueError('--limit is 1 to 200')
    if getattr(args, 'minutes', None) is not None and args.minutes <= 0:
        raise ValueError('--minutes must be above 0')
    if getattr(args, 'wait', 0) and args.wait < 0:
        raise ValueError('--wait must be 0 or more seconds')
    {'lock': teamwork.lock, 'unlock': teamwork.unlock, 'locks': teamwork.locks, 'scratchpad': teamwork.scratchpad}[verb](hub, args)


# Last, so that either module can be imported first: teamwork.py imports the names above from here.
from . import teamwork
