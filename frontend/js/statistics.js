/* Statistics page controller: live SQLite metrics and pure HTML5/SVG visualizations */

(function () {
  "use strict";

  const { escapeHtml, apiFetch } = window.FactMatch;

  function renderBarList(containerId, countsMap, totalCount, emptyMsg) {
    const container = document.getElementById(containerId);
    if (!container) return;

    const entries = Object.entries(countsMap || {});
    if (!entries.length || totalCount === 0) {
      container.innerHTML = '<div class="empty-state">' + escapeHtml(emptyMsg) + "</div>";
      return;
    }

    const maxVal = Math.max.apply(null, entries.map(function (e) { return e[1]; }));
    container.innerHTML =
      '<div class="bar-list">' +
      entries
        .map(function (pair) {
          const label = pair[0];
          const count = pair[1];
          const pct = totalCount > 0 ? ((count / totalCount) * 100).toFixed(1) : "0.0";
          const widthPct = maxVal > 0 ? Math.max(4, Math.round((count / maxVal) * 100)) : 0;
          return (
            '<div class="bar-item">' +
            '<div class="bar-item-head"><span>' +
            escapeHtml(label) +
            "</span><strong>" +
            count +
            " (" +
            pct +
            "%)</strong></div>" +
            '<div class="bar-track"><div class="bar-fill" style="width:' +
            widthPct +
            '%;"></div></div>' +
            "</div>"
          );
        })
        .join("") +
      "</div>";
  }

  function renderDailyChart(dailyRows) {
    const container = document.getElementById("dailyActivityChart");
    if (!container) return;

    if (!dailyRows || dailyRows.length === 0) {
      container.innerHTML = '<div class="empty-state">No search activity recorded in the last 7 days yet.</div>';
      return;
    }

    const maxCount = Math.max.apply(
      null,
      dailyRows.map(function (r) { return r.count; }).concat([1])
    );

    const width = 560;
    const height = 210;
    const padLeft = 36;
    const padBottom = 34;
    const padTop = 20;
    const plotW = width - padLeft - 20;
    const plotH = height - padTop - padBottom;
    const barW = Math.min(48, Math.floor(plotW / Math.max(dailyRows.length, 1)) - 12);

    const bars = dailyRows
      .map(function (row, idx) {
        const step = plotW / Math.max(dailyRows.length, 1);
        const x = padLeft + idx * step + (step - barW) / 2;
        const barH = Math.round((row.count / maxCount) * plotH);
        const y = padTop + (plotH - barH);
        const shortDay = row.date.slice(5);
        return (
          '<g>' +
          '<rect x="' + x + '" y="' + y + '" width="' + barW + '" height="' + barH + '" rx="4" fill="#2563EB"></rect>' +
          '<text x="' + (x + barW / 2) + '" y="' + (y - 6) + '" text-anchor="middle" font-size="11" fill="#0F172A" font-weight="600">' + row.count + "</text>" +
          '<text x="' + (x + barW / 2) + '" y="' + (height - 12) + '" text-anchor="middle" font-size="11" fill="#64748B">' + escapeHtml(shortDay) + "</text>" +
          "</g>"
        );
      })
      .join("");

    container.innerHTML =
      '<svg viewBox="0 0 ' + width + " " + height + '" style="width:100%;max-width:640px;height:auto;display:block;">' +
      '<line x1="' + padLeft + '" y1="' + (padTop + plotH) + '" x2="' + (width - 12) + '" y2="' + (padTop + plotH) + '" stroke="#CBD5E1" stroke-width="1"></line>' +
      bars +
      "</svg>";
  }

  async function loadStatistics() {
    try {
      const [stats, health] = await Promise.all([
        apiFetch("/api/statistics"),
        apiFetch("/api/health"),
      ]);

      document.getElementById("statTotalSearches").textContent = stats.total_searches;
      document.getElementById("statTotalFactChecks").textContent = stats.total_fact_checks;
      document.getElementById("statMatched").textContent = stats.verified_matches;
      document.getElementById("statNoMatch").textContent = stats.no_matches;
      document.getElementById("statAvgSim").textContent =
        stats.avg_similarity_score !== null ? (stats.avg_similarity_score * 100).toFixed(1) + "%" : "N/A";
      document.getElementById("statAvgProc").textContent =
        stats.avg_processing_time_ms !== null ? stats.avg_processing_time_ms.toFixed(0) + " ms" : "N/A";

      renderDailyChart(stats.daily_searches_last_7_days);

      renderBarList(
        "searchLangBreakdown",
        stats.searches_by_language,
        stats.total_searches,
        "No search activity available yet."
      );

      const resultsDist = {};
      if (stats.total_searches > 0) {
        resultsDist["Matched"] = stats.verified_matches;
        resultsDist["No Match"] = stats.no_matches;
        if (stats.not_a_claim_count > 0) resultsDist["Not a Claim"] = stats.not_a_claim_count;
      }
      renderBarList(
        "resultsDistribution",
        resultsDist,
        stats.total_searches,
        "No verification results recorded yet."
      );

      renderBarList(
        "datasetLangBreakdown",
        stats.fact_checks_by_language,
        stats.total_fact_checks,
        "No fact-check records indexed."
      );

      renderBarList(
        "datasetVerdictBreakdown",
        stats.fact_checks_by_verdict,
        stats.total_fact_checks,
        "No fact-check verdicts indexed."
      );

      // System health status rows
      document.getElementById("sysApiStatus").textContent = health.status === "healthy" ? "Operational" : "Degraded";
      document.getElementById("sysDbStatus").textContent =
        health.database && health.database.status === "connected" ? "Connected (SQLite3)" : "Error";
      document.getElementById("sysDatasetStatus").textContent =
        health.dataset ? health.dataset.indexed_records + " / " + health.dataset.total_records + " indexed" : "N/A";
      document.getElementById("sysOcrStatus").textContent =
        health.ocr ? health.ocr.status : "Unavailable";
      document.getElementById("sysModelStatus").textContent =
        health.ml_models && health.ml_models.embedding_loaded
          ? "Loaded (" + health.ml_models.embedding_model + ")"
          : "Lazy-ready (" + ((health.ml_models && health.ml_models.embedding_model) || "MiniLM") + ")";
    } catch (err) {
      console.error("Failed to load statistics:", err);
    }
  }

  document.addEventListener("DOMContentLoaded", function () {
    loadStatistics();
    const refreshBtn = document.getElementById("refreshStatsBtn");
    if (refreshBtn) {
      refreshBtn.addEventListener("click", loadStatistics);
    }
  });
})();
