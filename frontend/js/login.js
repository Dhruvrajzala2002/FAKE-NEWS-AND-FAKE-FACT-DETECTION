/* Temporary login page controller */

(function () {
  "use strict";

  const TOKEN_KEY = "factmatch_auth_token";
  const USER_KEY = "factmatch_auth_user";

  async function checkExistingSession() {
    const token = localStorage.getItem(TOKEN_KEY);
    if (!token) return;
    try {
      const resp = await fetch("/api/auth/me", {
        headers: { Authorization: "Bearer " + token },
      });
      if (resp.ok) {
        window.location.replace("/index.html");
      } else {
        localStorage.removeItem(TOKEN_KEY);
        localStorage.removeItem(USER_KEY);
      }
    } catch (_) {
      // Ignore network errors while checking session
    }
  }

  document.addEventListener("DOMContentLoaded", function () {
    checkExistingSession();

    const form = document.getElementById("loginForm");
    const usernameInput = document.getElementById("loginUsername");
    const passwordInput = document.getElementById("loginPassword");
    const toggleBtn = document.getElementById("togglePasswordBtn");
    const fillBtn = document.getElementById("fillDemoBtn");
    const submitBtn = document.getElementById("loginSubmitBtn");
    const errorBox = document.getElementById("loginErrorAlert");

    function showError(msg) {
      if (!errorBox) return;
      errorBox.textContent = msg;
      errorBox.classList.remove("hidden");
    }

    if (toggleBtn && passwordInput) {
      toggleBtn.addEventListener("click", function () {
        const isPw = passwordInput.type === "password";
        passwordInput.type = isPw ? "text" : "password";
        toggleBtn.textContent = isPw ? "Hide" : "Show";
      });
    }

    if (fillBtn && usernameInput && passwordInput) {
      fillBtn.addEventListener("click", function () {
        usernameInput.value = "admin@factmatch.in";
        passwordInput.value = "FactMatch@2026";
        if (errorBox) errorBox.classList.add("hidden");
      });
    }

    if (form && submitBtn) {
      form.addEventListener("submit", async function (e) {
        e.preventDefault();
        if (errorBox) errorBox.classList.add("hidden");

        const username = (usernameInput && usernameInput.value || "").trim();
        const password = (passwordInput && passwordInput.value) || "";

        if (!username || !password) {
          showError("Please enter both email/username and password.");
          return;
        }

        const original = submitBtn.innerHTML;
        submitBtn.disabled = true;
        submitBtn.innerHTML = '<span class="loading-spinner"></span> Signing In...';

        try {
          const resp = await fetch("/api/auth/login", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ username: username, password: password }),
          });
          const data = await resp.json();
          if (!resp.ok) {
            throw new Error(data.detail || "Invalid credentials.");
          }

          localStorage.setItem(TOKEN_KEY, data.token);
          localStorage.setItem(USER_KEY, JSON.stringify(data.user));
          window.location.href = "/index.html";
        } catch (err) {
          showError(err.message || "Unable to sign in.");
          submitBtn.disabled = false;
          submitBtn.innerHTML = original;
        }
      });
    }
  });
})();
