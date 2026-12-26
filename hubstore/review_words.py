"""Which words of a review are a rule (hub 1.263.0, docs/lessons.md): what a person writes with Request changes, or in a note on a line, is offered back as a
rule for that project when it reads like one. Decided here, on the hub, with no model, by three plain questions about each sentence:

1. Does it say what to do or leave from now on? It needs a word of a rule: always, never, every, use, keep, avoid, prefer, do not, must, should, instead of ...
   "The total is wrong" describes a fault, so it is not offered.
2. Is it about one place only? With here, this line, typo, line 12 and the like it is not offered, unless it also says always, never or everywhere; one that begins
   with "it" or "this" never is. "Add a test for that" is one thing to do, "Always add a test" a rule.
3. Is it long enough to be understood later (three words), and no question? "Could you use the shared helper?" is an ask, not a question.

"Please" and a greeting go; everything else stays as it was written, file names too. English words only: a remark in another language is not offered."""
import re

RW_MOST=3       # offers one send may make
RW_LONG=600     # longer than this is a description, not a rule
_RW_GENERAL=re.compile(r"\b(?:always|never|everywhere|every ?time|every|any ?time|whenever|from now on|in general|all (?:of )?(?:our|the|new|your)|anywhere)\b",re.I)
_RW_RULE=re.compile(r"\b(?:use|avoid|prefer|keep|must|should|make sure|ensure|instead of|rather than|don't|do not|stop|no longer|only|without|follow|stick to|remember to|need(?:s)? to|has to|have to)\b",re.I)
_RW_NOBODY=re.compile(r"^(?:it|this|that|these|those|should|must)\b",re.I)   # what it is about stands somewhere else
_RW_PLACE=re.compile(r"\b(?:here|typo|typos|spelling|this (?:line|one|word|sentence|function|file|part|case|test|name|variable|comment|change)|that (?:line|one)|these lines?|those lines?|above|below|lines? \d+|twice in a row|missing (?:comma|semicolon|bracket|quote))\b",re.I)
_RW_NOT=re.compile(r"^(?:you|we) (?:must|should)(?:n['"+chr(0x2019)+r"]t| not)\s+",re.I)   # "You must not ..." is "Do not ..."
_RW_DONE=re.compile(r"^(?:have (?!(?:a|an|the|any|one|two|three|more|both|several|many)\b)|(?:be|see|get|need|find)\b)",re.I)   # "You should not have removed it", "... see two totals": what is, not what to do
_RW_MAY=re.compile(r"^you (?:(?:can|may)\b(?! (?:only|never|not)\b)|(?:could|might)\b)",re.I)   # a leave, not a rule
_RW_ASK=re.compile(r"^(?:(?:can|could|would|will) you|you (?:should|must|need to|have to)|i(?:'d| would) (?:like|prefer)(?: it if)? you(?: to)?|i want you to|let's|let us|we (?:should|must|need to|have to))\s+",re.I)
_RW_START=re.compile(r"^(?:(?:hi|hello|hey|thanks|thank you|ok(?:ay)?|also|and|but|so|then|btw|by the way|nit|minor|note|plus)\b[\s,:!.-]*(?:claude|codex|there|all|team)?\b[\s,:!-]*)+",re.I)
_RW_PLEASE=re.compile(r"[,\s]*\b(?:please|pls|plz|kindly)\b,?",re.I)
_RW_SPLIT=re.compile(r"(?<=[.!?])(?<!e\.g\.)(?<!i\.e\.)(?<!etc\.)\s+(?=[\"'(`A-Z0-9])|\n+")
_RW_BULLET=re.compile(r"^\s*(?:[-*"+chr(0x2022)+r"]|\d{1,2}[.):])\s+")

def rw_rule(sentence):
 """The sentence as a rule, or '' when it is none."""
 s=' '.join(_RW_BULLET.sub('',sentence or '').split())
 s=_RW_START.sub('',s); s=_RW_PLEASE.sub('',s).strip(' ,;:-')
 if _RW_MAY.match(s): return ''
 no=_RW_NOT.match(s); asked=no or _RW_ASK.match(s)
 if asked:
  s=s[asked.end():]
  if not no and s[:4].lower()=='not ': no=True; s=s[4:]   # "Could you not use tabs?"
  if no:
   if _RW_DONE.match(s): return ''
   s='Do not '+s
 if s.endswith('?'):
  if not asked: return ''
  s=s.rstrip('?').rstrip()
 s=s.rstrip('! ').strip()
 if len(re.findall(r"[^\W\d_][\w'-]*",s))<3 or len(s)>RW_LONG or _RW_NOBODY.match(s): return ''
 general=bool(_RW_GENERAL.search(s))
 if not general and (not _RW_RULE.search(s) or _RW_PLACE.search(s)): return ''
 return s[0].upper()+s[1:] if not re.match(r"[\w./-]*[./_][\w./-]*",s.split()[0]) else s   # a file name that begins it keeps its letters
def review_rules_of(text,most=RW_MOST):
 """The rules in a review's words, in their order, at most `most`."""
 out=[]
 for part in _RW_SPLIT.split(text or ''):
  r=rw_rule(part)
  if r and r.casefold() not in (x.casefold() for x in out): out.append(r)
  if len(out)>=most: break
 return out
