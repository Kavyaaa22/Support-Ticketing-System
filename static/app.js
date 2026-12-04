"use strict";

const state = {
  users: [],
  currentUser: null,
  meta: null,
  settings: null,
  savedReplies: [],
  notifications: [],
  activeTab: "home", // member: my-tickets | agent: queue | head: dashboard, queue, settings
  selectedTicketId: null,
  filters: {
    search: "",
    status: "",
    category: "",
    priority: "",
    overdueOnly: false,
  },
};

const appView = document.getElementById("appView");
const userSelect = document.getElementById("userSelect");
const roleNav = document.getElementById("roleNav");
const escalationBanner = document.getElementById("escalationBanner");
const alertBellBtn = document.getElementById("alertBellBtn");
const alertBadge = document.getElementById("alertBadge");
const toastEl = document.getElementById("toast");
const modalBackdrop = document.getElementById("modalBackdrop");
const modalTitle = document.getElementById("modalTitle");
const modalBody = document.getElementById("modalBody");
const modalCloseBtn = document.getElementById("modalCloseBtn");

function escapeHtml(value) {
  if (value === null || value === undefined) return "";
  return String(value)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

function showToast(message, isError = false) {
  toastEl.textContent = message;
  toastEl.classList.toggle("is-error", isError);
  toastEl.classList.remove("hidden");
  clearTimeout(showToast._timer);
  showToast._timer = setTimeout(() => {
    toastEl.classList.add("hidden");
  }, 3400);
}

async function api(url, options = {}) {
  const config = {
    headers: { "Content-Type": "application/json", ...(options.headers || {}) },
    ...options,
  };
  const response = await fetch(url, config);
  let data = {};
  try {
    data = await response.json();
  } catch {
    data = {};
  }
  if (!response.ok) {
    let msg = "Request failed";
    if (typeof data.detail === "string") {
      msg = data.detail;
    } else if (Array.isArray(data.detail) && data.detail.length > 0) {
      msg = data.detail.map((err) => err.msg || "Invalid input").join("; ");
    }
    throw new Error(msg);
  }
  return data;
}

function statusClass(status) {
  return "status-" + status.toLowerCase().replaceAll(" ", "-");
}

function prioClass(priority) {
  return "prio-" + priority.toLowerCase();
}

function formatDateTime(isoStr) {
  if (!isoStr) return "—";
  const d = new Date(isoStr);
  if (Number.isNaN(d.getTime())) return isoStr;
  return d.toLocaleString([], {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

function formatTatCountdown(ticket) {
  if (ticket.status === "Resolved" || ticket.status === "Closed") {
    return ticket.resolved_at ? `Resolved ${formatDateTime(ticket.resolved_at)}` : ticket.status;
  }
  if (ticket.is_waiting_for_member) {
    return "SLA paused (waiting on member)";
  }
  const diffMs = new Date(ticket.due_at).getTime() - Date.now();
  const absMins = Math.round(Math.abs(diffMs) / 60000);
  const hours = Math.floor(absMins / 60);
  const mins = absMins % 60;
  const label = hours > 0 ? `${hours}h ${mins}m` : `${mins}m`;
  return diffMs < 0 ? `Overdue by ${label}` : `TAT left: ${label}`;
}

function openModal(title, htmlContent) {
  modalTitle.textContent = title;
  modalBody.innerHTML = htmlContent;
  modalBackdrop.classList.remove("hidden");
}

function closeModal() {
  modalBackdrop.classList.add("hidden");
  modalBody.innerHTML = "";
}

modalCloseBtn.addEventListener("click", closeModal);
modalBackdrop.addEventListener("click", (e) => {
  if (e.target === modalBackdrop) closeModal();
});

function setLoading(label = "Loading...") {
  appView.innerHTML = `
    <div class="loading-box">
      <div class="spinner"></div>
      <p>${escapeHtml(label)}</p>
    </div>
  `;
}

function setErrorView(message, retryFn) {
  appView.innerHTML = `
    <div class="error-box stack">
      <strong>Something went wrong</strong>
      <p>${escapeHtml(message)}</p>
      <div><button id="retryBtn" class="btn btn-primary btn-sm" type="button">Retry</button></div>
    </div>
  `;
  document.getElementById("retryBtn").addEventListener("click", retryFn);
}

function populateUserSwitcher() {
  const roleLabel = {
    member: "Member",
    agent: "Support Agent",
    head: "Support Head (Admin)",
  };
  userSelect.innerHTML = state.users
    .map(
      (u) =>
        `<option value="${u.id}">${escapeHtml(u.name)} — ${escapeHtml(roleLabel[u.role] || u.role)}</option>`
    )
    .join("");
  if (state.currentUser) {
    userSelect.value = String(state.currentUser.id);
  }
}

function renderRoleNav() {
  const role = state.currentUser?.role;
  if (!role) return;

  let tabs = [];
  if (role === "member") {
    tabs = [{ id: "my-tickets", label: "My Tickets" }];
  } else if (role === "agent") {
    tabs = [{ id: "queue", label: "Support Queue" }];
  } else if (role === "head") {
    tabs = [
      { id: "dashboard", label: "Dashboard" },
      { id: "queue", label: "Support Queue" },
      { id: "settings", label: "TAT & Reopen Settings" },
    ];
  }

  roleNav.classList.remove("hidden");
  roleNav.innerHTML = tabs
    .map(
      (t) =>
        `<button type="button" class="nav-tab ${state.activeTab === t.id ? "active" : ""}" data-tab="${t.id}">${escapeHtml(t.label)}</button>`
    )
    .join("");

  roleNav.querySelectorAll(".nav-tab").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.activeTab = btn.dataset.tab;
      state.selectedTicketId = null;
      renderRoleNav();
      renderCurrentScreen();
    });
  });
}

async function refreshNotifications() {
  if (!state.currentUser || state.currentUser.role !== "head") {
    alertBellBtn.classList.add("hidden");
    escalationBanner.classList.add("hidden");
    return;
  }

  alertBellBtn.classList.remove("hidden");
  try {
    const data = await api(`/api/notifications?user_id=${state.currentUser.id}&unread_only=true`);
    state.notifications = data.notifications || [];
    if (state.notifications.length > 0) {
      alertBadge.textContent = String(state.notifications.length);
      alertBadge.classList.remove("hidden");
      escalationBanner.classList.remove("hidden");
      escalationBanner.innerHTML = `
        <div class="row-between" style="margin-bottom:0.4rem;">
          <strong style="color:#991b1b;">⚠ Escalation Alerts (${state.notifications.length} unread)</strong>
          <button id="markAllReadBtn" class="btn btn-secondary btn-sm" type="button">Dismiss All</button>
        </div>
        ${state.notifications
          .slice(0, 4)
          .map(
            (n) => `
          <div class="escalation-item">
            <div style="font-size:0.84rem;">
              <strong>${escapeHtml(n.title)}</strong>: ${escapeHtml(n.message)}
            </div>
            <div style="display:flex;gap:0.4rem;">
              <button class="btn btn-primary btn-sm view-alert-ticket" data-ticket-id="${n.ticket_id}" data-notif-id="${n.id}" type="button">Open Ticket</button>
              <button class="btn btn-secondary btn-sm dismiss-alert" data-notif-id="${n.id}" type="button">Mark Read</button>
            </div>
          </div>
        `
          )
          .join("")}
      `;

      document.getElementById("markAllReadBtn").addEventListener("click", async () => {
        await api(`/api/notifications/read-all?user_id=${state.currentUser.id}`, { method: "POST" });
        await refreshNotifications();
      });

      escalationBanner.querySelectorAll(".view-alert-ticket").forEach((btn) => {
        btn.addEventListener("click", async () => {
          const nid = btn.dataset.notifId;
          const tid = Number(btn.dataset.ticketId);
          await api(`/api/notifications/${nid}/read`, { method: "POST" });
          state.selectedTicketId = tid;
          await refreshNotifications();
          renderTicketDetail(tid);
        });
      });

      escalationBanner.querySelectorAll(".dismiss-alert").forEach((btn) => {
        btn.addEventListener("click", async () => {
          await api(`/api/notifications/${btn.dataset.notifId}/read`, { method: "POST" });
          await refreshNotifications();
        });
      });
    } else {
      alertBadge.classList.add("hidden");
      escalationBanner.classList.add("hidden");
    }
  } catch {
    // Keep UI resilient if notification polling fails transiently
  }
}

alertBellBtn.addEventListener("click", async () => {
  if (!state.currentUser) return;
  const data = await api(`/api/notifications?user_id=${state.currentUser.id}`);
  const items = data.notifications || [];
  openModal(
    "Escalation Alert History",
    items.length === 0
      ? `<div class="empty-box">No alerts recorded yet.</div>`
      : `<div class="stack">
          ${items
            .map(
              (n) => `
            <div class="card" style="padding:0.75rem;">
              <div class="row-between">
                <strong>${escapeHtml(n.title)}</strong>
                <span class="badge ${n.is_read ? "status-closed" : "status-escalated"}">${n.is_read ? "Read" : "Unread"}</span>
              </div>
              <p class="muted-text">${escapeHtml(n.message)}</p>
              <div class="row-between" style="margin-top:0.45rem;">
                <span class="muted-text">${formatDateTime(n.created_at)}</span>
                <button class="btn btn-primary btn-sm modal-open-ticket" data-tid="${n.ticket_id}" type="button">Inspect</button>
              </div>
            </div>`
            )
            .join("")}
        </div>`
  );
  modalBody.querySelectorAll(".modal-open-ticket").forEach((btn) => {
    btn.addEventListener("click", () => {
      closeModal();
      state.selectedTicketId = Number(btn.dataset.tid);
      renderTicketDetail(state.selectedTicketId);
    });
  });
});

async function renderCurrentScreen() {
  await refreshNotifications();
  if (state.selectedTicketId) {
    return renderTicketDetail(state.selectedTicketId);
  }
  const role = state.currentUser.role;
  if (role === "member") {
    return renderMemberHome();
  }
  if (state.activeTab === "dashboard" && role === "head") {
    return renderHeadDashboard();
  }
  if (state.activeTab === "settings" && role === "head") {
    return renderAdminSettings();
  }
  return renderSupportQueue();
}

function renderTicketCardHtml(t, showMember = true) {
  const overdueBadge = t.is_overdue
    ? `<span class="badge badge-overdue">OVERDUE</span>`
    : "";
  const pausedBadge = t.is_waiting_for_member
    ? `<span class="badge badge-paused">Waiting on Member</span>`
    : "";
  const agentName = t.assigned_agent ? t.assigned_agent.name : "Unassigned";
  const cardClasses = [
    "ticket-card",
    t.status === "Escalated" ? "is-escalated" : "",
    t.is_overdue ? "is-overdue" : "",
  ]
    .filter(Boolean)
    .join(" ");

  return `
    <article class="${cardClasses}" data-ticket-id="${t.id}" tabindex="0">
      <div class="row-between">
        <div class="badges">
          <span class="badge badge-code">${escapeHtml(t.ticket_code)}</span>
          <span class="badge ${statusClass(t.status)}">${escapeHtml(t.status)}</span>
          <span class="badge ${prioClass(t.priority)}">${escapeHtml(t.priority)}</span>
          <span class="badge badge-cat">${escapeHtml(t.category)}</span>
          ${overdueBadge}
          ${pausedBadge}
        </div>
        <span class="muted-text">${escapeHtml(formatTatCountdown(t))}</span>
      </div>
      <div class="ticket-subject">${escapeHtml(t.subject)}</div>
      <div class="ticket-meta">
        ${showMember && t.member ? `<span>Member: <strong>${escapeHtml(t.member.name)}</strong></span>` : ""}
        <span>Agent: <strong>${escapeHtml(agentName)}</strong></span>
        <span>Replies: ${t.message_count}</span>
        <span>Created: ${formatDateTime(t.created_at)}</span>
      </div>
    </article>
  `;
}

/* ==================== MEMBER SCREENS ==================== */
async function renderMemberHome() {
  setLoading("Loading your tickets...");
  try {
    const data = await api(`/api/tickets?member_id=${state.currentUser.id}`);
    const tickets = data.tickets || [];
    const activeCount = tickets.filter((t) =>
      ["Open", "In Progress", "Reopened", "Escalated"].includes(t.status)
    ).length;
    const resolvedCount = tickets.filter((t) => t.status === "Resolved").length;
    const closedCount = tickets.filter((t) => t.status === "Closed").length;

    appView.innerHTML = `
      <div class="stack">
        <div class="card row-between">
          <div>
            <h1 class="section-title">Hi, ${escapeHtml(state.currentUser.name)}</h1>
            <p class="muted-text">
              UPI: <strong>${escapeHtml(state.currentUser.upi_id || "Not set")}</strong>
              · City: <strong>${escapeHtml(state.currentUser.city || "—")}</strong>
            </p>
          </div>
          <button id="raiseTicketBtn" class="btn btn-primary" type="button">+ Raise a Ticket</button>
        </div>

        <div class="kpi-grid" style="grid-template-columns: repeat(3, 1fr);">
          <div class="kpi-card">
            <div class="kpi-label">Active</div>
            <div class="kpi-value">${activeCount}</div>
          </div>
          <div class="kpi-card">
            <div class="kpi-label">Needs Confirm</div>
            <div class="kpi-value kpi-warn">${resolvedCount}</div>
          </div>
          <div class="kpi-card">
            <div class="kpi-label">Closed</div>
            <div class="kpi-value kpi-ok">${closedCount}</div>
          </div>
        </div>

        <div class="row-between">
          <h2 class="section-title">My Tickets (${tickets.length})</h2>
        </div>

        ${
          tickets.length === 0
            ? `<div class="empty-box stack">
                <strong>No support tickets yet</strong>
                <p>Facing a UPI payout, profile update, survey link, or eligibility issue? Raise your first ticket.</p>
                <div><button id="emptyRaiseBtn" class="btn btn-primary" type="button">+ Raise a Ticket</button></div>
              </div>`
            : `<div class="stack">
                ${tickets.map((t) => renderTicketCardHtml(t, false)).join("")}
              </div>`
        }
      </div>
    `;

    document.getElementById("raiseTicketBtn").addEventListener("click", openRaiseTicketModal);
    const emptyBtn = document.getElementById("emptyRaiseBtn");
    if (emptyBtn) emptyBtn.addEventListener("click", openRaiseTicketModal);

    appView.querySelectorAll(".ticket-card").forEach((card) => {
      card.addEventListener("click", () => {
        state.selectedTicketId = Number(card.dataset.ticketId);
        renderTicketDetail(state.selectedTicketId);
      });
    });
  } catch (err) {
    setErrorView(err.message, renderMemberHome);
  }
}

function openRaiseTicketModal() {
  const categories = state.meta?.categories || [
    "Payment",
    "Profile change",
    "Survey issue",
    "Eligibility",
    "Other",
  ];
  const prioMap = state.meta?.category_default_priority || {
    Payment: "High",
    "Survey issue": "High",
    Eligibility: "Medium",
    "Profile change": "Medium",
    Other: "Low",
  };
  const tatHours = state.settings?.tat_hours || { High: 4, Medium: 24, Low: 48 };
  let selectedCat = categories[0];

  openModal(
    "Raise a Support Ticket",
    `
    <form id="raiseTicketForm" class="stack">
      <div class="form-group">
        <label class="form-label">Select Category</label>
        <div class="pill-group" id="categoryPills">
          ${categories
            .map(
              (c, idx) =>
                `<button type="button" class="pill-btn ${idx === 0 ? "active" : ""}" data-cat="${escapeHtml(c)}">${escapeHtml(c)}</button>`
            )
            .join("")}
        </div>
        <div id="autoPrioHint" class="muted-text" style="margin-top:0.35rem;"></div>
      </div>

      <div class="form-group">
        <label class="form-label" for="ticketSubject">Subject</label>
        <input id="ticketSubject" class="input" type="text" maxlength="160" placeholder="e.g., UPI payout not received for FMCG study" required />
      </div>

      <div class="form-group">
        <label class="form-label" for="ticketDescription">Describe your issue</label>
        <textarea id="ticketDescription" class="textarea" maxlength="3000" placeholder="Share survey name, UPI ID, or exact error you faced..." required></textarea>
      </div>

      <div id="raiseFormError" class="form-error hidden"></div>

      <div class="row-between">
        <button type="button" id="cancelRaiseBtn" class="btn btn-secondary">Cancel</button>
        <button type="submit" id="submitRaiseBtn" class="btn btn-primary">Submit Ticket</button>
      </div>
    </form>
  `
  );

  const hintEl = document.getElementById("autoPrioHint");
  const updateHint = () => {
    const prio = prioMap[selectedCat] || "Medium";
    const hrs = tatHours[prio] || 24;
    hintEl.innerHTML = `Auto-assigned priority: <span class="badge ${prioClass(prio)}">${prio}</span> · Target TAT: <strong>${hrs} hour(s)</strong>`;
  };
  updateHint();

  document.getElementById("cancelRaiseBtn").addEventListener("click", closeModal);
  document.querySelectorAll("#categoryPills .pill-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      selectedCat = btn.dataset.cat;
      document.querySelectorAll("#categoryPills .pill-btn").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      updateHint();
    });
  });

  document.getElementById("raiseTicketForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    const errEl = document.getElementById("raiseFormError");
    const submitBtn = document.getElementById("submitRaiseBtn");
    errEl.classList.add("hidden");

    const subject = document.getElementById("ticketSubject").value.trim();
    const description = document.getElementById("ticketDescription").value.trim();
    if (subject.length < 3 || description.length < 5) {
      errEl.textContent = "Please enter a clear subject (3+ chars) and description (5+ chars).";
      errEl.classList.remove("hidden");
      return;
    }

    submitBtn.disabled = true;
    submitBtn.textContent = "Submitting...";
    try {
      const created = await api("/api/tickets", {
        method: "POST",
        body: JSON.stringify({
          member_id: state.currentUser.id,
          category: selectedCat,
          subject,
          description,
        }),
      });
      closeModal();
      showToast(`Ticket ${created.ticket_code} raised (${created.priority} priority)`);
      state.selectedTicketId = created.id;
      renderTicketDetail(created.id);
    } catch (err) {
      errEl.textContent = err.message;
      errEl.classList.remove("hidden");
      submitBtn.disabled = false;
      submitBtn.textContent = "Submit Ticket";
    }
  });
}

/* ==================== SUPPORT QUEUE SCREEN ==================== */
async function renderSupportQueue() {
  setLoading("Loading support queue...");
  try {
    const params = new URLSearchParams();
    if (state.filters.status) params.set("status", state.filters.status);
    if (state.filters.category) params.set("category", state.filters.category);
    if (state.filters.priority) params.set("priority", state.filters.priority);
    if (state.filters.overdueOnly) params.set("overdue", "true");
    if (state.filters.search.trim()) params.set("search", state.filters.search.trim());

    const data = await api(`/api/tickets?${params.toString()}`);
    const tickets = data.tickets || [];
    const statuses = state.meta?.statuses || [];
    const categories = state.meta?.categories || [];
    const priorities = state.meta?.priorities || [];

    appView.innerHTML = `
      <div class="stack">
        <div class="card stack">
          <div class="row-between">
            <div>
              <h1 class="section-title">Support Queue (${tickets.length})</h1>
              <p class="muted-text">Escalated &amp; nearest-TAT tickets appear first</p>
            </div>
            <button id="resetFiltersBtn" class="btn btn-secondary btn-sm" type="button">Reset Filters</button>
          </div>

          <div class="filters-bar">
            <input id="searchInput" class="input" type="search" value="${escapeHtml(state.filters.search)}" placeholder="Search TKT-0001, member name, email, or phone..." />
            <select id="statusFilter" class="select">
              <option value="">All Statuses</option>
              ${statuses.map((s) => `<option value="${s}" ${state.filters.status === s ? "selected" : ""}>${s}</option>`).join("")}
            </select>
            <select id="categoryFilter" class="select">
              <option value="">All Categories</option>
              ${categories.map((c) => `<option value="${c}" ${state.filters.category === c ? "selected" : ""}>${c}</option>`).join("")}
            </select>
            <select id="priorityFilter" class="select">
              <option value="">All Priorities</option>
              ${priorities.map((p) => `<option value="${p}" ${state.filters.priority === p ? "selected" : ""}>${p}</option>`).join("")}
            </select>
            <label class="checkbox-row">
              <input id="overdueFilter" type="checkbox" ${state.filters.overdueOnly ? "checked" : ""} />
              <span>Overdue only</span>
            </label>
          </div>
        </div>

        ${
          tickets.length === 0
            ? `<div class="empty-box stack">
                <strong>No tickets match your current filters</strong>
                <p>Try clearing search keywords or switching status filters.</p>
              </div>`
            : `<div class="stack">
                ${tickets.map((t) => renderTicketCardHtml(t, true)).join("")}
              </div>`
        }
      </div>
    `;

    const applyFilterChange = () => {
      state.filters.search = document.getElementById("searchInput").value;
      state.filters.status = document.getElementById("statusFilter").value;
      state.filters.category = document.getElementById("categoryFilter").value;
      state.filters.priority = document.getElementById("priorityFilter").value;
      state.filters.overdueOnly = document.getElementById("overdueFilter").checked;
      renderSupportQueue();
    };

    document.getElementById("statusFilter").addEventListener("change", applyFilterChange);
    document.getElementById("categoryFilter").addEventListener("change", applyFilterChange);
    document.getElementById("priorityFilter").addEventListener("change", applyFilterChange);
    document.getElementById("overdueFilter").addEventListener("change", applyFilterChange);

    let searchTimer;
    document.getElementById("searchInput").addEventListener("input", () => {
      clearTimeout(searchTimer);
      searchTimer = setTimeout(applyFilterChange, 300);
    });

    document.getElementById("resetFiltersBtn").addEventListener("click", () => {
      state.filters = { search: "", status: "", category: "", priority: "", overdueOnly: false };
      renderSupportQueue();
    });

    appView.querySelectorAll(".ticket-card").forEach((card) => {
      card.addEventListener("click", () => {
        state.selectedTicketId = Number(card.dataset.ticketId);
        renderTicketDetail(state.selectedTicketId);
      });
    });
  } catch (err) {
    setErrorView(err.message, renderSupportQueue);
  }
}

/* ==================== TICKET DETAIL & THREAD ==================== */
async function renderTicketDetail(ticketId) {
  setLoading("Loading ticket details...");
  try {
    const role = state.currentUser.role;
    const t = await api(`/api/tickets/${ticketId}?viewer_role=${role}`);
    const isStaff = role === "agent" || role === "head";
    const staffUsers = state.users.filter((u) => u.role === "agent" || u.role === "head");

    appView.innerHTML = `
      <div class="stack">
        <div>
          <button id="backBtn" class="btn btn-secondary btn-sm" type="button">&larr; Back</button>
        </div>

        <div class="card stack">
          <div class="row-between">
            <div class="badges">
              <span class="badge badge-code">${escapeHtml(t.ticket_code)}</span>
              <span class="badge ${statusClass(t.status)}">${escapeHtml(t.status)}</span>
              <span class="badge ${prioClass(t.priority)}">${escapeHtml(t.priority)}</span>
              <span class="badge badge-cat">${escapeHtml(t.category)}</span>
              ${t.is_overdue ? `<span class="badge badge-overdue">OVERDUE</span>` : ""}
              ${t.is_waiting_for_member ? `<span class="badge badge-paused">TAT Paused (Waiting on Member)</span>` : ""}
            </div>
            <span class="muted-text"><strong>${escapeHtml(formatTatCountdown(t))}</strong> · Due ${formatDateTime(t.due_at)}</span>
          </div>

          <h1 class="section-title">${escapeHtml(t.subject)}</h1>
          <p style="margin:0;white-space:pre-wrap;">${escapeHtml(t.description)}</p>

          <div class="ticket-meta">
            <span>Member: <strong>${escapeHtml(t.member?.name)}</strong> (${escapeHtml(t.member?.email)})</span>
            ${t.member?.upi_id ? `<span>UPI: <strong>${escapeHtml(t.member.upi_id)}</strong></span>` : ""}
            ${t.member?.last_survey_completed_at ? `<span>Last Survey: ${formatDateTime(t.member.last_survey_completed_at)}</span>` : ""}
            <span>Assigned: <strong>${escapeHtml(t.assigned_agent?.name || "Unassigned")}</strong></span>
            <span>Reopens: ${t.reopen_count}</span>
          </div>

          ${
            t.escalation_reason
              ? `<div class="form-error"><strong>Escalation Reason:</strong> ${escapeHtml(t.escalation_reason)}</div>`
              : ""
          }

          ${
            t.internal_tickets && t.internal_tickets.length > 0
              ? `<div class="card" style="background:#f8fafc;padding:0.75rem;">
                  <strong style="font-size:0.84rem;">Linked Internal Team Updates</strong>
                  <div class="stack" style="margin-top:0.4rem;gap:0.4rem;">
                    ${t.internal_tickets
                      .map(
                        (it) => `
                      <div class="row-between" style="font-size:0.82rem;">
                        <span><span class="badge badge-code">${escapeHtml(it.internal_code)}</span> <strong>${escapeHtml(it.target_team)}</strong>: ${escapeHtml(it.summary)}</span>
                        <span style="display:flex;gap:0.4rem;align-items:center;">
                          <span class="badge ${it.status === "Done" ? "status-resolved" : "status-open"}">${escapeHtml(it.status)}</span>
                          ${
                            isStaff && it.status === "Open"
                              ? `<button class="btn btn-success btn-sm complete-internal-btn" data-iid="${it.id}" type="button">Mark Done</button>`
                              : ""
                          }
                        </span>
                      </div>`
                      )
                      .join("")}
                  </div>
                </div>`
              : ""
          }
        </div>

        <div class="detail-grid">
          <!-- Conversation Thread -->
          <div class="card stack">
            <h2 class="section-title">Conversation Thread (${t.messages.length})</h2>
            ${
              t.messages.length === 0
                ? `<div class="empty-box">No replies yet.</div>`
                : `<div class="thread-list">
                    ${t.messages
                      .map((m) => {
                        const cls = m.is_internal_note
                          ? "internal-note"
                          : m.sender_role === "member"
                          ? "from-member"
                          : "from-staff";
                        return `
                          <div class="msg-bubble ${cls}">
                            <div class="msg-head">
                              <strong>${escapeHtml(m.sender_name)} (${escapeHtml(m.sender_role)})${m.is_internal_note ? " · Internal Note" : ""}</strong>
                              <span>${formatDateTime(m.created_at)}</span>
                            </div>
                            <div class="msg-body">${escapeHtml(m.message)}</div>
                          </div>
                        `;
                      })
                      .join("")}
                  </div>`
            }

            ${
              t.status !== "Closed"
                ? `<form id="replyForm" class="stack" style="border-top:1px solid var(--border);padding-top:0.85rem;">
                    <div class="row-between">
                      <label class="form-label" for="replyText">Post a Reply</label>
                      ${
                        isStaff && state.savedReplies.length > 0
                          ? `<select id="savedReplySelect" class="select" style="max-width:240px;font-size:0.8rem;">
                              <option value="">Insert saved reply...</option>
                              ${state.savedReplies
                                .map((sr) => `<option value="${sr.id}">${escapeHtml(sr.title)} (${escapeHtml(sr.category)})</option>`)
                                .join("")}
                            </select>`
                          : ""
                      }
                    </div>
                    <textarea id="replyText" class="textarea" placeholder="Write your message..." required></textarea>
                    ${
                      isStaff
                        ? `<div style="display:flex;flex-wrap:wrap;gap:1rem;">
                            <label class="checkbox-row">
                              <input id="waitForMemberChk" type="checkbox" />
                              <span>Waiting on member (pause TAT clock)</span>
                            </label>
                            <label class="checkbox-row">
                              <input id="internalNoteChk" type="checkbox" />
                              <span>Internal staff note only</span>
                            </label>
                          </div>`
                        : t.is_waiting_for_member
                        ? `<p class="muted-text" style="color:var(--purple);">Replying will automatically resume the SLA clock.</p>`
                        : ""
                    }
                    <div id="replyError" class="form-error hidden"></div>
                    <div>
                      <button id="sendReplyBtn" class="btn btn-primary" type="submit">Send Reply</button>
                    </div>
                  </form>`
                : `<div class="muted-text">This ticket is Closed and no longer accepts replies.</div>`
            }
          </div>

          <!-- Actions & Audit Column -->
          <div class="stack">
            ${
              role === "member" && t.status === "Resolved"
                ? `<div class="card stack">
                    <h2 class="section-title">Resolution Review</h2>
                    <p class="muted-text">Support marked this issue resolved. Please confirm if fixed or reopen with a reason.</p>
                    <button id="confirmCloseBtn" class="btn btn-success" type="button">Confirm &amp; Close Ticket</button>
                    ${
                      t.can_reopen
                        ? `<form id="reopenForm" class="stack" style="border-top:1px solid var(--border);padding-top:0.75rem;">
                            <label class="form-label" for="reopenReason">Reopen Reason (Required)</label>
                            <input id="reopenReason" class="input" type="text" placeholder="Explain why the issue persists..." required />
                            <div id="reopenError" class="form-error hidden"></div>
                            <button class="btn btn-warning" type="submit">Reopen Ticket</button>
                          </form>`
                        : `<div class="form-error">${escapeHtml(t.reopen_blocked_reason || "Cannot reopen this ticket.")}</div>`
                    }
                  </div>`
                : ""
            }

            ${
              isStaff
                ? `<div class="card stack">
                    <h2 class="section-title">Agent Controls</h2>

                    ${
                      t.status !== "Closed" && t.status !== "Resolved"
                        ? `<div class="form-group">
                            <label class="form-label" for="assignSelect">Assign Agent</label>
                            <div style="display:flex;gap:0.45rem;">
                              <select id="assignSelect" class="select">
                                ${staffUsers
                                  .map(
                                    (u) =>
                                      `<option value="${u.id}" ${t.assigned_agent_id === u.id ? "selected" : ""}>${escapeHtml(u.name)}</option>`
                                  )
                                  .join("")}
                              </select>
                              <button id="assignBtn" class="btn btn-secondary btn-sm" type="button">Assign</button>
                            </div>
                          </div>`
                        : ""
                    }

                    ${
                      t.status !== "Closed" && t.status !== "Resolved"
                        ? `<form id="resolveForm" class="stack" style="border-top:1px solid var(--border);padding-top:0.7rem;">
                            <label class="form-label" for="resolveNote">Mark Resolved</label>
                            <input id="resolveNote" class="input" type="text" placeholder="Optional final note to member..." />
                            <button class="btn btn-success" type="submit">Mark Resolved</button>
                          </form>`
                        : ""
                    }

                    ${
                      t.status !== "Closed"
                        ? `<form id="priorityForm" class="stack" style="border-top:1px solid var(--border);padding-top:0.7rem;">
                            <label class="form-label">Change Priority (Reason Required)</label>
                            <select id="newPrioritySelect" class="select">
                              ${["High", "Medium", "Low"]
                                .map((p) => `<option value="${p}" ${t.priority === p ? "selected" : ""}>${p}</option>`)
                                .join("")}
                            </select>
                            <input id="priorityReason" class="input" type="text" placeholder="Reason for changing priority..." required />
                            <div id="priorityError" class="form-error hidden"></div>
                            <button class="btn btn-secondary" type="submit">Update Priority</button>
                          </form>`
                        : ""
                    }

                    ${
                      !["Resolved", "Closed", "Escalated"].includes(t.status)
                        ? `<form id="escalateForm" class="stack" style="border-top:1px solid var(--border);padding-top:0.7rem;">
                            <label class="form-label" for="escalateReason">Manual Escalate (Reason Required)</label>
                            <input id="escalateReason" class="input" type="text" placeholder="Why does Support Head need to see this?" required />
                            <div id="escalateError" class="form-error hidden"></div>
                            <button class="btn btn-danger" type="submit">Escalate to Support Head</button>
                          </form>`
                        : ""
                    }

                    <form id="internalTicketForm" class="stack" style="border-top:1px solid var(--border);padding-top:0.7rem;">
                      <label class="form-label">Raise Linked Internal Ticket</label>
                      <select id="internalTeamSelect" class="select">
                        <option value="Rewards">Rewards Team</option>
                        <option value="Tech">Tech Team</option>
                        <option value="Operations">Operations Team</option>
                      </select>
                      <input id="internalSummary" class="input" type="text" placeholder="Summary for internal team..." required />
                      <div id="internalError" class="form-error hidden"></div>
                      <button class="btn btn-secondary btn-sm" type="submit">Create Internal Ticket</button>
                    </form>
                  </div>`
                : ""
            }

            <div class="card stack">
              <h2 class="section-title">History Log</h2>
              <div class="stack" style="gap:0.4rem;">
                ${t.audit_logs
                  .map(
                    (a) => `
                  <div class="audit-item">
                    <div>
                      <strong>${escapeHtml(a.action.replaceAll("_", " "))}</strong>
                      ${a.actor_name ? `by ${escapeHtml(a.actor_name)}` : "by System"}
                      <span class="muted-text">· ${formatDateTime(a.created_at)}</span>
                    </div>
                    ${
                      a.old_value || a.new_value
                        ? `<div class="muted-text">${escapeHtml(a.old_value || "—")} &rarr; ${escapeHtml(a.new_value || "—")}</div>`
                        : ""
                    }
                    ${a.reason ? `<div class="audit-reason">${escapeHtml(a.reason)}</div>` : ""}
                  </div>
                `
                  )
                  .join("")}
              </div>
            </div>
          </div>
        </div>
      </div>
    `;

    document.getElementById("backBtn").addEventListener("click", () => {
      state.selectedTicketId = null;
      renderCurrentScreen();
    });

    const srSelect = document.getElementById("savedReplySelect");
    if (srSelect) {
      srSelect.addEventListener("change", () => {
        const chosen = state.savedReplies.find((r) => String(r.id) === srSelect.value);
        if (chosen) {
          document.getElementById("replyText").value = chosen.body;
        }
      });
    }

    const replyForm = document.getElementById("replyForm");
    if (replyForm) {
      replyForm.addEventListener("submit", async (e) => {
        e.preventDefault();
        const errEl = document.getElementById("replyError");
        errEl.classList.add("hidden");
        const message = document.getElementById("replyText").value.trim();
        if (!message) {
          errEl.textContent = "Message cannot be empty.";
          errEl.classList.remove("hidden");
          return;
        }
        try {
          await api(`/api/tickets/${ticketId}/reply`, {
            method: "POST",
            body: JSON.stringify({
              sender_id: state.currentUser.id,
              message,
              wait_for_member: document.getElementById("waitForMemberChk")?.checked || false,
              is_internal_note: document.getElementById("internalNoteChk")?.checked || false,
            }),
          });
          showToast("Reply posted");
          await refreshNotifications();
          renderTicketDetail(ticketId);
        } catch (err) {
          errEl.textContent = err.message;
          errEl.classList.remove("hidden");
        }
      });
    }

    const confirmCloseBtn = document.getElementById("confirmCloseBtn");
    if (confirmCloseBtn) {
      confirmCloseBtn.addEventListener("click", async () => {
        try {
          await api(`/api/tickets/${ticketId}/confirm-close`, {
            method: "POST",
            body: JSON.stringify({ member_id: state.currentUser.id }),
          });
          showToast("Ticket confirmed and closed");
          renderTicketDetail(ticketId);
        } catch (err) {
          showToast(err.message, true);
        }
      });
    }

    const reopenForm = document.getElementById("reopenForm");
    if (reopenForm) {
      reopenForm.addEventListener("submit", async (e) => {
        e.preventDefault();
        const errEl = document.getElementById("reopenError");
        errEl.classList.add("hidden");
        try {
          await api(`/api/tickets/${ticketId}/reopen`, {
            method: "POST",
            body: JSON.stringify({
              member_id: state.currentUser.id,
              reason: document.getElementById("reopenReason").value,
            }),
          });
          showToast("Ticket reopened and returned to queue");
          renderTicketDetail(ticketId);
        } catch (err) {
          errEl.textContent = err.message;
          errEl.classList.remove("hidden");
        }
      });
    }

    const assignBtn = document.getElementById("assignBtn");
    if (assignBtn) {
      assignBtn.addEventListener("click", async () => {
        try {
          await api(`/api/tickets/${ticketId}/assign`, {
            method: "POST",
            body: JSON.stringify({
              actor_id: state.currentUser.id,
              agent_id: Number(document.getElementById("assignSelect").value),
            }),
          });
          showToast("Ticket assigned");
          renderTicketDetail(ticketId);
        } catch (err) {
          showToast(err.message, true);
        }
      });
    }

    const resolveForm = document.getElementById("resolveForm");
    if (resolveForm) {
      resolveForm.addEventListener("submit", async (e) => {
        e.preventDefault();
        try {
          await api(`/api/tickets/${ticketId}/resolve`, {
            method: "POST",
            body: JSON.stringify({
              actor_id: state.currentUser.id,
              resolution_note: document.getElementById("resolveNote").value.trim() || null,
            }),
          });
          showToast("Ticket marked Resolved");
          renderTicketDetail(ticketId);
        } catch (err) {
          showToast(err.message, true);
        }
      });
    }

    const priorityForm = document.getElementById("priorityForm");
    if (priorityForm) {
      priorityForm.addEventListener("submit", async (e) => {
        e.preventDefault();
        const errEl = document.getElementById("priorityError");
        errEl.classList.add("hidden");
        try {
          await api(`/api/tickets/${ticketId}/priority`, {
            method: "PATCH",
            body: JSON.stringify({
              actor_id: state.currentUser.id,
              priority: document.getElementById("newPrioritySelect").value,
              reason: document.getElementById("priorityReason").value,
            }),
          });
          showToast("Priority updated");
          await refreshNotifications();
          renderTicketDetail(ticketId);
        } catch (err) {
          errEl.textContent = err.message;
          errEl.classList.remove("hidden");
        }
      });
    }

    const escalateForm = document.getElementById("escalateForm");
    if (escalateForm) {
      escalateForm.addEventListener("submit", async (e) => {
        e.preventDefault();
        const errEl = document.getElementById("escalateError");
        errEl.classList.add("hidden");
        try {
          await api(`/api/tickets/${ticketId}/escalate`, {
            method: "POST",
            body: JSON.stringify({
              actor_id: state.currentUser.id,
              reason: document.getElementById("escalateReason").value,
            }),
          });
          showToast("Ticket escalated to Support Head");
          await refreshNotifications();
          renderTicketDetail(ticketId);
        } catch (err) {
          errEl.textContent = err.message;
          errEl.classList.remove("hidden");
        }
      });
    }

    const internalForm = document.getElementById("internalTicketForm");
    if (internalForm) {
      internalForm.addEventListener("submit", async (e) => {
        e.preventDefault();
        const errEl = document.getElementById("internalError");
        errEl.classList.add("hidden");
        try {
          await api(`/api/tickets/${ticketId}/internal-tickets`, {
            method: "POST",
            body: JSON.stringify({
              actor_id: state.currentUser.id,
              target_team: document.getElementById("internalTeamSelect").value,
              summary: document.getElementById("internalSummary").value,
            }),
          });
          showToast("Internal ticket created");
          renderTicketDetail(ticketId);
        } catch (err) {
          errEl.textContent = err.message;
          errEl.classList.remove("hidden");
        }
      });
    }

    appView.querySelectorAll(".complete-internal-btn").forEach((btn) => {
      btn.addEventListener("click", async () => {
        try {
          await api(`/api/internal-tickets/${btn.dataset.iid}/complete`, {
            method: "POST",
            body: JSON.stringify({ actor_id: state.currentUser.id }),
          });
          showToast("Internal ticket marked Done");
          renderTicketDetail(ticketId);
        } catch (err) {
          showToast(err.message, true);
        }
      });
    });
  } catch (err) {
    setErrorView(err.message, () => renderTicketDetail(ticketId));
  }
}

/* ==================== SUPPORT HEAD DASHBOARD & SETTINGS ==================== */
async function renderHeadDashboard() {
  setLoading("Loading Support Head dashboard...");
  try {
    const [dash, escalated] = await Promise.all([
      api("/api/dashboard"),
      api("/api/tickets?status=Escalated"),
    ]);

    const catEntries = Object.entries(dash.tickets_by_category || {});
    const maxCat = Math.max(1, ...catEntries.map(([, v]) => v));
    const escalatedList = escalated.tickets || [];

    appView.innerHTML = `
      <div class="stack">
        <div class="kpi-grid">
          <div class="kpi-card">
            <div class="kpi-label">Open Backlog</div>
            <div class="kpi-value">${dash.open_count}</div>
          </div>
          <div class="kpi-card">
            <div class="kpi-label">Overdue</div>
            <div class="kpi-value kpi-warn">${dash.overdue_count}</div>
          </div>
          <div class="kpi-card">
            <div class="kpi-label">Escalated</div>
            <div class="kpi-value kpi-danger">${dash.escalated_count}</div>
          </div>
          <div class="kpi-card">
            <div class="kpi-label">Resolved Today</div>
            <div class="kpi-value kpi-ok">${dash.resolved_today_count}</div>
          </div>
          <div class="kpi-card">
            <div class="kpi-label">Avg Resolution</div>
            <div class="kpi-value">${dash.avg_resolution_hours}h</div>
          </div>
        </div>

        <div class="detail-grid">
          <div class="card stack">
            <div class="row-between">
              <h2 class="section-title">Escalated Tickets (${escalatedList.length})</h2>
              <button id="goQueueBtn" class="btn btn-secondary btn-sm" type="button">Full Queue</button>
            </div>
            ${
              escalatedList.length === 0
                ? `<div class="empty-box">No active escalations right now.</div>`
                : `<div class="stack">${escalatedList.map((t) => renderTicketCardHtml(t, true)).join("")}</div>`
            }
          </div>

          <div class="stack">
            <div class="card stack">
              <h2 class="section-title">Tickets by Category</h2>
              <div class="stack" style="gap:0.55rem;">
                ${catEntries
                  .map(
                    ([cat, count]) => `
                  <div class="bar-row">
                    <span>${escapeHtml(cat)}</span>
                    <div class="bar-track"><div class="bar-fill" style="width:${Math.round((count / maxCat) * 100)}%"></div></div>
                    <strong style="text-align:right;">${count}</strong>
                  </div>`
                  )
                  .join("")}
              </div>
            </div>

            <div class="card stack">
              <h2 class="section-title">Status Breakdown</h2>
              <div class="badges">
                ${Object.entries(dash.status_breakdown || {})
                  .map(
                    ([st, cnt]) =>
                      `<span class="badge ${statusClass(st)}">${escapeHtml(st)}: ${cnt}</span>`
                  )
                  .join("")}
              </div>
            </div>
          </div>
        </div>
      </div>
    `;

    document.getElementById("goQueueBtn").addEventListener("click", () => {
      state.activeTab = "queue";
      renderRoleNav();
      renderSupportQueue();
    });

    appView.querySelectorAll(".ticket-card").forEach((card) => {
      card.addEventListener("click", () => {
        state.selectedTicketId = Number(card.dataset.ticketId);
        renderTicketDetail(state.selectedTicketId);
      });
    });
  } catch (err) {
    setErrorView(err.message, renderHeadDashboard);
  }
}

async function renderAdminSettings() {
  setLoading("Loading TAT & Reopen Settings...");
  try {
    const settings = await api("/api/settings");
    state.settings = settings;

    appView.innerHTML = `
      <form id="settingsForm" class="card stack" style="max-width:640px;">
        <div>
          <h1 class="section-title">TAT &amp; Reopen Settings</h1>
          <p class="muted-text">Configure target turnaround times and member reopen limits.</p>
        </div>

        <div class="kpi-grid" style="grid-template-columns: repeat(3, 1fr);">
          <div class="form-group">
            <label class="form-label" for="tatHigh">High TAT (hrs)</label>
            <input id="tatHigh" class="input" type="number" min="1" max="720" value="${settings.tat_hours.High}" required />
          </div>
          <div class="form-group">
            <label class="form-label" for="tatMedium">Medium TAT (hrs)</label>
            <input id="tatMedium" class="input" type="number" min="1" max="720" value="${settings.tat_hours.Medium}" required />
          </div>
          <div class="form-group">
            <label class="form-label" for="tatLow">Low TAT (hrs)</label>
            <input id="tatLow" class="input" type="number" min="1" max="720" value="${settings.tat_hours.Low}" required />
          </div>
        </div>

        <div class="kpi-grid" style="grid-template-columns: repeat(3, 1fr);">
          <div class="form-group">
            <label class="form-label" for="reopenDays">Reopen Window (days)</label>
            <input id="reopenDays" class="input" type="number" min="0" max="90" value="${settings.reopen_window_days}" required />
          </div>
          <div class="form-group">
            <label class="form-label" for="maxReopens">Max Reopens</label>
            <input id="maxReopens" class="input" type="number" min="0" max="20" value="${settings.max_reopen_count}" required />
          </div>
          <div class="form-group">
            <label class="form-label" for="autoCloseDays">Auto-Close (days)</label>
            <input id="autoCloseDays" class="input" type="number" min="1" max="90" value="${settings.auto_close_days}" required />
          </div>
        </div>

        <div class="card" style="background:#f8fafc;padding:0.75rem;">
          <strong style="font-size:0.84rem;">Active Working Hours Policy</strong>
          <p class="muted-text">
            High priority runs <strong>24/7</strong> (15-day study cycle SLA). Medium &amp; Low run <strong>Mon–Sat, 09:00–20:00 IST</strong>.
            TAT pauses automatically while waiting for member response.
          </p>
        </div>

        <div id="settingsError" class="form-error hidden"></div>
        <div>
          <button class="btn btn-primary" type="submit">Save Settings</button>
        </div>
      </form>
    `;

    document.getElementById("settingsForm").addEventListener("submit", async (e) => {
      e.preventDefault();
      const errEl = document.getElementById("settingsError");
      errEl.classList.add("hidden");
      try {
        const updated = await api("/api/settings", {
          method: "PUT",
          body: JSON.stringify({
            actor_id: state.currentUser.id,
            tat_hours: {
              High: Number(document.getElementById("tatHigh").value),
              Medium: Number(document.getElementById("tatMedium").value),
              Low: Number(document.getElementById("tatLow").value),
            },
            reopen_window_days: Number(document.getElementById("reopenDays").value),
            max_reopen_count: Number(document.getElementById("maxReopens").value),
            auto_close_days: Number(document.getElementById("autoCloseDays").value),
          }),
        });
        state.settings = updated;
        showToast("Settings saved successfully");
      } catch (err) {
        errEl.textContent = err.message;
        errEl.classList.remove("hidden");
      }
    });
  } catch (err) {
    setErrorView(err.message, renderAdminSettings);
  }
}

/* ==================== BOOTSTRAP ==================== */
userSelect.addEventListener("change", () => {
  const chosen = state.users.find((u) => String(u.id) === userSelect.value);
  if (!chosen) return;
  state.currentUser = chosen;
  state.selectedTicketId = null;
  state.activeTab =
    chosen.role === "member" ? "my-tickets" : chosen.role === "head" ? "dashboard" : "queue";
  renderRoleNav();
  renderCurrentScreen();
});

async function bootstrap() {
  try {
    const [usersData, metaData, settingsData, repliesData] = await Promise.all([
      api("/api/users"),
      api("/api/meta"),
      api("/api/settings"),
      api("/api/saved-replies"),
    ]);
    state.users = usersData.users || [];
    state.meta = metaData;
    state.settings = settingsData;
    state.savedReplies = repliesData.saved_replies || [];

    if (state.users.length === 0) {
      throw new Error("No demo users found in database.");
    }
    state.currentUser = state.users[0];
    state.activeTab =
      state.currentUser.role === "member"
        ? "my-tickets"
        : state.currentUser.role === "head"
        ? "dashboard"
        : "queue";
    populateUserSwitcher();
    renderRoleNav();
    await renderCurrentScreen();
  } catch (err) {
    setErrorView(err.message, bootstrap);
  }
}

bootstrap();
