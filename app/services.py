"""Business logic services for tickets, SLA escalation, admin settings, and KPIs."""

from datetime import datetime, timedelta
import sqlite3
from typing import Any, Dict, List, Optional

from fastapi import HTTPException

from app.config import ACTIVE_SLA_STATUSES, CATEGORY_DEFAULT_PRIORITY, TICKET_CODE_PREFIX
from app.schemas import (
    AdminSettingsUpdateRequest,
    InternalTicketCompleteRequest,
    InternalTicketCreateRequest,
    TicketAssignRequest,
    TicketConfirmCloseRequest,
    TicketCreateRequest,
    TicketEscalateRequest,
    TicketPriorityRequest,
    TicketReopenRequest,
    TicketReplyRequest,
    TicketResolveRequest,
)
from app.tat import (
    calculate_due_at,
    format_utc,
    get_tat_hours,
    is_ticket_overdue,
    notify_support_heads,
    parse_utc,
    pause_ticket_tat,
    resume_ticket_tat,
    run_escalation_sweep,
    utc_now,
)


def _get_user(conn: sqlite3.Connection, user_id: int) -> sqlite3.Row:
    user = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    if not user:
        raise HTTPException(status_code=404, detail=f"User {user_id} not found.")
    return user


def _get_ticket(conn: sqlite3.Connection, ticket_id: int) -> sqlite3.Row:
    ticket = conn.execute("SELECT * FROM tickets WHERE id = ?", (ticket_id,)).fetchone()
    if not ticket:
        raise HTTPException(status_code=404, detail=f"Ticket {ticket_id} not found.")
    return ticket


def _require_staff(user: sqlite3.Row) -> None:
    if user["role"] not in ("agent", "head"):
        raise HTTPException(
            status_code=403, detail="Only Support Agents or Support Head can perform this action."
        )


def _require_head(user: sqlite3.Row) -> None:
    if user["role"] != "head":
        raise HTTPException(
            status_code=403, detail="Only the Support Head (admin) can perform this action."
        )


def _log_audit(
    conn: sqlite3.Connection,
    ticket_id: int,
    actor_id: Optional[int],
    action: str,
    old_value: Optional[str],
    new_value: Optional[str],
    reason: Optional[str],
    now_iso: str,
) -> None:
    conn.execute(
        """
        INSERT INTO ticket_audit_logs (ticket_id, actor_id, action, old_value, new_value, reason, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (ticket_id, actor_id, action, old_value, new_value, reason, now_iso),
    )


def run_auto_close_sweep(
    conn: sqlite3.Connection, now_utc: Optional[datetime] = None
) -> List[str]:
    """Auto-close Resolved tickets that received no member response within auto_close_days."""
    now_dt = now_utc or utc_now()
    now_iso = format_utc(now_dt)
    settings = conn.execute("SELECT auto_close_days FROM system_settings WHERE id = 1").fetchone()
    auto_close_days = int(settings["auto_close_days"]) if settings else 5
    cutoff_iso = format_utc(now_dt - timedelta(days=auto_close_days))

    stale_resolved = conn.execute(
        """
        SELECT id, ticket_code
        FROM tickets
        WHERE status = 'Resolved' AND resolved_at IS NOT NULL AND resolved_at < ?
        """,
        (cutoff_iso,),
    ).fetchall()

    closed_codes: List[str] = []
    for row in stale_resolved:
        conn.execute(
            """
            UPDATE tickets
            SET status = 'Closed', closed_at = ?, updated_at = ?
            WHERE id = ?
            """,
            (now_iso, now_iso, row["id"]),
        )
        _log_audit(
            conn,
            row["id"],
            None,
            "closed",
            "Resolved",
            "Closed",
            f"Auto-closed after {auto_close_days} day(s) without member reply",
            now_iso,
        )
        closed_codes.append(row["ticket_code"])
    return closed_codes


def run_housekeeping(conn: sqlite3.Connection) -> None:
    """Run TAT breach escalations and auto-close checks consistently."""
    now_dt = utc_now()
    run_escalation_sweep(conn, now_utc=now_dt)
    run_auto_close_sweep(conn, now_utc=now_dt)


def _serialize_ticket_summary(
    conn: sqlite3.Connection, row: sqlite3.Row, now_dt: datetime
) -> Dict[str, Any]:
    member = conn.execute(
        "SELECT id, name, email, phone, upi_id, city, last_survey_completed_at FROM users WHERE id = ?",
        (row["member_id"],),
    ).fetchone()
    agent = None
    if row["assigned_agent_id"]:
        agent_row = conn.execute(
            "SELECT id, name, email, role FROM users WHERE id = ?",
            (row["assigned_agent_id"],),
        ).fetchone()
        if agent_row:
            agent = dict(agent_row)

    msg_count = conn.execute(
        "SELECT COUNT(*) AS cnt FROM ticket_messages WHERE ticket_id = ? AND is_internal_note = 0",
        (row["id"],),
    ).fetchone()["cnt"]

    internal_rows = conn.execute(
        "SELECT id, internal_code, target_team, status, summary, created_at, completed_at FROM internal_tickets WHERE parent_ticket_id = ? ORDER BY id DESC",
        (row["id"],),
    ).fetchall()

    return {
        "id": row["id"],
        "ticket_code": row["ticket_code"],
        "member_id": row["member_id"],
        "member": dict(member) if member else None,
        "assigned_agent_id": row["assigned_agent_id"],
        "assigned_agent": agent,
        "category": row["category"],
        "priority": row["priority"],
        "status": row["status"],
        "subject": row["subject"],
        "description": row["description"],
        "reopen_count": row["reopen_count"],
        "is_waiting_for_member": bool(row["is_waiting_for_member"]),
        "sla_paused_at": row["sla_paused_at"],
        "total_paused_seconds": row["total_paused_seconds"],
        "due_at": row["due_at"],
        "is_overdue": is_ticket_overdue(row, now_dt),
        "resolved_at": row["resolved_at"],
        "closed_at": row["closed_at"],
        "escalated_at": row["escalated_at"],
        "escalation_reason": row["escalation_reason"],
        "message_count": msg_count,
        "internal_tickets": [dict(r) for r in internal_rows],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def list_users(conn: sqlite3.Connection, role: Optional[str] = None) -> List[Dict[str, Any]]:
    if role:
        rows = conn.execute(
            "SELECT * FROM users WHERE role = ? ORDER BY id", (role,)
        ).fetchall()
    else:
        rows = conn.execute("SELECT * FROM users ORDER BY role, id").fetchall()
    return [dict(r) for r in rows]


def list_tickets(
    conn: sqlite3.Connection,
    member_id: Optional[int] = None,
    status: Optional[str] = None,
    category: Optional[str] = None,
    priority: Optional[str] = None,
    overdue: Optional[bool] = None,
    search: Optional[str] = None,
) -> List[Dict[str, Any]]:
    run_housekeeping(conn)
    now_dt = utc_now()

    query = """
        SELECT t.*
        FROM tickets t
        JOIN users m ON m.id = t.member_id
        WHERE 1=1
    """
    params: List[Any] = []

    if member_id is not None:
        query += " AND t.member_id = ?"
        params.append(member_id)
    if status:
        query += " AND t.status = ?"
        params.append(status)
    if category:
        query += " AND t.category = ?"
        params.append(category)
    if priority:
        query += " AND t.priority = ?"
        params.append(priority)
    if search and search.strip():
        like = f"%{search.strip()}%"
        query += " AND (t.ticket_code LIKE ? OR t.subject LIKE ? OR m.name LIKE ? OR m.email LIKE ? OR m.phone LIKE ?)"
        params.extend([like, like, like, like, like])

    query += " ORDER BY CASE t.status WHEN 'Escalated' THEN 0 WHEN 'Reopened' THEN 1 WHEN 'Open' THEN 2 WHEN 'In Progress' THEN 3 WHEN 'Resolved' THEN 4 ELSE 5 END, t.due_at ASC, t.id DESC"

    rows = conn.execute(query, params).fetchall()
    results = [_serialize_ticket_summary(conn, row, now_dt) for row in rows]
    if overdue is True:
        results = [item for item in results if item["is_overdue"]]
    elif overdue is False:
        results = [item for item in results if not item["is_overdue"]]
    return results


def get_ticket_detail(
    conn: sqlite3.Connection, ticket_id: int, viewer_role: str = "agent"
) -> Dict[str, Any]:
    run_housekeeping(conn)
    now_dt = utc_now()
    row = _get_ticket(conn, ticket_id)
    summary = _serialize_ticket_summary(conn, row, now_dt)

    if viewer_role == "member":
        msg_rows = conn.execute(
            """
            SELECT tm.*, u.name AS sender_name, u.role AS sender_role
            FROM ticket_messages tm
            JOIN users u ON u.id = tm.sender_id
            WHERE tm.ticket_id = ? AND tm.is_internal_note = 0
            ORDER BY tm.id ASC
            """,
            (ticket_id,),
        ).fetchall()
    else:
        msg_rows = conn.execute(
            """
            SELECT tm.*, u.name AS sender_name, u.role AS sender_role
            FROM ticket_messages tm
            JOIN users u ON u.id = tm.sender_id
            WHERE tm.ticket_id = ?
            ORDER BY tm.id ASC
            """,
            (ticket_id,),
        ).fetchall()

    audit_rows = conn.execute(
        """
        SELECT al.*, u.name AS actor_name, u.role AS actor_role
        FROM ticket_audit_logs al
        LEFT JOIN users u ON u.id = al.actor_id
        WHERE al.ticket_id = ?
        ORDER BY al.id ASC
        """,
        (ticket_id,),
    ).fetchall()

    settings = conn.execute("SELECT * FROM system_settings WHERE id = 1").fetchone()
    can_reopen = False
    reopen_blocked_reason = None
    if row["status"] == "Resolved":
        max_reopens = int(settings["max_reopen_count"]) if settings else 2
        window_days = int(settings["reopen_window_days"]) if settings else 7
        if row["reopen_count"] >= max_reopens:
            reopen_blocked_reason = f"Maximum reopen limit ({max_reopens}) reached."
        elif row["resolved_at"]:
            resolved_dt = parse_utc(row["resolved_at"])
            if now_dt > resolved_dt + timedelta(days=window_days):
                reopen_blocked_reason = f"Reopen window of {window_days} day(s) has expired."
            else:
                can_reopen = True
        else:
            can_reopen = True

    summary["messages"] = [dict(m) for m in msg_rows]
    summary["audit_logs"] = [dict(a) for a in audit_rows]
    summary["can_reopen"] = can_reopen
    summary["reopen_blocked_reason"] = reopen_blocked_reason
    return summary


def create_ticket(conn: sqlite3.Connection, payload: TicketCreateRequest) -> Dict[str, Any]:
    member = _get_user(conn, payload.member_id)
    if member["role"] != "member":
        raise HTTPException(status_code=400, detail="Selected user is not a panel member.")

    now_dt = utc_now()
    now_iso = format_utc(now_dt)
    priority = CATEGORY_DEFAULT_PRIORITY[payload.category]
    tat_hours = get_tat_hours(conn, priority)
    due_dt = calculate_due_at(now_dt, priority, tat_hours)
    due_iso = format_utc(due_dt)

    max_row = conn.execute("SELECT COALESCE(MAX(id), 0) AS max_id FROM tickets").fetchone()
    next_num = int(max_row["max_id"]) + 1
    ticket_code = f"{TICKET_CODE_PREFIX}-{next_num:04d}"

    cur = conn.execute(
        """
        INSERT INTO tickets (
            ticket_code, member_id, assigned_agent_id, category, priority, status,
            subject, description, reopen_count, is_waiting_for_member, sla_paused_at,
            total_paused_seconds, due_at, created_at, updated_at
        )
        VALUES (?, ?, NULL, ?, ?, 'Open', ?, ?, 0, 0, NULL, 0, ?, ?, ?)
        """,
        (
            ticket_code,
            payload.member_id,
            payload.category,
            priority,
            payload.subject,
            payload.description,
            due_iso,
            now_iso,
            now_iso,
        ),
    )
    ticket_id = cur.lastrowid

    _log_audit(
        conn,
        ticket_id,
        payload.member_id,
        "created",
        None,
        "Open",
        f"Category '{payload.category}' assigned {priority} priority ({tat_hours}h TAT)",
        now_iso,
    )
    return get_ticket_detail(conn, ticket_id, viewer_role="member")


def add_reply(
    conn: sqlite3.Connection, ticket_id: int, payload: TicketReplyRequest
) -> Dict[str, Any]:
    ticket = _get_ticket(conn, ticket_id)
    sender = _get_user(conn, payload.sender_id)
    if ticket["status"] == "Closed":
        raise HTTPException(status_code=400, detail="Cannot reply to a Closed ticket.")

    if sender["role"] == "member" and ticket["member_id"] != sender["id"]:
        raise HTTPException(status_code=403, detail="Members can only reply to their own tickets.")
    if payload.is_internal_note and sender["role"] == "member":
        raise HTTPException(status_code=403, detail="Members cannot post internal notes.")

    now_dt = utc_now()
    now_iso = format_utc(now_dt)

    conn.execute(
        """
        INSERT INTO ticket_messages (ticket_id, sender_id, message, is_internal_note, created_at)
        VALUES (?, ?, ?, ?, ?)
        """,
        (ticket_id, sender["id"], payload.message, int(payload.is_internal_note), now_iso),
    )

    if sender["role"] == "member":
        if ticket["is_waiting_for_member"]:
            resume_ticket_tat(conn, ticket_id, sender["id"], now=now_dt)
    else:
        # Staff reply: auto-assign if unassigned and transition Open/Reopened -> In Progress
        updates = ["updated_at = ?"]
        params: List[Any] = [now_iso]
        if ticket["assigned_agent_id"] is None:
            updates.append("assigned_agent_id = ?")
            params.append(sender["id"])
        if ticket["status"] in ("Open", "Reopened"):
            updates.append("status = 'In Progress'")
            _log_audit(
                conn,
                ticket_id,
                sender["id"],
                "status_changed",
                ticket["status"],
                "In Progress",
                "Support agent replied",
                now_iso,
            )
        params.append(ticket_id)
        conn.execute(f"UPDATE tickets SET {', '.join(updates)} WHERE id = ?", params)

        if payload.wait_for_member and not payload.is_internal_note:
            pause_ticket_tat(conn, ticket_id, sender["id"], now=now_dt)

    return get_ticket_detail(
        conn, ticket_id, viewer_role="member" if sender["role"] == "member" else "agent"
    )


def assign_ticket(
    conn: sqlite3.Connection, ticket_id: int, payload: TicketAssignRequest
) -> Dict[str, Any]:
    ticket = _get_ticket(conn, ticket_id)
    actor = _get_user(conn, payload.actor_id)
    _require_staff(actor)
    assignee = _get_user(conn, payload.agent_id)
    _require_staff(assignee)

    if ticket["status"] in ("Resolved", "Closed"):
        raise HTTPException(status_code=400, detail=f"Cannot assign a {ticket['status']} ticket.")

    now_iso = format_utc(utc_now())
    old_agent = str(ticket["assigned_agent_id"]) if ticket["assigned_agent_id"] else "Unassigned"
    new_status = "In Progress" if ticket["status"] in ("Open", "Reopened") else ticket["status"]

    conn.execute(
        """
        UPDATE tickets
        SET assigned_agent_id = ?, status = ?, updated_at = ?
        WHERE id = ?
        """,
        (assignee["id"], new_status, now_iso, ticket_id),
    )
    _log_audit(
        conn,
        ticket_id,
        actor["id"],
        "assigned",
        old_agent,
        assignee["name"],
        f"Assigned to {assignee['name']}",
        now_iso,
    )
    if new_status != ticket["status"]:
        _log_audit(
            conn,
            ticket_id,
            actor["id"],
            "status_changed",
            ticket["status"],
            new_status,
            "Ticket picked up by support",
            now_iso,
        )
    return get_ticket_detail(conn, ticket_id, viewer_role=actor["role"])


def change_priority(
    conn: sqlite3.Connection, ticket_id: int, payload: TicketPriorityRequest
) -> Dict[str, Any]:
    ticket = _get_ticket(conn, ticket_id)
    actor = _get_user(conn, payload.actor_id)
    _require_staff(actor)

    if ticket["status"] == "Closed":
        raise HTTPException(status_code=400, detail="Cannot change priority of a Closed ticket.")
    if ticket["priority"] == payload.priority:
        raise HTTPException(status_code=400, detail=f"Ticket is already {payload.priority} priority.")

    now_dt = utc_now()
    now_iso = format_utc(now_dt)
    tat_hours = get_tat_hours(conn, payload.priority)
    recomputed_due = calculate_due_at(
        parse_utc(ticket["created_at"]), payload.priority, tat_hours
    ) + timedelta(seconds=int(ticket["total_paused_seconds"]))

    conn.execute(
        """
        UPDATE tickets
        SET priority = ?, due_at = ?, updated_at = ?
        WHERE id = ?
        """,
        (payload.priority, format_utc(recomputed_due), now_iso, ticket_id),
    )
    _log_audit(
        conn,
        ticket_id,
        actor["id"],
        "priority_changed",
        ticket["priority"],
        payload.priority,
        payload.reason,
        now_iso,
    )
    return get_ticket_detail(conn, ticket_id, viewer_role=actor["role"])


def resolve_ticket(
    conn: sqlite3.Connection, ticket_id: int, payload: TicketResolveRequest
) -> Dict[str, Any]:
    ticket = _get_ticket(conn, ticket_id)
    actor = _get_user(conn, payload.actor_id)
    _require_staff(actor)

    if ticket["status"] in ("Resolved", "Closed"):
        raise HTTPException(status_code=400, detail=f"Ticket is already {ticket['status']}.")

    now_dt = utc_now()
    now_iso = format_utc(now_dt)

    if ticket["is_waiting_for_member"]:
        resume_ticket_tat(conn, ticket_id, actor["id"], now=now_dt)

    if payload.resolution_note and payload.resolution_note.strip():
        conn.execute(
            """
            INSERT INTO ticket_messages (ticket_id, sender_id, message, is_internal_note, created_at)
            VALUES (?, ?, ?, 0, ?)
            """,
            (ticket_id, actor["id"], payload.resolution_note.strip(), now_iso),
        )

    conn.execute(
        """
        UPDATE tickets
        SET status = 'Resolved',
            assigned_agent_id = COALESCE(assigned_agent_id, ?),
            resolved_at = ?,
            is_waiting_for_member = 0,
            sla_paused_at = NULL,
            updated_at = ?
        WHERE id = ?
        """,
        (actor["id"], now_iso, now_iso, ticket_id),
    )
    _log_audit(
        conn,
        ticket_id,
        actor["id"],
        "status_changed",
        ticket["status"],
        "Resolved",
        payload.resolution_note.strip() if payload.resolution_note else "Marked resolved by support",
        now_iso,
    )
    return get_ticket_detail(conn, ticket_id, viewer_role=actor["role"])


def confirm_close_ticket(
    conn: sqlite3.Connection, ticket_id: int, payload: TicketConfirmCloseRequest
) -> Dict[str, Any]:
    ticket = _get_ticket(conn, ticket_id)
    member = _get_user(conn, payload.member_id)
    if ticket["member_id"] != member["id"]:
        raise HTTPException(status_code=403, detail="Only the ticket owner can confirm resolution.")
    if ticket["status"] != "Resolved":
        raise HTTPException(status_code=400, detail="Only a Resolved ticket can be confirmed and closed.")

    now_iso = format_utc(utc_now())
    conn.execute(
        """
        UPDATE tickets
        SET status = 'Closed', closed_at = ?, updated_at = ?
        WHERE id = ?
        """,
        (now_iso, now_iso, ticket_id),
    )
    _log_audit(
        conn,
        ticket_id,
        member["id"],
        "closed",
        "Resolved",
        "Closed",
        "Member confirmed resolution",
        now_iso,
    )
    return get_ticket_detail(conn, ticket_id, viewer_role="member")


def reopen_ticket(
    conn: sqlite3.Connection, ticket_id: int, payload: TicketReopenRequest
) -> Dict[str, Any]:
    ticket = _get_ticket(conn, ticket_id)
    member = _get_user(conn, payload.member_id)
    if ticket["member_id"] != member["id"]:
        raise HTTPException(status_code=403, detail="Only the ticket owner can reopen this ticket.")
    if ticket["status"] != "Resolved":
        raise HTTPException(status_code=400, detail="Only a Resolved ticket can be reopened.")

    settings = conn.execute("SELECT * FROM system_settings WHERE id = 1").fetchone()
    max_reopens = int(settings["max_reopen_count"]) if settings else 2
    window_days = int(settings["reopen_window_days"]) if settings else 7

    if ticket["reopen_count"] >= max_reopens:
        raise HTTPException(
            status_code=400,
            detail=f"Reopen limit reached ({max_reopens} reopen(s) maximum).",
        )

    now_dt = utc_now()
    if ticket["resolved_at"]:
        resolved_dt = parse_utc(ticket["resolved_at"])
        if now_dt > resolved_dt + timedelta(days=window_days):
            raise HTTPException(
                status_code=400,
                detail=f"Reopen window of {window_days} day(s) after resolution has expired.",
            )

    now_iso = format_utc(now_dt)
    tat_hours = get_tat_hours(conn, ticket["priority"])
    new_due = calculate_due_at(now_dt, ticket["priority"], tat_hours)

    conn.execute(
        """
        UPDATE tickets
        SET status = 'Reopened',
            reopen_count = reopen_count + 1,
            resolved_at = NULL,
            due_at = ?,
            updated_at = ?
        WHERE id = ?
        """,
        (format_utc(new_due), now_iso, ticket_id),
    )
    _log_audit(
        conn,
        ticket_id,
        member["id"],
        "reopened",
        "Resolved",
        "Reopened",
        payload.reason,
        now_iso,
    )
    return get_ticket_detail(conn, ticket_id, viewer_role="member")


def escalate_ticket(
    conn: sqlite3.Connection, ticket_id: int, payload: TicketEscalateRequest
) -> Dict[str, Any]:
    ticket = _get_ticket(conn, ticket_id)
    actor = _get_user(conn, payload.actor_id)
    _require_staff(actor)

    if ticket["status"] in ("Resolved", "Closed", "Escalated"):
        raise HTTPException(
            status_code=400,
            detail=f"Cannot escalate a ticket currently in '{ticket['status']}' status.",
        )

    now_iso = format_utc(utc_now())
    conn.execute(
        """
        UPDATE tickets
        SET status = 'Escalated',
            escalated_at = ?,
            escalation_reason = ?,
            updated_at = ?
        WHERE id = ?
        """,
        (now_iso, payload.reason, now_iso, ticket_id),
    )
    _log_audit(
        conn,
        ticket_id,
        actor["id"],
        "escalated",
        ticket["status"],
        "Escalated",
        payload.reason,
        now_iso,
    )
    notify_support_heads(
        conn=conn,
        ticket_id=ticket_id,
        ticket_code=ticket["ticket_code"],
        title=f"Manual Escalation: {ticket['ticket_code']}",
        message=f"{actor['name']} escalated ticket: {payload.reason}",
        now_iso=now_iso,
    )
    return get_ticket_detail(conn, ticket_id, viewer_role=actor["role"])


def create_internal_ticket(
    conn: sqlite3.Connection, ticket_id: int, payload: InternalTicketCreateRequest
) -> Dict[str, Any]:
    ticket = _get_ticket(conn, ticket_id)
    actor = _get_user(conn, payload.actor_id)
    _require_staff(actor)

    now_iso = format_utc(utc_now())
    max_row = conn.execute("SELECT COALESCE(MAX(id), 0) AS max_id FROM internal_tickets").fetchone()
    internal_code = f"INT-{int(max_row['max_id']) + 1:04d}"

    conn.execute(
        """
        INSERT INTO internal_tickets (parent_ticket_id, internal_code, target_team, status, summary, created_at)
        VALUES (?, ?, ?, 'Open', ?, ?)
        """,
        (ticket_id, internal_code, payload.target_team, payload.summary, now_iso),
    )
    _log_audit(
        conn,
        ticket_id,
        actor["id"],
        "internal_ticket_created",
        None,
        f"{internal_code} ({payload.target_team})",
        payload.summary,
        now_iso,
    )
    return get_ticket_detail(conn, ticket_id, viewer_role=actor["role"])


def complete_internal_ticket(
    conn: sqlite3.Connection, internal_id: int, payload: InternalTicketCompleteRequest
) -> Dict[str, Any]:
    actor = _get_user(conn, payload.actor_id)
    _require_staff(actor)
    row = conn.execute("SELECT * FROM internal_tickets WHERE id = ?", (internal_id,)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Internal ticket not found.")
    if row["status"] == "Done":
        raise HTTPException(status_code=400, detail="Internal ticket is already Done.")

    now_iso = format_utc(utc_now())
    conn.execute(
        "UPDATE internal_tickets SET status = 'Done', completed_at = ? WHERE id = ?",
        (now_iso, internal_id),
    )
    _log_audit(
        conn,
        row["parent_ticket_id"],
        actor["id"],
        "internal_ticket_completed",
        "Open",
        "Done",
        f"{row['internal_code']} ({row['target_team']}) completed",
        now_iso,
    )
    return get_ticket_detail(conn, row["parent_ticket_id"], viewer_role=actor["role"])


def get_settings(conn: sqlite3.Connection) -> Dict[str, Any]:
    tat_rows = conn.execute("SELECT priority, tat_hours, updated_at FROM tat_policies").fetchall()
    tat_map = {r["priority"]: r["tat_hours"] for r in tat_rows}
    sys_row = conn.execute("SELECT * FROM system_settings WHERE id = 1").fetchone()
    return {
        "tat_hours": tat_map,
        "reopen_window_days": sys_row["reopen_window_days"] if sys_row else 7,
        "max_reopen_count": sys_row["max_reopen_count"] if sys_row else 2,
        "working_hours_mode": sys_row["working_hours_mode"] if sys_row else "high_24x7_ops_hours",
        "auto_close_days": sys_row["auto_close_days"] if sys_row else 5,
    }


def update_settings(
    conn: sqlite3.Connection, payload: AdminSettingsUpdateRequest
) -> Dict[str, Any]:
    actor = _get_user(conn, payload.actor_id)
    _require_head(actor)
    now_iso = format_utc(utc_now())

    for priority, hours in payload.tat_hours.items():
        conn.execute(
            """
            UPDATE tat_policies
            SET tat_hours = ?, updated_by = ?, updated_at = ?
            WHERE priority = ?
            """,
            (hours, actor["id"], now_iso, priority),
        )

    conn.execute(
        """
        UPDATE system_settings
        SET reopen_window_days = ?, max_reopen_count = ?, auto_close_days = ?, updated_at = ?
        WHERE id = 1
        """,
        (payload.reopen_window_days, payload.max_reopen_count, payload.auto_close_days, now_iso),
    )
    return get_settings(conn)


def get_dashboard_metrics(conn: sqlite3.Connection) -> Dict[str, Any]:
    run_housekeeping(conn)
    now_dt = utc_now()
    today_prefix = now_dt.strftime("%Y-%m-%d")

    rows = conn.execute("SELECT * FROM tickets").fetchall()
    status_counts = {
        "Open": 0,
        "In Progress": 0,
        "Resolved": 0,
        "Closed": 0,
        "Reopened": 0,
        "Escalated": 0,
    }
    category_counts = {
        "Payment": 0,
        "Profile change": 0,
        "Survey issue": 0,
        "Eligibility": 0,
        "Other": 0,
    }

    overdue_count = 0
    resolved_today_count = 0
    resolution_hours: List[float] = []

    for row in rows:
        status_counts[row["status"]] = status_counts.get(row["status"], 0) + 1
        category_counts[row["category"]] = category_counts.get(row["category"], 0) + 1
        if is_ticket_overdue(row, now_dt):
            overdue_count += 1
        if row["resolved_at"]:
            if row["resolved_at"].startswith(today_prefix):
                resolved_today_count += 1
            delta = (parse_utc(row["resolved_at"]) - parse_utc(row["created_at"])).total_seconds()
            effective_seconds = max(0.0, delta - int(row["total_paused_seconds"]))
            resolution_hours.append(round(effective_seconds / 3600.0, 2))

    # Also include tickets closed directly/resolved earlier that have closed_at if resolved_at exists (already counted above)
    avg_resolution_hours = (
        round(sum(resolution_hours) / len(resolution_hours), 2)
        if resolution_hours
        else 0.0
    )
    open_backlog_count = (
        status_counts["Open"]
        + status_counts["In Progress"]
        + status_counts["Reopened"]
        + status_counts["Escalated"]
    )

    return {
        "open_count": open_backlog_count,
        "open_status_only_count": status_counts["Open"],
        "overdue_count": overdue_count,
        "escalated_count": status_counts["Escalated"],
        "resolved_today_count": resolved_today_count,
        "avg_resolution_hours": avg_resolution_hours,
        "total_tickets": len(rows),
        "status_breakdown": status_counts,
        "tickets_by_category": category_counts,
    }


def list_notifications(
    conn: sqlite3.Connection, user_id: int, unread_only: bool = False
) -> List[Dict[str, Any]]:
    run_housekeeping(conn)
    _get_user(conn, user_id)
    query = "SELECT * FROM notifications WHERE user_id = ?"
    if unread_only:
        query += " AND is_read = 0"
    query += " ORDER BY id DESC LIMIT 30"
    rows = conn.execute(query, (user_id,)).fetchall()
    return [dict(r) for r in rows]


def mark_notification_read(conn: sqlite3.Connection, notification_id: int) -> Dict[str, Any]:
    row = conn.execute("SELECT * FROM notifications WHERE id = ?", (notification_id,)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Notification not found.")
    conn.execute("UPDATE notifications SET is_read = 1 WHERE id = ?", (notification_id,))
    updated = conn.execute("SELECT * FROM notifications WHERE id = ?", (notification_id,)).fetchone()
    return dict(updated)


def mark_all_notifications_read(conn: sqlite3.Connection, user_id: int) -> Dict[str, int]:
    _get_user(conn, user_id)
    cur = conn.execute(
        "UPDATE notifications SET is_read = 1 WHERE user_id = ? AND is_read = 0",
        (user_id,),
    )
    return {"marked_read": cur.rowcount}


def list_saved_replies(conn: sqlite3.Connection) -> List[Dict[str, Any]]:
    rows = conn.execute("SELECT * FROM saved_replies ORDER BY category, id").fetchall()
    return [dict(r) for r in rows]
