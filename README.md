# Concave Insights — Support Ticketing System

## 1. Project Overview
A mobile-first support ticketing platform built for Concave Insights panel members, support agents, and the Support Head. Every member query (payments, UPI issues, profile updates, survey links, and eligibility) is tracked with a unique `TKT-XXXX` ID, category-driven priority, and target resolution time (TAT). Tickets that miss their TAT automatically escalate with an in-app alert to the Support Head, and all reopens, priority changes, and escalations require a saved reason.

## 2. Tech Stack
- **Backend:** Python 3, FastAPI, Uvicorn, Pydantic
- **Database:** SQLite (`sqlite3` with foreign key enforcement)
- **Frontend:** Mobile-first HTML5, CSS3, and Vanilla ES6 JavaScript served directly by FastAPI
- **Testing:** `pytest` + FastAPI `TestClient`

## 3. Setup and Run
*(Setup commands will be finalized once the backend and seed script are committed.)*

## 4. Demo Logins and Test Data
*(Demo logins for Member, Support Agent, and Support Head will be documented with the seed module.)*

## 5. Features
| Area | Feature | Status |
| --- | --- | --- |
| Core | Raise a Ticket (mobile-first) + auto `TKT-XXXX` & category priority | Not done (In progress) |
| Core | My Tickets & reply thread | Not done |
| Core | Support Queue (filters + search + assign + reply + resolve) | Not done |
| Core | TAT Settings & automatic/manual escalation + in-app alert | Not done |
| Core | Member Confirm / Close & Reopen (days & count limits + mandatory reason) | Not done |
| Core | Mandatory reasons for reopen, priority change & escalation | Not done |
| Core | Role screens (Member, Support Agent, Support Head) & Dashboard KPIs | Not done |
| Core | Local setup with demo users & tickets | Not done |
| Bonus | Internal Tickets | Not done |
| Bonus | Auto-close after X days | Not done |
| Bonus | History Log (Audit Trail) | Not done |
| Bonus | Saved Replies | Not done |

## 6. Database Design
The relational database schema and relationships are documented in [/design/database-diagram.md](./design/database-diagram.md) ([SVG diagram](./design/database-diagram.svg)), and the role-based screen flow is in [/design/user-flow.md](./design/user-flow.md) ([SVG diagram](./design/user-flow.svg)).

Main tables:
- `users` — Panel members (with UPI ID, city, last survey date for 3-month cool-off context), support agents, and Support Head.
- `tickets` — Core ticket lifecycle (`Open`, `In Progress`, `Resolved`, `Closed`, `Reopened`, `Escalated`), `due_at`, SLA pause tracking, and `reopen_count`.
- `ticket_messages` — Chronological conversation thread per ticket.
- `ticket_audit_logs` — Immutable audit log recording every status/assignee/priority change, reopen, and escalation with mandatory reasons.
- `tat_policies` & `system_settings` — Admin-configured TAT hours (`High`, `Medium`, `Low`) and reopen window/limit settings.
- `notifications` — In-app alerts delivered to the Support Head upon ticket escalation.

## 7. API Endpoints
*(API endpoints and sample request/response payloads will be documented as endpoints are implemented.)*

## 8. Assumptions and Decisions
1. **Working Hours (11 PM Saturday High-Priority 4-Hour TAT):**
   - **Decision:** High-priority tickets (`Payment` and `Survey issue`) run on a **24/7 TAT clock** (including nights and weekends), while `Medium` and `Low` priority tickets count TAT during extended operations hours (**Mon–Sat, 9:00 AM – 8:00 PM IST**).
   - **Reasoning:** Concave Insights operates on strict **15-day project cycles**. A broken survey link or missing payout on Saturday night cannot wait 34 hours until Monday morning without jeopardizing project completion and panel trust. Conversely, low-urgency profile updates should not trigger 3 AM escalations.
2. **Waiting for the Member (2-Day Screenshot Delay):**
   - **Decision:** The **TAT clock pauses** while waiting for a member's reply/screenshot (`is_waiting_for_member = True`) and resumes automatically as soon as the member sends a message.
   - **Reasoning:** Support agents should not be unfairly breached or escalated when the ticket is blocked on member input. Tracking `sla_paused_at` and `total_paused_seconds` shifts `due_at` forward fairly while preserving full visibility in the queue.
3. **Category-to-Priority Mapping:**
   - `Payment` → `High`, `Survey issue` → `High`, `Eligibility` → `Medium`, `Profile change` → `Medium`, `Other` → `Low`. Support agents can override priority with a mandatory reason.

## 9. Known Issues and Next Steps
- Initial design & architecture commit (`/design` folder). Backend, API, and mobile-first UI are next.
