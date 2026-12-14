/**
 * SnapBook Content Extractor Entrypoint (injected on-demand via chrome.scripting).
 * Extracts clean webpage text using Readability + platform-specific extractors
 * and returns a normalized payload to the popup or service worker.
 */

(function () {
  "use strict";

  function buildPayload(data, fallbackTitle, fallbackUrl) {
    const parts = [];
    if (data.author) {
      const authorName =
        typeof data.author === "object"
          ? data.author.name || data.author.username || ""
          : data.author;
      if (authorName) parts.push(`Author: ${authorName}`);
    }
    if (data.channel?.name) parts.push(`Channel: ${data.channel.name}`);
    if (data.subreddit) parts.push(`Subreddit: r/${data.subreddit}`);
    if (data.description) parts.push(data.description);
    if (data.caption) parts.push(data.caption);
    if (data.text) parts.push(data.text);
    if (data.excerpt && !data.text) parts.push(data.excerpt);

    const tags = []
      .concat(Array.isArray(data.tags) ? data.tags : [])
      .concat(Array.isArray(data.hashtags) ? data.hashtags : [])
      .map((t) => String(t).replace(/^#/, "").trim().toLowerCase())
      .filter(Boolean);

    return {
      url: data.url || fallbackUrl,
      title: (data.title || fallbackTitle || "").slice(0, 300),
      content: parts.join("\n\n").slice(0, 12000),
      platform: data.platform || "article",
      tags: [...new Set(tags)].slice(0, 6),
    };
  }

  window.__snapbookExtractPage = function () {
    const url = window.location.href;
    const platform = typeof detectPlatform === "function" ? detectPlatform(url) : "article";

    try {
      let data = null;
      switch (platform) {
        case "twitter":
          data = new TwitterExtractor().extract();
          break;
        case "instagram":
          data = new InstagramExtractor().extract();
          break;
        case "facebook":
          data = new FacebookExtractor().extract();
          break;
        case "youtube":
          data = new YouTubeExtractor().extract();
          break;
        case "tiktok":
          data = new TikTokExtractor().extract();
          break;
        case "linkedin":
          data = new LinkedInExtractor().extract();
          break;
        case "reddit":
          data = new RedditExtractor().extract();
          break;
        default:
          data = new ArticleExtractor().extract();
      }
      return buildPayload(data || {}, document.title, url);
    } catch (_) {
      try {
        const fallback = new ArticleExtractor().extract();
        return buildPayload(fallback || {}, document.title, url);
      } catch (innerErr) {
        return {
          url,
          title: document.title || url,
          content: document.body?.innerText?.slice(0, 8000) || "",
          platform,
          tags: [],
        };
      }
    }
  };
})();
