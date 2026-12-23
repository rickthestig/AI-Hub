"""What the board's table shows that the board itself does not carry (hub 1.244.0; docs/agent-board.md, "The board as a table"): how often each
open task was sent out, and what its runs were reported to cost and use. A read of records the hub keeps anyway (board_attempts, written for
every hand-out, and the cost ledger, hubstore/cost_ledger.py); the portal asks for it only while one of those columns shows. No table of its own.

An item's figures are its own (breaking it down, its reviews) and those of all its tasks, finished ones too. Cost and tokens are what was
reported: a run nobody reported on counts under runs and not under known, so a page can say "known for 2 of 5 runs" and never shows a guess."""
from hubstore.db import connect
from hubstore.board import OPEN

def board_figures():
 """Admin (portal): for each open board task and item: runs (how often it was sent out), known (how many of those runs have a reported cost),
 cost (US dollars at list prices, null when nothing was reported), unpriced (tokens of models without a price, not in the cost) and tokens."""
 marks=','.join('?'*len(OPEN)); args=tuple(OPEN)
 mine=f"SELECT id,product FROM board_tasks WHERE status IN ({marks}) OR product IN (SELECT id FROM board_tasks WHERE status IN ({marks}) AND kind='product')"
 out={}
 with connect() as c:
  opened={r[0] for r in c.execute(f"SELECT id FROM board_tasks WHERE status IN ({marks})",args)}
  def add(task,product,**n):
   for id in {task,product}&opened:   # a task counts for itself and for its item
    row=out.setdefault(id,dict(runs=0,known=0,cost=None,unpriced=0,tokens=None))
    for k,v in n.items():
     if v is not None: row[k]=(row[k] or 0)+v
  for r in c.execute(f"SELECT t.id,t.product,count(*) AS n FROM board_attempts a JOIN ({mine}) t ON t.id=a.task GROUP BY t.id,t.product",args+args): add(r['id'],r['product'],runs=r['n'])
  for r in c.execute(f"SELECT t.id,t.product,count(a.cost) AS known,sum(a.cost) AS cost,sum(a.unpriced) AS unpriced FROM cl_attempts a JOIN ({mine}) t ON t.id=a.task GROUP BY t.id,t.product",args+args):
   add(r['id'],r['product'],known=r['known'],cost=r['cost'],unpriced=r['unpriced'])
  for r in c.execute(f"SELECT t.id,t.product,sum(p.input+p.output+p.cache_read+p.cache_write) AS tokens FROM cl_reports p JOIN cl_attempts a ON a.id=p.attempt JOIN ({mine}) t ON t.id=a.task GROUP BY t.id,t.product",args+args):
   add(r['id'],r['product'],tokens=r['tokens'])
 for row in out.values():
  if row['cost'] is not None: row['cost']=round(row['cost'],6)
 return dict(figures=out)
