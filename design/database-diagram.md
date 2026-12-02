# Concave Insights — Database Design & ER Diagram

![Database Diagram](./database-diagram.svg)

Relational schema using SQLite (with SQLAlchemy / SQLite foreign keys enabled) designed for full auditability, configurable TAT policies, SLA pause/resume tracking, and strict validation of mandatory reasons.

---

## 1. Entity Relationship Diagram

```mermaid
erDiagram
    USERS ||--o{ TICKETS : "raises (member_id)"
    USERS ||--o{ TICKETS : "handles (assigned_agent_id)"
    USERS ||--o{ TICKET_MESSAGES : "sends"
    USERS ||--o{ TICKET_AUDIT_LOGS : "performs"
    USERS ||--o{ NOTIFICATIONS : "receives"
    USERS ||--o{ TAT_POLICIES : "updates"

    TICKETS ||--o{ TICKET_MESSAGES : "contains"
    TICKETS ||--o{ TICKET_AUDIT_LOGS : "records"
    TICKETS ||--o{ NOTIFICATIONS : "triggers"
    TICKETS ||--o{ INTERNAL_TICKETS : "links (bonus)"

    USERS {
        int id PK
        string name
        string email UK
        string phone
        string role "member | agent | head"
        string upi_id
        string city
        datetime last_survey_completed_at
        datetime created_at
    }

    TICKETS {
        int id PK
        string ticket_code UK "e.g. TKT-0042"
        int member_id FK
        int assigned_agent_id FK "nullable"
        string category "Payment | Profile change | Survey issue | Eligibility | Other"
        string priority "High | Medium | Low"
        string status "Open | In Progress | Resolved | Closed | Reopened | Escalated"
        string subject
        text description
        int reopen_count "default 0"
        bool is_waiting_for_member "default false"
        datetime sla_paused_at "nullable"
        int total_paused_seconds "default 0"
        datetime due_at
        datetime resolved_at "nullable"
        datetime closed_at "nullable"
        datetime escalated_at "nullable"
        text escalation_reason "nullable"
        datetime created_at
        datetime updated_at
    }

    TICKET_MESSAGES {
        int id PK
        int ticket_id FK
        int sender_id FK
        text message
        bool is_internal_note "default false"
        datetime created_at
    }

    TICKET_AUDIT_LOGS {
        int id PK
        int ticket_id FK
        int actor_id FK "nullable (system)"
        string action "created | assigned | status_changed | priority_changed | reopened | escalated | closed | tat_paused | tat_resumed"
        string old_value
        string new_value
        text reason "required for reopen, priority_changed, escalated"
        datetime created_at
    }

    TAT_POLICIES {
        int id PK
        string priority UK "High | Medium | Low"
        int tat_hours "4 | 24 | 48"
        int updated_by FK
        datetime updated_at
    }

    SYSTEM_SETTINGS {
        int id PK
        int reopen_window_days "default 7"
        int max_reopen_count "default 2"
        string working_hours_mode "high_24x7_ops_hours"
        int auto_close_days "default 5 (bonus)"
        datetime updated_at
    }

    NOTIFICATIONS {
        int id PK
        int user_id FK
        int ticket_id FK
        string title
        text message
        bool is_read "default false"
        datetime created_at
    }

    INTERNAL_TICKETS {
        int id PK
        int parent_ticket_id FK
        string internal_code UK "e.g. INT-0012"
        string target_team "Rewards | Tech | Operations"
        string status "Open | Done"
        text summary
        datetime created_at
        datetime completed_at "nullable"
    }
```

---

## 2. Table Relationships & Key Decisions

1. **`users` → `tickets` (1-to-Many, dual FK)**
   - `member_id` links to the panel member who raised the ticket.
   - `assigned_agent_id` links to the Support Agent (or Support Head) handling it. Nullable while unassigned (`Open`).
   - `last_survey_completed_at` captures Concave Insights' 3-month cool-off context so agents immediately see why a member may be ineligible.

2. **`tickets` → `ticket_messages` (1-to-Many)**
   - Stores chronological replies between the member and support team.
   - Member replies automatically unpause the SLA clock if `is_waiting_for_member` is `true`.

3. **`tickets` → `ticket_audit_logs` (1-to-Many)**
   - Enforces the core requirement: *"Every reopen, priority change and escalation must save a reason."*
   - `actor_id` is `NULL` when the system performs an automatic TAT breach escalation (`action = 'escalated'`).

4. **`tat_policies` & `system_settings` (Admin Configuration)**
   - Decouples SLA hours (`High = 4h`, `Medium = 24h`, `Low = 48h`) and reopen limits (`reopen_window_days`, `max_reopen_count`) from code so the Support Head can update them at runtime.

5. **`notifications` (In-App Escalation Alerts)**
   - Whenever a ticket transitions to `Escalated` (automatically via TAT breach or manually by an agent), notification rows are created for all `head` users so the Support Head sees an immediate in-app alert banner.

6. **`internal_tickets` (Bonus / Phase 2)**
   - Pre-modeled for linked handoffs (e.g., Support escalating a `Payment` issue to the `Rewards` team) without breaking the core schema.
