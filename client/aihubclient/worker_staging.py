"""Staging an OpenCode attempt's patch for approval as a proposed change. When another task saved over the same lines of a notes file
meanwhile (AI_CONTEXT.md, a README, docs), the code is staged without those files and their edits go in the change's text (client
aihub-1.54.4). Part of project_worker.py until client aihub-1.57.0; project_worker.py still offers every name below."""
import re

NOTES = ('.md', '.markdown', '.txt', '.rst')

def _notes_file(path):
    return str(path).lower().endswith(NOTES)

def _stage(hub, task, revision, label, edits, report, checked):
    """Stage the worker's patch. aihub-1.54.4: when another task saved over the same lines of a notes file (AI_CONTEXT.md,
    a README, docs) while this one ran, stage the code without those files instead of throwing the whole run away. The
    left-out edits go in the change's text, so the item's review can add them. A clash in any other file still fails."""
    def propose(edits, body):
        return hub.api('propose_change', project_id=task['project'], base_revision=revision,
                       title=label + ' edits', edits=edits, body=body, worker_handoff=task['id'], **checked)
    try:
        return propose(edits, report), report
    except RuntimeError as e:
        message = str(e)
        if 'Conflict: nothing saved' not in message or checked:
            raise
        paths = {x['path'] for x in edits}
        listed = message.split('):', 1)[-1] if '(your base was' in message else message
        clashed = {p for p in paths if re.search(r'(?:^|; )\s*' + re.escape(p) + r'(?: \(edit \d+\))?: ', listed)}
        if not clashed or not all(_notes_file(p) for p in clashed) or '; and ' in listed.split('. Read those')[0]:
            raise
        kept = [x for x in edits if x['path'] not in clashed]
        if not kept or all(_notes_file(x['path']) for x in kept):
            raise
        dropped = [x for x in edits if x['path'] in clashed]
        text = '\n'.join(str(x.get('diff') or x.get('content') or x.get('new') or '') for x in dropped)
        report += ('\nLeft out because another task changed the same lines while this one ran: ' + ', '.join(sorted(clashed)) +
                   '. What this task wrote there (unified diff):\n' + text[:6000])
        hub.log('Staging ' + str(task.get('id', '')) + ' without notes files another task changed: ' + ', '.join(sorted(clashed)))
        return propose(kept, report[:19000]), report
