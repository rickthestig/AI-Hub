"""The arithmetic of an experiment's results (hub 1.324.0; docs/experiments.md, How the numbers are made). Plain Python, no database, no package.

What it must never do is call a difference real without enough runs to say so. So:
- Every average comes with its number of runs, the spread between them (sample standard deviation, lowest, highest) and a 95 percent interval: Student's t
  for measured numbers, Wilson's for a yes or no. One run has no spread and no interval.
- Two levels of a factor are compared inside each combination of the other factors (a stratum), and the differences are averaged with equal weight. Runs
  that failed are missing, and a stratum that has runs on one side only is left out and counted.
- Whether the difference could be chance: a permutation test inside the strata. It shuffles which run belongs to which level and counts how often chance alone
  gives a difference at least as large. It assumes no shape of the numbers. All orders are counted when there are few, else XS_DRAWS random ones from a fixed
  seed, so the same runs always give the same answer.
- Several levels against one baseline: Holm's correction.
- "different" needs XS_ENOUGH runs on both sides and a corrected p below XS_ALPHA. With so few runs that even the clearest order could not get below it, the
  answer is "not_enough", never "no difference". Otherwise it is "unclear", with the interval that says how large a difference would still fit."""
import itertools, math, random, statistics

XS_ALPHA=0.05
XS_ENOUGH=5        # runs on each side before a difference may be called one
XS_EXACT=20000     # up to so many orders are counted one by one
XS_DRAWS=10000

# ---- Student's t, by the incomplete beta function ----
def _beta_cf(a,b,x):
 tiny=1e-300; c=1.0; d=1-(a+b)*x/(a+1); d=1/(d if abs(d)>tiny else tiny); h=d
 for m in range(1,400):
  for num in (m*(b-m)*x/((a+2*m-1)*(a+2*m)),-(a+m)*(a+b+m)*x/((a+2*m)*(a+2*m+1))):
   d=1+num*d; d=1/(d if abs(d)>tiny else tiny); c=1+num/c; c=c if abs(c)>tiny else tiny; h*=d*c
  if abs(d*c-1)<1e-14: break
 return h
def xs_beta(a,b,x):
 """The regularized incomplete beta function."""
 if x<=0: return 0.0
 if x>=1: return 1.0
 front=math.exp(math.lgamma(a+b)-math.lgamma(a)-math.lgamma(b)+a*math.log(x)+b*math.log1p(-x))
 return front*_beta_cf(a,b,x)/a if x<(a+1)/(a+b+2) else 1-front*_beta_cf(b,a,1-x)/b
def xs_t_cdf(t,df):
 p=xs_beta(df/2,0.5,df/(df+t*t))/2
 return 1-p if t>0 else p
def xs_t_quantile(p,df):
 """The t that a share p of the distribution lies below (p over one half)."""
 lo,hi=0.0,1.0
 while xs_t_cdf(hi,df)<p and hi<1e9: hi*=2
 for _ in range(200):
  mid=(lo+hi)/2
  if xs_t_cdf(mid,df)<p: lo=mid
  else: hi=mid
  if hi-lo<1e-12*max(1,hi): break
 return (lo+hi)/2

# ---- one group of runs ----
def xs_yes_no(values): return bool(values) and all(v in (0,1) for v in values)
def xs_wilson(k,n,z=1.959963984540054):
 p=k/n; d=1+z*z/n; mid=(p+z*z/(2*n))/d; half=z*math.sqrt(p*(1-p)/n+z*z/(4*n*n))/d
 return max(0.0,mid-half),min(1.0,mid+half)
def xs_describe(values,yes_no=False):
 """{n, mean, sd, median, low, high, ci: [from, to] or None} of the runs' numbers. yes_no: the measure is a yes or no in the whole experiment."""
 n=len(values)
 if not n: return dict(n=0,mean=None,sd=None,median=None,low=None,high=None,ci=None)
 mean=math.fsum(values)/n; sd=statistics.stdev(values) if n>1 else None
 ci=None
 if n>1:
  if yes_no and xs_yes_no(values): ci=list(xs_wilson(sum(values),n))
  else: half=xs_t_quantile(0.975,n-1)*sd/math.sqrt(n); ci=[mean-half,mean+half]
 return dict(n=n,mean=mean,sd=sd,median=statistics.median(values),low=min(values),high=max(values),ci=ci)

# ---- one level against the baseline ----
def _strata(pairs): return [(list(a),list(b)) for a,b in pairs if a and b]
def _mean(v): return math.fsum(v)/len(v)
def _estimate(strata): return math.fsum(_mean(a)-_mean(b) for a,b in strata)/len(strata)
def _interval(strata):
 """A 95 percent interval of the average difference, or None when nothing says how much runs vary. With at least two runs in every cell: Welch's inside each
 stratum. Else from how the difference itself varies between the strata (at least two of them)."""
 est=_estimate(strata); s=len(strata)
 if all(len(a)>1 and len(b)>1 for a,b in strata):
  parts=[(statistics.variance(v)/len(v)/s**2,len(v)-1) for pair in strata for v in pair]; var=math.fsum(p for p,_ in parts)
  if not var: return [est,est]
  df=var*var/math.fsum(p*p/d for p,d in parts)
 elif s>1:
  ds=[_mean(a)-_mean(b) for a,b in strata]; var=statistics.variance(ds)/s; df=s-1
  if not var: return [est,est]
 else: return None
 half=xs_t_quantile(0.975,max(df,1))*math.sqrt(var); return [est-half,est+half]
def _orders(strata,most=10**9):
 n=1
 for a,b in strata:
  n*=math.comb(len(a)+len(b),len(a))
  if n>most: return n
 return n
def xs_chance(strata,seed=0):
 """How often chance alone gives a difference at least as large (two-sided p), and whether every order was counted."""
 est=abs(_estimate(strata)); s=len(strata); scale=max([abs(v) for a,b in strata for v in a+b]+[1e-300]); eps=1e-9*scale
 cells=[(a+b,len(a),len(b),math.fsum(a+b)) for a,b in strata]
 diff=lambda total,part,na,nb: part/na-(total-part)/nb
 if _orders(strata,XS_EXACT)<=XS_EXACT:
  each=[[diff(t,math.fsum(c),na,nb)/s for c in itertools.combinations(v,na)] for v,na,nb,t in cells]
  sums=[0.0]
  for ds in each: sums=[x+d for x in sums for d in ds]
  return sum(1 for x in sums if abs(x)>=est-eps)/len(sums),True
 r=random.Random(seed); hits=0
 for _ in range(XS_DRAWS):
  x=0.0
  for v,na,nb,t in cells: x+=diff(t,math.fsum(r.sample(v,na)),na,nb)
  hits+=abs(x/s)>=est-eps
 return (hits+1)/(XS_DRAWS+1),False
def xs_least(strata):
 """The smallest p that so few runs could give at all: the clearest order and its mirror image among all of them."""
 n=_orders(strata); mirrored=all(len(a)==len(b) for a,b in strata); return min(1.0,(2 if mirrored and n>1 else 1)/n)
def xs_compare(levels,better='higher',seed=0,yes_no=False,chance=True):
 """levels: [(name, [(this level's numbers, the baseline's numbers) per stratum])]. Returns per level {level, n, base_n, difference, ci, p, p_corrected, exact,
 strata, left_out, mean, base_mean (averaged over the strata like the difference), verdict: different, unclear or not_enough, says: better, worse or different}.
 yes_no: a share of yes, whose difference can't pass 1. chance False: no test and no verdict (while runs are still going)."""
 out=[]
 for name,pairs in levels:
  st=_strata(pairs); d=dict(level=name,n=sum(len(a) for a,_ in st),base_n=sum(len(b) for _,b in st),difference=None,ci=None,p=None,p_corrected=None,exact=None,strata=len(st),left_out=len(pairs)-len(st),verdict='not_enough',says='',mean=None,base_mean=None)
  if st:
   d['difference']=_estimate(st); d['ci']=_interval(st); d['mean'],d['base_mean']=(math.fsum(_mean(x[i]) for x in st)/len(st) for i in (0,1))
   if yes_no and d['ci']: d['ci']=[max(-1.0,d['ci'][0]),min(1.0,d['ci'][1])]
   if chance: d['p'],d['exact']=xs_chance(st,seed); d['least']=xs_least(st)
  out.append(d)
 tested=sorted((d for d in out if d['p'] is not None),key=lambda d:d['p']); m=len(tested); most=0.0
 for i,d in enumerate(tested): most=max(most,min(1.0,d['p']*(m-i))); d['p_corrected']=most   # Holm
 for d in out:
  if d['p'] is None or d['n']<XS_ENOUGH or d['base_n']<XS_ENOUGH or d['least']*m>=XS_ALPHA: continue
  if d['p_corrected']<XS_ALPHA and d['difference'] and not (d['ci'] and d['ci'][0]<=0<=d['ci'][1]):   # the test and the interval have to agree
   d['verdict']='different'; d['says']='different' if better not in ('higher','lower') else 'better' if (d['difference']>0)==(better=='higher') else 'worse'
  else: d['verdict']='unclear'
 for d in out: d.pop('least',None)
 return out
