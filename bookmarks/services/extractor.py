"""Safe server-side URL content extraction for SnapBook bookmarks."""

from dataclasses import dataclass
import ipaddress
import socket
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup
import requests

from bookmarks.models import detect_platform_from_url

MAX_BYTES = 1_500_000
REQUEST_TIMEOUT = 10
MAX_CONTENT_CHARS = 12_000
MAX_REDIRECTS = 5


@dataclass
class ExtractedPage:
    """Result of fetching and extracting readable text from a URL."""

    url: str
    title: str = ""
    description: str = ""
    content: str = ""
    platform: str = "article"
    success: bool = True
    error: str = ""


def _is_public_hostname(hostname: str) -> bool:
    """Reject localhost, private, loopback, and link-local addresses (SSRF guard)."""
    if not hostname:
        return False
    lowered = hostname.lower().strip(".")
    if lowered in {"localhost", "127.0.0.1", "::1", "0.0.0.0"} or lowered.endswith(".local"):
        return False

    # Fast-path IP literals directly without DNS resolution
    try:
        ip_literal = ipaddress.ip_address(lowered)
        return not (
            ip_literal.is_private
            or ip_literal.is_loopback
            or ip_literal.is_link_local
            or ip_literal.is_multicast
            or ip_literal.is_reserved
            or ip_literal.is_unspecified
        )
    except ValueError:
        pass

    try:
        addr_info = socket.getaddrinfo(hostname, None)
    except OSError:
        return False

    if not addr_info:
        return False

    for item in addr_info:
        ip_str = item[4][0]
        try:
            ip_obj = ipaddress.ip_address(ip_str)
        except ValueError:
            return False
        if (
            ip_obj.is_private
            or ip_obj.is_loopback
            or ip_obj.is_link_local
            or ip_obj.is_multicast
            or ip_obj.is_reserved
            or ip_obj.is_unspecified
        ):
            return False
    return True


def _validate_target_url(target_url: str) -> tuple[bool, str]:
    """Validate URL scheme and verify its resolved host is a public IP."""
    parsed = urlparse((target_url or "").strip())
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        return False, "Invalid HTTP/HTTPS URL."
    if not _is_public_hostname(parsed.hostname):
        return False, "URL resolves to a non-public or unreachable host."
    return True, ""


def extract_webpage_content(url: str) -> ExtractedPage:
    """
    Fetch a public HTTP(S) URL with per-hop SSRF validation on redirects and
    extract clean title, meta description, and main readable text.
    """
    current_url = (url or "").strip()
    platform = detect_platform_from_url(current_url)

    ok, err = _validate_target_url(current_url)
    if not ok:
        return ExtractedPage(url=current_url, platform=platform, success=False, error=err)

    headers = {
        "User-Agent": "Mozilla/5.0 (compatible; SnapBook/1.0; +https://snapbook.local)",
        "Accept": "text/html,application/xhtml+xml,text/plain;q=0.9,*/*;q=0.8",
    }

    try:
        response = None
        for _ in range(MAX_REDIRECTS + 1):
            ok, err = _validate_target_url(current_url)
            if not ok:
                return ExtractedPage(
                    url=url,
                    platform=platform,
                    success=False,
                    error=f"Blocked redirect target: {err}",
                )

            response = requests.get(
                current_url,
                headers=headers,
                timeout=REQUEST_TIMEOUT,
                stream=True,
                allow_redirects=False,
            )

            if response.is_redirect or response.status_code in {301, 302, 303, 307, 308}:
                location = response.headers.get("Location")
                response.close()
                if not location:
                    return ExtractedPage(
                        url=url,
                        platform=platform,
                        success=False,
                        error="Redirect response missing Location header.",
                    )
                current_url = urljoin(current_url, location)
                continue
            break
        else:
            return ExtractedPage(
                url=url,
                platform=platform,
                success=False,
                error=f"Exceeded maximum redirects ({MAX_REDIRECTS}).",
            )

        assert response is not None
        response.raise_for_status()

        content_type = response.headers.get("Content-Type", "").lower()
        if "html" not in content_type and "text/plain" not in content_type:
            response.close()
            return ExtractedPage(
                url=url,
                platform=platform,
                success=False,
                error=f"Unsupported content type: {content_type or 'unknown'}",
            )

        chunks = []
        total_read = 0
        for chunk in response.iter_content(chunk_size=16384):
            if not chunk:
                continue
            chunks.append(chunk)
            total_read += len(chunk)
            if total_read >= MAX_BYTES:
                break
        response.close()

        encoding = response.encoding or "utf-8"
        raw_text = b"".join(chunks).decode(encoding, errors="replace")

        if "text/plain" in content_type:
            clean_plain = " ".join(raw_text.split())[:MAX_CONTENT_CHARS]
            return ExtractedPage(
                url=current_url,
                title=urlparse(current_url).netloc,
                content=clean_plain,
                platform=detect_platform_from_url(current_url),
                success=True,
            )

        soup = BeautifulSoup(raw_text, "html.parser")

        title = ""
        og_title = soup.find("meta", attrs={"property": "og:title"})
        if og_title and og_title.get("content"):
            title = og_title["content"].strip()
        elif soup.title and soup.title.string:
            title = soup.title.string.strip()

        description = ""
        meta_desc = soup.find("meta", attrs={"name": "description"}) or soup.find(
            "meta", attrs={"property": "og:description"}
        )
        if meta_desc and meta_desc.get("content"):
            description = meta_desc["content"].strip()

        for tag in soup(["script", "style", "noscript", "svg", "nav", "footer", "header", "aside"]):
            tag.decompose()

        main_container = (
            soup.find("article")
            or soup.find("main")
            or soup.find(attrs={"role": "main"})
            or soup.body
            or soup
        )

        paragraphs = [
            " ".join(el.get_text(" ", strip=True).split())
            for el in main_container.find_all(["h1", "h2", "h3", "p", "li"])
        ]
        meaningful = [p for p in paragraphs if len(p) > 25]
        extracted_text = "\n".join(meaningful) if meaningful else " ".join(
            main_container.get_text(" ", strip=True).split()
        )

        return ExtractedPage(
            url=current_url,
            title=title[:300],
            description=description[:500],
            content=extracted_text[:MAX_CONTENT_CHARS],
            platform=detect_platform_from_url(current_url),
            success=True,
        )

    except requests.Timeout:
        return ExtractedPage(
            url=url,
            platform=platform,
            success=False,
            error="Timed out while fetching webpage.",
        )
    except requests.RequestException as exc:
        return ExtractedPage(
            url=url,
            platform=platform,
            success=False,
            error=str(exc)[:240],
        )
