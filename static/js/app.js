/**
 * SnapBook shared client utilities: theme toggle, CSRF helper, toast notifications,
 * and accessible password visibility toggles.
 */

(function () {
  "use strict";

  function getCookie(name) {
    const cookies = document.cookie ? document.cookie.split(";") : [];
    for (const raw of cookies) {
      const cookie = raw.trim();
      if (cookie.startsWith(name + "=")) {
        return decodeURIComponent(cookie.substring(name.length + 1));
      }
    }
    return "";
  }

  window.SnapBook = window.SnapBook || {};
  window.SnapBook.getCsrfToken = function () {
    return getCookie("csrftoken");
  };

  window.SnapBook.showToast = function (message, variant = "info") {
    const region = document.getElementById("toastRegion");
    const live = document.getElementById("toastLiveRegion");
    if (!region) return;

    const toast = document.createElement("div");
    toast.className = `sb-toast d-flex align-items-center justify-content-between gap-2 border-${variant}`;
    if (Object.hasOwn(HTMLElement.prototype, "popover")) {
      toast.setAttribute("popover", "manual");
    }

    const text = document.createElement("span");
    text.className = "small";
    text.textContent = message;

    const closeBtn = document.createElement("button");
    closeBtn.type = "button";
    closeBtn.className = "btn-close btn-sm";
    closeBtn.setAttribute("aria-label", "Dismiss notification");
    closeBtn.addEventListener("click", () => toast.remove());

    toast.append(text, closeBtn);
    region.appendChild(toast);

    if (typeof toast.showPopover === "function") {
      try {
        toast.showPopover();
      } catch (_) {
        // Fallback when element isn't connected or popover unsupported
      }
    }

    if (live) {
      live.textContent = message;
    }

    setTimeout(() => {
      if (toast.isConnected && !toast.matches(":focus-within")) {
        toast.remove();
      }
    }, 4000);
  };

  // Theme toggle (syncs Bootstrap data-bs-theme + <meta name="color-scheme">)
  function applyTheme(stored) {
    const meta = document.querySelector('meta[name="color-scheme"]');
    const systemDark = window.matchMedia("(prefers-color-scheme: dark)").matches;
    const resolved = stored === "light" || stored === "dark" ? stored : systemDark ? "dark" : "light";

    if (meta) {
      meta.content = stored || "light dark";
    }
    document.documentElement.setAttribute("data-bs-theme", resolved);

    const toggleBtn = document.getElementById("themeToggleBtn");
    if (toggleBtn) {
      const icon = toggleBtn.querySelector("i");
      if (icon) {
        icon.className = resolved === "dark" ? "bi bi-sun" : "bi bi-moon-stars";
      }
      toggleBtn.setAttribute(
        "aria-label",
        resolved === "dark" ? "Switch to light theme" : "Switch to dark theme"
      );
    }
  }

  document.addEventListener("DOMContentLoaded", () => {
    let storedTheme = null;
    try {
      storedTheme = localStorage.getItem("snapbook-color-scheme");
    } catch (_) {}
    applyTheme(storedTheme);

    const toggleBtn = document.getElementById("themeToggleBtn");
    if (toggleBtn) {
      toggleBtn.addEventListener("click", () => {
        const currentResolved = document.documentElement.getAttribute("data-bs-theme") || "light";
        const target = currentResolved === "dark" ? "light" : "dark";
        const systemDark = window.matchMedia("(prefers-color-scheme: dark)").matches;
        const systemScheme = systemDark ? "dark" : "light";

        try {
          if (target === systemScheme) {
            localStorage.removeItem("snapbook-color-scheme");
            applyTheme(null);
          } else {
            localStorage.setItem("snapbook-color-scheme", target);
            applyTheme(target);
          }
        } catch (_) {
          applyTheme(target);
        }
      });
    }

    // Password reveal buttons
    document.querySelectorAll("[data-toggle-password]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const targetId = btn.getAttribute("data-toggle-password");
        const input = document.getElementById(targetId);
        if (!input) return;
        const showing = input.type === "text";
        input.type = showing ? "password" : "text";
        btn.setAttribute("aria-pressed", String(!showing));
        btn.setAttribute("aria-label", showing ? "Show password" : "Hide password");
      });
    });

    // Profile API token copy button
    const copyTokenBtn = document.getElementById("copyTokenBtn");
    const apiTokenField = document.getElementById("apiTokenField");
    if (copyTokenBtn && apiTokenField) {
      copyTokenBtn.addEventListener("click", async () => {
        try {
          await navigator.clipboard.writeText(apiTokenField.value);
          window.SnapBook.showToast("API token copied to clipboard.", "success");
        } catch (_) {
          apiTokenField.select();
          window.SnapBook.showToast("Select and copy the token manually.", "info");
        }
      });
    }

    // Detail page delete confirmation <dialog>
    const detailDialog = document.getElementById("detailDeleteDialog");
    document.getElementById("openDetailDeleteDialog")?.addEventListener("click", () => {
      detailDialog?.showModal();
    });
    document.getElementById("cancelDetailDelete")?.addEventListener("click", () => {
      detailDialog?.close();
    });
  });
})();
