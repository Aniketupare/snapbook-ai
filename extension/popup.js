/**
 * SnapBook Popup Controller (Manifest V3, async/await, token-authenticated).
 */

const DEFAULT_SERVER_URL = "https://snapbook-ai.onrender.com";
const LOCAL_SERVER_URL = "http://127.0.0.1:8010";

document.addEventListener("DOMContentLoaded", async () => {
  const authSection = document.getElementById("authSection");
  const captureSection = document.getElementById("captureSection");
  const userBadge = document.getElementById("userBadge");

  const loginForm = document.getElementById("loginForm");
  const serverUrlInput = document.getElementById("serverUrlInput");
  const useLocalhostBtn = document.getElementById("useLocalhostBtn");
  const usernameInput = document.getElementById("usernameInput");
  const passwordInput = document.getElementById("passwordInput");
  const loginBtn = document.getElementById("loginBtn");
  const authStatus = document.getElementById("authStatus");
  const openRegisterBtn = document.getElementById("openRegisterBtn");

  const categoryInput = document.getElementById("categoryInput");
  const captureBtn = document.getElementById("captureBtn");
  const dashboardBtn = document.getElementById("dashboardBtn");
  const logoutBtn = document.getElementById("logoutBtn");
  const appStatus = document.getElementById("appStatus");

  function setStatus(el, message, kind = "") {
    el.textContent = message;
    el.className = `status ${kind}`.trim();
  }

  function showAuth(serverUrl = DEFAULT_SERVER_URL) {
    authSection.hidden = false;
    captureSection.hidden = true;
    userBadge.hidden = true;
    serverUrlInput.value = serverUrl;
    setStatus(authStatus, "");
  }

  function showCapture(username) {
    authSection.hidden = true;
    captureSection.hidden = false;
    userBadge.hidden = false;
    userBadge.textContent = username || "Signed in";
    setStatus(appStatus, "Ready to capture.");
  }

  const stored = await chrome.storage.local.get(["authToken", "username", "serverUrl"]);
  const activeServerUrl = (stored.serverUrl || DEFAULT_SERVER_URL).replace(/\/$/, "");

  if (stored.authToken) {
    showCapture(stored.username);
  } else {
    showAuth(activeServerUrl);
  }

  if (useLocalhostBtn) {
    useLocalhostBtn.addEventListener("click", () => {
      const usingLocal = serverUrlInput.value.trim().startsWith("http://127.0.0.1");
      serverUrlInput.value = usingLocal ? DEFAULT_SERVER_URL : LOCAL_SERVER_URL;
      useLocalhostBtn.textContent = usingLocal
        ? "Switch to localhost (127.0.0.1:8010)"
        : "Switch to production (snapbook-ai.onrender.com)";
    });
  }

  loginForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    const serverUrl = serverUrlInput.value.trim().replace(/\/$/, "");
    const username = usernameInput.value.trim();
    const password = passwordInput.value;

    loginBtn.disabled = true;
    setStatus(authStatus, "Signing in...");

    try {
      const response = await fetch(`${serverUrl}/api/auth/login/`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ username, password }),
      });

      const data = await response.json().catch(() => ({}));
      if (!response.ok || !data.token) {
        throw new Error(data.non_field_errors?.[0] || "Invalid credentials.");
      }

      await chrome.storage.local.set({
        authToken: data.token,
        username: data.user?.username || username,
        serverUrl,
      });

      passwordInput.value = "";
      showCapture(data.user?.username || username);
    } catch (err) {
      setStatus(authStatus, err.message || "Could not connect to server.", "error");
    } finally {
      loginBtn.disabled = false;
    }
  });

  openRegisterBtn.addEventListener("click", async () => {
    const serverUrl = (serverUrlInput.value.trim() || DEFAULT_SERVER_URL).replace(/\/$/, "");
    await chrome.tabs.create({ url: `${serverUrl}/accounts/register/` });
  });

  captureBtn.addEventListener("click", async () => {
    captureBtn.disabled = true;
    setStatus(appStatus, "Extracting page content...");

    try {
      const { authToken, serverUrl = DEFAULT_SERVER_URL } = await chrome.storage.local.get([
        "authToken",
        "serverUrl",
      ]);
      if (!authToken) {
        showAuth(serverUrl);
        return;
      }

      const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
      if (!tab?.id || !tab.url || !tab.url.startsWith("http")) {
        throw new Error("Only HTTP/HTTPS webpages can be captured.");
      }

      const extractResult = await chrome.runtime.sendMessage({
        action: "extractActiveTab",
        tabId: tab.id,
      });

      if (!extractResult?.ok || !extractResult.data) {
        throw new Error(extractResult?.error || "Page extraction failed.");
      }

      const payload = {
        ...extractResult.data,
        category_name: categoryInput.value.trim(),
      };

      setStatus(appStatus, "Saving & summarizing with Gemini AI...");
      const base = serverUrl.replace(/\/$/, "");
      const res = await fetch(`${base}/api/bookmarks/capture/`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Token ${authToken}`,
        },
        body: JSON.stringify(payload),
      });

      if (res.status === 401) {
        await chrome.storage.local.remove(["authToken", "username"]);
        showAuth(base);
        setStatus(authStatus, "Session expired. Please sign in again.", "error");
        return;
      }

      const saved = await res.json().catch(() => ({}));
      if (!res.ok) {
        throw new Error(saved.detail || saved.url?.[0] || "Failed to save bookmark.");
      }

      categoryInput.value = "";
      setStatus(appStatus, `Saved: "${saved.title}"`, "ok");
    } catch (err) {
      setStatus(appStatus, err.message || "Capture failed.", "error");
    } finally {
      captureBtn.disabled = false;
    }
  });

  dashboardBtn.addEventListener("click", async () => {
    const { serverUrl = DEFAULT_SERVER_URL } = await chrome.storage.local.get("serverUrl");
    await chrome.tabs.create({ url: serverUrl.replace(/\/$/, "") + "/" });
  });

  logoutBtn.addEventListener("click", async () => {
    const { authToken, serverUrl = DEFAULT_SERVER_URL } = await chrome.storage.local.get([
      "authToken",
      "serverUrl",
    ]);

    if (authToken) {
      try {
        await fetch(`${serverUrl.replace(/\/$/, "")}/api/auth/logout/`, {
          method: "POST",
          headers: { Authorization: `Token ${authToken}` },
        });
      } catch (_) {
        // Ignore network errors on sign-out and clear local storage anyway
      }
    }

    await chrome.storage.local.remove(["authToken", "username"]);
    showAuth(serverUrl);
  });
});
