/**
 * SnapBook AI Chat client: submits questions via AJAX to /chat/ and renders
 * assistant replies with clickable bookmark citations.
 */

(function () {
  "use strict";

  document.addEventListener("DOMContentLoaded", () => {
    const chatMessages = document.getElementById("chatMessages");
    const chatForm = document.getElementById("chatForm");
    const questionInput = document.getElementById("chatQuestionInput");
    const submitBtn = document.getElementById("chatSubmitBtn");

    if (!chatMessages || !chatForm || !questionInput || !submitBtn) return;

    function scrollToBottom() {
      chatMessages.scrollTop = chatMessages.scrollHeight;
    }

    function appendBubble(role, text, citations = []) {
      const wrapper = document.createElement("div");
      wrapper.className = `d-flex flex-column ${role === "user" ? "align-items-end" : "align-items-start"}`;

      const bubble = document.createElement("div");
      bubble.className = `chat-bubble ${role === "user" ? "chat-bubble-user" : "chat-bubble-assistant"}`;
      bubble.textContent = text;
      wrapper.appendChild(bubble);

      if (role === "assistant" && citations.length > 0) {
        const citeRow = document.createElement("div");
        citeRow.className = "mt-2 d-flex flex-wrap gap-1";
        const label = document.createElement("span");
        label.className = "small text-body-secondary me-1";
        label.textContent = "Sources:";
        citeRow.appendChild(label);

        for (const bm of citations) {
          const link = document.createElement("a");
          link.href = `/bookmarks/${bm.id}/`;
          link.className = "badge text-bg-light border text-decoration-none text-body";
          link.textContent = bm.title.length > 42 ? bm.title.slice(0, 39) + "..." : bm.title;
          citeRow.appendChild(link);
        }
        wrapper.appendChild(citeRow);
      }

      chatMessages.appendChild(wrapper);
      scrollToBottom();
      return wrapper;
    }

    scrollToBottom();

    // IME-safe Enter guard
    questionInput.addEventListener("keydown", (event) => {
      if (event.key === "Enter" && event.isComposing) {
        event.preventDefault();
      }
    });

    chatForm.addEventListener("submit", async (event) => {
      event.preventDefault();
      const question = questionInput.value.trim();
      if (!question) return;

      appendBubble("user", question);
      questionInput.value = "";
      submitBtn.disabled = true;

      const thinkingNode = appendBubble("assistant", "Searching your bookmarks and thinking...");

      try {
        const formData = new FormData();
        formData.append("question", question);

        const response = await fetch(chatForm.action, {
          method: "POST",
          headers: {
            "X-CSRFToken": window.SnapBook.getCsrfToken(),
            "X-Requested-With": "XMLHttpRequest",
          },
          body: formData,
        });

        const data = await response.json();
        thinkingNode.remove();

        if (!response.ok) {
          appendBubble("assistant", data.error || "Could not get a response.");
        } else {
          appendBubble("assistant", data.content, data.cited_bookmarks || []);
        }
      } catch (err) {
        thinkingNode.remove();
        appendBubble("assistant", "Network error while contacting SnapBook AI.");
      } finally {
        submitBtn.disabled = false;
        questionInput.focus();
      }
    });
  });
})();
