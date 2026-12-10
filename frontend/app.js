/* =============================================================================
   FlowPilot RAG & HITL Console
   Vanilla ES2020. No framework, no build step.
   Talks directly to FastAPI routes registered on `app`.
   ========================================================================== */

'use strict';

(function () {
  const HISTORY_FILTERS = [
    ['ALL', 'All'],
    ['PENDING', 'Pending'],
    ['APPROVED', 'Approved'],
    ['REJECTED', 'Rejected'],
    ['EXPIRED', 'Expired'],
  ];

  const state = {
    token: sessionStorage.getItem('flowpilot.token') || '',
    user: safeParse(sessionStorage.getItem('flowpilot.user')),
    route: { name: 'assistant' },
    users: [],
    documents: [],
    requests: [],
    historyFilter: 'ALL',
    historyUserFilter: 'ALL',
    // Strictly in-memory: cleared on every browser refresh.
    assistantMessages: [],
    pendingDecision: null,
    renderToken: 0,
    unauthorizedNotified: false,
  };

  /* ---------------------------------------------------------------------------
     Small utilities
     ------------------------------------------------------------------------ */
  function safeParse(raw) {
    try {
      return raw ? JSON.parse(raw) : null;
    } catch (error) {
      return null;
    }
  }

  function esc(value) {
    return String(value === null || value === undefined ? '' : value).replace(
      /[&<>"']/g,
      function (ch) {
        return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[ch];
      }
    );
  }

  function prettyStatus(value) {
    return String(value || '')
      .toLowerCase()
      .split('_')
      .filter(Boolean)
      .map(function (w) {
        return w.charAt(0).toUpperCase() + w.slice(1);
      })
      .join(' ');
  }

  function prettyRole(role) {
    if (role === 'it_team') return 'IT Team';
    if (role === 'manager') return 'Manager';
    if (role === 'admin') return 'Admin';
    return 'Employee';
  }

  function statusPill(value) {
    if (!value) return '';
    const cls = String(value).toLowerCase().replace(/_/g, '-');
    return '<span class="pill pill-' + cls + '">' + esc(prettyStatus(value)) + '</span>';
  }

  function fmtDate(iso) {
    if (!iso) return '—';
    const d = new Date(iso);
    if (Number.isNaN(d.getTime())) return '—';
    return d.toLocaleString(undefined, {
      year: 'numeric',
      month: 'short',
      day: 'numeric',
      hour: '2-digit',
      minute: '2-digit',
    });
  }

  function formatExpiry(iso) {
    if (!iso) return '';
    const d = new Date(iso);
    if (Number.isNaN(d.getTime())) return '';
    const diffMs = d.getTime() - Date.now();
    if (diffMs <= 0) return 'Expired (' + fmtDate(iso) + ')';
    const totalMinutes = Math.floor(diffMs / 60000);
    const hours = Math.floor(totalMinutes / 60);
    const minutes = totalMinutes % 60;
    const left = hours > 0 ? hours + 'h ' + minutes + 'm left' : minutes + 'm left';
    return left + ' · expires ' + fmtDate(iso);
  }

  function initials(name) {
    return String(name || '?')
      .trim()
      .split(/\s+/)
      .slice(0, 2)
      .map(function (p) {
        return p.charAt(0).toUpperCase();
      })
      .join('');
  }

  function sizeLabel(bytes) {
    const val = Number(bytes) || 0;
    if (val < 1024) return val + ' B';
    if (val < 1024 * 1024) return (val / 1024).toFixed(1) + ' KB';
    return (val / (1024 * 1024)).toFixed(1) + ' MB';
  }

  function isAdmin() {
    return Boolean(state.user && state.user.role === 'admin');
  }

  function isReviewer() {
    return Boolean(
      state.user &&
        (state.user.role === 'admin' ||
          state.user.role === 'manager' ||
          state.user.role === 'it_team')
    );
  }

  function setBusy(button, busy) {
    if (!button) return;
    button.disabled = Boolean(busy);
    button.classList.toggle('is-busy', Boolean(busy));
  }

  function setHeader(title, subtitle) {
    document.getElementById('page-title').textContent = title;
    document.getElementById('page-subtitle').textContent = subtitle || '';
  }

  function skeletonView() {
    return (
      '<div class="skeleton">' +
      '<div class="sk sk-title"></div>' +
      '<div class="sk sk-card"></div>' +
      '<div class="sk sk-card"></div>' +
      '</div>'
    );
  }

  function emptyState(title, message, actionLabel, href) {
    return (
      '<div class="empty card">' +
      '<div class="empty-icon">◇</div>' +
      '<h3>' + esc(title) + '</h3>' +
      '<p class="muted">' + esc(message) + '</p>' +
      (actionLabel && href ? '<a class="btn primary" href="' + esc(href) + '">' + esc(actionLabel) + '</a>' : '') +
      '</div>'
    );
  }

  /* ---------------------------------------------------------------------------
     Toasts
     ------------------------------------------------------------------------ */
  function toast(message, kind) {
    const host = document.getElementById('toasts');
    const item = document.createElement('div');
    item.className = 'toast toast-' + (kind || 'info');
    item.textContent = message;
    host.appendChild(item);
    window.setTimeout(function () {
      item.classList.add('leaving');
      window.setTimeout(function () {
        item.remove();
      }, 220);
    }, 3600);
  }

  /* ---------------------------------------------------------------------------
     HTTP client
     ------------------------------------------------------------------------ */
  function extractError(payload, statusCode) {
    if (!payload) return 'Request failed (HTTP ' + statusCode + ')';
    if (typeof payload.detail === 'string') return payload.detail;
    if (Array.isArray(payload.detail)) {
      return payload.detail
        .map(function (entry) {
          return entry.msg || JSON.stringify(entry);
        })
        .join('; ');
    }
    return payload.message || 'Request failed (HTTP ' + statusCode + ')';
  }

  function ApiError(message, statusCode, payload) {
    const err = new Error(message);
    err.status = statusCode;
    err.payload = payload;
    return err;
  }

  function saveSession(token, user) {
    state.token = token || '';
    state.user = user || null;
    state.unauthorizedNotified = false;
    if (token) sessionStorage.setItem('flowpilot.token', token);
    else sessionStorage.removeItem('flowpilot.token');
    if (user) sessionStorage.setItem('flowpilot.user', JSON.stringify(user));
    else sessionStorage.removeItem('flowpilot.user');
  }

  function clearSession() {
    saveSession('', null);
    state.users = [];
    state.documents = [];
    state.requests = [];
    state.assistantMessages = [];
  }

  function handleUnauthorized() {
    clearSession();
    state.unauthorizedNotified = true;
    if (location.hash !== '#/login') location.hash = '#/login';
    render();
    toast('Session expired. Please sign in again.', 'error');
  }

  async function api(path, options) {
    const opts = options || {};
    const headers = { Accept: 'application/json' };
    if (opts.body !== undefined) headers['Content-Type'] = 'application/json';
    if (state.token) headers.Authorization = 'Bearer ' + state.token;

    let response;
    try {
      response = await fetch(path, {
        method: opts.method || 'GET',
        headers: headers,
        body: opts.body !== undefined ? JSON.stringify(opts.body) : undefined,
      });
    } catch (networkError) {
      throw ApiError('Cannot reach the API server.', 0, null);
    }

    const raw = await response.text();
    let payload = null;
    if (raw) {
      try {
        payload = JSON.parse(raw);
      } catch (e) {
        payload = { detail: raw };
      }
    }
    if (response.status === 401 && path !== '/auth/login') {
      if (!state.unauthorizedNotified) handleUnauthorized();
      throw ApiError(extractError(payload, 401), 401, payload);
    }
    if (!response.ok) {
      throw ApiError(extractError(payload, response.status), response.status, payload);
    }
    return payload;
  }

  async function apiForm(path, formData) {
    const headers = { Accept: 'application/json' };
    if (state.token) headers.Authorization = 'Bearer ' + state.token;
    let response;
    try {
      response = await fetch(path, { method: 'POST', headers: headers, body: formData });
    } catch (networkError) {
      throw ApiError('Cannot reach the API server.', 0, null);
    }
    const raw = await response.text();
    let payload = null;
    if (raw) {
      try {
        payload = JSON.parse(raw);
      } catch (e) {
        payload = { detail: raw };
      }
    }
    if (response.status === 401) {
      if (!state.unauthorizedNotified) handleUnauthorized();
      throw ApiError(extractError(payload, 401), 401, payload);
    }
    if (!response.ok) {
      throw ApiError(extractError(payload, response.status), response.status, payload);
    }
    return payload;
  }

  /* ---------------------------------------------------------------------------
     Routing & Shell
     ------------------------------------------------------------------------ */
  function defaultHashForUser(user) {
    if (!user) return '#/login';
    if (user.role === 'admin') return '#/admin';
    if (user.role === 'manager' || user.role === 'it_team') return '#/requests';
    return '#/assistant';
  }

  function parseRoute() {
    const raw = String(location.hash || '').replace(/^#\/?/, '');
    const parts = raw.split('/').filter(Boolean);
    if (!parts.length) {
      if (state.user && state.user.role === 'admin') return { name: 'admin' };
      if (state.user && state.user.role === 'it_team') return { name: 'requests' };
      return { name: 'assistant' };
    }
    if (parts[0] === 'login') return { name: 'login' };
    if (parts[0] === 'signup') return { name: 'signup' };
    if (parts[0] === 'requests') return { name: 'requests' };
    if (parts[0] === 'admin') return { name: 'admin' };
    if (parts[0] === 'documents') return { name: 'documents' };
    if (parts[0] === 'history') return { name: 'history' };
    if (parts[0] === 'assistant') return { name: 'assistant' };
    return { name: 'assistant' };
  }

  function applyUserChrome() {
    const user = state.user;
    document.getElementById('user-name').textContent = user.name || user.email;
    document.getElementById('user-email').textContent = user.email;
    document.getElementById('user-role').textContent = prettyRole(user.role);
    document.getElementById('user-avatar').textContent = initials(user.name || user.email);

    const admin = isAdmin();
    const reviewer = isReviewer();
    document.getElementById('nav-requests').hidden = !reviewer;
    document.getElementById('nav-admin').hidden = !admin;
    document.getElementById('nav-documents').hidden = !admin;
    document.getElementById('nav-assistant').hidden = false;
    document.getElementById('nav-history').hidden = false;
    document.getElementById('nav-history-label').textContent = reviewer
      ? 'Request History'
      : 'My Request History';
    document.title = 'FlowPilot · ' + (user.name || 'Console');
  }

  function updateNav() {
    document.querySelectorAll('[data-nav]').forEach(function (link) {
      if (link.dataset.nav === state.route.name) {
        link.setAttribute('aria-current', 'page');
      } else {
        link.removeAttribute('aria-current');
      }
    });
  }

  async function refreshRequestBadge() {
    const badge = document.getElementById('request-badge');
    if (!badge || !state.token || !isReviewer()) {
      if (badge) badge.hidden = true;
      return;
    }
    try {
      const data = await api('/requests?status=PENDING');
      const count = (data.items || []).length;
      badge.textContent = String(count);
      badge.hidden = count === 0;
    } catch (e) {
      badge.hidden = true;
    }
  }

  function render() {
    const signedIn = Boolean(state.token && state.user);
    document.getElementById('login-view').hidden = signedIn;
    document.getElementById('shell').hidden = !signedIn;

    if (!signedIn) {
      switchAuthTab(state.route.name === 'signup' ? 'signup' : 'login');
      document.title = 'FlowPilot · Sign in';
      return;
    }

    applyUserChrome();
    updateNav();

    if (state.route.name === 'login' || state.route.name === 'signup') {
      location.hash = defaultHashForUser(state.user);
      return;
    }
    if (state.route.name === 'requests') renderRequests();
    else if (state.route.name === 'admin') renderAdmin();
    else if (state.route.name === 'documents') renderDocuments();
    else if (state.route.name === 'history') renderHistory();
    else renderAssistant();
  }

  /* ---------------------------------------------------------------------------
     Auth handlers
     ------------------------------------------------------------------------ */
  function switchAuthTab(tab) {
    const activeTab = tab === 'signup' || tab === 'manager-signup' ? tab : 'login';
    document.getElementById('login-form').hidden = activeTab !== 'login';
    document.getElementById('signup-form').hidden = activeTab !== 'signup';
    const mgrForm = document.getElementById('manager-signup-form');
    if (mgrForm) mgrForm.hidden = activeTab !== 'manager-signup';
    document.querySelectorAll('[data-action="auth-tab"]').forEach(function (btn) {
      const active = btn.dataset.tab === activeTab;
      btn.classList.toggle('active', active);
      btn.setAttribute('aria-selected', String(active));
    });
  }

  async function handleLogin(event) {
    event.preventDefault();
    const form = event.target;
    const errorBox = document.getElementById('login-error');
    const submitBtn = document.getElementById('login-submit');
    errorBox.hidden = true;

    const email = form.email.value.trim();
    const password = form.password.value;
    if (!email || !password) {
      errorBox.textContent = 'Enter both your email and password.';
      errorBox.hidden = false;
      return;
    }

    setBusy(submitBtn, true);
    try {
      const data = await api('/auth/login', {
        method: 'POST',
        body: { email: email, password: password },
      });
      saveSession(data.access_token, data.user);
      toast('Signed in as ' + data.user.name, 'success');
      location.hash = defaultHashForUser(data.user);
      state.route = parseRoute();
      render();
      refreshRequestBadge();
    } catch (err) {
      errorBox.textContent = err.message || 'Sign in failed';
      errorBox.hidden = false;
    } finally {
      setBusy(submitBtn, false);
    }
  }

  async function handleSignup(event) {
    event.preventDefault();
    const form = event.target;
    const errorBox = document.getElementById('signup-error');
    const submitBtn = document.getElementById('signup-submit');
    errorBox.hidden = true;

    const body = {
      name: form.name.value.trim(),
      email: form.email.value.trim(),
      password: form.password.value,
      department: form.department.value.trim() || null,
    };

    setBusy(submitBtn, true);
    try {
      const data = await api('/auth/signup', { method: 'POST', body: body });
      saveSession(data.access_token, data.user);
      toast('Account created (' + prettyRole(data.user.role) + ')', 'success');
      location.hash = defaultHashForUser(data.user);
      state.route = parseRoute();
      render();
    } catch (err) {
      errorBox.textContent = err.message || 'Signup failed';
      errorBox.hidden = false;
    } finally {
      setBusy(submitBtn, false);
    }
  }

  async function handleManagerSignup(event) {
    event.preventDefault();
    const form = event.target;
    const errorBox = document.getElementById('manager-signup-error');
    const submitBtn = document.getElementById('manager-signup-submit');
    errorBox.hidden = true;

    const department = form.department.value.trim();
    if (!department) {
      errorBox.textContent = 'Department is required for manager registration.';
      errorBox.hidden = false;
      return;
    }

    const body = {
      name: form.name.value.trim(),
      email: form.email.value.trim(),
      password: form.password.value,
      department: department,
      manager_code: form.manager_code.value.trim() || null,
    };

    setBusy(submitBtn, true);
    try {
      const data = await api('/auth/register-manager', { method: 'POST', body: body });
      saveSession(data.access_token, data.user);
      toast('Registered as ' + department + ' Manager', 'success');
      location.hash = defaultHashForUser(data.user);
      state.route = parseRoute();
      render();
      refreshRequestBadge();
    } catch (err) {
      errorBox.textContent = err.message || 'Manager registration failed';
      errorBox.hidden = false;
    } finally {
      setBusy(submitBtn, false);
    }
  }

  /* ---------------------------------------------------------------------------
     View: Admin Dashboard & Role Management (#/admin)
     ------------------------------------------------------------------------ */
  async function renderAdmin() {
    if (!isAdmin()) {
      location.hash = defaultHashForUser(state.user);
      return;
    }
    const main = document.getElementById('main');
    const token = ++state.renderToken;
    setHeader(
      'Admin Dashboard',
      'Overview, user directory, created dates and role assignment (Employee, IT Team, Admin)'
    );
    main.innerHTML = skeletonView();

    try {
      const results = await Promise.all([
        api('/admin/users'),
        api('/documents'),
        api('/requests'),
      ]);
      if (token !== state.renderToken) return;
      state.users = results[0].items || [];
      state.documents = results[1].items || [];
      state.requests = results[2].items || [];

      const totalChunks = state.documents.reduce(function (sum, doc) {
        return sum + (doc.chunk_count || 0);
      }, 0);
      const pendingCount = state.requests.filter(function (r) {
        return r.status === 'PENDING';
      }).length;
      const approvedCount = state.requests.filter(function (r) {
        return r.status === 'APPROVED';
      }).length;

      main.innerHTML =
        '<div class="stat-grid">' +
          '<div class="stat"><span class="stat-label">Active Users</span><strong class="stat-value">' + state.users.length + '</strong><span class="stat-sub">Admin, IT Team, Employee</span></div>' +
          '<div class="stat"><span class="stat-label">Knowledge Docs</span><strong class="stat-value">' + state.documents.length + '</strong><span class="stat-sub">' + totalChunks + ' ChromaDB chunks</span></div>' +
          '<div class="stat"><span class="stat-label">Pending HITL</span><strong class="stat-value">' + pendingCount + '</strong><span class="stat-sub">24-hour approval window</span></div>' +
          '<div class="stat"><span class="stat-label">Approved HITL</span><strong class="stat-value">' + approvedCount + '</strong><span class="stat-sub">Verified resolutions</span></div>' +
        '</div>' +
        '<section class="section">' +
          '<div class="section-head"><h2>User &amp; Role Management</h2></div>' +
          '<div class="table-wrap card"><table class="table"><thead><tr>' +
            '<th>Name</th><th>Email</th><th>Department</th><th>Created Date</th><th>Role</th><th></th>' +
          '</tr></thead><tbody>' +
          state.users.map(function (u) {
            const isSelf = state.user && u.user_id === state.user.user_id;
            const roleSelect =
              '<select class="role-select" data-action="change-role" data-user-id="' + esc(u.user_id) + '"' + (isSelf ? ' disabled' : '') + '>' +
                ['employee', 'manager', 'it_team', 'admin'].map(function (r) {
                  return '<option value="' + r + '"' + (u.role === r ? ' selected' : '') + '>' + prettyRole(r) + '</option>';
                }).join('') +
              '</select>';
            const delBtn = isSelf || u.role === 'admin'
              ? '<span class="faint">Protected</span>'
              : '<button class="btn sm danger ghost" data-action="remove-user" data-user-id="' + esc(u.user_id) + '" data-user-name="' + esc(u.name) + '">Remove</button>';
            return (
              '<tr>' +
                '<td><strong>' + esc(u.name) + '</strong>' + (isSelf ? ' <span class="pill pill-ready">You</span>' : '') + '</td>' +
                '<td class="mono">' + esc(u.email) + '</td>' +
                '<td>' + esc(u.department || '—') + '</td>' +
                '<td>' + esc(fmtDate(u.created_at)) + '</td>' +
                '<td>' + roleSelect + '</td>' +
                '<td class="cell-actions">' + delBtn + '</td>' +
              '</tr>'
            );
          }).join('') +
          '</tbody></table></div>' +
        '</section>';
    } catch (err) {
      if (token !== state.renderToken) return;
      main.innerHTML = '<div class="card panel-danger"><p>' + esc(err.message) + '</p></div>';
    }
  }

  /* ---------------------------------------------------------------------------
     View: Admin Document Management (#/documents)
     ------------------------------------------------------------------------ */
  async function renderDocuments() {
    if (!isAdmin()) {
      location.hash = defaultHashForUser(state.user);
      return;
    }
    const main = document.getElementById('main');
    const token = ++state.renderToken;
    setHeader(
      'Documents (ChromaDB)',
      'Push shared documents for chunking and cosine-similarity querying in the Assistant'
    );
    main.innerHTML = skeletonView();

    try {
      const data = await api('/documents');
      if (token !== state.renderToken) return;
      state.documents = data.items || [];

      const uploadCard =
        '<form id="doc-upload-form" class="card stack-sm">' +
          '<h3>Push document to ChromaDB</h3>' +
          '<p class="muted">Text is extracted, split into overlapping chunks, embedded, and indexed with cosine distance.</p>' +
          '<div class="draft-grid">' +
            '<label class="field"><span>Title <em class="faint">(optional)</em></span>' +
              '<input id="doc-title" name="title" type="text" maxlength="240" placeholder="IT Security Policy" /></label>' +
            '<label class="field"><span>Document file (PDF, DOCX, TXT, MD, CSV, JSON)</span>' +
              '<input id="doc-file" name="file" type="file" required accept=".pdf,.docx,.txt,.md,.markdown,.csv,.json,.log,.html,.htm,.xml" /></label>' +
          '</div>' +
          '<div class="form-actions">' +
            '<button class="btn primary" type="submit" id="doc-upload-btn">' +
              '<span class="btn-label">Upload &amp; Index Chunks</span><span class="spinner" aria-hidden="true"></span>' +
            '</button>' +
          '</div>' +
        '</form>';

      const listHtml = state.documents.length
        ? '<div class="doc-grid">' + state.documents.map(function (doc) {
            return (
              '<article class="card doc-card">' +
                '<div class="request-head">' +
                  '<div><strong>' + esc(doc.title) + '</strong><p class="row-sub mono">' + esc(doc.filename) + '</p></div>' +
                  '<span class="pill pill-approved">' + esc(doc.chunk_count) + ' chunks</span>' +
                '</div>' +
                '<p class="muted">Size: ' + esc(sizeLabel(doc.size_bytes)) + ' · Uploaded: ' + esc(fmtDate(doc.created_at)) + '</p>' +
                '<div class="request-actions">' +
                  '<button class="btn sm danger ghost" data-action="delete-doc" data-id="' + esc(doc.document_id) + '" data-title="' + esc(doc.title) + '">Delete</button>' +
                '</div>' +
              '</article>'
            );
          }).join('') + '</div>'
        : emptyState('No documents uploaded yet', 'Push a document above so users can query it via ChromaDB.');

      main.innerHTML = uploadCard + '<section class="section"><h2>Indexed Documents (' + state.documents.length + ')</h2>' + listHtml + '</section>';
    } catch (err) {
      if (token !== state.renderToken) return;
      main.innerHTML = '<div class="card panel-danger"><p>' + esc(err.message) + '</p></div>';
    }
  }

  /* ---------------------------------------------------------------------------
     View: Assistant Chat (#/assistant) — cleared on refresh
     ------------------------------------------------------------------------ */
  function approvalButtonsHtml(req) {
    if (!isReviewer() || req.status !== 'PENDING') return '';
    const isSelf = state.user && req.user_id === state.user.user_id && !isAdmin();
    if (isSelf) return '<span class="muted">You cannot decide your own request.</span>';
    return (
      '<button class="btn sm primary" data-action="open-decision" data-decision="APPROVED" data-id="' + esc(req.request_id) + '">Approve</button>' +
      '<button class="btn sm danger ghost" data-action="open-decision" data-decision="REJECTED" data-id="' + esc(req.request_id) + '">Reject</button>'
    );
  }

  function approvalStatusMessage(req) {
    if (!req) return '';
    if (req.status === 'PENDING') return 'Waiting for approval · ' + formatExpiry(req.expires_at);
    if (req.status === 'EXPIRED') return 'Expired (24-hour approval window elapsed)';
    const by = req.decided_by_name || req.decided_by_email || 'Admin';
    const note = (req.decision_note || req.approved_answer || '').trim();
    if (req.status === 'APPROVED') {
      return note ? 'Approved by ' + by + ': ' + note : 'Approved by ' + by + '. Request has been approved.';
    }
    return note ? 'Rejected by ' + by + ': ' + note : 'Rejected by ' + by + '.';
  }

  function approvalPanelClass(status) {
    if (status === 'APPROVED') return 'panel-success';
    if (status === 'REJECTED') return 'panel-danger';
    return 'panel-warn';
  }

  function renderInlineApprovalsList(items) {
    const host = document.getElementById('assistant-approvals-section');
    if (!host) return;
    if (!items.length) {
      host.innerHTML = '';
      return;
    }
    const reviewer = isReviewer();
    host.innerHTML =
      '<div class="section-head"><h2>' + (reviewer ? 'Pending &amp; Recent Approvals' : 'My Approval Requests') + '</h2>' +
      '<span class="hint muted">Handled right here — no separate tab needed</span></div>' +
      '<div class="approvals-list">' + items.slice(0, 8).map(function (req) {
        const actions = approvalButtonsHtml(req);
        const statusMsg = req.status === 'PENDING' ? '' : '<div class="' + approvalPanelClass(req.status) + '" style="padding:8px 10px;border-radius:8px;margin-top:8px;">' + esc(approvalStatusMessage(req)) + '</div>';
        return (
          '<article class="card approval-card">' +
            '<div class="approval-head">' +
              '<div>' +
                '<div class="approval-title"><strong>' + esc(req.title) + '</strong> ' + statusPill(req.status) + '</div>' +
                '<p class="approval-sub muted">' +
                  (reviewer ? esc(req.user_name || req.user_email) + ' · ' : '') +
                  esc(fmtDate(req.created_at)) +
                  (req.status === 'PENDING' ? ' · ' + esc(formatExpiry(req.expires_at)) : '') +
                '</p>' +
              '</div>' +
            '</div>' +
            '<p class="approval-desc">' + esc(req.question) + '</p>' +
            statusMsg +
            (actions ? '<div class="approval-actions">' + actions + '</div>' : '') +
          '</article>'
        );
      }).join('') + '</div>';
  }

  async function loadAssistantApprovals() {
    const token = state.renderToken;
    try {
      const data = await api('/requests?limit=20');
      if (token !== state.renderToken || state.route.name !== 'assistant') return;
      state.requests = data.items || [];
      renderInlineApprovalsList(state.requests);
    } catch (e) {
      // Non-fatal in chat view
    }
  }

  function renderAssistant() {
    setHeader(
      'Assistant',
      'Ask questions or request approvals (laptop, credentials, access) in one place'
    );
    const main = document.getElementById('main');

    const messagesHtml = state.assistantMessages.length
      ? state.assistantMessages.map(function (msg, idx) {
          if (msg.role === 'user') {
            return (
              '<div class="chat-msg user">' +
                '<span class="chat-role">You</span>' +
                '<div class="chat-body">' + esc(msg.text) + '</div>' +
              '</div>'
            );
          }
          const sourcesHtml = (msg.sources || []).length
            ? '<details class="json-details"><summary>Retrieved ChromaDB Chunks (' + msg.sources.length + ')</summary><ul class="source-list">' +
                msg.sources.map(function (s, i) {
                  const pct = s.score !== null && s.score !== undefined ? Math.round(s.score * 100) + '% cosine match' : 'match';
                  const tag = s.source_type === 'approved_answer' ? 'Human-approved answer' : 'Document chunk';
                  return (
                    '<li class="source-item">' +
                      '<div class="source-head"><strong>[' + (i + 1) + '] ' + esc(s.title || 'Chunk') + '</strong><span class="muted">' + esc(tag + ' · ' + pct) + '</span></div>' +
                      '<p class="muted">' + esc(s.snippet) + '</p>' +
                    '</li>'
                  );
                }).join('') +
              '</ul></details>'
            : '';

          const chunksHtml = (msg.answerChunks || []).length
            ? '<details class="json-details"><summary>Answer Chunks (' + msg.answerChunks.length + ')</summary><ul class="source-list">' +
                msg.answerChunks.map(function (chunk, ci) {
                  return '<li class="source-item"><strong>Chunk ' + (ci + 1) + '</strong><p class="muted">' + esc(chunk) + '</p></li>';
                }).join('') +
              '</ul></details>'
            : '';

          const liveReq = msg.approvalRequest
            ? (state.requests.find(function (r) { return r.request_id === msg.approvalRequest.request_id; }) || msg.approvalRequest)
            : null;
          const approvalBox = liveReq
            ? '<div class="' + approvalPanelClass(liveReq.status) + '" style="padding:10px 12px;border-radius:10px;margin-top:8px;">' +
                '<div class="request-head"><strong>' + (liveReq.status === 'PENDING' ? 'Waiting for Approval: ' : 'Approval Status: ') + esc(msg.approvalReason || 'Request') + '</strong> ' + statusPill(liveReq.status) + '</div>' +
                '<p style="margin-top:4px;white-space:pre-wrap;">' + esc(approvalStatusMessage(liveReq)) + '</p>' +
                (approvalButtonsHtml(liveReq) ? '<div class="approval-actions">' + approvalButtonsHtml(liveReq) + '</div>' : '') +
              '</div>'
            : '';

          const escalateBtn = (msg.requiresApproval || msg.answerSource === 'approval_update')
            ? ''
            : '<button class="btn sm ghost" data-action="escalate-qa" data-index="' + idx + '">Send for Human Review (HITL)</button>';

          return (
            '<div class="chat-msg">' +
              '<div class="request-head">' +
                '<span class="chat-role">Assistant <em class="faint">(' + esc(msg.answerSource || 'rag') + ')</em></span>' +
                escalateBtn +
              '</div>' +
              '<div class="chat-body answer-copy" style="white-space:pre-wrap;">' + esc(msg.text) + '</div>' +
              approvalBox +
              chunksHtml +
              sourcesHtml +
            '</div>'
          );
        }).join('')
      : '<div class="chat-empty"><p class="muted">Ask any question or type a request like "I need a laptop assigned" or "I need AWS credentials" — approval requests are handled right here without switching tabs.</p></div>';

    main.innerHTML =
      '<div class="card assistant-card">' +
        '<div class="chat-log" id="chat-log">' + messagesHtml + '</div>' +
        '<form id="assistant-form" class="assistant-form">' +
          '<label class="field">' +
            '<span>Ask a question or request approval</span>' +
            '<textarea id="assistant-input" rows="2" required minlength="2" placeholder="Ask about policies, or request a laptop assignment / credentials…"></textarea>' +
          '</label>' +
          '<div class="form-actions">' +
            '<button class="btn ghost" type="button" data-action="clear-chat">Clear Chat</button>' +
            '<button class="btn primary" type="submit" id="assistant-submit">' +
              '<span class="btn-label">Ask Assistant</span><span class="spinner" aria-hidden="true"></span>' +
            '</button>' +
          '</div>' +
        '</form>' +
      '</div>' +
      '<section class="section" id="assistant-approvals-section"></section>';

    const log = document.getElementById('chat-log');
    if (log) log.scrollTop = log.scrollHeight;
    renderInlineApprovalsList(state.requests);
    loadAssistantApprovals();
  }

  /* ---------------------------------------------------------------------------
     View: Pending HITL Requests Portal (#/requests) — Admin & IT Team
     ------------------------------------------------------------------------ */
  async function renderRequests() {
    if (!isReviewer()) {
      location.hash = '#/assistant';
      return;
    }
    const main = document.getElementById('main');
    const token = ++state.renderToken;
    setHeader(
      'HITL (Human-in-the-Loop)',
      'All pending requests and Q&A reviews awaiting human decision (24-hour expiry)'
    );
    main.innerHTML = skeletonView();

    try {
      const data = await api('/requests?status=PENDING');
      if (token !== state.renderToken) return;
      const items = data.items || [];
      refreshRequestBadge();

      if (!items.length) {
        main.innerHTML = emptyState(
          'No pending requests',
          'Requests submitted by users or escalated from Assistant will appear here with a 24-hour expiry.',
          'View Request History',
          '#/history'
        );
        return;
      }

      main.innerHTML = '<div class="approvals-list">' + items.map(function (req) {
        const typeLabel = req.request_type === 'qa_review' ? 'Q&A Review' : 'General Request';
        return (
          '<article class="card approval-card">' +
            '<div class="approval-head">' +
              '<div>' +
                '<div class="approval-title"><strong>' + esc(req.title) + '</strong> ' + statusPill(req.status) + ' <span class="pill pill-ready">' + esc(typeLabel) + '</span></div>' +
                '<p class="approval-sub muted">From ' + esc(req.user_name || req.user_email) + ' · Submitted ' + esc(fmtDate(req.created_at)) + '</p>' +
              '</div>' +
              '<span class="pill pill-waiting-for-approval">' + esc(formatExpiry(req.expires_at)) + '</span>' +
            '</div>' +
            '<p class="approval-desc"><strong>Question / Request:</strong> ' + esc(req.question) + '</p>' +
            (req.proposed_answer
              ? '<div class="panel-info" style="padding:10px 12px;border-radius:10px;"><strong>Proposed AI Answer:</strong><p class="muted" style="margin-top:4px;white-space:pre-wrap;">' + esc(req.proposed_answer) + '</p></div>'
              : '') +
            '<div class="approval-actions">' + approvalButtonsHtml(req) + '</div>' +
          '</article>'
        );
      }).join('') + '</div>';
      state.requests = items;
    } catch (err) {
      if (token !== state.renderToken) return;
      main.innerHTML = '<div class="card panel-danger"><p>' + esc(err.message) + '</p></div>';
    }
  }

  /* ---------------------------------------------------------------------------
     View: Request History (#/history) — Own for Employee, All + User Filter for Admin/IT
     ------------------------------------------------------------------------ */
  async function renderHistory() {
    const reviewer = isReviewer();
    const admin = isAdmin();
    const main = document.getElementById('main');
    const token = ++state.renderToken;
    setHeader(
      reviewer ? 'Request History' : 'My Request History',
      reviewer
        ? 'All users’ HITL requests with user & status filters'
        : 'Submit a request for human approval and track your own history'
    );
    main.innerHTML = skeletonView();

    try {
      const params = [];
      if (state.historyFilter !== 'ALL') params.push('status=' + encodeURIComponent(state.historyFilter));
      if (reviewer && state.historyUserFilter !== 'ALL') params.push('user_id=' + encodeURIComponent(state.historyUserFilter));
      const query = params.length ? '?' + params.join('&') : '';

      const calls = [api('/requests' + query)];
      if (admin) calls.push(api('/admin/users'));
      const results = await Promise.all(calls);
      if (token !== state.renderToken) return;

      const items = results[0].items || [];
      if (admin && results[1]) state.users = results[1].items || [];

      const createForm =
        '<form id="new-request-form" class="card stack-sm">' +
          '<h3>Submit Request for Human Approval (24h expiry)</h3>' +
          '<div class="draft-grid">' +
            '<label class="field"><span>Title <em class="faint">(optional)</em></span>' +
              '<input id="req-title" name="title" type="text" maxlength="240" placeholder="Laptop VPN Access / Policy Clarification" /></label>' +
            '<label class="field"><span>Question or Request details</span>' +
              '<input id="req-question" name="question" type="text" required minlength="2" maxlength="4000" placeholder="Describe what you need approved or answered…" /></label>' +
          '</div>' +
          '<div class="form-actions">' +
            '<button class="btn primary" type="submit" id="req-submit">' +
              '<span class="btn-label">Submit Request</span><span class="spinner" aria-hidden="true"></span>' +
            '</button>' +
          '</div>' +
        '</form>';

      const filterChips = HISTORY_FILTERS.map(function (pair) {
        return '<button type="button" class="filter-chip' + (state.historyFilter === pair[0] ? ' active' : '') + '" data-action="history-filter" data-filter="' + pair[0] + '">' + pair[1] + '</button>';
      }).join('');

      let userSelect = '';
      if (reviewer) {
        const userMap = new Map();
        state.users.forEach(function (u) {
          userMap.set(u.user_id, (u.name || u.email) + ' (' + u.email + ')');
        });
        items.forEach(function (r) {
          if (r.user_id && !userMap.has(r.user_id)) {
            userMap.set(r.user_id, (r.user_name || r.user_email || r.user_id));
          }
        });
        const opts = ['<option value="ALL"' + (state.historyUserFilter === 'ALL' ? ' selected' : '') + '>All users</option>'];
        userMap.forEach(function (label, uid) {
          opts.push('<option value="' + esc(uid) + '"' + (state.historyUserFilter === uid ? ' selected' : '') + '>' + esc(label) + '</option>');
        });
        userSelect = '<select class="filter-select" id="history-user-select" aria-label="Filter by user">' + opts.join('') + '</select>';
      }

      const listHtml = items.length
        ? '<div class="approvals-list">' + items.map(function (req) {
            return (
              '<article class="card approval-card">' +
                '<div class="approval-head">' +
                  '<div>' +
                    '<div class="approval-title"><strong>' + esc(req.title) + '</strong> ' + statusPill(req.status) + '</div>' +
                    '<p class="approval-sub muted">' +
                      (reviewer ? 'User: ' + esc(req.user_name || req.user_email) + ' · ' : '') +
                      'Created ' + esc(fmtDate(req.created_at)) +
                      (req.status === 'PENDING' ? ' · ' + esc(formatExpiry(req.expires_at)) : '') +
                    '</p>' +
                  '</div>' +
                '</div>' +
                '<p class="approval-desc">' + esc(req.question) + '</p>' +
                (req.approved_answer
                  ? '<div class="panel-success" style="padding:10px 12px;border-radius:10px;"><strong>Human-Approved Answer (Indexed in ChromaDB Chunks):</strong><p style="margin-top:4px;white-space:pre-wrap;">' + esc(req.approved_answer) + '</p></div>'
                  : '') +
                (req.decision_note
                  ? '<p class="approval-comment muted"><strong>Reviewer note:</strong> ' + esc(req.decision_note) + ' (' + esc(req.decided_by_name || req.decided_by_email || 'Reviewer') + ' · ' + esc(fmtDate(req.decided_at)) + ')</p>'
                  : '') +
              '</article>'
            );
          }).join('') + '</div>'
        : emptyState('No requests found', 'Submitted requests will appear here.');

      main.innerHTML =
        createForm +
        '<section class="section">' +
          '<div class="filter-bar">' + filterChips + userSelect + '</div>' +
          listHtml +
        '</section>';
    } catch (err) {
      if (token !== state.renderToken) return;
      main.innerHTML = '<div class="card panel-danger"><p>' + esc(err.message) + '</p></div>';
    }
  }

  /* ---------------------------------------------------------------------------
     Decision Modal (Approve / Reject HITL)
     ------------------------------------------------------------------------ */
  function openDecisionDialog(requestId, decision) {
    const req = state.requests.find(function (r) {
      return r.request_id === requestId;
    });
    state.pendingDecision = { requestId: requestId, decision: decision };
    const isApprove = decision === 'APPROVED';
    document.getElementById('decision-title').textContent = isApprove ? 'Approve request' : 'Reject request';
    document.getElementById('decision-subtitle').textContent = req ? req.title : '';
    const answerWrap = document.getElementById('decision-answer-wrap');
    const answerInput = document.getElementById('decision-answer');
    answerWrap.hidden = !isApprove;
    answerInput.value = isApprove && req && req.proposed_answer ? req.proposed_answer : '';
    document.getElementById('decision-comment').value = '';
    const submitBtn = document.getElementById('decision-submit');
    submitBtn.className = isApprove ? 'btn primary' : 'btn danger';
    submitBtn.querySelector('.btn-label').textContent = isApprove ? 'Approve' : 'Reject';
    document.getElementById('decision-dialog').showModal();
  }

  async function handleDecisionSubmit(event) {
    event.preventDefault();
    if (!state.pendingDecision) return;
    const submitBtn = document.getElementById('decision-submit');
    const payload = {
      decision: state.pendingDecision.decision,
      note: document.getElementById('decision-comment').value.trim() || null,
      approved_answer:
        state.pendingDecision.decision === 'APPROVED'
          ? document.getElementById('decision-answer').value.trim() || null
          : null,
    };
    setBusy(submitBtn, true);
    try {
      const updated = await api(
        '/requests/' + encodeURIComponent(state.pendingDecision.requestId) + '/decide',
        { method: 'POST', body: payload }
      );
      document.getElementById('decision-dialog').close();
      state.pendingDecision = null;
      state.requests = [updated].concat(
        state.requests.filter(function (r) {
          return r.request_id !== updated.request_id;
        })
      );
      if (state.route.name === 'assistant') {
        state.assistantMessages.push({
          role: 'assistant',
          text: updated.title + ' — ' + approvalStatusMessage(updated),
          answerSource: 'approval_update',
          approvalRequest: updated,
          approvalReason: updated.title,
        });
      }
      const chunkNote = updated.answer_chunks_indexed
        ? ' (' + updated.answer_chunks_indexed + ' answer chunk(s) indexed in ChromaDB)'
        : '';
      toast('Request ' + updated.status.toLowerCase() + chunkNote, 'success');
      refreshRequestBadge();
      render();
    } catch (err) {
      toast(err.message || 'Decision failed', 'error');
    } finally {
      setBusy(submitBtn, false);
    }
  }

  /* ---------------------------------------------------------------------------
     Delegated Event Listeners
     ------------------------------------------------------------------------ */
  document.addEventListener('submit', async function (event) {
    const form = event.target;
    if (!form || !form.id) return;
    if (form.id === 'login-form') return handleLogin(event);
    if (form.id === 'signup-form') return handleSignup(event);
    if (form.id === 'manager-signup-form') return handleManagerSignup(event);
    if (form.id === 'decision-form') return handleDecisionSubmit(event);

    if (form.id === 'doc-upload-form') {
      event.preventDefault();
      const fileInput = document.getElementById('doc-file');
      const titleInput = document.getElementById('doc-title');
      const btn = document.getElementById('doc-upload-btn');
      if (!fileInput || !fileInput.files || !fileInput.files[0]) return;
      const data = new FormData();
      data.append('file', fileInput.files[0]);
      if (titleInput && titleInput.value.trim()) data.append('title', titleInput.value.trim());
      data.append('scope', 'shared');
      setBusy(btn, true);
      try {
        const doc = await apiForm('/documents', data);
        toast('Uploaded "' + doc.title + '" (' + doc.chunk_count + ' chunks)', 'success');
        renderDocuments();
      } catch (err) {
        toast(err.message || 'Upload failed', 'error');
      } finally {
        setBusy(document.getElementById('doc-upload-btn'), false);
      }
      return;
    }

    if (form.id === 'assistant-form') {
      event.preventDefault();
      const input = document.getElementById('assistant-input');
      const btn = document.getElementById('assistant-submit');
      const message = (input.value || '').trim();
      if (message.length < 2) return;
      state.assistantMessages.push({ role: 'user', text: message });
      input.value = '';
      renderAssistant();
      setBusy(document.getElementById('assistant-submit'), true);
      try {
        const res = await api('/assistant/chat', {
          method: 'POST',
          body: { message: message },
        });
        if (res.approval_request) {
          state.requests = [res.approval_request].concat(
            state.requests.filter(function (r) {
              return r.request_id !== res.approval_request.request_id;
            })
          );
          refreshRequestBadge();
          toast('Approval request submitted (' + (res.approval_reason || 'Pending') + ')', 'info');
        }
        state.assistantMessages.push({
          role: 'assistant',
          question: message,
          text: res.answer,
          answerChunks: res.answer_chunks || [],
          sources: res.sources || [],
          answerSource: res.answer_source,
          requiresApproval: Boolean(res.requires_approval),
          approvalReason: res.approval_reason || null,
          approvalRequest: res.approval_request || null,
        });
        renderAssistant();
      } catch (err) {
        toast(err.message || 'Assistant failed', 'error');
      } finally {
        setBusy(document.getElementById('assistant-submit'), false);
      }
      return;
    }

    if (form.id === 'new-request-form') {
      event.preventDefault();
      const title = document.getElementById('req-title').value.trim() || null;
      const question = document.getElementById('req-question').value.trim();
      const btn = document.getElementById('req-submit');
      if (question.length < 2) return;
      setBusy(btn, true);
      try {
        await api('/requests', {
          method: 'POST',
          body: { title: title, question: question, request_type: 'general' },
        });
        toast('Request submitted for approval (24h window)', 'success');
        refreshRequestBadge();
        renderHistory();
      } catch (err) {
        toast(err.message || 'Submit failed', 'error');
      } finally {
        setBusy(document.getElementById('req-submit'), false);
      }
    }
  });

  document.addEventListener('click', async function (event) {
    const el = event.target.closest('[data-action]');
    if (!el) return;
    const action = el.dataset.action;

    if (action === 'auth-tab') {
      switchAuthTab(el.dataset.tab);
      return;
    }
    if (action === 'logout') {
      clearSession();
      location.hash = '#/login';
      render();
      return;
    }
    if (action === 'close-decision') {
      document.getElementById('decision-dialog').close();
      state.pendingDecision = null;
      return;
    }
    if (action === 'open-decision') {
      openDecisionDialog(el.dataset.id, el.dataset.decision);
      return;
    }
    if (action === 'history-filter') {
      state.historyFilter = el.dataset.filter || 'ALL';
      renderHistory();
      return;
    }
    if (action === 'clear-chat') {
      state.assistantMessages = [];
      renderAssistant();
      return;
    }
    if (action === 'escalate-qa') {
      const msg = state.assistantMessages[Number(el.dataset.index)];
      if (!msg || !msg.question) return;
      try {
        await api('/requests', {
          method: 'POST',
          body: {
            title: 'Q&A Review: ' + msg.question.slice(0, 80),
            question: msg.question,
            proposed_answer: msg.text,
            request_type: 'qa_review',
          },
        });
        toast('Sent to Human-in-the-Loop queue (24h expiry)', 'success');
        refreshRequestBadge();
      } catch (err) {
        toast(err.message || 'Escalation failed', 'error');
      }
      return;
    }
    if (action === 'delete-doc') {
      const id = el.dataset.id;
      try {
        await api('/documents/' + encodeURIComponent(id), { method: 'DELETE' });
        toast('Deleted "' + (el.dataset.title || 'document') + '"', 'success');
        renderDocuments();
      } catch (err) {
        toast(err.message || 'Delete failed', 'error');
      }
      return;
    }
    if (action === 'remove-user') {
      const id = el.dataset.userId;
      try {
        await api('/admin/users/' + encodeURIComponent(id), { method: 'DELETE' });
        toast('Removed user "' + (el.dataset.userName || '') + '"', 'success');
        renderAdmin();
      } catch (err) {
        toast(err.message || 'Remove failed', 'error');
      }
    }
  });

  document.addEventListener('change', async function (event) {
    const el = event.target;
    if (!el) return;
    if (el.id === 'history-user-select') {
      state.historyUserFilter = el.value || 'ALL';
      renderHistory();
      return;
    }
    if (el.dataset.action === 'change-role') {
      const userId = el.dataset.userId;
      const role = el.value;
      try {
        const updated = await api('/admin/users/' + encodeURIComponent(userId) + '/role', {
          method: 'PATCH',
          body: { role: role },
        });
        toast('Updated ' + updated.name + ' to ' + prettyRole(updated.role), 'success');
        renderAdmin();
      } catch (err) {
        toast(err.message || 'Role update failed', 'error');
        renderAdmin();
      }
    }
  });

  window.addEventListener('hashchange', function () {
    state.route = parseRoute();
    render();
  });

  async function boot() {
    if (state.token) {
      try {
        const me = await api('/auth/me');
        saveSession(state.token, me.user);
      } catch (err) {
        clearSession();
      }
    }
    state.route = parseRoute();
    render();
    refreshRequestBadge();
  }

  boot();
})();
