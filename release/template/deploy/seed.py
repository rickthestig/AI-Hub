"""Seed portable built-in projects atomically, once per database."""
import hashlib
import json
from pathlib import Path
import sys
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

def seed(root=ROOT):
    import store
    specs=json.loads((root/'builtin/projects.json').read_text())
    # Validate/read every file before opening the transaction; failed seeds leave no projects.
    snapshots=[]
    for spec in specs:
        files={store.clean_path(name):(root/source).read_bytes() for name,source in spec['files'].items()}
        snapshots.append((spec,files))
    with store.connect() as c:
        c.execute('BEGIN IMMEDIATE')
        c.execute('CREATE TABLE IF NOT EXISTS builtin_seeds(key TEXT PRIMARY KEY,project TEXT NOT NULL)')
        for spec,files in snapshots:
            if c.execute('SELECT 1 FROM builtin_seeds WHERE key=?',(spec['key'],)).fetchone(): continue
            # A reserved ID already present belongs to this instance; never overwrite it.
            if not c.execute('SELECT 1 FROM projects WHERE id=?',(spec['id'],)).fetchone():
                c.execute('INSERT INTO projects VALUES(?,?,?,0,?)',(spec['id'],spec['name'],spec['description'],time.time()))
                manifest={}
                for name,data in files.items():
                    digest=hashlib.sha256(data).hexdigest()
                    c.execute('INSERT OR IGNORE INTO blobs(hash,data,created) VALUES(?,?,?)',(digest,data,time.time()))
                    manifest[name]=digest
                store._commit(c,spec['id'],1,dict(summary='Bundled initial source snapshot',prompt='',next_steps='Read README.md and AI_CONTEXT.md before making changes.',model='',device='',event_id='builtin-initial'),manifest,'local initialization')
            c.execute('INSERT INTO builtin_seeds VALUES(?,?)',(spec['key'],spec['id']))
    print('Built-in projects initialized; existing revisions preserved.')

if __name__=='__main__': seed()
