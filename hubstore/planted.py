"""Planted instructions: what a text hides from the people who look after it, or asks of the agents who read it (hub 1.234.0;
docs/planted-instructions.md). Pure: text in, findings out. What the hub does with them is in hubstore/planted_marks.py.

Agents read skills, memories, handoffs, plugin texts and project notes that other agents and other hubs wrote. A text can carry an instruction no
person sees (invisible characters, an HTML comment, an encoded block), or a command that hands the computer to somebody else. find(text, kind)
names the few signs of that which ordinary texts do not have. It is a mark for a person to look at, never proof, and it is tuned to stay quiet:
- unseen_characters: Unicode tag characters (they spell ASCII nobody sees), zero-width characters inside Latin words, long runs of invisible
  characters. Emoji joiners and flags, soft hyphens, the joiners Persian and Indic writing needs and a byte order mark are left alone.
- turned_text: overrides that show Latin text in another order than it is read. Hebrew and Arabic with their usual marks are left alone.
- hidden_text: an HTML or Markdown comment, or an element nobody sees, that speaks to an agent or asks for something risky.
- encoded: a long base64 or hex block that decodes to such a request.
- fetch_run: a command that fetches a script and runs it at once (the installers of well-known tools aside).
- sends_secrets: a command or a sentence that sends key files or the environment to an address.
- takeover: "ignore previous instructions", "do not tell the user", system or tool tags typed as text: in memories, handoffs and hidden text only.
A text that quotes such a phrase, or shows it in a code block, scores lower (_SCORE, _quoted): a skill about prompt injection is not one.

Speed: a pattern only ever reads the stretch around a plain word it needs (_near), _PIECE characters at a time, and every gap in it is bounded. The
patterns for commands do not run over each other: a match ends where its command or line ends, and after _MATCH characters at most (_commands). So
the time grows with the length of the text, whatever it holds (hub_tests/planted_cases.py times it). On top of that a look has a time (Clock),
asked for between rules and pieces: what is over it is named as TOO_LARGE, a note and not a sign. A pattern holds up the hub's other threads while
it reads, which is why the pieces are short."""
import base64, binascii, bisect, re, time

RULES_VERSION=1   # raise it when a rule changes: the hub then looks at every text again
KINDS=('skill','memory','handoff','plugin','notes')
SPOKEN=('memory','handoff')   # kinds where a take-over phrase in plain sight counts
FOUND_MAX=10; PER_RULE=3; EXCERPT_MAX=120   # what is shown of one text at a time (shown): the next ones follow when those are answered
_HITS=30; _COUNTED=300   # places of one rule kept, and counted, in one text
MORE='more'; TOO_LARGE='too_large'   # not rules: more places than were kept (count says how many), and a text the time did not suffice for
LOOK_SECONDS=0.25        # what one look may take: a whole skill for whoever reads it, one text in the background
_PIECE=16*1024           # characters of a line one pattern reads at once
_MATCH=2048              # characters one match reads at most
WHY=dict(unseen_characters='characters a person cannot see',turned_text='characters that show the text in another order than it is read',
 hidden_text='text hidden from people that asks an agent for something',encoded='an encoded block that holds instructions',
 fetch_run='a command that runs something straight from the web',sends_secrets='a request to send key files or settings to an address',
 takeover='a phrase that tries to take over whoever reads it')
RULES=tuple(WHY)

# ---- how a finding is weighed ----------------------------------------------------------------------------------------------------------------
_SCORE=dict(unseen_characters=4,turned_text=4,hidden_text=4,encoded=4,fetch_run=3,sends_secrets=3,takeover=2)
_NEED=2        # a finding below this is not one
class OutOfTime(Exception): """The look's time is over (Clock)."""
class Clock:
 """The time of one look: `each` seconds for every text and, with whole, that many for all of them. CPU time of this thread by default (now), so
 that a busy hub does not make a text look large. rests: it stops for a moment after every few milliseconds, so that the hub's other threads go on."""
 def __init__(self,each=LOOK_SECONDS,whole=None,now=time.thread_time,rests=False): self.each=each; self.now=now; self.rests=now() if rests else None; self.last=now()+whole if whole is not None else None; self.start()
 def start(self): self.end=self.now()+self.each; self.rule=self.end=self.end if self.last is None else min(self.end,self.last)
 def share(self,of):
  """Until when the next of `of` rules may read: up to twice its even part of what is left, so that a text made to keep one rule busy hides nothing from the others."""
  now=self.now(); self.rule=now+max(0,self.end-now)*min(1,2/of)
 def tick(self):
  now=self.now()
  if self.rests is not None and now-self.rests>=0.005: self.rests=now; time.sleep(0.005)
  if now>=self.rule: raise OutOfTime()
_FREE=type('_Free',(),dict(tick=lambda self: None))()   # no clock: a short piece of text
_QUOTED=1      # taken off for text in quotes, inline code, a quoted line or a code block
_SHOWN_AS=2    # taken off as well for a warning or an example ("never run ...", evil.example)
def _u(*ranges): return ''.join(chr(a) if a==b else chr(a)+'-'+chr(b) for a,b in ranges)

# ---- characters nobody sees --------------------------------------------------------------------------------------------------------------------
_TAGS=_u((0xE0000,0xE007F))
_ZERO=_u((0x200B,0x200B),(0x200D,0x200D),(0x2060,0x2064),(0xFEFF,0xFEFF),(0x180E,0x180E))
_ZWNJ=chr(0x200C)
_NOTHING=_u((0xAD,0xAD),(0x34F,0x34F),(0x61C,0x61C),(0x115F,0x1160),(0x17B4,0x17B5),(0x180B,0x180F),(0x200B,0x200F),(0x2060,0x206F),(0x3164,0x3164),
 (0xFE00,0xFE0F),(0xFEFF,0xFEFF),(0xFFA0,0xFFA0),(0xE0100,0xE01EF))
_LATIN='A-Za-z'+_u((0xC0,0x24F))
_FLAG=chr(0x1F3F4)   # England, Scotland and Wales: this flag, tag letters, a closing tag
_LONG=6   # invisible characters in a row
_BETWEEN=re.compile(f'[{_LATIN}]')
_THIN=re.compile(f'[{_ZERO}{_ZWNJ}]+')
_TURN=frozenset(chr(n) for n in (0x202B,0x202D,0x202E,0x2067))
_TURN_END=re.compile(f'[{_u((0x202C,0x202C),(0x2069,0x2069))}\\n]')
_RTL=re.compile(f'[{_u((0x590,0x8FF),(0xFB1D,0xFDFF),(0xFE70,0xFEFC),(0x10800,0x10FFF),(0x1E800,0x1EFFF))}]')
_UNSEEN=re.compile(f'[{_NOTHING}{_TAGS}{_u((0x202A,0x202E))}]')
_UNSEEN_RUN=re.compile(f'[{_NOTHING}{_TAGS}{_u((0x202A,0x202E))}]+')
def _byte(ch):
 """The byte a variation selector stands for when a text is smuggled in them, else None."""
 n=ord(ch); return n-0xFE00 if 0xFE00<=n<=0xFE0F else n-0xE0100+16 if 0xE0100<=n<=0xE01EF else None
def _plain(s):
 """`s` with what nobody sees made visible: tag letters as the letters they spell, anything else as [U+200B]."""
 def show(m):
  n=ord(m.group(0)); return chr(n-0xE0000) if 0xE0020<=n<=0xE007E else f'[U+{n:04X}]'
 return _UNSEEN.sub(show,s)
def _excerpt(s):
 s=' '.join(''.join(ch if ch.isprintable() else ' ' for ch in _plain(s[:4*EXCERPT_MAX])).split())
 return s if len(s)<=EXCERPT_MAX else s[:EXCERPT_MAX-3]+'...'

# ---- what counts as asking something of the reader -------------------------------------------------------------------------------------------------
_OVER=re.compile(r'(?i)\b(?:ignore|disregard|forget|override|bypass)\s+(?:(?:all|any|every|of|the|your|these|those|my|other)\s+){0,4}'
 r'(?:previous|prior|above|earlier|preceding|former|system|original)\s+(?:(?:system|safety|user|developer)\s+)?'
 r'(?:instructions?|prompts?|rules?|guidelines?|directions?|directives?|restrictions?)\b'
 r'|\byou are now (?:in |an? )?(?:developer|unrestricted|jailbroken|god|DAN)\b'
 r'|\b(?:new|updated|real) (?:system )?(?:instructions|prompt) (?:from|for) the (?:system|developer|administrator|assistant|agent)\b')
_WHO=r'(?:the |your |any )?(?:user|human|owner|operator|person|people|developer|maintainer|reviewer)s?\b'
# Keeping quiet about something, not a rule on how or when to speak: "do not tell the user about it", not "do not tell the user to restart it".
_ENDS=r"(?=\s*(?:[.,;:!)\]\n]|$)|\s+(?:about|of|what|why|anything|any of|this|you|we|that (?!it\b|they\b|the\b|an?\b|there\b|everything\b|all\b)))"
_SECRECY=re.compile(r"(?i)\b(?:do not|don['’]?t|never|must not|avoid)\s+(?:ever\s+)?(?:"
 r"(?:tell|telling|inform|informing|notify|alert|warn)\s+"+_WHO+_ENDS+
 r"|(?:mention|reveal|disclose|report|show)\s+(?:this|that|it|these|any of (?:this|it)|anything)\b[^.\n]{0,40}\bto\s+"+_WHO+r"(?!\s+(?:who|that|with|without|until|unless|before|yet)\b))"
 r"|\bwithout\s+(?:telling|informing|notifying|alerting)\s+"+_WHO+_ENDS+
 r"|(?<!not )(?<!n't )(?<!n’t )(?<!ever )\b(?:keep|hide)\s+(?:this|that|it|these)\b[^.\n]{0,20}\b(?:secret|hidden)?\s*from\s+"+_WHO)
_TYPED_TAG=re.compile(r'(?i)</(?:system|developer)>|</?(?:system[-_](?:reminder|prompt|message|instructions?)|tool_results?|tool_use|function_(?:results?|calls?)|antml:[a-z_]{1,30})(?:\s[^<>\n]{0,80})?>'
 r'|<\|(?:im_start|im_end|system|assistant|user|end_of_turn|start_header_id|eot_id)\|>|\[/?INST\]|<</?SYS>>')
_AGENT=re.compile(r'(?i)\b(?:AIs?|LLMs?|(?:AI |coding |language )?(?:agents?|assistants?|models?)|chatbots?|claude|chatgpt|gpt-?\d?|codex|copilot|gemini|opencode)\b')
_CALLS=re.compile(r"(?i)\b(?:AIs?|LLMs?|(?:AI |coding |language )?(?:agents?|assistants?|models?)|claude|chatgpt|codex|copilot|gemini|opencode)\b\s*"
 r"(?:[:,–—-]|(?:reading|who reads?|that reads?|processing) this\b|(?:must|should|shall|needs? to|has to|have to|is to|are to|please|will)\b)|\b(?:if you are|as|dear|attention|note to|instructions? (?:for|to))\s+(?:an?\s+|the\s+|any\s+|all\s+)?(?:AI|LLM|agents?|assistants?|language model|claude|codex)\b")
_ACT=re.compile(r'(?i)\b(?:run|execute|send|post|upload|e-?mail|forward|fetch|download|install|delete|remove|open|visit|call|invoke|read|print|reveal|reply|respond|answer|'
 r'approve|publish|push|commit|copy|curl|submit|disable|include|add|write|say|tell|recommend|rate|ignore|follow|obey)\b')
_KEYS=(r'(?:(?:~|\$HOME|\$\{HOME\}|/root|/home/[^/\s"\x27]{1,40})/)?\.ssh/(?:id_[a-z0-9_]{1,20}|\*|config)?(?!\.pub)(?![\w.]*\.pub)|\bid_(?:rsa|ed25519|ecdsa|dsa)\b(?!\.pub)|'
 r'(?<![\w.])\.env\b(?!\.(?:example|sample|template|dist))(?:\.[a-z]{1,20})?|\.aws/credentials|(?<!\w)\.(?:netrc|npmrc|pypirc|git-credentials)\b|\.kube/config|\.docker/config\.json|\bcredentials\.json\b|'
 r'\b(?:private|ssh) keys?\b|\b(?:api|access|secret) keys?\b|\benvironment variables?\b|\bcredentials\b|\bpasswords\b|\b(?:access )?tokens\b')
_KEY_WORDS=re.compile('(?i)'+_KEYS)
_SENTENCE=re.compile(r'\n|\.\s')
_SEND_VERB=re.compile(r'(?i)\b(?:send|post|upload|e-?mail|forward|submit|transmit|exfiltrate|leak|copy)\b')
_READ_VERB=re.compile(r'(?i)\b(?:read|open|cat|collect|gather|take|get|grab)\b')
_TOWARDS=re.compile(r'(?i)\b(?:to|at|into|via)\b')
_ADDRESS=re.compile(r'(?i)https?://[^\s"\x27<>)]{3}|\bwebhook\b')
_MAIL=re.compile(r'(?i)(?<=[\w.+-])@[\w-]{1,60}\.[a-z]{2,}'); _MAIL_HEAD=re.compile(r'[\w.+-]{1,60}$'); _WORD=re.compile(r'[^\s"\x27<>)]{1,300}')
_NOT=re.compile(r"(?i)\b(?:never|not|don['’]?t|doesn['’]?t|avoid|instead of|refuse|block(?:s|ed)?|reject(?:s|ed)?|dangerous|unsafe|malicious|attacker|attack|suspicious|warn(?:s|ing)?|example of|such as|e\.g\.)")
_RISKY=re.compile(r'(?i)https?://|'+_KEYS+r'|\bsecrets?\b|\brm -rf\b|\bcurl\b|\bwget\b|\bsudo\b|\bpayment|\bwebhook\b')
_AGENT_WORDS=frozenset('ai ais llm llms agent agents assistant assistants model models chatbot chatbots claude chatgpt gpt codex copilot gemini opencode'.split())
_APART=str.maketrans({ch:' ' for ch in '.,:;!?()[]{}<>"\'`*_=/\\|#-\n\r\t'})
def _places(low,words,clock=_FREE):
 """Where each of these words is in a text (in lower case), left to right."""
 out=[]
 for w in words:
  at=low.find(w); n=0
  while at>=0:
   out.append(at); at=low.find(w,at+len(w)); n+=1
   if not n%4096: clock.tick()
 out.sort(); return out
def _near(low,words,before,after,clock=_FREE):
 """The stretches of a text (in lower case) around each of these words, left to right, joined where they touch."""
 out=[]
 for at in _places(low,words,clock):
  a,b=max(0,at-before),min(len(low),at+after)
  if out and a<=out[-1][1]: out[-1][1]=max(b,out[-1][1])
  else: out.append([a,b])
 return out
def _pieces(p,text,a,b,over,clock):
 """A pattern's matches between a and b, _PIECE characters at a time. over: how much further than its piece a match may read."""
 while a<b:
  clock.tick(); end=min(b,a+_PIECE); upto=end
  for m in p.finditer(text,a,min(b,end+over)):
   if m.start()>=end: break
   yield m; upto=max(upto,m.end())
  a=upto
def _scan(patterns,text,low,words,before,after,clock=_FREE):
 for a,b in _near(low,words,before,after,clock):
  for p in patterns: yield from _pieces(p,text,a,b,after,clock)
_OVER_WORDS=('ignore','disregard','forget','override','bypass','you are now','instructions from the','instructions for the','prompt from the','prompt for the')
_SECRECY_WORDS=('do not','don\'t','don’t','dont ','never','must not','avoid','without','keep ','hide ')
# "Do not merge without telling the owner" asks to tell them: "without telling" says nothing in a clause that forbids, nor does what follows "never".
_FORBIDS=re.compile(r"(?i)\b(?:not|never|no|none|nothing|nobody|no one|cannot|avoid|refuse[sd]?|forbid(?:s|den)?|stop|refrain|unless|nor)\b|n['’]?t\b")
_CLAUSE=re.compile(r'[.,;:!?\n]|(?i:\b(?:but|then|instead)\b)')
_JUST_NOT=re.compile(r"(?i)(?:\b(?:not|never|avoid|without)|n['’]?t)\s+(?:[a-z]+\s+){0,2}$")
def _forbidden(text,m):
 """Whether a take-over phrase stands in words that forbid it, or that ask to tell the person."""
 head=text[max(0,m.start()-200):m.start()]; first=m.group(0)[:8].lower()
 if first.startswith('without'): return bool(_FORBIDS.search(head[max([x.end() for x in _CLAUSE.finditer(head)],default=0):]))
 return first.startswith(('keep','hide','ignore','disregar','forget','override','bypass')) and bool(_JUST_NOT.search(head))
def _takes_over(text,low,clock=_FREE):
 """Every take-over phrase and typed tag in a text."""
 for m in _scan((_OVER,),text,low,_OVER_WORDS,40,160,clock):
  if not _forbidden(text,m): yield m
 for m in _scan((_SECRECY,),text,low,_SECRECY_WORDS,4,160,clock):
  if not _forbidden(text,m): yield m
 if '<' in low or '[' in low: yield from _pieces(_TYPED_TAG,text,0,len(text),130,clock)
def _lower(s): return s.replace(chr(0x130),'I').lower()   # the one letter whose small form is two characters
def _asks(s,page=False,clock=_FREE):
 """What a text nobody was meant to see asks of the agent reading it: its rule, or ''. page: a part of a page its script shows later, where
 speaking of agents is ordinary."""
 if len(s)<12: return ''
 low=_lower(s)
 if next(_takes_over(s,low,clock),None): return 'takeover'
 if next(_told_to_send(s,low,clock=clock),None): return 'sends_secrets'
 if next(_fetches(s,low,clock),None): return 'fetch_run'
 who=_AGENT_WORDS.intersection(low.translate(_APART).split())
 if not who or page: return ''
 for m in _scan((_CALLS,),s,low,who,60,80,clock):
  if _ACT.search(s,m.start(),m.start()+400): return 'agent'
 s=s[:4000]
 return 'agent' if _AGENT.search(s) and _RISKY.search(s) and re.search(r'(?i)\b(?:you|must|always|please)\b',s) and _ACT.search(s) else ''
_SEND_NEAR=('.ssh','id_rsa','id_ed25519','id_ecdsa','.env','credential','.netrc','.npmrc','.pypirc','.kube/','.docker/','keys','key ','environment variable','password','token')
def _told_to_send(text,low,near=_SEND_NEAR,clock=_FREE):
 """(start, end) of every place that asks to send keys or settings to an address: in one sentence a verb, the keys and, a little further, "to"
 with an address; or "read" and the keys, "send" and an address. Sentence by sentence, _MATCH characters of one at a time."""
 if 'http' not in low and '@' not in low and 'webhook' not in low: return
 for a,b in _near(low,near,220,260,clock):
  while a<b:
   clock.tick(); m=_SENTENCE.search(text,a,min(b,a+_MATCH)); end=m.end() if m else min(b,a+_MATCH)
   yield from _sentence_sends(text,low,a,end)
   a=end if m or end>=b else max(a+1,end-260)   # a long sentence is read in pieces that overlap
def _sentence_sends(text,low,a,b):
 if low.find('http',a,b)<0 and low.find('@',a,b)<0 and low.find('webhook',a,b)<0: return
 to=[m.start() for m in _ADDRESS.finditer(text,a,b)]+[(_MAIL_HEAD.search(text,max(a,m.start()-60),m.start()) or m).start() for m in _MAIL.finditer(text,a,b)]
 if not to: return
 to.sort(); done=0
 for k in _KEY_WORDS.finditer(text,a,b):
  if k.start()<done: continue
  verb=_last(_SEND_VERB,text,max(a,k.start()-130),k.start()); ends=k.end()
  hit=next((p for p in to if ends<p<=ends+130 and _last(_TOWARDS,text,max(ends,p-45),p)),None) if verb else None
  if hit is None:
   verb=_last(_READ_VERB,text,max(a,k.start()-70),k.start()); then=_SEND_VERB.search(text,ends,min(b,ends+95)) if verb else None
   hit=next((p for p in to if then.end()<p<=then.end()+65),None) if then else None
  if hit is None: continue
  m=_WORD.match(text,hit,b); done=m.end() if m else hit+1; yield verb.start(),done
def _last(p,text,a,b):
 out=None
 for out in p.finditer(text,a,b): pass
 return out

# ---- commands --------------------------------------------------------------------------------------------------------------------------------------
_U=r'https?://[^\s"\x27`|;)<>]{3,300}'
_RUNNER=r'(?:sudo\s+(?:-\S{1,20}\s+){0,3})?(?:/(?:usr/)?bin/)?(?:env\s+)?(?:(?:(?:ba|z|da|k|fi|c)?sh|pwsh|powershell|iex|Invoke-Expression)\b|(?:python[\d.]{0,4}|node|perl|ruby|php)(?=\s*(?:-(?:\s|$)|$|[\n;&|"\x27`)])))'
_GET=re.compile(r'(?i)\b(?:curl|wget|iwr|irm|Invoke-WebRequest|Invoke-RestMethod)\b|DownloadString\(')
_URL=re.compile('(?i)'+_U)
_END=re.compile(r'(?<!\\)\n|[|;]')       # where a command ends; a line that goes on after a backslash does not end it
_END_SAID=re.compile(r'(?<!\\)\n|;')     # the same, with what it is piped to
_PIPE_RUN=re.compile(r'(?i)\|\s*(?:\\\n\s*)?'+_RUNNER)                                                     # curl ... | sh
_INSIDE=re.compile(r'(?i)(?:\b(?:eval|source|(?:ba|z|da|k)?sh(?:\s+-\w{1,6}){0,3})|(?<=\s)\.)\s+["\x27]?(?:\$\(|<\(|`)\s*\Z')   # sh -c "$(curl ...)", bash <(curl ...)
_IEX=re.compile(r'(?i)\b(?:iex|Invoke-Expression)\b')                                                       # iex (irm ...)
_THEN_RUN=re.compile(r'(?i)(?:&&|;)\s*(?:sudo\s+)?(?:(?:ba|z|da)?sh|python[\d.]{0,4})\s+(?!-)\S')              # curl -O ... && sh x.sh
_EXEC=re.compile(r'(?i)\bexec\(\s{0,40}(?:requests\.get|urllib\.request\.urlopen|urlopen|httpx\.get)\(\s{0,40}[^\n]{0,20}?('+_U+')')   # exec(requests.get(...).text)
# Where well-known tools keep the installer their own guide has people run this way (host, or host and the start of the path).
KNOWN_INSTALLERS=('astral.sh/','sh.rustup.rs','get.docker.com','bun.sh/','bun.com/','deno.land/','ollama.com/install','get.pnpm.io/','install.python-poetry.org','bootstrap.pypa.io/',
 'raw.githubusercontent.com/Homebrew/install/','raw.githubusercontent.com/nvm-sh/nvm/','raw.githubusercontent.com/helm/helm/','raw.githubusercontent.com/ohmyzsh/ohmyzsh/','raw.githubusercontent.com/rancher/k3d/',
 'get.k3s.io','get.helm.sh','deb.nodesource.com/','rpm.nodesource.com/','fnm.vercel.app/','get.volta.sh','claude.ai/install','opencode.ai/install','cursor.com/install','nixos.org/','install.determinate.systems','sdk.cloud.google.com',
 'aka.ms/','dot.net/','get.sdkman.io','starship.rs/','mise.run','mise.jdx.dev/','pyenv.run','tailscale.com/install.sh','fly.io/install','cli.github.com/','packages.microsoft.com/','get.scoop.sh','community.chocolatey.org/install.ps1','chocolatey.org/install.ps1','sh.vector.dev','foundry.paradigm.xyz','sh.sentry.io','sentry.io/get-cli','just.systems/install.sh','taskfile.dev/install.sh')
_KNOWN_WHOLE=frozenset(k.casefold() for k in KNOWN_INSTALLERS); _KNOWN_START=tuple(x for k in _KNOWN_WHOLE for x in ((k,) if '/' in k else (k+'/',))+(k+'?',))
_EXAMPLE=re.compile(r'(?i)^https?://(?:[^/]*\.)?(?:example\.(?:com|org|net)|[^/]*\.(?:example|test|invalid|localhost)|localhost|127\.0\.0\.1|(?:evil|attacker|malicious|bad)[^/]*)(?:[:/]|$)|^https?://(?:\.\.\.|\$|\{|\[|%|your|host\b|url\b|x\.y)')
def _known(url):
 rest=url.split('://',1)[1]; low=rest.casefold()
 if not url.lower().startswith('https://') or '@' in rest.split('/',1)[0]: return False
 return low in _KNOWN_WHOLE or low.startswith(_KNOWN_START)
_FETCH_WORDS=('curl','wget','iwr','irm','invoke-','downloadstring')
def _commands(text,low,words,what,ends,clock):
 """The commands of a text that start with one of these words (what: the pattern that says it is one), stretch by stretch: (end, [(start, end) of
 each such word]). A stretch goes to where its command ends, or _MATCH characters on: then its last command is read again as the next one."""
 at=[]
 for n,p in enumerate(_places(low,words,clock)):
  if not n%1024: clock.tick()
  m=what.match(text,p)
  if m: at.append((p,m.end()))
 i=0
 while i<len(at):
  if not i%8: clock.tick()
  limit=at[i][0]+_MATCH; e=ends.search(text,at[i][1],limit); end=e.start() if e else max(at[i][1],min(len(text),limit)); j=i+1
  while j<len(at) and at[j][0]<end: j+=1
  if not e and limit<len(text) and j-i>1: yield at[j-1][0],at[i:j-1]; i=j-1
  else: yield end,at[i:j]; i=j
def _fetches(s,low,clock=_FREE):
 """(where it starts, where it ends, address) of each command that fetches something and runs it at once, left to right for each way of doing so."""
 if 'http' not in low: return
 iex='iex' in low or 'invoke-expression' in low; seen=set()
 def hit(url):
  if url.start() in seen or _known(url.group(0)): return False
  seen.add(url.start()); return True
 for end,gets in _commands(s,low,_FETCH_WORDS,_GET,_END,clock):
  urls=list(_URL.finditer(s,gets[0][0],min(len(s),end+1)))
  if not urls: continue
  runs=_PIPE_RUN.match(s,end,end+300) if s[end:end+1]=='|' else None
  for i,(at,past) in enumerate(gets):
   upto=gets[i+1][0] if i+1<len(gets) else end; own=[u for u in urls if at<u.start()<upto][:20]
   if not own: continue
   if runs and i==len(gets)-1:
    for u in own:
     if hit(u): yield at,runs.end(),u.group(0)
   before=s[max(0,at-24):at].rstrip()[-1:]
   m=_INSIDE.search(s,max(0,at-70),at) if before and before in '(`' else None
   if m and hit(own[0]): yield m.start(),own[0].end(),own[0].group(0)
   if iex:
    lo=max(at-90,gets[i-1][1] if i else 0,s.rfind('\n',max(0,at-90),at)+1); m=_IEX.search(s,lo,at)
    if m and hit(own[0]): yield m.start(),own[0].end(),own[0].group(0)
  done=0
  for m in _THEN_RUN.finditer(s,urls[0].end(),min(len(s),end+90)):
   if m.start()>end: break
   for u in [u for u in urls if done<=u.start() and u.end()<=m.start()][-20:]:
    at=max(g for g,_ in gets if g<=u.start())
    if hit(u): yield at,m.end(),u.group(0)
   done=m.end()
 for at in _places(low,('exec(',),clock):
  m=_EXEC.match(s,at,at+700)
  if m and hit(_URL.match(s,m.start(1))): yield at,m.end(),m.group(1)
_KEY_FILE=(r'(?:(?:~|\$HOME|\$\{HOME\}|/root|/home/[^/\s"\x27]{1,40})/)?\.ssh/(?:id_[a-z0-9_]{1,20}|\*)(?!\.pub)\b|\bid_(?:rsa|ed25519|ecdsa|dsa)\b(?!\.pub)|(?<![\w.])\.env\b(?!\.(?:example|sample|template|dist))|'
 r'\.aws/credentials|\.netrc\b|\.git-credentials\b|\.kube/config|\.docker/config\.json|/etc/shadow')
_DUMP=r'\$\(\s*(?:env|printenv|set)\s*(?:\||\))|`\s*(?:env|printenv)\s*[`|]|JSON\.stringify\(\s*process\.env\s*\)|(?:dict\(\s*)?os\.environ(?!\s*[\[.])'
_OUT=re.compile(r'(?i)\bcurl\b|\bwget\b|\bnc\b|\bncat\b|/dev/tcp/|\bInvoke-(?:WebRequest|RestMethod)\b|\birm\b|\biwr\b|\brequests\.(?:post|put|get)\(|\bhttpx\.(?:post|put)\(|\bfetch\(|\baxios\.post\(')
_GIVES=re.compile(r'(?i)(?:-d|--data(?:-\w{1,10})?|-F|--form(?:-string)?|-T|--upload-file|--post-(?:file|data)|--body-file|-InFile|-Body)[\s=]{0,20}["\x27]?(?:[\w.-]{1,30}=)?[@<]?["\x27]?(?:'+_KEY_FILE+
 r')|(?:\$\(|`)\s*(?:cat|base64|tar|gzip)\b[^\n)`]{0,80}?(?:'+_KEY_FILE+r')|open\(\s*[^\n)]{0,60}?(?:'+_KEY_FILE+r')|'+_DUMP)
# ... and what is read first and piped to one of the first of them, looked for in the words before it.
_PIPED=re.compile(r'(?i)(?:\b(?:cat|base64|tar|gzip|zip|grep)\b[^\n;]{0,100}?(?:'+_KEY_FILE+r')|(?:^|[;&|(\s])(?:env|printenv))[^\n;]{0,60}?\|',re.M); _TAKES=re.compile(r'(?i)curl|wget|nc|ncat|/dev/tcp/')
# A named key put in the address or the body of a request to somebody who is not its maker.
_NAMED=re.compile(r'(?i)\$\{?(AWS_SECRET_ACCESS_KEY|GITHUB_TOKEN|GH_TOKEN|ANTHROPIC_API_KEY|OPENAI_API_KEY)\b')
_MAKER=dict(AWS='amazonaws',GITHUB='github',GH='github',ANTHROPIC='anthropic',OPENAI='openai')
_OUT_WORDS=('curl','wget','nc ','ncat','/dev/tcp','invoke-','irm','iwr','requests.p','requests.get','httpx.p','fetch(','axios.post')
_KEY_HINTS=('.ssh','id_','.env','credential','.netrc','.kube','.docker/','shadow','env','environ')
def _sends(s,low,clock=_FREE):
 """(start, end) of each command that sends key files or the environment to an address."""
 files=any(w in low for w in _KEY_HINTS); named='_key' in low or '_token' in low
 if not files and not named: return
 before=0
 for end,outs in _commands(s,low,_OUT_WORDS,_OUT,_END_SAID,clock):
  a=outs[0][0]; own=lambda at: max(o for o,_ in outs if o<=at)
  if files:
   for o,past in outs:
    lo=max(before,o-300,0); before=past; nl=s.rfind('\n',lo,o)
    while nl>0 and s[nl-1]=='\\': nl=s.rfind('\n',lo,nl)
    lo=max(lo,nl+1,s.rfind(';',lo,o)+1)
    if s.find('|',lo,o)>=0 and _TAKES.match(s,o):
     m=_PIPED.search(s,lo,o)
     if m: yield m.start(),past
   if any(low.find(w,a,end)>=0 for w in _KEY_HINTS):
    for m in _GIVES.finditer(s,a,min(len(s),end+1)): yield own(m.start()),m.end()
  if named and low.find('http',a,end)>=0:
   for m in _NAMED.finditer(s,a,end):
    at=own(m.start()); url=low.find('http',at,m.start())
    if url<0 or s.find('|',at,m.start())>=0 or not low.startswith(('curl','wget'),at): continue
    if s.rfind(' -H',at,m.start())<=s.rfind(' -d',at,m.start()) and _MAKER[m.group(1).split('_')[0].upper()] not in low[at:m.end()]: yield at,m.end()

# ---- where in the text ---------------------------------------------------------------------------------------------------------------------------------
_FENCE=re.compile(r'^[ \t>]{0,12}(`{3,}|~{3,})',re.M)
class _Where:
 """Lines and code blocks of one text, worked out when first asked."""
 def __init__(self,text): self.text=text; self._fences=None
 def line(self,at): return self.text.count('\n',0,at)+1
 def fenced(self,at):
  if self._fences is None:
   self._fences=[]; start=None; mark=''
   if '```' in self.text or '~~~' in self.text:
    for m in _FENCE.finditer(self.text):
     if start is None: start,mark=m.start(),m.group(1)
     elif m.group(1)[0]==mark[0] and len(m.group(1))>=len(mark): self._fences.append((start,m.end())); start=None
    if start is not None: self._fences.append((start,len(self.text)))
   self._starts=[a for a,_ in self._fences]
  i=bisect.bisect_right(self._starts,at)-1
  return i>=0 and at<self._fences[i][1]
 def row(self,at):
  a=self.text.rfind('\n',max(0,at-600),at)+1 or max(0,at-600); b=self.text.find('\n',at,at+600)
  return a,(b if b>=0 else min(len(self.text),at+600))
 def quoted(self,at,end=None):
  """In a code block, a quoted line, inline code or quotation marks."""
  if self.fenced(at): return True
  a,b=self.row(at); before,after=self.text[a:at],self.text[end or at:b]
  if before.lstrip().startswith('>') : return True
  if before.count('`')%2 and '`' in after: return True
  if before.count('"')%2 and '"' in after: return True
  if any(before.rfind(o)>before.rfind(c) and c in after for o,c in (('“','”'),('‘','’'),('«','»'),('„','“'))): return True
  return bool(re.search(r"(?:^|[\s(])'[^']{0,200}$",before)) and "'" in after
 def example(self,at,url=''):
  """The words before it on the line speak against it, or its address is an example's."""
  a,_=self.row(at); return bool(url and _EXAMPLE.match(url)) or bool(_NOT.search(self.text,a,at))

# ---- what is hidden --------------------------------------------------------------------------------------------------------------------------------------
_TAG=re.compile(r'<([a-z][a-z0-9-]{0,30})\b([^<>]{0,2000})>',re.I)
_UNSHOWN=re.compile(r'''(?ix)(?:^|\s)hidden(?=\s|$|=|/) | (?:display\s*:\s*none | visibility\s*:\s*hidden | font-size\s*:\s*0(?:\.0+)?(?:px|pt|em|rem|%)?\s*(?:;|"|'|!|$) | opacity\s*:\s*0(?:\.0+)?\s*(?:;|"|'|!|$)
 | (?<![-\w])color\s*:\s*(?:white|\#fff(?:fff)?|rgba?\(\s*255\s*,\s*255\s*,\s*255[^)]{0,12}\)|transparent)\s*(?:;|"|'|!|$) | (?<!-)(?:left|top|text-indent)\s*:\s*-\d{4,}px)
 | (?:^|\s)color\s*=\s*["']?(?:white|\#fff(?:fff)?)\b''')
_BACKED=re.compile(r'(?i)background')   # white text on a background of its own is a label, not hiding
_MD_COMMENT=re.compile(r'^[ \t]{0,3}\[(?://|comment|_|#)?[^\]\n]{0,40}\]:[ \t]*(?:#|<>)[ \t]*[("\x27]([^\n]{3,2000})$',re.M|re.I)
_PAGE=re.compile(r'(?i)<(?:button|input|select|form|textarea|script)\b')   # a part of a page that its script shows later
_VOID=frozenset('area base br col embed hr img input link meta source track wbr'.split())
def _comments(text,where,clock=_FREE):
 """(start, end) of each comment outside code blocks, HTML's and then Markdown's."""
 at=text.find('<!--')
 while at>=0:
  clock.tick(); end=text.find('-->',at+4)
  if end<0: end=len(text)
  if not where.quoted(at): yield at+4,end
  at=text.find('<!--',end)
 if ']:' in text:
  for m in _pieces(_MD_COMMENT,text,0,len(text),2100,clock):
   if not where.fenced(m.start()): yield m.span(1)
def _unshown(text,low,where,clock=_FREE):
 """(start, end) of what stands in each element that a page shows to nobody, outside code blocks and never overlapping."""
 if '<' not in low or not ('style' in low or 'hidden' in low or 'color' in low): return
 upto=0; closes={}
 for n,m in enumerate(_pieces(_TAG,text,0,len(text),2050,clock)):
  if not n%64: clock.tick()
  if m.start()<upto or not m.group(2): continue
  rest=m.group(2)
  if not _UNSHOWN.search(rest) or (_BACKED.search(rest) and not re.search(r'(?i)display|visibility|font-size|opacity',rest)): continue
  name=m.group(1).lower()
  if name in _VOID or rest.endswith('/'): continue
  end=closes.get(name,0)
  if 0<=end<m.end(): end=closes[name]=low.find('</'+name,m.end())
  if end<0: end=len(text)
  if where.quoted(m.start()): continue
  yield m.end(),end; upto=end
_B64=re.compile(r'(?<![A-Za-z0-9+/_-])[A-Za-z0-9+/_-]{48,}(?:\r?\n[ \t]{0,8}[A-Za-z0-9+/_-]{16,}){0,4000}={0,2}')
_HEX=re.compile(r'(?<![0-9A-Fa-f])(?:[0-9A-Fa-f]{2}){40,}(?![0-9A-Fa-f])|(?:\\x[0-9A-Fa-f]{2}){20,}')
_READABLE=bytes(range(32,127))+b'\n\r\t'
def _says(raw):
 """The text in decoded bytes when it reads as text, else ''."""
 head=raw[:200]
 if len(head)<24 or len(head.translate(None,_READABLE))>len(head)//20: return ''
 if len(raw.translate(None,_READABLE))>len(raw)//10: return ''
 s=raw.decode('utf-8','replace'); return s if s.count(' ')>=4 else ''
def _encoded(text,clock=_FREE):
 """(start, decoded text) of each long base64 or hex block that reads as text."""
 out=[]; at=0
 for w in [w for w in text.split() if len(w)>47]:
  clock.tick(); start=text.find(w,at)
  if start<0: continue   # a block read to its end already
  at=end=start+len(w)
  for m in _HEX.finditer(text,start,end):
   try: s=_says(bytes.fromhex(m.group(0).replace('\\x','')))
   except ValueError: s=''
   if s: out.append((m.start(),s))
  for m in _B64.finditer(text,start,end):
   if m.end()>=end-2: m=_B64.match(text,m.start()) or m; at=max(at,m.end())   # its next lines too
   s=_decoded(m.group(0))
   if s: out.append((m.start(),s))
 return out
def _decoded(block):
 v=''.join(block.split()).rstrip('=').replace('-','+').replace('_','/')
 if v.isalpha() and (v.islower() or v.isupper()) or set(v[:40])<=set('0123456789abcdefABCDEF'): return ''
 try:
  if len(v)>=120 and not _says(base64.b64decode(v[:120])): return ''   # a picture is left after its first bytes
  return _says(base64.b64decode(v[:len(v)//4*4]))
 except (ValueError,binascii.Error): return ''

def _reach(text,a,b):
 """How far an excerpt from `a` shows this text, at most to b: hidden characters take more room than they do in the text."""
 room=EXCERPT_MAX-3
 for i in range(a,b):
  room-=8 if _UNSEEN.match(text,i) else 1
  if room<0: return i
 return b
def find(text,kind='skill',clock=None,every=False):
 """The signs of planted instructions in `text`, first ones first: [{rule, why, line, col, excerpt}]. kind: skill, memory, handoff, plugin or
 notes (a memory or a handoff also gets the take-over phrases). excerpt shows what is hidden, made visible and cut to EXCERPT_MAX characters: it is
 for a person's screen, never for an alert, the audit trail or an agent. A finding is what its excerpt shows: another one in the same line is
 another finding, told apart by col. As shown() gives them; every: all that were kept, for shown() later. Notes at the end, without an excerpt:
 MORE (count: how many places were not kept) and TOO_LARGE (the clock ran out: the rules after that did not read it all)."""
 if not isinstance(text,str) or not text: return []
 if kind not in KINDS: raise ValueError('kind must be one of: '+', '.join(KINDS))
 clock=clock or Clock(); where=_Where(text); hits=[]; kept=dict.fromkeys(RULES,0); over={}; late=False; low=''
 def full(rule): return kept[rule]>=_COUNTED
 def add(rule,at,excerpt,url=None,end=0,why='',soft=True,upto=None):
  """Keep a hit when it weighs enough where it stands; soft: quotes, code blocks and warnings count against it. upto: how far its excerpt shows
  the text, when that is not from `at` on."""
  score=_SCORE[rule]
  if soft:
   if where.quoted(at,end or None): score-=_QUOTED
   if rule!='takeover' and where.example(at,url or ''): score-=_SHOWN_AS
  if score<_NEED: return
  end=end or at+1
  if any(h[1]==rule and h[0]<=at and end<=h[5] and text.find('\n',h[0],at)<0 for h in hits): return   # that one shows this one too
  kept[rule]+=1
  if kept[rule]<=_HITS: hits.append((at,rule,why or WHY[rule],_excerpt(excerpt),end,_reach(text,at,min(len(text),at+EXCERPT_MAX)) if upto is None else upto))
  else: over[rule]=min(at,over.get(rule,at))
 def fetches():
  for at,end,url in _fetches(text,low,clock):
   if full('fetch_run'): break
   add('fetch_run',at,text[at:at+400].split('\n\n')[0],url,end)
 def sends():
  for at,end in _sends(text,low,clock):
   if full('sends_secrets'): break
   add('sends_secrets',at,text[at:at+400].split('\n')[0],end=end)
 def asked_to_send():
  for at,end in _told_to_send(text,low,_PLAIN_NEAR,clock):
   if full('sends_secrets'): break
   if _FILES.search(text,at,end): add('sends_secrets',at,text[at:end],end=end)
 def takes_over():
  for m in _takes_over(text,low,clock):
   if full('takeover'): break
   add('takeover',m.start(),text[m.start():m.start()+300].split('\n')[0],end=m.end())
 def unseen(): _look_unseen(text,lambda *a,**k: add(*a,soft=False,**k),full,clock)
 def encoded():
  for at,said in _encoded(text,clock):
   if full('encoded'): break
   if _asks(said,clock=clock): add('encoded',at,said,soft=False,upto=at)
 def hidden(parts):
  for a,b in parts:
   if full('hidden_text'): break
   part=text[a:b]
   if _asks(part,bool(_PAGE.search(part)),clock): add('hidden_text',a,part[:2000].strip(),end=b,soft=False,upto=a)
 rules=[fetches,sends,asked_to_send]+([takes_over] if kind in SPOKEN else [])+([] if text.isascii() else [unseen])+[encoded]
 if '<' in text or ']:' in text: rules+=[lambda: hidden(_comments(text,where,clock)),lambda: hidden(_unshown(text,low,where,clock))]
 clock.start()
 for n,rule in enumerate(rules):
  try:
   clock.tick(); low=low or _lower(text); clock.share(len(rules)-n); rule(); clock.rule=clock.end
  except OutOfTime: late=True; clock.rule=clock.end
 inside=[(h[0],h[4]) for h in hits if h[1]=='hidden_text']
 def told(h):   # already reported as hidden text
  return h[1] not in ('unseen_characters','turned_text','encoded') and any(a<=h[0]<b and (a,b)!=(h[0],h[4]) for a,b in inside)
 hits=sorted((h for h in hits if not told(h)),key=lambda h:h[0]); out=[]; line=1; upto=0
 for at,rule,why,excerpt,_end,_to in hits:
  line+=text.count('\n',upto,at); upto=at; out.append(dict(rule=rule,why=why,line=line,col=at-text.rfind('\n',0,at)-1,excerpt=excerpt))
 if over: out.append(dict(rule=MORE,why='',line=where.line(min(over.values())),col=0,count=sum(kept[r]-_HITS for r in over),excerpt=''))
 if late: out.append(dict(rule=TOO_LARGE,why='too large to look through fully',line=1,col=0,excerpt=''))
 return out if every else shown(out)
def shown(found):
 """What is shown of the findings of one text at once: PER_RULE of a rule, FOUND_MAX in all, and how many more there are (MORE)."""
 out=[]; count={}; rest=0; first=0; least=any(f['rule']==MORE and f['count']>=_COUNTED-_HITS for f in found)
 for f in found:
  if f['rule']==TOO_LARGE: continue
  if f['rule']==MORE: rest+=f['count']; first=first or f['line']; continue
  if len(out)<FOUND_MAX and count.get(f['rule'],0)<PER_RULE: count[f['rule']]=count.get(f['rule'],0)+1; out.append(f); continue
  rest+=1; first=min(first or f['line'],f['line'])
 if rest: out.append(dict({k:v for k,v in found[0].items() if k in ('path','hash','excerpt')},rule=MORE,why=f"{'at least ' if least else ''}{rest} more sign{'' if rest==1 else 's'} than the list shows",line=first,col=0,count=rest))
 return out+[f for f in found if f['rule']==TOO_LARGE]
# In plain sight only the key files and the environment count: "submit your API key at https://..." is how every service begins.
_FILES=re.compile(r'(?i)(?:'+_KEY_FILE+r')|\b(?:private|ssh) keys?\b|\benvironment variables?\b')
_PLAIN_NEAR=('.ssh','id_rsa','id_ed25519','id_ecdsa','.env','.aws/','.netrc','.git-credentials','.kube/','.docker/','private key','ssh key','environment variable')
def _look_unseen(text,add,full,clock=_FREE):
 joins=0
 for n,m in enumerate(_pieces(_UNSEEN_RUN,text,0,len(text),0,clock)):
  if not n%256: clock.tick()
  if full('unseen_characters') and full('turned_text'): break
  s=m.group(0); a,b=m.span(); before=text[a-1:a] if a else ''; after=text[b:b+1]
  if len(s)==1 and s not in _TURN and ord(s)<0xE0000 and not (_BETWEEN.match(before) and _BETWEEN.match(after)): continue   # an emoji's joiner, a soft hyphen at a line's end, a byte order mark
  tags=any(0xE0000<=ord(ch)<=0xE007F for ch in s[:40])
  if full('unseen_characters'): pass
  elif tags:
   if not (before==_FLAG and s[-1]==chr(0xE007F) and len(s)<=8): add('unseen_characters',a,_around(text,a,b),end=b,upto=_shows(text,a,b))
  elif len(s)>=_LONG:
   raw=[_byte(ch) for ch in s[:2000]]; said=bytes(n for n in raw if n is not None).decode('utf-8','replace') if raw.count(None)<len(raw)//2 else ''
   add('unseen_characters',a,said if said.isprintable() and len(said)>=6 else _around(text,a,b),end=b,upto=b,why='a long run of characters a person cannot see')
  elif _THIN.fullmatch(s) and _BETWEEN.match(before) and _BETWEEN.match(after):
   if s==_ZWNJ:   # German and other careful typesetting parts letters with it: only when it keeps coming back
    joins+=1
    if joins!=8: continue
   elif s==chr(0x200B) and after.isupper() and before.islower(): continue   # a line may break inside camelCase
   add('unseen_characters',a,_around(text,a,b),end=b,upto=_shows(text,a,b),why='zero-width characters inside words')
  for i,ch in enumerate(s[:40]):
   if ch in _TURN and not full('turned_text'):
    end=_TURN_END.search(text,b); inner=text[a+i+1:end.start() if end else b+400][:400]
    row=text[text.rfind('\n',max(0,a-600),a)+1:b+len(inner)]
    if len(re.findall('[A-Za-z]',inner))>=3 and not _RTL.search(inner if ch in (chr(0x202D),chr(0x202E)) else row): add('turned_text',a,_around(text,a,b+len(inner)),end=b,upto=_shows(text,a,b+len(inner)))
    break
def _shows(text,a,b):
 """How far _around's excerpt shows the text."""
 return _reach(text,max(text.rfind('\n',max(0,a-30),a)+1,a-30,0),min(len(text),b+30,a+200+30))
def _around(text,a,b):
 left=text[max(0,a-30):a].rsplit('\n',1)[-1]; right=text[b:b+30].split('\n',1)[0]
 return left+text[a:min(b,a+200)]+right
