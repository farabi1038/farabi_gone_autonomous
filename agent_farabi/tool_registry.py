"""Secure tool definitions and execution for the agent."""

import logging
import subprocess
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any

from .security import SecurityManager, SecurityError

logger = logging.getLogger(__name__)


class Tool(ABC):
    """Base class for agent tools."""
    
    name: str
    description: str
    
    @property
    @abstractmethod
    def input_schema(self) -> dict:
        pass
    
    @abstractmethod
    def execute(self, **kwargs: Any) -> str:
        pass
    
    def to_anthropic_tool(self) -> dict:
        return {"name": self.name, "description": self.description, "input_schema": self.input_schema}


class ReadFileTool(Tool):
    name = "read_file"
    description = "Read the contents of a file. Only works within allowed directories."
    
    def __init__(self, security: SecurityManager):
        self.security = security
    
    @property
    def input_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Path to the file to read"},
                "start_line": {"type": "integer", "description": "Optional starting line number (1-indexed)"},
                "end_line": {"type": "integer", "description": "Optional ending line number"},
            },
            "required": ["path"],
        }
    
    def execute(self, path: str, start_line: int | None = None, end_line: int | None = None) -> str:
        try:
            validated_path = self.security.validate_path(path)
            self.security.path_validator.validate_file_size(validated_path)
            if not validated_path.exists():
                return f"Error: File not found: {path}"
            if not validated_path.is_file():
                return f"Error: Not a file: {path}"
            content = validated_path.read_text(encoding="utf-8", errors="replace")
            if start_line or end_line:
                lines = content.splitlines()
                start = (start_line or 1) - 1
                end = end_line or len(lines)
                content = "\n".join(lines[start:end])
            return content
        except SecurityError as e:
            logger.warning(f"Security violation in read_file: {e}")
            return f"Security error: {e}"
        except Exception as e:
            logger.error(f"Error reading file: {e}")
            return f"Error: {e}"


class WriteFileTool(Tool):
    name = "write_file"
    description = "Write content to a file. Only works within allowed directories."
    
    def __init__(self, security: SecurityManager):
        self.security = security
    
    @property
    def input_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Path to the file to write"},
                "content": {"type": "string", "description": "Content to write to the file"},
                "append": {"type": "boolean", "description": "If true, append to file", "default": False},
            },
            "required": ["path", "content"],
        }
    
    def execute(self, path: str, content: str, append: bool = False) -> str:
        try:
            validated_path = self.security.validate_path(path)
            validated_path.parent.mkdir(parents=True, exist_ok=True)
            if append:
                with open(validated_path, "a", encoding="utf-8") as f:
                    f.write(content)
            else:
                validated_path.write_text(content, encoding="utf-8")
            return f"Successfully wrote to {path}"
        except SecurityError as e:
            logger.warning(f"Security violation in write_file: {e}")
            return f"Security error: {e}"
        except Exception as e:
            logger.error(f"Error writing file: {e}")
            return f"Error: {e}"


class ListDirectoryTool(Tool):
    name = "list_directory"
    description = "List files and directories in a path. Only works within allowed directories."
    
    def __init__(self, security: SecurityManager):
        self.security = security
    
    @property
    def input_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Path to the directory to list", "default": "."},
                "recursive": {"type": "boolean", "description": "If true, list recursively (max depth 3)", "default": False},
            },
        }
    
    def execute(self, path: str = ".", recursive: bool = False) -> str:
        try:
            validated_path = self.security.validate_path(path)
            if not validated_path.exists():
                return f"Error: Path not found: {path}"
            if not validated_path.is_dir():
                return f"Error: Not a directory: {path}"
            entries = []
            if recursive:
                for item in validated_path.rglob("*"):
                    try:
                        rel = item.relative_to(validated_path)
                        if len(rel.parts) <= 3:
                            prefix = "📁 " if item.is_dir() else "📄 "
                            entries.append(f"{prefix}{rel}")
                    except ValueError:
                        continue
            else:
                for item in sorted(validated_path.iterdir()):
                    prefix = "📁 " if item.is_dir() else "📄 "
                    entries.append(f"{prefix}{item.name}")
            return "\n".join(entries) if entries else "(empty directory)"
        except SecurityError as e:
            logger.warning(f"Security violation in list_directory: {e}")
            return f"Security error: {e}"
        except Exception as e:
            logger.error(f"Error listing directory: {e}")
            return f"Error: {e}"


class RunCommandTool(Tool):
    name = "run_command"
    description = "Run a shell command. Dangerous commands are blocked for security."
    
    def __init__(self, security: SecurityManager, timeout: int = 30):
        self.security = security
        self.timeout = timeout
    
    @property
    def input_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "command": {"type": "string", "description": "The shell command to run"},
                "cwd": {"type": "string", "description": "Working directory for the command"},
            },
            "required": ["command"],
        }
    
    def execute(self, command: str, cwd: str | None = None) -> str:
        try:
            validated_command = self.security.validate_command(command)
            work_dir = str(self.security.validate_path(cwd)) if cwd else None
            logger.info(f"Executing command: {validated_command}")
            result = subprocess.run(
                validated_command, shell=True, capture_output=True, text=True,
                timeout=self.timeout, cwd=work_dir,
            )
            output = ""
            if result.stdout:
                output += result.stdout
            if result.stderr:
                output += f"\n[stderr]\n{result.stderr}"
            if result.returncode != 0:
                output += f"\n[exit code: {result.returncode}]"
            return output.strip() or "(no output)"
        except subprocess.TimeoutExpired:
            return f"Error: Command timed out after {self.timeout} seconds"
        except SecurityError as e:
            logger.warning(f"Security violation in run_command: {e}")
            return f"Security error: {e}"
        except Exception as e:
            logger.error(f"Error running command: {e}")
            return f"Error: {e}"


class SearchFilesTool(Tool):
    name = "search_files"
    description = "Search for files matching a pattern within allowed directories."
    
    def __init__(self, security: SecurityManager):
        self.security = security
    
    @property
    def input_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "pattern": {"type": "string", "description": "Glob pattern to search for (e.g., '*.py')"},
                "path": {"type": "string", "description": "Directory to search in", "default": "."},
            },
            "required": ["pattern"],
        }
    
    def execute(self, pattern: str, path: str = ".") -> str:
        try:
            validated_path = self.security.validate_path(path)
            if not validated_path.is_dir():
                return f"Error: Not a directory: {path}"
            matches = list(validated_path.glob(pattern))[:100]
            if not matches:
                return f"No files found matching '{pattern}'"
            results = []
            for match in matches:
                try:
                    rel = match.relative_to(validated_path)
                    results.append(str(rel))
                except ValueError:
                    results.append(str(match))
            return "\n".join(results)
        except SecurityError as e:
            logger.warning(f"Security violation in search_files: {e}")
            return f"Security error: {e}"
        except Exception as e:
            logger.error(f"Error searching files: {e}")
            return f"Error: {e}"


class ToolRegistry:
    """Registry of available tools."""
    
    def __init__(self, security: SecurityManager):
        self.security = security
        self.tools: dict[str, Tool] = {}
        self._register_default_tools()
    
    def _register_default_tools(self) -> None:
        default_tools = [
            ReadFileTool(self.security),
            WriteFileTool(self.security),
            ListDirectoryTool(self.security),
            RunCommandTool(self.security),
            SearchFilesTool(self.security),
        ]
        for tool in default_tools:
            self.register(tool)
    
    def register(self, tool: Tool) -> None:
        self.tools[tool.name] = tool
        logger.debug(f"Registered tool: {tool.name}")
    
    def get(self, name: str) -> Tool | None:
        return self.tools.get(name)
    
    def execute(self, name: str, **kwargs: Any) -> str:
        tool = self.get(name)
        if not tool:
            return f"Error: Unknown tool '{name}'"
        try:
            return tool.execute(**kwargs)
        except Exception as e:
            logger.error(f"Error executing tool {name}: {e}")
            return f"Error executing {name}: {e}"
    
    def to_anthropic_tools(self) -> list[dict]:
        return [tool.to_anthropic_tool() for tool in self.tools.values()]
