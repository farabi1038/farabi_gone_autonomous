"""Shell execution tool with security controls."""

import asyncio
import json
import logging
import os
import re
import subprocess
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

# Dangerous patterns that should be blocked
DANGEROUS_PATTERNS = [
    r'\$\([^)]+\)',           # Command substitution $(...)
    r'`[^`]+`',               # Backtick command substitution
    r'>\s*/etc/',             # Redirect to /etc
    r'>\s*/usr/',             # Redirect to /usr
    r'>\s*/bin/',             # Redirect to /bin
    r'\|\|',                  # OR operator
    r'&&',                    # AND operator
    r';\s*',                  # Command chaining
    r'\(\s*sudo',             # Subshell with sudo
    r'rm\s+-rf\s+/',          # Dangerous rm
    r'chmod\s+777',           # Overly permissive chmod
    r'curl.*\|\s*sh',         # Pipe curl to shell
    r'wget.*\|\s*sh',         # Pipe wget to shell
]

# Pre-approved safe commands
SAFE_COMMANDS = [
    'ls', 'cat', 'head', 'tail', 'grep', 'find', 'wc', 'sort', 'uniq',
    'echo', 'pwd', 'whoami', 'date', 'which', 'file', 'stat', 'du', 'df',
    'git status', 'git log', 'git diff', 'git branch', 'git show',
    'npm list', 'npm outdated', 'pip list', 'pip show',
    'python --version', 'node --version', 'npm --version',
]


@dataclass
class CommandApproval:
    """Tracks approved commands."""
    pattern: str
    approved_at: str
    last_used: str | None = None
    use_count: int = 0


@dataclass
class ShellResult:
    """Result of a shell command execution."""
    command: str
    stdout: str
    stderr: str
    returncode: int
    duration_ms: int
    working_dir: str
    truncated: bool = False


class ShellExecutor:
    """Secure shell command executor with approval system."""
    
    def __init__(self, workspace_dir: Path, sandbox_mode: bool = True):
        self.workspace_dir = workspace_dir
        self.sandbox_mode = sandbox_mode
        self.approvals_file = workspace_dir / "shell" / "approvals.json"
        self.approvals_file.parent.mkdir(parents=True, exist_ok=True)
        self._approvals: dict[str, CommandApproval] = {}
        self._load_approvals()
    
    def _load_approvals(self) -> None:
        """Load command approvals from disk."""
        if self.approvals_file.exists():
            try:
                data = json.loads(self.approvals_file.read_text())
                for pattern, info in data.get("approvals", {}).items():
                    self._approvals[pattern] = CommandApproval(**info)
            except Exception as e:
                logger.error(f"Failed to load approvals: {e}")
    
    def _save_approvals(self) -> None:
        """Save command approvals to disk."""
        data = {"approvals": {p: {"pattern": a.pattern, "approved_at": a.approved_at,
                                   "last_used": a.last_used, "use_count": a.use_count}
                              for p, a in self._approvals.items()}}
        self.approvals_file.write_text(json.dumps(data, indent=2))
    
    def is_dangerous(self, command: str) -> tuple[bool, str]:
        """Check if a command contains dangerous patterns."""
        for pattern in DANGEROUS_PATTERNS:
            if re.search(pattern, command, re.IGNORECASE):
                return True, f"Blocked pattern: {pattern}"
        return False, ""
    
    def is_approved(self, command: str) -> bool:
        """Check if a command is pre-approved or user-approved."""
        cmd_base = command.split()[0] if command.split() else ""
        
        # Check safe commands
        for safe in SAFE_COMMANDS:
            if command.strip().startswith(safe):
                return True
        
        # Check user approvals
        for pattern in self._approvals:
            if re.match(pattern, command):
                return True
        
        return False
    
    def approve(self, pattern: str) -> None:
        """Approve a command pattern."""
        self._approvals[pattern] = CommandApproval(
            pattern=pattern,
            approved_at=datetime.utcnow().isoformat(),
        )
        self._save_approvals()
        logger.info(f"Approved command pattern: {pattern}")
    
    def revoke(self, pattern: str) -> bool:
        """Revoke a command approval."""
        if pattern in self._approvals:
            del self._approvals[pattern]
            self._save_approvals()
            return True
        return False
    
    def list_approvals(self) -> list[dict]:
        """List all approved command patterns."""
        return [{"pattern": a.pattern, "approved_at": a.approved_at,
                 "last_used": a.last_used, "use_count": a.use_count}
                for a in self._approvals.values()]
    
    async def execute(self, command: str, cwd: str = None, timeout: int = 60,
                      max_output: int = 50000, require_approval: bool = True) -> ShellResult:
        """Execute a shell command with security checks."""
        start_time = datetime.utcnow()
        working_dir = cwd or str(self.workspace_dir)
        
        # Security checks
        is_dangerous, reason = self.is_dangerous(command)
        if is_dangerous:
            return ShellResult(
                command=command,
                stdout="",
                stderr=f"Command blocked: {reason}",
                returncode=-1,
                duration_ms=0,
                working_dir=working_dir,
            )
        
        # Approval check
        if require_approval and self.sandbox_mode and not self.is_approved(command):
            return ShellResult(
                command=command,
                stdout="",
                stderr="Command requires approval. Use 'farabi shell approve' to allow.",
                returncode=-2,
                duration_ms=0,
                working_dir=working_dir,
            )
        
        try:
            process = await asyncio.create_subprocess_shell(
                command,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                cwd=working_dir,
                env={**os.environ, "TERM": "dumb"},
            )
            
            try:
                stdout, stderr = await asyncio.wait_for(
                    process.communicate(),
                    timeout=timeout,
                )
            except asyncio.TimeoutError:
                process.kill()
                return ShellResult(
                    command=command,
                    stdout="",
                    stderr=f"Command timed out after {timeout}s",
                    returncode=-3,
                    duration_ms=timeout * 1000,
                    working_dir=working_dir,
                )
            
            duration = int((datetime.utcnow() - start_time).total_seconds() * 1000)
            
            stdout_str = stdout.decode("utf-8", errors="replace")
            stderr_str = stderr.decode("utf-8", errors="replace")
            truncated = False
            
            if len(stdout_str) > max_output:
                stdout_str = stdout_str[:max_output] + "\n... [truncated]"
                truncated = True
            
            # Update approval stats
            for pattern, approval in self._approvals.items():
                if re.match(pattern, command):
                    approval.last_used = datetime.utcnow().isoformat()
                    approval.use_count += 1
                    self._save_approvals()
                    break
            
            return ShellResult(
                command=command,
                stdout=stdout_str,
                stderr=stderr_str,
                returncode=process.returncode,
                duration_ms=duration,
                working_dir=working_dir,
                truncated=truncated,
            )
            
        except Exception as e:
            return ShellResult(
                command=command,
                stdout="",
                stderr=str(e),
                returncode=-4,
                duration_ms=0,
                working_dir=working_dir,
            )
    
    def execute_sync(self, command: str, **kwargs) -> ShellResult:
        """Synchronous wrapper for execute."""
        return asyncio.run(self.execute(command, **kwargs))
