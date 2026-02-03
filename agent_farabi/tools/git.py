"""Git tools for version control operations."""

import asyncio
import logging
import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)


@dataclass
class GitCommit:
    """Represents a git commit."""
    hash: str
    short_hash: str
    author: str
    email: str
    date: str
    message: str
    files_changed: int = 0


@dataclass
class GitBranch:
    """Represents a git branch."""
    name: str
    is_current: bool
    is_remote: bool
    last_commit: str | None = None


@dataclass
class GitStatus:
    """Represents git repository status."""
    branch: str
    ahead: int
    behind: int
    staged: list[str]
    modified: list[str]
    untracked: list[str]
    conflicts: list[str]


class GitTools:
    """Git operations for repository management."""
    
    def __init__(self, repo_path: Path):
        self.repo_path = repo_path
    
    async def _run(self, *args: str) -> tuple[str, str, int]:
        """Run a git command."""
        cmd = ["git", "-C", str(self.repo_path)] + list(args)
        process = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stdout, stderr = await process.communicate()
        return stdout.decode(), stderr.decode(), process.returncode
    
    def _run_sync(self, *args: str) -> tuple[str, str, int]:
        """Synchronous wrapper for _run."""
        return asyncio.run(self._run(*args))
    
    async def status(self) -> GitStatus:
        """Get repository status."""
        stdout, _, _ = await self._run("status", "--porcelain", "-b")
        lines = stdout.strip().split("\n")
        
        branch = "unknown"
        ahead = behind = 0
        staged, modified, untracked, conflicts = [], [], [], []
        
        for line in lines:
            if line.startswith("##"):
                # Parse branch info
                match = re.match(r"## (\S+?)(?:\.\.\.(\S+))?(?: \[ahead (\d+)(?:, behind (\d+))?\])?", line)
                if match:
                    branch = match.group(1)
                    ahead = int(match.group(3) or 0)
                    behind = int(match.group(4) or 0)
            elif len(line) >= 2:
                status_code = line[:2]
                filename = line[3:]
                
                if status_code == "??":
                    untracked.append(filename)
                elif status_code in ("UU", "AA", "DD"):
                    conflicts.append(filename)
                elif status_code[0] in "MADRC":
                    staged.append(filename)
                elif status_code[1] in "MD":
                    modified.append(filename)
        
        return GitStatus(
            branch=branch,
            ahead=ahead,
            behind=behind,
            staged=staged,
            modified=modified,
            untracked=untracked,
            conflicts=conflicts,
        )
    
    async def log(self, count: int = 10, branch: str = None,
                  author: str = None, since: str = None) -> list[GitCommit]:
        """Get commit history."""
        args = ["log", f"-{count}", "--format=%H|%h|%an|%ae|%aI|%s"]
        
        if branch:
            args.append(branch)
        if author:
            args.extend(["--author", author])
        if since:
            args.extend(["--since", since])
        
        stdout, _, _ = await self._run(*args)
        commits = []
        
        for line in stdout.strip().split("\n"):
            if not line:
                continue
            parts = line.split("|", 5)
            if len(parts) >= 6:
                commits.append(GitCommit(
                    hash=parts[0],
                    short_hash=parts[1],
                    author=parts[2],
                    email=parts[3],
                    date=parts[4],
                    message=parts[5],
                ))
        
        return commits
    
    async def diff(self, ref: str = None, staged: bool = False,
                   file_path: str = None) -> str:
        """Get diff output."""
        args = ["diff"]
        
        if staged:
            args.append("--staged")
        if ref:
            args.append(ref)
        if file_path:
            args.extend(["--", file_path])
        
        stdout, _, _ = await self._run(*args)
        return stdout
    
    async def branches(self, all_branches: bool = False) -> list[GitBranch]:
        """List branches."""
        args = ["branch", "-v"]
        if all_branches:
            args.append("-a")
        
        stdout, _, _ = await self._run(*args)
        branches = []
        
        for line in stdout.strip().split("\n"):
            if not line:
                continue
            
            is_current = line.startswith("*")
            line = line.lstrip("* ")
            parts = line.split(None, 2)
            
            if len(parts) >= 2:
                name = parts[0]
                is_remote = name.startswith("remotes/")
                branches.append(GitBranch(
                    name=name,
                    is_current=is_current,
                    is_remote=is_remote,
                    last_commit=parts[1] if len(parts) > 1 else None,
                ))
        
        return branches
    
    async def show(self, ref: str, file_path: str = None) -> str:
        """Show commit or file content at ref."""
        args = ["show", ref]
        if file_path:
            args.append(f":{file_path}")
        
        stdout, _, _ = await self._run(*args)
        return stdout
    
    async def blame(self, file_path: str, start_line: int = None,
                    end_line: int = None) -> list[dict]:
        """Get blame information for a file."""
        args = ["blame", "--porcelain"]
        
        if start_line and end_line:
            args.extend(["-L", f"{start_line},{end_line}"])
        
        args.append(file_path)
        stdout, _, _ = await self._run(*args)
        
        results = []
        current = {}
        
        for line in stdout.split("\n"):
            if line.startswith("\t"):
                current["content"] = line[1:]
                results.append(current)
                current = {}
            elif " " in line:
                key, _, value = line.partition(" ")
                if key == "author":
                    current["author"] = value
                elif key == "author-time":
                    current["timestamp"] = int(value)
                elif key == "summary":
                    current["summary"] = value
                elif len(key) == 40:  # Commit hash
                    current["commit"] = key
        
        return results
    
    async def stash_list(self) -> list[dict]:
        """List stashes."""
        stdout, _, _ = await self._run("stash", "list", "--format=%gd|%s")
        stashes = []
        
        for line in stdout.strip().split("\n"):
            if "|" in line:
                ref, message = line.split("|", 1)
                stashes.append({"ref": ref, "message": message})
        
        return stashes
    
    async def remote_list(self) -> list[dict]:
        """List remotes."""
        stdout, _, _ = await self._run("remote", "-v")
        remotes = {}
        
        for line in stdout.strip().split("\n"):
            if not line:
                continue
            parts = line.split()
            if len(parts) >= 2:
                name = parts[0]
                url = parts[1]
                if name not in remotes:
                    remotes[name] = {"name": name, "url": url}
        
        return list(remotes.values())
    
    async def file_history(self, file_path: str, count: int = 10) -> list[GitCommit]:
        """Get commit history for a specific file."""
        args = ["log", f"-{count}", "--format=%H|%h|%an|%ae|%aI|%s", "--follow", "--", file_path]
        stdout, _, _ = await self._run(*args)
        
        commits = []
        for line in stdout.strip().split("\n"):
            if not line:
                continue
            parts = line.split("|", 5)
            if len(parts) >= 6:
                commits.append(GitCommit(
                    hash=parts[0],
                    short_hash=parts[1],
                    author=parts[2],
                    email=parts[3],
                    date=parts[4],
                    message=parts[5],
                ))
        
        return commits
    
    # Write operations (require explicit approval in sandbox mode)
    async def add(self, paths: list[str] = None, all_files: bool = False) -> bool:
        """Stage files for commit."""
        args = ["add"]
        if all_files:
            args.append("-A")
        elif paths:
            args.extend(paths)
        else:
            return False
        
        _, stderr, code = await self._run(*args)
        return code == 0
    
    async def commit(self, message: str, amend: bool = False) -> str | None:
        """Create a commit."""
        args = ["commit", "-m", message]
        if amend:
            args.append("--amend")
        
        stdout, stderr, code = await self._run(*args)
        if code == 0:
            # Extract commit hash
            match = re.search(r"\[[\w-]+ ([a-f0-9]+)\]", stdout)
            return match.group(1) if match else "success"
        return None
    
    async def checkout(self, ref: str, create: bool = False) -> bool:
        """Checkout a branch or commit."""
        args = ["checkout"]
        if create:
            args.append("-b")
        args.append(ref)
        
        _, _, code = await self._run(*args)
        return code == 0
    
    async def pull(self, remote: str = "origin", branch: str = None) -> tuple[bool, str]:
        """Pull from remote."""
        args = ["pull", remote]
        if branch:
            args.append(branch)
        
        stdout, stderr, code = await self._run(*args)
        return code == 0, stdout + stderr
    
    async def push(self, remote: str = "origin", branch: str = None,
                   force: bool = False) -> tuple[bool, str]:
        """Push to remote."""
        args = ["push", remote]
        if branch:
            args.append(branch)
        if force:
            args.append("--force-with-lease")
        
        stdout, stderr, code = await self._run(*args)
        return code == 0, stdout + stderr
