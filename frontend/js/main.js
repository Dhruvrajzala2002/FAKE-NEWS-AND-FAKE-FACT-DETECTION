/* Shared utilities, navigation toggle, and health status for FactMatch India */

(function () {
  "use strict";

  function escapeHtml(value) {
    if (value === null || value === undefined) return "";
    return String(value)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function formatDate(isoStr) {
    if (!isoStr) return "N/A";
    const normalized = isoStr.includes("T") ? isoStr : isoStr.replace(" ", "T") + "Z";
    const d = new Date(normalized);
    if (Number.isNaN(d.getTime())) return isoStr;
    return d.toLocaleString(undefined, {
      year: "numeric",
      month: "short",
      day: "2-digit",
      hour: "2-digit",
      minute: "2-digit",
    });
  }

  function statusBadgeHtml(status) {
    if (status === "Matched") {
      return '<span class="badge badge-green">Matched</span>';
    }
    if (status === "No Match") {
      return '<span class="badge badge-orange">No Match</span>';
    }
    if (status === "Not a Claim") {
      return '<span class="badge badge-slate">Not a Claim</span>';
    }
    return '<span class="badge badge-red">' + escapeHtml(status || "Error") + "</span>";
  }

  function verdictBadgeHtml(verdict) {
    if (!verdict) return '<span class="badge badge-slate">N/A</span>';
    const lower = verdict.toLowerCase();
    if (lower.includes("false") || lower.includes("fake")) {
      return '<span class="badge badge-red">' + escapeHtml(verdict) + "</span>";
    }
    if (lower.includes("mislead") || lower.includes("partly")) {
      return '<span class="badge badge-orange">' + escapeHtml(verdict) + "</span>";
    }
    if (lower.includes("true") || lower.includes("accurate")) {
      return '<span class="badge badge-green">' + escapeHtml(verdict) + "</span>";
    }
    return '<span class="badge badge-blue">' + escapeHtml(verdict) + "</span>";
  }

  function formatSimilarityScore(score) {
    if (score === null || score === undefined || Number.isNaN(Number(score))) return "N/A";
    return (Number(score) * 100).toFixed(1) + "%";
  }

  function formatProcessingTime(ms) {
    if (ms === null || ms === undefined || Number.isNaN(Number(ms))) return "N/A";
    return Number(ms).toFixed(0) + " ms";
  }

  async function apiFetch(url, options) {
    const opts = Object.assign({}, options || {});
    const headers = new Headers(opts.headers || {});
    const token = localStorage.getItem(TOKEN_KEY);
    if (token && !headers.has("Authorization")) {
      headers.set("Authorization", "Bearer " + token);
    }
    opts.headers = headers;

    const resp = await fetch(url, opts);
    let data = null;
    try {
      data = await resp.json();
    } catch (_) {
      data = null;
    }
    if (!resp.ok) {
      if (resp.status === 401 && url !== "/api/auth/login") {
        localStorage.removeItem(TOKEN_KEY);
        localStorage.removeItem(USER_KEY);
        if (window.location.pathname !== "/login.html" && window.location.pathname !== "/login") {
          window.location.replace("/login.html");
        }
      }
      const msg = (data && (data.detail || data.message)) || `Request failed (${resp.status})`;
      throw new Error(msg);
    }
    return data;
  }

  const NAV_ICONS = {
    "/index.html": '<svg class="nav-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="3" y="3" width="7" height="9" rx="1"></rect><rect x="14" y="3" width="7" height="5" rx="1"></rect><rect x="14" y="12" width="7" height="9" rx="1"></rect><rect x="3" y="16" width="7" height="5" rx="1"></rect></svg>',
    "/check.html": '<svg class="nav-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"></path><polyline points="14 2 14 8 20 8"></polyline><line x1="16" y1="13" x2="8" y2="13"></line><line x1="16" y1="17" x2="8" y2="17"></line></svg>',
    "/check-fact.html": '<svg class="nav-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"></path><polyline points="9 12 11 14 15 10"></polyline></svg>',
    "/result.html": '<svg class="nav-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M9 11l3 3L22 4"></path><path d="M21 12v7a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11"></path></svg>',
    "/history.html": '<svg class="nav-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="10"></circle><polyline points="12 6 12 12 16 14"></polyline></svg>',
    "/docs": '<svg class="nav-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="16 18 22 12 16 6"></polyline><polyline points="8 6 2 12 8 18"></polyline></svg>',
  };

  const TOKEN_KEY = "factmatch_auth_token";
  const USER_KEY = "factmatch_auth_user";

  function enforceTempLoginSession() {
    const path = window.location.pathname || "/";
    if (path === "/login" || path === "/login.html") return;

    const token = localStorage.getItem(TOKEN_KEY);
    if (!token) {
      window.location.replace("/login.html");
      return;
    }

    fetch("/api/auth/me", {
      headers: { Authorization: "Bearer " + token },
    })
      .then(function (resp) {
        if (!resp.ok) {
          localStorage.removeItem(TOKEN_KEY);
          localStorage.removeItem(USER_KEY);
          window.location.replace("/login.html");
        }
      })
      .catch(function () {
        // Ignore transient network errors
      });
  }

  function renderSidebarUserSession() {
    const footer = document.querySelector(".sidebar-footer");
    if (!footer || document.getElementById("sidebarLogoutBtn")) return;

    let displayName = "Demo User";
    try {
      const parsed = JSON.parse(localStorage.getItem(USER_KEY) || "null");
      if (parsed && parsed.name) displayName = parsed.name;
    } catch (_) {
      displayName = "Demo User";
    }

    const row = document.createElement("div");
    row.className = "sidebar-user-row";
    row.innerHTML =
      '<span class="sidebar-user-name">' + escapeHtml(displayName) + "</span>" +
      '<button type="button" id="sidebarLogoutBtn" class="logout-btn">Logout</button>';
    footer.appendChild(row);

    const logoutBtn = document.getElementById("sidebarLogoutBtn");
    if (logoutBtn) {
      logoutBtn.addEventListener("click", async function () {
        const token = localStorage.getItem(TOKEN_KEY);
        try {
          if (token) {
            await fetch("/api/auth/logout", {
              method: "POST",
              headers: { Authorization: "Bearer " + token },
            });
          }
        } catch (_) {
          // Proceed with local cleanup even if request fails
        }
        localStorage.removeItem(TOKEN_KEY);
        localStorage.removeItem(USER_KEY);
        window.location.replace("/login.html");
      });
    }
  }

  enforceTempLoginSession();

  function initSidebarAndHealth() {
    renderSidebarUserSession();
    document.querySelectorAll(".sidebar-nav .nav-link").forEach(function (link) {
      if (link.querySelector("svg.nav-icon")) return;
      const href = link.getAttribute("href") || "";
      const iconSvg = NAV_ICONS[href];
      if (iconSvg) {
        link.insertAdjacentHTML("afterbegin", iconSvg);
      }
    });

    const menuBtn = document.getElementById("mobileMenuBtn");
    const sidebar = document.getElementById("sidebar");
    if (menuBtn && sidebar) {
      menuBtn.addEventListener("click", function () {
        sidebar.classList.toggle("open");
      });
    }

    const healthDot = document.getElementById("sidebarHealthDot");
    const healthText = document.getElementById("sidebarHealthText");
    if (healthDot && healthText) {
      apiFetch("/api/health")
        .then(function (data) {
          if (data.status === "healthy") {
            healthDot.className = "health-dot ok";
            const idxCount = data.dataset ? data.dataset.indexed_records : 0;
            healthText.textContent = "Online • " + idxCount + " fact-checks indexed";
          } else {
            healthDot.className = "health-dot err";
            healthText.textContent = "System Degraded";
          }
        })
        .catch(function () {
          healthDot.className = "health-dot err";
          healthText.textContent = "API Offline";
        });
    }
  }

  window.FactMatch = {
    escapeHtml: escapeHtml,
    formatDate: formatDate,
    statusBadgeHtml: statusBadgeHtml,
    verdictBadgeHtml: verdictBadgeHtml,
    formatSimilarityScore: formatSimilarityScore,
    formatProcessingTime: formatProcessingTime,
    apiFetch: apiFetch,
  };

  document.addEventListener("DOMContentLoaded", initSidebarAndHealth);
})();
