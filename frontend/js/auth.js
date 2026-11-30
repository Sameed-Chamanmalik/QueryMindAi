/**
 * QueryMind AI - Authentication Module
 * Handles login, registration, JWT storage, RBAC UI, and team management.
 */

const AUTH_TOKEN_KEY = 'querymind_token';
const AUTH_USER_KEY  = 'querymind_user';
const AUTH_API_BASE  = window.API_BASE || '/api';

// ── Token Helpers ──────────────────────────────────────────────────────────

function getToken() {
  return localStorage.getItem(AUTH_TOKEN_KEY);
}

function getUser() {
  try {
    const raw = localStorage.getItem(AUTH_USER_KEY);
    return raw ? JSON.parse(raw) : null;
  } catch { return null; }
}

function saveSession(tokenResp) {
  localStorage.setItem(AUTH_TOKEN_KEY, tokenResp.access_token);
  localStorage.setItem(AUTH_USER_KEY, JSON.stringify(tokenResp.user));
}

function clearSession() {
  localStorage.removeItem(AUTH_TOKEN_KEY);
  localStorage.removeItem(AUTH_USER_KEY);
}

function authHeaders() {
  const token = getToken();
  return token ? { 'Authorization': `Bearer ${token}` } : {};
}

// ── Auth Modal Controller ──────────────────────────────────────────────────

const authModal = {
  overlay: null,

  init() {
    this.overlay = document.getElementById('authOverlay');
    if (this.overlay) {
      // Backdrop click closes the modal
      this.overlay.addEventListener('click', (e) => {
        if (e.target === this.overlay) this.hide();
      });
    }

    // Always update auth UI state
    updateAuthUI();

    // Auto-prompt login on first load if no token and not previously dismissed
    if (!getToken()) {
      if (!sessionStorage.getItem('qm_auth_dismissed')) {
        setTimeout(() => this.show('login'), 300);
      }
    }
  },

  show(tab = 'login') {
    if (!this.overlay) {
      this.overlay = document.getElementById('authOverlay');
    }
    if (!this.overlay) return;
    this.overlay.style.display = 'flex';
    this.switchTab(tab);
  },

  hide() {
    sessionStorage.setItem('qm_auth_dismissed', '1');
    if (!this.overlay) {
      this.overlay = document.getElementById('authOverlay');
    }
    if (this.overlay) this.overlay.style.display = 'none';
  },

  switchTab(tab) {
    const loginForm    = document.getElementById('loginForm');
    const registerForm = document.getElementById('registerForm');
    const forgotForm   = document.getElementById('forgotForm');
    const tabLogin     = document.getElementById('tabLogin');
    const tabRegister  = document.getElementById('tabRegister');

    if (loginForm)    loginForm.style.display    = tab === 'login'    ? 'block' : 'none';
    if (registerForm) registerForm.style.display = tab === 'register' ? 'block' : 'none';
    if (forgotForm)   forgotForm.style.display   = tab === 'forgot'   ? 'block' : 'none';

    if (tabLogin)    tabLogin.classList.toggle('active', tab === 'login');
    if (tabRegister) tabRegister.classList.toggle('active', tab === 'register');
  },

  showForgotPassword() {
    this.switchTab('forgot');
  },

  togglePassword(inputId, btn) {
    const inp = document.getElementById(inputId);
    if (!inp) return;
    const isPassword = inp.type === 'password';
    inp.type = isPassword ? 'text' : 'password';
    if (btn) btn.textContent = isPassword ? '🙈' : '👁️';
  },

  updateStrength(pw) {
    const wrap = document.getElementById('pwStrengthWrap');
    const fill = document.getElementById('pwStrengthFill');
    const text = document.getElementById('pwStrengthText');
    if (!wrap || !fill || !text) return;

    if (!pw) {
      wrap.style.display = 'none';
      return;
    }
    wrap.style.display = 'flex';

    let score = 0;
    if (pw.length >= 8) score++;
    if (/[A-Z]/.test(pw)) score++;
    if (/[0-9]/.test(pw)) score++;
    if (/[^A-Za-z0-9]/.test(pw)) score++;

    const levels = [
      { label: 'Weak',   color: '#ef4444', width: '25%' },
      { label: 'Fair',   color: '#f59e0b', width: '50%' },
      { label: 'Good',   color: '#3b82f6', width: '75%' },
      { label: 'Strong', color: '#10b981', width: '100%' },
    ];
    const lvl = levels[Math.max(0, Math.min(score - 1, 3))];
    fill.style.width = lvl.width;
    fill.style.background = lvl.color;
    text.textContent = lvl.label;
    text.style.color = lvl.color;
  },

  skipAuth() {
    this.hide();
    if (typeof showToast === 'function') {
      showToast('Running in Demo Mode — sign in anytime from the top bar.', 'info');
    }
  },

  async handleLogin(e) {
    e.preventDefault();
    const btn   = document.getElementById('loginSubmitBtn');
    const error = document.getElementById('loginError');
    const email    = document.getElementById('loginEmail').value.trim();
    const password = document.getElementById('loginPassword').value;

    if (btn) {
      btn.textContent = 'Signing in…';
      btn.disabled = true;
    }
    if (error) error.style.display = 'none';

    try {
      const resp = await fetch(`${AUTH_API_BASE}/auth/login`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ email, password }),
      });
      const data = await resp.json();
      if (!resp.ok) {
        if (error) {
          error.textContent = data.detail || 'Login failed. Please check your credentials.';
          error.style.display = 'block';
        }
        return;
      }
      saveSession(data);
      this.hide();
      updateAuthUI();
      if (typeof showToast === 'function') {
        showToast(`Welcome back, ${data.user.full_name || data.user.email}! 👋`, 'success');
      }
    } catch (err) {
      if (error) {
        error.textContent = 'Network error. Please try again.';
        error.style.display = 'block';
      }
    } finally {
      if (btn) {
        btn.textContent = 'Sign In';
        btn.disabled = false;
      }
    }
  },

  async handleRegister(e) {
    e.preventDefault();
    const btn   = document.getElementById('registerSubmitBtn');
    const error = document.getElementById('registerError');
    const name     = document.getElementById('regName').value.trim();
    const email    = document.getElementById('regEmail').value.trim();
    const password = document.getElementById('regPassword').value;

    if (password.length < 8) {
      if (error) {
        error.textContent = 'Password must be at least 8 characters.';
        error.style.display = 'block';
      }
      return;
    }

    if (btn) {
      btn.textContent = 'Creating account…';
      btn.disabled = true;
    }
    if (error) error.style.display = 'none';

    try {
      const resp = await fetch(`${AUTH_API_BASE}/auth/register`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ full_name: name, email, password }),
      });
      const data = await resp.json();
      if (!resp.ok) {
        if (error) {
          error.textContent = data.detail || 'Registration failed.';
          error.style.display = 'block';
        }
        return;
      }
      saveSession(data);
      this.hide();
      updateAuthUI();
      const roleMsg = data.user.role === 'admin' ? 'You are the first user — Admin role granted! 🎉' : 'Account created!';
      if (typeof showToast === 'function') {
        showToast(`Welcome, ${data.user.full_name || data.user.email}! ${roleMsg}`, 'success');
      }
    } catch (err) {
      if (error) {
        error.textContent = 'Network error. Please try again.';
        error.style.display = 'block';
      }
    } finally {
      if (btn) {
        btn.textContent = 'Create Account';
        btn.disabled = false;
      }
    }
  },

  async handleForgotPassword(e) {
    e.preventDefault();
    const errorEl   = document.getElementById('forgotError');
    const successEl = document.getElementById('forgotSuccess');
    const email     = document.getElementById('forgotEmail').value.trim();

    if (errorEl) errorEl.style.display = 'none';
    if (successEl) successEl.style.display = 'none';

    try {
      const resp = await fetch(`${AUTH_API_BASE}/auth/forgot-password`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ email }),
      });
      const data = await resp.json();
      if (successEl) {
        successEl.textContent = data.reset_token
          ? `Reset token (dev mode): ${data.reset_token}`
          : (data.message || 'If the email exists, a reset token has been generated.');
        successEl.style.display = 'block';
      }
    } catch {
      if (errorEl) {
        errorEl.textContent = 'Network error. Please try again.';
        errorEl.style.display = 'block';
      }
    }
  },
};

// ── Update UI After Login/Logout ──────────────────────────────────────────

function updateAuthUI() {
  const user = getUser();
  const token = getToken();

  // Topbar elements
  const topbarAuth          = document.getElementById('topbarAuth');
  const topbarUsername      = document.getElementById('topbarUsername');
  const topbarRoleBadge     = document.getElementById('topbarRoleBadge');
  const topbarLoginBtnGuest = document.getElementById('topbarLoginBtnGuest');

  // Sidebar user info
  const authUserInfo = document.getElementById('authUserInfo');
  const authAvatar   = document.getElementById('authAvatar');
  const authUserName = document.getElementById('authUserName');
  const authUserRole = document.getElementById('authUserRole');

  // Team nav item
  const teamNavItem  = document.getElementById('teamNavItem');

  if (token && user) {
    // Logged in
    if (topbarAuth) topbarAuth.style.display = 'flex';
    if (topbarLoginBtnGuest) topbarLoginBtnGuest.style.display = 'none';
    if (topbarUsername) topbarUsername.textContent = user.full_name || user.email;
    if (topbarRoleBadge) {
      topbarRoleBadge.textContent = user.role;
      topbarRoleBadge.className = `topbar-role-badge ${user.role}`;
    }
    if (authUserInfo) authUserInfo.style.display = 'flex';
    if (authAvatar) authAvatar.textContent = (user.full_name || user.email).charAt(0).toUpperCase();
    if (authUserName) authUserName.textContent = user.full_name || user.email;
    if (authUserRole) authUserRole.textContent = user.role;
    if (teamNavItem) teamNavItem.style.display = user.role === 'admin' ? 'flex' : 'none';
  } else {
    // Guest / Demo mode
    if (topbarAuth) topbarAuth.style.display = 'none';
    if (topbarLoginBtnGuest) topbarLoginBtnGuest.style.display = 'inline-flex';
    if (authUserInfo) authUserInfo.style.display = 'none';
    if (teamNavItem) teamNavItem.style.display = 'none';
  }
}

// ── Logout ─────────────────────────────────────────────────────────────────

function logout() {
  clearSession();
  updateAuthUI();
  if (typeof showToast === 'function') {
    showToast('Signed out successfully.', 'info');
  }
  setTimeout(() => authModal.show('login'), 300);
}

// ── Team Page Controller (Admin Only) ───────────────────────────────────────

const teamPage = {
  async load() {
    const listEl = document.getElementById('teamMembersList');
    if (!listEl) return;
    listEl.innerHTML = '<p style="color:var(--text-secondary)">Loading team members…</p>';
    try {
      const resp = await fetch(`${AUTH_API_BASE}/auth/users`, {
        headers: { ...authHeaders() },
      });
      if (resp.status === 403) {
        listEl.innerHTML = '<p style="color:#ef4444">Access denied — Admin only.</p>';
        return;
      }
      const users = await resp.json();
      if (!users.length) {
        listEl.innerHTML = '<p style="color:var(--text-secondary)">No team members yet.</p>';
        return;
      }
      listEl.innerHTML = users.map(u => `
        <div class="team-member-row">
          <div class="team-member-avatar">${(u.full_name || u.email).charAt(0).toUpperCase()}</div>
          <div class="team-member-info">
            <div class="team-member-name">${authEscape(u.full_name || '—')}</div>
            <div class="team-member-email">${authEscape(u.email)}</div>
          </div>
          <span class="team-member-role role-${u.role}">${u.role}</span>
          <span class="team-member-status">${u.is_active ? '🟢 Active' : '🔴 Inactive'}</span>
        </div>
      `).join('');
    } catch {
      listEl.innerHTML = '<p style="color:#ef4444">Failed to load team members.</p>';
    }
  },

  async handleInvite(e) {
    e.preventDefault();
    const errorEl   = document.getElementById('inviteError');
    const successEl = document.getElementById('inviteSuccess');
    if (errorEl) errorEl.style.display = 'none';
    if (successEl) successEl.style.display = 'none';

    const payload = {
      full_name: document.getElementById('inviteName').value.trim(),
      email:     document.getElementById('inviteEmail').value.trim(),
      role:      document.getElementById('inviteRole').value,
    };

    try {
      const resp = await fetch(`${AUTH_API_BASE}/auth/invite`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', ...authHeaders() },
        body: JSON.stringify(payload),
      });
      const data = await resp.json();
      if (!resp.ok) {
        if (errorEl) {
          errorEl.textContent = data.detail || 'Invite failed.';
          errorEl.style.display = 'block';
        }
        return;
      }
      if (successEl) {
        successEl.textContent = `✅ ${data.email} invited as ${data.role}.`;
        successEl.style.display = 'block';
      }
      document.getElementById('inviteForm').reset();
      await this.load();
    } catch {
      if (errorEl) {
        errorEl.textContent = 'Network error.';
        errorEl.style.display = 'block';
      }
    }
  },
};

function authEscape(str) {
  return String(str || '')
    .replace(/&/g,'&amp;')
    .replace(/</g,'&lt;')
    .replace(/>/g,'&gt;')
    .replace(/"/g,'&quot;');
}

// ── Global window exports ──────────────────────────────────────────────────
window.authModal    = authModal;
window.teamPage     = teamPage;
window.updateAuthUI = updateAuthUI;
window.logout       = logout;
window.getToken     = getToken;
window.getUser      = getUser;
window.authHeaders  = authHeaders;

// ── Bootstrap ──────────────────────────────────────────────────────────────
document.addEventListener('DOMContentLoaded', () => {
  const logoutBtn = document.getElementById('logoutBtn');
  if (logoutBtn) logoutBtn.addEventListener('click', logout);

  authModal.init();

  document.querySelectorAll('.nav-item[data-page="team"]').forEach(el => {
    el.addEventListener('click', () => teamPage.load());
  });
});
