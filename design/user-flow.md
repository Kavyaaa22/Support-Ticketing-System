# Concave Insights — Support Ticketing System User Flow

![User Flow Diagram](./user-flow.svg)

This document defines the end-to-end user flows across the three roles (**Member**, **Support Agent**, and **Support Head**) for the mobile-first support ticketing platform.

---

## 1. High-Level System Flow (All Roles)

```mermaid
flowchart TD
    Start([Open App / Mock Login]) --> RoleSelect{Select Role}

    RoleSelect -->|Panel Member| M_Home[My Tickets Screen<br/>Mobile-First]
    RoleSelect -->|Support Agent| A_Queue[Support Queue<br/>Filter & Search]
    RoleSelect -->|Support Head| H_Dash[Admin Dashboard<br/>KPIs & Escalation Alerts]

    %% Member Flow
    M_Home --> M_New[Tap '+ Raise Ticket']
    M_New --> M_Form[Select Category & Describe Issue]
    M_Form --> M_Auto[System Auto-Assigns:<br/>Ticket ID TKT-XXXX + Priority + TAT Due Time]
    M_Auto --> M_Home

    M_Home --> M_Detail[Open Ticket Thread]
    M_Detail -->|Reply| M_Reply[Send Message<br/>Resumes TAT if paused]
    M_Detail -->|Status is Resolved| M_Decision{Member Action}
    M_Decision -->|Confirm Resolution| M_Close[Status -> Closed]
    M_Decision -->|Within Window & Limit| M_Reopen[Enter Mandatory Reason -> Reopened]
    M_Reopen --> A_Queue

    %% Agent Flow
    A_Queue --> A_Filter[Filter: Status, Category, Priority, Overdue<br/>Search: Ticket ID or Member]
    A_Filter --> A_Pick[Open Ticket / Assign to Self]
    A_Pick --> A_Work[Status -> In Progress]
    A_Work --> A_Actions{Agent Action}
    A_Actions -->|Reply + Wait for Member| A_Pause[Post Reply & Pause TAT Clock]
    A_Actions -->|Change Priority| A_Prio[Select Priority + Mandatory Reason]
    A_Actions -->|Manual Escalate| A_Esc[Escalate + Mandatory Reason]
    A_Actions -->|Mark Resolved| A_Res[Status -> Resolved]

    %% TAT & Escalation Flow
    M_Auto --> TAT_Check{{Background / Request TAT Check}}
    TAT_Check -->|Now > Due Time & Not Resolved/Closed/Paused| Auto_Esc[Status -> Escalated<br/>Save Auto Reason + Alert Support Head]
    Auto_Esc --> H_Dash

    %% Support Head Flow
    H_Dash --> H_Alert[View Escalation Alert Banner]
    H_Alert --> A_Pick
    H_Dash --> H_Settings[TAT & Reopen Settings<br/>High/Med/Low Hours, Reopen Days & Max Count]
```

---

## 2. Screen-by-Screen Steps

### A. Panel Member (Mobile-First)
1. **Mock Login / Role Switcher**
   - Select a demo Panel Member (e.g., *Aarav Sharma*, *Priya Nair*) or switch roles.
2. **My Tickets (Home Screen)**
   - Shows summary pills (`Open`, `Action Needed / Resolved`, `Closed`).
   - Lists all member tickets with `TKT-XXXX`, category, status badge, priority badge, and last updated time.
   - Empty state when no tickets exist with a clear CTA to raise one.
3. **Raise a Ticket**
   - Pick Category: `Payment` | `Profile change` | `Survey issue` | `Eligibility` | `Other`.
   - System previews auto-assigned Priority (`Payment` / `Survey issue` → `High`, `Profile change` / `Eligibility` → `Medium`, `Other` → `Low`).
   - Enter subject & description (with client + server validation).
   - Submit → Redirects to ticket detail with generated `TKT-0042` ID and target resolution time.
4. **Ticket Thread & Actions**
   - View full conversation thread and status timeline.
   - Reply to agent (if ticket was paused waiting for member, replying automatically resumes the TAT clock).
   - When status is `Resolved`:
     - **Confirm & Close**: Marks ticket `Closed`.
     - **Reopen**: Allowed only if within admin `reopen_window_days` AND `reopen_count < max_reopen_count`. Requires a **mandatory reason**.

---

### B. Support Agent
1. **Support Queue**
   - Search bar: Search by `TKT-XXXX` or member name/email/phone.
   - Filter bar: `Status`, `Category`, `Priority`, `Overdue Only` toggle.
   - Overdue / near-TAT tickets are visually highlighted with countdown or overdue badge.
2. **Ticket Workspace**
   - **Pick / Assign**: Assign ticket to self or another agent (moves `Open` → `In Progress`).
   - **Reply Thread**: Send response to member; optional toggle **"Waiting for member (Pause TAT)"** when requesting screenshots/UPI proof.
   - **Change Priority**: Select new priority + **mandatory reason** (recalculates TAT due time).
   - **Escalate**: Manually escalate to Support Head + **mandatory reason**.
   - **Mark Resolved**: Sets status to `Resolved` and records `resolved_at`.

---

### C. Support Head (Admin)
1. **Executive Dashboard**
   - **In-App Escalation Alert Banner**: Unread alerts whenever any ticket breaches TAT or is manually escalated.
   - **KPI Cards**: `Open`, `Overdue`, `Escalated`, `Resolved Today`, `Average Resolution Time (hrs)`.
   - **Breakdown**: Tickets by Category (`Payment`, `Profile change`, `Survey issue`, `Eligibility`, `Other`).
2. **Queue & Override Access**
   - Can inspect any escalated ticket, reassign agents, reply, or resolve directly.
3. **Admin Settings**
   - Set TAT hours per priority (default: `High = 4h`, `Medium = 24h`, `Low = 48h`).
   - Set Reopen policy (`reopen_window_days = 7`, `max_reopen_count = 2`).
   - View Working Hours policy (`High` runs 24/7; `Medium`/`Low` run Mon–Sat 9 AM–8 PM IST).
