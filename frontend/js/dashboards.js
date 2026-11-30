/**
 * QueryMind AI — Dashboards & Export Client Module
 * Handles Live Custom Pinned Dashboards (Feature 4 + Live Charts) and Export / Sharing (Feature 3).
 */

function dashEscapeHtml(s) {
  return String(s || "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

const _dashChartInstances = {};

const dashboardsPage = {
  async load() {
    const grid = document.getElementById("dashboardsGrid");
    if (!grid) return;

    const token = localStorage.getItem("querymind_token");
    if (!token) {
      grid.innerHTML = `
        <div class="empty-state">
          <div class="empty-icon">🔐</div>
          <h3>Sign In Required</h3>
          <p>Please sign in to view and manage your live pinned dashboards.</p>
          <button class="btn btn-primary" onclick="authModal.show('login')" style="margin-top:1rem;">Sign In</button>
        </div>`;
      return;
    }

    grid.innerHTML = '<p style="color:var(--text-secondary);padding:2rem;">Loading live dashboards…</p>';

    try {
      const resp = await fetch("/api/dashboards", {
        headers: { "Authorization": `Bearer ${token}` },
      });
      if (!resp.ok) throw new Error("Failed to load dashboards");
      const dashboards = await resp.json();

      if (!dashboards.length) {
        grid.innerHTML = `
          <div class="empty-state">
            <div class="empty-icon">📌</div>
            <h3>No Pinned Dashboards Yet</h3>
            <p>Run a query in <strong>AI Query</strong> and click <strong>"📌 Pin to Dashboard"</strong> to save live charts here.</p>
          </div>`;
        return;
      }

      grid.innerHTML = dashboards.map(d => `
        <div class="dashboard-card" id="dash-card-${d.id}">
          <div class="dashboard-card-header">
            <div class="dashboard-card-icon">📊</div>
            <div class="dashboard-card-title">${dashEscapeHtml(d.title)}</div>
            <button class="dashboard-icon-btn" onclick="dashboardsPage.refreshCard(${d.id})" title="Refresh Live Data">🔄</button>
            <button class="dashboard-icon-btn" onclick="alertsPage.prefillFromDashboard('${dashEscapeHtml(d.title)}', \`${dashEscapeHtml(d.sql_query)}\`, ${d.id})" title="Schedule Alert">🔔</button>
            <button class="dashboard-delete-btn" onclick="dashboardsPage.delete(${d.id})" title="Remove Dashboard">✕</button>
          </div>
          <div class="dashboard-question">"${dashEscapeHtml(d.question)}"</div>
          <div class="dashboard-chart-box" id="dash-box-${d.id}">
            <div class="dash-loading">Loading live chart…</div>
          </div>
          <div class="dashboard-footer">
            <span class="dashboard-chart-badge">${dashEscapeHtml(d.chart_type || "bar")}</span>
            <span class="dashboard-date" id="dash-meta-${d.id}">${new Date(d.created_at).toLocaleDateString()}</span>
            <button class="btn btn-sm btn-ghost" onclick="dashboardsPage.rerun('${dashEscapeHtml(d.question)}')">▶ Ask</button>
          </div>
        </div>
      `).join("");

      // Fetch live data & render charts in parallel
      dashboards.forEach(d => this.refreshCard(d.id));
    } catch (err) {
      grid.innerHTML = '<p style="color:#ef4444;padding:2rem;">Failed to load saved dashboards.</p>';
    }
  },

  async refreshCard(id) {
    const box = document.getElementById(`dash-box-${id}`);
    const meta = document.getElementById(`dash-meta-${id}`);
    const token = localStorage.getItem("querymind_token");
    if (!box || !token) return;

    box.innerHTML = '<div class="dash-loading">Refreshing live data…</div>';

    try {
      const resp = await fetch(`/api/dashboards/${id}/data`, {
        headers: { "Authorization": `Bearer ${token}` },
      });
      if (!resp.ok) throw new Error("Failed");
      const data = await resp.json();

      if (meta) meta.textContent = `${data.row_count} rows · Live`;

      if (!data.rows || !data.rows.length) {
        box.innerHTML = '<div class="dash-loading">No rows returned.</div>';
        return;
      }

      if (data.chart_config && data.chart_type !== "table" && typeof Chart !== "undefined") {
        box.innerHTML = `<canvas id="dash-canvas-${id}"></canvas>`;
        const ctx = document.getElementById(`dash-canvas-${id}`).getContext("2d");
        if (_dashChartInstances[id]) {
          _dashChartInstances[id].destroy();
        }
        _dashChartInstances[id] = new Chart(ctx, data.chart_config);
      } else {
        // Compact live table fallback
        const cols = data.columns || [];
        const previewRows = data.rows.slice(0, 5);
        box.innerHTML = `
          <div class="dash-mini-table-wrap">
            <table class="dash-mini-table">
              <thead><tr>${cols.map(c => `<th>${dashEscapeHtml(c)}</th>`).join("")}</tr></thead>
              <tbody>${previewRows.map(r => `<tr>${r.map(v => `<td>${dashEscapeHtml(v)}</td>`).join("")}</tr>`).join("")}</tbody>
            </table>
          </div>`;
      }
    } catch {
      box.innerHTML = '<div class="dash-loading" style="color:#ef4444;">Could not load live chart.</div>';
    }
  },

  async pinCurrent() {
    if (!window._lastQueryResult) {
      showToast("No active query result to pin.", "error");
      return;
    }

    const token = localStorage.getItem("querymind_token");
    if (!token) {
      showToast("Please sign in to pin custom dashboards.", "error");
      authModal.show("login");
      return;
    }

    const defaultTitle = window._lastQueryResult.question.slice(0, 60);
    const title = prompt("Enter a title for this pinned dashboard metric:", defaultTitle);
    if (!title || !title.trim()) return;

    try {
      const resp = await fetch("/api/dashboards", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "Authorization": `Bearer ${token}`,
        },
        body: JSON.stringify({
          title: title.trim(),
          question: window._lastQueryResult.question,
          sql_query: window._lastQueryResult.sql,
          chart_type: window._lastQueryResult.chart_type || "bar",
          chart_config: window._lastQueryResult.chart_config || null,
        }),
      });

      if (resp.ok) {
        showToast("📌 Pinned to your live dashboard!", "success");
      } else {
        const err = await resp.json();
        showToast(err.detail || "Failed to pin dashboard.", "error");
      }
    } catch {
      showToast("Network error pinning dashboard.", "error");
    }
  },

  async delete(id) {
    if (!confirm("Are you sure you want to remove this pinned dashboard?")) return;
    const token = localStorage.getItem("querymind_token");
    try {
      const resp = await fetch(`/api/dashboards/${id}`, {
        method: "DELETE",
        headers: { "Authorization": `Bearer ${token}` },
      });
      if (resp.ok || resp.status === 204) {
        if (_dashChartInstances[id]) {
          _dashChartInstances[id].destroy();
          delete _dashChartInstances[id];
        }
        showToast("Dashboard removed.", "info");
        this.load();
      }
    } catch {
      showToast("Error deleting dashboard.", "error");
    }
  },

  rerun(question) {
    if (typeof navigateTo === "function") navigateTo("query");
    const input = document.getElementById("queryInput");
    if (input) {
      input.value = question;
      input.focus();
    }
  },
};

// ── Export Tools (Feature 3) ────────────────────────────────────────────────

const exportTools = {
  getQueryId() {
    return window._lastQueryId || (window._lastQueryResult && window._lastQueryResult.id);
  },

  exportCSV() {
    const qid = this.getQueryId();
    if (!qid) return showToast("Run a query first to export data.", "error");
    window.open(`/api/export/query/${qid}/csv`, "_blank");
    showToast("CSV dataset download started.", "success");
  },

  exportExcel() {
    const qid = this.getQueryId();
    if (!qid) return showToast("Run a query first to export data.", "error");
    window.open(`/api/export/query/${qid}/excel`, "_blank");
    showToast("Excel spreadsheet download started.", "success");
  },

  exportPDF() {
    const qid = this.getQueryId();
    if (!qid) return showToast("Run a query first to export data.", "error");
    window.open(`/api/export/query/${qid}/pdf`, "_blank");
    showToast("PDF report generation started.", "success");
  },

  async shareLink() {
    const qid = this.getQueryId();
    if (!qid) return showToast("Run a query first to share.", "error");
    const token = localStorage.getItem("querymind_token");
    try {
      const resp = await fetch(`/api/export/query/${qid}/share`, {
        method: "POST",
        headers: token ? { "Authorization": `Bearer ${token}` } : {},
      });
      const data = await resp.json();
      const fullUrl = window.location.origin + data.share_url;
      await navigator.clipboard.writeText(fullUrl).catch(() => {});
      showToast("🔗 Link copied to clipboard! Anyone with this link can view.", "success");
    } catch {
      showToast("Could not generate shareable link.", "error");
    }
  },
};

window.dashboardsPage = dashboardsPage;
window.exportTools = exportTools;

document.addEventListener("DOMContentLoaded", () => {
  document.querySelectorAll('.nav-item[data-page="dashboards"]').forEach(item => {
    item.addEventListener("click", () => dashboardsPage.load());
  });
});
