---
name: handoff-before-token-limit
description: "Stop and back up to the AI Hub before hitting the token/context limit (about 20% left), with a HANDOFF - CONTEXT LOW state"
metadata:
  type: feedback
---

Begin the handoff at roughly 20% remaining context, on compaction warnings, in a very long session, or when the next unit won't fit: stop new work, mark partial work, set State `HANDOFF - CONTEXT LOW` in AI_CONTEXT.md, push, run `status`, confirm the revision, give the user a continuation prompt. See [[push-to-ai-hub-after-major-changes]].

**Why:** context can run out abruptly and hooks may not fire afterwards; the hub copy must already be current.

**How to apply:** you cannot measure a hidden budget, so use indicators and judgment; never invent token counts. Report unfinished work honestly.
