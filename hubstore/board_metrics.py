"""Owner dashboard aggregates over completed work, with no task text or credentials."""
def snapshot(c, now):
    rows = c.execute("""
        SELECT a.label, a.agent, a.model, count(*) AS completed,
               sum(CASE WHEN t.attempts=0 AND NOT EXISTS (
                   SELECT 1 FROM board_events e WHERE e.task=t.id AND e.text LIKE '%: FIX: %'
               ) THEN 1 ELSE 0 END) AS first_pass,
               avg(t.finished-t.created) AS elapsed
        FROM board_tasks t LEFT JOIN board_agents a ON a.id=t.assignee
        WHERE t.kind='task' AND t.status='done' AND t.finished BETWEEN ? AND ?
              AND t.assignee<>''
        GROUP BY t.assignee,a.label,a.agent,a.model
        ORDER BY count(*) DESC,t.assignee LIMIT 25
    """, (now - 30*86400, now))
    out = []
    for label,agent,model,completed,first,elapsed in rows:
        name = " / ".join(x for x in (label,agent,model) if x) or "Unlisted worker"
        out.append(dict(label=name,completed=completed,first_pass=first,
                        mean_minutes=round(max(0,elapsed)/60,1)))
    return out
