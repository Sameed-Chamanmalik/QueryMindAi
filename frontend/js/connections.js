/**
 * QueryMind AI — Database Connectors Client Module (Feature 2)
 * Handles connecting PostgreSQL, MySQL, Supabase, Neon, and SQLite databases.
 */

function connEscapeHtml(s) {
  return String(s || "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

const connectionsPage = {
  async load() {
    const listEl = document.getElementById("connectionsList");
    if (!listEl) return;

    const token = localStorage.getItem("querymind_token");
    if (!token) {
      listEl.innerHTML = `
        <div class="empty-state">
          <div class="empty-icon">🔐</div>
          <h3>Sign In Required</h3>
          <p>Please sign in to connect and manage external company databases.</p>
          <button class="btn btn-primary" onclick="authModal.show('login')" style="margin-top:1rem;">Sign In</button>
        </div>`;
      return;
    }

    listEl.innerHTML = '<p style="color:var(--text-secondary);padding:1.5rem;">Loading connections…</p>';

    try {
      const resp = await fetch("/api/connections", {
        headers: { "Authorization": `Bearer ${token}` },
      });
      if (!resp.ok) throw new Error();
      const conns = await resp.json();

      if (!conns.length) {
        listEl.innerHTML = `
          <div class="empty-state">
            <div class="empty-icon">🔌</div>
            <h3>No External Databases Connected</h3>
            <p>QueryMind is currently operating on the built-in demo dataset. Add a PostgreSQL, Supabase, or MySQL database above!</p>
          </div>`;
        return;
      }

      listEl.innerHTML = conns.map(c => `
        <div class="conn-item-row" id="conn-item-${c.id}">
          <div class="conn-avatar">${c.db_type === "postgresql" || c.db_type === "supabase" ? "🐘" : "🐬"}</div>
          <div class="conn-info">
            <div class="conn-name">${connEscapeHtml(c.name)}</div>
            <div class="conn-meta">
              <span class="conn-badge ${c.db_type}">${c.db_type.toUpperCase()}</span>
              <span>Verified: ${c.is_verified ? "✅ Active" : "⚠️ Pending"}</span>
              <span>Added: ${new Date(c.created_at).toLocaleDateString()}</span>
            </div>
          </div>
          <div class="conn-actions">
            <button class="btn btn-sm btn-ghost" onclick="connectionsPage.inspectSchema(${c.id}, '${connEscapeHtml(c.name)}')">🔍 View Schema</button>
            <button class="btn btn-sm btn-danger-ghost" onclick="connectionsPage.delete(${c.id})" title="Delete Connection">✕</button>
          </div>
        </div>
      `).join("");
    } catch {
      listEl.innerHTML = '<p style="color:#ef4444;padding:1.5rem;">Failed to load connections.</p>';
    }
  },

  async testCurrent() {
    const connStr = document.getElementById("connString").value.trim();
    const dbType = document.getElementById("connType").value;
    const msgEl = document.getElementById("connMsg");

    if (!connStr) {
      showToast("Please enter a connection URL.", "error");
      return;
    }

    msgEl.style.display = "block";
    msgEl.style.color = "var(--text-secondary)";
    msgEl.textContent = "Testing connection…";

    try {
      const resp = await fetch("/api/connections/test", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ db_type: dbType, connection_string: connStr }),
      });
      const data = await resp.json();
      if (resp.ok) {
        msgEl.style.color = "#10b981";
        msgEl.textContent = "✅ Connection verified successfully! Ready to save.";
        showToast("Connection successful!", "success");
      } else {
        msgEl.style.color = "#ef4444";
        msgEl.textContent = `❌ ${data.detail || "Connection failed."}`;
      }
    } catch {
      msgEl.style.color = "#ef4444";
      msgEl.textContent = "❌ Network error testing connection.";
    }
  },

  async handleAdd(e) {
    e.preventDefault();
    const token = localStorage.getItem("querymind_token");
    if (!token) {
      showToast("Please sign in to add database connections.", "error");
      authModal.show("login");
      return;
    }

    const name = document.getElementById("connName").value.trim();
    const dbType = document.getElementById("connType").value;
    const connStr = document.getElementById("connString").value.trim();
    const msgEl = document.getElementById("connMsg");

    msgEl.style.display = "block";
    msgEl.style.color = "var(--text-secondary)";
    msgEl.textContent = "Saving connection…";

    try {
      const resp = await fetch("/api/connections", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "Authorization": `Bearer ${token}`,
        },
        body: JSON.stringify({
          name: name,
          db_type: dbType,
          connection_string: connStr,
        }),
      });
      const data = await resp.json();
      if (resp.ok) {
        showToast(`✅ Database '${data.name}' connected!`, "success");
        msgEl.style.display = "none";
        document.getElementById("addConnForm").reset();
        this.load();
      } else {
        msgEl.style.color = "#ef4444";
        msgEl.textContent = `❌ ${data.detail || "Failed to add connection."}`;
      }
    } catch {
      msgEl.style.color = "#ef4444";
      msgEl.textContent = "❌ Network error saving connection.";
    }
  },

  async inspectSchema(connId, name) {
    const token = localStorage.getItem("querymind_token");
    showToast(`Inspecting schema for '${name}'…`, "info");
    try {
      const resp = await fetch(`/api/connections/${connId}/schema`, {
        headers: { "Authorization": `Bearer ${token}` },
      });
      if (!resp.ok) throw new Error();
      const data = await resp.json();
      const tableCount = data.tables ? data.tables.length : 0;
      const tableNames = (data.tables || []).map(t => t.table_name).join(", ");
      alert(`Connected Database: ${name} (${data.db_type})\nTables Found (${tableCount}):\n${tableNames || "No tables found"}`);
    } catch {
      showToast("Could not inspect schema for this connection.", "error");
    }
  },

  async delete(connId) {
    if (!confirm("Are you sure you want to disconnect this database?")) return;
    const token = localStorage.getItem("querymind_token");
    try {
      const resp = await fetch(`/api/connections/${connId}`, {
        method: "DELETE",
        headers: { "Authorization": `Bearer ${token}` },
      });
      if (resp.ok || resp.status === 204) {
        showToast("Database disconnected.", "info");
        this.load();
      }
    } catch {
      showToast("Failed to disconnect database.", "error");
    }
  },
};

window.connectionsPage = connectionsPage;

// Wire up
document.addEventListener("DOMContentLoaded", () => {
  document.querySelectorAll('.nav-item[data-page="connections"]').forEach(item => {
    item.addEventListener("click", () => connectionsPage.load());
  });
});
