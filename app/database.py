"""SQLite database connection management and schema initialization."""

from contextlib import contextmanager
import os
from pathlib import Path
import sqlite3
from typing import Iterator, Optional

DEFAULT_DB_PATH = Path(__file__).resolve().parent.parent / "concave_support.db"


def get_db_path() -> Path:
    """Resolve the active SQLite database path from env or default."""
    env_path = os.environ.get("CONCAVE_DB_PATH")
    return Path(env_path) if env_path else DEFAULT_DB_PATH


def create_connection(db_path: Optional[Path] = None) -> sqlite3.Connection:
    """Open a SQLite connection with foreign keys and Row factory enabled."""
    target = db_path or get_db_path()
    conn = sqlite3.connect(str(target), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


@contextmanager
def get_db(db_path: Optional[Path] = None) -> Iterator[sqlite3.Connection]:
    """Context manager that commits on success and rolls back on failure."""
    conn = create_connection(db_path)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE,
    phone TEXT NOT NULL DEFAULT '',
    role TEXT NOT NULL CHECK (role IN ('member', 'agent', 'head')),
    upi_id TEXT,
    city TEXT,
    last_survey_completed_at TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS tat_policies (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    priority TEXT NOT NULL UNIQUE CHECK (priority IN ('High', 'Medium', 'Low')),
    tat_hours INTEGER NOT NULL CHECK (tat_hours > 0),
    updated_by INTEGER REFERENCES users(id),
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS system_settings (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    reopen_window_days INTEGER NOT NULL DEFAULT 7 CHECK (reopen_window_days >= 0),
    max_reopen_count INTEGER NOT NULL DEFAULT 2 CHECK (max_reopen_count >= 0),
    working_hours_mode TEXT NOT NULL DEFAULT 'high_24x7_ops_hours',
    auto_close_days INTEGER NOT NULL DEFAULT 5 CHECK (auto_close_days >= 1),
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS tickets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ticket_code TEXT NOT NULL UNIQUE,
    member_id INTEGER NOT NULL REFERENCES users(id),
    assigned_agent_id INTEGER REFERENCES users(id),
    category TEXT NOT NULL CHECK (
        category IN ('Payment', 'Profile change', 'Survey issue', 'Eligibility', 'Other')
    ),
    priority TEXT NOT NULL CHECK (priority IN ('High', 'Medium', 'Low')),
    status TEXT NOT NULL CHECK (
        status IN ('Open', 'In Progress', 'Resolved', 'Closed', 'Reopened', 'Escalated')
    ),
    subject TEXT NOT NULL,
    description TEXT NOT NULL,
    reopen_count INTEGER NOT NULL DEFAULT 0,
    is_waiting_for_member INTEGER NOT NULL DEFAULT 0,
    sla_paused_at TEXT,
    total_paused_seconds INTEGER NOT NULL DEFAULT 0,
    due_at TEXT NOT NULL,
    resolved_at TEXT,
    closed_at TEXT,
    escalated_at TEXT,
    escalation_reason TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS ticket_messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ticket_id INTEGER NOT NULL REFERENCES tickets(id) ON DELETE CASCADE,
    sender_id INTEGER NOT NULL REFERENCES users(id),
    message TEXT NOT NULL,
    is_internal_note INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS ticket_audit_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ticket_id INTEGER NOT NULL REFERENCES tickets(id) ON DELETE CASCADE,
    actor_id INTEGER REFERENCES users(id),
    action TEXT NOT NULL,
    old_value TEXT,
    new_value TEXT,
    reason TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS notifications (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    ticket_id INTEGER NOT NULL REFERENCES tickets(id) ON DELETE CASCADE,
    title TEXT NOT NULL,
    message TEXT NOT NULL,
    is_read INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS internal_tickets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    parent_ticket_id INTEGER NOT NULL REFERENCES tickets(id) ON DELETE CASCADE,
    internal_code TEXT NOT NULL UNIQUE,
    target_team TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'Open' CHECK (status IN ('Open', 'Done')),
    summary TEXT NOT NULL,
    created_at TEXT NOT NULL,
    completed_at TEXT
);

CREATE TABLE IF NOT EXISTS saved_replies (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    category TEXT NOT NULL,
    body TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_tickets_status ON tickets(status);
CREATE INDEX IF NOT EXISTS idx_tickets_member ON tickets(member_id);
CREATE INDEX IF NOT EXISTS idx_tickets_due ON tickets(due_at);
CREATE INDEX IF NOT EXISTS idx_audit_ticket ON ticket_audit_logs(ticket_id);
CREATE INDEX IF NOT EXISTS idx_notif_user ON notifications(user_id, is_read);
"""


def init_db(db_path: Optional[Path] = None) -> None:
    """Create all database tables and indexes if they do not exist."""
    with get_db(db_path) as conn:
        conn.executescript(SCHEMA_SQL)
