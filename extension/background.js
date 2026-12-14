/**
 * SnapBook Manifest V3 Service Worker.
 * Registers a right-click context menu item ("Save page to SnapBook") and
 * handles page extraction + DRF API submission without storing state in globals.
 */

const DEFAULT_SERVER_URL = "https://snapbook-ai.onrender.com";

const EXTRACTOR_FILES = [
  "Readability.js",
  "platformDetector.js",
  "baseExtractor.js",
  "extractors/twitterExtractor.js",
  "extractors/instagramExtractor.js",
  "extractors/youtubeExtractor.js",
  "extractors/tiktokExtractor.js",
  "extractors/linkedinExtractor.js",
  "extractors/facebookExtractor.js",
  "extractors/redditExtractor.js",
  "extractors/articleExtractor.js",
  "content.js",
];

async function extractTabContent(tabId) {
  await chrome.scripting.executeScript({
    target: { tabId },
    files: EXTRACTOR_FILES,
  });

  const results = await chrome.scripting.executeScript({
    target: { tabId },
    func: () => (typeof window.__snapbookExtractPage === "function" ? window.__snapbookExtractPage() : null),
  });

  return results?.[0]?.result || null;
}

async function flashBadge(text, color) {
  await chrome.action.setBadgeText({ text });
  await chrome.action.setBadgeBackgroundColor({ color });
  await chrome.alarms.create("clear-snapbook-badge", { delayInMinutes: 0.1 });
}

chrome.alarms.onAlarm.addListener(async (alarm) => {
  if (alarm.name === "clear-snapbook-badge") {
    await chrome.action.setBadgeText({ text: "" });
  }
});

chrome.runtime.onInstalled.addListener(() => {
  chrome.contextMenus.create({
    id: "snapbook-save-page",
    title: "Save page to SnapBook",
    contexts: ["page", "link"],
  });
});

chrome.contextMenus.onClicked.addListener(async (info, tab) => {
  if (info.menuItemId !== "snapbook-save-page" || !tab?.id) return;

  const { authToken, serverUrl = DEFAULT_SERVER_URL } = await chrome.storage.local.get([
    "authToken",
    "serverUrl",
  ]);

  if (!authToken) {
    await flashBadge("LOGIN", "#f59e0b");
    return;
  }

  try {
    await chrome.action.setBadgeText({ text: "..." });
    await chrome.action.setBadgeBackgroundColor({ color: "#0ea5e9" });

    let payload;
    if (info.linkUrl) {
      payload = { url: info.linkUrl };
    } else if (tab.url && tab.url.startsWith("http")) {
      payload = (await extractTabContent(tab.id)) || { url: tab.url, title: tab.title || "" };
    } else {
      await flashBadge("ERR", "#ef4444");
      return;
    }

    const res = await fetch(`${serverUrl.replace(/\/$/, "")}/api/bookmarks/capture/`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Authorization: `Token ${authToken}`,
      },
      body: JSON.stringify(payload),
    });

    if (!res.ok) {
      await flashBadge("ERR", "#ef4444");
      return;
    }

    await flashBadge("OK", "#22c55e");
  } catch (_) {
    await flashBadge("ERR", "#ef4444");
  }
});

chrome.runtime.onMessage.addListener((message, sender, sendResponse) => {
  if (message.action === "extractActiveTab") {
    (async () => {
      try {
        const data = await extractTabContent(message.tabId);
        sendResponse({ ok: true, data });
      } catch (err) {
        sendResponse({ ok: false, error: err.message });
      }
    })();
    return true;
  }
});
