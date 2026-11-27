import sqlite3
from contextlib import contextmanager
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS documents (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    kind TEXT NOT NULL,
    original_name TEXT NOT NULL,
    stored_name TEXT NOT NULL UNIQUE,
    sha256 TEXT NOT NULL,
    size_bytes INTEGER NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS analyses (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    module TEXT NOT NULL,
    title TEXT NOT NULL,
    score REAL,
    payload_json TEXT NOT NULL,
    document_id INTEGER REFERENCES documents(id) ON DELETE SET NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_analyses_module ON analyses(module, id);
CREATE INDEX IF NOT EXISTS idx_analyses_created ON analyses(id DESC);
CREATE TABLE IF NOT EXISTS skill_evidence (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    skill TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('demonstrated','partial','claimed','missing')),
    explanation TEXT NOT NULL,
    sources_json TEXT NOT NULL DEFAULT '[]',
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS interview_sessions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    role TEXT NOT NULL,
    difficulty TEXT NOT NULL,
    transcript_json TEXT NOT NULL DEFAULT '[]',
    score REAL,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS roadmap_tasks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    week INTEGER NOT NULL DEFAULT 1,
    priority INTEGER NOT NULL DEFAULT 2,
    status TEXT NOT NULL DEFAULT 'todo' CHECK (status IN ('todo','in_progress','done')),
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    completed_at TEXT
);
CREATE TABLE IF NOT EXISTS interview_turns (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id INTEGER NOT NULL REFERENCES interview_sessions(id) ON DELETE CASCADE,
    idx INTEGER NOT NULL,
    topic TEXT NOT NULL,
    difficulty TEXT NOT NULL,
    kind TEXT NOT NULL DEFAULT 'new_topic',
    question TEXT NOT NULL,
    question_source TEXT NOT NULL DEFAULT 'ai',
    hint TEXT,
    hints_used INTEGER NOT NULL DEFAULT 0,
    answer TEXT,
    evaluation_json TEXT,
    score REAL,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    answered_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_turns_session ON interview_turns(session_id, idx);
CREATE TABLE IF NOT EXISTS roadmaps (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    target_role TEXT NOT NULL,
    weeks INTEGER NOT NULL,
    hours_per_week INTEGER NOT NULL,
    difficulty TEXT NOT NULL,
    basis_json TEXT NOT NULL DEFAULT '{}',
    status TEXT NOT NULL DEFAULT 'active',
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS twin_missions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    week_start TEXT NOT NULL,
    target_role TEXT NOT NULL DEFAULT '',
    title TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    skill TEXT NOT NULL DEFAULT '',
    kind TEXT NOT NULL DEFAULT 'learn',
    reason TEXT NOT NULL DEFAULT '',
    estimated_hours REAL NOT NULL DEFAULT 1,
    status TEXT NOT NULL DEFAULT 'todo' CHECK (status IN ('todo','done')),
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    completed_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_twin_missions_week ON twin_missions(week_start, id);
"""

# Columns added after Stage 1 (existing databases are upgraded in place; nothing is dropped).
MIGRATIONS: dict[str, list[tuple[str, str]]] = {
    "interview_sessions": [
        ("experience_level", "TEXT NOT NULL DEFAULT ''"),
        ("topics_json", "TEXT NOT NULL DEFAULT '[]'"),
        ("mode", "TEXT NOT NULL DEFAULT 'practice'"),
        ("status", "TEXT NOT NULL DEFAULT 'active'"),
        ("current_difficulty", "TEXT NOT NULL DEFAULT ''"),
        ("personalised", "INTEGER NOT NULL DEFAULT 0"),
        ("ended_at", "TEXT"),
    ],
    "roadmap_tasks": [
        ("roadmap_id", "INTEGER REFERENCES roadmaps(id) ON DELETE CASCADE"),
        ("kind", "TEXT NOT NULL DEFAULT 'coding'"),
        ("skill", "TEXT NOT NULL DEFAULT ''"),
        ("objective", "TEXT NOT NULL DEFAULT ''"),
        ("expected_outcome", "TEXT NOT NULL DEFAULT ''"),
        ("estimated_hours", "REAL NOT NULL DEFAULT 0"),
        ("difficulty", "TEXT NOT NULL DEFAULT ''"),
    ],
}


def _migrate(conn: sqlite3.Connection) -> None:
    for table, cols in MIGRATIONS.items():
        existing = {r["name"] for r in conn.execute(f"PRAGMA table_info({table})")}
        for name, ddl in cols:
            if name not in existing:
                conn.execute(f"ALTER TABLE {table} ADD COLUMN {name} {ddl}")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_tasks_roadmap ON roadmap_tasks(roadmap_id, week)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_sessions_mode ON interview_sessions(mode, id DESC)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_skill_evidence_skill ON skill_evidence(skill)")


@contextmanager
def connection(db_path: Path | str):
    """Short-lived connection: commit on success, roll back on error, always close."""
    conn = sqlite3.connect(str(db_path), timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA busy_timeout = 5000")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db(db_path: Path | str) -> None:
    Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    with connection(db_path) as conn:
        conn.execute("PRAGMA journal_mode = WAL")
        conn.executescript(SCHEMA)
        _migrate(conn)
