# A configurable Hub for each owner

Proposed 2026-12-16 by Codex against revision 745. No new runtime behavior. [Roadmap](orchestration-roadmap.md)

## What a successful setup looks like

A user installs the Hub, chooses a local-only, hybrid, connected-provider or manual setup, and sees what each computer can do. They can accept suggestions, skip AI entirely, or change any allowed setting later. No source edits, environment files or specific vendor accounts required for ordinary setup. A template is a starting point. Existing installations retain their choices on upgrade.

Example: a desktop offers a GPU and an always-on server offers a smaller model. The owner chooses the server for summaries, the desktop for larger local work and explicit approval for cloud requests. When the desktop sleeps, the Hub uses a permitted alternate or shows why the task is waiting. A private project never leaves its approved hosts.

## Build on existing features

Reuse client/aihubclient/model_lists.py, device reports, the board controller and fallback in hubstore/board.py, OpenCode configuration tests, routines, widgets, project start pages, plugins and marketplace. Local OpenAI-compatible controllers already include Ollama, llama.cpp, LM Studio and vLLM. Extend those paths. Avoid a parallel scheduler, credentials store or separate AI chat service for each automation.

## Delivery order

### 1. Guided setup and discovery

- Add a first-run assistant and Settings > Setup with Rescan, Add manually, Test, Disable, Forget and a preview of proposed changes. Show last seen, source, machine, available models, compatibility, missing requirements and next action. Distinguish installed, reachable, authenticated, permitted and ready. Detection alone never activates a provider.
- Each opted-in client inspects supported local installations, configured provider references and known loopback services on that machine. Probe explicit remote URLs through existing address controls only. No subnet sweeps, raw credential uploads, unapproved billable probes or automatic downloads. Report capability metadata with expiry. Handle offline devices, duplicate aliases, Docker networking and host-local URLs.
- Reuse each provider's authentication flow. Let a user add a compatible endpoint or supported adapter by form. Bind credentials to the approved host, provider and scope. A failing test leaves the previous setup active. Show how to resolve missing drivers or permissions when host changes require an administrator.
- First release test: a fresh CPU-only install with no keys, a local service, a remote worker and a broken provider all produce accurate, editable recommendations. Saving twice is idempotent. Disabling discovery still permits manual setup.

### 2. Hardware-aware Hub assistant

- Inventory CPU, memory, disk and supported NVIDIA, AMD, Intel or Apple accelerators on consenting hosts. Distinguish device presence from runtime access, including container passthrough. Test actual inference with a small synthetic prompt after consent. Keep a CPU or no-AI path.
- Prefer an existing healthy runtime. Optionally provision a managed model service on a selected always-on host after showing the model license, download size, estimated memory and storage. Require confirmation for installation, GPU access or model changes. Never replace existing drivers. Reuse managed image verification and rollback.
- Offer model size, context, concurrency, reserved VRAM and RAM, idle unload, quiet hours, power limits where supported and a pause control. Use live headroom and observed throughput. Queue or downshift within policy when resources are busy. Pause background summaries before interactive work. No implicit paid fallback.
- Test low memory, simultaneous worker and summary, unavailable GPU, unplugged host, interrupted download and model rollback. Surface queue delay, peak memory, errors and actual usage without storing prompts by default.

### 3. Roles and routing without code

- Map delegation, simple work, complex work, independent review, summaries and documentation to separate routes. Allow a small local model to classify a request and draft subtasks. The existing board validates permissions, budget, dependencies and ownership before dispatch. Keep approval and deployment authority separate. Prevent recursive delegation and duplicate board tasks.
- Resolve eligibility from organization and host restrictions first, then project privacy, capabilities, budget and current readiness. Apply preferences only within that set. Show why a route won or was skipped, where data goes, and the allowed fallback order. Reuse PICKUP for last successful eligible models. Provide a dry run with no external call.
- Let owners cap requests, tokens, time and spend by role or project. Unknown pricing is not zero cost. Local-only work waits if no eligible route exists. Test conflicting overrides and recovery without crossing privacy boundaries.

### 4. Automation recipes

- Extend routines with a trigger, conditions, allowed inputs, role, destination, schedule, maximum frequency and approval mode. Start with project summaries, README update proposals, release notes, issue triage, duplicate detection and failed-check summaries. Support preview, run now, pause and undo where reversible.
- Reuse the existing quiet-period start page. Keep deterministic status updates available without AI. Summarize only changed, authorized content. Cite source revisions, preserve hand-written sections and propose README edits as diffs by default. Reject stale proposals. Exclude secrets and honor project file exclusions. Repository text cannot grant tools or change policy.
- Coalesce bursts, identify runs by recipe and source revision, ignore self-generated updates and bound retries. Test replay, simultaneous edits, deleted projects, failed models and an offline controller. One save must never start an endless documentation loop.

### 5. Personalization and portability

- Expose Home widgets, navigation, visible modules, task templates, review rules, development profiles, notifications, locale, accessibility and schedules through forms. Use simple defaults with advanced settings on demand. Provide starter profiles for personal use, development teams, research and offline setups.
- Show inherited defaults, local overrides and effective values. Owners define safety limits, projects can tighten them and personal appearance choices remain private. Hiding a control never grants or revokes authorization. Allow reset at each scope.
- Version settings and recipes. Preview differences, validate, save atomically, audit changes and roll back. Export a portable profile without secrets, device IDs or private paths. Remap credentials and hosts on import. Extend declarative plugins with validated settings forms and recipes. New executable integrations still need a reviewed adapter.
- Acceptance: import a profile on a different operating system, remap unavailable providers, reject unsupported permissions and restore the previous configuration from the portal.

## First implementation milestone

Ship a read-only discovery screen, effective routing preview and synthetic fixtures for no AI, local CPU, GPU host, cloud-only and mixed environments. Measure setup completion without code edits, mistaken readiness, discovery time and unwanted outbound requests. Require zero unauthorized provider requests. Validate this before adding managed downloads or unattended writes.
