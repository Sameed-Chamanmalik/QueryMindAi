/**
 * QueryMind AI — Scheduled Reports & Anomaly Alerts Client Module
 */

function alertsEscape(s) {
  return String(s || '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');
}

const alertsPage = {
  toggleThreshold() {
    const cond = document.getElementById('alertCondition')?.value;
    const grp = document.getElementById('alertThresholdGroup');
    if (grp) grp.style.display = (cond === 'below' || cond === 'above') ? 'block' : 'none';
  },

  prefillFromCurrent() {
    if (!window._lastQueryResult) {
      showToast('Run an AI query first to schedule it.', 'error');
      return;
    }
    this.prefillFromDashboard(
      window._lastQueryResult.question.slice(0, 80),
      window._lastQueryResult.sql,
      null
    );
  },

  prefillFromDashboard(title, sql, dashboardId) {
    if (typeof navigateTo === 'function') navigateTo('alerts');
    const nameEl = document.getElementById('alertName');
    const sqlEl = document.getElementById('alertSql');
    if (nameEl) nameEl.value = title || '';
    if (sqlEl) sqlEl.value = sql || '';
    this._prefilledDashboardId = dashboardId || null;
    showToast('Pre-filled schedule form! Choose frequency and save.', 'info');
  },

  async load() {
    const token = localStorage.getItem('querymind_token');
    const schedEl = document.getElementById('schedulesList');
    const notifEl = document.getElementById('notificationsList');
    if (!token) {
      const msg = '<div class="empty-state"><div class="empty-icon">🔐</div><h3>Sign In Required</h3><p>Sign in to manage scheduled reports and alerts.</p></div>';
      if (schedEl) schedEl.innerHTML = msg;
      if (notifEl) notifEl.innerHTML = msg;
      return;
    }
    await Promise.all([this.loadSchedules(), this.loadNotifications()]);
  },

  async loadSchedules() {
    const listEl = document.getElementById('schedulesList');
    if (!listEl) return;
    const token = localStorage.getItem('querymind_token');
    try {
      const resp = await fetch('/api/alerts/reports', {
        headers: { 'Authorization': `Bearer ${token}` },
      });
      if (!resp.ok) throw new Error();
      const reports = await resp.json();
      if (!reports.length) {
        listEl.innerHTML = '<div class="empty-state">No scheduled reports yet. Create one above or click 🔔 on any query!</div>';
        return;
      }
      listEl.innerHTML = reports.map(r => `
        <div class="conn-item-row">
          <div class="conn-avatar">${r.condition_type === 'always' ? '📅' : '🚨'}</div>
          <div class="conn-info">
            <div class="conn-name">${alertsEscape(r.name)}</div>
            <div class="conn-meta">
              <span class="conn-badge">${r.frequency.toUpperCase()} @ ${alertsEscape(r.schedule_time)}</span>
              <span>${r.condition_type === 'always' ? 'Summary' : `Alert if ${r.condition_type} ${r.threshold_value}`}</span>
              <span>${r.is_active ? '🟢 Active' : '⏸️ Paused'}</span>
              ${r.last_run_at ? `<span>Last run: ${new Date(r.last_run_at).toLocaleString()}</span>` : ''}
            </div>
          </div>
          <div class="conn-actions">
            <button class="btn btn-sm btn-secondary" onclick="alertsPage.runNow(${r.id})" title="Execute report right now">▶ Run Now</button>
            <button class="btn btn-sm btn-ghost" onclick="alertsPage.toggle(${r.id})">${r.is_active ? '⏸ Pause' : '▶ Resume'}</button>
            <button class="btn-danger-ghost" onclick="alertsPage.remove(${r.id})" title="Delete">✕</button>
          </div>
        </div>
      `).join('');
    } catch {
      listEl.innerHTML = '<p style="color:#ef4444;padding:1rem;">Failed to load schedules.</p>';
    }
  },

  async loadNotifications() {
    const listEl = document.getElementById('notificationsList');
    const token = localStorage.getItem('querymind_token');
    if (!token) return;
    try {
      const resp = await fetch('/api/alerts/notifications', {
        headers: { 'Authorization': `Bearer ${token}` },
      });
      if (!resp.ok) return;
      const data = await resp.json();
      this._updateBell(data.unread_count || 0);
      if (!listEl) return;

      const items = data.items || [];
      if (!items.length) {
        listEl.innerHTML = '<div class="empty-state">No notifications yet. Click "▶ Run Now" on a schedule to test!</div>';
        return;
      }
      listEl.innerHTML = items.map(n => `
        <div class="notif-item ${n.is_read ? '' : 'unread'} severity-${alertsEscape(n.severity)}">
          <div class="notif-item-header">
            <span class="notif-severity-badge ${alertsEscape(n.severity)}">${n.severity === 'anomaly' ? '🚨 ANOMALY' : '📊 REPORT'}</span>
            <strong>${alertsEscape(n.title)}</strong>
            <span class="notif-time">${new Date(n.created_at).toLocaleString()}</span>
          </div>
          <div class="notif-summary">${alertsEscape(n.summary)}</div>
          ${!n.is_read ? `<button class="btn btn-sm btn-ghost" style="margin-top:0.4rem;" onclick="alertsPage.markRead(${n.id})">Mark Read</button>` : ''}
        </div>
      `).join('');
    } catch {
      // ignore
    }
  },

  async refreshBadge() {
    const token = localStorage.getItem('querymind_token');
    const bell = document.getElementById('notifBellBtn');
    if (!token) {
      if (bell) bell.style.display = 'none';
      return;
    }
    if (bell) bell.style.display = 'inline-flex';
    try {
      const resp = await fetch('/api/alerts/notifications', {
        headers: { 'Authorization': `Bearer ${token}` },
      });
      if (resp.ok) {
        const data = await resp.json();
        this._updateBell(data.unread_count || 0);
      }
    } catch { /* ignore */ }
  },

  _updateBell(unread) {
    const bell = document.getElementById('notifBellBtn');
    const badge = document.getElementById('notifBadge');
    const token = localStorage.getItem('querymind_token');
    if (bell) bell.style.display = token ? 'inline-flex' : 'none';
    if (badge) {
      badge.textContent = unread > 99 ? '99+' : String(unread);
      badge.style.display = unread > 0 ? 'flex' : 'none';
    }
  },

  async handleCreate(e) {
    e.preventDefault();
    const token = localStorage.getItem('querymind_token');
    if (!token) {
      showToast('Please sign in to create schedules.', 'error');
      if (window.authModal) authModal.show('login');
      return;
    }

    const cond = document.getElementById('alertCondition').value;
    const threshRaw = document.getElementById('alertThreshold').value;
    const payload = {
      name: document.getElementById('alertName').value.trim(),
      sql_query: document.getElementById('alertSql').value.trim(),
      dashboard_id: this._prefilledDashboardId || null,
      frequency: document.getElementById('alertFreq').value,
      schedule_time: document.getElementById('alertTime').value || '09:00',
      condition_type: cond,
      threshold_value: (cond !== 'always' && threshRaw !== '') ? parseFloat(threshRaw) : null,
      webhook_url: document.getElementById('alertWebhook').value.trim() || null,
    };

    try {
      const resp = await fetch('/api/alerts/reports', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'Authorization': `Bearer ${token}` },
        body: JSON.stringify(payload),
      });
      const data = await resp.json();
      if (!resp.ok) {
        showToast(data.detail || 'Failed to save schedule.', 'error');
        return;
      }
      this._prefilledDashboardId = null;
      document.getElementById('createAlertForm').reset();
      this.toggleThreshold();
      showToast('🔔 Scheduled report saved!', 'success');
      await this.loadSchedules();
    } catch {
      showToast('Network error saving schedule.', 'error');
    }
  },

  async runNow(id) {
    const token = localStorage.getItem('querymind_token');
    showToast('Running scheduled report…', 'info');
    try {
      const resp = await fetch(`/api/alerts/reports/${id}/run`, {
        method: 'POST',
        headers: { 'Authorization': `Bearer ${token}` },
      });
      const data = await resp.json();
      if (!resp.ok) {
        showToast(data.detail || 'Run failed.', 'error');
        return;
      }
      showToast(data.triggered_alert ? '🔔 Report ran & notification created!' : '✅ Report ran (threshold not breached).', 'success');
      await this.load();
    } catch {
      showToast('Network error running report.', 'error');
    }
  },

  async toggle(id) {
    const token = localStorage.getItem('querymind_token');
    const resp = await fetch(`/api/alerts/reports/${id}/toggle`, {
      method: 'PATCH',
      headers: { 'Authorization': `Bearer ${token}` },
    });
    if (resp.ok) await this.loadSchedules();
  },

  async remove(id) {
    if (!confirm('Delete this scheduled report?')) return;
    const token = localStorage.getItem('querymind_token');
    const resp = await fetch(`/api/alerts/reports/${id}`, {
      method: 'DELETE',
      headers: { 'Authorization': `Bearer ${token}` },
    });
    if (resp.ok || resp.status === 204) {
      showToast('Schedule deleted.', 'info');
      await this.load();
    }
  },

  async markRead(id) {
    const token = localStorage.getItem('querymind_token');
    await fetch(`/api/alerts/notifications/${id}/read`, {
      method: 'POST',
      headers: { 'Authorization': `Bearer ${token}` },
    });
    await this.loadNotifications();
  },

  async markAllRead() {
    const token = localStorage.getItem('querymind_token');
    await fetch('/api/alerts/notifications/read-all', {
      method: 'POST',
      headers: { 'Authorization': `Bearer ${token}` },
    });
    await this.loadNotifications();
    showToast('All notifications marked as read.', 'info');
  },
};

window.alertsPage = alertsPage;

document.addEventListener('DOMContentLoaded', () => {
  alertsPage.refreshBadge();
  setInterval(() => alertsPage.refreshBadge(), 30000);
});
