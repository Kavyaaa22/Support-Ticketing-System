"""FastAPI application entrypoint, REST endpoints, and static frontend serving."""

from contextlib import asynccontextmanager
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, Query
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app import services
from app.config import CATEGORIES, CATEGORY_DEFAULT_PRIORITY, PRIORITIES, STATUSES
from app.database import get_db, init_db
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
from app.seed import seed_demo_data

STATIC_DIR = Path(__file__).resolve().parent.parent / "static"


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Initialize SQLite schema and seed demo data on startup."""
    init_db()
    seed_demo_data()
    yield


app = FastAPI(
    title="Concave Insights Support Ticketing System",
    version="1.0.0",
    lifespan=lifespan,
)


@app.get("/api/health")
def health_check():
    return {"status": "ok"}


@app.get("/api/meta")
def get_metadata():
    """Return UI lookup constants such as categories and priority mappings."""
    return {
        "categories": list(CATEGORIES),
        "priorities": list(PRIORITIES),
        "statuses": list(STATUSES),
        "category_default_priority": CATEGORY_DEFAULT_PRIORITY,
    }


@app.get("/api/users")
def get_users(role: Optional[str] = Query(default=None)):
    with get_db() as conn:
        return {"users": services.list_users(conn, role=role)}


@app.get("/api/tickets")
def get_tickets(
    member_id: Optional[int] = Query(default=None),
    status: Optional[str] = Query(default=None),
    category: Optional[str] = Query(default=None),
    priority: Optional[str] = Query(default=None),
    overdue: Optional[bool] = Query(default=None),
    search: Optional[str] = Query(default=None),
):
    with get_db() as conn:
        items = services.list_tickets(
            conn,
            member_id=member_id,
            status=status,
            category=category,
            priority=priority,
            overdue=overdue,
            search=search,
        )
        return {"tickets": items}


@app.post("/api/tickets", status_code=201)
def create_ticket(payload: TicketCreateRequest):
    with get_db() as conn:
        return services.create_ticket(conn, payload)


@app.get("/api/tickets/{ticket_id}")
def get_ticket(ticket_id: int, viewer_role: str = Query(default="agent")):
    with get_db() as conn:
        return services.get_ticket_detail(conn, ticket_id, viewer_role=viewer_role)


@app.post("/api/tickets/{ticket_id}/reply")
def reply_to_ticket(ticket_id: int, payload: TicketReplyRequest):
    with get_db() as conn:
        return services.add_reply(conn, ticket_id, payload)


@app.post("/api/tickets/{ticket_id}/assign")
def assign_ticket(ticket_id: int, payload: TicketAssignRequest):
    with get_db() as conn:
        return services.assign_ticket(conn, ticket_id, payload)


@app.patch("/api/tickets/{ticket_id}/priority")
def update_ticket_priority(ticket_id: int, payload: TicketPriorityRequest):
    with get_db() as conn:
        return services.change_priority(conn, ticket_id, payload)


@app.post("/api/tickets/{ticket_id}/resolve")
def resolve_ticket(ticket_id: int, payload: TicketResolveRequest):
    with get_db() as conn:
        return services.resolve_ticket(conn, ticket_id, payload)


@app.post("/api/tickets/{ticket_id}/confirm-close")
def confirm_close_ticket(ticket_id: int, payload: TicketConfirmCloseRequest):
    with get_db() as conn:
        return services.confirm_close_ticket(conn, ticket_id, payload)


@app.post("/api/tickets/{ticket_id}/reopen")
def reopen_ticket(ticket_id: int, payload: TicketReopenRequest):
    with get_db() as conn:
        return services.reopen_ticket(conn, ticket_id, payload)


@app.post("/api/tickets/{ticket_id}/escalate")
def escalate_ticket(ticket_id: int, payload: TicketEscalateRequest):
    with get_db() as conn:
        return services.escalate_ticket(conn, ticket_id, payload)


@app.post("/api/tickets/{ticket_id}/internal-tickets", status_code=201)
def create_internal_ticket(ticket_id: int, payload: InternalTicketCreateRequest):
    with get_db() as conn:
        return services.create_internal_ticket(conn, ticket_id, payload)


@app.post("/api/internal-tickets/{internal_id}/complete")
def complete_internal_ticket(internal_id: int, payload: InternalTicketCompleteRequest):
    with get_db() as conn:
        return services.complete_internal_ticket(conn, internal_id, payload)


@app.get("/api/dashboard")
def get_dashboard():
    with get_db() as conn:
        return services.get_dashboard_metrics(conn)


@app.get("/api/settings")
def get_settings():
    with get_db() as conn:
        return services.get_settings(conn)


@app.put("/api/settings")
def update_settings(payload: AdminSettingsUpdateRequest):
    with get_db() as conn:
        return services.update_settings(conn, payload)


@app.get("/api/notifications")
def get_notifications(user_id: int = Query(..., gt=0), unread_only: bool = Query(default=False)):
    with get_db() as conn:
        return {"notifications": services.list_notifications(conn, user_id, unread_only)}


@app.post("/api/notifications/{notification_id}/read")
def read_notification(notification_id: int):
    with get_db() as conn:
        return services.mark_notification_read(conn, notification_id)


@app.post("/api/notifications/read-all")
def read_all_notifications(user_id: int = Query(..., gt=0)):
    with get_db() as conn:
        return services.mark_all_notifications_read(conn, user_id)


@app.get("/api/saved-replies")
def get_saved_replies():
    with get_db() as conn:
        return {"saved_replies": services.list_saved_replies(conn)}


if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


@app.get("/")
def serve_frontend():
    """Serve the mobile-first web application."""
    index_file = STATIC_DIR / "index.html"
    if index_file.exists():
        return FileResponse(str(index_file))
    return {"message": "Concave Insights API running. Frontend static/index.html not yet built."}
