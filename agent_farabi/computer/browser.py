"""Browser controller for web automation."""

import base64
import logging
from dataclasses import dataclass
from typing import Any

logger = logging.getLogger(__name__)


@dataclass
class BrowserTab:
    """Represents a browser tab."""
    id: str
    url: str
    title: str


class BrowserController:
    """Controls browser for web automation using Playwright."""
    
    def __init__(self, headless: bool = False, sandbox_mode: bool = True):
        self.headless = headless
        self.sandbox_mode = sandbox_mode
        self._browser = None
        self._context = None
        self._page = None
    
    async def start(self) -> bool:
        """Start the browser."""
        try:
            from playwright.async_api import async_playwright
            
            self._playwright = await async_playwright().start()
            self._browser = await self._playwright.chromium.launch(headless=self.headless)
            self._context = await self._browser.new_context()
            self._page = await self._context.new_page()
            
            logger.info("Browser started")
            return True
            
        except ImportError:
            logger.error("playwright not installed: pip install playwright && playwright install")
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
        logger.info("Browser stopped")
    
    async def navigate(self, url: str) -> bool:
        """Navigate to a URL."""
        if not self._page:
            return False
        
        if self.sandbox_mode:
            # Only allow certain domains in sandbox mode
            allowed = ["google.com", "github.com", "wikipedia.org", "localhost"]
            if not any(d in url for d in allowed):
                logger.warning(f"[SANDBOX] URL not allowed: {url}")
                return False
        
        try:
            await self._page.goto(url, wait_until="domcontentloaded")
            return True
        except Exception as e:
            logger.error(f"Navigation failed: {e}")
            return False
    
    async def screenshot(self, full_page: bool = False) -> str:
        """Take a screenshot and return as base64."""
        if not self._page:
            return ""
        
        try:
            data = await self._page.screenshot(full_page=full_page)
            return base64.b64encode(data).decode()
        except Exception as e:
            logger.error(f"Screenshot failed: {e}")
            return ""
    
    async def click(self, selector: str) -> bool:
        """Click an element by selector."""
        if not self._page:
            return False
        
        try:
            await self._page.click(selector)
            return True
        except Exception as e:
            logger.error(f"Click failed: {e}")
            return False
    
    async def fill(self, selector: str, text: str) -> bool:
        """Fill a text input."""
        if not self._page:
            return False
        
        try:
            await self._page.fill(selector, text)
            return True
        except Exception as e:
            logger.error(f"Fill failed: {e}")
            return False
    
    async def type_text(self, selector: str, text: str, delay: int = 50) -> bool:
        """Type text character by character."""
        if not self._page:
            return False
        
        try:
            await self._page.type(selector, text, delay=delay)
            return True
        except Exception as e:
            logger.error(f"Type failed: {e}")
            return False
    
    async def press_key(self, key: str) -> bool:
        """Press a keyboard key."""
        if not self._page:
            return False
        
        try:
            await self._page.keyboard.press(key)
            return True
        except Exception as e:
            logger.error(f"Key press failed: {e}")
            return False
    
    async def get_text(self, selector: str) -> str:
        """Get text content of an element."""
        if not self._page:
            return ""
        
        try:
            return await self._page.text_content(selector) or ""
        except Exception as e:
            logger.error(f"Get text failed: {e}")
            return ""
    
    async def get_html(self, selector: str = "body") -> str:
        """Get HTML content of an element."""
        if not self._page:
            return ""
        
        try:
            return await self._page.inner_html(selector)
        except Exception as e:
            logger.error(f"Get HTML failed: {e}")
            return ""
    
    async def wait_for_selector(self, selector: str, timeout: int = 30000) -> bool:
        """Wait for an element to appear."""
        if not self._page:
            return False
        
        try:
            await self._page.wait_for_selector(selector, timeout=timeout)
            return True
        except Exception as e:
            logger.error(f"Wait for selector failed: {e}")
            return False
    
    async def evaluate(self, script: str) -> Any:
        """Execute JavaScript in the page."""
        if not self._page:
            return None
        
        if self.sandbox_mode:
            # Restrict dangerous operations in sandbox
            dangerous = ["fetch(", "XMLHttpRequest", "localStorage", "sessionStorage"]
            if any(d in script for d in dangerous):
                logger.warning("[SANDBOX] Script contains restricted operations")
                return None
        
        try:
            return await self._page.evaluate(script)
        except Exception as e:
            logger.error(f"Evaluate failed: {e}")
            return None
    
    async def get_url(self) -> str:
        """Get current page URL."""
        return self._page.url if self._page else ""
    
    async def get_title(self) -> str:
        """Get current page title."""
        return await self._page.title() if self._page else ""
    
    async def go_back(self) -> bool:
        """Navigate back."""
        if not self._page:
            return False
        try:
            await self._page.go_back()
            return True
        except Exception:
            return False
    
    async def go_forward(self) -> bool:
        """Navigate forward."""
        if not self._page:
            return False
        try:
            await self._page.go_forward()
            return True
        except Exception:
            return False
    
    async def scroll(self, direction: str = "down", amount: int = 500) -> bool:
        """Scroll the page."""
        if not self._page:
            return False
        
        try:
            delta = amount if direction == "down" else -amount
            await self._page.mouse.wheel(0, delta)
            return True
        except Exception as e:
            logger.error(f"Scroll failed: {e}")
            return False
