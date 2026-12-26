"""When two failures are the same one (hub 1.249.0; docs/problems-that-come-back.md): pure text work, used by hubstore/again.py. No database, no clock.

again_line(text) picks the line that tells what went wrong: the last one that names an error, else the last one. A summary ("3 failed, 20 passed", "exit
code 1") is taken only when nothing says more. again_key(text) is that line without what changes from run to run: colours, times, durations, numbers, ids,
hashes, addresses and ports become marks, and a path keeps its last part. Two runs are one problem when their keys are the same text: nothing here
guesses at likeness, so a person can always see why. What tells two problems apart stays: the command, the test, the module in quotes, an exit code, an
HTTP status and codes with letters (TS2304, ENOENT)."""
import re, unicodedata

AK_LINE=160; AK_TEXT=20000; AK_ROWS=400; AK_QUOTE=60; AK_TESTS=6; AK_SAID=6   # characters of a key; of a text looked at (its end); lines of it; of a quoted value kept as it is; failing tests of one run; lines of what one said
_AK_ANSI=re.compile(r'\x1b(?:\[[0-9;:?]*[ -/]*[@-~]|\][^\x07\x1b]{0,300}(?:\x07|\x1b\\)|[@-Z\\-_])')
_AK_ODD=re.compile(r'[^\x20-\x7e\n]')
_AK_TELLS=re.compile(r"error|exception|\bfail(?:s|ed|ure|ures|ing)?\b|not found|no such|cannot|can't|can not|could not|couldn't|unable to|denied|refused|forbidden|unauthori[sz]ed|\binvalid\b|"
 r"\bexit(?:ed)?(?: with)?(?: code| status)\b|timed? ?out|unreachable|no space|out of memory|\boom\b|\bkilled\b|\bpanic\b|\bfatal\b|missing|unknown|does not (?:match|apply|exist)|conflict|"
 r"no module|undefined|unresolved|segfault|segmentation fault|aborted|expired|rejected|mismatch|\b(?:401|403|404|409|413|422|500|502|503|504)\b",re.I)
# Lines that say only that something failed, not what: taken when no line says more. One \W* at each end takes every space, = and dash: two that can take
# the same characters, one after the other, make a line of 400 of them slow.
_AK_WEAK=re.compile(r"^\W*(?:(?:the |it |this |task |command |process |script |job |step |build |run |tests? |checks? |deploy |error:? |fatal:? |npm (?:err!|error) |make(?:\[\d+\])?: \*\*\* )*"
 r"(?:completed |finished |returned |ended )?(?:with )?(?:non-?zero )?(?:exit(?:ed)?(?: with)?(?: code| status)?|code|status)[ :=]*-?\d+|"
 r"(?:(?:test suites?|tests?|suites?|files?|ran)\s*:?\s*)?\d+ (?:tests? )?(?:failed|failures?|errors?|passed|skipped)\b.*|failed \(.*\)|ran \d+ tests?.*|"
 r"(?:make(?:\[\d+\])?: \*\*\* .* )?error \d+|traceback \(most recent call last\):?|short test summary info|errors?:?|failed|failures?:?|npm (?:err!|error)\s*(?:code \S+|errno \S+|a complete log.*)?|"
 r"(?:it |the \w+ |this |that )?(?:has )?failed|error: process completed with exit code \d+)\W*$",re.I)
_AK_RUNNER=re.compile(r"\btests? failed \(exit -?\d+\)|^(?:[\w.]+: )?command .{1,3000} returned non-zero exit status \d+",re.I)   # what started the tests says so, not which
_AK_TEST=re.compile(r"(?:FAIL|ERROR): (\w+)\)? \((.+)\)")   # unittest's heading of one failing test
_AK_NOTHING=re.compile(r"^(?:an? |the )?(?:it |task |run |job |command )?(?:unknown|failed|failure|error|errors|unknown error|unknown failure|unknown reason|no reason given|none|null|undefined|n/?a|error occurred|something went wrong|failed for an unknown reason)$")
_AK_SENTENCE=re.compile(r"(?<=[.!?])\s+(?=[A-Z\"'`\[])")
_AK_STAMP=re.compile(r"^\s*(?:[\[(]?\d{4}[-/]\d\d[-/]\d\d[T ]\d\d:\d\d(?::\d\d)?(?:[.,]\d+)?(?:Z|[+-]\d\d:?\d\d)?[\])]?|[\[(]?\d\d:\d\d:\d\d(?:[.,]\d+)?[\])]?)\s*[-|:]?\s*")
_AK_DATE=re.compile(r"\b\d{4}[-/]\d\d[-/]\d\d(?:[T ]\d\d:\d\d(?::\d\d)?(?:[.,]\d+)?(?:Z|\s?[+-]\d\d:?\d\d)?)?|\b(?:(?:mon|tue|wed|thu|fri|sat|sun)[a-z]*,?\s+)?(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?\s+\d{1,2}(?:,?\s+\d{4})?(?:\s+\d\d:\d\d(?::\d\d)?)?\b|"
 r"\b\d{1,2}\s+(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?\s+\d{4}\b|\b\d{1,2}:\d\d:\d\d(?:[.,]\d+)?\b",re.I)
_AK_URL=re.compile(r"\b[a-z][a-z0-9+.-]{1,12}://([^\s'\"`<>)\]/?#]+)([^\s'\"`<>)\]?#]*)[^\s'\"`<>)\]]*",re.I)
_AK_MAIL=re.compile(r"\b[\w.+-]{1,64}@[\w-]{1,63}(?:\.[\w-]{1,63})+\b")
_AK_IP=re.compile(r"\b\d{1,3}(?:\.\d{1,3}){3}\b(?::\d{1,5}\b)?(?:/\d{1,2}\b)?|\[[0-9a-f:]{3,45}\](?::\d{1,5})?|(?<![\w:])(?:[0-9a-f]{1,4}:){3,7}[0-9a-f]{0,4}(?![\w:])|(?<![\w:])(?:[0-9a-f]{1,4}:){1,6}:(?:[0-9a-f]{1,4})?(?![\w:])",re.I)
_AK_UUID=re.compile(r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b",re.I)
_AK_HEX=re.compile(r"\b(?:sha\d{1,3}:)?(?=[0-9a-f]*\d)(?=\d*[a-f])[0-9a-f]{7,}\b|\b0x[0-9a-f]+\b",re.I)
_AK_ID=re.compile(r"\b([a-z]{1,10})_(?=[0-9a-z]*\d)[0-9a-f]{8,}\b|\b(?=[a-z]*\d)(?=\d*[a-z])[a-z0-9]{20,}\b",re.I)
_AK_POD=re.compile(r"(<id>)-(?=[a-z0-9]*\d)[a-z0-9]{4,6}\b",re.I)
_AK_TMP=re.compile(r"\b(te?mp)[-_.]?(?=[a-z0-9_]*[\d_])[a-z0-9_]{5,}\b|\b(te?mp)[a-z0-9_]{8}\b",re.I)
_AK_WIN=re.compile(r"(?:\b[a-z]:|\\\\[\w.$-]+)?(?:[\\/][^\s\\/:*?\"'<>|()\[\]]+){0,60}\\([^\s\\/:*?\"'<>|()\[\]]+)",re.I)
_AK_PATH=re.compile(r"(?:(?<![\w/])[~.]{0,2}/|(?<![\w/.-])[\w@.+-]+/)(?:[\w@.+=~%<>-]+/)*([\w@.+=~%<>-]*)")
_AK_TIME=re.compile(r"(?<![\w.])\d+(?:\.\d+)?\s?(?:ms|us|ns|s|secs?|seconds?|m|mins?|minutes?|h|hrs?|hours?|days?)\b(?:\s?\d+(?:\.\d+)?\s?(?:ms|s|secs?|seconds?|m|mins?|minutes?)\b)*",re.I)
_AK_SIZE=re.compile(r"(?<![\w.])\d+(?:[.,]\d+){0,30}\s?(?:[kmgt]i?b?|bytes?|%)(?!\w)",re.I)
_AK_EXIT=re.compile(r"\b(exit(?:ed)?(?: with)?(?: code| status)?|errno|exit_?code|signal|returned non-zero exit status)([ :=]*)(-?\d{1,5})\b",re.I)
_AK_HTTP=re.compile(r"\b((?:https?(?:/\d(?:\.\d)?)?|status(?:[ _]code)?|code|error|returned|response|got|with)\b[ :=(]{0,3})([1-5]\d\d)\b(?!\.\d)|"
 r"\b([1-5]\d\d)\b(?=[ :,()-]{1,3}(?:unauthori[sz]ed|forbidden|not found|bad (?:gateway|request)|service|gateway|internal|client error|server error|too many|conflict|method|unprocessable|gone))",re.I)
_AK_NUM=re.compile(r"(?<![a-z0-9_])[+-]?\d+(?:[.,:]\d+){0,30}(?![a-z0-9_])",re.I)
_AK_SHELL=re.compile(r"^\s*(?:/\S*/)?(?:ba|z|da|k|a)?sh: (?:(?:line )?\d+: |-c: line \d+: )?",re.I)   # which shell said it, and on which line of its script
_AK_QUOTED=re.compile(r"`([^`\n]{1,200})`|\"([^\"\n]{1,200})\"|(?<![\w])'([^'\n]{1,200})'(?![\w])")

def _ak_plain(text):
 """Text without colours and invisible characters, a carriage return (a progress line drawn again) counting as a new line."""
 text=_AK_ANSI.sub('',str(text or '')).replace('\r','\n').replace('\t',' ')
 return _AK_ODD.sub(lambda m: ' ' if (k:=unicodedata.category(m.group())) in ('Cc','Zs','Zl','Zp') else '' if k[0]=='C' else m.group(),text)
def again_line(text):
 """The line that tells what went wrong, as it came (without colours and a time in front), or '' when there is none."""
 text=str(text or ''); text=text[-AK_TEXT:]; parts=[]
 for l in _ak_plain(text).split('\n')[-AK_ROWS:]:
  l=' '.join(_AK_STAMP.sub('',l).split())
  if l: parts+=[p.strip() for p in (_AK_SENTENCE.split(l) if len(l)>60 else [l]) if p.strip()]
 parts=[p for p in parts if re.search(r'\w',p)]
 weak=''
 for p in reversed(parts):
  if not _AK_TELLS.search(p[:2000]): continue
  if not _AK_WEAK.match(p[:400]): return p
  weak=weak or p
 return weak or (parts[-1] if parts else '')
def again_tests(text):
 """The failing tests a test runner names in an output whose telling line only says that a command or the tests failed ("Tests failed (exit 1) after 287 s",
 "Command '(...)' returned non-zero exit status 1"): [(the test, the end of what it said)], in order of name. [] for any other output, and for one that
 names none. Hub 1.290.0: 53 deploys with some twenty different failing tests had been one line. A test that fails one time and breaks the next (FAIL,
 ERROR) is the same one."""
 if not _AK_RUNNER.search(again_line(text)[:4000]): return []
 out={}; now=None
 for l in _ak_plain(str(text or '')[-AK_TEXT:]).split('\n'):
  l=l.rstrip(); m=_AK_TEST.match(' '.join(l.split())[:400])
  if m: name,where=m.groups(); where=where.strip('() '); now=out.setdefault(f"{name} ({where[:-len(name)-1] if where.endswith('.'+name) else where})",[])
  elif re.match(r'={20,}|Ran \d+ tests?\b|\[tests\] ',l): now=None
  elif now is not None and re.search(r'\w',l): now.append(l.strip())
 return [(k,out[k][-AK_SAID:]) for k in sorted(out)][:AK_TESTS]
def again_vague(line):
 """Whether the line only says that something failed ("exit code 1", "3 failed"), so that it does not tell one failure from another."""
 return bool(_AK_WEAK.match(' '.join(str(line or '').split())[:400]))
def _ak_marks(s):
 """One line with what changes from run to run as marks."""
 kept=[]
 def keep(t): kept.append(t); return f'\x00{len(kept)-1}\x00'
 s=_AK_DATE.sub('<time>',s)
 s=_AK_URL.sub(lambda m: keep(_AK_IP.sub('<address>',re.sub(r':\d+$','',m.group(1).split('@')[-1])))+(' '+last if (last:=m.group(2).rstrip('/').rsplit('/',1)[-1]) else ''),s)
 s=_AK_MAIL.sub('<address>',s); s=_AK_IP.sub('<address>',s); s=_AK_UUID.sub('<id>',s)
 if '\\' in s: s=_AK_WIN.sub(r'\1',s)
 if '/' in s: s=_AK_PATH.sub(lambda m: m.group(1) or m.group(0).rstrip('/').rsplit('/',1)[-1],s)
 s=_AK_ID.sub(lambda m: (m.group(1)+'_' if m.group(1) else '')+'<id>',s); s=_AK_HEX.sub('<id>',s); s=_AK_POD.sub(r'\1-<id>',s); s=_AK_TMP.sub('<tmp>',s)
 s=_AK_EXIT.sub(lambda m: m.group(1)+m.group(2)+keep(m.group(3)),s)
 s=_AK_HTTP.sub(lambda m: m.group(1)+keep(m.group(2)) if m.group(2) else keep(m.group(3)),s)
 s=_AK_TIME.sub('<time>',s); s=_AK_SIZE.sub('<n>',s)
 s=re.sub(r'\x00(\d+)\x00|'+_AK_NUM.pattern,lambda m: kept[int(m.group(1))] if m.group(1) is not None else '<n>',s,flags=re.I)
 return s
def again_key(text,line=None):
 """What stays the same when the same failure happens again, up to AK_LINE characters; '' when the text says nothing to go by."""
 line=(again_line(text) if line is None else line)[:4000]
 if not line: return ''
 held=[]
 def quote(m):
  v=next(g for g in m.groups() if g is not None)
  q=_ak_marks(v) if len(v)<=AK_QUOTE or '/' in v or '\\' in v else '<text>'
  held.append(q if len(q)<=AK_QUOTE else '<text>'); return f'\x01{len(held)-1}\x01'
 s=_AK_QUOTED.sub(quote,_AK_SHELL.sub('',line))
 s=''.join(p if n%2==0 else '"'+held[int(p)]+'"' for n,p in enumerate(re.split('\x01(\\d+)\x01',_ak_quoted_safe(s))))
 s=' '.join(s.lower().split()).strip(' .,:;-=*#|!')
 if _AK_NOTHING.match(s) or len(str(text or '').strip())<8: return ''
 return s[:AK_LINE].rstrip()
def _ak_quoted_safe(s):
 """Marks everywhere but in the places held for quoted values."""
 return '\x01'.join(p if n%2 else _ak_marks(p) for n,p in enumerate(s.split('\x01')))
