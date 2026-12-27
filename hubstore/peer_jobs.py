"""Delegation between independent hubs (hub 1.192.0; PEER-JOBS of the roadmap's longer-term features, docs/orchestration-roadmap.md;
docs/peer-jobs.md). It builds on sharing a project with another hub (hubstore/peer_hubs.py) without sharing the project.

The hub that owns the work (the source) offers one time-limited job to a partner hub:

- peer_job_create (the owner, with a fresh sign-in) names the approved input subset: the files of the project's current revision that may
  leave, and nothing else; instructions; an output contract (the result fields it expects and a size limit); and how long the job may run
  (1 to 72 hours). It makes a key of its own for the job: restricted, granted no project, unable to publish. With it the partner can call two
  things only: peer_job_fetch (the instructions, the contract and the approved files, as they were when the job was made) and
  peer_job_result (one result). It cannot list projects, read any other file, save or deploy. The job code that carries the key is shown once.
- Every fetch is recorded: which files, which hashes, when. Revoking a job (peer_job_revoke) ends the key at once and says what had already
  been sent and when; a revoke cannot pull back what the partner already has.
- A result is checked against the contract and taken once. A late result (after the job ended), one after a revoke, a second result or one
  with fields the contract does not name is refused with the reason, and the refusal is recorded.
- The source hub stays responsible for review and publication: a result waits until the owner accepts or rejects it (peer_job_review);
  accepting can publish it into the project as one file, saved as a new revision of the source hub, never by the partner.

The partner hub (peer_job_accept) pastes the code, fetches the job once and keeps the approved files in a project of its own made for the
job, so its agents work only on those; peer_job_submit sends its result back. New tables only; plain SQL."""
import base64, hashlib, json, re, secrets, time
from hubstore.db import connect
from hubstore.formats import _cut, clean_path
from hubstore.lookups import _manifest, project

PJ_CODE = 'aihub-job-1.'
PJ_HOURS = (1, 72)
PJ_FILES_MAX = 200
PJ_BYTES_MAX = 5 * 1024 * 1024
PJ_FIELDS_MAX = 20
PJ_RESULT_MAX = (256, 65536)
NAME_RE = re.compile(r'^[A-Za-z_][A-Za-z0-9_]{0,39}$')

with connect() as c:
    c.executescript('''
 CREATE TABLE IF NOT EXISTS pj_jobs(id TEXT PRIMARY KEY,project TEXT NOT NULL,revision INTEGER NOT NULL,name TEXT NOT NULL,partner TEXT NOT NULL,files TEXT NOT NULL,
  instructions TEXT NOT NULL,contract TEXT NOT NULL,key TEXT NOT NULL,expires REAL NOT NULL,state TEXT NOT NULL,created REAL NOT NULL,by TEXT NOT NULL DEFAULT '',
  result TEXT NOT NULL DEFAULT '',result_at REAL,review TEXT NOT NULL DEFAULT '',reviewed REAL,reviewed_by TEXT NOT NULL DEFAULT '',published INTEGER,revoked REAL);
 CREATE TABLE IF NOT EXISTS pj_events(id INTEGER PRIMARY KEY AUTOINCREMENT,job TEXT NOT NULL,at REAL NOT NULL,kind TEXT NOT NULL,detail TEXT NOT NULL DEFAULT '');
 CREATE TABLE IF NOT EXISTS pj_inbound(id TEXT PRIMARY KEY,url TEXT NOT NULL,remote TEXT NOT NULL,token TEXT NOT NULL,fingerprint TEXT NOT NULL,name TEXT NOT NULL,
  from_hub TEXT NOT NULL DEFAULT '',instructions TEXT NOT NULL,contract TEXT NOT NULL,expires REAL NOT NULL,project TEXT NOT NULL,state TEXT NOT NULL,
  created REAL NOT NULL,sent REAL,answer TEXT NOT NULL DEFAULT '',allow_local INTEGER NOT NULL DEFAULT 0);
 ''')


def _by(_actor):
    from hubstore.admins import admin_name
    return admin_name(_actor) if _actor else 'you'


def _event(c, job, kind, detail=''):
    c.execute('INSERT INTO pj_events(job,at,kind,detail) VALUES(?,?,?,?)', (job, time.time(), kind, _cut(json.dumps(detail) if not isinstance(detail, str) else detail, 4000)))


def _contract(contract):
    if not isinstance(contract, dict): raise ValueError('contract is {fields: [names], max_bytes}')
    fields = contract.get('fields')
    if not isinstance(fields, list) or not 1 <= len(fields) <= PJ_FIELDS_MAX or any(not isinstance(f, str) or not NAME_RE.fullmatch(f) for f in fields):
        raise ValueError(f'contract.fields: 1 to {PJ_FIELDS_MAX} names such as passed, failures, summary')
    mb = contract.get('max_bytes', 16384)
    if type(mb) is not int or not PJ_RESULT_MAX[0] <= mb <= PJ_RESULT_MAX[1]: raise ValueError(f'contract.max_bytes is {PJ_RESULT_MAX[0]} to {PJ_RESULT_MAX[1]}')
    return dict(fields=list(dict.fromkeys(fields)), max_bytes=mb)


# ---- the source hub ------------------------------------------------------------------------------------------------------------------------
def peer_job_create(project_id: str, partner: str, files: list, instructions: str, contract: dict, hours: int = 24, url: str = '', _actor=None):
    """Admin (owner, fresh sign-in): offer a partner hub one job on the approved files of the project's current revision. Answers the job code,
    shown once: it holds a key that can only fetch this job and send its one result."""
    from hubstore.access import device_restrict
    from hubstore.identity import hub_name
    from hubstore.lookups import _multi_user
    from hubstore.peer_hubs import _hub_address, _line, _peer_url
    from hubstore.tokens import key_policy, tokens_create, tokens_revoke
    partner = _line(partner, 'partner', 80)
    if not isinstance(instructions, str) or not instructions.strip() or len(instructions) > 8000: raise ValueError('instructions: 1 to 8000 characters')
    con = _contract(contract)
    if type(hours) is not int or not PJ_HOURS[0] <= hours <= PJ_HOURS[1]: raise ValueError(f'hours is {PJ_HOURS[0]} to {PJ_HOURS[1]}')
    if not isinstance(files, list) or not 1 <= len(files) <= PJ_FILES_MAX: raise ValueError(f'files: the approved paths, 1 to {PJ_FILES_MAX}')
    address = _peer_url(url, True) if url else _hub_address()
    with connect() as c:
        if _multi_user(c) and _actor and (_actor.get('role') or '') != 'owner': raise PermissionError('Only an owner offers a job to another hub')
        p = project(c, project_id); man = _manifest(c, project_id, p['revision'])
        picked = {}
        for f in files:
            path = clean_path(f) if isinstance(f, str) else ''
            if not path or path not in man: raise ValueError(f'{f!r} is not a file of revision {p["revision"]}')
            picked[path] = man[path]
        from hubstore.blobs import _sizes
        size = sum((_sizes(c, list(picked.values())) or {}).values()) if picked else 0
        if size > PJ_BYTES_MAX: raise ValueError(f'The approved files come to {size} bytes; a job carries at most {PJ_BYTES_MAX}')
    key = tokens_create(_cut(f'Job for other hub: {partner}', 100))
    try:
        device_restrict(key['id'], True); key_policy(key['id'], read_only=False, can_publish=False)
    except Exception:
        tokens_revoke(key['id']); raise
    jid = 'pj_' + secrets.token_hex(6); now = time.time()
    with connect() as c:
        c.execute("INSERT INTO pj_jobs(id,project,revision,name,partner,files,instructions,contract,key,expires,state,created,by) VALUES(?,?,?,?,?,?,?,?,?,?,'offered',?,?)",
                  (jid, project_id, p['revision'], _cut(p['name'], 100), partner, json.dumps(picked), instructions.strip(), json.dumps(con), key['id'], now + hours * 3600, now, _by(_actor)))
        _event(c, jid, 'offered', dict(files=sorted(picked), revision=p['revision'], hours=hours))
    payload = json.dumps(dict(u=address, j=jid, k=key['token'], n=_cut(hub_name(), 60)), separators=(',', ':')).encode()
    return dict(id=jid, files=sorted(picked), expires=now + hours * 3600, code=PJ_CODE + base64.urlsafe_b64encode(payload).decode().rstrip('='),
                note='Copy the code now: it holds a key and is not shown again. The partner pastes it on their hub (Work Log, Jobs from other hubs).')


def _job_for(c, device_id, job_id):
    r = c.execute('SELECT * FROM pj_jobs WHERE id=?', (job_id,)).fetchone()
    if not r or r['key'] != device_id:
        from hubstore.policy import Forbidden
        raise Forbidden('This key belongs to no such job')
    return r


def _ended(r, now):
    if r['state'] == 'revoked': return 'the job was revoked'
    if now > r['expires']: return 'the job has ended'
    return ''


def peer_job_fetch(device_id, job_id: str):
    """Device (the job's own key only): the job: instructions, output contract, and the approved files as they were when it was offered."""
    from hubstore.blobs import iter_blob
    now = time.time()
    with connect() as c:
        r = _job_for(c, device_id, job_id)
        why = _ended(r, now)
    if why:
        _refused(job_id, 'fetch: ' + why)
    with connect() as c:
        files = json.loads(r['files'])
        out = {p: base64.b64encode(b''.join(iter_blob(h))).decode() for p, h in files.items()}
        _event(c, job_id, 'fetched', dict(files={p: h for p, h in files.items()}, bytes=sum(len(base64.b64decode(v)) for v in out.values())))
        if r['state'] == 'offered': c.execute("UPDATE pj_jobs SET state='fetched' WHERE id=?", (job_id,))
    return dict(job=job_id, name=r['name'], instructions=r['instructions'], contract=json.loads(r['contract']), expires=r['expires'],
                files=out, hashes=files)


def _refused(job_id, why):
    with connect() as c: _event(c, job_id, 'refused', why)
    raise ValueError('Refused: ' + why.split(': ', 1)[1])


def _check_result(con, result):
    if not isinstance(result, dict): return 'the result is an object of the contract\'s fields'
    extra = sorted(set(result) - set(con['fields']))
    if extra: return 'fields the contract does not name: ' + ', '.join(extra[:5])
    missing = [f for f in con['fields'] if f not in result]
    if missing: return 'missing fields: ' + ', '.join(missing[:5])
    if any(not isinstance(v, (str, int, float, bool)) and v is not None for v in result.values()): return 'each field is text, a number, true or false'
    if len(json.dumps(result)) > con['max_bytes']: return f"larger than the contract's {con['max_bytes']} bytes"
    return ''


def peer_job_result(device_id, job_id: str, result: dict, nonce: str = ''):
    """Device (the job's own key only): send the job's one result. Refused when late, after a revoke, a second time, or outside the contract."""
    now = time.time()
    with connect() as c:
        c.execute('BEGIN IMMEDIATE')
        r = _job_for(c, device_id, job_id)
        why = _ended(r, now)
        if not why and r['result']: why = 'a result was already received' + (' (the same one again)' if json.loads(r['result']).get('nonce') == nonce and nonce else '')
        if not why: why = _check_result(json.loads(r['contract']), result)
        if not why:
            c.execute("UPDATE pj_jobs SET state='received',result=?,result_at=? WHERE id=?", (json.dumps(dict(fields=result, nonce=_cut(str(nonce), 80))), now, job_id))
            _event(c, job_id, 'result', 'received for review')
    if why: _refused(job_id, 'result: ' + why)
    return dict(job=job_id, state='received', note='The source hub reviews it before anything is published.')


def _end_key(key):
    """The job's key ends, with any key its holder made to replace it (1.329.0)."""
    from hubstore.peer_hubs import peer_keys
    from hubstore.tokens import tokens_revoke
    with connect() as c: keys = peer_keys(c, key)
    for k in keys:
        try: tokens_revoke(k)
        except Exception: pass


def _transferred(c, jid):
    out = []
    for e in c.execute("SELECT at,detail FROM pj_events WHERE job=? AND kind='fetched' ORDER BY at", (jid,)):
        d = json.loads(e['detail']); out.append(dict(at=e['at'], files=sorted(d['files']), bytes=d['bytes']))
    return out


def peer_job_revoke(id: str, _actor=None):
    """Admin (owner): end a job now. Its key stops working; the answer says which files the partner had already fetched, and when."""
    now = time.time()
    with connect() as c:
        r = c.execute('SELECT * FROM pj_jobs WHERE id=?', (id,)).fetchone()
        if not r: raise ValueError('No such job')
        if r['state'] in ('revoked', 'accepted', 'rejected'): raise ValueError(f"The job is already {r['state']}")
        c.execute("UPDATE pj_jobs SET state='revoked',revoked=? WHERE id=?", (now, id))
        _event(c, id, 'revoked', 'by ' + _by(_actor))
        sent = _transferred(c, id)
    _end_key(r['key'])
    files = sorted({f for s in sent for f in s['files']})
    return dict(id=id, state='revoked', transferred=sent,
                explain=(f"Already with the partner hub: {len(files)} file(s) of revision {r['revision']} ({', '.join(files[:10])}), fetched "
                         f"{len(sent)} time(s); a revoke cannot take those back. Nothing else of the project was ever sent.") if sent else
                        'Nothing had been fetched: no file of the project left this hub.')


def peer_job_review(id: str, accept: bool, note: str = '', publish_path: str = '', _actor=None):
    """Admin (owner): accept or reject a received result. Accepting with publish_path saves the result as that file (JSON) in the project,
    as a new revision of this hub."""
    if type(accept) is not bool: raise ValueError('accept is true or false')
    with connect() as c:
        r = c.execute('SELECT * FROM pj_jobs WHERE id=?', (id,)).fetchone()
        if not r: raise ValueError('No such job')
        if r['state'] != 'received': raise ValueError('There is no result waiting for review')
    published = None
    if accept and publish_path:
        path = clean_path(publish_path)
        if not path: raise ValueError('publish_path is a path in the project')
        from hubstore.revisions import checkpoint
        with connect() as c: rev = project(c, r['project'])['revision']
        body = json.dumps(dict(job=id, partner=r['partner'], revision=r['revision'], result=json.loads(r['result'])['fields']), indent=1, sort_keys=True) + '\n'
        got = checkpoint(r['project'], rev, f"Result of job {id} from {r['partner']}, reviewed", device='Peer job review',
                         files={path: base64.b64encode(body.encode()).decode()})
        published = got.get('revision')
    with connect() as c:
        c.execute('UPDATE pj_jobs SET state=?,review=?,reviewed=?,reviewed_by=?,published=? WHERE id=?',
                  ('accepted' if accept else 'rejected', _cut(str(note), 1000), time.time(), _by(_actor), published, id))
        _event(c, id, 'accepted' if accept else 'rejected', f'published as revision {published}' if published else '')
    _end_key(r['key'])   # reviewed: the job's key has done its work
    return dict(id=id, state='accepted' if accept else 'rejected', published_revision=published)


def peer_jobs_list(project_id: str = ''):
    """Admin: the jobs this hub offered (all, or one project's), with what was sent, the result and the decisions."""
    now = time.time()
    with connect() as c:
        rows = c.execute('SELECT * FROM pj_jobs WHERE (?=\'\' OR project=?) ORDER BY created DESC LIMIT 100', (project_id, project_id)).fetchall()
        out = []
        for r in rows:
            state = 'ended' if r['state'] in ('offered', 'fetched') and now > r['expires'] else r['state']
            out.append(dict(id=r['id'], project=r['project'], name=r['name'], partner=r['partner'], revision=r['revision'], files=sorted(json.loads(r['files'])),
                            contract=json.loads(r['contract']), expires=r['expires'], state=state, created=r['created'],
                            result=json.loads(r['result'])['fields'] if r['result'] else None, review=r['review'], published=r['published'],
                            transferred=_transferred(c, r['id']),
                            events=[dict(at=e['at'], kind=e['kind'], detail=e['detail']) for e in c.execute('SELECT * FROM pj_events WHERE job=? ORDER BY id', (r['id'],))]))
    return out


# ---- the partner hub -----------------------------------------------------------------------------------------------------------------------
def _parse(code):
    if not isinstance(code, str) or not code.strip().startswith(PJ_CODE) or len(code) > 2000: raise ValueError('That is not a job code: it starts with ' + PJ_CODE)
    raw = code.strip()[len(PJ_CODE):]
    try: d = json.loads(base64.urlsafe_b64decode(raw + '=' * (-len(raw) % 4)))
    except (ValueError, TypeError): raise ValueError('That job code is damaged: copy it again') from None
    if not isinstance(d, dict) or not re.fullmatch(r'pj_[0-9a-f]{12}', str(d.get('j'))) or not re.fullmatch(r'aih_[A-Za-z0-9_-]{20,100}', str(d.get('k'))) or not isinstance(d.get('u'), str):
        raise ValueError('That job code is damaged: copy it again')
    return d


def _peer(row):
    from hubstore.peer_hubs import Peer
    from hubstore.sealed import unseal
    return Peer(row['url'], unseal(row['token'], 'peer-job:' + row['id']), row['fingerprint'], bool(row['allow_local']))


def peer_job_accept(code: str, allow_local: bool = False):
    """Admin (owner): take a job another hub offered. Fetches it once and keeps the approved files in a new project of this hub made for the
    job, so this hub's agents work only on those. Answers the job, its instructions and the contract its result must keep."""
    from hubstore.peer_hubs import Peer, PeerError, _peer_url
    from hubstore.revisions import checkpoint
    from hubstore.sealed import seal
    if type(allow_local) is not bool: raise ValueError('allow_local is true or false')
    d = _parse(code); url = _peer_url(d['u'], allow_local)
    fp = secrets.token_hex(32)
    try: job = Peer(url, d['k'], fp, allow_local).rpc('peer_job_fetch', dict(job_id=d['j']))
    except PeerError as e: raise ValueError(f'The other hub did not hand over the job: {e}') from None
    if not isinstance(job, dict) or not isinstance(job.get('files'), dict): raise ValueError('The other hub\'s answer was not a job')
    files = {}
    for p, b64 in job['files'].items():
        path = clean_path(p)
        data = base64.b64decode(b64)
        if not path or hashlib.sha256(data).hexdigest() != (job.get('hashes') or {}).get(p): raise ValueError('A file of the job did not match its hash')
        files[path] = b64
    from hubstore.projects import create_project
    name = _cut(f"Job from {_cut(str(d.get('n') or 'another hub'), 60)}: {_cut(str(job.get('name') or ''), 60)}", 120)
    pid = create_project(name)['id']
    names = sorted(files)
    checkpoint(pid, 0, 'The approved files of the job', device='Hub job: ' + _cut(str(d.get('n') or 'other hub'), 60), files=dict(files))
    lid = 'pji_' + secrets.token_hex(6)
    with connect() as c:
        c.execute("INSERT INTO pj_inbound(id,url,remote,token,fingerprint,name,from_hub,instructions,contract,expires,project,state,created,allow_local) VALUES(?,?,?,?,?,?,?,?,?,?,?,'working',?,?)",
                  (lid, url, d['j'], '', fp, _cut(str(job.get('name') or ''), 100), _cut(str(d.get('n') or ''), 60), _cut(str(job.get('instructions') or ''), 8000),
                   json.dumps(job.get('contract') or {}), float(job.get('expires') or 0), pid, time.time(), int(allow_local)))
        c.execute('UPDATE pj_inbound SET token=? WHERE id=?', (seal(d['k'], 'peer-job:' + lid), lid))
    return dict(id=lid, project=pid, instructions=job.get('instructions'), contract=job.get('contract'), expires=job.get('expires'), files=names)


def peer_job_submit(id: str, result: dict):
    """Admin (owner): send the job's one result to the hub that offered it. Its contract is checked here first, and again there."""
    from hubstore.peer_hubs import PeerError
    with connect() as c:
        r = c.execute('SELECT * FROM pj_inbound WHERE id=?', (id,)).fetchone()
        if not r: raise ValueError('No such job')
        if r['state'] != 'working': raise ValueError(f"The job is {r['state']}")
    why = _check_result(json.loads(r['contract']) or dict(fields=[], max_bytes=PJ_RESULT_MAX[1]), result)
    if why: raise ValueError('The result does not keep the job\'s contract: ' + why)
    nonce = hashlib.sha256((r['fingerprint'] + json.dumps(result, sort_keys=True)).encode()).hexdigest()[:16]   # 1.329.0: the same result sent again is known there
    try: got = _peer(r).rpc('peer_job_result', dict(job_id=r['remote'], result=result, nonce=nonce))
    except PeerError as e:
        if '(the same one again)' in str(e): got = dict(job=r['remote'], state='received', note='The source hub had taken this result already.')   # its answer was lost on the way
        else:
            with connect() as c: c.execute('UPDATE pj_inbound SET answer=? WHERE id=?', (_cut(str(e), 400), id))
            raise ValueError(f'The other hub did not take the result: {e}') from None
    with connect() as c: c.execute("UPDATE pj_inbound SET state='sent',sent=?,answer=? WHERE id=?", (time.time(), _cut(json.dumps(got), 400), id))
    return dict(id=id, state='sent', answer=got)


def peer_jobs_inbound():
    """Admin: the jobs this hub took from other hubs."""
    with connect() as c:
        return [dict(id=r['id'], name=r['name'], from_hub=r['from_hub'], instructions=r['instructions'], contract=json.loads(r['contract']), expires=r['expires'],
                     project=r['project'], state=r['state'], created=r['created'], sent=r['sent'], answer=r['answer'])
                for r in c.execute('SELECT * FROM pj_inbound ORDER BY created DESC LIMIT 100')]
