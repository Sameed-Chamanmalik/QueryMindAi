/**
 * QueryMind AI — Frontend Application
 * Communicates with the FastAPI backend REST API.
 * API key is NEVER stored or used in this file.
 */

'use strict';

// ── Configuration ────────────────────────────────────────────
const API_BASE = '/api';
let currentPage = 'overview';
let currentHistoryPage = 1;
let queryChartInstance = null;
let currentChartConfig = null;
let currentQueryData = null;

// ── Utility helpers ──────────────────────────────────────────

function $(id) { return document.getElementById(id); }

function fmt(n, type = 'number') {
  if (n === null || n === undefined) return '—';
  if (type === 'currency') return '$' + Number(n).toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  if (type === 'compact') return Number(n).toLocaleString('en-US');
  return Number(n).toLocaleString('en-US');
}

function timeAgo(dateStr) {
  const d = new Date(dateStr.endsWith('Z') ? dateStr : dateStr + 'Z');
  const diff = Date.now() - d.getTime();
  const mins = Math.floor(diff / 60000);
  if (mins < 1) return 'just now';
  if (mins < 60) return `${mins}m ago`;
  const hrs = Math.floor(mins / 60);
  if (hrs < 24) return `${hrs}h ago`;
  return `${Math.floor(hrs / 24)}d ago`;
}

function showToast(msg, type = 'info', duration = 3000) {
  if (typeof type === 'number') {
    duration = type;
    type = 'info';
  }
  const t = $('toast');
  if (!t) return;
  t.textContent = msg;
  t.className = `toast show toast-${type}`;
  setTimeout(() => t.classList.remove('show'), duration);
}

function setHidden(el, hidden) {
  if (typeof el === 'string') el = $(el);
  el?.classList.toggle('hidden', hidden);
}

// ── Clock ────────────────────────────────────────────────────
function updateClock() {
  const now = new Date();
  $('timeDisplay').textContent = now.toLocaleTimeString('en-US', { hour12: false });
}
setInterval(updateClock, 1000);
updateClock();

// ── Navigation ───────────────────────────────────────────────
function navigateTo(page) {
  if (page === currentPage) return;
  currentPage = page;

  // Update nav items
  document.querySelectorAll('.nav-item').forEach(item => {
    item.classList.toggle('active', item.dataset.page === page);
  });

  // Update pages
  document.querySelectorAll('.page').forEach(p => {
    p.classList.toggle('active', p.id === `page-${page}`);
  });

  // Update title
  const titles = {
    overview: 'Dashboard Overview',
    query: 'AI Query Assistant',
    explorer: 'Data Explorer',
    history: 'Query History',
    import: 'CSV Import',
    dashboards: 'Custom Pinned Dashboards',
    connections: 'Live Database Connectors',
    settings: 'Settings',
    alerts: 'Alerts & Schedules',
  };
  $('pageTitle').textContent = titles[page] || page;

  // Load page-specific data
  const loaders = {
    overview: loadOverview,
    explorer: loadExplorer,
    history: () => loadHistory(1),
    import: loadImportStatus,
    dashboards: () => window.dashboardsPage?.load(),
    connections: () => window.connectionsPage?.load(),
    settings: loadSettings,
    alerts: () => window.alertsPage?.load(),
  };
  loaders[page]?.();
}

// Nav links
document.querySelectorAll('.nav-item').forEach(item => {
  item.addEventListener('click', e => {
    e.preventDefault();
    navigateTo(item.dataset.page);
  });
});

// Btn-link elements (e.g. "View All" on overview)
document.addEventListener('click', e => {
  const link = e.target.closest('[data-page]');
  if (link && !link.classList.contains('nav-item')) {
    e.preventDefault();
    navigateTo(link.dataset.page);
  }
});

// Sidebar toggle (mobile)
$('sidebarToggle').addEventListener('click', () => {
  $('sidebar').classList.toggle('open');
});

// ── API Calls ─────────────────────────────────────────────────
async function apiFetch(path, options = {}) {
  const url = API_BASE + path;
  // Include JWT token if available (auth.js sets localStorage)
  const token = localStorage.getItem('querymind_token');
  const authHeader = token ? { 'Authorization': `Bearer ${token}` } : {};
  const res = await fetch(url, {
    headers: { 'Content-Type': 'application/json', ...authHeader, ...options.headers },
    ...options,
  });
  if (res.status === 401) {
    // Session expired — clear and reload auth UI if available
    localStorage.removeItem('querymind_token');
    localStorage.removeItem('querymind_user');
    if (typeof updateAuthUI === 'function') updateAuthUI();
  }
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }));
    throw { status: res.status, data: err };
  }
  return res.json();
}

// ── Health Status ─────────────────────────────────────────────
async function checkHealth() {
  try {
    const h = await apiFetch('/health');
    const badge = $('statusBadge');
    const dot = badge.querySelector('.status-dot');
    const text = badge.querySelector('.status-text');
    if (h.status === 'ok') {
      dot.className = 'status-dot ok';
      text.textContent = h.gemini_configured ? 'AI Ready' : 'DB Ready · No AI Key';
    } else {
      dot.className = 'status-dot error';
      text.textContent = 'Error';
    }
  } catch {
    const badge = $('statusBadge');
    badge.querySelector('.status-dot').className = 'status-dot error';
    badge.querySelector('.status-text').textContent = 'Offline';
  }
}

// ── Dashboard Overview ────────────────────────────────────────
let revenueChart, regionChart, productsChart, statusChart;

async function loadOverview() {
  try {
    const data = await apiFetch('/dashboard/overview');

    // KPI Cards
    $('kpiRevenue').textContent = fmt(data.total_revenue, 'currency');
    $('kpiOrders').textContent = fmt(data.total_orders, 'compact');
    $('kpiCustomers').textContent = fmt(data.total_customers, 'compact');
    $('kpiAov').textContent = fmt(data.average_order_value, 'currency');
    document.querySelectorAll('.kpi-card').forEach(c => c.classList.remove('skeleton'));

    // Revenue Trend Chart
    if (revenueChart) revenueChart.destroy();
    revenueChart = new Chart($('revenueChart'), {
      type: 'line',
      data: {
        labels: data.revenue_by_month.map(r => r.month),
        datasets: [{
          label: 'Revenue ($)',
          data: data.revenue_by_month.map(r => r.revenue),
          borderColor: '#6366f1',
          backgroundColor: 'rgba(99,102,241,0.08)',
          fill: true,
          tension: 0.4,
          pointBackgroundColor: '#6366f1',
          pointRadius: 4,
          borderWidth: 2,
        }],
      },
      options: {
        responsive: true, maintainAspectRatio: false,
        plugins: { legend: { display: false } },
        scales: {
          y: { beginAtZero: true, grid: { color: '#f1f5f9' },
               ticks: { callback: v => '$' + (v/1000).toFixed(0) + 'k' } },
          x: { grid: { display: false } },
        },
      },
    });

    // Region Pie Chart
    if (regionChart) regionChart.destroy();
    const regionColors = ['#6366f1','#10b981','#f59e0b','#ef4444','#3b82f6'];
    regionChart = new Chart($('regionChart'), {
      type: 'doughnut',
      data: {
        labels: data.sales_by_region.map(r => r.region),
        datasets: [{
          data: data.sales_by_region.map(r => r.revenue),
          backgroundColor: regionColors,
          borderWidth: 2,
          borderColor: '#fff',
        }],
      },
      options: {
        responsive: true, maintainAspectRatio: false,
        plugins: { legend: { position: 'right', labels: { font: { size: 11 } } } },
        cutout: '65%',
      },
    });

    // Top Products Chart
    if (productsChart) productsChart.destroy();
    const top5 = data.top_products.slice(0, 6);
    productsChart = new Chart($('productsChart'), {
      type: 'bar',
      data: {
        labels: top5.map(p => p.product_name.length > 20 ? p.product_name.slice(0,18) + '…' : p.product_name),
        datasets: [{
          label: 'Revenue ($)',
          data: top5.map(p => p.revenue),
          backgroundColor: 'rgba(99,102,241,0.8)',
          borderRadius: 6,
          borderSkipped: false,
        }],
      },
      options: {
        indexAxis: 'y',
        responsive: true, maintainAspectRatio: false,
        plugins: { legend: { display: false } },
        scales: {
          x: { beginAtZero: true, grid: { color: '#f1f5f9' },
               ticks: { callback: v => '$' + (v/1000).toFixed(1) + 'k' } },
          y: { grid: { display: false } },
        },
      },
    });

    // Orders by Status Pie
    if (statusChart) statusChart.destroy();
    const statusColors = { delivered: '#10b981', shipped: '#3b82f6', processing: '#f59e0b', pending: '#94a3b8', cancelled: '#ef4444' };
    statusChart = new Chart($('statusChart'), {
      type: 'pie',
      data: {
        labels: data.orders_by_status.map(s => s.status.charAt(0).toUpperCase() + s.status.slice(1)),
        datasets: [{
          data: data.orders_by_status.map(s => s.count),
          backgroundColor: data.orders_by_status.map(s => statusColors[s.status] || '#94a3b8'),
          borderWidth: 2,
          borderColor: '#fff',
        }],
      },
      options: {
        responsive: true, maintainAspectRatio: false,
        plugins: { legend: { position: 'right', labels: { font: { size: 11 } } } },
      },
    });

    // Recent Queries
    renderRecentQueries(data.recent_queries);
  } catch (err) {
    console.error('Overview load error:', err);
    showToast('Failed to load dashboard data');
  }
}

function renderRecentQueries(queries) {
  const container = $('recentQueriesList');
  if (!queries?.length) {
    container.innerHTML = '<div class="empty-state">No queries yet. Try the AI Query Assistant!</div>';
    return;
  }
  container.innerHTML = queries.map(q => `
    <div class="recent-item" onclick="goToQueryDetail(${q.id})">
      <span class="recent-icon">${q.status === 'success' ? '✅' : '❌'}</span>
      <span class="recent-text">${escHtml(q.user_question)}</span>
      <span class="recent-status ${q.status}">${timeAgo(q.created_at)}</span>
    </div>
  `).join('');
}

function goToQueryDetail(id) {
  navigateTo('history');
}

// ── AI Query ──────────────────────────────────────────────────

// Example pills
document.querySelectorAll('.example-pill').forEach(pill => {
  pill.addEventListener('click', () => {
    $('queryInput').value = pill.dataset.q;
    $('queryInput').focus();
  });
});

// Ask button
$('askBtn').addEventListener('click', runQuery);

$('queryInput').addEventListener('keydown', e => {
  if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) runQuery();
});

function setLoadingStep(step) {
  for (let i = 1; i <= 5; i++) {
    const el = $(`lstep${i}`);
    if (i < step) el.classList.add('done');
    else if (i === step) { el.classList.add('active'); el.classList.remove('done'); }
    else { el.classList.remove('active', 'done'); }
  }
}

async function runQuery() {
  const question = $('queryInput').value.trim();
  if (!question) { showToast('Please enter a question'); return; }

  // Reset UI
  setHidden('queryError', true);
  setHidden('queryResults', true);
  setHidden('queryLoading', false);
  $('askBtn').disabled = true;

  // Reset loading steps
  for (let i = 1; i <= 5; i++) {
    const el = $(`lstep${i}`);
    el.classList.remove('active', 'done');
  }
  setLoadingStep(1);

  // Animate loading steps
  const stepTimings = [0, 800, 1600, 2400, 3200];
  stepTimings.forEach((ms, i) => setTimeout(() => setLoadingStep(i + 2), ms));

  try {
    const sessionToken = window.chatSession?.token || null;
    const result = await apiFetch('/query/ask', {
      method: 'POST',
      body: JSON.stringify({ question, session_token: sessionToken }),
    });

    setHidden('queryLoading', true);
    setHidden('queryResults', false);
    renderQueryResults(result);
    currentQueryData = result;

    // Store for export and pinning
    window._lastQueryResult = { ...result, question };
    window._lastQueryId = result.id;

    // Append to multi-turn conversation thread
    if (window.chatSession) {
      window.chatSession.addTurn(question, result);
    }

  } catch (err) {
    setHidden('queryLoading', true);
    setHidden('queryError', false);
    const detail = err.data?.detail;
    const msg = typeof detail === 'object' ? detail.message : (detail || 'Unknown error');
    const type = typeof detail === 'object' ? detail.type : 'error';

    const errorTitles = {
      ai_error: '🤖 AI Service Error',
      validation_error: '🔒 Query Validation Failed',
      timeout: '⏱️ Query Timeout',
      unanswerable: '❓ Question Unclear',
      execution_error: '⚡ Execution Error',
      internal_error: '💥 Internal Error',
    };

    $('errorTitle').textContent = errorTitles[type] || 'Something went wrong';
    $('errorMessage').textContent = msg;
  } finally {
    $('askBtn').disabled = false;
    // Reload overview data to update recent queries
    if (currentPage === 'query') {
      // Will be refreshed next time user visits overview
    }
  }
}

function renderQueryResults(result) {
  // SQL Panel
  $('sqlCode').textContent = result.sql || 'No SQL generated';
  $('sqlExplanation').textContent = result.sql_explanation || '';
  $('aiExplanation').textContent = result.ai_explanation || '';
  $('resultMeta').innerHTML = `
    <span>📊 ${result.row_count} row${result.row_count !== 1 ? 's' : ''}</span>
    <span>⚡ ${result.execution_duration_ms}ms</span>
    <span>🤖 ${result.chart_type}</span>
  `;

  // Follow-up question pills
  const pillsWrap = $('followUpPillsWrap');
  const pillsEl   = $('followUpPills');
  const followUps = result.follow_up_questions || [];
  if (pillsWrap && pillsEl && followUps.length) {
    pillsEl.innerHTML = followUps.map(q =>
      `<button class="followup-pill" onclick="document.getElementById('queryInput').value=${JSON.stringify(q)};document.getElementById('queryInput').focus();">${escHtml(q)}</button>`
    ).join('');
    pillsWrap.style.display = 'block';
  } else if (pillsWrap) {
    pillsWrap.style.display = 'none';
  }

  // Table
  renderTable(result.columns, result.rows);

  // Chart
  if (result.chart_config) {
    currentChartConfig = result.chart_config;
    renderChart(result.chart_config);
  }

  // Reset to table view
  $('tableView').classList.remove('hidden');
  $('chartView').classList.add('hidden');
  $('tableViewBtn').classList.add('active');
  $('chartViewBtn').classList.remove('active');
}

function renderTable(columns, rows) {
  const thead = $('tableHead');
  const tbody = $('tableBody');

  thead.innerHTML = '<tr>' + columns.map(c => `<th>${escHtml(c)}</th>`).join('') + '</tr>';
  tbody.innerHTML = rows.length ? rows.map(row =>
    '<tr>' + row.map(cell => {
      const isNum = typeof cell === 'number';
      return `<td class="${isNum ? 'number' : ''}">${escHtml(String(cell ?? ''))}</td>`;
    }).join('') + '</tr>'
  ).join('') : '<tr><td colspan="99" style="text-align:center;color:#94a3b8;padding:32px">No results found</td></tr>';
}

function renderChart(config) {
  if (queryChartInstance) queryChartInstance.destroy();
  queryChartInstance = new Chart($('queryChart'), config);
}

// View toggle
$('tableViewBtn').addEventListener('click', () => {
  $('tableView').classList.remove('hidden');
  $('chartView').classList.add('hidden');
  $('tableViewBtn').classList.add('active');
  $('chartViewBtn').classList.remove('active');
});

$('chartViewBtn').addEventListener('click', () => {
  $('tableView').classList.add('hidden');
  $('chartView').classList.remove('hidden');
  $('tableViewBtn').classList.remove('active');
  $('chartViewBtn').classList.add('active');
  if (currentChartConfig) renderChart(currentChartConfig);
});

// Chart type buttons
document.querySelectorAll('.chart-type-btn').forEach(btn => {
  btn.addEventListener('click', () => {
    document.querySelectorAll('.chart-type-btn').forEach(b => b.classList.remove('active'));
    btn.classList.add('active');
    if (currentChartConfig && currentQueryData) {
      const newConfig = JSON.parse(JSON.stringify(currentChartConfig));
      newConfig.type = btn.dataset.type;
      currentChartConfig = newConfig;
      renderChart(newConfig);
    }
  });
});

// Copy SQL
$('copySqlBtn').addEventListener('click', () => {
  const sql = $('sqlCode').textContent;
  navigator.clipboard.writeText(sql).then(() => showToast('SQL copied!')).catch(() => showToast('Copy failed'));
});

// ── Data Explorer ──────────────────────────────────────────────
let explorerSchema = [];

async function loadExplorer() {
  try {
    const data = await apiFetch('/database/schema');
    explorerSchema = data.tables;
    renderTablesList();
    if (explorerSchema.length) showTableSchema(explorerSchema[0].table_name);
  } catch {
    showToast('Failed to load schema');
  }
}

function renderTablesList() {
  $('tablesList').innerHTML = explorerSchema.map(t => `
    <div class="table-item" data-table="${t.table_name}" onclick="showTableSchema('${t.table_name}')">
      <span>🗄️ ${t.table_name}</span>
      <span class="table-badge">${fmt(t.row_count)}</span>
    </div>
  `).join('');
}

function showTableSchema(tableName) {
  document.querySelectorAll('.table-item').forEach(item => {
    item.classList.toggle('active', item.dataset.table === tableName);
  });

  const table = explorerSchema.find(t => t.table_name === tableName);
  if (!table) return;

  const colRows = table.columns.map(c => `
    <div class="col-row">
      <span class="col-name">${escHtml(c.name)}</span>
      <span class="col-type">${escHtml(c.type)}</span>
      ${c.primary_key ? '<span class="col-badge pk">PK</span>' : ''}
      ${c.foreign_key ? `<span class="col-badge fk">FK→${escHtml(c.foreign_key)}</span>` : ''}
      ${!c.nullable ? '<span class="col-badge" style="background:#fee2e2;color:#991b1b">NOT NULL</span>' : ''}
    </div>
  `).join('');

  const sampleCols = table.columns.map(c => c.name);
  const sampleTable = table.sample_rows.length ? `
    <div class="table-container" style="max-height:220px">
      <table class="data-table">
        <thead><tr>${sampleCols.map(c => `<th>${escHtml(c)}</th>`).join('')}</tr></thead>
        <tbody>${table.sample_rows.map(row =>
          `<tr>${sampleCols.map(c => `<td>${escHtml(String(row[c] ?? ''))}</td>`).join('')}</tr>`
        ).join('')}</tbody>
      </table>
    </div>
  ` : '<div class="empty-state">No sample rows available</div>';

  $('schemaContent').innerHTML = `
    <div class="schema-table-name">🗄️ ${escHtml(tableName)}</div>
    <div class="schema-row-count">${fmt(table.row_count)} rows · ${table.columns.length} columns</div>
    <div class="schema-columns">
      <h4>Columns</h4>
      ${colRows}
    </div>
    <div class="schema-samples">
      <h4>Sample Records (up to 5)</h4>
      ${sampleTable}
    </div>
  `;
}

// ── Query History ─────────────────────────────────────────────
async function loadHistory(page = 1) {
  currentHistoryPage = page;
  try {
    const data = await apiFetch(`/query/history?page=${page}&per_page=20`);
    renderHistoryList(data);
  } catch {
    showToast('Failed to load history');
  }
}

function renderHistoryList(data) {
  const { items, total, page, per_page } = data;
  const container = $('historyList');

  if (!items.length) {
    container.innerHTML = '<div class="empty-state">No queries in history yet</div>';
    $('historyPagination').innerHTML = '';
    return;
  }

  container.innerHTML = items.map(item => `
    <div class="history-item" onclick="showHistoryDetail(${item.id})">
      <div class="history-question" title="${escHtml(item.user_question)}">${escHtml(item.user_question)}</div>
      <div class="history-time">${timeAgo(item.created_at)}</div>
      <div class="history-rows">${item.row_count} rows</div>
      <div>
        <span class="status-pill ${item.status}">${item.status}</span>
      </div>
    </div>
  `).join('');

  // Pagination
  const totalPages = Math.ceil(total / per_page);
  if (totalPages <= 1) { $('historyPagination').innerHTML = ''; return; }

  let pages = '';
  for (let i = 1; i <= totalPages; i++) {
    pages += `<button class="page-btn ${i === page ? 'active' : ''}" onclick="loadHistory(${i})">${i}</button>`;
  }
  $('historyPagination').innerHTML = pages;
}

async function showHistoryDetail(id) {
  try {
    const item = await apiFetch(`/query/history/${id}`);
    // For now navigate to query page and reload the detail
    navigateTo('query');
    $('queryInput').value = item.user_question;
    if (item.generated_sql) {
      setHidden('queryResults', false);
      setHidden('queryError', true);
      setHidden('queryLoading', true);
      $('sqlCode').textContent = item.generated_sql || '';
      $('sqlExplanation').textContent = item.sql_explanation || '';
      $('aiExplanation').textContent = item.ai_explanation || '';
      $('resultMeta').innerHTML = `<span>📊 ${item.row_count} rows</span><span>⚡ ${item.execution_duration_ms}ms</span>`;
      $('tableHead').innerHTML = '';
      $('tableBody').innerHTML = `<tr><td style="text-align:center;color:#94a3b8;padding:24px">Re-run the query to see fresh results</td></tr>`;
    }
  } catch {
    showToast('Failed to load query detail');
  }
}

// ── CSV Import ─────────────────────────────────────────────────
let selectedFile = null;

$('csvFileInput').addEventListener('change', e => {
  handleFileSelection(e.target.files[0]);
});

$('dropZone').addEventListener('dragover', e => {
  e.preventDefault();
  $('dropZone').classList.add('drag-over');
});
$('dropZone').addEventListener('dragleave', () => {
  $('dropZone').classList.remove('drag-over');
});

function handleDrop(e) {
  e.preventDefault();
  $('dropZone').classList.remove('drag-over');
  handleFileSelection(e.dataTransfer.files[0]);
}

function handleFileSelection(file) {
  if (!file) return;
  if (!file.name.toLowerCase().endsWith('.csv')) {
    showToast('⚠️ Only CSV files are accepted');
    return;
  }
  selectedFile = file;
  $('importBtn').disabled = false;
  $('dropZone').querySelector('.drop-text').innerHTML =
    `<strong>📄 ${escHtml(file.name)}</strong><span>${(file.size/1024).toFixed(1)} KB selected</span>`;
  setHidden('uploadResult', true);
}

$('importBtn').addEventListener('click', async () => {
  if (!selectedFile) return;
  $('importBtn').disabled = true;
  setHidden('uploadProgress', false);
  setHidden('uploadResult', true);
  $('progressFill').style.width = '20%';
  $('progressText').textContent = 'Uploading…';

  const formData = new FormData();
  formData.append('file', selectedFile);

  try {
    $('progressFill').style.width = '60%';
    const _csvToken = localStorage.getItem('querymind_token');
    const _csvAuthHeader = _csvToken ? { 'Authorization': `Bearer ${_csvToken}` } : {};
    const res = await fetch(`${API_BASE}/import/csv`, { method: 'POST', body: formData, headers: _csvAuthHeader });
    $('progressFill').style.width = '100%';

    if (!res.ok) {
      const err = await res.json();
      throw new Error(err.detail || 'Import failed');
    }

    const result = await res.json();
    setHidden('uploadProgress', true);
    setHidden('uploadResult', false);
    $('uploadResult').className = 'import-success';
    $('uploadResult').innerHTML = `
      ✅ <strong>${result.message}</strong><br>
      Table: <code>${result.table_name}</code> · ${result.row_count} rows · ${result.column_count} columns
    `;
    showToast(`✅ Imported ${result.row_count} rows`);
    selectedFile = null;
    $('csvFileInput').value = '';
    loadImportStatus();

  } catch (err) {
    setHidden('uploadProgress', true);
    setHidden('uploadResult', false);
    $('uploadResult').className = 'error-state';
    $('uploadResult').innerHTML = `<div class="error-icon">⚠️</div><div class="error-content"><div class="error-title">Import Failed</div><div class="error-message">${escHtml(err.message)}</div></div>`;
    $('uploadResult').classList.remove('hidden');
  } finally {
    $('importBtn').disabled = false;
  }
});

async function loadImportStatus() {
  try {
    const data = await apiFetch('/import/status');
    const container = $('importedTablesList');
    if (!data.imported_tables.length) {
      container.innerHTML = '<div class="empty-state">No datasets imported yet</div>';
      return;
    }
    container.innerHTML = data.imported_tables.map(t => `
      <div class="imported-table-item">
        <div>
          <div style="font-weight:600;font-size:14px">📊 ${escHtml(t.table_name)}</div>
          <div style="font-size:12px;color:#64748b">${escHtml(t.original_filename)} · ${fmt(t.row_count)} rows</div>
        </div>
        <span class="status-pill success">Active</span>
      </div>
    `).join('');
  } catch {
    showToast('Failed to load imported tables');
  }
}

// ── Settings ──────────────────────────────────────────────────
async function loadSettings() {
  try {
    const h = await apiFetch('/health');
    $('settingsHealth').innerHTML = `
      <div class="health-row"><span>App Status</span><span class="settings-val" style="color:${h.status==='ok'?'#10b981':'#ef4444'}">${h.status === 'ok' ? '✅ Online' : '❌ Error'}</span></div>
      <div class="health-row"><span>Version</span><span class="settings-val">${h.version}</span></div>
      <div class="health-row"><span>Database</span><span class="settings-val">${h.database}</span></div>
      <div class="health-row"><span>Gemini AI</span><span class="settings-val" style="color:${h.gemini_configured?'#10b981':'#f59e0b'}">${h.gemini_configured ? '✅ Configured' : '⚠️ Not configured'}</span></div>
    `;
  } catch {
    $('settingsHealth').innerHTML = '<div class="health-row"><span>Status</span><span style="color:#ef4444">❌ Backend offline</span></div>';
  }
}

// ── Security helper ───────────────────────────────────────────
function escHtml(str) {
  return String(str ?? '')
    .replace(/&/g,'&amp;')
    .replace(/</g,'&lt;')
    .replace(/>/g,'&gt;')
    .replace(/"/g,'&quot;')
    .replace(/'/g,'&#39;');
}

// ── Initialise ────────────────────────────────────────────────
(async function init() {
  await checkHealth();
  await loadOverview();
  setInterval(checkHealth, 30000);
})();
