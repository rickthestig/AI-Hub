"""Strip secrets from text the hub keeps and shows (device task output, deploy logs) before it is stored. Pure functions, no database.
Patterns, not certainty: it removes the usual shapes (private keys, bearer tokens, known key formats, KEY=value settings, passwords in URLs);
logs remain something to read with care. KNOWN_FORMATS is shared with the secret checks on saves, memories, posts and handoffs
(hubstore/secret_checks.py), so a key format added here is caught there too."""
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
# 1.241.0: every pattern stays quick on any text: no unbounded run may be tried again from each place inside itself, or a page of
# "a-a-a-" from outside would hold the whole hub for minutes (hub_tests/redact_speed_cases.py).
_PATTERNS=(
 (KNOWN_FORMATS[0][2],'[redacted private key]'),
 (re.compile(r'(?i)\b(authorization|proxy-authorization)(\s*[:=]\s*)(?:(bearer|basic|token|digest)\s+)?[^\s,;\'"]+'),lambda m:m.group(1)+m.group(2)+(m.group(3)+' ' if m.group(3) else '')+MARK),
 (re.compile(r'(?i)\b(bearer)\s+[A-Za-z0-9._~+/=-]{8,}'),lambda m:m.group(1)+' '+MARK),
 *((pattern,MARK) for _kind,_needles,pattern in KNOWN_FORMATS[1:]),
 (re.compile(r'(?i)\b([a-z][a-z0-9+.-]{0,30}://)[^/\s:@]+:[^/\s@]+@'),lambda m:m.group(1)+MARK+'@'),   # user:password@host
 (re.compile(r'(?i)((?:password|passwd|passphrase|secret|token|api[_-]?key|access[_-]?key|private[_-]?key|client[_-]?secret|credentials?)[A-Za-z0-9_.-]{0,100})'
  r'(\s*[:=]\s*)(["\']?)(?!\[redacted)([^\s"\',;)}\]]{4,})'),lambda m:m.group(1)+m.group(2)+m.group(3)+MARK),
)
def redact(text):
 """`text` with secret-looking values replaced by [redacted]."""
 if not isinstance(text,str) or not text: return text if isinstance(text,str) else ''
 for pattern,repl in _PATTERNS: text=pattern.sub(repl,text)
 return text
