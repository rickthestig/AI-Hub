"""The question: show the three choices and return the key the user picks ("host", "local", "domain"), or None when there is no one to ask."""
import json
import sys
from pathlib import Path

CHOICES = json.loads((Path(__file__).resolve().parent / 'choices.json').read_text(encoding='utf-8'))


def describe():
    return '\n'.join(f"  {i}) {c['title']}\n     {c['text']}" for i, c in enumerate(CHOICES, 1))


def pick(answer):
    """Map an answer (a number or a key) to a key, or None."""
    answer = (answer or '').strip().lower()
    for i, c in enumerate(CHOICES, 1):
        if answer in (str(i), c['key']):
            return c['key']
    return None


def ask(read=input, interactive=None):
    interactive = sys.stdin.isatty() if interactive is None else interactive
    print('How do you want to run the AI Hub?\n' + describe())
    if not interactive:
        print('\nNo one to ask here: run again with the choice, e.g. python setup.py host')
        return None
    for _ in range(3):
        try:
            key = pick(read('Choose 1, 2 or 3: '))
        except EOFError:
            return None
        if key:
            return key
        print('Please type 1, 2 or 3.')
    return None
