"""What an experiment showed (hub 1.324.0; docs/experiments.md): the page's numbers and sentences, and the files for a paper.

- Per combination: how many runs gave a result, failed or never ran, and for each measure the average, the spread between runs and a 95 percent interval.
- The comparison (hubstore/experiment_stats.py) is made for the main measure alone, the one that was chosen before the start. The other measures are shown with
  their spread and no verdict, since with many measures one of them always looks different by chance.
- While runs are still going there is no verdict either: only how things stand.
- What weakens a result is said beside it: failed runs that are left out, an early stop, runs added after a look, an image or a model that changed.
- xp_files: README.md (the plan, what ran, how the numbers are made), runs.csv (a row per run), summary.csv, comparison.csv, table.tex, figure.svg, plan.json and
  raw.jsonl (every run whole, with its output and earlier tries)."""
import csv, hashlib, html, io, json, math, re, statistics, time, zipfile
from hubstore.db import connect
from hubstore.experiment_stats import XS_ALPHA, XS_ENOUGH, xs_compare, xs_describe
from hubstore.experiments import XP_ALWAYS, XP_HOWS, XP_KINDS, XP_OWN, xp_combos, xp_label, xp_row, xp_settings
from hubstore.experiment_runs import xp_spent
from hubstore.formats import _cut

XP_TITLES=dict(seconds='Time',cost='Cost',tokens='Tokens',length='Length of the answer',passed='Passed',criteria='Criteria met',retries='Retries')
XP_UNITS=dict(seconds='s',cost='$')

def xp_fmt(v,name='',yes_no=False):
 """A number for people: three figures, time in seconds, money in dollars, a share of yes in percent."""
 if v is None: return 'none'
 if yes_no: return f'{v*100:.0f}%'
 a=abs(v)
 s='0' if v==0 else f'{v:,.0f}' if a>=999.5 else f'{v:.3g}' if a>=0.001 else f'{v:.1e}'
 if name=='cost': return ('-' if v<0 else '')+'$'+(f'{a:.2f}' if a>=1 else '0' if a<1e-9 else f'{a:.4f}' if a>=0.001 else f'{a:.{1-math.floor(math.log10(a))}f}')
 return s+(' s' if name=='seconds' else '')
def xp_names(plan): return [m['name'] for m in plan['measures']]+list(XP_OWN[plan['what']['kind']])+list(XP_ALWAYS)
def _title(name): return XP_TITLES.get(name,name)
def xp_value(plan,t,name):
 """One run's number for a measure, or None. A failed run counts 0 for the main measure when the plan said so before the start; one that never ran is always missing."""
 if name in XP_ALWAYS: return t[name] if t['state']=='done' else None
 if t['state']=='done': return t['vals'].get(name)
 return 0 if t['state']=='failed' and plan['failed_as']=='zero' and name==plan['main'] else None
def _trials(c,id): return [dict(r,**{k:json.loads(r[k]) for k in ('facts','vals','tries')}) for r in c.execute('SELECT * FROM exp_trials WHERE experiment=? ORDER BY place',(id,)).fetchall()]
def _yes_no(plan,rows,name):
 if name=='passed' or any(m['name']==name and m['how'] in ('answer','has') for m in plan['measures']) and plan['what']['kind']=='question': return True
 vs=[xp_value(plan,t,name) for t in rows]; vs=[v for v in vs if v is not None]
 return bool(vs) and name not in XP_ALWAYS+('length','retries','criteria') and all(v in (0,1) for v in vs)

_KEPT={}
def xp_compared(plan,rows,yes_no=False,chance=True):
 """The main measure of every level of the compared factor against the baseline, inside each combination of the others."""
 name=plan['compare']
 if not name: return []
 f=next(x for x in plan['factors'] if x['name']==name); combos=xp_combos(plan); by={}
 for t in rows:
  v=xp_value(plan,t,plan['main'])
  if v is None: continue
  k=combos[t['combo']]; by.setdefault((k[name],tuple(i for n,i in k.items() if n!=name)),[]).append(v)
 rest=sorted({tuple(i for n,i in k.items() if n!=name) for k in combos}); base=plan['baseline']
 what=[(i,[(by.get((i,s),[]),by.get((base,s),[])) for s in rest]) for i in range(len(f['levels'])) if i!=base]; key=hashlib.sha256(json.dumps([what,plan['better'],plan['seed'],yes_no,chance]).encode()).digest()
 if key not in _KEPT:   # up to a second and a half for a big one, and the page asks again and again
  while len(_KEPT)>40: _KEPT.pop(next(iter(_KEPT)),None)
  _KEPT[key]=xs_compare(what,plan['better'],plan['seed'],yes_no,chance)
 got=[dict(d) for d in _KEPT[key]]
 for d in got:
  d.update(name=f['levels'][d['level']]['label'],base=f['levels'][base]['label'])
 return got
def _say(plan,d,yes,running):
 """One comparison in a sentence. Never more than the runs allow."""
 m=plan['main']; what=_title(m) if m in XP_TITLES else m; a,b=d['name'],d['base']; fmt=lambda v: xp_fmt(v,m,yes)
 if d['difference'] is None: return f'{a} and {b} have no runs with a result that could be compared yet.'
 means=f"{what} is {fmt(d['mean'])} with {a} and {fmt(d['base_mean'])} with {b}, on average"
 if running: return means+f" ({d['n']} and {d['base_n']} runs so far)."
 if d['verdict']=='not_enough': return f"Too few runs to compare {a} with {b}: {d['n']} and {d['base_n']}. {means}, and that can be chance."+(f' Run each at least {XS_ENOUGH} times.' if min(d['n'],d['base_n'])<XS_ENOUGH else '')
 diff=lambda v: ('+' if v>0 else '')+(f'{v*100:.0f} points' if yes else fmt(v)); p=d['p_corrected']; chance='less than 0.1' if p<0.001 else f'{p*100:.1f}' if p<0.1 else f'{p*100:.0f}'
 fits=f" With 95 percent confidence the difference lies between {diff(d['ci'][0])} and {diff(d['ci'][1])}." if d['ci'] and d['ci'][0]!=d['ci'][1] else ''
 if d['verdict']=='different':
  word={'better':'better than','worse':'worse than','different':'different from'}[d['says']]
  return f"{a} is {word} {b}. {means}. Chance alone gives a difference this large in {chance} percent of cases.{fits}"
 if p<XS_ALPHA: return f"The runs point to a difference between {a} and {b}, but not clearly enough. {means}.{fits} More runs would tell."
 if not d['difference']: return f"No difference between {a} and {b}. {what} is {fmt(d['mean'])} with both, on average."+(fits or ' A small difference would not show in so few runs.')
 return f"No clear difference between {a} and {b}. {means}, and chance gives a difference this large in {chance} percent of cases.{fits}"

def xp_heads(pid):
 """The experiments of a project, newest first, for the list."""
 out=[]
 with connect() as c:
  for r in c.execute('SELECT id,name,state,why,wait,created,updated,started,finished,plan FROM experiments WHERE project=? ORDER BY created DESC',(pid,)).fetchall():
   n={k:v for k,v in c.execute('SELECT state,count(*) FROM exp_trials WHERE experiment=? GROUP BY state',(r['id'],)).fetchall()}; plan=json.loads(r['plan'])
   out.append(dict({k:r[k] for k in ('id','name','state','why','wait','created','updated','started','finished')},question=_cut(str(plan.get('question') or ''),200),runs=sum(n.values()),over=sum(n.get(k,0) for k in ('done','failed','lost')),done=n.get('done',0)))
 return out
def xp_view(owner,id):
 """One experiment whole: the plan, where it stands, the numbers per combination, what they say, and its runs."""
 now=time.time()
 with connect() as c:
  r=xp_row(c,id); rows=_trials(c,id); spent,unknown=xp_spent(c,id); project_name=c.execute('SELECT name FROM projects WHERE id=?',(r['project'],)).fetchone()[0]
 plan=r['plan']; head={k:r[k] for k in ('id','project','name','state','why','wait','created','started','finished','fingerprint','limits','log')}; head.update(project_name=project_name,mine=r['owner']==owner)
 if r['state']=='draft': return dict(head,plan=plan)
 count={k:sum(1 for t in rows if t['state']==k) for k in ('waiting','sent','running','done','failed','lost')}; combos=xp_combos(plan); names=xp_names(plan); yes={n:_yes_no(plan,rows,n) for n in names}
 kept=[n for n in names if any(xp_value(plan,t,n) is not None for t in rows)]; table=[]
 for i,k in enumerate(combos):
  mine=[t for t in rows if t['combo']==i]; ms={n:xs_describe([v for t in mine for v in [xp_value(plan,t,n)] if v is not None],yes[n]) for n in kept}
  for n,d in ms.items(): d['text']=_spread(d,n,yes[n])
  table.append(dict(i=i,label=xp_label(plan,k) or 'All runs',levels=k,runs=len(mine),**{s:sum(1 for t in mine if t['state']==s) for s in ('done','failed','lost')},open=sum(1 for t in mine if t['state'] in ('waiting','sent','running')),measures=ms,
   points=[dict(v=xp_value(plan,t,plan['main']),run=t['id'],text=xp_fmt(xp_value(plan,t,plan['main']),plan['main'],yes[plan['main']]),round=t['round']) for t in mine if xp_value(plan,t,plan['main']) is not None]))
 running=r['state']=='running'; compared=xp_compared(plan,rows,yes[plan['main']],not running); says=[_say(plan,d,yes[plan['main']],running) for d in compared]
 left=count['waiting']+count['sent']+count['running']; pace=_pace(rows,plan['together']); each=[t['cost'] for t in rows if t['cost'] is not None and t['state'] in ('done','failed')]
 used=sorted({t['facts']['revision'] for t in rows if t['facts'].get('revision')}); fixed=dict(revision=', '.join(map(str,used)) or str(r['frozen'].get('revision') or ''),seeds=sorted({t['facts'].get('seed','given') for t in rows if t['state']=='done'}),image=r['frozen'].get('image') or '',commands=r['frozen'].get('commands') or '',computer=r['frozen'].get('computer') or '')
 keep=('id','place','combo','round','seed','state','seconds','cost','tokens','why','finished','vals','facts')
 return dict(head,plan=plan,settings=[xp_settings(plan,k) for k in combos] if plan['what']['kind']=='command' else None,count=count,runs=len(rows),repeats=max([t['round'] for t in rows] or [0]),spent=round(spent,6),unknown_cost=unknown,fixed=fixed,
  ahead=dict(runs=left,seconds=round(pace*left) if left and pace is not None else None,usd=round(sum(each)/len(each)*left,4) if left and len(each)>2 else None),
  measures=[dict(name=n,title=_title(n),yes_no=yes[n],main=n==plan['main'],unit=XP_UNITS.get(n,'')) for n in kept],table=table,chart=_axis(dict(name=plan['main'],yes_no=yes[plan['main']]),[t for t in table if t['points']]) if any(t['points'] for t in table) else None,compared=compared,says=says,notes=_notes(r,plan,rows,count,compared,unknown),
  trials=[dict({k:t[k] for k in keep},label=table[t['combo']]['label'],tries=len(t['tries']),taken=t['started']) for t in rows],now=now)
def _pace(rows,together):
 """Seconds from one run to the next, or None (1.326.2): how far apart runs ended, since a computer also has to fetch and start each; not less than a run itself takes. The middle of them, so
 that a pause doesn't count."""
 over=[t for t in rows if t['state'] in ('done','failed') and t['seconds'] is not None]
 if len(over)<3: return None
 ends=sorted(t['finished'] or 0 for t in over); return max(statistics.median(b-a for a,b in zip(ends,ends[1:])),sum(t['seconds'] for t in over)/len(over)/together)
def _notes(r,plan,rows,count,compared,unknown):
 """What a reader has to know beside the numbers."""
 out=[]; bad=count['failed']+count['lost']; left=count['waiting']
 if bad: out.append(f"{bad} of {len(rows)} runs gave no result ({count['failed']} failed, {count['lost']} did not run). "+('A failed one counts 0 for the main measure, as planned.' if plan['failed_as']=='zero' and count['failed'] else ('It is' if bad==1 else 'They are')+' left out of the averages, and a setting that fails often can look better than it is: see how many runs each has.'))
 if r['state'] in ('paused','done') and left: out.append(f'It stopped early: {left} runs are missing.')
 if any(x.get('seen') for x in r['log']): out.append('Runs were added after results could be seen. That makes chance look like a result more often than the numbers say.')
 skip=sum(d['left_out'] for d in compared)
 if skip and r['state']!='running': out.append('Some combinations have results on one side only and are not part of the comparison.')
 others=[f for f in plan['factors'] if f['name']!=plan['compare'] and len(f['levels'])>1]
 if compared and others: out.append('The comparison is made inside each '+' and '.join(f['name'] for f in others)+' and averaged. It says something about these settings, not about others that were not tried.')
 done=[t for t in rows if t['state']=='done']
 for key,what in (('image','the Docker image'),('commands','the commands')):
  if len({t['facts'].get(key) for t in done if t['facts'].get(key)})>1: out.append(f'Not every run used the same: {what} changed.')
 if plan['what']['kind']=='question':
  who={}
  for t in done: who.setdefault(xp_settings(plan,xp_combos(plan)[t['combo']])['model'],set()).add(t['facts'].get('model') or '')
  for w,ms in who.items():
   if len(ms)>1: out.append(f"{r['frozen']['writers'][w]['label']} answered with more than one model: {', '.join(sorted(m or 'not said' for m in ms))}.")
 if unknown and plan['what']['kind']=='command' and r['limits'].get('usd'): out.append('The program did not say what every run cost, so the limit in dollars does not hold for those.')
 if unknown and plan['what']['kind']!='command': out.append(f"What {unknown} run{' cost is' if unknown==1 else 's cost is'} not known, so the sum is higher than it says.")
 return out
def xp_trial(id,run):
 """One run whole: its settings, what is recorded of it, and what it said."""
 with connect() as c:
  r=xp_row(c,id); t=c.execute('SELECT * FROM exp_trials WHERE id=? AND experiment=?',(run,id)).fetchone()
 if not t: raise ValueError('No such run')
 t=dict(t,**{k:json.loads(t[k]) for k in ('facts','vals','tries','extra')}); k=xp_combos(r['plan'])[t['combo']]; s=xp_settings(r['plan'],k)
 names={f['name']:f['levels'][k[f['name']]]['label'] for f in r['plan']['factors']}
 return dict({x:t[x] for x in ('id','place','round','seed','state','facts','vals','tries','seconds','cost','tokens','why','output','sent','started','finished')},settings=[dict(name=n,label=names[n],value=v if not isinstance(v,str) or v!=names[n] else None) for n,v in s.items()],
  task=t['extra'].get('task') or '',preview=t['extra'].get('preview') or '')

# ---- the files ----
def _cell(v):
 """A cell that a spreadsheet does not take for a formula."""
 if v is None: return ''
 if isinstance(v,bool): return str(v).lower()
 if isinstance(v,(int,float)): return repr(v)
 v=str(v); return "'"+v if v[:1] in ('=','+','-','@','\t','\r') else v
def _csv(rows):
 f=io.StringIO(); w=csv.writer(f,lineterminator='\n')
 for r in rows: w.writerow([_cell(v) for v in r])
 return f.getvalue()
def _stamp(t): return time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime(t)) if t else ''
def _tex(s): return re.sub(r'[\\&%$#_{}~^]',lambda m: {'\\':r'\textbackslash{}','~':r'\textasciitilde{}','^':r'\textasciicircum{}'}.get(m.group(0),'\\'+m.group(0)),str(s))
def _md(s): return re.sub(r'([|\\`*_<>\[\]])',r'\\\1',' '.join(str(s).split()))
def _spread(d,name,yes):
 if not d['n']: return ''
 if yes: return f"{round(d['mean']*d['n'])} of {d['n']} ({xp_fmt(d['mean'],name,True)})"
 return xp_fmt(d['mean'],name)+(f" ± {xp_fmt(d['sd'],name)}" if d['sd'] is not None else '')
def _axis(m,rows):
 """Where the main measure's scale starts and ends, and its marks: {low, high, ticks: [{at, text}]}; None without a number."""
 d=[(t,t['measures'][m['name']]) for t in rows]; vals=[p['v'] for t in rows for p in t['points']]+[x for _,s in d if s['ci'] for x in s['ci']]; lo,hi=(0,1) if m['yes_no'] else (min(vals),max(vals))
 if not m['yes_no']:
  if lo>0 and lo<hi*0.5: lo=0
  pad=(hi-lo or abs(hi) or 1)*0.05; lo=lo if lo==0 else lo-pad; hi+=pad
 step=_nice((hi-lo)/5); ticks=[]; x=math.ceil(lo/step-1e-9)*step
 while x<=hi+step*1e-6 and len(ticks)<12: at=0 if abs(x)<step*1e-6 else x; ticks.append(dict(at=at,text=xp_fmt(at,m['name'],m['yes_no']))); x+=step
 return dict(low=lo,high=hi,ticks=ticks)
def xp_figure(v):
 """The main measure as a picture: a row per combination, every run as a dot, the average and its 95 percent interval."""
 m=next((x for x in v['measures'] if x['main']),None); rows=[t for t in v['table'] if t['points']][:60]
 if not m or not rows: return ''
 d=[(t,t['measures'][m['name']]) for t in rows]; a=v['chart']; lo,hi,ticks=a['low'],a['high'],a['ticks']
 left,right,top,rh=250,700,16,30; h=top+rh*len(d)+52; X=lambda a: round(left+(a-lo)/(hi-lo)*(right-left),1); esc=html.escape
 out=[f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 720 {h}" width="720" height="{h}" font-family="Helvetica, Arial, sans-serif" font-size="12"><title>{esc(v["name"])}: {esc(m["title"])}</title><rect width="720" height="{h}" fill="#ffffff"/>']
 for a in ticks: out.append(f'<line x1="{X(a["at"])}" y1="{top}" x2="{X(a["at"])}" y2="{top+rh*len(d)}" stroke="#e3e3e0"/><text x="{X(a["at"])}" y="{top+rh*len(d)+18}" text-anchor="middle" fill="#5c5c58">{esc(a["text"])}</text>')
 for i,(t,s) in enumerate(d):
  y=top+rh*i+rh/2; out.append(f'<text x="{left-14}" y="{y+4}" text-anchor="end" fill="#1b1b19">{esc(_cut(t["label"],38))}</text>')
  for j,p in enumerate(t['points']): out.append(f'<circle cx="{X(p["v"])}" cy="{round(y+6+((j*7)%13-6)*0.4,1)}" r="3.5" fill="#2a78d6" fill-opacity="0.5"/>')
  if s['ci']: out.append(f'<line x1="{X(s["ci"][0])}" y1="{y-5}" x2="{X(s["ci"][1])}" y2="{y-5}" stroke="#0b0b0b" stroke-width="2"/>')
  out.append(f'<circle cx="{X(s["mean"])}" cy="{y-5}" r="5" fill="#0b0b0b" stroke="#ffffff" stroke-width="2"/>')
 out.append(f'<text x="{(left+right)/2}" y="{h-10}" text-anchor="middle" fill="#1b1b19">{esc(m["title"])}{" (share of yes)" if m["yes_no"] else ""}{f", the first {len(rows)} settings" if len(rows)<sum(1 for t in v["table"] if t["points"]) else ""}. Dots: runs. Black: average and 95% interval</text></svg>')
 return '\n'.join(out)+'\n'
def _nice(x):
 p=10**math.floor(math.log10(x)); return next(k*p for k in (1,2,2.5,5,10) if k*p>=x*0.999)
def xp_files(owner,id):
 """{name: text} of the files for a paper."""
 v=xp_view(owner,id)
 if v['state']=='draft': raise ValueError('It has not started, so there is nothing to export yet')
 plan=v['plan']; combos=xp_combos(plan); names=xp_names(plan); fs=[f['name'] for f in plan['factors']]
 with connect() as c: r=xp_row(c,id); rows=_trials(c,id)
 lab=lambda t: [plan['factors'][i]['levels'][combos[t['combo']][n]]['label'] for i,n in enumerate(fs)]
 runs=[['order','combination','repeat','seed',*fs,'state','earlier_tries',*[n for n in names if n not in XP_ALWAYS],'seconds','cost_usd','tokens','revision','agent','model','computer','image','commands','seed_given','started_utc','finished_utc','note']]
 for t in rows: runs.append([t['place'],t['combo']+1,t['round'],t['seed'],*lab(t),dict(waiting='missing',sent='missing',running='missing',lost='did not run').get(t['state'],t['state']),len(t['tries']),*[t['vals'].get(n) for n in names if n not in XP_ALWAYS],t['seconds'],t['cost'],t['tokens'],t['facts'].get('revision'),t['facts'].get('agent'),t['facts'].get('model') or t['facts'].get('asked'),t['facts'].get('computer'),t['facts'].get('image'),t['facts'].get('commands'),{'given':'yes','not given':'no'}.get(t['facts'].get('seed'),'yes' if plan['what']['kind']=='command' and t['facts'] else ''),_stamp(t['started']),_stamp(t['finished']),t['why']])
 summary=[['combination',*fs,'measure','runs_with_a_number','runs_done','runs_failed','runs_not_run','runs_missing','mean','sd','median','lowest','highest','ci95_from','ci95_to']]
 for t in v['table']:
  for m in v['measures']:
   d=t['measures'][m['name']]; ci=d['ci'] or [None,None]; summary.append([t['i']+1,*[plan['factors'][i]['levels'][t['levels'][n]]['label'] for i,n in enumerate(fs)],m['name'],d['n'],t['done'],t['failed'],t['lost'],t['open'],d['mean'],d['sd'],d['median'],d['low'],d['high'],*ci])
 comp=[['setting','baseline','measure','runs','baseline_runs','mean','baseline_mean','difference','ci95_from','ci95_to','p_permutation','p_holm','every_order_counted','strata','verdict']]
 if v['state']!='running':
  for d in v['compared']: ci=d['ci'] or [None,None]; comp.append([d['name'],d['base'],plan['main'],d['n'],d['base_n'],d['mean'],d['base_mean'],d['difference'],*ci,d['p'],d['p_corrected'],d['exact'],d['strata'],d['verdict']])
 ms=v['measures']; short=[m for m in ms if m['main']]+[m for m in ms if not m['main']]
 tex=['% '+_tex(v['name'])+'. Mean and standard deviation between runs. Needs \\usepackage{booktabs}.','\\begin{tabular}{l'+'r'*(len(short)+1)+'}','\\toprule',' & '.join(['Setting','Runs']+[_tex(m['title']) for m in short])+' \\\\','\\midrule']
 for t in v['table']: tex.append(' & '.join([_tex(t['label']),f"{t['done']}/{t['runs']}"]+[_tex(_spread(t['measures'][m['name']],m['name'],m['yes_no'])).replace('±','$\\pm$') for m in short])+' \\\\')
 tex+=['\\bottomrule','\\end{tabular}','']
 raw=''.join(json.dumps(dict(order=t['place'],combination=t['combo']+1,repeat=t['round'],seed=t['seed'],settings=xp_settings(plan,combos[t['combo']]),state=t['state'],measures=t['vals'],seconds=t['seconds'],cost_usd=t['cost'],tokens=t['tokens'],recorded=t['facts'],started=t['started'],finished=t['finished'],note=t['why'],output=t['output'],earlier_tries=t['tries']),ensure_ascii=False)+'\n' for t in rows)
 out={'README.md':_readme(v,r,short),'plan.json':json.dumps(dict(fingerprint=v['fingerprint'],plan=plan,resolved=r['frozen'],limits=v['limits'],log=v['log']),ensure_ascii=False,indent=1)+'\n','runs.csv':_csv(runs),'summary.csv':_csv(summary),'table.tex':'\n'.join(tex),'raw.jsonl':raw}
 if len(comp)>1: out['comparison.csv']=_csv(comp)
 fig=xp_figure(v)
 if fig: out['figure.svg']=fig
 return out
def _readme(v,r,short):
 p=v['plan']; w=p['what']; f=v['fixed']; q=lambda s: '\n'.join('> '+l for l in str(s).split('\n')); L=[f"# {_md(v['name'])}",'',f"**The question:** {_md(p['question'])}",'']
 if p['expect']: L+=[f"**Expected before the start:** {_md(p['expect'])}",'']
 L+=['## What the runs say','']+([f'- {_md(s)}' for s in v['says']] or ['- Nothing was compared: see the table.'])+[f'- {_md(n)}' for n in v['notes']]+['']
 L+=['| Setting | Runs | '+' | '.join(_md(m['title']) for m in short)+' |','|---|---|'+'---|'*len(short)]
 for t in v['table']: L.append(f"| {_md(t['label'])} | {t['done']} of {t['runs']} | "+' | '.join(_spread(t['measures'][m['name']],m['name'],m['yes_no']) or '-' for m in short)+' |')
 L+=['','Average ± standard deviation between runs; for a yes or no, how many were yes.','','## The plan, fixed at the start','',f"- Fixed on {_stamp(v['started'])}, fingerprint `{v['fingerprint']}` (plan.json)",f"- What ran: {XP_KINDS[w['kind']].lower()}"+(f", the check `{w['check']}`"+(f" in {w['image']}" if w['image'] else ', directly on the computer') if w['kind']=='command' else '')]
 for x in p['factors']: L.append(f"- {x['name']}: "+', '.join(_md(l['label']) for l in x['levels']))
 L+=[f"- Runs of each combination: {p['repeats']}, seeds {p['seed']} to {p['seed']+v['repeats']-1}, the same for every combination"+(". Not every model could be given one: the same run can come out differently" if 'not given' in f['seeds'] else ''),f"- Main measure: {p['main']}, {p['better']} is better"+(f"; {p['compare']} is compared with {next(x for x in p['factors'] if x['name']==p['compare'])['levels'][p['baseline']]['label']}" if p['compare'] else ''),
  '- A failed run '+('counts 0 for the main measure' if p['failed_as']=='zero' else 'is left out of the averages')+'; one that never ran is missing']
 if p['measures'] and w['kind']=='question': L+=[f"- {m['name']}: {XP_HOWS[m['how']].lower()}" for m in p['measures']]
 if f['revision']: L.append(f"- Revision{'s' if ',' in f['revision'] else ''} {f['revision']} of the project {_md(v['project_name'])}")
 if f['image']: L.append(f"- Image {f['image']}")
 if f['commands']: L.append(f"- Fingerprint of the commands: {f['commands']}")
 if w.get('text'): L+=['','The text that was sent, with its blanks:','',q(w['text'])]
 L+=['','## What happened','']+[f"- {_stamp(x['at'])}: {_md(x['text'])}" for x in v['log']]
 L+=['',f"Known cost: ${v['spent']:.4f}"+(f", and {v['unknown_cost']} run{'' if v['unknown_cost']==1 else 's'} whose cost is not known" if v['unknown_cost'] else '')+'.','','## How the numbers are made','',
  '- Runs went one combination after the other in a random order, drawn anew for every round from the first seed.',
  "- 95 percent intervals: Student's t for numbers, Wilson's for a yes or no.",
  f"- The comparison: the difference to the baseline inside each combination of the other settings, averaged with equal weight; a permutation test (two-sided) inside those combinations; Holm's correction over the settings. A difference is called one only with at least {XS_ENOUGH} runs on both sides and a corrected p below 0.05.",
  '- Only the main measure is tested. The others are shown for the record.','','## Files','','- runs.csv: a row per run, missing ones included','- summary.csv: every measure of every combination','- comparison.csv: the comparison above','- table.tex and figure.svg: for a paper','- plan.json: the plan with everything it named','- raw.jsonl: every run whole, with what it printed','',
  'runs.csv and raw.jsonl name your computers. Look through them before you publish them.','','Made by AI Hub.','']
 return '\n'.join(L)
def xp_zip(owner,id):
 """(file name, bytes) of all the files in one."""
 files=xp_files(owner,id); f=io.BytesIO()
 with connect() as c: name=re.sub(r'[^a-z0-9]+','-',xp_row(c,id)['name'].lower()).strip('-')[:50] or 'experiment'
 with zipfile.ZipFile(f,'w',zipfile.ZIP_DEFLATED) as z:
  for n,t in files.items(): z.writestr(zipfile.ZipInfo(f'{name}/{n}',time.gmtime()[:6]),t,zipfile.ZIP_DEFLATED)
 return name+'.zip',f.getvalue()
