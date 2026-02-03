"""Code analysis and manipulation tools."""

import ast
import json
import logging
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)


@dataclass
class CodeSymbol:
    """A code symbol (function, class, variable)."""
    name: str
    kind: str  # function, class, method, variable
    line: int
    end_line: int | None = None
    docstring: str | None = None
    signature: str | None = None


@dataclass
class CodeIssue:
    """A code issue or suggestion."""
    line: int
    column: int
    severity: str  # error, warning, info
    message: str
    rule: str | None = None


class CodeTools:
    """Code analysis and manipulation tools."""
    
    LANGUAGE_EXTENSIONS = {
        ".py": "python",
        ".js": "javascript",
        ".ts": "typescript",
        ".jsx": "javascript",
        ".tsx": "typescript",
        ".java": "java",
        ".go": "go",
        ".rs": "rust",
        ".rb": "ruby",
        ".php": "php",
        ".c": "c",
        ".cpp": "cpp",
        ".h": "c",
        ".hpp": "cpp",
        ".cs": "csharp",
        ".swift": "swift",
        ".kt": "kotlin",
        ".scala": "scala",
        ".sh": "bash",
        ".sql": "sql",
        ".html": "html",
        ".css": "css",
        ".json": "json",
        ".yaml": "yaml",
        ".yml": "yaml",
        ".md": "markdown",
        ".xml": "xml",
    }
    
    def __init__(self, workspace_dir: Path):
        self.workspace_dir = workspace_dir
    
    def detect_language(self, file_path: str) -> str:
        """Detect programming language from file extension."""
        ext = Path(file_path).suffix.lower()
        return self.LANGUAGE_EXTENSIONS.get(ext, "unknown")

    def parse_python(self, code: str) -> list[CodeSymbol]:
        """Parse Python code and extract symbols."""
        symbols = []
        try:
            tree = ast.parse(code)
            
            for node in ast.walk(tree):
                if isinstance(node, ast.FunctionDef):
                    docstring = ast.get_docstring(node)
                    args = [a.arg for a in node.args.args]
                    signature = f"def {node.name}({', '.join(args)})"
                    symbols.append(CodeSymbol(
                        name=node.name,
                        kind="function",
                        line=node.lineno,
                        end_line=node.end_lineno,
                        docstring=docstring,
                        signature=signature,
                    ))
                elif isinstance(node, ast.AsyncFunctionDef):
                    docstring = ast.get_docstring(node)
                    args = [a.arg for a in node.args.args]
                    signature = f"async def {node.name}({', '.join(args)})"
                    symbols.append(CodeSymbol(
                        name=node.name,
                        kind="async_function",
                        line=node.lineno,
                        end_line=node.end_lineno,
                        docstring=docstring,
                        signature=signature,
                    ))
                elif isinstance(node, ast.ClassDef):
                    docstring = ast.get_docstring(node)
                    bases = [b.id if isinstance(b, ast.Name) else "..." for b in node.bases]
                    signature = f"class {node.name}({', '.join(bases)})" if bases else f"class {node.name}"
                    symbols.append(CodeSymbol(
                        name=node.name,
                        kind="class",
                        line=node.lineno,
                        end_line=node.end_lineno,
                        docstring=docstring,
                        signature=signature,
                    ))
        except SyntaxError as e:
            logger.warning(f"Python parse error: {e}")
        
        return symbols
    
    def extract_imports(self, code: str, language: str = "python") -> list[dict]:
        """Extract import statements from code."""
        imports = []
        
        if language == "python":
            try:
                tree = ast.parse(code)
                for node in ast.walk(tree):
                    if isinstance(node, ast.Import):
                        for alias in node.names:
                            imports.append({
                                "module": alias.name,
                                "alias": alias.asname,
                                "line": node.lineno,
                            })
                    elif isinstance(node, ast.ImportFrom):
                        for alias in node.names:
                            imports.append({
                                "module": f"{node.module}.{alias.name}" if node.module else alias.name,
                                "from": node.module,
                                "name": alias.name,
                                "alias": alias.asname,
                                "line": node.lineno,
                            })
            except SyntaxError:
                pass
        
        elif language in ("javascript", "typescript"):
            import_pattern = r"import\s+(?:{([^}]+)}|(\w+))\s+from\s+['\"]([^'\"]+)['\"]"
            for match in re.finditer(import_pattern, code):
                named, default, module = match.groups()
                if named:
                    for name in named.split(","):
                        name = name.strip()
                        if " as " in name:
                            orig, alias = name.split(" as ")
                            imports.append({"module": module, "name": orig.strip(), "alias": alias.strip()})
                        else:
                            imports.append({"module": module, "name": name})
                if default:
                    imports.append({"module": module, "default": default})
        
        return imports

    def find_definition(self, code: str, symbol_name: str, language: str = "python") -> dict | None:
        """Find the definition of a symbol in code."""
        if language == "python":
            symbols = self.parse_python(code)
            for sym in symbols:
                if sym.name == symbol_name:
                    return {
                        "name": sym.name,
                        "kind": sym.kind,
                        "line": sym.line,
                        "end_line": sym.end_line,
                        "signature": sym.signature,
                        "docstring": sym.docstring,
                    }
        return None
    
    def find_references(self, code: str, symbol_name: str) -> list[dict]:
        """Find all references to a symbol in code."""
        references = []
        lines = code.split("\n")
        
        pattern = rf"\b{re.escape(symbol_name)}\b"
        for i, line in enumerate(lines, 1):
            for match in re.finditer(pattern, line):
                references.append({
                    "line": i,
                    "column": match.start() + 1,
                    "context": line.strip(),
                })
        
        return references
    
    def count_lines(self, code: str) -> dict:
        """Count lines of code, comments, and blanks."""
        lines = code.split("\n")
        total = len(lines)
        blank = sum(1 for line in lines if not line.strip())
        
        # Simple comment detection
        comment = 0
        in_multiline = False
        for line in lines:
            stripped = line.strip()
            if stripped.startswith("#") or stripped.startswith("//"):
                comment += 1
            elif '"""' in stripped or "'''" in stripped:
                in_multiline = not in_multiline
                comment += 1
            elif in_multiline:
                comment += 1
            elif stripped.startswith("/*"):
                in_multiline = True
                comment += 1
            elif stripped.endswith("*/"):
                in_multiline = False
                comment += 1
        
        return {
            "total": total,
            "code": total - blank - comment,
            "comment": comment,
            "blank": blank,
        }
    
    def format_code(self, code: str, language: str = "python") -> str:
        """Format code (basic formatting)."""
        if language == "python":
            try:
                import black
                return black.format_str(code, mode=black.Mode())
            except ImportError:
                pass
            except Exception as e:
                logger.warning(f"Black formatting failed: {e}")
        
        return code
    
    def check_syntax(self, code: str, language: str = "python") -> list[CodeIssue]:
        """Check code for syntax errors."""
        issues = []
        
        if language == "python":
            try:
                ast.parse(code)
            except SyntaxError as e:
                issues.append(CodeIssue(
                    line=e.lineno or 1,
                    column=e.offset or 1,
                    severity="error",
                    message=str(e.msg),
                    rule="syntax",
                ))
        
        elif language == "json":
            try:
                json.loads(code)
            except json.JSONDecodeError as e:
                issues.append(CodeIssue(
                    line=e.lineno,
                    column=e.colno,
                    severity="error",
                    message=e.msg,
                    rule="json_syntax",
                ))
        
        return issues
    
    def extract_todos(self, code: str) -> list[dict]:
        """Extract TODO, FIXME, and similar comments."""
        todos = []
        pattern = r"(?:#|//|/\*|\*)\s*(TODO|FIXME|HACK|XXX|NOTE|BUG)[\s:]+(.+?)(?:\*/)?$"
        
        for i, line in enumerate(code.split("\n"), 1):
            match = re.search(pattern, line, re.IGNORECASE)
            if match:
                todos.append({
                    "line": i,
                    "type": match.group(1).upper(),
                    "message": match.group(2).strip(),
                })
        
        return todos
    
    def generate_docstring(self, code: str, language: str = "python") -> str | None:
        """Generate a docstring template for a function."""
        if language == "python":
            try:
                tree = ast.parse(code)
                for node in ast.walk(tree):
                    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        args = [a.arg for a in node.args.args if a.arg != "self"]
                        
                        lines = ['"""', f"Description of {node.name}.", ""]
                        if args:
                            lines.append("Args:")
                            for arg in args:
                                lines.append(f"    {arg}: Description")
                            lines.append("")
                        lines.append("Returns:")
                        lines.append("    Description of return value")
                        lines.append('"""')
                        
                        return "\n".join(lines)
            except SyntaxError:
                pass
        
        return None
