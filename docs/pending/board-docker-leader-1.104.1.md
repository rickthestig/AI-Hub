# Board breakdown in Docker projects (hub 1.104.1), 2026-12-14

Claude Duet, session_01QAzhiy9tomaodVW5E3TXGg, base revision 530.

## Problem

Erek's Jobsite item bt_90b20c3a548f (project jobsite-3c2b21, Docker profile base) sat in To do with "Waits: The leader: no computer with claude is listening now; The fallback leader: no computer with codex is listening now" while eg-server and funnypc were online.

## Cause

`_leader_pick` runs the receivers through `_for_project`, which keeps only Docker-ready receivers and turns an OpenCode-stack receiver's agents into opencode only. eg-server's Codex client was the only ready one (stack on); funnypc sends no Docker report. A claude or codex computer leader therefore matched nothing, and `_leader_where` reported it as "not listening". Sending the leader to a computer outside Docker would not help: `_claim_environment` refuses a Docker project's board work from a receiver without a Docker claim, and refuses any agent but OpenCode on a stack receiver.

## Change

- `_stack_leader`: for a Docker project whose computer leader finds no place, a listening ready stack receiver (its own key, at least usually_on uptime once known) breaks the item down with agent opencode and no model; the client picks the medium model from worker_tier.
- The wait note adds "among the computers ready for Docker (this project runs in Docker)".
- `_answer_json` tries every code fence, then the whole text, then the longest JSON value anywhere, since an OpenCode reply starts with its worker report.
- Test: BoardAgentCatalogTests.test_a_docker_projects_leader_breaks_it_down_on_the_opencode_stack.

## Checks

- Suite on eg-server's deploy check (tests not run in the cloud copy).
- Live: bt_90b20c3a548f goes to the Codex client on eg-server as an OpenCode breakdown.

## Risks

- The breakdown now spends Vibe Bridge (medium model) requests on eg-server, like the project's other Docker work.
- Non-Docker projects and API leaders are unchanged. A Docker project with an API leader still uses it.
- The longest-JSON fallback could pick a stray JSON value from a report when the real answer is missing; the task list checks still apply.
