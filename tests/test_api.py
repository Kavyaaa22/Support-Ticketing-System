"""End-to-end API, SLA/TAT, validation, and lifecycle tests."""

from datetime import datetime, timedelta, timezone
import os
from pathlib import Path

from fastapi.testclient import TestClient
import pytest

from app.config import IST
from app.database import get_db, init_db
from app.main import app
from app.seed import seed_demo_data
from app.services import run_auto_close_sweep
from app.tat import calculate_due_at, format_utc, run_escalation_sweep


@pytest.fixture()
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_file = tmp_path / "test_support.db"
    monkeypatch.setenv("CONCAVE_DB_PATH", str(db_file))
    init_db(db_file)
    seed_demo_data(db_file)
    with TestClient(app) as test_client:
        yield test_client


def _user_id_by_role(client: TestClient, role: str, idx: int = 0) -> int:
    res = client.get(f"/api/users?role={role}")
    assert res.status_code == 200
    return res.json()["users"][idx]["id"]


def test_seed_and_health(client: TestClient):
    res = client.get("/api/health")
    assert res.status_code == 200
    assert res.json()["status"] == "ok"

    tickets = client.get("/api/tickets").json()["tickets"]
    assert len(tickets) == 7
    # TKT-0001 was seeded 6h ago with 4h TAT -> auto-escalated by seed sweep
    tkt_1 = next(t for t in tickets if t["ticket_code"] == "TKT-0001")
    assert tkt_1["status"] == "Escalated"

    head_id = _user_id_by_role(client, "head")
    notifs = client.get(f"/api/notifications?user_id={head_id}&unread_only=true").json()["notifications"]
    assert any("TKT-0001" in n["title"] for n in notifs)


def test_create_ticket_auto_priority_and_validation(client: TestClient):
    member_id = _user_id_by_role(client, "member")

    # Bad input returns 422 cleanly without crashing
    bad_res = client.post(
        "/api/tickets",
        json={
            "member_id": member_id,
            "category": "Payment",
            "subject": "  ",
            "description": "short",
        },
    )
    assert bad_res.status_code == 422

    # Valid Payment ticket -> auto High priority and TKT-0008
    res = client.post(
        "/api/tickets",
        json={
            "member_id": member_id,
            "category": "Payment",
            "subject": "UPI transfer failed for Dairy study",
            "description": "Completed survey 2 days ago, payout failed with bank error.",
        },
    )
    assert res.status_code == 201
    data = res.json()
    assert data["ticket_code"] == "TKT-0008"
    assert data["priority"] == "High"
    assert data["status"] == "Open"


def test_mandatory_reasons_enforced(client: TestClient):
    member_id = _user_id_by_role(client, "member")
    agent_id = _user_id_by_role(client, "agent")

    created = client.post(
        "/api/tickets",
        json={
            "member_id": member_id,
            "category": "Other",
            "subject": "Question about referral credit",
            "description": "How soon do referral bonuses appear?",
        },
    ).json()
    tid = created["id"]

    # Priority change without reason -> 422
    res = client.patch(
        f"/api/tickets/{tid}/priority",
        json={"actor_id": agent_id, "priority": "High", "reason": "  "},
    )
    assert res.status_code == 422

    # Priority change with reason -> 200 + audit log
    res = client.patch(
        f"/api/tickets/{tid}/priority",
        json={
            "actor_id": agent_id,
            "priority": "High",
            "reason": "Member has active 15-day study closing tomorrow",
        },
    )
    assert res.status_code == 200
    assert res.json()["priority"] == "High"
    assert any(a["action"] == "priority_changed" and a["reason"] for a in res.json()["audit_logs"])

    # Manual escalation without reason -> 422
    esc_bad = client.post(
        f"/api/tickets/{tid}/escalate",
        json={"actor_id": agent_id, "reason": ""},
    )
    assert esc_bad.status_code == 422


def test_pause_and_resume_tat_on_member_reply(client: TestClient):
    member_id = _user_id_by_role(client, "member")
    agent_id = _user_id_by_role(client, "agent")

    created = client.post(
        "/api/tickets",
        json={
            "member_id": member_id,
            "category": "Payment",
            "subject": "Need UPI screenshot verification",
            "description": "Please check my last payout.",
        },
    ).json()
    tid = created["id"]

    # Agent asks for screenshot and pauses TAT
    paused = client.post(
        f"/api/tickets/{tid}/reply",
        json={
            "sender_id": agent_id,
            "message": "Please share a screenshot of your UPI history.",
            "wait_for_member": True,
        },
    ).json()
    assert paused["is_waiting_for_member"] is True
    assert paused["status"] == "In Progress"

    # Member replies -> TAT resumes
    resumed = client.post(
        f"/api/tickets/{tid}/reply",
        json={
            "sender_id": member_id,
            "message": "Attached screenshot details: ref 991122.",
        },
    ).json()
    assert resumed["is_waiting_for_member"] is False
    actions = [a["action"] for a in resumed["audit_logs"]]
    assert "tat_paused" in actions
    assert "tat_resumed" in actions


def test_resolve_confirm_and_reopen_limits(client: TestClient):
    member_id = _user_id_by_role(client, "member")
    agent_id = _user_id_by_role(client, "agent")
    head_id = _user_id_by_role(client, "head")

    # Configure max_reopen_count = 1 for strict test
    s_res = client.put(
        "/api/settings",
        json={
            "actor_id": head_id,
            "tat_hours": {"High": 4, "Medium": 24, "Low": 48},
            "reopen_window_days": 7,
            "max_reopen_count": 1,
            "auto_close_days": 5,
        },
    )
    assert s_res.status_code == 200

    tid = client.post(
        "/api/tickets",
        json={
            "member_id": member_id,
            "category": "Profile change",
            "subject": "Fix DOB typo",
            "description": "Change DOB from 1995 to 1996.",
        },
    ).json()["id"]

    # Resolve
    client.post(f"/api/tickets/{tid}/resolve", json={"actor_id": agent_id, "resolution_note": "Updated DOB"})

    # Reopen without reason -> 422
    assert (
        client.post(f"/api/tickets/{tid}/reopen", json={"member_id": member_id, "reason": " "}).status_code
        == 422
    )

    # First reopen succeeds
    r1 = client.post(
        f"/api/tickets/{tid}/reopen",
        json={"member_id": member_id, "reason": "Profile page still shows 1995"},
    )
    assert r1.status_code == 200
    assert r1.json()["status"] == "Reopened"
    assert r1.json()["reopen_count"] == 1

    # Resolve again -> second reopen blocked because max_reopen_count = 1
    client.post(f"/api/tickets/{tid}/resolve", json={"actor_id": agent_id, "resolution_note": "Cache cleared"})
    r2 = client.post(
        f"/api/tickets/{tid}/reopen",
        json={"member_id": member_id, "reason": "Still wrong"},
    )
    assert r2.status_code == 400

    # Member confirms -> Closed
    closed = client.post(
        f"/api/tickets/{tid}/confirm-close",
        json={"member_id": member_id},
    )
    assert closed.status_code == 200
    assert closed.json()["status"] == "Closed"


def test_working_hours_tat_calculation():
    # Saturday 11:00 PM IST: High runs 24/7 -> Sunday 03:00 AM IST
    sat_11pm_ist = datetime(2026, 12, 5, 23, 0, 0, tzinfo=IST).astimezone(timezone.utc)
    high_due = calculate_due_at(sat_11pm_ist, "High", 4).astimezone(IST)
    assert high_due.weekday() == 6  # Sunday
    assert high_due.hour == 3

    # Medium 4h starting Sat 11:00 PM IST skips Sunday -> Monday 09:00 + 4h = Mon 13:00 IST
    med_due = calculate_due_at(sat_11pm_ist, "Medium", 4).astimezone(IST)
    assert med_due.weekday() == 0  # Monday
    assert med_due.hour == 13


def test_dashboard_filters_internal_tickets_and_auto_close(client: TestClient):
    agent_id = _user_id_by_role(client, "agent")
    member_id = _user_id_by_role(client, "member")

    # Non-head cannot update settings
    assert (
        client.put(
            "/api/settings",
            json={
                "actor_id": agent_id,
                "tat_hours": {"High": 2, "Medium": 12, "Low": 24},
                "reopen_window_days": 7,
                "max_reopen_count": 2,
                "auto_close_days": 5,
            },
        ).status_code
        == 403
    )

    # Queue search & filters
    search_res = client.get("/api/tickets?search=TKT-0002").json()["tickets"]
    assert len(search_res) == 1
    assert search_res[0]["ticket_code"] == "TKT-0002"

    # Linked internal ticket flow
    tid = search_res[0]["id"]
    with_int = client.post(
        f"/api/tickets/{tid}/internal-tickets",
        json={"actor_id": agent_id, "target_team": "Tech", "summary": "Fix Q14 routing"},
    ).json()
    int_id = with_int["internal_tickets"][0]["id"]
    done_int = client.post(
        f"/api/internal-tickets/{int_id}/complete",
        json={"actor_id": agent_id},
    ).json()
    assert done_int["internal_tickets"][0]["status"] == "Done"

    # Dashboard KPIs
    dash = client.get("/api/dashboard").json()
    assert dash["total_tickets"] == 7
    assert dash["escalated_count"] >= 1
    assert "Payment" in dash["tickets_by_category"]

    # Auto-close sweep closes old Resolved tickets
    future_now = datetime.now(timezone.utc) + timedelta(days=10)
    db_path = Path(os.environ["CONCAVE_DB_PATH"])
    with get_db(db_path) as conn:
        closed_codes = run_auto_close_sweep(conn, now_utc=future_now)
    assert "TKT-0005" in closed_codes

    # Saved replies endpoint
    replies = client.get("/api/saved-replies").json()["saved_replies"]
    assert len(replies) >= 3
