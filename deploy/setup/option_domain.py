"""Option 3, Docker with your own domain: write .env for compose.standalone.yaml from the domain you give, then offer to start it.
Input: a shell.Shell. Output: exit code. The router needs TCP 80 and 443 forwarded to this computer (deploy/standalone/README.md)."""
import re

import record

COMPOSE = ['docker', 'compose', '-f', 'compose.standalone.yaml']
NAME = re.compile(r'^(?=.{4,253}$)([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,}$')


def valid_domain(text):
    """A DNS name with at least one dot, no scheme, no path, not a bare IP address (passkeys need a name)."""
    return bool(NAME.match(text.strip().lower()))


def env_text(template, domain):
    """The template with the domain and origin filled in."""
    text = re.sub(r'(?m)^AI_HUB_DOMAIN=.*$', 'AI_HUB_DOMAIN=' + domain, template)
    return re.sub(r'(?m)^AI_HUB_ORIGIN=.*$', 'AI_HUB_ORIGIN=https://' + domain, text)


def run(sh):
    if not sh.docker_ready():
        return 1
    domain = sh.ask('Your domain or dynamic-DNS name (for example myhub.duckdns.org)').strip().lower()
    if not valid_domain(domain):
        print('That is not a domain name. Use a name like myhub.duckdns.org (not an IP address, no https://, no path).')
        return 1
    env, fresh = sh.root / '.env', not record.used(sh.root)
    if env.exists() and not sh.yes(f'{env} exists. Replace it?'):
        print('Left .env as it is: set AI_HUB_DOMAIN and AI_HUB_ORIGIN there yourself.')
    elif sh.dry:
        print(f'[dry run] would write {env} with AI_HUB_DOMAIN={domain}')
    else:
        env.write_text(env_text((sh.root / 'deploy' / 'standalone' / 'env.example').read_text(encoding='utf-8'), domain), encoding='utf-8')
        print(f'Wrote {env} (it stays on this computer: .env is ignored by sync and Docker builds).')
    record.remember(sh, 'domain', fresh)
    print('\nBefore starting: forward TCP 80 and 443 (and UDP 443) on your router to this computer, and point the name at your public IP.')
    print('Start:  docker compose -f compose.standalone.yaml up -d --build --wait\nCode:   docker compose -f compose.standalone.yaml run --rm init show')
    if sh.yes('Start it now?'):
        if sh.run(COMPOSE + ['up', '-d', '--build', '--wait']):
            return 1
        return sh.run(COMPOSE + ['run', '--rm', 'init', 'show'])
    return 0
