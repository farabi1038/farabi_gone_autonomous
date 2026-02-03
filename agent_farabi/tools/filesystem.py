"""Filesystem tools for file operations."""

import json
import logging
import os
import shutil
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)


@dataclass
class FileInfo:
    """Information about a file."""
    path: str
    name: str
    size: int
    is_dir: bool
    modified: str
    permissions: str
    extension: str | None = None


class FilesystemTools:
    """Secure filesystem operations."""
    
    def __init__(self, workspace_dir: Path, sandbox_mode: bool = True):
        self.workspace_dir = workspace_dir
        self.sandbox_mode = sandbox_mode
        self._allowed_dirs: list[Path] = [workspace_dir]
    
    def add_allowed_dir(self, path: Path) -> None:
        """Add a directory to the allowed list."""
        self._allowed_dirs.append(path.resolve())
    
    def _validate_path(self, path: str | Path) -> Path:
        """Validate and resolve a path, ensuring it's within allowed directories."""
        resolved = Path(path).resolve()
        
        if self.sandbox_mode:
            allowed = any(
                resolved == allowed_dir or 
                str(resolved).startswith(str(allowed_dir) + os.sep)
                for allowed_dir in self._allowed_dirs
            )
            if not allowed:
                raise PermissionError(f"Path outside allowed directories: {path}")
        
        return resolved
    
    def read_file(self, path: str, encoding: str = "utf-8", 
                  max_size: int = 1_000_000) -> str:
        """Read a file's contents."""
        resolved = self._validate_path(path)
        
        if not resolved.exists():
            raise FileNotFoundError(f"File not found: {path}")
        
        if not resolved.is_file():
            raise ValueError(f"Not a file: {path}")
        
        size = resolved.stat().st_size
        if size > max_size:
            raise ValueError(f"File too large ({size} bytes, max {max_size})")
        
        return resolved.read_text(encoding=encoding)
    
    def read_file_lines(self, path: str, start: int = 1, end: int = None,
                        encoding: str = "utf-8") -> list[str]:
        """Read specific lines from a file."""
        content = self.read_file(path, encoding)
        lines = content.splitlines()
        
        start_idx = max(0, start - 1)
        end_idx = end if end else len(lines)
        
        return lines[start_idx:end_idx]
    
    def write_file(self, path: str, content: str, encoding: str = "utf-8",
                   create_dirs: bool = True) -> bool:
        """Write content to a file."""
        resolved = self._validate_path(path)
        
        if create_dirs:
            resolved.parent.mkdir(parents=True, exist_ok=True)
        
        resolved.write_text(content, encoding=encoding)
        logger.info(f"Wrote {len(content)} bytes to {path}")
        return True
    
    def append_file(self, path: str, content: str, encoding: str = "utf-8") -> bool:
        """Append content to a file."""
        resolved = self._validate_path(path)
        
        with open(resolved, "a", encoding=encoding) as f:
            f.write(content)
        
        logger.info(f"Appended {len(content)} bytes to {path}")
        return True
    
    def delete_file(self, path: str) -> bool:
        """Delete a file."""
        resolved = self._validate_path(path)
        
        if not resolved.exists():
            return False
        
        if resolved.is_dir():
            raise ValueError(f"Cannot delete directory with delete_file: {path}")
        
        resolved.unlink()
        logger.info(f"Deleted file: {path}")
        return True
    
    def create_directory(self, path: str) -> bool:
        """Create a directory."""
        resolved = self._validate_path(path)
        resolved.mkdir(parents=True, exist_ok=True)
        logger.info(f"Created directory: {path}")
        return True
    
    def delete_directory(self, path: str, recursive: bool = False) -> bool:
        """Delete a directory."""
        resolved = self._validate_path(path)
        
        if not resolved.exists():
            return False
        
        if not resolved.is_dir():
            raise ValueError(f"Not a directory: {path}")
        
        if recursive:
            shutil.rmtree(resolved)
        else:
            resolved.rmdir()
        
        logger.info(f"Deleted directory: {path}")
        return True
    
    def list_directory(self, path: str = ".", recursive: bool = False,
                       pattern: str = None, max_depth: int = 3) -> list[FileInfo]:
        """List directory contents."""
        resolved = self._validate_path(path)
        
        if not resolved.is_dir():
            raise ValueError(f"Not a directory: {path}")
        
        results = []
        
        def process_path(p: Path, depth: int = 0):
            if depth > max_depth:
                return
            
            try:
                for item in p.iterdir():
                    if pattern and not item.match(pattern):
                        continue
                    
                    stat = item.stat()
                    results.append(FileInfo(
                        path=str(item.relative_to(resolved)),
                        name=item.name,
                        size=stat.st_size,
                        is_dir=item.is_dir(),
                        modified=datetime.fromtimestamp(stat.st_mtime).isoformat(),
                        permissions=oct(stat.st_mode)[-3:],
                        extension=item.suffix if item.is_file() else None,
                    ))
                    
                    if recursive and item.is_dir():
                        process_path(item, depth + 1)
            except PermissionError:
                pass
        
        process_path(resolved)
        return results
    
    def copy(self, src: str, dst: str) -> bool:
        """Copy a file or directory."""
        src_resolved = self._validate_path(src)
        dst_resolved = self._validate_path(dst)
        
        if src_resolved.is_dir():
            shutil.copytree(src_resolved, dst_resolved)
        else:
            shutil.copy2(src_resolved, dst_resolved)
        
        logger.info(f"Copied {src} to {dst}")
        return True
    
    def move(self, src: str, dst: str) -> bool:
        """Move a file or directory."""
        src_resolved = self._validate_path(src)
        dst_resolved = self._validate_path(dst)
        
        shutil.move(src_resolved, dst_resolved)
        logger.info(f"Moved {src} to {dst}")
        return True
    
    def get_info(self, path: str) -> FileInfo:
        """Get information about a file or directory."""
        resolved = self._validate_path(path)
        
        if not resolved.exists():
            raise FileNotFoundError(f"Path not found: {path}")
        
        stat = resolved.stat()
        return FileInfo(
            path=str(resolved),
            name=resolved.name,
            size=stat.st_size,
            is_dir=resolved.is_dir(),
            modified=datetime.fromtimestamp(stat.st_mtime).isoformat(),
            permissions=oct(stat.st_mode)[-3:],
            extension=resolved.suffix if resolved.is_file() else None,
        )
    
    def search(self, path: str, pattern: str, content_pattern: str = None,
               max_results: int = 100) -> list[dict]:
        """Search for files by name and optionally content."""
        resolved = self._validate_path(path)
        results = []
        
        for item in resolved.rglob(pattern):
            if len(results) >= max_results:
                break
            
            if content_pattern and item.is_file():
                try:
                    content = item.read_text(errors="ignore")
                    if content_pattern not in content:
                        continue
                except Exception:
                    continue
            
            results.append({
                "path": str(item.relative_to(resolved)),
                "name": item.name,
                "is_dir": item.is_dir(),
            })
        
        return results
    
    def tree(self, path: str = ".", max_depth: int = 3, 
             show_hidden: bool = False) -> str:
        """Generate a tree view of directory structure."""
        resolved = self._validate_path(path)
        lines = [resolved.name + "/"]
        
        def add_tree(p: Path, prefix: str = "", depth: int = 0):
            if depth >= max_depth:
                return
            
            items = sorted(p.iterdir(), key=lambda x: (not x.is_dir(), x.name.lower()))
            items = [i for i in items if show_hidden or not i.name.startswith(".")]
            
            for i, item in enumerate(items):
                is_last = i == len(items) - 1
                connector = "└── " if is_last else "├── "
                suffix = "/" if item.is_dir() else ""
                lines.append(f"{prefix}{connector}{item.name}{suffix}")
                
                if item.is_dir():
                    extension = "    " if is_last else "│   "
                    add_tree(item, prefix + extension, depth + 1)
        
        add_tree(resolved)
        return "\n".join(lines)
