/* Dashboard controller: quick check (text/image/samples), live SQLite KPIs, SVG graphs, recent searches, activity timeline, and system health */

(function () {
  "use strict";

  const {
    escapeHtml,
    formatDate,
    statusBadgeHtml,
    formatSimilarityScore,
    formatProcessingTime,
    apiFetch,
  } = window.FactMatch;

  const SAMPLE_CLAIMS = {
    English: "RBI has announced that Rs 500 notes without the star symbol are fake and will be discontinued from next month.",
    Hindi: "आरबीआई ने ऐलान किया है कि 500 रुपये के जिन नोटों पर स्टार का निशान नहीं है वे अगले महीने से बंद हो जाएंगे।",
    Gujarati: "આરબીઆઈએ જાહેરાત કરી છે કે સ્ટાર ચિહ્ન વગરની 500 રૂપિયાની નોટો આવતા મહિનાથી બંધ થઈ જશે.",
    Hinglish: "RBI ne bola hai ki bina star wali 500 ki note agle mahine se band ho jayegi aur nakli maani jayegi.",
  };

  const LANG_COLORS = {
    English: "#2563EB",
    Hindi: "#0EA5E9",
    Gujarati: "#16A34A",
    Hinglish: "#F59E0B",
  };

  function renderDailyLineChart(dailyRows) {
    const container = document.getElementById("dashDailyLineChart");
    if (!container) return;

    const totalInWeek = (dailyRows || []).reduce(function (acc, r) { return acc + r.count; }, 0);
    if (!dailyRows || dailyRows.length === 0 || totalInWeek === 0) {
      container.innerHTML = '<div class="empty-state">No search activity recorded in the last 7 days yet.</div>';
      return;
    }

    const width = 520;
    const height = 210;
    const padL = 36;
    const padR = 20;
    const padT = 20;
    const padB = 34;
    const plotW = width - padL - padR;
    const plotH = height - padT - padB;
    const maxY = Math.max.apply(null, dailyRows.map(function (r) { return r.count; }).concat([2]));

    const points = dailyRows.map(function (r, idx) {
      const x = padL + (dailyRows.length > 1 ? (idx * plotW) / (dailyRows.length - 1) : plotW / 2);
      const y = padT + plotH - (r.count / maxY) * plotH;
      return { x: x, y: y, count: r.count, label: r.date.slice(5) };
    });

    const polylinePts = points.map(function (p) { return p.x.toFixed(1) + "," + p.y.toFixed(1); }).join(" ");
    const areaPts =
      points[0].x.toFixed(1) + "," + (padT + plotH) + " " +
      polylinePts + " " +
      points[points.length - 1].x.toFixed(1) + "," + (padT + plotH);

    const gridLines = [0, 0.5, 1].map(function (frac) {
      const gy = padT + plotH - frac * plotH;
      const val = Math.round(frac * maxY);
      return (
        '<line x1="' + padL + '" y1="' + gy + '" x2="' + (width - padR) + '" y2="' + gy + '" stroke="#E2E8F0" stroke-dasharray="3,3"></line>' +
        '<text x="' + (padL - 8) + '" y="' + (gy + 4) + '" text-anchor="end" font-size="11" fill="#64748B">' + val + "</text>"
      );
    }).join("");

    const dotsAndLabels = points.map(function (p) {
      return (
        '<circle cx="' + p.x.toFixed(1) + '" cy="' + p.y.toFixed(1) + '" r="4.5" fill="#2563EB" stroke="#FFFFFF" stroke-width="2"></circle>' +
        '<text x="' + p.x.toFixed(1) + '" y="' + (p.y - 10).toFixed(1) + '" text-anchor="middle" font-size="11" font-weight="600" fill="#0F172A">' + p.count + "</text>" +
        '<text x="' + p.x.toFixed(1) + '" y="' + (height - 10) + '" text-anchor="middle" font-size="11" fill="#64748B">' + escapeHtml(p.label) + "</text>"
      );
    }).join("");

    container.innerHTML =
      '<svg viewBox="0 0 ' + width + " " + height + '" style="width:100%;height:auto;display:block;">' +
      gridLines +
      '<polygon points="' + areaPts + '" fill="rgba(37, 99, 235, 0.09)"></polygon>' +
      '<polyline fill="none" stroke="#2563EB" stroke-width="2.5" points="' + polylinePts + '"></polyline>' +
      dotsAndLabels +
      "</svg>";
  }

  function renderLanguagePieChart(langMap, totalSearches) {
    const container = document.getElementById("dashLanguagePieChart");
    if (!container) return;

    const orderedLangs = ["English", "Hindi", "Gujarati", "Hinglish"];
    const total = orderedLangs.reduce(function (sum, l) { return sum + (langMap[l] || 0); }, 0);

    if (totalSearches === 0 || total === 0) {
      container.innerHTML = '<div class="empty-state">No language search data available yet.</div>';
      return;
    }

    const r = 56;
    const cx = 75;
    const cy = 75;
    const circumference = 2 * Math.PI * r;
    let offset = 0;

    const slices = orderedLangs.map(function (lang) {
      const val = langMap[lang] || 0;
      if (val === 0) return "";
      const sliceLen = (val / total) * circumference;
      const stroke =
        '<circle cx="' + cx + '" cy="' + cy + '" r="' + r + '" fill="transparent" stroke="' + LANG_COLORS[lang] +
        '" stroke-width="24" stroke-dasharray="' + sliceLen.toFixed(2) + " " + circumference.toFixed(2) +
        '" stroke-dashoffset="-' + offset.toFixed(2) + '" transform="rotate(-90 ' + cx + " " + cy + ')"></circle>';
      offset += sliceLen;
      return stroke;
    }).join("");

    const legend = orderedLangs.map(function (lang) {
      const val = langMap[lang] || 0;
      const pct = total > 0 ? ((val / total) * 100).toFixed(1) : "0.0";
      return (
        '<div class="legend-item">' +
        '<span class="legend-label"><span class="legend-swatch" style="background:' + LANG_COLORS[lang] + ';"></span>' + escapeHtml(lang) + "</span>" +
        "<strong>" + val + " (" + pct + "%)</strong>" +
        "</div>"
      );
    }).join("");

    container.innerHTML =
      '<div class="pie-layout">' +
      '<svg width="150" height="150" viewBox="0 0 150 150">' +
      slices +
      '<text x="75" y="72" text-anchor="middle" font-size="18" font-weight="700" fill="#0F172A">' + total + "</text>" +
      '<text x="75" y="88" text-anchor="middle" font-size="11" fill="#64748B">Searches</text>' +
      "</svg>" +
      '<div class="pie-legend">' + legend + "</div>" +
      "</div>";
  }

  function renderResultsBarChart(stats) {
    const container = document.getElementById("dashResultsBarChart");
    if (!container) return;

    if (!stats.total_searches) {
      container.innerHTML = '<div class="empty-state">No search results distribution available yet.</div>';
      return;
    }

    const rows = [
      { label: "Matched", count: stats.verified_matches, color: "#16A34A" },
      { label: "No Match", count: stats.no_matches, color: "#EA580C" },
    ];
    if (stats.not_a_claim_count > 0) {
      rows.push({ label: "Not a Claim", count: stats.not_a_claim_count, color: "#64748B" });
    }
    if (stats.error_count > 0) {
      rows.push({ label: "Error", count: stats.error_count, color: "#DC2626" });
    }

    const maxVal = Math.max.apply(null, rows.map(function (r) { return r.count; }).concat([1]));
    container.innerHTML =
      '<div class="bar-list">' +
      rows.map(function (r) {
        const pct = ((r.count / stats.total_searches) * 100).toFixed(1);
        const w = Math.max(4, Math.round((r.count / maxVal) * 100));
        return (
          '<div class="bar-item">' +
          '<div class="bar-item-head"><span>' + escapeHtml(r.label) + "</span><strong>" + r.count + " (" + pct + "%)</strong></div>" +
          '<div class="bar-track"><div class="bar-fill" style="width:' + w + "%;background:" + r.color + ';"></div></div>' +
          "</div>"
        );
      }).join("") +
      "</div>";
  }

  function renderActivitiesTimeline(activities) {
    const emptyEl = document.getElementById("recentActivitiesEmpty");
    const listEl = document.getElementById("recentActivitiesList");
    if (!listEl || !emptyEl) return;

    if (!activities || activities.length === 0) {
      listEl.classList.add("hidden");
      emptyEl.classList.remove("hidden");
      return;
    }

    emptyEl.classList.add("hidden");
    listEl.classList.remove("hidden");
    listEl.innerHTML = activities.map(function (act) {
      let dotClass = "activity-dot";
      if (act.event_type === "ocr_extracted" || act.event_type === "image_uploaded") dotClass += " ocr";
      else if (act.event_type === "matching_completed") dotClass += " match";
      else if (act.event_type === "search_saved") dotClass += " save";

      return (
        '<li class="activity-item">' +
        '<span class="' + dotClass + '"></span>' +
        '<div class="activity-content">' +
        '<div class="activity-title">' + escapeHtml(act.title) + "</div>" +
        '<div class="activity-meta">' + escapeHtml(act.details || act.search_code || "") + "</div>" +
        "</div>" +
        '<span class="activity-time">' + escapeHtml(formatDate(act.created_at)) + "</span>" +
        "</li>"
      );
    }).join("");
  }

  async function loadDashboardData() {
    const recentBody = document.getElementById("recentChecksBody");
    const recentEmpty = document.getElementById("recentChecksEmpty");
    const recentTableWrap = document.getElementById("recentChecksTableWrap");

    try {
      const [stats, history, activities, health] = await Promise.all([
        apiFetch("/api/statistics"),
        apiFetch("/api/history?limit=10"),
        apiFetch("/api/activities?limit=12"),
        apiFetch("/api/health"),
      ]);

      // KPIs
      document.getElementById("kpiTotalSearches").textContent = stats.total_searches;
      document.getElementById("kpiTotalFactChecks").textContent = stats.total_fact_checks;
      document.getElementById("kpiVerifiedMatches").textContent = stats.verified_matches;
      document.getElementById("kpiNoMatches").textContent = stats.no_matches;
      document.getElementById("kpiAvgTime").textContent =
        stats.avg_processing_time_ms !== null ? stats.avg_processing_time_ms.toFixed(1) + " ms" : "N/A";
      document.getElementById("kpiTodaySearches").textContent = stats.today_searches;

      const matchRate = stats.total_searches > 0
        ? ((stats.verified_matches / stats.total_searches) * 100).toFixed(1) + "%"
        : "0%";
      document.getElementById("kpiMatchRateMeta").textContent = "Match rate: " + matchRate;

      // Graphs & Weekly Trends
      renderDailyLineChart(stats.daily_searches_last_7_days);
      renderLanguagePieChart(stats.searches_by_language || {}, stats.total_searches);
      renderResultsBarChart(stats);

      const trend = stats.weekly_trend || {};
      document.getElementById("trendCurrentWeek").textContent = trend.current_7_days ?? 0;
      document.getElementById("trendPrevWeek").textContent = trend.previous_7_days ?? 0;
      document.getElementById("trendMatchRate").textContent = matchRate;

      const badge = document.getElementById("dashWeeklyBadge");
      if (trend.change_pct === null || trend.change_pct === undefined) {
        badge.className = "badge badge-slate";
        badge.textContent = "Baseline week";
      } else if (trend.change_pct >= 0) {
        badge.className = "badge badge-green";
        badge.textContent = "+" + trend.change_pct + "% vs prior 7d";
      } else {
        badge.className = "badge badge-orange";
        badge.textContent = trend.change_pct + "% vs prior 7d";
      }

      // Recent Search Activity (10 rows)
      const items = history.items || [];
      if (!items.length) {
        recentTableWrap.classList.add("hidden");
        recentEmpty.classList.remove("hidden");
      } else {
        recentEmpty.classList.add("hidden");
        recentTableWrap.classList.remove("hidden");
        recentBody.innerHTML = items.map(function (item) {
          const claimPreview = item.submitted_claim
            ? escapeHtml(item.submitted_claim.slice(0, 64)) + (item.submitted_claim.length > 64 ? "..." : "")
            : '<span style="color:#64748b;">Anonymous search</span>';
          return (
            "<tr>" +
            "<td><strong>" + escapeHtml(item.search_code) + "</strong></td>" +
            "<td>" + claimPreview + "</td>" +
            "<td>" + escapeHtml(item.language) + "</td>" +
            "<td>" + statusBadgeHtml(item.match_status) + "</td>" +
            "<td>" + formatSimilarityScore(item.similarity_score) + "</td>" +
            "<td>" + formatProcessingTime(item.processing_time_ms) + "</td>" +
            "<td>" + escapeHtml(formatDate(item.created_at)) + "</td>" +
            '<td><a class="btn btn-secondary btn-sm" href="/result.html?id=' + encodeURIComponent(item.id) + '">View Details</a></td>' +
            "</tr>"
          );
        }).join("");
      }

      // Recent Activities Timeline
      renderActivitiesTimeline(activities.items || []);

      // System Info
      document.getElementById("dashSysApi").textContent = health.status === "healthy" ? "Operational" : "Degraded";
      document.getElementById("dashSysDb").textContent =
        health.database && health.database.status === "connected" ? "Connected (SQLite3)" : "Error";
      document.getElementById("dashSysDataset").textContent =
        health.dataset ? health.dataset.indexed_records + " / " + health.dataset.total_records + " indexed" : "N/A";
      document.getElementById("dashSysOcr").textContent = health.ocr ? health.ocr.status : "Unavailable";
      document.getElementById("dashSysModel").textContent =
        health.ml_models && health.ml_models.embedding_loaded ? "Loaded (MiniLM-L12-v2)" : "Ready (MiniLM-L12-v2)";
    } catch (err) {
      if (recentEmpty) {
        recentEmpty.classList.remove("hidden");
        recentEmpty.textContent = "Unable to load live dashboard data: " + err.message;
      }
    }
  }

  function initQuickSearch() {
    const form = document.getElementById("dashboardQuickForm");
    const input = document.getElementById("dashboardClaimInput");
    const fileInput = document.getElementById("dashboardImageInput");
    const uploadBtn = document.getElementById("dashboardUploadBtn");
    const chipBox = document.getElementById("dashboardSelectedImageChip");
    const chipName = document.getElementById("dashboardSelectedImageName");
    const clearChipBtn = document.getElementById("dashboardClearImageBtn");
    const btn = document.getElementById("dashboardCheckBtn");
    const errBox = document.getElementById("dashboardQuickError");

    if (!form || !input || !btn) return;

    if (uploadBtn && fileInput) {
      uploadBtn.addEventListener("click", function () {
        fileInput.click();
      });
      fileInput.addEventListener("change", function () {
        const f = fileInput.files && fileInput.files[0];
        if (f && chipBox && chipName) {
          chipName.textContent = "Image ready for OCR: " + f.name;
          chipBox.classList.remove("hidden");
        }
      });
    }

    if (clearChipBtn && fileInput && chipBox) {
      clearChipBtn.addEventListener("click", function () {
        fileInput.value = "";
        chipBox.classList.add("hidden");
      });
    }

    document.querySelectorAll("[data-dash-sample]").forEach(function (pill) {
      pill.addEventListener("click", function () {
        const lang = pill.getAttribute("data-dash-sample");
        if (SAMPLE_CLAIMS[lang]) {
          input.value = SAMPLE_CLAIMS[lang];
          input.focus();
        }
      });
    });

    form.addEventListener("submit", async function (e) {
      e.preventDefault();
      if (errBox) errBox.classList.add("hidden");

      const imageFile = fileInput && fileInput.files && fileInput.files[0];
      const claimText = input.value.trim();

      if (!imageFile && claimText.length < 5) {
        if (errBox) {
          errBox.textContent = "Please paste a news claim (at least 5 characters) or upload an image.";
          errBox.classList.remove("hidden");
        }
        return;
      }

      const originalLabel = btn.innerHTML;
      btn.disabled = true;
      btn.innerHTML = '<span class="loading-spinner"></span> Checking...';

      try {
        let result;
        if (imageFile) {
          const fd = new FormData();
          fd.append("image", imageFile);
          fd.append("language", "Auto");
          fd.append("consent_save", "true");
          result = await apiFetch("/api/check", { method: "POST", body: fd });
        } else {
          result = await apiFetch("/api/check", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              text: claimText,
              language: "Auto",
              consent_save: true,
            }),
          });
        }
        sessionStorage.setItem("latestCheckResult", JSON.stringify(result));
        window.location.href = "/result.html?id=" + encodeURIComponent(result.search_id);
      } catch (err) {
        if (errBox) {
          errBox.textContent = err.message;
          errBox.classList.remove("hidden");
        }
        btn.disabled = false;
        btn.innerHTML = originalLabel;
      }
    });
  }

  document.addEventListener("DOMContentLoaded", function () {
    loadDashboardData();
    initQuickSearch();
    const refreshBtn = document.getElementById("dashboardRefreshBtn");
    if (refreshBtn) {
      refreshBtn.addEventListener("click", loadDashboardData);
    }
  });
})();
