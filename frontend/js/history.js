/* Unified Search History page controller for Check News and Check Fact */

(function () {
  "use strict";

  const {
    escapeHtml,
    formatDate,
    statusBadgeHtml,
    verdictBadgeHtml,
    formatSimilarityScore,
    formatProcessingTime,
    apiFetch,
  } = window.FactMatch;

  let activeSourceFilter = "all";
  let activeRequestSeq = 0;

  function setLoading(isLoading) {
    const skeletonEl = document.getElementById("historyLoadingSkeleton");
    const tableWrap = document.getElementById("historyTableWrap");
    const emptyEl = document.getElementById("historyEmpty");
    if (skeletonEl) skeletonEl.classList.toggle("hidden", !isLoading);
    if (isLoading) {
      if (tableWrap) tableWrap.classList.add("hidden");
      if (emptyEl) emptyEl.classList.add("hidden");
    }
  }

  function showError(msg) {
    const errorEl = document.getElementById("historyErrorAlert");
    if (!errorEl) return;
    if (!msg) {
      errorEl.textContent = "";
      errorEl.classList.add("hidden");
      return;
    }
    errorEl.textContent = msg;
    errorEl.classList.remove("hidden");
  }

  async function loadHistory() {
    const requestSeq = ++activeRequestSeq;
    const query = ((document.getElementById("filterQuery") || {}).value || "").trim();
    const lang = (document.getElementById("filterLanguage") || {}).value || "all";
    const status = (document.getElementById("filterStatus") || {}).value || "all";
    const sort = (document.getElementById("filterSort") || {}).value || "newest";

    const tbody = document.getElementById("historyBody");
    const tableWrap = document.getElementById("historyTableWrap");
    const emptyEl = document.getElementById("historyEmpty");
    const countBadge = document.getElementById("historyCountBadge");
    const clearBtn = document.getElementById("clearHistoryBtn");

    const qs = new URLSearchParams({ limit: "200", sort: sort });
    if (activeSourceFilter !== "all") qs.set("source", activeSourceFilter);
    if (lang !== "all") qs.set("language", lang);
    if (status !== "all") qs.set("status", status);
    if (query) qs.set("q", query);

    showError("");
    setLoading(true);

    try {
      const data = await apiFetch("/api/history?" + qs.toString());
      if (requestSeq !== activeRequestSeq) return;

      const items = data.items || [];
      setLoading(false);

      if (countBadge) {
        countBadge.textContent = items.length + (items.length === 1 ? " record" : " records");
      }
      if (clearBtn) {
        clearBtn.disabled = items.length === 0;
      }

      if (!items.length) {
        if (tableWrap) tableWrap.classList.add("hidden");
        if (emptyEl) emptyEl.classList.remove("hidden");
        return;
      }

      if (emptyEl) emptyEl.classList.add("hidden");
      if (tableWrap) tableWrap.classList.remove("hidden");

      tbody.innerHTML = items
        .map(function (item) {
          const isCheckFact = item.type === "check_fact" || item.search_source === "Check Fact";
          const sourceBadge = isCheckFact
            ? '<span class="badge badge-slate">Check Fact</span>'
            : '<span class="badge badge-blue">Check News</span>';

          const rawQuery = item.query || item.submitted_claim || "";
          const claimText = rawQuery
            ? escapeHtml(rawQuery.slice(0, 90)) + (rawQuery.length > 90 ? "..." : "")
            : '<span style="color:#64748b;">Not stored (no consent)</span>';

          return (
            "<tr>" +
            "<td><strong>" + escapeHtml(item.search_code) + "</strong></td>" +
            "<td>" + sourceBadge + "</td>" +
            "<td>" + claimText + "</td>" +
            "<td>" + escapeHtml(item.language) + "</td>" +
            "<td>" + statusBadgeHtml(item.match_status) + "</td>" +
            "<td>" + verdictBadgeHtml(item.matched_verdict) + "</td>" +
            "<td>" + formatSimilarityScore(item.similarity_score) + "</td>" +
            "<td>" + formatProcessingTime(item.processing_time_ms) + "</td>" +
            "<td>" + escapeHtml(formatDate(item.created_at)) + "</td>" +
            '<td style="white-space:nowrap;">' +
            '<a class="btn btn-secondary btn-sm" href="/result.html?id=' + encodeURIComponent(item.id) + '">View Details</a> ' +
            '<button class="btn btn-danger btn-sm" data-delete-id="' + encodeURIComponent(item.id) + '">Delete</button>' +
            "</td>" +
            "</tr>"
          );
        })
        .join("");
    } catch (err) {
      if (requestSeq !== activeRequestSeq) return;
      setLoading(false);
      if (tableWrap) tableWrap.classList.add("hidden");
      showError("Failed to load search history: " + (err.message || "Unexpected error"));
    }
  }

  document.addEventListener("DOMContentLoaded", function () {
    const queryInput = document.getElementById("filterQuery");
    const langSel = document.getElementById("filterLanguage");
    const statusSel = document.getElementById("filterStatus");
    const sortSel = document.getElementById("filterSort");
    const refreshBtn = document.getElementById("refreshHistoryBtn");
    const clearBtn = document.getElementById("clearHistoryBtn");
    const tbody = document.getElementById("historyBody");
    const sourceButtons = document.querySelectorAll("[data-source-filter]");

    sourceButtons.forEach(function (btn) {
      btn.addEventListener("click", function () {
        activeSourceFilter = btn.getAttribute("data-source-filter") || "all";
        sourceButtons.forEach(function (b) {
          b.classList.toggle("active", b === btn);
        });
        loadHistory();
      });
    });

    if (queryInput) queryInput.addEventListener("input", loadHistory);
    if (langSel) langSel.addEventListener("change", loadHistory);
    if (statusSel) statusSel.addEventListener("change", loadHistory);
    if (sortSel) sortSel.addEventListener("change", loadHistory);
    if (refreshBtn) refreshBtn.addEventListener("click", loadHistory);

    if (clearBtn) {
      clearBtn.addEventListener("click", async function () {
        if (!window.confirm("Clear all your saved Search History records? This cannot be undone.")) {
          return;
        }
        clearBtn.disabled = true;
        showError("");
        try {
          await apiFetch("/api/history", { method: "DELETE" });
          await loadHistory();
        } catch (err) {
          showError("Could not clear search history: " + (err.message || "Unexpected error"));
          clearBtn.disabled = false;
        }
      });
    }

    if (tbody) {
      tbody.addEventListener("click", async function (e) {
        const btn = e.target.closest("button[data-delete-id]");
        if (!btn) return;
        const id = btn.getAttribute("data-delete-id");
        btn.disabled = true;
        showError("");
        try {
          await apiFetch("/api/history/" + encodeURIComponent(id), { method: "DELETE" });
          await loadHistory();
        } catch (err) {
          showError("Could not delete record: " + (err.message || "Unexpected error"));
          btn.disabled = false;
        }
      });
    }

    loadHistory();
  });
})();
