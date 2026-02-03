"""Computer controller for desktop automation."""

import base64
import logging
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

logger = logging.getLogger(__name__)


@dataclass
class ScreenInfo:
    """Information about the screen."""
    width: int
    height: int
    scale: float = 1.0


class ComputerController:
    """Controls computer for desktop automation (mouse, keyboard, screenshots)."""
    
    def __init__(self, sandbox_mode: bool = True):
        self.sandbox_mode = sandbox_mode
        self._screen_info: ScreenInfo | None = None
    
    def get_screen_info(self) -> ScreenInfo:
        """Get screen dimensions."""
        if self._screen_info:
            return self._screen_info
        
        try:
            import pyautogui
            size = pyautogui.size()
            self._screen_info = ScreenInfo(width=size.width, height=size.height)
            return self._screen_info
        except ImportError:
            logger.warning("pyautogui not installed")
            return ScreenInfo(width=1920, height=1080)
    
    def screenshot(self, region: tuple[int, int, int, int] = None) -> str:
        """Take a screenshot and return as base64."""
        try:
            import pyautogui
            from io import BytesIO
            
            if region:
                img = pyautogui.screenshot(region=region)
            else:
                img = pyautogui.screenshot()
            
            buffer = BytesIO()
            img.save(buffer, format="PNG")
            return base64.b64encode(buffer.getvalue()).decode()
            
        except ImportError:
            logger.error("pyautogui not installed: pip install pyautogui")
            return ""
        except Exception as e:
            logger.error(f"Screenshot failed: {e}")
            return ""
    
    def mouse_move(self, x: int, y: int, duration: float = 0.5) -> bool:
        """Move mouse to coordinates."""
        if self.sandbox_mode:
            logger.info(f"[SANDBOX] Would move mouse to ({x}, {y})")
            return True
        
        try:
            import pyautogui
            pyautogui.moveTo(x, y, duration=duration)
            return True
        except Exception as e:
            logger.error(f"Mouse move failed: {e}")
            return False
    
    def mouse_click(self, x: int = None, y: int = None, 
                    button: Literal["left", "right", "middle"] = "left",
                    clicks: int = 1) -> bool:
        """Click at coordinates or current position."""
        if self.sandbox_mode:
            logger.info(f"[SANDBOX] Would click {button} at ({x}, {y})")
            return True
        
        try:
            import pyautogui
            pyautogui.click(x=x, y=y, button=button, clicks=clicks)
            return True
        except Exception as e:
            logger.error(f"Mouse click failed: {e}")
            return False
    
    def mouse_drag(self, start_x: int, start_y: int, 
                   end_x: int, end_y: int, duration: float = 0.5) -> bool:
        """Drag from start to end coordinates."""
        if self.sandbox_mode:
            logger.info(f"[SANDBOX] Would drag from ({start_x}, {start_y}) to ({end_x}, {end_y})")
            return True
        
        try:
            import pyautogui
            pyautogui.moveTo(start_x, start_y)
            pyautogui.drag(end_x - start_x, end_y - start_y, duration=duration)
            return True
        except Exception as e:
            logger.error(f"Mouse drag failed: {e}")
            return False
    
    def mouse_scroll(self, clicks: int, x: int = None, y: int = None) -> bool:
        """Scroll the mouse wheel."""
        if self.sandbox_mode:
            logger.info(f"[SANDBOX] Would scroll {clicks} at ({x}, {y})")
            return True
        
        try:
            import pyautogui
            pyautogui.scroll(clicks, x=x, y=y)
            return True
        except Exception as e:
            logger.error(f"Mouse scroll failed: {e}")
            return False
    
    def key_type(self, text: str, interval: float = 0.05) -> bool:
        """Type text using keyboard."""
        if self.sandbox_mode:
            logger.info(f"[SANDBOX] Would type: {text[:50]}...")
            return True
        
        try:
            import pyautogui
            pyautogui.typewrite(text, interval=interval)
            return True
        except Exception as e:
            logger.error(f"Key type failed: {e}")
            return False
    
    def key_press(self, key: str) -> bool:
        """Press a single key."""
        if self.sandbox_mode:
            logger.info(f"[SANDBOX] Would press key: {key}")
            return True
        
        try:
            import pyautogui
            pyautogui.press(key)
            return True
        except Exception as e:
            logger.error(f"Key press failed: {e}")
            return False
    
    def key_hotkey(self, *keys: str) -> bool:
        """Press a hotkey combination."""
        if self.sandbox_mode:
            logger.info(f"[SANDBOX] Would press hotkey: {'+'.join(keys)}")
            return True
        
        try:
            import pyautogui
            pyautogui.hotkey(*keys)
            return True
        except Exception as e:
            logger.error(f"Hotkey failed: {e}")
            return False
    
    def get_cursor_position(self) -> tuple[int, int]:
        """Get current cursor position."""
        try:
            import pyautogui
            pos = pyautogui.position()
            return (pos.x, pos.y)
        except Exception:
            return (0, 0)
    
    def locate_on_screen(self, image_path: str, confidence: float = 0.9) -> tuple[int, int] | None:
        """Find an image on screen and return its center coordinates."""
        try:
            import pyautogui
            location = pyautogui.locateCenterOnScreen(image_path, confidence=confidence)
            if location:
                return (location.x, location.y)
            return None
        except Exception as e:
            logger.error(f"Locate on screen failed: {e}")
            return None
    
    def run_command(self, command: str, timeout: int = 30) -> dict:
        """Run a shell command (with sandbox restrictions)."""
        if self.sandbox_mode:
            # Only allow safe commands in sandbox mode
            safe_prefixes = ["echo", "date", "whoami", "pwd", "ls"]
            if not any(command.strip().startswith(p) for p in safe_prefixes):
                return {"error": "Command not allowed in sandbox mode", "output": ""}
        
        try:
            result = subprocess.run(
                command,
                shell=True,
                capture_output=True,
                text=True,
                timeout=timeout,
            )
            return {
                "output": result.stdout,
                "error": result.stderr,
                "returncode": result.returncode,
            }
        except subprocess.TimeoutExpired:
            return {"error": "Command timed out", "output": ""}
        except Exception as e:
            return {"error": str(e), "output": ""}
