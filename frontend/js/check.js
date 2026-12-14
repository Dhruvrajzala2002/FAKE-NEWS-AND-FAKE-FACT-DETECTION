/* Check News page controller: handles text, image upload, URL input, language selection, and validation */

(function () {
  "use strict";

  const { apiFetch } = window.FactMatch;

  const SAMPLE_CLAIMS = {
    English: "RBI has announced that Rs 500 notes without the star symbol will be discontinued from next month.",
    Hindi: "आरबीआई ने ऐलान किया है कि 500 रुपये के जिन नोटों पर स्टार का निशान नहीं है वे अगले महीने से बंद हो जाएंगे।",
    Gujarati: "આરબીઆઈએ જાહેરાત કરી છે કે સ્ટાર ચિહ્ન વગરની 500 રૂપિયાની નોટો આવતા મહિનાથી બંધ થઈ જશે.",
    Hinglish: "RBI ne bola hai ki bina star wali 500 ki note agle mahine se band ho jayegi aur nakli maani jayegi.",
  };

  let activeMode = "text";

  function initTabs() {
    const tabBtns = document.querySelectorAll(".tab-btn[data-mode]");
    const panels = {
      text: document.getElementById("panelText"),
      image: document.getElementById("panelImage"),
      url: document.getElementById("panelUrl"),
    };

    tabBtns.forEach(function (btn) {
      btn.addEventListener("click", function () {
        activeMode = btn.getAttribute("data-mode");
        tabBtns.forEach(function (b) {
          b.classList.toggle("active", b === btn);
        });
        Object.keys(panels).forEach(function (key) {
          if (panels[key]) {
            panels[key].classList.toggle("hidden", key !== activeMode);
          }
        });
      });
    });
  }

  function initSamples() {
    const sampleBtns = document.querySelectorAll("[data-sample-lang]");
    const textInput = document.getElementById("claimTextInput");
    const langSelect = document.getElementById("languageSelect");

    sampleBtns.forEach(function (btn) {
      btn.addEventListener("click", function () {
        const lang = btn.getAttribute("data-sample-lang");
        const textTab = document.querySelector('.tab-btn[data-mode="text"]');
        if (textTab) textTab.click();
        if (textInput && SAMPLE_CLAIMS[lang]) {
          textInput.value = SAMPLE_CLAIMS[lang];
        }
        if (langSelect && lang) {
          langSelect.value = lang;
        }
      });
    });
  }

  function initImagePreview() {
    const fileInput = document.getElementById("imageFileInput");
    const previewBox = document.getElementById("imagePreviewBox");
    const previewImg = document.getElementById("imagePreviewImg");
    const fileNameLabel = document.getElementById("imageFileName");

    if (!fileInput) return;
    fileInput.addEventListener("change", function () {
      const file = fileInput.files && fileInput.files[0];
      if (!file) {
        if (previewBox) previewBox.classList.add("hidden");
        return;
      }
      if (fileNameLabel) fileNameLabel.textContent = file.name + " (" + Math.round(file.size / 1024) + " KB)";
      if (previewImg) {
        const reader = new FileReader();
        reader.onload = function (ev) {
          previewImg.src = ev.target.result;
          if (previewBox) previewBox.classList.remove("hidden");
        };
        reader.readAsDataURL(file);
      }
    });
  }

  function initFormSubmit() {
    const form = document.getElementById("checkNewsForm");
    const submitBtn = document.getElementById("checkSubmitBtn");
    const errorBox = document.getElementById("checkErrorAlert");

    if (!form || !submitBtn) return;

    function showError(msg) {
      if (!errorBox) return;
      errorBox.textContent = msg;
      errorBox.classList.remove("hidden");
    }

    form.addEventListener("submit", async function (e) {
      e.preventDefault();
      if (errorBox) errorBox.classList.add("hidden");

      const language = (document.getElementById("languageSelect") || {}).value || "Auto";
      const consentSave = true;
      const textVal = ((document.getElementById("claimTextInput") || {}).value || "").trim();
      const urlVal = ((document.getElementById("articleUrlInput") || {}).value || "").trim();
      const fileInput = document.getElementById("imageFileInput");
      const imageFile = fileInput && fileInput.files && fileInput.files[0];

      // Input validation per active mode
      if (activeMode === "text" && textVal.length < 5) {
        showError("Please paste a news claim or suspicious message (minimum 5 characters).");
        return;
      }
      if (activeMode === "url" && !/^https?:\/\/\S+/i.test(urlVal)) {
        showError("Please enter a valid article URL starting with http:// or https://.");
        return;
      }
      if (activeMode === "image" && !imageFile) {
        showError("Please choose an image file containing news text to upload.");
        return;
      }

      const originalHtml = submitBtn.innerHTML;
      submitBtn.disabled = true;
      submitBtn.innerHTML = '<span class="loading-spinner"></span> Analyzing & Matching...';

      try {
        let result;
        if (activeMode === "image") {
          const formData = new FormData();
          formData.append("image", imageFile);
          formData.append("language", language);
          formData.append("consent_save", String(consentSave));
          formData.append("search_source", "Check News");
          result = await apiFetch("/api/check", {
            method: "POST",
            body: formData,
          });
        } else {
          result = await apiFetch("/api/check", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              text: activeMode === "text" ? textVal : null,
              url: activeMode === "url" ? urlVal : null,
              language: language,
              consent_save: consentSave,
              search_source: "Check News",
            }),
          });
        }

        sessionStorage.setItem("latestCheckResult", JSON.stringify(result));
        window.location.href = "/result.html?id=" + encodeURIComponent(result.search_id);
      } catch (err) {
        showError(err.message || "Verification failed. Please try again.");
        submitBtn.disabled = false;
        submitBtn.innerHTML = originalHtml;
      }
    });
  }

  document.addEventListener("DOMContentLoaded", function () {
    initTabs();
    initSamples();
    initImagePreview();
    initFormSubmit();
  });
})();
