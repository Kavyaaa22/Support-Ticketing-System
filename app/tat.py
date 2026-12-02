"""TAT (Turnaround Time) calculation, SLA pause/resume, and escalation checks."""

from datetime import datetime, timedelta, timezone
import sqlite3
from typing import Any, Dict, List, Optional

from app.config import (
    ACTIVE_SLA_STATUSES,
    IST,
    OPS_END_HOUR,
    OPS_OFF_WEEKDAY,
    OPS_START_HOUR,
)


def utc_now() -> datetime:
    """Return the current timezone-aware UTC datetime truncated to seconds."""
    return datetime.now(timezone.utc).replace(microsecond=0)


def format_utc(dt: datetime) -> str:
    """Serialize a datetime as a canonical ISO-8601 UTC string."""
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_utc(value: str) -> datetime:
    """Parse an ISO-8601 UTC timestamp string into an aware datetime."""
    cleaned = value.strip()
    if cleaned.endswith("Z"):
        cleaned = cleaned[:-1] + "+00:00"
    dt = datetime.fromisoformat(cleaned)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def calculate_due_at(start_utc: datetime, priority: str, tat_hours: int) -> datetime:
    """Compute SLA due timestamp in UTC based on priority working-hours rules.

    - High priority: 24/7 clock (15-day project cycle urgency).
    - Medium / Low priority: Mon-Sat, 09:00-20:00 IST extended ops hours.
    """
    if start_utc.tzinfo is None:
        start_utc = start_utc.replace(tzinfo=timezone.utc)

    if priority == "High":
        return start_utc + timedelta(hours=tat_hours)

    remaining_seconds = max(0, tat_hours * 3600)
    cursor = start_utc.astimezone(IST)

    while remaining_seconds > 0:
        if cursor.weekday() == OPS_OFF_WEEKDAY or cursor.hour >= OPS_END_HOUR:
            next_day = (cursor + timedelta(days=1)).replace(
                hour=OPS_START_HOUR, minute=0, second=0, microsecond=0
            )
            cursor = next_day
            continue

        if cursor.hour < OPS_START_HOUR:
            cursor = cursor.replace(
                hour=OPS_START_HOUR, minute=0, second=0, microsecond=0
            )
            continue

        window_end = cursor.replace(
            hour=OPS_END_HOUR, minute=0, second=0, microsecond=0
        )
        available_seconds = int((window_end - cursor).total_seconds())
        if remaining_seconds <= available_seconds:
            cursor = cursor + timedelta(seconds=remaining_seconds)
            remaining_seconds = 0
        else:
            remaining_seconds -= available_seconds
            cursor = (cursor + timedelta(days=1)).replace(
                hour=OPS_START_HOUR, minute=0, second=0, microsecond=0
            )

    return cursor.astimezone(timezone.utc)


def get_tat_hours(conn: sqlite3.Connection, priority: str) -> int:
    """Fetch configured TAT hours for a given priority."""
    row = conn.execute(
        "SELECT tat_hours FROM tat_policies WHERE priority = ?",
        (priority,),
    ).fetchone()
    if row is None:
        defaults = {"High": 4, "Medium": 24, "Low": 48}
        return defaults[priority]
    return int(row["tat_hours"])


def is_ticket_overdue(
    ticket_row: sqlite3.Row, now_utc: Optional[datetime] = None
) -> bool:
    """Return True if an active, unpaused ticket has passed its due_at deadline."""
    if ticket_row["status"] not in ACTIVE_SLA_STATUSES and ticket_row["status"] != "Escalated":
        return False
    if ticket_row["is_waiting_for_member"]:
        return False
    now = now_utc or utc_now()
    return now > parse_utc(ticket_row["due_at"])


def pause_ticket_tat(
    conn: sqlite3.Connection,
    ticket_id: int,
    actor_id: Optional[int],
    now: Optional[datetime] = None,
) -> bool:
    """Pause the TAT clock while waiting on the panel member."""
    now_dt = now or utc_now()
    row = conn.execute(
        "SELECT id, is_waiting_for_member, status FROM tickets WHERE id = ?",
        (ticket_id,),
    ).fetchone()
    if not row or row["is_waiting_for_member"]:
        return False
    if row["status"] in ("Resolved", "Closed"):
        return False

    now_iso = format_utc(now_dt)
    conn.execute(
        """
        UPDATE tickets
        SET is_waiting_for_member = 1, sla_paused_at = ?, updated_at = ?
        WHERE id = ?
        """,
        (now_iso, now_iso, ticket_id),
    )
    conn.execute(
        """
        INSERT INTO ticket_audit_logs (ticket_id, actor_id, action, old_value, new_value, reason, created_at)
        VALUES (?, ?, 'tat_paused', 'Running', 'Paused', 'Waiting for member response/screenshot', ?)
        """,
        (ticket_id, actor_id, now_iso),
    )
    return True


def resume_ticket_tat(
    conn: sqlite3.Connection,
    ticket_id: int,
    actor_id: Optional[int],
    now: Optional[datetime] = None,
) -> bool:
    """Resume a paused TAT clock and shift due_at forward by the paused duration."""
    now_dt = now or utc_now()
    row = conn.execute(
        """
        SELECT id, is_waiting_for_member, sla_paused_at, total_paused_seconds, due_at
        FROM tickets WHERE id = ?
        """,
        (ticket_id,),
    ).fetchone()
    if not row or not row["is_waiting_for_member"]:
        return False

    paused_delta = 0
    if row["sla_paused_at"]:
        paused_delta = max(0, int((now_dt - parse_utc(row["sla_paused_at"])).total_seconds()))

    new_due = parse_utc(row["due_at"]) + timedelta(seconds=paused_delta)
    new_total_paused = int(row["total_paused_seconds"]) + paused_delta
    now_iso = format_utc(now_dt)

    conn.execute(
        """
        UPDATE tickets
        SET is_waiting_for_member = 0,
            sla_paused_at = NULL,
            total_paused_seconds = ?,
            due_at = ?,
            updated_at = ?
        WHERE id = ?
        """,
        (new_total_paused, format_utc(new_due), now_iso, ticket_id),
    )
    conn.execute(
        """
        INSERT INTO ticket_audit_logs (ticket_id, actor_id, action, old_value, new_value, reason, created_at)
        VALUES (?, ?, 'tat_resumed', 'Paused', 'Running', ?, ?)
        """,
        (
            ticket_id,
            actor_id,
            f"Member replied; TAT resumed after {paused_delta}s pause",
            now_iso,
        ),
    )
    return True


def notify_support_heads(
    conn: sqlite3.Connection,
    ticket_id: int,
    ticket_code: str,
    title: str,
    message: str,
    now_iso: str,
) -> None:
    """Create in-app alerts for every Support Head user."""
    heads = conn.execute("SELECT id FROM users WHERE role = 'head'").fetchall()
    for head in heads:
        conn.execute(
            """
            INSERT INTO notifications (user_id, ticket_id, title, message, is_read, created_at)
            VALUES (?, ?, ?, ?, 0, ?)
            """,
            (head["id"], ticket_id, title, f"[{ticket_code}] {message}", now_iso),
        )


def run_escalation_sweep(
    conn: sqlite3.Connection, now_utc: Optional[datetime] = None
) -> List[Dict[str, Any]]:
    """Escalate all active, unpaused tickets that have breached their TAT due_at."""
    now_dt = now_utc or utc_now()
    now_iso = format_utc(now_dt)

    breached = conn.execute(
        """
        SELECT id, ticket_code, status, priority, due_at
        FROM tickets
        WHERE status IN ('Open', 'In Progress', 'Reopened')
          AND is_waiting_for_member = 0
          AND due_at < ?
        """,
        (now_iso,),
    ).fetchall()

    escalated_items: List[Dict[str, Any]] = []
    for ticket in breached:
        reason = (
            f"Auto-escalated: {ticket['priority']} priority TAT deadline "
            f"({ticket['due_at']}) missed."
        )
        conn.execute(
            """
            UPDATE tickets
            SET status = 'Escalated',
                escalated_at = ?,
                escalation_reason = ?,
                updated_at = ?
            WHERE id = ?
            """,
            (now_iso, reason, now_iso, ticket["id"]),
        )
        conn.execute(
            """
            INSERT INTO ticket_audit_logs (ticket_id, actor_id, action, old_value, new_value, reason, created_at)
            VALUES (?, NULL, 'escalated', ?, 'Escalated', ?, ?)
            """,
            (ticket["id"], ticket["status"], reason, now_iso),
        )
        notify_support_heads(
            conn=conn,
            ticket_id=ticket["id"],
            ticket_code=ticket["ticket_code"],
            title=f"TAT Breach: {ticket['ticket_code']}",
            message=reason,
            now_iso=now_iso,
        )
        escalated_items.append(
            {
                "id": ticket["id"],
                "ticket_code": ticket["ticket_code"],
                "reason": reason,
            }
        )

    return escalated_items
