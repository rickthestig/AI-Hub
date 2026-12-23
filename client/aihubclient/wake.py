"""Waking a sleeping computer when work waits for it (client aihub-1.97.0, hub 1.258.0; docs/other-computers.md).

`aihub.py wake on` on a computer says two things in its agent.json, "wake": {"be_woken": true, "send": true}: this computer may be woken, and it may wake
your other computers on its network. Off as installed; the hub never sets either.

- be_woken: at check-in the hub gets the hardware address and the network of the card that leads to it, cable or Wi-Fi, whether the system says that
  waking is armed (Linux; elsewhere not known), and whose quick tasks this computer runs without asking ("tasks" in agent.json), since only those are
  worth waking it for with nobody there. While a job from the hub runs here the computer is kept awake (awake()), or it would sleep again after a
  few minutes with nobody at it. The hold ends with the job, also when its process is killed.
- send: a `wake` task from the hub makes this computer send the usual wake signal (a magic packet: six bytes FF, then the hardware address 16 times) three
  times, by UDP to port 9 of the broadcast address of its OWN network, and nowhere else. The hub names only a try; this program asks it for the hardware
  address and refuses one that is not a single card's. So a hub gone bad can wake a computer, and no more.
- When both are off the hub is told once, and forgets what it knew: for the whole computer, so another AI Hub client here that still had it on switches
  itself off at its next check-in.
- Switching on takes a person at a terminal, as `aihub.py answers on` does (answers.by_a_person): an agent cannot do it by itself.

Nothing here listens, and nothing here is sent over the internet."""
import argparse
import contextlib
import hashlib
import ipaddress
import json
import os
import re
import shutil
import socket
import struct
import subprocess
import sys
import time
import urllib.parse
from pathlib import Path

PORT = 9
TIMES = 3
AGAIN = 86400            # seconds after which an unchanged report is sent again
NET = Path('/sys/class/net')
MAC = re.compile(r'(?:[0-9a-f]{2}:){5}[0-9a-f]{2}')
OFF = dict(be_woken=False, send=False)
GUESTS = ('virtio_net', 'hv_netvsc', 'vmxnet3', 'xen_netfront', 'vif')   # the card of a virtual machine (WSL's too): it looks like a real one, and no signal wakes the machine
LINKS = {'cable': 'its cable', 'wifi': 'Wi-Fi', 'virtual': 'a virtual card', '': 'its network card'}


def settings(hub):
    """What this computer's owner allowed here. Anything unclear is off."""
    try:
        conf = hub.agent_config().get('wake')
    except RuntimeError:
        conf = None
    return {k: isinstance(conf, dict) and conf.get(k) is True for k in OFF}


def clean_mac(value):
    """A hardware address of one card as aa:bb:cc:dd:ee:ff, or '' for anything else: not six bytes, all zero, broadcast or a group's."""
    s = str(value or '').strip().lower().replace('-', ':')
    if not MAC.fullmatch(s) or s == '00:00:00:00:00:00' or int(s[:2], 16) & 1:
        return ''
    return s


# ---- the card that leads to the hub ----------------------------------------------------------------------------------------------------------
def _own_address(host, port):
    """This computer's own address on the way to host. Connecting a UDP socket sends nothing."""
    with contextlib.suppress(OSError, UnicodeError), socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.connect((host, port))
        return s.getsockname()[0]
    return ''


def _read(path):
    try:
        return path.read_text(encoding='utf-8').strip()
    except (OSError, UnicodeError):
        return ''


def _linux_card(address):
    import fcntl
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        def ask(what, name):
            return socket.inet_ntoa(fcntl.ioctl(s.fileno(), what, struct.pack('256s', name.encode()[:15]))[20:24])
        for name in sorted(os.listdir(NET)):
            try:
                if ask(0x8915, name) != address:   # SIOCGIFADDR
                    continue
                mask = ask(0x891b, name)           # SIOCGIFNETMASK
            except OSError:
                continue
            return _linux_look(name, mask)
    return None


def _linux_look(name, mask):
    """A card's hardware address and kind from /sys/class/net. A bridge is looked at through the card in it: that one is asleep and hears."""
    real = NET / name
    if (real / 'brif').is_dir():
        real = next((NET / p.name for p in sorted((real / 'brif').iterdir()) if (NET / p.name / 'device').exists()), real)
    wifi = (real / 'wireless').exists() or (real / 'phy80211').exists()
    armed = {'enabled': 'yes', 'disabled': 'no'}.get(_read(real / 'device' / 'power' / 'wakeup'), '')
    device = (real / 'device').exists() and (real / 'device' / 'driver').resolve().name.replace('-', '_') not in GUESTS
    return dict(name=real.name, mac=_read(real / 'address'), mask=mask, link='wifi' if wifi else 'cable' if device else 'virtual', armed=armed)


def _run(argv):
    kw = dict(creationflags=0x08000000) if sys.platform == 'win32' else {}   # CREATE_NO_WINDOW
    return subprocess.run(argv, capture_output=True, text=True, timeout=30, stdin=subprocess.DEVNULL, errors='replace', **kw).stdout


def _windows_card(address):
    r = json.loads(_run(['powershell.exe', '-NoProfile', '-NonInteractive', '-Command',
                         f"$a=Get-NetIPAddress -IPAddress '{address}' -ErrorAction Stop | Select-Object -First 1; $n=Get-NetAdapter -InterfaceIndex $a.InterfaceIndex -ErrorAction Stop; "
                         # a virtual switch that shares a real card has that card's address: the real one is asleep and hears
                         "if($n.Virtual){$p=Get-NetAdapter -Physical -ErrorAction SilentlyContinue | Where-Object {$_.MacAddress -eq $n.MacAddress} | Select-Object -First 1; if($p){$n=$p}}; "
                         "@{name=$n.Name;mac=$n.MacAddress;prefix=$a.PrefixLength;kind=\"$($n.PhysicalMediaType)\";virtual=[bool]$n.Virtual} | ConvertTo-Json -Compress"]) or '{}')
    kind = str(r.get('kind') or '')
    return dict(name=str(r.get('name') or ''), mac=r.get('mac'), mask=int(r.get('prefix') or 0), armed='',
                link='virtual' if r.get('virtual') else 'wifi' if '802.11' in kind else 'cable' if '802.3' in kind else '')


def _mac_card(address):
    for part in re.split(r'\n(?=\S)', _run(['ifconfig'])):
        m = re.search(r'^\s+inet ' + re.escape(address) + r' netmask 0x([0-9a-f]{8})', part, re.M)
        if not m:
            continue
        name = part.split(':', 1)[0]
        ether = re.search(r'^\s+ether ([0-9a-f:]{17})', part, re.M)
        port = re.search(r'Hardware Port: (.*)\nDevice: ' + re.escape(name) + r'\n', _run(['networksetup', '-listallhardwareports']) + '\n')
        return dict(name=name, mac=ether and ether[1], mask=str(ipaddress.IPv4Address(int(m[1], 16))), armed='',
                    link='' if not port else 'wifi' if 'wi-fi' in port[1].lower() or 'airport' in port[1].lower() else 'cable')
    return None


def card(hub):
    """The network card that leads to the hub, or to the internet when the hub is reached through something else (this computer itself, a VPN, with a
    hardware address of its own or without): {name, mac, address, net, broadcast, link, armed}, or None. A virtual card only where neither way has a real one."""
    look = _windows_card if sys.platform == 'win32' else _mac_card if sys.platform == 'darwin' else _linux_card
    where = []
    with contextlib.suppress(Exception):
        u = urllib.parse.urlsplit(hub.load(hub.CONFIG)['url'])
        where.append((u.hostname, u.port or 443))
    where.append(('192.0.2.1', 9))   # an address that stands for "somewhere outside" (RFC 5737): nothing is sent to it
    tried, virtual = set(), None
    for host, port in where:
        address = _own_address(host, port)
        if not address or address in tried or ipaddress.IPv4Address(address).is_loopback:
            continue
        tried.add(address)
        try:
            found = look(address)
            mac = clean_mac(found and found['mac'])
            net = ipaddress.IPv4Network(f"{address}/{found['mask']}", strict=False) if mac else None
        except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
            continue
        if mac and 8 <= net.prefixlen <= 30:
            got = dict(name=found['name'][:40], mac=mac, address=address, net=str(net), broadcast=str(net.broadcast_address), link=found['link'], armed=found['armed'])
            if got['link'] != 'virtual':
                return got
            virtual = virtual or got
    return virtual


# ---- telling the hub -------------------------------------------------------------------------------------------------------------------------
def _mark(hub):
    return hub.CONFIG.with_name('wake.json')


def _hub_and_key(hub):
    """Which hub and key a report went to, as a hash: after pairing again nothing is known there."""
    conf = hub.load(hub.CONFIG)
    return hashlib.sha256(f"{conf.get('url')}\n{conf.get('token')}".encode()).hexdigest()[:20]


def takes(hub):
    """Whose quick tasks run here without a question (tasks.trusted): names in small letters, ['*'] for anyone's, [] when this computer asks or takes none."""
    try:
        conf = hub.agent_config().get('tasks')
    except RuntimeError:
        conf = None
    if not isinstance(conf, dict) or conf.get('mode') != 'auto' or not isinstance(conf.get('from'), list):
        return []
    names = sorted({x.strip().casefold()[:120] for x in conf['from'] if isinstance(x, str) and x.strip()})
    return ['*'] if '*' in names else names[:50]


def told(hub, here, on):
    """What the hub gets: only what each switch needs."""
    if not here or not (on['be_woken'] or on['send']):
        return {}
    data = dict(send=on['send'], be_woken=on['be_woken'] and here['link'] != 'virtual', net=here['net'], card=here['name'], link=here['link'])
    if data['be_woken']:
        data.update(mac=here['mac'], armed=here['armed'], takes=takes(hub))
    return data if data['be_woken'] or data['send'] else {}


def _last(hub):
    try:
        last = hub.load(_mark(hub))
    except (OSError, ValueError):
        last = {}
    return last if isinstance(last, dict) else {}


def report(hub):
    """Tell the hub what this computer allows, when that, the key or the hub changed, or once a day; once more when nothing is allowed any more, so the
    hub forgets it. Returns whether the hub took it; None when there was nothing to say."""
    on = settings(hub)
    if not on['be_woken'] and not on['send'] and not _mark(hub).exists():
        return None
    last, data = _last(hub), {}
    sent, asked, to = last.get('sent') if isinstance(last.get('sent'), dict) else {}, last.get('asked') is True, _hub_and_key(hub)
    if on['be_woken'] or on['send']:
        here = card(hub)
        if not here:
            return None   # no card found this time (offline, a look that failed): what the hub has stays, and so does what a person chose there
        if here['link'] == 'virtual' and sent and sent.get('link') != 'virtual' and not asked and all(sent.get(k) is on[k] for k in OFF):
            if last.get('to') != to:
                return None
            data = sent   # only a VPN's card just now, where there was a real one: the same, said again once a day so that the hub does not forget it
        else:
            data = told(hub, here, on)
        if not data:
            return None
        if not asked and sent == data and last.get('to') == to and 0 <= time.time() - (last.get('at') or 0) < AGAIN:
            return None
    try:
        got = hub.api('wake_report', data=dict(data, asked=True) if asked and data else data)
    except RuntimeError as e:
        if 'Unknown operation' not in str(e):
            raise
        if not data:
            _forget(hub)
        return False   # a hub before 1.258.0 knows nothing of this, and has nothing to forget
    if data and isinstance(got, dict) and got.get('off') is True:
        conf = hub.agent_config()
        conf.pop('wake', None)
        hub.save(hub.AGENT_CONFIG, conf)
        _forget(hub)
        hub.log('Waking is off now for this AI Hub client too: it was switched off on this computer in another one. On again: aihub.py wake on')
        return None
    if data:
        hub.save(_mark(hub), dict(sent=data, at=time.time(), to=to))
    else:
        _forget(hub)
    return True


def _forget(hub):
    with contextlib.suppress(OSError):
        _mark(hub).unlink()


def report_wake(hub):
    """At check-in. A fault here is logged, never fatal."""
    try:
        report(hub)
    except Exception as e:
        hub.log('Waking: ' + (str(e) or repr(e))[:200])


# ---- sending the signal ----------------------------------------------------------------------------------------------------------------------
def signal(mac):
    mac = clean_mac(mac)
    if not mac:
        raise RuntimeError('That is not the hardware address of one network card, so nothing was sent')
    return b'\xff' * 6 + bytes.fromhex(mac.replace(':', '')) * 16


def send(mac, here):
    """The wake signal, on the network of `here` (card()) alone."""
    packet = signal(mac)
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        s.bind((here['address'], 0))
        for n in range(TIMES):
            if n:
                time.sleep(0.2)
            s.sendto(packet, (here['broadcast'], PORT))


def task(hub, task, conf):
    """A `wake` task: its name is the hub's id of the try, and nothing else in it counts."""
    if not settings(hub)['send']:
        return 'skipped', 'This computer sends no wake signals (aihub.py wake on, there)'
    here = card(hub)
    if not here:
        return 'failed', 'This computer found no network card of its own to send from'
    want = hub.api('wake_target', id=str(task.get('name') or ''))
    if want.get('net') != here['net']:
        return 'skipped', 'This computer is on another network than that one now'
    send(want.get('mac'), here)
    return 'done', f"Signal sent on {here['net']} ({here['name']})"


# ---- staying awake while a job runs ----------------------------------------------------------------------------------------------------------
def _hold():
    """Keep this computer from going to sleep. Returns what lets go of it. Every way ends by itself when this process ends, however it does."""
    if sys.platform == 'win32':
        import ctypes
        state = ctypes.windll.kernel32.SetThreadExecutionState
        if not state(0x80000001):   # ES_CONTINUOUS | ES_SYSTEM_REQUIRED, for this thread
            raise RuntimeError('Windows did not take it')
        return lambda: state(0x80000000)
    if sys.platform == 'darwin':
        argv, pipe = ['caffeinate', '-i', '-w', str(os.getpid())], subprocess.DEVNULL
    else:
        argv, pipe = ['systemd-inhibit', '--what=sleep', '--who=AI Hub', '--why=Work from the hub runs here', '--mode=block', 'cat'], subprocess.PIPE   # cat ends when this process no longer holds the other end
    proc = subprocess.Popen(argv, stdin=pipe, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def let_go():
        if proc.stdin:
            with contextlib.suppress(OSError):
                proc.stdin.close()
        else:
            proc.terminate()
        try:
            proc.wait(10)
        except subprocess.TimeoutExpired:
            proc.kill(); proc.wait(10)
    return let_go


@contextlib.contextmanager
def awake(hub):
    """While a job from the hub runs on a computer that may be woken, it does not go back to sleep. Never stops the job."""
    let_go = None
    if settings(hub)['be_woken']:
        try:
            let_go = _hold()
        except Exception as e:
            hub.log('This computer may fall asleep during the job: ' + (str(e) or repr(e))[:200])
    try:
        yield
    finally:
        if let_go:
            with contextlib.suppress(Exception):
                let_go()


def can_hold():
    """'' when this computer can be kept awake during a job, else why not."""
    if sys.platform == 'win32':
        return ''
    tool = 'caffeinate' if sys.platform == 'darwin' else 'systemd-inhibit'
    if not shutil.which(tool):
        return f'{tool} is not on this computer, so it may fall asleep during a job'
    if tool == 'systemd-inhibit':
        try:
            r = subprocess.run([tool, '--what=sleep', '--who=AI Hub', '--why=Looking whether this works', '--mode=block', 'true'], capture_output=True, text=True, timeout=20, stdin=subprocess.DEVNULL)
        except (OSError, subprocess.SubprocessError) as e:
            return f'systemd-inhibit does not work here ({e}), so this computer may fall asleep during a job'
        if r.returncode:
            return 'systemd-inhibit is not allowed here' + (': ' + r.stderr.strip()[:160] if r.stderr.strip() else '') + ', so this computer may fall asleep during a job'
    return ''


# ---- aihub.py wake ---------------------------------------------------------------------------------------------------------------------------
def _say(hub, on, here):
    if not on['be_woken'] and not on['send']:
        print('Waking is off here: this computer is not woken and wakes no other. Turn it on: aihub.py wake on')
        return
    if not here:
        print('No network card of its own was found on this computer, so waking cannot work here.')
        return
    if on['be_woken'] and here['link'] == 'virtual':
        print(f"{here['name']} is a virtual card, so a signal cannot wake this computer over it.")
    elif on['be_woken']:
        print(f"This computer can be woken over {LINKS[here['link']]} ({here['name']}, hardware address ending in {here['mac'][-5:]}), from another computer of yours on {here['net']}.")
        if here['link'] == 'wifi':
            print('Few computers wake over Wi-Fi. A cable is surer.')
        if here['armed'] == 'no':
            print(f"The system says that waking is not armed on this card yet. Until the next start: sudo ethtool -s {here['name']} wol g")
        elif not here['armed']:
            print('Whether waking is armed is not known here: look for "Wake on LAN" in the settings of the network card and in the BIOS or UEFI.')
        why = can_hold()
        print(why if why else 'While a job from the hub runs, it stays awake.')
        if not takes(hub):
            print('Quick tasks do not wake it by themselves: this computer asks before it runs one (agent.json "tasks"), and nobody may be there. Wake it in the portal still works.')
    if on['send']:
        print(f"It may wake your other computers on this network ({here['net']}).")
    print('Off again: aihub.py wake off')


def main(hub, argv):
    p = argparse.ArgumentParser(prog='aihub.py wake', description='Let the hub have this computer woken when work waits for it, and let it wake your other computers on this network. '
                                'Off as installed. The signal goes out on your own network only, from one of your computers to another. Switching it on takes a person at a terminal.')
    p.add_argument('what', nargs='?', default='status', choices=['on', 'off', 'status'])
    p.add_argument('--only', choices=['send', 'be-woken'], help='with on: only wake others, or only be woken')
    args = p.parse_args(argv)
    if args.only and args.what != 'on':
        raise RuntimeError('--only goes with on')
    here = None
    if args.what == 'on':
        hub.client_part('answers').by_a_person()   # from here on others can switch this computer on: a person's choice, never an agent's
    if args.what != 'status':
        on = dict(OFF) if args.what == 'off' else dict(be_woken=args.only != 'send', send=args.only != 'be-woken')
        if args.what == 'on':
            here = card(hub)
            if not here:
                raise RuntimeError('No network card of its own was found on this computer, so waking cannot work here. Nothing was changed')
            if here['link'] == 'virtual' and on['be_woken']:
                if not on['send']:
                    raise RuntimeError(f"{here['name']} is a virtual card, so a signal cannot wake this computer over it. Nothing was changed")
                print(f"{here['name']} is a virtual card, so a signal cannot wake this computer over it. It may still wake others.")
                on['be_woken'] = False
        conf = hub.agent_config()
        if args.what == 'off':
            conf.pop('wake', None)
        else:
            conf['wake'] = on
        # `asked` stays until the hub took it: what is said here counts for the whole computer. Off is told even where this client never had it on: an earlier one may have
        hub.save(_mark(hub), dict(_last(hub), asked=args.what == 'on'))
        hub.save(hub.AGENT_CONFIG, conf)
    on = settings(hub)
    if on['be_woken'] or on['send']:
        here = here or card(hub)
    _say(hub, on, here)
    if args.what == 'status':
        return
    try:
        took = report(hub)
    except (RuntimeError, OSError) as e:
        print(f'The hub could not be told now ({e}). It is told at the next check-in.')
        return
    if took is False and args.what == 'on':
        print('This hub does not wake computers yet (that needs hub 1.258.0). It is told when it can.')
    elif took:
        print('The hub knows it now.' if args.what == 'on' else 'The hub forgot this computer, and wakes it no more.')
