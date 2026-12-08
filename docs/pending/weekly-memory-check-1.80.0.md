# Weekly memory check - 2026-12-07 (Claude Duet)

Hub 1.80.0 (client unchanged, aihub-1.33.0), the first of the round-two items after the small ones: once a week the hub runs the memory
tidy-up queue and sends the owner a short summary. It only proposes: memories are kept, edited or deleted by people, never by the check.

- What it finds (hubstore/memory_check.py on hubstore/memory_tidy.py): the same name with other text, text that looks like another memory,
  not touched lately (the stale setting) and never found by a search. memory_tidy now exposes tidy_queue(rows, days, limit), so the queue
  can be built over one person's memories only; memory_tidy itself is unchanged.
- Settings (meta memory_check; Settings, Skills and memories, beside the stale setting): on (off by default), day, time and time zone (an
  IANA name; the browser's offset where the hub has no zone data), send it even when nothing is found, and on a multi-user hub people's own
  checks (off or on). Turning it on or changing the day or time starts from the next time, never a past one; a week missed while the hub was
  down is sent once when it is back. Run now sends the owner's summary at once (even an empty one) and shows it.
- Where it goes: the owner's alert destinations that tick the new `memories` event (Weekly memory check), the new `memories` webhook
  category (`memory.check`: counts, stale and never-found days, the title and when; never a memory's name or text, and no project), and the
  check's own log (180 days, at most 2000): Past checks (a pop-up from the Settings panel) and a line on Memories, Memories to check. The
  summary names the counts and the first three memories, within an alert's length. Once, existing alert destinations (the owner's and
  people's own) get `memories` added (meta notify_memories); nothing is sent until the owner turns the check on.
- One person or several, kept apart: a one-person hub has one check of every memory and no people setting. A multi-user hub with people on
  also gives each enabled person their own check of the memories they may change and no others: their projects where they are a member or
  maintainer, and the hub-wide memories only for a hub-wide maintainer. A pair is only made of memories that person may see, so a check never
  names someone else's project's memory. It goes to their own alert destinations (the person event `memories`) only when it finds
  something, and their page lists it (Memories to check: the queue, when it runs, their latest summaries, Keep, and their own off switch).
  Keep (me_memory_keep) needs member or maintainer in the project, or hub-wide maintainer for a hub-wide memory; edits and deletes stay with
  their agents or the owner.
- Runs from the integrations loop (hubweb/maintenance.py, beside the daily digest, every 30 seconds it looks whether the time has come).
- Ops: memory_check_settings and memory_check_log (admin reads, unaudited), memory_check_settings_set and memory_check_now (owners);
  me_memory_check (a read), me_memory_check_set and me_memory_keep (a person's own page). Owners only: not in any narrower admin role.
- Person data: person_export includes their checks (memory_checks); person_data_delete removes their checks and their off switch.
- New tables only: memory_check_log, memory_check_people.
- Portal: static/js/memory-tidy.js (the Settings panel, Past checks pop-up, the line on Memories to check), a one-line hook in
  static/js/memories.js staleSetting, static/me.html and static/js/me-memories.js (person's page), server.py hash list, the layout check
  opens Past checks.
- Tests: hub_tests/memory_check_cases.py (14: schedule and zones, never a past week, once a week, empty summaries, run now, webhook counts
  only, old checks dropped, a person's scope and pairs, kept apart from one-person hubs, people's own summaries and off switch, Keep by role,
  export, wiring and panels).
- Not tried: a real alert reaching a phone, Slack, Teams or Discord from eg-server; the weekly time passing on eg-server; a real second
  person getting their own check; PostgreSQL.
