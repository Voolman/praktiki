"""Command parsing and in-memory virtual filesystem operations."""

from __future__ import annotations

import fnmatch
import io
import shlex
import zipfile
from dataclasses import dataclass, field
from pathlib import PurePosixPath


@dataclass
class Node:
    """Represent a directory or file in the virtual filesystem."""

    name: str
    is_dir: bool
    data: bytes = b""
    owner: str = "root"
    children: dict[str, "Node"] = field(default_factory=dict)


@dataclass
class Result:
    """Hold command output, an optional error, and the exit signal."""

    output: str = ""
    error: str = ""
    should_exit: bool = False


class ShellEngine:
    """Execute supported shell commands against a ZIP-backed memory tree."""

    def __init__(self, archive_path: str | None = None) -> None:
        self.root = Node("", True)
        self.cwd = "/"
        if archive_path:
            self.load_zip(archive_path)

    def load_zip(self, archive_path: str) -> None:
        """Load ZIP members into memory without extracting files to disk."""
        with zipfile.ZipFile(archive_path) as archive:
            for member in archive.infolist():
                parts = PurePosixPath(member.filename).parts
                parts = tuple(part for part in parts if part not in ("", "."))
                if any(part == ".." for part in parts):
                    raise ValueError("ZIP contains an unsafe path")
                node = self.root
                for index, part in enumerate(parts):
                    is_dir = index < len(parts) - 1 or member.is_dir()
                    if part not in node.children:
                        node.children[part] = Node(part, is_dir)
                    node = node.children[part]
                if parts and not member.is_dir():
                    node.is_dir = False
                    node.data = archive.read(member)

    def resolve(self, path: str) -> tuple[Node | None, Node | None, str]:
        """Resolve a path and return node, parent, and normalized path."""
        raw = path if path.startswith("/") else f"{self.cwd}/{path}"
        parts: list[str] = []
        for part in raw.split("/"):
            if part in ("", "."):
                continue
            if part == "..":
                if parts:
                    parts.pop()
            else:
                parts.append(part)
        node = self.root
        parent = None
        for part in parts:
            if not node.is_dir or part not in node.children:
                return None, node, "/" + "/".join(parts)
            parent, node = node, node.children[part]
        return node, parent, "/" + "/".join(parts)

    def execute(self, command_line: str) -> Result:
        """Parse and execute a single command line safely."""
        try:
            args = shlex.split(command_line)
        except ValueError as error:
            return Result(error=f"Синтаксическая ошибка: {error}")
        if not args:
            return Result()
        command, values = args[0], args[1:]
        if command == "exit":
            return Result(should_exit=True)
        handlers = {
            "ls": self.cmd_ls, "cd": self.cmd_cd, "head": self.cmd_head,
            "find": self.cmd_find, "mv": self.cmd_mv, "chown": self.cmd_chown,
        }
        if command not in handlers:
            return Result(error=f"Неизвестная команда: {command}")
        try:
            return Result(output=handlers[command](values))
        except (ValueError, OSError) as error:
            return Result(error=str(error))

    def cmd_ls(self, args: list[str]) -> str:
        """List entries in a virtual directory (stage 1 stub has no args)."""
        if len(args) > 1:
            raise ValueError("Использование: ls [PATH]")
        path = args[0] if args else self.cwd
        node, _, _ = self.resolve(path)
        if node is None:
            raise ValueError(f"Нет такого пути: {path}")
        if not node.is_dir:
            return node.name
        return "  ".join(sorted(node.children))

    def cmd_cd(self, args: list[str]) -> str:
        """Change the current directory inside the virtual filesystem."""
        if len(args) > 1:
            raise ValueError("Использование: cd [PATH]")
        path = args[0] if args else "/"
        if not args:
            self.cwd = "/"
            return ""
        node, _, normalized = self.resolve(path)
        if node is None or not node.is_dir:
            raise ValueError(f"Каталог не найден: {path}")
        self.cwd = normalized
        return ""

    def cmd_head(self, args: list[str]) -> str:
        """Print the first lines of a virtual text file."""
        count = 10
        values = list(args)
        if values[:1] == ["-n"]:
            if len(values) < 3:
                raise ValueError("Использование: head [-n COUNT] FILE")
            try:
                count = int(values[1])
            except ValueError as error:
                raise ValueError("COUNT должен быть целым числом") from error
            values = values[2:]
        if len(values) != 1 or count < 0:
            raise ValueError("Использование: head [-n COUNT] FILE")
        node, _, _ = self.resolve(values[0])
        if node is None or node.is_dir:
            raise ValueError(f"Файл не найден: {values[0]}")
        text = node.data.decode("utf-8", errors="replace")
        return "\n".join(text.splitlines()[:count])

    def cmd_find(self, args: list[str]) -> str:
        """Find virtual entries recursively, optionally matching a name."""
        path = "/"
        pattern = "*"
        values = list(args)
        if values and values[0] != "-name":
            path = values.pop(0)
        if values:
            if len(values) != 2 or values[0] != "-name":
                raise ValueError("Использование: find [PATH] [-name PATTERN]")
            pattern = values[1]
        start, _, normalized = self.resolve(path)
        if start is None:
            raise ValueError(f"Нет такого пути: {path}")
        matches: list[str] = []
        self.walk(start, normalized, pattern, matches)
        return "\n".join(matches)

    def walk(
        self, node: Node, path: str, pattern: str, result: list[str]
    ) -> None:
        """Append matching nodes and recursively visit child directories."""
        if fnmatch.fnmatch(node.name or "/", pattern):
            result.append(path)
        for name in sorted(node.children):
            child = node.children[name]
            child_path = f"{path.rstrip('/')}/{name}"
            self.walk(child, child_path, pattern, result)

    def cmd_mv(self, args: list[str]) -> str:
        """Move or rename a node entirely in memory."""
        if len(args) != 2:
            raise ValueError("Использование: mv SOURCE DEST")
        source, parent, source_path = self.resolve(args[0])
        if source is None or parent is None:
            raise ValueError(f"Источник не найден: {args[0]}")
        target, target_parent, target_path = self.resolve(args[1])
        if target is not None and target.is_dir:
            target_parent = target
            target_path = f"{target_path.rstrip('/')}/{source.name}"
        elif target is not None:
            raise ValueError(f"Цель уже существует: {target_path}")
        if target_parent is None or not target_parent.is_dir:
            raise ValueError(f"Каталог назначения не найден: {args[1]}")
        source_prefix = source_path.rstrip("/") + "/"
        if source.is_dir and target_path.startswith(source_prefix):
            raise ValueError("Нельзя переместить каталог внутрь самого себя")
        del parent.children[source.name]
        source.name = target_path.rsplit("/", 1)[-1]
        target_parent.children[source.name] = source
        return ""

    def cmd_chown(self, args: list[str]) -> str:
        """Change owner metadata for one virtual file or directory."""
        if len(args) != 2:
            raise ValueError("Использование: chown OWNER PATH")
        node, _, _ = self.resolve(args[1])
        if node is None:
            raise ValueError(f"Нет такого пути: {args[1]}")
        node.owner = args[0]
        return ""
