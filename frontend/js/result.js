/* Result page controller: renders fact-check matching output and metadata */

(function () {
  "use strict";

  const {
    formatDate,
    statusBadgeHtml,
    verdictBadgeHtml,
    formatSimilarityScore,
    formatProcessingTime,
    apiFetch,
  } = window.FactMatch;

  const NO_MATCH_MSG = "No published fact-check found. This does not mean the claim is true or false.";

  function normalizeHistoryRecord(rec) {
    const hasMatch = rec.match_status === "Matched" && rec.matched_fact_check_id;
    return {
      search_id: rec.id,
      search_code: rec.search_code,
      input_type: rec.input_type,
      submitted_claim: rec.submitted_claim,
      consent_saved: Boolean(rec.consent_saved),
      language: rec.language,
      is_claim: rec.is_claim === 1,
      claim_label: rec.is_claim === 1 ? "Claim" : "Not a Claim",
      claim_confidence: rec.claim_confidence,
      match_status: rec.match_status,
      message: hasMatch ? "Matching published fact-check record found." : NO_MATCH_MSG,
      similarity_score: rec.similarity_score,
      processing_time_ms: rec.processing_time_ms,
      created_at: rec.created_at,
      matched_fact_check: hasMatch
        ? {
            fact_check_id: rec.matched_fact_check_id,
            claim_text: rec.matched_claim_text,
            publisher_name: rec.matched_publisher,
            original_verdict: rec.matched_verdict,
            review_date: rec.matched_review_date,
            source_url: rec.matched_source_url,
            explanation: rec.matched_explanation,
            is_demo: Boolean(rec.matched_is_demo),
            matching_score: rec.similarity_score,
          }
        : null,
      candidates: [],
    };
  }

  function renderResult(data) {
    const emptyEl = document.getElementById("resultEmptyState");
    const containerEl = document.getElementById("resultContent");
    if (!containerEl) return;

    if (emptyEl) emptyEl.classList.add("hidden");
    containerEl.classList.remove("hidden");

    document.getElementById("resSearchCode").textContent = data.search_code || "Latest Check";
    document.getElementById("resTimestamp").textContent = formatDate(data.created_at);
    document.getElementById("resStatusBadge").innerHTML = statusBadgeHtml(data.match_status);
    document.getElementById("resLanguage").textContent = data.language || "N/A";
    document.getElementById("resInputType").textContent = (data.input_type || "text").toUpperCase();
    document.getElementById("resProcessingTime").textContent = formatProcessingTime(data.processing_time_ms);

    const claimTextEl = document.getElementById("resSubmittedClaim");
    if (data.submitted_claim) {
      claimTextEl.textContent = data.submitted_claim;
      claimTextEl.classList.remove("muted");
    } else {
      claimTextEl.textContent =
        "Submitted message text was not saved to SQLite because storage consent was not opted in.";
      claimTextEl.classList.add("muted");
    }

    const classifierEl = document.getElementById("resClaimClass");
    const confStr =
      data.claim_confidence !== null && data.claim_confidence !== undefined
        ? " (" + (Number(data.claim_confidence) * 100).toFixed(0) + "% classifier confidence)"
        : "";
    classifierEl.textContent = (data.claim_label || "N/A") + confStr;

    document.getElementById("resSimilarityScore").textContent = formatSimilarityScore(data.similarity_score);

    const meterEl = document.getElementById("resScoreMeterFill");
    if (meterEl) {
      const pct = data.similarity_score !== null && data.similarity_score !== undefined
        ? Math.max(0, Math.min(100, Number(data.similarity_score) * 100))
        : 0;
      meterEl.style.width = pct.toFixed(1) + "%";
      if (pct >= 70) meterEl.style.backgroundColor = "#16a34a";
      else if (pct >= 55) meterEl.style.backgroundColor = "#2563eb";
      else meterEl.style.backgroundColor = "#ea580c";
    }

    const matchedPanel = document.getElementById("matchedFactCheckPanel");
    const noMatchPanel = document.getElementById("noMatchPanel");
    const noMatchMsgEl = document.getElementById("noMatchMessageText");

    if (data.match_status === "Matched" && data.matched_fact_check) {
      const m = data.matched_fact_check;
      noMatchPanel.classList.add("hidden");
      matchedPanel.classList.remove("hidden");

      document.getElementById("resVerdictBadge").innerHTML = verdictBadgeHtml(m.original_verdict);
      document.getElementById("resPublisher").textContent = m.publisher_name || "N/A";
      document.getElementById("resReviewDate").textContent = m.review_date || "N/A";
      document.getElementById("resMatchedClaim").textContent = m.claim_text || "N/A";
      document.getElementById("resExplanation").textContent =
        m.explanation || "No additional explanation provided in the dataset record.";

      const demoBadge = document.getElementById("resDemoBadge");
      if (demoBadge) {
        demoBadge.classList.toggle("hidden", !m.is_demo);
      }

      const urlEl = document.getElementById("resSourceUrl");
      if (m.source_url) {
        urlEl.href = m.source_url;
        urlEl.textContent = m.source_url;
        urlEl.classList.remove("hidden");
      } else {
        urlEl.classList.add("hidden");
      }
    } else {
      matchedPanel.classList.add("hidden");
      noMatchPanel.classList.remove("hidden");
      if (noMatchMsgEl) {
        noMatchMsgEl.textContent = data.message || NO_MATCH_MSG;
      }
    }

    bindReportActions(data);
  }

  function bindReportActions(data) {
    const copyBtn = document.getElementById("copyResultBtn");
    const printBtn = document.getElementById("printResultBtn");
    if (copyBtn) {
      copyBtn.onclick = function () {
        const matched = data.matched_fact_check;
        const lines = [
          "FactMatch India Verification Report (" + (data.search_code || "Latest") + ")",
          "Status: " + (data.match_status || "N/A"),
          "Language: " + (data.language || "N/A"),
          "Matching Score: " + formatSimilarityScore(data.similarity_score),
          "Claim: " + (data.submitted_claim || "N/A"),
        ];
        if (matched) {
          lines.push("Original Verdict: " + (matched.original_verdict || "N/A"));
          lines.push("Publisher: " + (matched.publisher_name || "N/A"));
          lines.push("Explanation: " + (matched.explanation || ""));
        } else {
          lines.push("Note: " + (data.message || NO_MATCH_MSG));
        }
        if (navigator.clipboard && navigator.clipboard.writeText) {
          navigator.clipboard.writeText(lines.join("\n")).then(function () {
            const orig = copyBtn.textContent;
            copyBtn.textContent = "Copied!";
            setTimeout(function () { copyBtn.textContent = orig; }, 1600);
          });
        }
      };
    }
    if (printBtn) {
      printBtn.onclick = function () {
        window.print();
      };
    }
  }

  async function initResultPage() {
    const params = new URLSearchParams(window.location.search);
    const idParam = params.get("id");
    const emptyEl = document.getElementById("resultEmptyState");

    let cached = null;
    try {
      const raw = sessionStorage.getItem("latestCheckResult");
      if (raw) cached = JSON.parse(raw);
    } catch (_) {
      cached = null;
    }

    if (idParam) {
      if (cached && String(cached.search_id) === String(idParam)) {
        renderResult(cached);
        return;
      }
      try {
        const rec = await apiFetch("/api/history/" + encodeURIComponent(idParam));
        renderResult(normalizeHistoryRecord(rec));
        return;
      } catch (err) {
        if (emptyEl) {
          emptyEl.textContent = "Could not load search result #" + idParam + ": " + err.message;
        }
        return;
      }
    }

    if (cached) {
      renderResult(cached);
      return;
    }

    try {
      const history = await apiFetch("/api/history?limit=1");
      if (history.items && history.items.length > 0) {
        renderResult(normalizeHistoryRecord(history.items[0]));
      }
    } catch (_) {
      // Leave empty state visible
    }
  }

  document.addEventListener("DOMContentLoaded", initResultPage);
})();
