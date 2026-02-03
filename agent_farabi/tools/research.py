"""Research tools for deep information gathering."""

import asyncio
import json
import logging
import re
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from .web import WebTools, SearchResult

logger = logging.getLogger(__name__)


@dataclass
class ResearchSource:
    """A source used in research."""
    url: str
    title: str
    snippet: str
    relevance: float
    accessed_at: str


@dataclass
class ResearchReport:
    """A research report."""
    query: str
    summary: str
    key_findings: list[str]
    sources: list[ResearchSource]
    created_at: str
    confidence: float


class ResearchTools:
    """Deep research and information gathering tools."""
    
    def __init__(self, workspace_dir: Path):
        self.workspace_dir = workspace_dir
        self.reports_dir = workspace_dir / "research"
        self.reports_dir.mkdir(parents=True, exist_ok=True)
        self.web = WebTools()
    
    async def search_multiple(self, query: str, num_queries: int = 3,
                              results_per_query: int = 5) -> list[SearchResult]:
        """Search with multiple query variations."""
        queries = [query]
        
        # Generate query variations
        if num_queries > 1:
            queries.append(f"{query} explained")
            queries.append(f"{query} examples")
            if num_queries > 3:
                queries.append(f"how to {query}")
                queries.append(f"{query} best practices")
        
        all_results = []
        seen_urls = set()
        
        for q in queries[:num_queries]:
            results = await self.web.search_duckduckgo(q, max_results=results_per_query)
            for r in results:
                if r.url not in seen_urls:
                    seen_urls.add(r.url)
                    all_results.append(r)
        
        return all_results
    
    async def gather_content(self, urls: list[str], max_concurrent: int = 3) -> list[dict]:
        """Fetch content from multiple URLs concurrently."""
        semaphore = asyncio.Semaphore(max_concurrent)
        
        async def fetch_with_limit(url: str) -> dict:
            async with semaphore:
                page = await self.web.fetch_page(url, extract_text=True)
                if page:
                    return {
                        "url": url,
                        "title": page.title,
                        "content": page.content[:5000],  # Limit content size
                        "success": True,
                    }
                return {"url": url, "success": False}
        
        tasks = [fetch_with_limit(url) for url in urls]
        results = await asyncio.gather(*tasks)
        return [r for r in results if r.get("success")]
    
    async def deep_research(self, query: str, depth: int = 2) -> ResearchReport:
        """Perform deep research on a topic."""
        logger.info(f"Starting deep research: {query}")
        
        # Phase 1: Initial search
        search_results = await self.search_multiple(query, num_queries=3)
        
        # Phase 2: Gather content from top results
        urls = [r.url for r in search_results[:depth * 3]]
        content = await self.gather_content(urls)
        
        # Phase 3: Extract key information
        sources = []
        key_findings = []
        
        for item in content:
            sources.append(ResearchSource(
                url=item["url"],
                title=item["title"],
                snippet=item["content"][:200],
                relevance=0.8,
                accessed_at=datetime.utcnow().isoformat(),
            ))
            
            # Extract potential findings (sentences with key terms)
            sentences = re.split(r'[.!?]+', item["content"])
            query_terms = query.lower().split()
            for sentence in sentences:
                if any(term in sentence.lower() for term in query_terms):
                    clean = sentence.strip()
                    if 20 < len(clean) < 300 and clean not in key_findings:
                        key_findings.append(clean)
        
        # Limit findings
        key_findings = key_findings[:10]
        
        # Generate summary
        summary = f"Research on '{query}' gathered {len(sources)} sources with {len(key_findings)} key findings."
        
        report = ResearchReport(
            query=query,
            summary=summary,
            key_findings=key_findings,
            sources=sources,
            created_at=datetime.utcnow().isoformat(),
            confidence=min(0.9, len(sources) * 0.1),
        )
        
        # Save report
        self._save_report(report)
        
        return report

    def _save_report(self, report: ResearchReport) -> Path:
        """Save a research report to disk."""
        filename = f"{datetime.utcnow().strftime('%Y%m%d_%H%M%S')}_{self._slugify(report.query)}.json"
        path = self.reports_dir / filename
        
        data = {
            "query": report.query,
            "summary": report.summary,
            "key_findings": report.key_findings,
            "sources": [{"url": s.url, "title": s.title, "snippet": s.snippet,
                        "relevance": s.relevance, "accessed_at": s.accessed_at}
                       for s in report.sources],
            "created_at": report.created_at,
            "confidence": report.confidence,
        }
        
        path.write_text(json.dumps(data, indent=2))
        logger.info(f"Saved research report: {path}")
        return path
    
    def _slugify(self, text: str) -> str:
        """Convert text to a filename-safe slug."""
        text = text.lower()
        text = re.sub(r'[^\w\s-]', '', text)
        text = re.sub(r'[-\s]+', '-', text)
        return text[:50]
    
    def list_reports(self) -> list[dict]:
        """List all saved research reports."""
        reports = []
        for path in self.reports_dir.glob("*.json"):
            try:
                data = json.loads(path.read_text())
                reports.append({
                    "filename": path.name,
                    "query": data.get("query"),
                    "created_at": data.get("created_at"),
                    "sources_count": len(data.get("sources", [])),
                })
            except Exception:
                pass
        return sorted(reports, key=lambda x: x.get("created_at", ""), reverse=True)
    
    def load_report(self, filename: str) -> ResearchReport | None:
        """Load a saved research report."""
        path = self.reports_dir / filename
        if not path.exists():
            return None
        
        try:
            data = json.loads(path.read_text())
            return ResearchReport(
                query=data["query"],
                summary=data["summary"],
                key_findings=data["key_findings"],
                sources=[ResearchSource(**s) for s in data["sources"]],
                created_at=data["created_at"],
                confidence=data["confidence"],
            )
        except Exception as e:
            logger.error(f"Failed to load report: {e}")
            return None
    
    async def fact_check(self, claim: str) -> dict:
        """Attempt to verify a claim by searching for evidence."""
        # Search for the claim
        results = await self.web.search_duckduckgo(f'"{claim}"', max_results=5)
        
        # Search for counter-evidence
        counter_results = await self.web.search_duckduckgo(f'{claim} false OR myth OR debunked', max_results=3)
        
        supporting = len(results)
        contradicting = len([r for r in counter_results if any(
            word in r.snippet.lower() for word in ['false', 'myth', 'debunked', 'incorrect']
        )])
        
        if supporting > 3 and contradicting == 0:
            verdict = "likely_true"
            confidence = 0.7
        elif contradicting > 1:
            verdict = "disputed"
            confidence = 0.5
        elif supporting == 0:
            verdict = "unverified"
            confidence = 0.3
        else:
            verdict = "uncertain"
            confidence = 0.4
        
        return {
            "claim": claim,
            "verdict": verdict,
            "confidence": confidence,
            "supporting_sources": supporting,
            "contradicting_sources": contradicting,
            "sources": [{"title": r.title, "url": r.url} for r in results[:3]],
        }
    
    async def compare_topics(self, topic_a: str, topic_b: str) -> dict:
        """Compare two topics by gathering information on both."""
        results_a = await self.search_multiple(topic_a, num_queries=2)
        results_b = await self.search_multiple(topic_b, num_queries=2)
        
        return {
            "topic_a": {
                "name": topic_a,
                "sources_found": len(results_a),
                "top_results": [{"title": r.title, "snippet": r.snippet} for r in results_a[:3]],
            },
            "topic_b": {
                "name": topic_b,
                "sources_found": len(results_b),
                "top_results": [{"title": r.title, "snippet": r.snippet} for r in results_b[:3]],
            },
        }
    
    async def summarize_url(self, url: str) -> dict:
        """Fetch and summarize content from a URL."""
        page = await self.web.fetch_page(url, extract_text=True)
        
        if not page:
            return {"error": "Failed to fetch URL"}
        
        content = page.content
        
        # Extract key sentences (simple extractive summary)
        sentences = re.split(r'[.!?]+', content)
        sentences = [s.strip() for s in sentences if 30 < len(s.strip()) < 300]
        
        # Take first few and some from middle
        key_sentences = sentences[:3] + sentences[len(sentences)//2:len(sentences)//2+2]
        
        return {
            "url": url,
            "title": page.title,
            "summary": " ".join(key_sentences[:5]),
            "word_count": len(content.split()),
            "links_found": len(page.links),
        }
