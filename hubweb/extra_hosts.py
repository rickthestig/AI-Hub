"""More host names the MCP endpoint answers to (AI_EXTRA_HOSTS, off by default; docs/other-computers.md).

An MCP request is only taken when its Host header names an address this hub knows: the public address, this computer (localhost) and the gateway's
name for it. That stops a web page in a browser from reaching a hub on the same network under a name of its own (DNS rebinding). A hub used under
one more name, such as nas.lan or a private network's address, answers agents there with 421 until its owner names it here. Names only: every
request still needs a key, and nothing else about who may reach the hub changes."""
import os
import re

NAME = re.compile(r'(?=.{1,253}$)[A-Za-z0-9_](?:[A-Za-z0-9_.-]*[A-Za-z0-9_])?|\[[0-9A-Fa-f:.]+\]')


def parse(text):
    """(host names for the MCP allowlist, entries that are no host name) from a comma separated list. A name without a port counts on every port."""
    found, bad = [], []
    for entry in (x.strip() for x in str(text or '').split(',')):
        if not entry:
            continue
        host, _, port = entry.rpartition(':') if re.search(r'[^:\]]:\d+$|\]:\d+$', entry) else (entry, '', '')
        if not NAME.fullmatch(host):   # * and the like never: that would switch the check off
            bad.append(entry)
            continue
        for name in dict.fromkeys((host, host.lower())):
            found += [f'{name}:{port}'] if port else [name, name + ':*']
    return found, bad


def allowed():
    """The names AI_EXTRA_HOSTS adds. One the hub cannot read is told about and left out: a typing mistake must not keep the hub from starting."""
    found, bad = parse(os.environ.get('AI_EXTRA_HOSTS', ''))
    if bad:
        print('AI_EXTRA_HOSTS: left out ' + ', '.join(repr(b[:80]) for b in bad) + ' (give host names or IP addresses, such as nas.lan or 192.168.1.5)', flush=True)
    return found
