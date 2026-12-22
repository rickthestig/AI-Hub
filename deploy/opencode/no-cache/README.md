# No download cache

A placeholder mounted read-only at /task/cache when the receiver gives the worker no cache folder of its own (client older than
aihub-1.63.0). The worker's start script then keeps uv, pip and npm downloads in /tmp instead. Keep this folder in the stack folder.
