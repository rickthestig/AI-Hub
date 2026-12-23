"""Strip secrets from a conversation before it leaves this computer (conversation carrying, client aihub-1.86.0; docs/conversation-carry.md).

The patterns are the hub's own (hubstore/redact.py), copied here because the client uses Python's standard library only and never sends the
text to the hub to be cleaned: hub_tests/conversation_carry_cases.py checks the two lists stay the same, so a key format added on the hub
is added here too. Patterns, not certainty: anything the agent read in a form no pattern knows still travels, which is why carrying is off
until the project's owner turns it on.
"""
import re

MARK='[redacted]'
# Known key formats: (kind, needles, pattern). The whole match is the secret. A pattern is tried only when one of its needles is in the text
# (a fast substring test), which keeps the checks cheap on large files.
KNOWN_FORMATS=(
 ('private key',('PRIVATE KEY',),re.compile(r'-----BEGIN [A-Z0-9 ]*PRIVATE KEY(?: BLOCK)?-----.*?(?:-----END [A-Z0-9 ]*PRIVATE KEY(?: BLOCK)?-----|\Z)',re.S)),
 ('AI Hub key',('aih_',),re.compile(r'\baih_[A-Za-z0-9_-]{16,}')),
 ('GitHub token',('ghp_','gho_','ghu_','ghs_','ghr_','github_pat_'),re.compile(r'\b(?:gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,})')),
 ('GitLab token',('glpat-',),re.compile(r'\bglpat-[A-Za-z0-9_-]{20,}')),
 ('API key (sk-)',('sk-',),re.compile(r'\bsk-[A-Za-z0-9_-]{20,}')),   # OpenAI, Anthropic and others
 ('Stripe key',('k_live_','k_test_'),re.compile(r'\b[sr]k_(?:live|test)_[A-Za-z0-9]{16,}')),
 ('Slack token',('xox',),re.compile(r'\bxox[abposr]-[A-Za-z0-9-]{10,}')),
 ('Slack webhook',('hooks.slack.com',),re.compile(r'https://hooks\.slack\.com/services/[A-Za-z0-9]+/[A-Za-z0-9]+/[A-Za-z0-9]{8,}')),
 ('Discord webhook',('/api/webhooks/',),re.compile(r'https://(?:canary\.|ptb\.)?discord(?:app)?\.com/api/webhooks/\d+/[A-Za-z0-9_-]{20,}')),
 ('AWS access key',('AKIA','ASIA'),re.compile(r'\b(?:AKIA|ASIA)[0-9A-Z]{16}')),
 ('Google API key',('AIza',),re.compile(r'\bAIza[0-9A-Za-z_-]{35}')),
 ('Google OAuth secret',('GOCSPX-',),re.compile(r'\bGOCSPX-[A-Za-z0-9_-]{20,}')),
 ('npm token',('npm_',),re.compile(r'\bnpm_[A-Za-z0-9]{36}')),
 ('Hugging Face token',('hf_',),re.compile(r'\bhf_[A-Za-z0-9]{30,}')),
 ('SendGrid key',('SG.',),re.compile(r'\bSG\.[A-Za-z0-9_-]{16,200}\.[A-Za-z0-9_-]{16,}')),
 ('Telegram bot token',(':AA',),re.compile(r'\b\d{8,10}:AA[A-Za-z0-9_-]{33}\b')),
 ('JSON web token',('eyJ',),re.compile(r'\beyJ[A-Za-z0-9_-]{8,4000}\.eyJ[A-Za-z0-9_-]{8,8000}\.[A-Za-z0-9_-]{8,}')),
)
_PATTERNS=(
 (KNOWN_FORMATS[0][2],'[redacted private key]'),
 (re.compile(r'(?i)\b(authorization|proxy-authorization)(\s*[:=]\s*)(?:(bearer|basic|token|digest)\s+)?[^\s,;\'"]+'),lambda m:m.group(1)+m.group(2)+(m.group(3)+' ' if m.group(3) else '')+MARK),
 (re.compile(r'(?i)\b(bearer)\s+[A-Za-z0-9._~+/=-]{8,}'),lambda m:m.group(1)+' '+MARK),
 *((pattern,MARK) for _kind,_needles,pattern in KNOWN_FORMATS[1:]),
 (re.compile(r'(?i)\b([a-z][a-z0-9+.-]{0,30}://)[^/\s:@]+:[^/\s@]+@'),lambda m:m.group(1)+MARK+'@'),   # user:password@host
 (re.compile(r'(?i)((?:password|passwd|passphrase|secret|token|api[_-]?key|access[_-]?key|private[_-]?key|client[_-]?secret|credentials?)[A-Za-z0-9_.-]{0,100})'
  r'(\s*[:=]\s*)(["\']?)(?!\[redacted)([^\s"\',;)}\]]{4,})'),lambda m:m.group(1)+m.group(2)+m.group(3)+MARK),
)
# The kind each of _PATTERNS above stands for, for the count shown to the person sending (never the values).
_KINDS=('private key','authorization header','bearer token',*(kind for kind,_needles,_pattern in KNOWN_FORMATS[1:]),'password in an address','password-like setting')


def redact(text, counts=None):
    """`text` with secret-looking values replaced by [redacted]; counts (a dict) gets the number of replacements of each kind."""
    if not isinstance(text, str) or not text:
        return text if isinstance(text, str) else ''
    for (pattern, repl), kind in zip(_PATTERNS, _KINDS):
        text, n = pattern.subn(repl, text)
        if n and counts is not None:
            counts[kind] = counts.get(kind, 0) + n
    return text
