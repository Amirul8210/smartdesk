const state = {
  token: localStorage.getItem("smartdesk_token") || "",
  user: null,
  selectedCustomerTicketId: null,
  selectedAgentTicketId: null,
};

const pages = ["auth", "customer", "agent", "dashboard"];

function showAlert(message, type = "error") {
  const box = document.getElementById("alert-box");
  box.textContent = message;
  box.className = `alert ${type === "success" ? "alert-success" : "alert-error"}`;
}

function clearAlert() {
  const box = document.getElementById("alert-box");
  box.textContent = "";
  box.className = "alert hidden";
}

function formatApiError(data, fallback) {
  if (!data || !data.detail) return fallback;
  if (typeof data.detail === "string") return data.detail;
  if (Array.isArray(data.detail)) {
    return data.detail.map((d) => d.msg || JSON.stringify(d)).join("; ");
  }
  return fallback;
}

async function api(path, options = {}) {
  const headers = { ...(options.headers || {}) };
  if (state.token) {
    headers.Authorization = `Bearer ${state.token}`;
  }
  const response = await fetch(path, { ...options, headers });
  const isJson = (response.headers.get("content-type") || "").includes("application/json");
  const data = isJson ? await response.json() : null;
  if (!response.ok) {
    if (response.status === 401 && state.token) {
      logout(false);
    }
    throw new Error(formatApiError(data, `Request failed (${response.status})`));
  }
  return data;
}

function isStaff() {
  return state.user && (state.user.role === "agent" || state.user.role === "admin");
}

function showPage(name) {
  clearAlert();
  if (!state.user && name !== "auth") {
    name = "auth";
  }
  if ((name === "agent" || name === "dashboard") && !isStaff()) {
    name = "customer";
  }

  for (const p of pages) {
    document.getElementById(`page-${p}`).classList.toggle("hidden", p !== name);
  }
  document.querySelectorAll(".nav-btn").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.page === name);
  });

  if (name === "customer") loadCustomerTickets();
  if (name === "agent") loadAgentTickets();
  if (name === "dashboard") loadDashboard();
}

function updateNav() {
  const loggedIn = Boolean(state.user);
  document.getElementById("nav-links").classList.toggle("hidden", !loggedIn);
  document.getElementById("user-bar").classList.toggle("hidden", !loggedIn);

  document.querySelectorAll(".agent-only").forEach((el) => {
    el.classList.toggle("hidden", !isStaff());
  });

  if (loggedIn) {
    document.getElementById("user-badge").textContent = `${state.user.email} (${state.user.role})`;
  } else {
    document.getElementById("user-badge").textContent = "";
  }
}

function logout(showMsg = true) {
  state.token = "";
  state.user = null;
  state.selectedCustomerTicketId = null;
  state.selectedAgentTicketId = null;
  localStorage.removeItem("smartdesk_token");
  updateNav();
  showPage("auth");
  if (showMsg) showAlert("Signed out.", "success");
}

function makeBadge(text, extraClass = "") {
  const span = document.createElement("span");
  span.className = `badge ${extraClass}`.trim();
  span.textContent = text;
  return span;
}

function renderMetaRow(container, ticket) {
  container.replaceChildren();
  container.appendChild(makeBadge(`#${ticket.id}`));
  container.appendChild(makeBadge(ticket.status));
  container.appendChild(makeBadge(ticket.priority, `badge-${ticket.priority}`));
  container.appendChild(makeBadge(ticket.category));
  const due = document.createElement("span");
  due.textContent = `Due: ${new Date(ticket.due_at).toLocaleString()}`;
  container.appendChild(due);
}

function renderTicketList(container, tickets, onSelect) {
  container.replaceChildren();
  if (!tickets.length) {
    const empty = document.createElement("p");
    empty.className = "muted";
    empty.textContent = "No tickets found.";
    container.appendChild(empty);
    return;
  }
  for (const ticket of tickets) {
    const item = document.createElement("button");
    item.type = "button";
    item.className = "ticket-item";
    item.addEventListener("click", () => onSelect(ticket.id));

    const title = document.createElement("div");
    title.className = "ticket-item-title";
    title.textContent = ticket.title;

    const meta = document.createElement("div");
    meta.className = "meta-row";
    renderMetaRow(meta, ticket);

    item.appendChild(title);
    item.appendChild(meta);
    container.appendChild(item);
  }
}

function renderComments(container, comments) {
  container.replaceChildren();
  if (!comments || !comments.length) {
    const empty = document.createElement("p");
    empty.className = "muted small";
    empty.textContent = "No comments yet.";
    container.appendChild(empty);
    return;
  }
  for (const c of comments) {
    const box = document.createElement("div");
    box.className = "comment-item";

    const meta = document.createElement("div");
    meta.className = "muted small";
    meta.textContent = `User #${c.author_id} • ${new Date(c.created_at).toLocaleString()}`;

    const body = document.createElement("div");
    body.textContent = c.body;

    box.appendChild(meta);
    box.appendChild(body);
    container.appendChild(box);
  }
}

async function loadCustomerTickets() {
  try {
    const tickets = await api("/tickets");
    renderTicketList(
      document.getElementById("customer-ticket-list"),
      tickets,
      openCustomerTicket
    );
  } catch (err) {
    showAlert(err.message);
  }
}

async function openCustomerTicket(ticketId) {
  try {
    const ticket = await api(`/tickets/${ticketId}`);
    state.selectedCustomerTicketId = ticket.id;
    document.getElementById("cust-detail-title").textContent = ticket.title;
    renderMetaRow(document.getElementById("cust-detail-meta"), ticket);
    document.getElementById("cust-detail-desc").textContent = ticket.description;
    renderComments(document.getElementById("cust-comments"), ticket.comments);
    document.getElementById("customer-detail-card").classList.remove("hidden");
  } catch (err) {
    showAlert(err.message);
  }
}

async function loadAgentTickets() {
  try {
    const params = new URLSearchParams();
    const search = document.getElementById("filter-search").value.trim();
    const status = document.getElementById("filter-status").value;
    const priority = document.getElementById("filter-priority").value;
    if (search) params.set("search", search);
    if (status) params.set("status", status);
    if (priority) params.set("priority", priority);
    const qs = params.toString() ? `?${params.toString()}` : "";
    const tickets = await api(`/tickets${qs}`);
    renderTicketList(
      document.getElementById("agent-ticket-list"),
      tickets,
      openAgentTicket
    );
  } catch (err) {
    showAlert(err.message);
  }
}

async function openAgentTicket(ticketId) {
  try {
    const [ticket, similar] = await Promise.all([
      api(`/tickets/${ticketId}`),
      api(`/tickets/${ticketId}/similar`),
    ]);
    state.selectedAgentTicketId = ticket.id;
    document.getElementById("agent-detail-title").textContent = ticket.title;
    renderMetaRow(document.getElementById("agent-detail-meta"), ticket);
    document.getElementById("agent-detail-desc").textContent = ticket.description;
    document.getElementById("agent-status-select").value = ticket.status;
    document.getElementById("agent-priority-select").value = ticket.priority;
    document.getElementById("draft-source-label").textContent = "";
    document.getElementById("agent-draft-text").value = "";
    renderComments(document.getElementById("agent-comments"), ticket.comments);

    const simBox = document.getElementById("similar-list");
    simBox.replaceChildren();
    if (!similar.length) {
      const empty = document.createElement("p");
      empty.className = "muted small";
      empty.textContent = "No similar solved tickets found.";
      simBox.appendChild(empty);
    } else {
      for (const s of similar) {
        const div = document.createElement("div");
        div.className = "similar-item";
        div.textContent = `#${s.id}: ${s.title} (score ${s.score})`;
        simBox.appendChild(div);
      }
    }

    document.getElementById("agent-detail-card").classList.remove("hidden");
  } catch (err) {
    showAlert(err.message);
  }
}

function renderStatList(elementId, counts) {
  const list = document.getElementById(elementId);
  list.replaceChildren();
  const entries = Object.entries(counts || {});
  if (!entries.length) {
    const li = document.createElement("li");
    li.textContent = "None";
    list.appendChild(li);
    return;
  }
  for (const [key, val] of entries) {
    const li = document.createElement("li");
    const label = document.createElement("span");
    label.textContent = key;
    const count = document.createElement("strong");
    count.textContent = String(val);
    li.appendChild(label);
    li.appendChild(count);
    list.appendChild(li);
  }
}

async function loadDashboard() {
  try {
    const data = await api("/dashboard");
    document.getElementById("dash-overdue").textContent = String(data.overdue ?? 0);
    renderStatList("dash-status", data.by_status);
    renderStatList("dash-category", data.by_category);
    renderStatList("dash-priority", data.by_priority);
  } catch (err) {
    showAlert(err.message);
  }
}

async function initSession() {
  if (!state.token) {
    updateNav();
    showPage("auth");
    return;
  }
  try {
    state.user = await api("/auth/me");
    updateNav();
    showPage(isStaff() ? "agent" : "customer");
  } catch {
    logout(false);
  }
}

document.querySelectorAll(".nav-btn").forEach((btn) => {
  btn.addEventListener("click", () => showPage(btn.dataset.page));
});

document.getElementById("logout-btn").addEventListener("click", () => logout(true));

document.getElementById("login-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  clearAlert();
  const email = document.getElementById("login-email").value.trim();
  const password = document.getElementById("login-password").value;
  try {
    const body = new URLSearchParams({ username: email, password });
    const data = await api("/auth/login", {
      method: "POST",
      headers: { "Content-Type": "application/x-www-form-urlencoded" },
      body,
    });
    state.token = data.access_token;
    localStorage.setItem("smartdesk_token", state.token);
    await initSession();
  } catch (err) {
    showAlert(err.message);
  }
});

document.getElementById("register-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  clearAlert();
  const email = document.getElementById("reg-email").value.trim();
  const password = document.getElementById("reg-password").value;
  try {
    await api("/auth/register", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ email, password }),
    });
    document.getElementById("login-email").value = email;
    document.getElementById("reg-password").value = "";
    showAlert("Account created. You can now sign in.", "success");
  } catch (err) {
    showAlert(err.message);
  }
});

document.getElementById("create-ticket-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  clearAlert();
  const title = document.getElementById("ticket-title").value.trim();
  const description = document.getElementById("ticket-desc").value.trim();
  try {
    const created = await api("/tickets", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ title, description }),
    });
    e.target.reset();
    showAlert(`Ticket #${created.id} created (${created.category}, ${created.priority}).`, "success");
    await loadCustomerTickets();
    await openCustomerTicket(created.id);
  } catch (err) {
    showAlert(err.message);
  }
});

document.getElementById("cust-comment-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  if (!state.selectedCustomerTicketId) return;
  const body = document.getElementById("cust-comment-body").value.trim();
  try {
    await api(`/tickets/${state.selectedCustomerTicketId}/comments`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ body }),
    });
    e.target.reset();
    await openCustomerTicket(state.selectedCustomerTicketId);
    showAlert("Comment posted.", "success");
  } catch (err) {
    showAlert(err.message);
  }
});

document.getElementById("close-cust-detail").addEventListener("click", () => {
  document.getElementById("customer-detail-card").classList.add("hidden");
  state.selectedCustomerTicketId = null;
});

document.getElementById("refresh-customer-btn").addEventListener("click", loadCustomerTickets);
document.getElementById("refresh-agent-btn").addEventListener("click", loadAgentTickets);
document.getElementById("refresh-dashboard-btn").addEventListener("click", loadDashboard);

document.getElementById("agent-filter-form").addEventListener("submit", (e) => {
  e.preventDefault();
  loadAgentTickets();
});

document.getElementById("clear-filter-btn").addEventListener("click", () => {
  document.getElementById("filter-search").value = "";
  document.getElementById("filter-status").value = "";
  document.getElementById("filter-priority").value = "";
  loadAgentTickets();
});

document.getElementById("close-agent-detail").addEventListener("click", () => {
  document.getElementById("agent-detail-card").classList.add("hidden");
  state.selectedAgentTicketId = null;
});

document.getElementById("agent-update-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  if (!state.selectedAgentTicketId) return;
  clearAlert();
  const status = document.getElementById("agent-status-select").value;
  const priority = document.getElementById("agent-priority-select").value;
  try {
    await api(`/tickets/${state.selectedAgentTicketId}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ status, priority }),
    });
    showAlert("Ticket updated.", "success");
    await loadAgentTickets();
    await openAgentTicket(state.selectedAgentTicketId);
  } catch (err) {
    showAlert(err.message);
  }
});

document.getElementById("generate-draft-btn").addEventListener("click", async () => {
  if (!state.selectedAgentTicketId) return;
  clearAlert();
  try {
    const res = await api(`/tickets/${state.selectedAgentTicketId}/draft-reply`, {
      method: "POST",
    });
    document.getElementById("agent-draft-text").value = res.draft || "";
    document.getElementById("draft-source-label").textContent = `Draft source: ${res.source}`;
  } catch (err) {
    showAlert(err.message);
  }
});

document.getElementById("agent-reply-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  if (!state.selectedAgentTicketId) return;
  clearAlert();
  const body = document.getElementById("agent-draft-text").value.trim();
  try {
    await api(`/tickets/${state.selectedAgentTicketId}/comments`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ body }),
    });
    document.getElementById("agent-draft-text").value = "";
    document.getElementById("draft-source-label").textContent = "";
    showAlert("Reply posted.", "success");
    await openAgentTicket(state.selectedAgentTicketId);
  } catch (err) {
    showAlert(err.message);
  }
});

initSession();
