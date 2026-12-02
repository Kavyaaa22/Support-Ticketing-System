"""Idempotent demo seed data tailored to Concave Insights operations."""

from datetime import timedelta
from pathlib import Path
from typing import Optional

from app.config import (
    DEFAULT_AUTO_CLOSE_DAYS,
    DEFAULT_MAX_REOPEN_COUNT,
    DEFAULT_REOPEN_WINDOW_DAYS,
    DEFAULT_TAT_HOURS,
    WORKING_HOURS_MODE,
)
from app.database import get_db
from app.tat import calculate_due_at, format_utc, run_escalation_sweep, utc_now


def seed_demo_data(db_path: Optional[Path] = None) -> None:
    """Populate realistic Concave Insights users, policies, and demo tickets if empty."""
    with get_db(db_path) as conn:
        existing = conn.execute("SELECT COUNT(*) AS cnt FROM users").fetchone()
        if existing and existing["cnt"] > 0:
            return

        now = utc_now()
        now_iso = format_utc(now)

        users = [
            (
                "Aarav Sharma",
                "aarav.sharma@panel.in",
                "+91-98201-11223",
                "member",
                "aarav.sharma@okicici",
                "Mumbai",
                format_utc(now - timedelta(days=12)),
                now_iso,
            ),
            (
                "Priya Nair",
                "priya.nair@panel.in",
                "+91-98450-33445",
                "member",
                "priyanair@ybl",
                "Bengaluru",
                format_utc(now - timedelta(days=105)),
                now_iso,
            ),
            (
                "Rohan Verma",
                "rohan.verma@panel.in",
                "+91-99102-55667",
                "member",
                "rohanv@paytm",
                "Delhi",
                format_utc(now - timedelta(days=40)),
                now_iso,
            ),
            (
                "Meera Iyer",
                "meera.iyer@concaveinsights.com",
                "+91-98333-74701",
                "agent",
                None,
                "Mumbai",
                None,
                now_iso,
            ),
            (
                "Kabir Mehta",
                "kabir.mehta@concaveinsights.com",
                "+91-98333-74702",
                "agent",
                None,
                "Mumbai",
                None,
                now_iso,
            ),
            (
                "Karan Kapoor",
                "karan@concaveinsights.com",
                "+91-98333-74744",
                "head",
                None,
                "Mumbai",
                None,
                now_iso,
            ),
        ]
        conn.executemany(
            """
            INSERT INTO users (name, email, phone, role, upi_id, city, last_survey_completed_at, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            users,
        )

        head_id = conn.execute(
            "SELECT id FROM users WHERE role = 'head' LIMIT 1"
        ).fetchone()["id"]

        for priority, hours in DEFAULT_TAT_HOURS.items():
            conn.execute(
                """
                INSERT INTO tat_policies (priority, tat_hours, updated_by, updated_at)
                VALUES (?, ?, ?, ?)
                """,
                (priority, hours, head_id, now_iso),
            )

        conn.execute(
            """
            INSERT INTO system_settings (id, reopen_window_days, max_reopen_count, working_hours_mode, auto_close_days, updated_at)
            VALUES (1, ?, ?, ?, ?, ?)
            """,
            (
                DEFAULT_REOPEN_WINDOW_DAYS,
                DEFAULT_MAX_REOPEN_COUNT,
                WORKING_HOURS_MODE,
                DEFAULT_AUTO_CLOSE_DAYS,
                now_iso,
            ),
        )

        # Saved replies (helpful ready-made responses)
        saved_replies = [
            (
                "UPI Payout Processing",
                "Payment",
                "Hi! Your payout for the completed 15-day study has been queued with our Rewards team. Please share a screenshot of your UPI transaction history if not received within 24 hours.",
                now_iso,
            ),
            (
                "3-Month Cool-Off Rule",
                "Eligibility",
                "To keep our brand research unbiased, panel members can participate in one survey every 3 months (90 days). Your account will automatically become eligible once the cool-off window ends.",
                now_iso,
            ),
            (
                "Profile / UPI Update Verification",
                "Profile change",
                "We have received your profile update request. Please confirm the exact updated UPI ID / city / DOB so we can verify and apply it before the current cycle payout.",
                now_iso,
            ),
        ]
        conn.executemany(
            """
            INSERT INTO saved_replies (title, category, body, created_at)
            VALUES (?, ?, ?, ?)
            """,
            saved_replies,
        )

        # Lookup user IDs
        aarav_id = conn.execute("SELECT id FROM users WHERE email = 'aarav.sharma@panel.in'").fetchone()["id"]
        priya_id = conn.execute("SELECT id FROM users WHERE email = 'priya.nair@panel.in'").fetchone()["id"]
        rohan_id = conn.execute("SELECT id FROM users WHERE email = 'rohan.verma@panel.in'").fetchone()["id"]
        meera_id = conn.execute("SELECT id FROM users WHERE email = 'meera.iyer@concaveinsights.com'").fetchone()["id"]
        kabir_id = conn.execute("SELECT id FROM users WHERE email = 'kabir.mehta@concaveinsights.com'").fetchone()["id"]

        # 7 realistic Concave Insights tickets covering every lifecycle status
        demo_tickets = [
            {
                "code": "TKT-0001",
                "member_id": aarav_id,
                "agent_id": meera_id,
                "category": "Payment",
                "priority": "High",
                "status": "In Progress",  # Will auto-escalate via sweep right below!
                "subject": "UPI payout not received for Beverage Study",
                "description": "I completed the entire 25-minute Consumer Beverage Study 3 days ago and saw the thank-you screen, but Rs. 450 has not arrived on aarav.sharma@okicici.",
                "created_at": now - timedelta(hours=6),
                "due_at": now - timedelta(hours=2),
                "waiting": 0,
                "paused_at": None,
                "reopen_count": 0,
                "resolved_at": None,
                "closed_at": None,
            },
            {
                "code": "TKT-0002",
                "member_id": priya_id,
                "agent_id": meera_id,
                "category": "Survey issue",
                "priority": "High",
                "status": "In Progress",
                "subject": "Survey link breaks at question 14 (404 error)",
                "description": "Trying to finish the Bengaluru Retail Habits survey before the 15-day project closes tomorrow, but clicking Next on Q14 gives a 404 page.",
                "created_at": now - timedelta(hours=1, minutes=30),
                "due_at": now + timedelta(hours=2, minutes=30),
                "waiting": 0,
                "paused_at": None,
                "reopen_count": 0,
                "resolved_at": None,
                "closed_at": None,
            },
            {
                "code": "TKT-0003",
                "member_id": rohan_id,
                "agent_id": meera_id,
                "category": "Eligibility",
                "priority": "Medium",
                "status": "In Progress",
                "subject": "Why am I marked ineligible for the Fintech survey?",
                "description": "My friend got the Fintech survey link today, when I opened it the portal says I am not eligible. Please check my account.",
                "created_at": now - timedelta(hours=18),
                "due_at": calculate_due_at(now - timedelta(hours=18), "Medium", 24),
                "waiting": 1,
                "paused_at": now - timedelta(hours=5),
                "reopen_count": 0,
                "resolved_at": None,
                "closed_at": None,
            },
            {
                "code": "TKT-0004",
                "member_id": aarav_id,
                "agent_id": None,
                "category": "Profile change",
                "priority": "Medium",
                "status": "Open",
                "subject": "Update city to Pune and fix DOB typo",
                "description": "I relocated from Mumbai to Pune last month and my date of birth year shows 1995 instead of 1996. Please update before next month's projects.",
                "created_at": now - timedelta(minutes=45),
                "due_at": calculate_due_at(now - timedelta(minutes=45), "Medium", 24),
                "waiting": 0,
                "paused_at": None,
                "reopen_count": 0,
                "resolved_at": None,
                "closed_at": None,
            },
            {
                "code": "TKT-0005",
                "member_id": priya_id,
                "agent_id": kabir_id,
                "category": "Payment",
                "priority": "High",
                "status": "Resolved",
                "subject": "Referral bonus missing for 2 friends",
                "description": "Both my referrals completed the Skincare study completely, but only 1 referral reward was credited to priyanair@ybl.",
                "created_at": now - timedelta(hours=5),
                "due_at": now - timedelta(hours=1),
                "waiting": 0,
                "paused_at": None,
                "reopen_count": 0,
                "resolved_at": now - timedelta(hours=2),
                "closed_at": None,
            },
            {
                "code": "TKT-0006",
                "member_id": rohan_id,
                "agent_id": kabir_id,
                "category": "Other",
                "priority": "Low",
                "status": "Closed",
                "subject": "When do payouts go out after a 15-day study closes?",
                "description": "Just wanted to know how many days after the survey window closes the UPI transfer happens.",
                "created_at": now - timedelta(days=2),
                "due_at": calculate_due_at(now - timedelta(days=2), "Low", 48),
                "waiting": 0,
                "paused_at": None,
                "reopen_count": 0,
                "resolved_at": now - timedelta(days=1, hours=18),
                "closed_at": now - timedelta(days=1, hours=12),
            },
            {
                "code": "TKT-0007",
                "member_id": aarav_id,
                "agent_id": kabir_id,
                "category": "Payment",
                "priority": "High",
                "status": "Reopened",
                "subject": "Wrong UPI ID entered during registration",
                "description": "I accidentally typed aarav@okaxis instead of aarav.sharma@okicici. Payout failed earlier.",
                "created_at": now - timedelta(hours=10),
                "due_at": now + timedelta(hours=2),
                "waiting": 0,
                "paused_at": None,
                "reopen_count": 1,
                "resolved_at": None,
                "closed_at": None,
            },
        ]

        for item in demo_tickets:
            created_iso = format_utc(item["created_at"])
            due_iso = format_utc(item["due_at"])
            paused_iso = format_utc(item["paused_at"]) if item["paused_at"] else None
            resolved_iso = format_utc(item["resolved_at"]) if item["resolved_at"] else None
            closed_iso = format_utc(item["closed_at"]) if item["closed_at"] else None

            cur = conn.execute(
                """
                INSERT INTO tickets (
                    ticket_code, member_id, assigned_agent_id, category, priority, status,
                    subject, description, reopen_count, is_waiting_for_member, sla_paused_at,
                    total_paused_seconds, due_at, resolved_at, closed_at, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?, ?, ?, ?)
                """,
                (
                    item["code"],
                    item["member_id"],
                    item["agent_id"],
                    item["category"],
                    item["priority"],
                    item["status"],
                    item["subject"],
                    item["description"],
                    item["reopen_count"],
                    item["waiting"],
                    paused_iso,
                    due_iso,
                    resolved_iso,
                    closed_iso,
                    created_iso,
                    now_iso,
                ),
            )
            ticket_id = cur.lastrowid

            conn.execute(
                """
                INSERT INTO ticket_audit_logs (ticket_id, actor_id, action, old_value, new_value, reason, created_at)
                VALUES (?, ?, 'created', NULL, ?, 'Ticket submitted by member', ?)
                """,
                (ticket_id, item["member_id"], item["status"], created_iso),
            )

            # Seed conversation messages for realism
            if item["code"] == "TKT-0002":
                conn.execute(
                    """
                    INSERT INTO ticket_messages (ticket_id, sender_id, message, is_internal_note, created_at)
                    VALUES (?, ?, 'Hi Priya, I am checking the Q14 branching logic with our survey ops team right now.', 0, ?)
                    """,
                    (ticket_id, meera_id, format_utc(now - timedelta(minutes=40))),
                )
            elif item["code"] == "TKT-0003":
                conn.execute(
                    """
                    INSERT INTO ticket_messages (ticket_id, sender_id, message, is_internal_note, created_at)
                    VALUES (?, ?, 'Hi Rohan, your profile shows a completed study 40 days ago (within the 3-month cool-off window). Could you share a screenshot of the link you opened just in case it is a different study?', 0, ?)
                    """,
                    (ticket_id, meera_id, format_utc(now - timedelta(hours=5))),
                )
                conn.execute(
                    """
                    INSERT INTO ticket_audit_logs (ticket_id, actor_id, action, old_value, new_value, reason, created_at)
                    VALUES (?, ?, 'tat_paused', 'Running', 'Paused', 'Waiting for member screenshot', ?)
                    """,
                    (ticket_id, meera_id, format_utc(now - timedelta(hours=5))),
                )
            elif item["code"] == "TKT-0005":
                conn.execute(
                    """
                    INSERT INTO ticket_messages (ticket_id, sender_id, message, is_internal_note, created_at)
                    VALUES (?, ?, 'Verified both referrals completed 100% of the survey. The second Rs. 150 bonus has been transferred to priyanair@ybl (UTR: 6281994012). Please confirm once received!', 0, ?)
                    """,
                    (ticket_id, kabir_id, format_utc(now - timedelta(hours=2))),
                )
            elif item["code"] == "TKT-0006":
                conn.execute(
                    """
                    INSERT INTO ticket_messages (ticket_id, sender_id, message, is_internal_note, created_at)
                    VALUES (?, ?, 'Payouts are processed within 3 working days after the 15-day study cycle concludes.', 0, ?)
                    """,
                    (ticket_id, kabir_id, format_utc(now - timedelta(days=1, hours=18))),
                )
            elif item["code"] == "TKT-0007":
                conn.execute(
                    """
                    INSERT INTO ticket_messages (ticket_id, sender_id, message, is_internal_note, created_at)
                    VALUES (?, ?, 'We re-triggered the payout to aarav.sharma@okicici earlier today.', 0, ?)
                    """,
                    (ticket_id, kabir_id, format_utc(now - timedelta(hours=4))),
                )
                conn.execute(
                    """
                    INSERT INTO ticket_audit_logs (ticket_id, actor_id, action, old_value, new_value, reason, created_at)
                    VALUES (?, ?, 'reopened', 'Resolved', 'Reopened', 'UPI reference ID did not credit to bank account yet', ?)
                    """,
                    (ticket_id, aarav_id, format_utc(now - timedelta(hours=1))),
                )

        # Trigger automatic TAT escalation sweep so TKT-0001 escalates & notifies Support Head
        run_escalation_sweep(conn, now_utc=now)
