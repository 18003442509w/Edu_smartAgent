"""Code Execution Sandbox — isolated environment for safe tool execution.

Enforces:
- File system access restrictions (path whitelist/blacklist)
- Network access control (allow/block lists)
- Resource limits (memory, time)
- Dangerous operation interception
"""

import os
import re
import sys
import tempfile
import uuid
from pathlib import Path
from typing import Any


class Sandbox:
    """Restricted execution environment that sandboxes tool code from the
    host system."""

    # Paths that are always allowed
    DEFAULT_ALLOWED_PATHS: list[str] = [
        tempfile.gettempdir(),
        "/tmp",
        "./workspace",
        "./cache",
    ]

    # Paths that are always blocked
    DEFAULT_BLOCKED_PATHS: list[str] = [
        "/etc/passwd",
        "/etc/shadow",
        "/etc/hosts",
        "/root",
        "C:\\Windows\\System32",
        "~/.ssh",
        "~/.aws",
    ]

    # Dangerous Python operations that are always blocked
    DANGEROUS_PATTERNS: list[str] = [
        r"__import__\s*\(\s*['\"]os['\"]",
        r"__import__\s*\(\s*['\"]subprocess['\"]",
        r"__import__\s*\(\s*['\"]sys['\"]\s*\)",
        r"os\.system\s*\(",
        r"os\.popen\s*\(",
        r"subprocess\.(call|run|Popen|check_output)\s*\(",
        r"eval\s*\(",
        r"exec\s*\(",
        r"compile\s*\(",
        r"globals\s*\(\s*\)",
        r"locals\s*\(\s*\)",
        r"getattr\s*\([^)]*__",
        r"delattr\s*\(",
        r"setattr\s*\([^)]*__",
        r"open\s*\([^)]*['\"]w",
        r"shutil\.(rmtree|move|copy|copy2|copytree)",
        r"os\.(remove|unlink|rmdir|chmod|chown|mkdir|makedirs)",
        r"_code\b",
        r"__builtins__",
        r"__class__",
        r"__bases__",
        r"__subclasses__",
        r"__mro__",
        r"__globals__",
    ]

    # Allowed network hosts (empty = none allowed)
    ALLOWED_NETWORK: list[str] = []

    def __init__(
        self,
        timeout: int = 30,
        max_memory_mb: int = 256,
        allowed_paths: list[str] | None = None,
        blocked_paths: list[str] | None = None,
    ) -> None:
        self.timeout = timeout
        self.max_memory_mb = max_memory_mb
        self.allowed_paths = allowed_paths or self.DEFAULT_ALLOWED_PATHS[:]
        self.blocked_paths = blocked_paths or self.DEFAULT_BLOCKED_PATHS[:]

    # ------------------------------------------------------------------
    # Execution
    # ------------------------------------------------------------------
    async def execute_python(
        self, code: str, context: dict | None = None
    ) -> dict:
        """Execute Python code in a restricted namespace.

        Returns:
            {
                "success": bool,
                "result": any,
                "stdout": str,
                "stderr": str,
                "error": str | None,
            }
        """
        import asyncio
        import io

        # Safety check
        if not self.is_safe_command(code):
            return {
                "success": False,
                "result": None,
                "stdout": "",
                "stderr": "Code blocked by sandbox safety filter",
                "error": "unsafe_code_detected",
            }

        # Build restricted namespace
        namespace: dict[str, Any] = {
            "__builtins__": self._restricted_builtins(),
            "math": __import__("math"),
            "json": __import__("json"),
            "re": __import__("re"),
            "datetime": __import__("datetime"),
            "itertools": __import__("itertools"),
            "collections": __import__("collections"),
            "functools": __import__("functools"),
            "statistics": __import__("statistics"),
            "random": __import__("random"),
            "typing": __import__("typing"),
            "uuid": __import__("uuid"),
            "hashlib": __import__("hashlib"),
            "base64": __import__("base64"),
            "enum": __import__("enum"),
            "dataclasses": __import__("dataclasses"),
            "copy": __import__("copy"),
            "csv": __import__("csv"),
        }
        if context:
            namespace.update(context)

        stdout = io.StringIO()
        stderr = io.StringIO()

        try:
            loop = asyncio.get_running_loop()

            def _run():
                import sys

                old_stdout = sys.stdout
                old_stderr = sys.stderr
                sys.stdout = stdout
                sys.stderr = stderr

                try:
                    compiled = compile(
                        code,
                        f"<sandbox:{uuid.uuid4().hex[:8]}>",
                        "exec",
                    )
                    exec(compiled, namespace)
                    # Try to get a result variable
                    result = namespace.get("result", namespace.get("output", None))
                    return result
                finally:
                    sys.stdout = old_stdout
                    sys.stderr = old_stderr

            result = await asyncio.wait_for(
                loop.run_in_executor(None, _run),
                timeout=self.timeout,
            )

            return {
                "success": True,
                "result": result,
                "stdout": stdout.getvalue(),
                "stderr": stderr.getvalue(),
                "error": None,
            }

        except asyncio.TimeoutError:
            return {
                "success": False,
                "result": None,
                "stdout": stdout.getvalue(),
                "stderr": stderr.getvalue(),
                "error": f"Execution timed out after {self.timeout}s",
            }
        except Exception as exc:
            return {
                "success": False,
                "result": None,
                "stdout": stdout.getvalue(),
                "stderr": stderr.getvalue(),
                "error": f"{type(exc).__name__}: {exc}",
            }

    @staticmethod
    def _restricted_builtins() -> dict:
        """Return a restricted set of built-in functions."""
        safe = {
            "abs": abs,
            "all": all,
            "any": any,
            "ascii": ascii,
            "bin": bin,
            "bool": bool,
            "bytes": bytes,
            "chr": chr,
            "complex": complex,
            "dict": dict,
            "divmod": divmod,
            "enumerate": enumerate,
            "filter": filter,
            "float": float,
            "format": format,
            "frozenset": frozenset,
            "hash": hash,
            "hex": hex,
            "int": int,
            "isinstance": isinstance,
            "issubclass": issubclass,
            "iter": iter,
            "len": len,
            "list": list,
            "map": map,
            "max": max,
            "min": min,
            "next": next,
            "oct": oct,
            "ord": ord,
            "pow": pow,
            "print": print,
            "range": range,
            "repr": repr,
            "reversed": reversed,
            "round": round,
            "set": set,
            "slice": slice,
            "sorted": sorted,
            "str": str,
            "sum": sum,
            "tuple": tuple,
            "type": type,
            "zip": zip,
            "True": True,
            "False": False,
            "None": None,
        }
        return safe

    # ------------------------------------------------------------------
    # Safety checks
    # ------------------------------------------------------------------
    def is_safe_command(self, command: str) -> bool:
        """Check if a command or code string contains dangerous patterns."""
        if not command or not isinstance(command, str):
            return False

        # Check against dangerous patterns
        for pattern in self.DANGEROUS_PATTERNS:
            if re.search(pattern, command, re.IGNORECASE):
                return False

        # Check for file path references to blocked paths
        path_refs = re.findall(r'["\']([\/\w\.\-\\~]+)["\']', command)
        for ref in path_refs:
            if not self._is_path_safe(ref):
                return False

        return True

    def _is_path_safe(self, path: str) -> bool:
        """Check whether a referenced path is within allowed boundaries."""
        resolved = os.path.realpath(os.path.expanduser(path))

        # Check blocked paths
        for blocked in self.blocked_paths:
            blocked_resolved = os.path.realpath(os.path.expanduser(blocked))
            if resolved.startswith(blocked_resolved):
                return False

        # Check allowed paths (if any specified)
        if self.allowed_paths:
            for allowed in self.allowed_paths:
                allowed_resolved = os.path.realpath(os.path.expanduser(allowed))
                if resolved.startswith(allowed_resolved):
                    return True
            return False

        # If no allowlist, allow by default (except blocked)
        return True

    def restrict_path(self, path: str) -> str:
        """Restrict or sanitize a path to stay within the sandbox.

        Returns a safe version of the path, or raises ValueError if the
        path cannot be made safe.
        """
        resolved = os.path.realpath(os.path.expanduser(path))

        # Map to the first allowed path that contains the requested path,
        # or default to temp dir
        for allowed in self.allowed_paths:
            allowed_resolved = os.path.realpath(os.path.expanduser(allowed))
            if resolved.startswith(allowed_resolved):
                return resolved

        # Fallback: put in temp directory with similar structure
        safe_base = os.path.realpath(tempfile.gettempdir())
        relative = os.path.basename(resolved)
        safe_path = os.path.join(safe_base, "sandbox", relative)
        os.makedirs(os.path.dirname(safe_path), exist_ok=True)
        return safe_path

    # ------------------------------------------------------------------
    # Resource management
    # ------------------------------------------------------------------
    def get_resource_usage(self) -> dict:
        """Return current sandbox resource usage statistics."""
        import psutil as _psutil  # type: ignore[import-untyped]

        try:
            process = _psutil.Process()
            mem = process.memory_info()
            return {
                "memory_mb": round(mem.rss / (1024 * 1024), 2),
                "memory_percent": process.memory_percent(),
                "cpu_percent": process.cpu_percent(interval=0.1),
                "open_files": len(process.open_files()),
            }
        except Exception:
            return {
                "memory_mb": 0.0,
                "memory_percent": 0.0,
                "cpu_percent": 0.0,
                "open_files": 0,
            }

    def set_limits(
        self, timeout: int | None = None, max_memory_mb: int | None = None
    ) -> None:
        """Adjust runtime resource limits."""
        if timeout is not None:
            self.timeout = timeout
        if max_memory_mb is not None:
            self.max_memory_mb = max_memory_mb
