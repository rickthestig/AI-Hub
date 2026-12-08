---
name: push-to-ai-hub-after-major-changes
description: "After any major change to a project in the AI Hub, update AI_CONTEXT.md and push a checkpoint without asking"
metadata:
  type: feedback
---

After a major change (feature, significant fix, behavior change) to a hub project: update `AI_CONTEXT.md`, run `aihub.py push --summary/--prompt/--next-steps`, then `status`, and report the revision. Don't ask first. See [[ai-hub-means-ai-workspace]].

**Why:** work kept lagging behind the hub after the agent asked "want me to push?".

**How to apply:** minor tweaks batch into the next push; never include secrets (KEY.txt, config.json).
