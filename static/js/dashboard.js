/**
 * Dashboard client behaviors: AJAX favorite toggling, Quick Add loading state,
 * and native <dialog> delete confirmation.
 */

(function () {
  "use strict";

  document.addEventListener("DOMContentLoaded", () => {
    // Favorite toggle via DRF API
    document.querySelectorAll(".js-fav-btn").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const bookmarkId = btn.getAttribute("data-bookmark-id");
        if (!bookmarkId) return;

        btn.disabled = true;
        try {
          const response = await fetch(`/api/bookmarks/${bookmarkId}/toggle-favorite/`, {
            method: "POST",
            headers: {
              "X-CSRFToken": window.SnapBook.getCsrfToken(),
              "Content-Type": "application/json",
            },
          });
          const data = await response.json().catch(() => ({}));
          if (!response.ok) {
            throw new Error(data.detail || "Could not update favorite status.");
          }
          const icon = btn.querySelector("i");
          if (data.is_favorite) {
            btn.classList.remove("text-body-secondary");
            btn.classList.add("text-danger");
            btn.setAttribute("aria-pressed", "true");
            if (icon) icon.className = "bi bi-heart-fill";
            window.SnapBook.showToast("Added to favorites.", "success");
          } else {
            btn.classList.remove("text-danger");
            btn.classList.add("text-body-secondary");
            btn.setAttribute("aria-pressed", "false");
            if (icon) icon.className = "bi bi-heart";
            window.SnapBook.showToast("Removed from favorites.", "info");
          }
        } catch (err) {
          window.SnapBook.showToast(err.message || "Error toggling favorite.", "danger");
        } finally {
          btn.disabled = false;
        }
      });
    });

    // Quick Add submit feedback
    const quickAddForm = document.getElementById("quickAddForm");
    const quickAddBtn = document.getElementById("quickAddSubmitBtn");
    if (quickAddForm && quickAddBtn) {
      quickAddForm.addEventListener("submit", () => {
        quickAddBtn.disabled = true;
        quickAddBtn.innerHTML =
          '<span class="spinner-border spinner-border-sm me-1" aria-hidden="true"></span>Analyzing...';
      });
    }

    // Native <dialog> delete confirmation
    const deleteDialog = document.getElementById("deleteConfirmDialog");
    const deleteForm = document.getElementById("deleteConfirmForm");
    const deleteName = document.getElementById("deleteBookmarkName");
    const cancelBtn = document.getElementById("cancelDeleteBtn");

    document.querySelectorAll(".js-delete-trigger").forEach((btn) => {
      btn.addEventListener("click", () => {
        if (!deleteDialog || !deleteForm) return;
        deleteForm.action = btn.getAttribute("data-delete-url") || "";
        if (deleteName) {
          deleteName.textContent = btn.getAttribute("data-bookmark-title") || "this bookmark";
        }
        deleteDialog.showModal();
      });
    });

    if (cancelBtn && deleteDialog) {
      cancelBtn.addEventListener("click", () => deleteDialog.close());
    }
  });
})();
