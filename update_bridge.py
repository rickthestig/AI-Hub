"""The updater's way into the hub (hub 1.48.0; hubstore/updates.py, UPDATING.md).

update.py runs on the computer that runs the hub and calls `docker compose exec -T hub python update_bridge.py state|report` with one JSON
object on stdin. It prints one JSON line: {"ok": true, ...} with what the hub's owner chose (state), or {"ok": false, "error": ...}.
Only these two verbs exist, and they change nothing but the update records: the bridge never installs, never changes where updates come
from, and takes no other command. Alerts a report raises are sent before it exits."""
import json, sys

VERBS = ('state', 'report')
LIMIT = 1_000_000


def main(argv=None, stdin=None, stdout=None):
    argv = sys.argv[1:] if argv is None else argv
    stdin, stdout = stdin or sys.stdin, stdout or sys.stdout
    verb = argv[0] if len(argv) == 1 else ''
    if verb not in VERBS:
        print(json.dumps(dict(ok=False, error='Use: python update_bridge.py state|report (JSON on stdin)')), file=stdout)
        return 2
    try:
        raw = stdin.read(LIMIT + 1)
        if len(raw) > LIMIT:
            raise ValueError('The report is too long')
        payload = json.loads(raw) if raw.strip() else {}
        if not isinstance(payload, dict):
            raise ValueError('Send one JSON object')
        import store  # the same store the server uses, with every area loaded
        answer = store.bridge_state() if verb == 'state' else store.bridge_report(payload)
    except (ValueError, TypeError) as error:
        print(json.dumps(dict(ok=False, error=str(error)[:300])), file=stdout)
        return 1
    finally:
        try:
            from hubstore.notify_send import notify_flush
            notify_flush(10)
        except Exception:
            pass
    print(json.dumps(dict(answer, ok=True), default=str), file=stdout)
    return 0


if __name__ == '__main__':
    sys.exit(main())
