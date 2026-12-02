"""Every tunable and fixed limit of the hub store, read once from the environment (AI_* variables)."""
import os, re, time
from pathlib import Path

DATA = Path(os.environ.get('AI_DATA', '/data'))
DATA.mkdir(parents=True, exist_ok=True)
DB = DATA / 'hub.sqlite3'
# Limits are policy, not plumbing: the defaults match the documented 20 MiB per file / 50 MiB of new content per checkpoint.
MAX_FILE = int(os.environ.get('AI_MAX_FILE_BYTES', 20 * 1024 * 1024))
MAX_CHECKPOINT = int(os.environ.get('AI_MAX_CHECKPOINT_BYTES', 50 * 1024 * 1024))
MAX_FILES = 5000
REQUIRE_FINGERPRINT = os.environ.get('AI_REQUIRE_FINGERPRINT','') == '1'  # reject tokens that are not bound to a device fingerprint
CLAIM_TTL = 1800  # a task claimed longer ago than this (agent crashed) is handed out again
TASK_KINDS = ('sync','run')
NAME_RE = re.compile('[A-Za-z0-9._-]{1,64}')
HASH_RE = re.compile('[0-9a-f]{64}')
# Index the latest manifest per project. Historical revisions stay available through read_file.
SEARCH_FILE_BYTES = 512 * 1024
STARTED=time.time()
MAX_DIFF_FILE=512*1024; MAX_DIFF_TEXT=200000
LOW_DISK=int(os.environ.get('AI_LOW_DISK_BYTES',2*1024**3))
# AI_BACKUP_DIR (default <data>/backups; point it at another disk), AI_BACKUP_HOURS (default 24, 0 = no schedule), AI_BACKUP_KEEP (default 7).
# A backup holds every project and the hashes of the device keys: it is never served over HTTP. Only an encrypted off-disk copy is, and only to
# the one computer the owner picked for it (hubstore/offsite.py).
BACKUP_DIR=Path(os.environ.get('AI_BACKUP_DIR') or DATA/'backups'); BACKUP_HOURS=float(os.environ.get('AI_BACKUP_HOURS',24)); BACKUP_KEEP=max(1,int(os.environ.get('AI_BACKUP_KEEP',7)))
# AI_BACKUP_COPY_DIRS: folders (comma-separated) the owner may pick in the portal for off-disk copies, such as a second disk mounted into the
# container. Empty by default, so the portal cannot write copies anywhere until whoever runs the server mounts and names a folder.
COPY_DIRS=tuple(Path(p.strip()) for p in os.environ.get('AI_BACKUP_COPY_DIRS','').split(',') if p.strip())
SILENT_MINUTES=float(os.environ.get('AI_SILENT_MINUTES',15))  # a home device (it polls every few seconds) quiet for this long is reported; 0 = never
UPDATE_SEEN_DAYS=30
HANDOFF_DAYS=float(os.environ.get('AI_HANDOFF_DAYS',7))  # an unanswered handoff stops waiting after this long
MAX_SKILL_FILES=200; MAX_SKILL_FILE=512*1024; MAX_SKILL_BYTES=2*1024*1024
# For a project exempt from the file-size limits, the sync client sends a large file as numbered parts (each one request, small enough for a
# proxy that caps request bodies), asks which parts arrived (blob_parts) after an interruption, and finishes with blob_finish, which checks
# the whole file against its SHA-256. The parts are the stored form: nothing is copied, and no single database value holds the file.
PART_MAX=64*1024*1024; MAX_PARTS=20000
