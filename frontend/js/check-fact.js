/* Check Fact page controller: direct fact verification and indexed fact-checks browser */

(function () {
  "use strict";

  const {
    escapeHtml,
    statusBadgeHtml,
    verdictBadgeHtml,
    formatSimilarityScore,
    apiFetch,
  } = window.FactMatch;

  async function loadFactChecks() {
    const q = ((document.getElementById("factFilterQuery") || {}).value || "").trim();
    const language = (document.getElementById("factFilterLang") || {}).value || "all";
    const verdict = (document.getElementById("factFilterVerdict") || {}).value || "all";

    const countEl = document.getElementById("factCountLabel");
    const wrapEl = document.getElementById("factRecordsWrap");
    const emptyEl = document.getElementById("factRecordsEmpty");
    const tbody = document.getElementById("factRecordsBody");

    const params = new URLSearchParams();
    if (q) params.set("q", q);
    if (language !== "all") params.set("language", language);
    if (verdict !== "all") params.set("verdict", verdict);

    try {
      const data = await apiFetch("/api/fact-checks?" + params.toString());
      const items = data.items || [];
      if (countEl) countEl.textContent = items.length;

      if (!items.length) {
        if (wrapEl) wrapEl.classList.add("hidden");
        if (emptyEl) emptyEl.classList.remove("hidden");
        return;
      }

      if (emptyEl) emptyEl.classList.add("hidden");
      if (wrapEl) wrapEl.classList.remove("hidden");

      tbody.innerHTML = items
        .map(function (item) {
          const demoTag = item.is_demo ? ' <span class="badge badge-blue">Demo</span>' : "";
          const sourceLink = item.source_url
            ? '<a href="' + escapeHtml(item.source_url) + '" target="_blank" rel="noopener">Source</a>'
            : "N/A";
          return (
            "<tr>" +
            "<td>" + escapeHtml(item.id) + "</td>" +
            "<td>" + escapeHtml(item.claim_text) + demoTag + "</td>" +
            "<td>" + escapeHtml(item.language) + "</td>" +
            "<td>" + verdictBadgeHtml(item.original_verdict) + "</td>" +
            "<td>" + escapeHtml(item.publisher_name) + "</td>" +
            "<td>" + escapeHtml(item.review_date || "N/A") + "</td>" +
            "<td>" + sourceLink + "</td>" +
            "</tr>"
          );
        })
        .join("");
    } catch (err) {
      if (emptyEl) {
        emptyEl.classList.remove("hidden");
        emptyEl.textContent = "Failed to load fact-check records: " + err.message;
      }
    }
  }

  function initFactForm() {
    const form = document.getElementById("checkFactForm");
    const input = document.getElementById("factStatementInput");
    const langSel = document.getElementById("factLangSelect");
    const btn = document.getElementById("factVerifyBtn");
    const errBox = document.getElementById("factCheckError");
    const resBox = document.getElementById("factInlineResult");

    if (!form || !input || !btn) return;

    form.addEventListener("submit", async function (e) {
      e.preventDefault();
      if (errBox) errBox.classList.add("hidden");

      const text = input.value.trim();
      if (text.length < 5) {
        if (errBox) {
          errBox.textContent = "Please enter a factual statement of at least 5 characters.";
          errBox.classList.remove("hidden");
        }
        return;
      }

      const original = btn.innerHTML;
      btn.disabled = true;
      btn.innerHTML = '<span class="loading-spinner"></span> Checking...';

      try {
        const result = await apiFetch("/api/check", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            text: text,
            language: langSel ? langSel.value : "Auto",
            consent_save: true,
            search_source: "Check Fact",
          }),
        });
        sessionStorage.setItem("latestCheckResult", JSON.stringify(result));

        if (resBox) {
          resBox.classList.remove("hidden");
          document.getElementById("factInlineStatus").innerHTML = statusBadgeHtml(result.match_status);
          const matched = result.matched_fact_check;
          document.getElementById("factInlineVerdict").innerHTML = matched
            ? verdictBadgeHtml(matched.original_verdict)
            : "";
          document.getElementById("factInlineScore").textContent = formatSimilarityScore(result.similarity_score);
          document.getElementById("factInlineDetailLink").href =
            "/result.html?id=" + encodeURIComponent(result.search_id);
          document.getElementById("factInlineExplanation").textContent = matched
            ? matched.publisher_name + ": " + (matched.explanation || matched.claim_text)
            : result.message;
        }
      } catch (err) {
        if (errBox) {
          errBox.textContent = err.message || "Fact verification failed.";
          errBox.classList.remove("hidden");
        }
      } finally {
        btn.disabled = false;
        btn.innerHTML = original;
      }
    });
  }

  document.addEventListener("DOMContentLoaded", function () {
    initFactForm();
    loadFactChecks();

    const qInput = document.getElementById("factFilterQuery");
    const langSel = document.getElementById("factFilterLang");
    const verdictSel = document.getElementById("factFilterVerdict");

    if (qInput) qInput.addEventListener("input", loadFactChecks);
    if (langSel) langSel.addEventListener("change", loadFactChecks);
    if (verdictSel) verdictSel.addEventListener("change", loadFactChecks);
  });
})();
