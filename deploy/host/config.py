"""Load host config: config.default.json merged with an optional config.json (or the path given with --config).
Input: optional path. Output: a dict with every key filled in, paths expanded and the origin resolved."""
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]  # the hub's source folder (server.py lives there)


def load(path=None):
    cfg = json.loads((HERE / 'config.default.json').read_text(encoding='utf-8'))
    extra = Path(path) if path else HERE / 'config.json'
    if extra.exists():
        cfg.update(json.loads(extra.read_text(encoding='utf-8')))
    cfg = {k: v for k, v in cfg.items() if not k.startswith('_')}
    cfg['port'] = int(cfg['port'])
    cfg['data_dir'] = Path(cfg['data_dir']).expanduser()
    cfg['secrets_dir'] = Path(cfg['secrets_dir']).expanduser()
    cfg['origin'] = (cfg['origin'] or f"http://localhost:{cfg['port']}").rstrip('/')
    return cfg
