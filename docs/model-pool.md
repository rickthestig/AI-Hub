# Model pool: shared local inference (hub 1.191.0)

Board, Work Log, Model pool lets computers with a GPU share the models their own Ollama already has, so local work goes where it runs best.

## Hosts

The pool is off until you turn it on. A computer takes part only after you press Share for it (on a hub for more than one person, an owner
shares only their own computers); Stop sharing takes it out, and its placed work goes back to waiting. The pool uses what local discovery
already reports (docs/setup-discovery.md): a host is online while its report is fresh (45 minutes), its models are those its Ollama lists,
and its room is its GPU memory (three quarters of the memory on Apple silicon, half the memory without a GPU). A host paused in its local AI
limits takes nothing. The pool never downloads a model.

## Placement

- A request goes to a host where the same model is already loaded, so two compatible requests reuse one loaded model.
- Otherwise, to a host that lists the model and has room for it beside the models the pool knows are loaded there. A model's need comes from
  its size when the hub downloaded it or read its details; with no size known it goes only to a host with nothing else loaded.
- A model counts as loaded until it has been idle for the host's idle-unload time (keep_alive_minutes in the local AI limits, else 5
  minutes, as Ollama does).
- The project's routing rules (Settings, General, Setup and routing) decide which computers may run it. Every pool host is a computer of
  yours, so work kept off cloud services can run here.
- Interactive requests (a person waiting) go to the least busy host. Maintenance requests do not take a host that is running interactive
  work (a pool request or board work handed to that computer); they wait until it is free.

## When a host goes away

Each maintenance pass moves the work of a host that went offline, was paused or stopped sharing to another allowed host. If none fits, the
work waits, with the reason, until one does. Nothing is ever sent to a cloud service instead.

## The board

Among routes of the same preference, the board now prefers a local route on a computer where the pool knows the task's model is loaded.

## Operations

`model_pool_settings()`, `model_pool_settings_set(on)`, `model_pool_host_set(computer, consent)`, `model_pool_request(project_id, model,
interactive)`, `model_pool_done(id, ok)`, `model_pool_cancel(id)`, `model_pool_tick()`, `model_pool_view()`. Admin operations.
