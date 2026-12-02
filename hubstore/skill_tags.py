"""Purpose tags for the skill store (web, security, science, ...): generated from each skill's name, description and SKILL.md, so the
store can be filtered by what a skill is for. The tags and their words are in hubstore/skill_tag_rules.py.

A skill is tagged when it is published, and every skill tagged under older rules (or never tagged) is tagged again when the hub starts, so
the whole store always carries tags. A skill can also name tags itself with a `tags:` line in its SKILL.md frontmatter (ids or labels from
the list, for example `tags: [security, web]`); those are kept first and the generated ones follow. Tags live in their own table, so an
older release that does not know them simply ignores it."""
import json, re
from hubstore.db import connect
from hubstore.skill_tag_rules import OTHER, RULES, SKILL_TAGS

MAX_TAGS = 4; BODY_CHARS = 8000; KEEP_SHARE = 0.3
POINTS = {'n': 3, 'd': 2, 'b': 1}; CAPS = {'n': 9, 'd': 6, 'b': 4}
# Clauses that point at other skills ("for web motion use apple-design", "Don't use for alert triage", "prefer shifty-tweening") name
# what a skill is NOT for, so they are dropped before scoring.
_SKILL = r'`?[\w./-]+`?(?:\s+(?:or|and|/)\s+`?[\w./-]+`?)*(?:\s+skills?)?'
_ELSEWHERE = re.compile(r'(?:\b(?:do not|don\'t|never) use (?:this |it )?(?:skill )?for\b|\bnot for\b|\b(?:prefer|compare with)\s+(?!this\b|it\b))'
 r'[^.;]*|\brather than\b[^.;,]*|\(use [^)]*\)|\bfor\b[^.;:()]{0,80}?,?\s+use\s+(?:the\s+)?' + _SKILL + r'(?=\s*(?:[.;,)]|$|instead\b|directly\b))'
 r'|\buse\s+(?:the\s+)?' + _SKILL + r'\s+instead\b[^.;]*|\bfor\b[^.;:()]{0,80}?,?\s+use\s+the\s+[\w/ -]{1,40}?\s+skills?\b[^.;]*', re.I)
with connect() as c:
 c.execute('CREATE TABLE IF NOT EXISTS skill_tags(name TEXT PRIMARY KEY,tags TEXT NOT NULL,rules INTEGER NOT NULL)')

def _compile(keyword):
 pattern, scopes = keyword if isinstance(keyword, tuple) else (keyword, 'ndb')
 return re.compile(r'(?<![\w])(?:' + pattern + r')(?![\w])', re.I), scopes
_RULES = tuple((tag, tuple(_compile(k) for k in words)) for tag, _label, words in SKILL_TAGS)
_BY_TAG = dict(_RULES); _ORDER = {tag: i for i, tag in enumerate(_BY_TAG)}
SKILL_TAG_LABELS = {tag: label for tag, label, _w in SKILL_TAGS}
SKILL_TAG_LABELS[OTHER[0]] = OTHER[1]
_BY_WORD = {w.casefold(): tag for tag, label in SKILL_TAG_LABELS.items() for w in (tag, label)}

def _body(skill_md):
 """The SKILL.md text after its frontmatter, cut to BODY_CHARS (the start says what a skill is for; long references would add noise)."""
 text = skill_md.replace('\r\n', '\n')
 if text.lstrip('﻿').startswith('---'):
  end = text.find('\n---', 3)
  if end > 0: text = text[end + 4:]
 return text[:BODY_CHARS]
def _points(rules, scope, text):
 """Points for one part of a skill (POINTS[scope] for each keyword found there), capped at CAPS[scope] so one long list of words cannot
 drown the rest. Stops looking once the cap is reached."""
 got = 0
 for rx, scopes in rules:
  if scope in scopes and rx.search(text):
   got += POINTS[scope]
   if got >= CAPS[scope]: return CAPS[scope]
 return got
def skill_tags_classify(name: str, description: str, skill_md: str = ''):
 """The generated purpose tags for one skill, best first. A tag needs 3 points from the name and description, or 2 there and support in
 the body; tags far behind the best one are dropped. A skill that matches nothing that way takes its best body match, else 'other'."""
 name = re.sub(r'[-_.:]+', ' ', name); description = _ELSEWHERE.sub(' ', description)
 head = {}
 for tag, rules in _RULES:
  points = _points(rules, 'n', name) + _points(rules, 'd', description)
  if points: head[tag] = points
 body, text = {}, []
 def support(tags):
  """Body points for these tags only: the body is the slow part, and only tags the name or description suggest need it (all of them
  when nothing qualifies)."""
  if not text: text.append(_ELSEWHERE.sub(' ', _body(skill_md or '')))
  for tag in tags:
   if tag not in body: body[tag] = _points(_BY_TAG[tag], 'b', text[0])
 support(head)
 good = [t for t in head if head[t] >= 3 or (head[t] >= 2 and body[t] >= 1)]
 if not good:
  support(_BY_TAG)
  good = [t for t in _BY_TAG if body[t] >= 3] or list(head)
 if not good: return [OTHER[0]]
 total = {t: head.get(t, 0) + body[t] for t in good}
 good.sort(key=lambda t: (-total[t], _ORDER[t]))
 floor = max(3, total[good[0]] * KEEP_SHARE)
 return [t for i, t in enumerate(good) if i == 0 or total[t] >= floor][:MAX_TAGS]
def _declared(skill_md):
 """Tags the skill names itself: a `tags:` frontmatter line (a [list] or comma list) or an indented `- item` list under it. Unknown words are ignored."""
 m = re.match(r'﻿?---\r?\n(.*?)\r?\n---', skill_md, re.S)
 if not m: return []
 lines = m.group(1).splitlines(); words = []
 for i, line in enumerate(lines):
  hit = re.match(r'^tags:\s*(.*)$', line)
  if not hit: continue
  words = re.split(r'[,\[\]]', hit.group(1))
  for more in lines[i + 1:]:
   item = re.match(r'^\s+-\s*(.+)$', more)
   if not item: break
   words.append(item.group(1))
  break
 tags = [_BY_WORD.get(w.strip().strip('\'"').casefold()) for w in words]
 return list(dict.fromkeys(t for t in tags if t and t != OTHER[0]))
def skill_tags_for(name: str, description: str, files: dict):
 """Declared tags first, then the generated ones, at most MAX_TAGS in all."""
 skill_md = files.get('SKILL.md', '')
 declared = _declared(skill_md)[:MAX_TAGS]
 auto = [t for t in skill_tags_classify(name, description, skill_md) if t not in declared and not (declared and t == OTHER[0])]
 return declared + auto[:max(0, MAX_TAGS - len(declared))]
def _save_tags(c, name, tags):
 c.execute('INSERT INTO skill_tags VALUES(?,?,?) ON CONFLICT(name) DO UPDATE SET tags=excluded.tags,rules=excluded.rules', (name, json.dumps(tags), RULES))
def skill_tags_refresh(force: bool = False):
 """Tag every skill that has no tags yet or was tagged under older rules (force: every skill). Runs when the hub starts."""
 done = 0
 with connect() as c:
  rows = c.execute('''SELECT s.name,v.description,v.files FROM skills s JOIN skill_versions v ON v.name=s.name AND v.version=s.latest
   LEFT JOIN skill_tags t ON t.name=s.name WHERE ? OR t.name IS NULL OR t.rules<>?''', (int(bool(force)), RULES)).fetchall()
  for r in rows:
   _save_tags(c, r['name'], skill_tags_for(r['name'], r['description'], json.loads(r['files']))); done += 1
  c.execute('DELETE FROM skill_tags WHERE name NOT IN (SELECT name FROM skills)')
 return {'tagged': done}
def skill_tags_list():
 """Every purpose tag (id and label) with how many skills carry it, most used first. Feeds the portal's Purpose chips."""
 counts = {}
 with connect() as c:
  for r in c.execute('SELECT t.tags FROM skill_tags t JOIN skills s ON s.name=t.name'):
   for tag in json.loads(r['tags']): counts[tag] = counts.get(tag, 0) + 1
 order = list(SKILL_TAG_LABELS)
 return [dict(id=t, label=SKILL_TAG_LABELS.get(t, t), skills=n) for t, n in sorted(counts.items(), key=lambda kv: (-kv[1], order.index(kv[0]) if kv[0] in order else 99))]
def skill_tag_id(word: str):
 """The tag id for an id or label ('security', 'Web dev'); ValueError for a word that is not a tag."""
 tag = _BY_WORD.get(str(word).strip().casefold())
 if not tag: raise ValueError('Unknown tag. Tags: ' + ', '.join(SKILL_TAG_LABELS))
 return tag

skill_tags_refresh()
