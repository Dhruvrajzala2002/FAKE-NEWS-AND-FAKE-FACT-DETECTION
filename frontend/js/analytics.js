/* FactMatch India - Analytics Dashboard Controller (Chart.js + FastAPI + SQLite) */

(function () {
  "use strict";

  const { apiFetch } = window.FactMatch;

  const state = {
    days: 7,
    charts: {
      daily: null,
      verdictDist: null,
      langBar: null,
      perfBar: null,
      langDoughnut: null,
    },
  };

  function destroyChart(key) {
    if (state.charts[key]) {
      state.charts[key].destroy();
      state.charts[key] = null;
    }
  }

  function updateHeaderDate() {
    const el = document.getElementById("currentDateDisplay");
    if (!el) return;
    el.textContent = new Date().toLocaleDateString(undefined, {
      weekday: "short",
      year: "numeric",
      month: "short",
      day: "numeric",
    });
  }

  function showError(message) {
    const banner = document.getElementById("analyticsErrorBanner");
    if (!banner) return;
    if (!message) {
      banner.classList.add("hidden");
      banner.textContent = "";
      return;
    }
    banner.textContent = message;
    banner.classList.remove("hidden");
  }

  function setLoading(isLoading) {
    const pill = document.getElementById("analyticsLoadingPill");
    const refreshBtn = document.getElementById("refreshAnalyticsBtn");
    if (pill) pill.classList.toggle("hidden", !isLoading);
    if (refreshBtn) {
      refreshBtn.disabled = isLoading;
      refreshBtn.textContent = isLoading ? "Refreshing..." : "Refresh Analytics";
    }
  }

  function renderSummaryCards(summary) {
    document.getElementById("metricTotalSearches").textContent = summary.total_searches;
    document.getElementById("metricTotalVerifications").textContent = summary.total_verifications;
    document.getElementById("metricVerifiedMatches").textContent = summary.verified_matches;
    document.getElementById("metricNoMatches").textContent = summary.no_matches;
    document.getElementById("metricAvgTime").textContent =
      summary.avg_processing_time_ms !== null ? summary.avg_processing_time_ms.toFixed(1) + " ms" : "N/A";
    document.getElementById("metricTodaySearches").textContent = summary.today_searches;

    const totalElMeta = document.getElementById("metricTotalSearchesMeta");
    if (totalElMeta) {
      totalElMeta.textContent = summary.total_fact_checks + " indexed fact-check records";
    }

    const matchMeta = document.getElementById("metricVerifiedMatchesMeta");
    if (matchMeta) {
      matchMeta.textContent =
        summary.match_rate_pct !== null
          ? summary.match_rate_pct + "% match rate"
          : "Matched to published checks";
    }

    const todayMeta = document.getElementById("metricTodayMeta");
    if (todayMeta) {
      if (summary.today_change_pct !== null && summary.today_change_pct !== undefined) {
        const sign = summary.today_change_pct >= 0 ? "+" : "";
        todayMeta.textContent = sign + summary.today_change_pct + "% vs yesterday (" + summary.yesterday_searches + ")";
      } else {
        todayMeta.textContent = "UTC calendar day";
      }
    }
  }

  function renderDailyActivityChart(payload) {
    const emptyEl = document.getElementById("dailyActivityEmpty");
    const wrapEl = document.getElementById("dailyActivityChartWrap");
    const canvas = document.getElementById("dailyActivityChart");
    if (!canvas || !window.Chart) return;

    destroyChart("daily");

    if (!payload.has_data) {
      wrapEl.classList.add("hidden");
      emptyEl.classList.remove("hidden");
      return;
    }

    emptyEl.classList.add("hidden");
    wrapEl.classList.remove("hidden");

    const labels = payload.series.map(function (pt) {
      return pt.date.slice(5);
    });
    const totalSeries = payload.series.map(function (pt) { return pt.total_searches; });
    const verifSeries = payload.series.map(function (pt) { return pt.verifications; });
    const matchedSeries = payload.series.map(function (pt) { return pt.matched; });

    state.charts.daily = new window.Chart(canvas.getContext("2d"), {
      type: "line",
      data: {
        labels: labels,
        datasets: [
          {
            label: "Total Searches",
            data: totalSeries,
            borderColor: "#2563EB",
            backgroundColor: "rgba(37, 99, 235, 0.10)",
            borderWidth: 2.2,
            tension: 0.25,
            fill: true,
            pointRadius: payload.days <= 30 ? 3.5 : 2,
          },
          {
            label: "Verification Requests",
            data: verifSeries,
            borderColor: "#0EA5E9",
            backgroundColor: "transparent",
            borderWidth: 2,
            borderDash: [5, 4],
            tension: 0.25,
            pointRadius: payload.days <= 30 ? 3 : 1.5,
          },
          {
            label: "Verified Matches",
            data: matchedSeries,
            borderColor: "#16A34A",
            backgroundColor: "transparent",
            borderWidth: 2,
            tension: 0.25,
            pointRadius: payload.days <= 30 ? 3 : 1.5,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        interaction: { mode: "index", intersect: false },
        plugins: {
          legend: { position: "top", labels: { boxWidth: 12, usePointStyle: true } },
          tooltip: { enabled: true },
        },
        scales: {
          x: { grid: { display: false } },
          y: { beginAtZero: true, ticks: { precision: 0 } },
        },
      },
    });
  }

  function renderVerificationDistributionChart(payload) {
    const emptyEl = document.getElementById("verificationDistEmpty");
    const wrapEl = document.getElementById("verificationDistChartWrap");
    const canvas = document.getElementById("verificationDistChart");
    if (!canvas || !window.Chart) return;

    destroyChart("verdictDist");

    if (!payload.has_data) {
      wrapEl.classList.add("hidden");
      emptyEl.classList.remove("hidden");
      return;
    }

    emptyEl.classList.add("hidden");
    wrapEl.classList.remove("hidden");

    const labels = payload.items.map(function (i) { return i.label; });
    const counts = payload.items.map(function (i) { return i.count; });
    const pcts = payload.items.map(function (i) { return i.percentage; });

    state.charts.verdictDist = new window.Chart(canvas.getContext("2d"), {
      type: "doughnut",
      data: {
        labels: labels,
        datasets: [
          {
            data: counts,
            backgroundColor: ["#16A34A", "#DC2626", "#EA580C", "#64748B"],
            borderColor: "#FFFFFF",
            borderWidth: 2,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        cutout: "62%",
        plugins: {
          legend: {
            position: "bottom",
            labels: {
              boxWidth: 12,
              generateLabels: function (chart) {
                const ds = chart.data.datasets[0];
                return chart.data.labels.map(function (lbl, idx) {
                  return {
                    text: lbl + ": " + ds.data[idx] + " (" + pcts[idx] + "%)",
                    fillStyle: ds.backgroundColor[idx],
                    strokeStyle: ds.borderColor,
                    lineWidth: 1,
                    index: idx,
                  };
                });
              },
            },
          },
          tooltip: {
            callbacks: {
              label: function (ctx) {
                return " " + ctx.label + ": " + ctx.parsed + " (" + pcts[ctx.dataIndex] + "%)";
              },
            },
          },
        },
      },
    });
  }

  function renderLanguageCharts(payload) {
    const barEmpty = document.getElementById("langBarEmpty");
    const barWrap = document.getElementById("langBarChartWrap");
    const barCanvas = document.getElementById("langBarChart");

    const distEmpty = document.getElementById("searchActivityDistEmpty");
    const distWrap = document.getElementById("searchActivityDistChartWrap");
    const distCanvas = document.getElementById("searchActivityDistChart");

    destroyChart("langBar");
    destroyChart("langDoughnut");

    if (!payload.has_data) {
      barWrap.classList.add("hidden");
      barEmpty.classList.remove("hidden");
      distWrap.classList.add("hidden");
      distEmpty.classList.remove("hidden");
      return;
    }

    barEmpty.classList.add("hidden");
    barWrap.classList.remove("hidden");
    distEmpty.classList.add("hidden");
    distWrap.classList.remove("hidden");

    const labels = payload.items.map(function (i) { return i.language; });
    const counts = payload.items.map(function (i) { return i.count; });
    const pcts = payload.items.map(function (i) { return i.percentage; });
    const colors = ["#2563EB", "#0EA5E9", "#16A34A", "#F59E0B"];

    if (barCanvas && window.Chart) {
      state.charts.langBar = new window.Chart(barCanvas.getContext("2d"), {
        type: "bar",
        data: {
          labels: labels,
          datasets: [
            {
              label: "Total Searches",
              data: counts,
              backgroundColor: colors,
              borderRadius: 6,
              maxBarThickness: 48,
            },
          ],
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          plugins: {
            legend: { display: false },
            tooltip: {
              callbacks: {
                label: function (ctx) {
                  return " Searches: " + ctx.parsed.y + " (" + pcts[ctx.dataIndex] + "%)";
                },
              },
            },
          },
          scales: {
            x: { grid: { display: false } },
            y: { beginAtZero: true, ticks: { precision: 0 } },
          },
        },
      });
    }

    if (distCanvas && window.Chart) {
      state.charts.langDoughnut = new window.Chart(distCanvas.getContext("2d"), {
        type: "doughnut",
        data: {
          labels: labels,
          datasets: [
            {
              data: counts,
              backgroundColor: colors,
              borderColor: "#FFFFFF",
              borderWidth: 2,
            },
          ],
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          cutout: "60%",
          plugins: {
            legend: {
              position: "bottom",
              labels: {
                boxWidth: 12,
                generateLabels: function (chart) {
                  const ds = chart.data.datasets[0];
                  return chart.data.labels.map(function (lbl, idx) {
                    return {
                      text: lbl + ": " + ds.data[idx] + " (" + pcts[idx] + "%)",
                      fillStyle: ds.backgroundColor[idx],
                      strokeStyle: ds.borderColor,
                      lineWidth: 1,
                      index: idx,
                    };
                  });
                },
              },
            },
            tooltip: {
              callbacks: {
                label: function (ctx) {
                  return " " + ctx.label + ": " + ctx.parsed + " (" + pcts[ctx.dataIndex] + "%)";
                },
              },
            },
          },
        },
      });
    }
  }

  function renderVerificationPerformanceChart(payload) {
    const emptyEl = document.getElementById("perfBarEmpty");
    const wrapEl = document.getElementById("perfBarChartWrap");
    const canvas = document.getElementById("perfBarChart");
    if (!canvas || !window.Chart) return;

    destroyChart("perfBar");

    if (!payload.has_data) {
      wrapEl.classList.add("hidden");
      emptyEl.classList.remove("hidden");
      return;
    }

    emptyEl.classList.add("hidden");
    wrapEl.classList.remove("hidden");

    const labels = payload.items.map(function (i) { return i.label; });
    const counts = payload.items.map(function (i) { return i.count; });
    const pcts = payload.items.map(function (i) { return i.percentage; });

    state.charts.perfBar = new window.Chart(canvas.getContext("2d"), {
      type: "bar",
      data: {
        labels: labels,
        datasets: [
          {
            label: "Requests",
            data: counts,
            backgroundColor: ["#16A34A", "#EA580C", "#DC2626"],
            borderRadius: 6,
            maxBarThickness: 32,
          },
        ],
      },
      options: {
        indexAxis: "y",
        responsive: true,
        maintainAspectRatio: false,
        plugins: {
          legend: { display: false },
          tooltip: {
            callbacks: {
              label: function (ctx) {
                return " Count: " + ctx.parsed.x + " (" + pcts[ctx.dataIndex] + "%)";
              },
            },
          },
        },
        scales: {
          x: { beginAtZero: true, ticks: { precision: 0 } },
          y: { grid: { display: false } },
        },
      },
    });
  }

  async function fetchDailyActivity() {
    const payload = await apiFetch("/api/analytics/daily-activity?days=" + encodeURIComponent(state.days));
    renderDailyActivityChart(payload);
  }

  async function loadAllAnalytics() {
    showError("");
    setLoading(true);
    try {
      const [summary, daily, verdictDist, langDist, perf] = await Promise.all([
        apiFetch("/api/analytics/summary"),
        apiFetch("/api/analytics/daily-activity?days=" + encodeURIComponent(state.days)),
        apiFetch("/api/analytics/verification-distribution"),
        apiFetch("/api/analytics/language-distribution"),
        apiFetch("/api/analytics/verification-performance"),
      ]);

      renderSummaryCards(summary);
      renderDailyActivityChart(daily);
      renderVerificationDistributionChart(verdictDist);
      renderLanguageCharts(langDist);
      renderVerificationPerformanceChart(perf);

      const syncEl = document.getElementById("lastSyncedLabel");
      if (syncEl) {
        syncEl.textContent = "Last updated: " + new Date().toLocaleTimeString();
      }
    } catch (err) {
      showError("Unable to load analytics from SQLite: " + (err.message || "API error"));
    } finally {
      setLoading(false);
    }
  }

  function bindControls() {
    const refreshBtn = document.getElementById("refreshAnalyticsBtn");
    if (refreshBtn) {
      refreshBtn.addEventListener("click", loadAllAnalytics);
    }

    document.querySelectorAll(".filter-pill-btn[data-days]").forEach(function (btn) {
      btn.addEventListener("click", async function () {
        const daysVal = Number(btn.getAttribute("data-days"));
        if (!daysVal || daysVal === state.days) return;
        state.days = daysVal;
        document.querySelectorAll(".filter-pill-btn[data-days]").forEach(function (b) {
          b.classList.toggle("active", b === btn);
        });
        try {
          await fetchDailyActivity();
        } catch (err) {
          showError("Failed to filter daily activity: " + err.message);
        }
      });
    });
  }

  document.addEventListener("DOMContentLoaded", function () {
    updateHeaderDate();
    bindControls();
    loadAllAnalytics();
  });
})();
