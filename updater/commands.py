"""The update.py verbs about your own changes and settings: conflicts, resolve and configure."""
from . import config, install_state, review, snapshot
from .flows import UP_TO_DATE, CONFLICTS


def conflicts(root, cfg, say=print, **hooks):
    """List what the last update stopped on, where to look at each file, and your answers so far."""
    stopped = review.read(root)
    if not stopped or not stopped['conflicts']:
        say('No update is waiting on conflicts.')
        return UP_TO_DATE
    target, saved = stopped['target'], review.answers(root)
    say(f"The update to {target['name']} ({target['version'].get('version', '')}) stopped on {len(stopped['conflicts'])} file(s) "
        f"changed both here and in the update ({stopped['made']}):")
    folder = snapshot.home(root) / review.REVIEW / 'files'
    for item in stopped['conflicts']:
        answer = saved.get(item['path'], {})
        still = answer.get('mine') == item['mine'] and answer.get('theirs') == item['theirs']
        say(f"  {item['path']}: {item['why']}" + (f" (answered: {answer['choice']})" if still else ''))
        if item['copies']:
            say(f"    compare: {', '.join(str(folder / (item['path'] + '.' + c)) for c in item['copies'])}")
    if stopped.get('kind') == 'git':
        say('This install is a Git checkout: merge with git, or answer every conflict with: python update.py apply --prefer mine|theirs')
    else:
        say('Answer each: python update.py resolve FILE --mine (keep yours) | --theirs (take the update\'s) | --merged '
            '(use FILE.merged after you edit out the conflict markers). Then: python update.py apply')
    return CONFLICTS


def resolve(root, cfg, name, choice, say=print, **hooks):
    """Keep your answer to one conflict; the next `apply` uses it."""
    item = review.answer(root, name, choice)
    words = {'mine': 'your version stays', 'theirs': "the update's version is installed", 'merged': 'your edited merge is installed'}
    say(f"{item['path']}: {words[choice]} when the update runs.")
    left = [c['path'] for c in review.read(root)['conflicts']
            if c['path'] != item['path'] and not _answered(review.answers(root), c)]
    say(f"Still to answer: {', '.join(left)}" if left else 'Every conflict has an answer. Install with: python update.py apply')
    return UP_TO_DATE


def _answered(saved, item):
    answer = saved.get(item['path'], {})
    return answer.get('mine') == item['mine'] and answer.get('theirs') == item['theirs']


def configure(root, cfg, changes, say=print, path=None, **hooks):
    """Set where updates come from (and other settings) in update.json; with no changes, show them."""
    if changes.get('kind'):   # a kind stands for several settings (config.KINDS)
        changes = {**changes, **config.for_kind(root, changes['kind'])}
    if changes:
        cfg = config.save(root, changes, path)
        say('Saved in ' + (str(path) if path else 'update.json') + '.')
    follows = {'release': 'its latest release', 'branch': 'every new commit pushed to '
               + (cfg['branch'] or 'its default branch'), 'auto': 'its latest release (or, with none, its default branch)'}
    say(f"Updates come from github.com/{cfg['repo']}: {follows[cfg['source']]}"
        + (f", folder {cfg['package_dir']}" if cfg['package_dir'] else '') + '.')
    say('This hub runs ' + ('without Docker (deploy/host/host.py)' if cfg['kind'] == 'host' else 'in Docker: ' + ' '.join(cfg['compose']))
        + (", from the hub's source." if cfg['layout'] == 'source' else '.'))
    say(f"Conflicts: {cfg['conflicts']}; automatic checks every {cfg['check_hours']} hour(s) (python update.py auto, from a timer); "
        f"installs by itself: {'yes' if cfg['auto_install'] else 'only when the portal says so' if cfg['hub_installs'] else 'no'}.")
    state = install_state.load(root)
    if state and state.get('ref'):
        say(f"Last installed: {state.get('name') or state['ref']}.")
    return UP_TO_DATE
