# Concave Insights — Support Ticketing System

## 1. Project Overview
A mobile-first support ticketing system built for Concave Insights panel members, support agents, and the Support Head. Every member query (UPI payouts, profile updates, survey issues, and 3-month cool-off eligibility) is tracked with a `TKT-XXXX` ID, category-based priority, and configurable turnaround time (TAT). Overdue tickets automatically escalate to the Support Head with in-app alerts, and all reopens, priority changes, and escalations enforce a saved reason.

## 2. Tech Stack
- **Backend:** Python 3.10+, FastAPI, Uvicorn, Pydantic v2
- **Database:** SQLite (`sqlite3` with foreign-key enforcement and automatic seeding)
- **Frontend:** Mobile-first HTML5, CSS3, and Vanilla ES6 JavaScript (served directly by FastAPI with zero Node build step)
- **Testing:** `pytest`, `httpx` (FastAPI `TestClient`)

## 3. Setup and Run
Run the application locally in under 2 minutes with demo users and tickets auto-loaded:

```bash
# 1. Clone the repository
git clone https://github.com/Kavyaaa22/Support-Ticketing-System.git
cd Support-Ticketing-System

# 2. Create and activate a virtual environment
python -m venv .venv
# Windows (PowerShell):
.venv\Scripts\Activate.ps1
# Windows (cmd):
# .venv\Scripts\activate.bat
# macOS / Linux:
# source .venv/bin/activate

# 3. Install dependencies
pip install -r requirements.txt

# 4. Start the server (auto-creates concave_support.db and seeds demo data)
uvicorn app.main:app --reload
```

Open **http://127.0.0.1:8000** in your browser (resize or use DevTools mobile view to test the mobile-first member flow). Interactive Swagger API docs are also available at **http://127.0.0.1:8000/docs**.

To run the automated test suite:
```bash
pytest -v
```

## 4. Demo Logins and Test Data
Login is mocked via the **Active User** switcher in the top bar (each role loads its dedicated screens):

| Role | Name | Email | What to Test |
| --- | --- | --- | --- |
| **Member** | Aarav Sharma | `aarav.sharma@panel.in` | View escalated `TKT-0001`, open `TKT-0004`, reply to reopened `TKT-0007`, or raise a new ticket |
| **Member** | Priya Nair | `priya.nair@panel.in` | Confirm & close or reopen resolved `TKT-0005` (mandatory reason required on reopen) |
| **Member** | Rohan Verma | `rohan.verma@panel.in` | Reply to `TKT-0003` (currently paused waiting for member) to watch the SLA clock resume |
| **Support Agent** | Meera Iyer | `meera.iyer@concaveinsights.com` | Filter queue by status/category/priority/overdue, search `TKT-XXXX`, insert saved replies, change priority or escalate with reason |
| **Support Agent** | Kabir Mehta | `kabir.mehta@concaveinsights.com` | Pick unassigned `TKT-0004`, create linked internal ticket (`Rewards`/`Tech`), mark resolved |
| **Support Head (Admin)** | Karan Kapoor | `karan@concaveinsights.com` | Inspect unread escalation alert banner (`TKT-0001`), view KPIs & category breakdown, update TAT/reopen settings |

Pre-loaded sample tickets (`TKT-0001` – `TKT-0007`) cover every status: `Open`, `In Progress`, `Resolved`, `Closed`, `Reopened`, and `Escalated`.

## 5. Features

| Tier | Feature | Status |
| --- | --- | --- |
| Core | Mobile-first Raise a Ticket (`TKT-XXXX` ID + auto-priority from category) | Done |
| Core | My Tickets screen with status & full reply thread | Done |
| Core | Support Queue with filters (`status`, `category`, `priority`, `overdue`) & search (`TKT-XXXX` / member) | Done |
| Core | Agent assign, thread reply, and mark `Resolved` across all 6 statuses | Done |
| Core | Admin TAT settings (`High=4h`, `Medium=24h`, `Low=48h`) + auto-escalation & Support Head in-app alert | Done |
| Core | Member Confirm & Close + Reopen within configurable days & max count | Done |
| Core | Mandatory saved reasons on every reopen, priority change, and escalation | Done |
| Core | Role screens (Member, Support Agent, Support Head) & Dashboard KPIs + category breakdown | Done |
| Core | Local setup with demo users and tickets auto-loaded | Done |
| Bonus | Linked Internal Tickets (`Rewards`, `Tech`, `Operations`) visible on member ticket | Done |
| Bonus | Auto-close `Resolved` tickets after `X` days without member reply | Done |
| Bonus | History Log (`ticket_audit_logs` timeline with actor, timestamp, and reason) | Done |
| Bonus | Saved Replies for common payment, cool-off, and profile questions | Done |

## 6. Database Design
Full diagrams are in [/design](./design):
- [Database Diagram (Markdown + Mermaid)](./design/database-diagram.md) | [Database SVG](./design/database-diagram.svg)
- [User Flow (Markdown + Mermaid)](./design/user-flow.md) | [User Flow SVG](./design/user-flow.svg)

Main tables and relationships:
- `users`: Stores panel members (`upi_id`, `city`, `last_survey_completed_at`), support agents, and the Support Head.
- `tickets`: Links `member_id` and nullable `assigned_agent_id` to `users.id`; tracks `ticket_code` (`TKT-XXXX`), `category`, `priority`, `status`, `reopen_count`, SLA pause fields (`is_waiting_for_member`, `sla_paused_at`, `total_paused_seconds`), and `due_at`.
- `ticket_messages`: Stores chronological conversation messages and staff internal notes linked to `tickets.id` and `users.id`.
- `ticket_audit_logs`: Records every status, assignee, priority, reopen, escalation, and SLA pause/resume event with actor, timestamp, and mandatory reasons.
- `tat_policies` & `system_settings`: Store admin-configured TAT hours per priority and reopen/auto-close thresholds.
- `notifications`: Stores in-app escalation alerts pushed to Support Head users.
- `internal_tickets` & `saved_replies`: Support linked internal team handoffs and canned agent responses.

## 7. API Endpoints

### `GET /api/health`
Health check.
- **Response (`200`):** `{"status": "ok"}`

### `GET /api/meta`
Returns categories, priorities, statuses, and category-to-priority mapping.
- **Response (`200`):** `{"categories": ["Payment", ...], "priorities": ["High", "Medium", "Low"], "statuses": [...], "category_default_priority": {"Payment": "High", ...}}`

### `GET /api/users?role=member`
Lists demo users (optionally filtered by `role`: `member`, `agent`, `head`).
- **Response (`200`):** `{"users": [{"id": 1, "name": "Aarav Sharma", "role": "member", ...}]}`

### `GET /api/tickets`
Lists tickets with optional query filters: `member_id`, `status`, `category`, `priority`, `overdue`, `search`. Triggers TAT escalation & auto-close checks.
- **Response (`200`):** `{"tickets": [{"id": 1, "ticket_code": "TKT-0001", "status": "Escalated", "is_overdue": true, ...}]}`

### `POST /api/tickets`
Creates a new ticket with auto-generated `TKT-XXXX` ID, category-derived priority, and computed `due_at`.
- **Request:**
  ```json
  {
    "member_id": 1,
    "category": "Payment",
    "subject": "UPI payout missing",
    "description": "Completed full survey 3 days ago, reward not credited."
  }
  ```
- **Response (`201`):** `{"id": 8, "ticket_code": "TKT-0008", "priority": "High", "status": "Open", "due_at": "2026-12-04T10:30:00Z", ...}`

### `GET /api/tickets/{ticket_id}?viewer_role=agent`
Returns ticket detail, thread messages, linked internal tickets, reopen eligibility, and full audit history log.
- **Response (`200`):** `{"id": 5, "ticket_code": "TKT-0005", "messages": [...], "audit_logs": [...], "can_reopen": true}`

### `POST /api/tickets/{ticket_id}/reply`
Posts a reply in the ticket thread. Staff can pass `wait_for_member: true` to pause TAT; a member reply automatically resumes a paused TAT clock.
- **Request:** `{"sender_id": 4, "message": "Please share UPI screenshot.", "wait_for_member": true, "is_internal_note": false}`
- **Response (`200`):** Updated ticket detail with `"is_waiting_for_member": true`.

### `POST /api/tickets/{ticket_id}/assign`
Assigns ticket to a support staff member and moves `Open`/`Reopened` to `In Progress`.
- **Request:** `{"actor_id": 4, "agent_id": 5}`
- **Response (`200`):** Updated ticket detail with `assigned_agent` populated.

### `PATCH /api/tickets/{ticket_id}/priority`
Changes ticket priority with a mandatory `reason` (`422` if blank) and recalculates `due_at`.
- **Request:** `{"actor_id": 4, "priority": "High", "reason": "15-day study closes tonight"}`
- **Response (`200`):** Updated ticket detail with `priority_changed` audit log entry.

### `POST /api/tickets/{ticket_id}/resolve`
Marks an active ticket as `Resolved` (with optional `resolution_note`).
- **Request:** `{"actor_id": 5, "resolution_note": "UPI transfer re-initiated."}`
- **Response (`200`):** Updated ticket detail with `"status": "Resolved"`.

### `POST /api/tickets/{ticket_id}/confirm-close`
Member confirms a `Resolved` ticket, transitioning it to `Closed`.
- **Request:** `{"member_id": 2}`
- **Response (`200`):** Updated ticket detail with `"status": "Closed"`.

### `POST /api/tickets/{ticket_id}/reopen`
Member reopens a `Resolved` ticket within configured `reopen_window_days` and `max_reopen_count`, requiring a mandatory `reason`.
- **Request:** `{"member_id": 2, "reason": "Amount still not credited to bank"}`
- **Response (`200`):** Updated ticket detail with `"status": "Reopened"` and incremented `reopen_count`.

### `POST /api/tickets/{ticket_id}/escalate`
Manually escalates a ticket to Support Head with a mandatory `reason` and creates an in-app notification.
- **Request:** `{"actor_id": 4, "reason": "Repeated payment failure across 2 cycles"}`
- **Response (`200`):** Updated ticket detail with `"status": "Escalated"`.

### `POST /api/tickets/{ticket_id}/internal-tickets` & `POST /api/internal-tickets/{internal_id}/complete`
Creates a linked internal ticket (`Rewards`, `Tech`, `Operations`) and marks it `Done`.
- **Create Request:** `{"actor_id": 4, "target_team": "Rewards", "summary": "Re-verify UTR for Aarav"}`
- **Complete Request:** `{"actor_id": 4}`
- **Response (`201` / `200`):** Updated parent ticket detail with `internal_tickets` status.

### `GET /api/dashboard`
Returns Support Head metrics (`open_count`, `overdue_count`, `escalated_count`, `resolved_today_count`, `avg_resolution_hours`, `status_breakdown`, `tickets_by_category`).
- **Response (`200`):** `{"open_count": 5, "overdue_count": 1, "escalated_count": 1, "resolved_today_count": 1, "avg_resolution_hours": 3.0, ...}`

### `GET /api/settings` & `PUT /api/settings`
Reads or updates (Support Head only) TAT hours, reopen window days, max reopens, and auto-close days.
- **PUT Request:** `{"actor_id": 6, "tat_hours": {"High": 4, "Medium": 24, "Low": 48}, "reopen_window_days": 7, "max_reopen_count": 2, "auto_close_days": 5}`
- **Response (`200`):** Updated settings JSON.

### `GET /api/notifications`, `POST /api/notifications/{id}/read`, `POST /api/notifications/read-all`
Fetches and acknowledges in-app escalation alerts for Support Head users.
- **GET Response (`200`):** `{"notifications": [{"id": 1, "title": "TAT Breach: TKT-0001", "is_read": false, ...}]}`

### `GET /api/saved-replies`
Returns reusable response templates for support agents.
- **Response (`200`):** `{"saved_replies": [{"id": 1, "title": "UPI Payout Processing", "category": "Payment", "body": "..."}]}`

## 8. Assumptions and Decisions
1. **Working Hours (11 PM Saturday High-Priority 4-Hour TAT):**
   - **Decision:** `High` priority tickets run on a **24/7 TAT clock** (nights and weekends included). `Medium` and `Low` priority tickets accrue TAT only during extended operations hours (**Mon–Sat, 09:00–20:00 IST**).
   - **Reasoning:** Concave Insights wraps every research study within a strict **15-day window**. If a High-priority broken survey link or payout blocker at 11 PM Saturday paused until Monday 9 AM, 34 hours (~10% of the entire project cycle) would be lost. Meanwhile, non-urgent profile or general queries wait cleanly for operations hours without triggering false overnight escalations.
2. **Waiting for the Member (2-Day Screenshot Delay):**
   - **Decision:** The **TAT clock pauses** when an agent replies with *"Waiting on member"* (`is_waiting_for_member = true`, storing `sla_paused_at`). When the member replies, `total_paused_seconds` is added and `due_at` shifts forward automatically.
   - **Reasoning:** Support agents should not be penalized or falsely escalated to the Support Head when the ticket is blocked waiting for a panel member's UPI screenshot.
3. **Category-to-Priority Mapping:**
   - `Payment` → `High`, `Survey issue` → `High`, `Eligibility` → `Medium`, `Profile change` → `Medium`, `Other` → `Low`. Support staff can override priority at any time with a mandatory saved reason.
4. **Mock Authentication:**
   - Per brief guidance, login is mocked with a role/user switcher while backend endpoints still validate actor identity, ownership, and role permissions (`403` for unauthorized actions).

## 9. Known Issues and Next Steps
- **Authentication:** Replace the demo user switcher with OTP / JWT authentication when integrated into the production Concave Insights panel portal.
- **Background Scheduler:** Currently TAT escalation and auto-close sweeps run on startup and API reads; in production, a dedicated cron/worker (e.g., Celery/APScheduler) plus email/Slack webhooks would deliver instant off-app notifications even when no user has the dashboard open.
- **File Attachments:** Members currently reference screenshot/UTR details in text; adding S3/local file upload for UPI screenshots would make payment verification even faster.
