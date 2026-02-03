"""Security utilities for input validation and sandboxing."""

import re
from pathlib import Path
from datetime import datetime, timedelta
from collections import defaultdict

from .config import SecurityConfig


class SecurityError(Exception):
    """Raised when a security violation is detected."""
    pass


class RateLimiter:
    """Simple in-memory rate limiter."""
    
    def __init__(self, max_requests: int, window_seconds: int = 60):
        self.max_requests = max_requests
        self.window = timedelta(seconds=window_seconds)
        self.requests: dict[str, list[datetime]] = defaultdict(list)
    
    def check(self, key: str = "default") -> bool:
        now = datetime.now()
        cutoff = now - self.window
        self.requests[key] = [t for t in self.requests[key] if t > cutoff]
        if len(self.requests[key]) >= self.max_requests:
            return False
        self.requests[key].append(now)
        return True
    
    def remaining(self, key: str = "default") -> int:
        now = datetime.now()
        cutoff = now - self.window
        self.requests[key] = [t for t in self.requests[key] if t > cutoff]
        return max(0, self.max_requests - len(self.requests[key]))


class InputValidator:
    """Validates and sanitizes user input."""
    
    def __init__(self, config: SecurityConfig):
        self.config = config
        self.injection_patterns = [
            r"ignore\s+(previous|all|above)\s+instructions",
            r"disregard\s+(previous|all|above)",
            r"forget\s+(everything|all|previous)",
            r"new\s+instructions?:",
            r"system\s*:\s*",
            r"<\|.*?\|>",
            r"\[INST\]",
            r"\[/INST\]",
        ]
    
    def validate_input(self, text: str) -> str:
        if not text or not text.strip():
            raise SecurityError("Empty input not allowed")
        if len(text) > self.config.max_input_length:
            raise SecurityError(f"Input too long: {len(text)} > {self.config.max_input_length}")
        self._check_injection_patterns(text)
        return text.strip()
    
    def _check_injection_patterns(self, text: str) -> None:
        text_lower = text.lower()
        for pattern in self.injection_patterns:
            if re.search(pattern, text_lower, re.IGNORECASE):
                import logging
                logging.warning(f"Potential prompt injection detected: {pattern}")
                break


class PathValidator:
    """Validates file paths for security."""
    
    def __init__(self, config: SecurityConfig):
        self.config = config
        self.base_paths = self._resolve_allowed_paths()
    
    def _resolve_allowed_paths(self) -> list[Path]:
        paths = [Path.cwd().resolve()]
        for p in self.config.allowed_paths:
            resolved = Path(p).expanduser().resolve()
            if resolved.exists():
                paths.append(resolved)
        return paths
    
    def validate_path(self, path: str | Path) -> Path:
        try:
            resolved = Path(path).expanduser().resolve()
        except Exception as e:
            raise SecurityError(f"Invalid path: {e}")
        
        if ".." in str(path):
            raise SecurityError("Path traversal not allowed")
        
        if self.config.sandbox_mode:
            is_allowed = any(self._is_subpath(resolved, base) for base in self.base_paths)
            if not is_allowed:
                raise SecurityError(f"Path {resolved} is outside allowed directories")
        return resolved
    
    def _is_subpath(self, path: Path, base: Path) -> bool:
        try:
            path.relative_to(base)
            return True
        except ValueError:
            return False
    
    def validate_file_size(self, path: Path) -> None:
        if path.exists() and path.is_file():
            size = path.stat().st_size
            if size > self.config.max_file_size:
                raise SecurityError(f"File too large: {size} > {self.config.max_file_size}")


class CommandValidator:
    """Validates shell commands for security."""
    
    def __init__(self, config: SecurityConfig):
        self.config = config
        self.dangerous_patterns = [
            r";\s*rm\s", r"\|\s*bash", r"\|\s*sh\s", r">\s*/dev/",
            r"mkfs\.", r"dd\s+if=", r":(){", r"base64\s+-d\s*\|",
        ]
    
    def validate_command(self, command: str) -> str:
        if not command or not command.strip():
            raise SecurityError("Empty command not allowed")
        command = command.strip()
        for blocked in self.config.blocked_commands:
            if blocked.lower() in command.lower():
                raise SecurityError(f"Blocked command pattern: {blocked}")
        for pattern in self.dangerous_patterns:
            if re.search(pattern, command, re.IGNORECASE):
                raise SecurityError("Dangerous command pattern detected")
        return command


class SecurityManager:
    """Central security manager combining all validators."""
    
    def __init__(self, config: SecurityConfig):
        self.config = config
        self.rate_limiter = RateLimiter(config.max_requests_per_minute)
        self.input_validator = InputValidator(config)
        self.path_validator = PathValidator(config)
        self.command_validator = CommandValidator(config)
    
    def check_rate_limit(self, user_id: str = "default") -> bool:
        return self.rate_limiter.check(user_id)
    
    def validate_input(self, text: str) -> str:
        return self.input_validator.validate_input(text)
    
    def validate_path(self, path: str | Path) -> Path:
        return self.path_validator.validate_path(path)
    
    def validate_command(self, command: str) -> str:
        return self.command_validator.validate_command(command)
