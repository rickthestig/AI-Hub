"""Opening an agent for modelswitch.py: its desktop app through a link, or its CLI in a new terminal window.

Moved out of modelswitch.py when the client was split (client aihub-1.17.0). Every function takes `ms`, the running modelswitch
program, and reads its settings and helpers through it (ms.CONFIG, ms.api, ...): those are the live values, so tests can
patch them on modelswitch. modelswitch.py keeps a function under each of these names that loads this module and passes itself.
"""
import hashlib
import html
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
from pathlib import Path
from urllib.parse import quote as urlquote
from urllib.parse import urlencode

# Windows runs a .cmd or .bat program (an npm shim such as claude.cmd or codex.cmd) through cmd.exe, which reads its command line again: a
# newline ends it, and quotes, %, !, ^, &, |, <, > or parentheses in an argument can start other commands (Python's subprocess cannot quote
# for cmd.exe). So such a program gets only arguments cmd_safe passes, and the hand-off text itself waits in a file (client aihub-1.26.1).


def via_cmd(ms, program):
    """True when Windows would run this program through cmd.exe: a .cmd or .bat file."""
    return os.name == 'nt' and str(program or '').lower().endswith(('.cmd', '.bat'))


def cmd_safe(ms, arg):
    """True when cmd.exe cannot misread arg: only letters, digits, spaces and _ . : / \\ @ + ~ # { } [ ] ' -"""
    return re.fullmatch(r"[\w .:/\\@+~#{}\[\]'-]*", str(arg)) is not None


def prompt_file_for(ms, root):
    folder = root / '.aihub' if (root / '.aihub').is_dir() else ms.STATE_DIR
    folder.mkdir(parents=True, exist_ok=True)
    return folder / 'handoff-prompt.txt'


def pointer(ms, root, prompt_file):
    """One short line as the opening prompt: no newlines or separators for cmd.exe or a terminal launcher to misread."""
    return f'Continue the coding task in {root}. First read {prompt_file} which contains the handoff and current request.'


def cmd_argv(ms, spec, entry, session, line, program):
    """argv for an agent that cmd.exe runs, with `line` as its opening prompt when every argument is safe for cmd.exe, else without it
    (passed False: the caller hands the prompt over another way). A model name or session id cmd.exe could misread is refused."""
    argv, passed = ms.build_argv(spec, entry, line, session)
    argv[0] = program
    if passed and all(ms.cmd_safe(a) for a in argv[1:]):
        return argv, True
    argv, _ = ms.build_argv({**spec, 'prompt': None}, entry, '', session)
    argv[0] = program
    for arg in argv[1:]:
        if not ms.cmd_safe(arg):
            raise OSError(f'{program} runs through cmd.exe, which could misread the argument {arg!r}; it was not started')
    return argv, False


def start_desktop(ms, spec, entry, prompt, root):
    """Open the standalone app; never silently substitute a CLI."""
    desktop = spec.get('desktop') or {}
    folder = root / '.aihub' if (root / '.aihub').is_dir() else ms.STATE_DIR / 'handoffs' / hashlib.sha256(str(root).encode()).hexdigest()[:16]
    folder.mkdir(parents=True, exist_ok=True)
    prompt_file = folder / 'handoff-prompt.txt'
    prompt_file.write_text(prompt + '\n', encoding='utf-8')
    if not ms.desktop_available(spec):
        raise RuntimeError(f"{spec['name']} desktop app is not available. Install/register its desktop launcher. "
                           f'Continuation prompt saved in {prompt_file}. No terminal fallback was launched.')
    command = desktop.get('command')
    if isinstance(command, dict):
        command = command.get(sys.platform)
    if command:
        values = {'{path}': str(root), '{prompt}': prompt, '{prompt_file}': str(prompt_file)}
        if ms.via_cmd(shutil.which(command[0]) or command[0]):
            # cmd.exe runs this launcher: the prompt itself never goes on its command line (see cmd_safe).
            values['{prompt}'] = ms.pointer(root, prompt_file)
            for key in ('{path}', '{prompt_file}'):
                if key in command and not ms.cmd_safe(values[key]):
                    raise RuntimeError(f"{spec['name']} desktop launcher runs through cmd.exe, which could misread {values[key]!r}. "
                                       f'Continuation prompt saved in {prompt_file}.')
            if not ms.cmd_safe(values['{prompt}']):
                command = [arg for arg in command if arg != '{prompt}']
        argv = [values.get(arg, arg) for arg in command]
        passed = '{prompt}' in command or '{prompt_file}' in command
        kwargs = dict(cwd=str(root), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        if sys.platform == 'win32':
            kwargs['creationflags'] = 0x00000008 | 0x00000200
        else:
            kwargs['start_new_session'] = True
        process = subprocess.Popen(argv, **kwargs)
        try:
            code = process.wait(timeout=.5)
        except subprocess.TimeoutExpired:
            code = 0
        if code:
            raise RuntimeError(f"{spec['name']} desktop launcher exited with status {code}; prompt saved in {prompt_file}")
        if not passed:
            copied = ms.to_clipboard(prompt)
            print(('Paste the continuation prompt from the clipboard.' if copied else f'Copy the continuation prompt from {prompt_file}.'))
    else:
        # Official app deep links prefill the composer; they do not submit it.
        # Keep URLs short for Windows ShellExecute; the full prompt stays local.
        initial = f'Continue the coding task in {root}. First read {prompt_file}; it contains the handoff and current request.'
        scheme = desktop.get('scheme')
        if scheme == 'codex':
            # /new works on the Windows desktop build where /threads/new was ignored.
            url = 'codex://new?' + urlencode({'path': str(root), 'prompt': initial}, quote_via=urlquote)
        elif scheme == 'claude':
            # Claude's Code composer, not a regular chat or the terminal CLI.
            url = 'claude://code/new?' + urlencode({'folder': str(root), 'q': initial}, quote_via=urlquote)
        else:
            raise RuntimeError(f'Unsupported desktop URL scheme: {scheme}')
        if sys.platform == 'win32':
            os.startfile(url)
        else:
            subprocess.run(['xdg-open', url], check=True, timeout=15,
                           stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        print('Desktop app requested with workspace and continuation text. Press Send in the app to continue.')
        if scheme == 'claude':
            print('Claude Desktop asks you to confirm the linked workspace folder before using it.')
    if entry.get('model'):
        print(f"Select model {entry['model']} in the desktop app; CLI model flags are not passed to it.")
    return 0


def build_argv(ms, spec, entry, prompt, session=''):
    """Command line for an agent. Returns (argv, prompt_was_passed). session: a conversation id to resume (the agent's `resume` flags),
    or LAST_SESSION for its most recent conversation in the working folder (its `continue_` flags)."""
    argv = [spec['bin']]
    if entry.get('model') and spec.get('model'):
        argv += [a.replace('{model}', entry['model']) for a in spec['model']]
    if session == ms.LAST_SESSION:
        argv += list(spec.get('continue_') or [])
    elif session and spec.get('resume'):
        argv += [a.replace('{session}', session) for a in spec['resume']]
    argv += list(spec.get('args') or [])
    if spec.get('prompt') is None:
        return argv, False
    return argv + [a.replace('{prompt}', prompt) for a in spec['prompt']], True


def to_clipboard(ms, text):
    for tool in (['wl-copy'], ['xclip', '-selection', 'clipboard'], ['xsel', '-ib'], ['pbcopy'], ['clip.exe']):
        if shutil.which(tool[0]):
            try:
                subprocess.run(tool, input=text.encode(), timeout=5, check=True,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                return True
            except (OSError, subprocess.SubprocessError):
                continue
    return False


def notify(ms, title, text):
    if shutil.which('notify-send'):
        try:
            subprocess.run(['notify-send', '-a', 'AI Hub', '--', html.escape(str(title), quote=False), html.escape(str(text), quote=False)], timeout=5,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except (OSError, subprocess.SubprocessError):
            pass


def terminal_command(ms, conf, cwd, inner):
    """Wrap `inner` so it opens in a new terminal window. None if no terminal can be found."""
    custom = conf.get('terminal') or os.environ.get('AIHUB_TERMINAL')
    if custom:
        if sys.platform == 'win32' and isinstance(custom, str):
            raise RuntimeError('On Windows, set terminal to a JSON argument list, e.g. '
                               '["wt.exe", "-w", "new", "new-tab"], so paths with spaces stay intact.')
        return (shlex.split(custom) if isinstance(custom, str) else list(custom)) + inner
    if sys.platform == 'win32':
        if shutil.which('wt.exe'):
            return ['wt.exe', '-w', 'new', 'new-tab', '-d', str(cwd)] + inner
        # Popen gives this Python helper its own visible console. Avoid cmd/start:
        # shell metacharacters in paths must remain literal arguments.
        return list(inner)
    if sys.platform == 'darwin':
        script = f'tell application "Terminal" to do script {json.dumps("cd " + shlex.quote(str(cwd)) + " && " + shlex.join(inner), ensure_ascii=False)}'
        return ['osascript', '-e', script, '-e', 'tell application "Terminal" to activate']
    for prefix in (['xdg-terminal-exec'], ['foot'], ['alacritty', '-e'], ['kitty'], ['ghostty', '-e'],
                   ['wezterm', 'start', '--'], ['gnome-terminal', '--'], ['konsole', '-e'], ['xterm', '-e']):
        if shutil.which(prefix[0]):
            return prefix + inner
    return None


def spawn_window(ms, conf, cwd, inner):
    argv = ms.terminal_command(conf, cwd, inner)
    if not argv:
        return False
    kwargs = dict(cwd=str(cwd), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if sys.platform == 'win32':
        kwargs['creationflags'] = 0x00000010  # CREATE_NEW_CONSOLE; incompatible with DETACHED_PROCESS
        if argv == list(inner):
            # The helper is itself the visible console application in this fallback.
            # DEVNULL handles would make it unable to interact with the user.
            for stream in ('stdin', 'stdout', 'stderr'):
                kwargs.pop(stream)
    else:
        kwargs['start_new_session'] = True  # must outlive the hook that started it
    try:
        process = subprocess.Popen(argv, **kwargs)
        try:
            code = process.wait(timeout=0.5)
        except subprocess.TimeoutExpired:
            return True  # a window-owning process normally remains running
        if code != 0:
            ms.say(f'Terminal launcher exited with status {code}; no window launch was confirmed.')
            return False
    except OSError as e:
        ms.say('Could not open a terminal:', e)
        return False
    return True


def start_in_window(ms, conf, spec, entry, prompt, root, session=''):
    """Open a terminal agent in its own terminal window: for a background caller that has no terminal to hand over. session: a conversation
    to carry on (see build_argv)."""
    prompt_file = ms.prompt_file_for(root)
    prompt_file.write_text(prompt + '\n', encoding='utf-8')
    # One short line as the opening prompt; the full text stays in the file. On Windows the line passes Windows Terminal (where ; starts
    # another tab) and, for a .cmd agent, cmd.exe: a line either could misread is not passed (the prompt goes on the clipboard).
    program = ms.agent_bin(spec) or spec['bin']  # the window does not get a shell's PATH
    if os.name == 'nt':
        argv, passed = ms.cmd_argv(spec, entry, session, ms.pointer(root, prompt_file), program)
    else:
        argv, passed = ms.build_argv(spec, entry, ms.pointer(root, prompt_file), session)
        argv[0] = program
    if not passed:
        ms.to_clipboard(prompt)
    if not ms.spawn_window(conf, root, argv):
        raise RuntimeError(f"No terminal window could be opened for {spec['name']}. Set \"terminal\" in {ms.SWITCH_CONFIG} "
                           f'to your terminal command. Continuation prompt saved in {prompt_file}.')
    print(f"{spec['name']} opened in a terminal window." + ('' if passed else f' Paste the continuation prompt (clipboard, or {prompt_file}).'))
    return 0


def start_agent(ms, spec, entry, prompt, root, session='', background=False):
    """Open the agent's desktop app, or replace this process with its CLI (run it and return its status on Windows).
    background: there is no terminal here, so a CLI gets a terminal window of its own."""
    conf = ms.load_config()
    kind = ms.launch_kind(conf, spec)
    if kind == 'desktop' or (kind is None and conf['launch_mode'] == 'desktop'):
        return ms.start_desktop(spec, entry, prompt, Path(root))
    if background:
        return ms.start_in_window(conf, spec, entry, prompt, Path(root), session)
    argv, passed = ms.build_argv(spec, entry, prompt, session)
    argv[0] = ms.agent_bin(spec) or argv[0]
    if ms.via_cmd(argv[0]):
        # cmd.exe would cut the hand-off at its first newline and could run text from it: the agent gets one line pointing at the file.
        prompt_file = ms.prompt_file_for(root)
        prompt_file.write_text(prompt + '\n', encoding='utf-8')
        argv, passed = ms.cmd_argv(spec, entry, session, ms.pointer(root, prompt_file), argv[0])
        if passed:
            print(f"{spec['name']} starts with a short opening prompt; the full continuation prompt is in {prompt_file}")
    if not passed:
        prompt_file = ms.prompt_file_for(root)
        prompt_file.write_text(prompt + '\n', encoding='utf-8')
        copied = ms.to_clipboard(prompt)
        print(f"\n{spec['name']} cannot be started with an opening prompt from here.")
        print(('The continuation prompt is on the clipboard: paste it as your first message.' if copied
               else 'Copy the continuation prompt below as your first message.') + f'\nIt is also saved in {prompt_file}\n')
        print(prompt + '\n')
        if sys.stdin.isatty():
            input(f"Press Enter to open {spec['name']}... ")
    os.chdir(root)
    if os.name == 'nt':
        return subprocess.call(argv)
    os.execvp(argv[0], argv)


def launch(ms, root, exhausted, entry_text, session=''):
    """Runs in the terminal the user will work in: refresh from the hub, settle the choice, start the agent."""
    conf = ms.load_config()
    reg = ms.registry(conf)
    root = Path(root).resolve()
    enrolled = (root / '.aihub' / 'state.json').exists()
    record = ms.load_state().get(hashlib.sha256(str(root).encode()).hexdigest()[:16]) or {}
    print(f"AI Hub model switch - {reg.get(exhausted, {}).get('name', exhausted or 'previous agent')} ran out"
          f" ({record.get('reason', 'manual switch')})\nFolder: {root}")
    backup_line = 'not an AI Hub project: nothing backed up'
    if enrolled:
        state = ms.aihub.load(root / '.aihub' / 'state.json')
        backup_line = f"project {state['project']}, local revision {state['revision']}"
        if (root / '.aihub' / 'pending.json').exists() or record.get('backup_ok') is False:
            print('WARNING: the backup before this switch did not complete. The work is in this folder only; run `aihub.py retry`.')
            backup_line += ' (last backup FAILED, work is local only)'
        else:
            try:  # import the saved state: brings resume.md up to date and any newer checkpoint from another device
                ms.aihub.pull(root)
            except Exception as e:
                print(f'Could not refresh from the hub ({e}); continuing with the local files, which are the newest copy.')
    entry = ms.parse_entry(entry_text) if entry_text else None
    if entry and entry['agent'] not in {k for k, _, _ in ms.detect(conf)}:
        print(f"{entry['agent']} is not installed any more.")
        entry = None
    if not entry:
        if not sys.stdin.isatty():
            raise RuntimeError('No next model is configured; run: modelswitch.py choose')
        conf['chain'] = ms.ask_chain(conf, exhausted)
        if input('Remember this choice for next time? [Y/n] ').strip().lower() not in ('n', 'no'):
            ms.aihub.save(ms.SWITCH_CONFIG, conf)
        entry = ms.pick_next(conf, exhausted, set(), {k for k, _, _ in ms.detect(conf)}) or conf['chain'][0]
    spec = reg[entry['agent']]
    note = Path(record.get('note') or (root / '.aihub' / 'handoff.md'))
    info = {'from': exhausted or '', 'from_label': reg.get(exhausted, {}).get('name', exhausted or 'another agent'),
            'reason': record.get('reason', 'manual switch'), 'root': str(root), 'backup': backup_line + '.'}
    prompt = ms.continuation_prompt(info, note, enrolled)
    print(f'\nOpening {ms.entry_label(entry, reg)}...\n')
    if entry['agent'] != exhausted:
        session = ''  # the conversation id belongs to the agent that ran out; another CLI cannot open it
    try:
        return ms.start_agent(spec, entry, prompt, root, session)
    except OSError as e:
        print(f"Could not start {spec['bin']}: {e}\nStart another agent yourself and give it this prompt:\n\n{prompt}\n")
        if sys.stdin.isatty():
            input('Press Enter to close. ')
        return 1


def spawn_detached(ms, argv):
    """Start a helper that outlives this process (the hook returns at once; the helper waits for the reset time)."""
    kwargs = dict(stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if os.name == 'nt':
        kwargs['creationflags'] = 0x00000008 | 0x00000200
    else:
        kwargs['start_new_session'] = True
    try:
        subprocess.Popen(argv, **kwargs)
    except OSError as e:
        ms.say('Could not schedule the switch back:', e)
