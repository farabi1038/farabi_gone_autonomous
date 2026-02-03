"""Semantic browser with accessibility tree snapshots."""

import asyncio
import logging
import re
from dataclasses import dataclass, field
from typing import Any

logger = logging.getLogger(__name__)


@dataclass
class AccessibilityNode:
    """A node in the accessibility tree."""
    ref: int
    role: str
    name: str
    value: str = ""
    children: list["AccessibilityNode"] = field(default_factory=list)
    bounds: dict = field(default_factory=dict)
    focusable: bool = False
    focused: bool = False
    
    def to_text(self, indent: int = 0) -> str:
        """Convert to text representation."""
        prefix = "  " * indent
        parts = [self.role]
        if self.name:
            parts.append(f'"{self.name}"')
        if self.value:
            parts.append(f'value="{self.value}"')
        parts.append(f"[ref={self.ref}]")
        
        line = f"{prefix}- {' '.join(parts)}"
        lines = [line]
        
        for child in self.children:
            lines.append(child.to_text(indent + 1))
        
        return "\n".join(lines)


@dataclass
class SemanticSnapshot:
    """A semantic snapshot of a web page."""
    url: str
    title: str
    tree: str  # Text representation of accessibility tree
    interactive_elements: list[dict]
    forms: list[dict]
    links: list[dict]
    headings: list[dict]


class SemanticBrowser:
    """Browser with semantic accessibility tree snapshots."""
    
    def __init__(self, headless: bool = True, sandbox_mode: bool = True):
        self.headless = headless
        self.sandbox_mode = sandbox_mode
        self._browser = None
        self._context = None
        self._page = None
        self._ref_counter = 0
        self._ref_map: dict[int, str] = {}  # ref -> selector
    
    async def start(self) -> bool:
        """Start the browser."""
        try:
            from playwright.async_api import async_playwright
            
            self._playwright = await async_playwright().start()
            self._browser = await self._playwright.chromium.launch(headless=self.headless)
            self._context = await self._browser.new_context()
            self._page = await self._context.new_page()
            
            logger.info("Semantic browser started")
            return True
            
        except ImportError:
            logger.error("playwright not installed")
            return False
        except Exception as e:
            logger.error(f"Failed to start browser: {e}")
            return False
    
    async def stop(self) -> None:
        """Stop the browser."""
        if self._browser:
            await self._browser.close()
        if hasattr(self, '_playwright'):
            await self._playwright.stop()
    
    async def navigate(self, url: str) -> bool:
        """Navigate to a URL."""
        if not self._page:
            return False
        
        try:
            await self._page.goto(url, wait_until="domcontentloaded")
            return True
        except Exception as e:
            logger.error(f"Navigation failed: {e}")
            return False
    
    async def get_snapshot(self) -> SemanticSnapshot:
        """Get a semantic snapshot of the current page."""
        if not self._page:
            return None
        
        self._ref_counter = 0
        self._ref_map = {}
        
        # Get accessibility tree
        tree_text = await self._build_accessibility_tree()
        
        # Get interactive elements
        interactive = await self._get_interactive_elements()
        
        # Get forms
        forms = await self._get_forms()
        
        # Get links
        links = await self._get_links()
        
        # Get headings
        headings = await self._get_headings()
        
        return SemanticSnapshot(
            url=self._page.url,
            title=await self._page.title(),
            tree=tree_text,
            interactive_elements=interactive,
            forms=forms,
            links=links,
            headings=headings,
        )
    
    async def _build_accessibility_tree(self) -> str:
        """Build text representation of accessibility tree."""
        try:
            # Use Playwright's accessibility API
            snapshot = await self._page.accessibility.snapshot()
            if not snapshot:
                return "Empty page"
            
            return self._format_ax_node(snapshot)
        except Exception as e:
            logger.error(f"Failed to get accessibility tree: {e}")
            return f"Error: {e}"
    
    def _format_ax_node(self, node: dict, indent: int = 0) -> str:
        """Format an accessibility node."""
        self._ref_counter += 1
        ref = self._ref_counter
        
        prefix = "  " * indent
        role = node.get("role", "unknown")
        name = node.get("name", "")
        value = node.get("value", "")
        
        parts = [role]
        if name:
            parts.append(f'"{name[:50]}"')
        if value:
            parts.append(f'value="{value[:30]}"')
        parts.append(f"[ref={ref}]")
        
        lines = [f"{prefix}- {' '.join(parts)}"]
        
        for child in node.get("children", []):
            lines.append(self._format_ax_node(child, indent + 1))
        
        return "\n".join(lines)

    async def _get_interactive_elements(self) -> list[dict]:
        """Get all interactive elements."""
        elements = []
        
        selectors = [
            ("button", "button"),
            ("input", "input"),
            ("select", "select"),
            ("textarea", "textarea"),
            ("[role='button']", "button"),
            ("[role='link']", "link"),
            ("[role='checkbox']", "checkbox"),
            ("[role='radio']", "radio"),
        ]
        
        for selector, role in selectors:
            try:
                els = await self._page.query_selector_all(selector)
                for el in els[:20]:  # Limit per type
                    self._ref_counter += 1
                    ref = self._ref_counter
                    
                    name = await el.get_attribute("aria-label") or \
                           await el.get_attribute("name") or \
                           await el.inner_text() or ""
                    
                    self._ref_map[ref] = selector
                    elements.append({
                        "ref": ref,
                        "role": role,
                        "name": name[:50],
                        "selector": selector,
                    })
            except Exception:
                pass
        
        return elements
    
    async def _get_forms(self) -> list[dict]:
        """Get all forms on the page."""
        forms = []
        
        try:
            form_els = await self._page.query_selector_all("form")
            for i, form in enumerate(form_els[:10]):
                self._ref_counter += 1
                ref = self._ref_counter
                
                action = await form.get_attribute("action") or ""
                method = await form.get_attribute("method") or "get"
                
                # Get form fields
                fields = []
                inputs = await form.query_selector_all("input, select, textarea")
                for inp in inputs[:20]:
                    field_name = await inp.get_attribute("name") or ""
                    field_type = await inp.get_attribute("type") or "text"
                    fields.append({"name": field_name, "type": field_type})
                
                forms.append({
                    "ref": ref,
                    "action": action,
                    "method": method,
                    "fields": fields,
                })
        except Exception as e:
            logger.error(f"Failed to get forms: {e}")
        
        return forms
    
    async def _get_links(self) -> list[dict]:
        """Get all links on the page."""
        links = []
        
        try:
            link_els = await self._page.query_selector_all("a[href]")
            for link in link_els[:50]:
                self._ref_counter += 1
                ref = self._ref_counter
                
                href = await link.get_attribute("href") or ""
                text = await link.inner_text() or ""
                
                links.append({
                    "ref": ref,
                    "href": href,
                    "text": text[:50],
                })
        except Exception:
            pass
        
        return links
    
    async def _get_headings(self) -> list[dict]:
        """Get all headings on the page."""
        headings = []
        
        for level in range(1, 7):
            try:
                h_els = await self._page.query_selector_all(f"h{level}")
                for h in h_els[:10]:
                    text = await h.inner_text() or ""
                    headings.append({
                        "level": level,
                        "text": text[:100],
                    })
            except Exception:
                pass
        
        return headings
    
    async def click_ref(self, ref: int) -> bool:
        """Click an element by reference number."""
        # Find element with matching ref in snapshot
        try:
            # Re-query interactive elements to find the one with this ref
            elements = await self._get_interactive_elements()
            for el in elements:
                if el.get("ref") == ref:
                    await self._page.click(el["selector"])
                    return True
            return False
        except Exception as e:
            logger.error(f"Click failed: {e}")
            return False
    
    async def fill_ref(self, ref: int, text: str) -> bool:
        """Fill an input by reference number."""
        try:
            elements = await self._get_interactive_elements()
            for el in elements:
                if el.get("ref") == ref and el.get("role") in ("input", "textarea"):
                    await self._page.fill(el["selector"], text)
                    return True
            return False
        except Exception as e:
            logger.error(f"Fill failed: {e}")
            return False
    
    async def type_text(self, text: str) -> bool:
        """Type text at current focus."""
        try:
            await self._page.keyboard.type(text)
            return True
        except Exception as e:
            logger.error(f"Type failed: {e}")
            return False
    
    async def press_key(self, key: str) -> bool:
        """Press a key."""
        try:
            await self._page.keyboard.press(key)
            return True
        except Exception as e:
            logger.error(f"Key press failed: {e}")
            return False
    
    async def scroll(self, direction: str = "down", amount: int = 500) -> bool:
        """Scroll the page."""
        try:
            delta = amount if direction == "down" else -amount
            await self._page.mouse.wheel(0, delta)
            return True
        except Exception:
            return False
    
    def format_snapshot_for_llm(self, snapshot: SemanticSnapshot) -> str:
        """Format snapshot for LLM consumption (token-efficient)."""
        lines = [
            f"Page: {snapshot.title}",
            f"URL: {snapshot.url}",
            "",
            "## Accessibility Tree",
            snapshot.tree[:3000],  # Limit tree size
            "",
        ]
        
        if snapshot.interactive_elements:
            lines.append("## Interactive Elements")
            for el in snapshot.interactive_elements[:20]:
                lines.append(f"- {el['role']} \"{el['name']}\" [ref={el['ref']}]")
            lines.append("")
        
        if snapshot.forms:
            lines.append("## Forms")
            for form in snapshot.forms:
                fields = ", ".join(f["name"] for f in form["fields"][:5])
                lines.append(f"- Form [ref={form['ref']}]: {fields}")
            lines.append("")
        
        if snapshot.headings:
            lines.append("## Headings")
            for h in snapshot.headings[:10]:
                lines.append(f"- H{h['level']}: {h['text']}")
        
        return "\n".join(lines)
