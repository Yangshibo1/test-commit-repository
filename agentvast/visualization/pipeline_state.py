"""Durable SDK sessions, jobs and UI events; design files remain versioned artifacts."""
import json
import sqlite3
import uuid
from contextlib import contextmanager
from .conversation import now
from .workflow import require


class PipelineState:
    def __init__(self, root):
        root.mkdir(parents=True, exist_ok=True)
        self.path = root / 'pipeline.sqlite3'
        with self.connect() as db:
            db.executescript('''
                PRAGMA journal_mode=WAL;
                CREATE TABLE IF NOT EXISTS sessions (
                    run TEXT PRIMARY KEY, session_id TEXT, phase TEXT, updated_at TEXT, error TEXT);
                CREATE TABLE IF NOT EXISTS jobs (
                    id TEXT PRIMARY KEY, run TEXT NOT NULL, kind TEXT NOT NULL,
                    feedback_id TEXT UNIQUE, status TEXT NOT NULL, attempt INTEGER NOT NULL DEFAULT 1,
                    activity TEXT, reason TEXT, session_id TEXT, receipt TEXT,
                    created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
                CREATE INDEX IF NOT EXISTS jobs_run ON jobs(run,created_at);
                CREATE TABLE IF NOT EXISTS launches (id TEXT PRIMARY KEY, run TEXT NOT NULL, request_hash TEXT);
                CREATE TABLE IF NOT EXISTS events (
                    seq INTEGER PRIMARY KEY AUTOINCREMENT, run TEXT NOT NULL,
                    kind TEXT NOT NULL, data TEXT NOT NULL, created_at TEXT NOT NULL);
            ''')
            if 'request_hash' not in {r['name'] for r in db.execute('PRAGMA table_info(launches)')}:
                db.execute('ALTER TABLE launches ADD COLUMN request_hash TEXT')

    @contextmanager
    def connect(self):
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        try:
            with db:
                yield db
        finally:
            db.close()

    def launch(self, identifier, run=None, signature=None):
        with self.connect() as db:
            if run: db.execute('INSERT INTO launches VALUES (?,?,?)', (identifier,run,signature))
            row=db.execute('SELECT * FROM launches WHERE id=?', (identifier,)).fetchone()
            require(not row or not signature or not row['request_hash'] or row['request_hash']==signature,'这个创建编号已用于其他数据或问题')
            return row['run'] if row else None

    @staticmethod
    def decode(row):
        if row is None: return None
        result = dict(row)
        if result.get('receipt'): result['receipt'] = json.loads(result['receipt'])
        return result

    def session(self, run, **changes):
        with self.connect() as db:
            old = db.execute('SELECT * FROM sessions WHERE run=?', (run,)).fetchone()
            value = dict(old) if old else dict(run=run, session_id=None, phase='new', error='')
            if changes:
                value.update(changes, updated_at=now())
                db.execute('INSERT OR REPLACE INTO sessions VALUES (?,?,?,?,?)',
                           tuple(value.get(k) for k in ('run','session_id','phase','updated_at','error')))
                self._event(db, run, 'session', value)
            return value

    def job(self, job):
        with self.connect() as db:
            return self.decode(db.execute('SELECT * FROM jobs WHERE id=?', (job,)).fetchone())

    def jobs(self, run):
        with self.connect() as db:
            return [self.decode(r) for r in db.execute('SELECT * FROM jobs WHERE run=? ORDER BY created_at,id', (run,))]

    def enqueue(self, run, kind, feedback_id=None, retry=False):
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            old = db.execute('SELECT * FROM jobs WHERE feedback_id=?', (feedback_id,)).fetchone() if feedback_id else db.execute("SELECT * FROM jobs WHERE run=? AND kind='initial' ORDER BY created_at DESC LIMIT 1", (run,)).fetchone()
            if old:
                if not retry: return self.decode(old), False
                require(old['status'] in {'failed','blocked','interrupted'}, '任务仍在执行或已经完成')
                require(not old['receipt'], '结果已经发布，请审阅当前版本')
                db.execute("UPDATE jobs SET status='queued',attempt=attempt+1,reason='',activity='等待会话处理',updated_at=? WHERE id=?", (now(), old['id']))
                identifier = old['id']
            else:
                identifier = str(uuid.uuid4())
                db.execute('INSERT INTO jobs VALUES (?,?,?,?,?,?,?,?,?,?,?,?)',
                           (identifier,run,kind,feedback_id,'queued',1,'等待会话处理','',None,None,now(),now()))
            self._event(db, run, 'job', dict(id=identifier,status='queued'))
            return self.decode(db.execute('SELECT * FROM jobs WHERE id=?', (identifier,)).fetchone()), True

    def update(self, job_id, **changes):
        allowed = {'status','activity','reason','session_id','receipt'}
        require(set(changes) <= allowed, 'Unknown job field')
        if 'receipt' in changes: changes['receipt'] = json.dumps(changes['receipt'], ensure_ascii=False)
        changes['updated_at'] = now()
        with self.connect() as db:
            db.execute('UPDATE jobs SET '+','.join(k+'=?' for k in changes)+' WHERE id=?', (*changes.values(),job_id))
            value = self.decode(db.execute('SELECT * FROM jobs WHERE id=?', (job_id,)).fetchone())
            require(value, 'Unknown job')
            self._event(db, value['run'], 'job', {k:value[k] for k in ('id','status','activity','reason')})
            return value

    def recover(self):
        with self.connect() as db:
            for row in db.execute("SELECT * FROM jobs WHERE status IN ('queued','running')").fetchall():
                status = 'succeeded' if row['receipt'] else 'interrupted'
                db.execute('UPDATE jobs SET status=?,reason=?,updated_at=? WHERE id=?',
                           (status,'' if row['receipt'] else '服务重启，请明确重试未完成步骤',now(),row['id']))
            db.execute("UPDATE sessions SET phase='disconnected',updated_at=?", (now(),))

    def interrupt(self, run):
        with self.connect() as db:
            db.execute("UPDATE jobs SET status='interrupted',reason='用户暂停执行；意见与已发布版本保留',updated_at=? WHERE run=? AND status IN ('queued','running') AND receipt IS NULL",(now(),run))
            db.execute("UPDATE sessions SET phase='disconnected',updated_at=? WHERE run=?",(now(),run))
            self._event(db,run,'paused',{'run':run})

    @staticmethod
    def _event(db, run, kind, value):
        db.execute('INSERT INTO events(run,kind,data,created_at) VALUES (?,?,?,?)',
                   (run,kind,json.dumps(value,ensure_ascii=False),now()))

    def emit(self, run, kind, value):
        with self.connect() as db: self._event(db,run,kind,value)

    def events(self, run, after=0):
        with self.connect() as db:
            return [dict(seq=r['seq'],kind=r['kind'],data=json.loads(r['data'])) for r in db.execute('SELECT * FROM events WHERE run=? AND seq>? ORDER BY seq LIMIT 100', (run,after))]
