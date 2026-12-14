# Opt-in OpenCode project workers - 2026-12-13 (Codex)

The local GitHub workflow files matched the three repository workflow blobs. No new actions. Revision 505 corrected the receiver test race and reused the Git sync filename filter. Added an optional Docker Compose stack per task, an internal OpenCode endpoint, single-provider gateway and external Claude and OpenAI controller presets. See deploy/opencode/README.md. Existing worker and model settings are preserved.

Tested 75 targeted cases in a separate source copy. The live engine test was skipped. Docker Compose configuration and JavaScript syntax passed. The full local run did not finish. No production credentials or worker settings changed.

Next verify a disposable low and medium task on a provisioned receiver. Review cleanup, gateway access and saved output before enabling automatic retries. Controller access is limited to exported board data.
