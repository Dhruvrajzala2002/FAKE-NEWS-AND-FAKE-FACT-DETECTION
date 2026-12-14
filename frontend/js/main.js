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
    const resp = await fetch(url, options);
    let data = null;
    try {
      data = await resp.json();
    } catch (_) {
      data = null;
    }
    if (!resp.ok) {
      const msg = (data && (data.detail || data.message)) || `Request failed (${resp.status})`;
      throw new Error(msg);
    }
    return data;
  }

  function initSidebarAndHealth() {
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
