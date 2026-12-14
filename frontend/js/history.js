/* Search History page controller */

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

  async function loadHistory() {
    const query = ((document.getElementById("filterQuery") || {}).value || "").trim().toLowerCase();
    const source = (document.getElementById("filterSource") || {}).value || "all";
    const lang = (document.getElementById("filterLanguage") || {}).value || "all";
    const status = (document.getElementById("filterStatus") || {}).value || "all";
    const tbody = document.getElementById("historyBody");
    const tableWrap = document.getElementById("historyTableWrap");
    const emptyEl = document.getElementById("historyEmpty");
    const countBadge = document.getElementById("historyCountBadge");

    const qs = new URLSearchParams({ limit: "100" });
    if (source !== "all") qs.set("source", source);
    if (lang !== "all") qs.set("language", lang);
    if (status !== "all") qs.set("status", status);

    try {
      const data = await apiFetch("/api/history?" + qs.toString());
      let items = data.items || [];
      if (query) {
        items = items.filter(function (item) {
          return (
            (item.submitted_claim || "").toLowerCase().includes(query) ||
            (item.search_code || "").toLowerCase().includes(query) ||
            (item.matched_verdict || "").toLowerCase().includes(query)
          );
        });
      }

      if (countBadge) {
        countBadge.textContent = items.length + (items.length === 1 ? " record" : " records");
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
          const sourceLabel = item.search_source || "Check News";
          const sourceBadge =
            sourceLabel === "Check Fact"
              ? '<span class="badge badge-slate">Check Fact</span>'
              : '<span class="badge badge-blue">Check News</span>';
          const claimText = item.submitted_claim
            ? escapeHtml(item.submitted_claim.slice(0, 80)) + (item.submitted_claim.length > 80 ? "..." : "")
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
            '<a class="btn btn-secondary btn-sm" href="/result.html?id=' + encodeURIComponent(item.id) + '">View</a> ' +
            '<button class="btn btn-danger btn-sm" data-delete-id="' + encodeURIComponent(item.id) + '">Delete</button>' +
            "</td>" +
            "</tr>"
          );
        })
        .join("");
    } catch (err) {
      if (emptyEl) {
        emptyEl.classList.remove("hidden");
        emptyEl.textContent = "Failed to load search history: " + err.message;
      }
    }
  }

  document.addEventListener("DOMContentLoaded", function () {
    const queryInput = document.getElementById("filterQuery");
    const sourceSel = document.getElementById("filterSource");
    const langSel = document.getElementById("filterLanguage");
    const statusSel = document.getElementById("filterStatus");
    const refreshBtn = document.getElementById("refreshHistoryBtn");
    const tbody = document.getElementById("historyBody");

    if (queryInput) queryInput.addEventListener("input", loadHistory);
    if (sourceSel) sourceSel.addEventListener("change", loadHistory);
    if (langSel) langSel.addEventListener("change", loadHistory);
    if (statusSel) statusSel.addEventListener("change", loadHistory);
    if (refreshBtn) refreshBtn.addEventListener("click", loadHistory);

    if (tbody) {
      tbody.addEventListener("click", async function (e) {
        const btn = e.target.closest("button[data-delete-id]");
        if (!btn) return;
        const id = btn.getAttribute("data-delete-id");
        btn.disabled = true;
        try {
          await apiFetch("/api/history/" + encodeURIComponent(id), { method: "DELETE" });
          await loadHistory();
        } catch (err) {
          alert("Could not delete record: " + err.message);
          btn.disabled = false;
        }
      });
    }

    loadHistory();
  });
})();
