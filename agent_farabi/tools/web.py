"""Web tools for search and content fetching."""

import asyncio
import json
import logging
import re
from dataclasses import dataclass
from datetime import datetime
from typing import Any
from urllib.parse import quote_plus, urlparse

logger = logging.getLogger(__name__)


@dataclass
class SearchResult:
    """A web search result."""
    title: str
    url: str
    snippet: str
    domain: str


@dataclass
class WebPage:
    """Fetched web page content."""
    url: str
    title: str
    content: str
    links: list[dict]
    status_code: int


class WebTools:
    """Web search and content fetching tools."""
    
    def __init__(self, user_agent: str = None):
        self.user_agent = user_agent or "agent_agent_Farabi/0.1 (AI Agent)"
        self._session = None
    
    async def _get_session(self):
        """Get or create aiohttp session."""
        if self._session is None:
            import aiohttp
            self._session = aiohttp.ClientSession(
                headers={"User-Agent": self.user_agent}
            )
        return self._session
    
    async def close(self):
        """Close the session."""
        if self._session:
            await self._session.close()
            self._session = None
    
    async def search_duckduckgo(self, query: str, max_results: int = 10) -> list[SearchResult]:
        """Search using DuckDuckGo HTML (no API key needed)."""
        try:
            session = await self._get_session()
            url = f"https://html.duckduckgo.com/html/?q={quote_plus(query)}"
            
            async with session.get(url) as resp:
                if resp.status != 200:
                    return []
                
                html = await resp.text()
                results = []
                
                # Parse results from HTML
                result_pattern = r'<a class="result__a" href="([^"]+)"[^>]*>([^<]+)</a>.*?<a class="result__snippet"[^>]*>([^<]+)</a>'
                matches = re.findall(result_pattern, html, re.DOTALL)
                
                for match in matches[:max_results]:
                    url, title, snippet = match
                    domain = urlparse(url).netloc
                    results.append(SearchResult(
                        title=title.strip(),
                        url=url,
                        snippet=snippet.strip(),
                        domain=domain,
                    ))
                
                return results
                
        except Exception as e:
            logger.error(f"Search failed: {e}")
            return []
    
    async def fetch_page(self, url: str, max_size: int = 500_000,
                         extract_text: bool = True) -> WebPage | None:
        """Fetch a web page and extract content."""
        try:
            session = await self._get_session()
            
            async with session.get(url, timeout=30) as resp:
                if resp.status != 200:
                    return WebPage(
                        url=url,
                        title="",
                        content=f"HTTP Error: {resp.status}",
                        links=[],
                        status_code=resp.status,
                    )
                
                content_type = resp.headers.get("Content-Type", "")
                if "text/html" not in content_type and "text/plain" not in content_type:
                    return WebPage(
                        url=url,
                        title="",
                        content=f"Unsupported content type: {content_type}",
                        links=[],
                        status_code=resp.status,
                    )
                
                html = await resp.text()
                if len(html) > max_size:
                    html = html[:max_size]
                
                title = ""
                title_match = re.search(r"<title[^>]*>([^<]+)</title>", html, re.IGNORECASE)
                if title_match:
                    title = title_match.group(1).strip()
                
                # Extract links
                links = []
                link_pattern = r'<a[^>]+href="([^"]+)"[^>]*>([^<]*)</a>'
                for match in re.findall(link_pattern, html, re.IGNORECASE)[:50]:
                    href, text = match
                    if href.startswith(("http://", "https://", "/")):
                        links.append({"url": href, "text": text.strip()})
                
                # Extract text content
                if extract_text:
                    content = self._html_to_text(html)
                else:
                    content = html
                
                return WebPage(
                    url=url,
                    title=title,
                    content=content,
                    links=links,
                    status_code=resp.status,
                )
                
        except Exception as e:
            logger.error(f"Fetch failed: {e}")
            return None
    
    def _html_to_text(self, html: str) -> str:
        """Convert HTML to plain text."""
        # Remove script and style elements
        html = re.sub(r"<script[^>]*>.*?</script>", "", html, flags=re.DOTALL | re.IGNORECASE)
        html = re.sub(r"<style[^>]*>.*?</style>", "", html, flags=re.DOTALL | re.IGNORECASE)
        
        # Remove HTML comments
        html = re.sub(r"<!--.*?-->", "", html, flags=re.DOTALL)
        
        # Convert common elements
        html = re.sub(r"<br\s*/?>", "\n", html, flags=re.IGNORECASE)
        html = re.sub(r"<p[^>]*>", "\n\n", html, flags=re.IGNORECASE)
        html = re.sub(r"<div[^>]*>", "\n", html, flags=re.IGNORECASE)
        html = re.sub(r"<h[1-6][^>]*>", "\n\n## ", html, flags=re.IGNORECASE)
        html = re.sub(r"</h[1-6]>", "\n", html, flags=re.IGNORECASE)
        html = re.sub(r"<li[^>]*>", "\n- ", html, flags=re.IGNORECASE)
        
        # Remove remaining tags
        html = re.sub(r"<[^>]+>", "", html)
        
        # Decode entities
        html = html.replace("&nbsp;", " ")
        html = html.replace("&amp;", "&")
        html = html.replace("&lt;", "<")
        html = html.replace("&gt;", ">")
        html = html.replace("&quot;", '"')
        
        # Clean up whitespace
        html = re.sub(r"\n\s*\n\s*\n", "\n\n", html)
        html = re.sub(r"[ \t]+", " ", html)
        
        return html.strip()
    
    async def fetch_json(self, url: str, headers: dict = None) -> dict | None:
        """Fetch JSON from a URL."""
        try:
            session = await self._get_session()
            req_headers = headers or {}
            
            async with session.get(url, headers=req_headers, timeout=30) as resp:
                if resp.status != 200:
                    return {"error": f"HTTP {resp.status}"}
                return await resp.json()
                
        except Exception as e:
            logger.error(f"JSON fetch failed: {e}")
            return {"error": str(e)}
    
    async def download_file(self, url: str, save_path: str,
                            max_size: int = 50_000_000) -> bool:
        """Download a file from URL."""
        try:
            session = await self._get_session()
            
            async with session.get(url, timeout=300) as resp:
                if resp.status != 200:
                    return False
                
                content_length = int(resp.headers.get("Content-Length", 0))
                if content_length > max_size:
                    logger.error(f"File too large: {content_length} bytes")
                    return False
                
                with open(save_path, "wb") as f:
                    total = 0
                    async for chunk in resp.content.iter_chunked(8192):
                        total += len(chunk)
                        if total > max_size:
                            return False
                        f.write(chunk)
                
                return True
                
        except Exception as e:
            logger.error(f"Download failed: {e}")
            return False
    
    async def check_url(self, url: str) -> dict:
        """Check if a URL is accessible."""
        try:
            session = await self._get_session()
            
            async with session.head(url, timeout=10, allow_redirects=True) as resp:
                return {
                    "accessible": resp.status < 400,
                    "status_code": resp.status,
                    "content_type": resp.headers.get("Content-Type", ""),
                    "content_length": resp.headers.get("Content-Length", ""),
                    "final_url": str(resp.url),
                }
                
        except Exception as e:
            return {
                "accessible": False,
                "error": str(e),
            }
