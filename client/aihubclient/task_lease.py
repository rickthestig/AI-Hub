"""Prompt handoffs: a task runs only while this computer holds its lease on the hub. The heartbeat renews the lease while the agent works and
stops the run when the lease is lost. Part of tasks.py until client aihub-1.57.0; tasks.py still offers every name below."""
import contextlib
import threading
import time


class _LeaseLost(RuntimeError):
    pass

def _check_lease(t):
    valid = t.get('_lease_valid')
    if valid is not None and not valid():
        raise _LeaseLost('lease expired or revoked')

@contextlib.contextmanager
def _heartbeat(hub, t):
    """Renew an opted-in claim throughout setup, execution and cleanup. Legacy claims have no TTL."""
    ttl = t.get('lease_seconds')
    if type(ttl) is not int or ttl <= 0:
        yield t
        return
    stop = threading.Event()
    interval = ttl / 3
    deadline = time.monotonic() + ttl

    def renew():
        nonlocal deadline
        due = time.monotonic() + interval
        while not stop.wait(max(0, due - time.monotonic())):
            started = time.monotonic()
            if started >= deadline:
                return
            due = started + interval
            try:
                hub.api('prompt_handoff_report', handoff_id=t['id'], state='heartbeat',
                        _retries=False, _timeout=min(10, interval))
            except Exception as e:
                # api(..., _retries=False) wraps transient network failures in RuntimeError.
                if isinstance(e.__cause__, hub.TransientError):
                    continue
                deadline = 0
                hub.log(f"Prompt handoff {t['id']} heartbeat rejected: {e}")
                return
            deadline = started + ttl

    worker = threading.Thread(target=renew, name='task-heartbeat', daemon=True)
    worker.start()
    leased = dict(t, _lease_valid=lambda: time.monotonic() < deadline)
    try:
        yield leased
    finally:
        stop.set()
        # aihub-1.53.1: wait out a renewal that is still in flight (each request ends within its own timeout) instead of 2 seconds. A task that
        # finished while a renewal was on the wire used to be thrown away here although the claim was still good.
        worker.join(timeout=min(10, interval) + 5)
        # Keep the result here only when the hub already rejected a renewal or the claim's time ran out on this computer. Otherwise the reply
        # goes back: the hub refuses it if the lease was lost meanwhile, so a stale answer still never counts.
        if time.monotonic() >= deadline:
            raise _LeaseLost('lease time ran out' if deadline else 'lease expired or revoked')
        _check_lease(leased)
