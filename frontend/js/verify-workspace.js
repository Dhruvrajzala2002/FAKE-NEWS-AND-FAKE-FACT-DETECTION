/* Shared Verification Workspace controller for Check News and Check Fact pages */

(function () {
  "use strict";

  const { apiFetch } = window.FactMatch;

  function initVerificationWorkspace(config) {
    const searchSource = config.searchSource || "Check News";
    const sampleClaims = config.sampleClaims || {};
    let activeMode = "text";
    let isSubmitting = false;

    const textInput = document.getElementById("claimTextInput");
    const counter = document.getElementById("claimCharCounter");
    const clearBtn = document.getElementById("clearTextBtn");
    const langSelect = document.getElementById("languageSelect");
    const fileInput = document.getElementById("imageFileInput");
    const previewBox = document.getElementById("imagePreviewBox");
    const previewImg = document.getElementById("imagePreviewImg");
    const fileNameLabel = document.getElementById("imageFileName");
    const dropzone = document.getElementById("imageDropzone");
    const removeBtn = document.getElementById("removeImageBtn");
    const form = document.getElementById("checkNewsForm");
    const submitBtn = document.getElementById("checkSubmitBtn");
    const resetBtn = document.getElementById("resetCheckFormBtn");
    const errorBox = document.getElementById("checkErrorAlert");

    function updateTextCounter() {
      if (!textInput || !counter) return;
      const val = textInput.value;
      const trimmed = val.trim();
      const words = trimmed ? trimmed.split(/\s+/).length : 0;
      counter.textContent = val.length + " characters • " + words + (words === 1 ? " word" : " words");
      if (clearBtn) {
        clearBtn.classList.toggle("hidden", val.length === 0);
      }
    }

    function applyImageFile(file) {
      if (!file) {
        if (previewBox) previewBox.classList.add("hidden");
        if (dropzone) dropzone.classList.remove("hidden");
        return;
      }
      if (fileNameLabel) {
        fileNameLabel.textContent = file.name + " (" + Math.max(1, Math.round(file.size / 1024)) + " KB)";
      }
      if (previewImg) {
        const reader = new FileReader();
        reader.onload = function (ev) {
          previewImg.src = ev.target.result;
          if (previewBox) previewBox.classList.remove("hidden");
          if (dropzone) dropzone.classList.add("hidden");
        };
        reader.readAsDataURL(file);
      }
    }

    function highlightPipelineStep(stepNum) {
      document.querySelectorAll("#pipelineStepsList .pipeline-step").forEach(function (el) {
        const idx = Number(el.getAttribute("data-step"));
        const isActive = idx <= stepNum;
        el.classList.toggle("active", isActive);
        const tag = el.querySelector(".pipeline-tag");
        if (tag) {
          if (idx < stepNum) tag.textContent = "Done";
          else if (idx === stepNum) tag.textContent = stepNum === 1 ? "Ready" : "Active";
          else tag.textContent = "Queued";
        }
      });
    }

    function showError(msg) {
      if (!errorBox) return;
      errorBox.textContent = msg;
      errorBox.classList.remove("hidden");
    }

    // Mode tabs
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

    // Textarea counter + clear + samples
    if (textInput) {
      textInput.addEventListener("input", updateTextCounter);
    }
    if (clearBtn && textInput) {
      clearBtn.addEventListener("click", function () {
        textInput.value = "";
        updateTextCounter();
        textInput.focus();
      });
    }
    document.querySelectorAll("[data-sample-lang]").forEach(function (btn) {
      btn.addEventListener("click", function () {
        const lang = btn.getAttribute("data-sample-lang");
        const textTab = document.querySelector('.tab-btn[data-mode="text"]');
        if (textTab) textTab.click();
        if (textInput && sampleClaims[lang]) {
          textInput.value = sampleClaims[lang];
          updateTextCounter();
        }
        if (langSelect && lang) {
          langSelect.value = lang;
        }
      });
    });

    // Image OCR drag & drop
    if (fileInput) {
      fileInput.addEventListener("change", function () {
        const file = fileInput.files && fileInput.files[0];
        applyImageFile(file || null);
      });
    }
    if (dropzone && fileInput) {
      dropzone.addEventListener("click", function () {
        fileInput.click();
      });
      dropzone.addEventListener("keydown", function (e) {
        if (e.key === "Enter" || e.key === " ") {
          e.preventDefault();
          fileInput.click();
        }
      });
      dropzone.addEventListener("dragover", function (e) {
        e.preventDefault();
        dropzone.classList.add("dragover");
      });
      dropzone.addEventListener("dragleave", function () {
        dropzone.classList.remove("dragover");
      });
      dropzone.addEventListener("drop", function (e) {
        e.preventDefault();
        dropzone.classList.remove("dragover");
        const files = e.dataTransfer && e.dataTransfer.files;
        if (files && files.length > 0) {
          const dt = new DataTransfer();
          dt.items.add(files[0]);
          fileInput.files = dt.files;
          applyImageFile(files[0]);
        }
      });
    }
    if (removeBtn && fileInput) {
      removeBtn.addEventListener("click", function () {
        fileInput.value = "";
        applyImageFile(null);
      });
    }

    // Reset & Submit
    if (resetBtn && form) {
      resetBtn.addEventListener("click", function () {
        form.reset();
        updateTextCounter();
        applyImageFile(null);
        if (errorBox) errorBox.classList.add("hidden");
        highlightPipelineStep(1);
      });
    }

    if (form && submitBtn) {
      form.addEventListener("submit", async function (e) {
        e.preventDefault();
        if (isSubmitting) return;
        if (errorBox) errorBox.classList.add("hidden");

        const language = (langSelect && langSelect.value) || "Auto";
        const textVal = ((textInput && textInput.value) || "").trim();
        const urlEl = document.getElementById("articleUrlInput");
        const urlVal = ((urlEl && urlEl.value) || "").trim();
        const imageFile = fileInput && fileInput.files && fileInput.files[0];

        if (activeMode === "text" && textVal.length < 5) {
          showError("Please enter at least 5 characters to run verification.");
          return;
        }
        if (activeMode === "url" && !/^https?:\/\/\S+/i.test(urlVal)) {
          showError("Please enter a valid article URL starting with http:// or https://.");
          return;
        }
        if (activeMode === "image" && !imageFile) {
          showError("Please upload an image containing readable text.");
          return;
        }

        const originalHtml = submitBtn.innerHTML;
        isSubmitting = true;
        submitBtn.disabled = true;
        submitBtn.innerHTML = '<span class="loading-spinner"></span> Analyzing & Matching...';
        highlightPipelineStep(3);

        try {
          let result;
          if (activeMode === "image") {
            const formData = new FormData();
            formData.append("image", imageFile);
            formData.append("language", language);
            formData.append("consent_save", "true");
            formData.append("search_source", searchSource);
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
                consent_save: true,
                search_source: searchSource,
              }),
            });
          }

          highlightPipelineStep(4);
          sessionStorage.setItem("latestCheckResult", JSON.stringify(result));
          window.location.href = "/result.html?id=" + encodeURIComponent(result.search_id);
        } catch (err) {
          showError(err.message || "Verification failed. Please try again.");
          highlightPipelineStep(1);
          isSubmitting = false;
          submitBtn.disabled = false;
          submitBtn.innerHTML = originalHtml;
        }
      });
    }

    updateTextCounter();
  }

  window.FactMatchVerify = {
    init: initVerificationWorkspace,
  };
})();
