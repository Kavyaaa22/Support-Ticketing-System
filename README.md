# Concave Insights — Support Ticketing System

## 1. Project Overview
A mobile-first support ticketing platform built for Concave Insights panel members, support agents, and the Support Head. Every member query (payments, UPI issues, profile updates, survey links, and eligibility) is tracked with a unique `TKT-XXXX` ID, category-driven priority, and target resolution time (TAT). Tickets that miss their TAT automatically escalate with an in-app alert to the Support Head, and all reopens, priority changes, and escalations require a saved reason.

## 2. Tech Stack
- **Backend:** Python 3, FastAPI, Uvicorn, Pydantic
- **Database:** SQLite (`sqlite3` with foreign key enforcement)
- **Frontend:** Mobile-first HTML5, CSS3, and Vanilla ES6 JavaScript served directly by FastAPI
- **Testing:** `pytest` + FastAPI `TestClient`

