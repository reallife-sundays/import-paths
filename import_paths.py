#!/usr/bin/env python3
"""Inventory Python relative imports against a local source-root index."""

from __future__ import annotations

import argparse
import ast
import json
import keyword
import os
from pathlib import Path
import sys
import tokenize

VERSION = "1.0.0"
DEFAULT_SKIP = {
    "__pycache__", "build", "dist", "env", "node_modules", "site-packages", "venv"
}
MAX_BYTES = 4 * 1024 * 1024


def name(part: str) -> bool:
    return part.isidentifier() and not keyword.iskeyword(part)


def dotted(parts: tuple[str, ...]) -> str:
    return ".".join(parts)


def inventory(root: Path, excluded: set[str]) -> tuple[dict, list, set, list]:
    """Collect importable paths and parseable source filenames, without imports."""
    kinds: dict[tuple[str, ...], str] = {}
    files: list[tuple[Path, tuple[str, ...], bool]] = []
    skipped: set[tuple[str, ...]] = set()
    errors: list[dict] = []

    def issue(path, reason):
        errors.append({"file": str(Path(path).relative_to(root)), "reason": reason})

    def walk_error(exc):
        path = Path(exc.filename) if exc.filename else root
        issue(path, f"could not read directory: {exc.strerror or type(exc).__name__}")

    for folder, dirs, filenames in os.walk(root, followlinks=False, onerror=walk_error):
        path = Path(folder)
        parts = path.relative_to(root).parts
        for dirname in sorted(dirs):
            if dirname in excluded or dirname.startswith(".") or (path / dirname).is_symlink():
                skipped.add((*parts, dirname))
            elif name(dirname):
                kinds.setdefault((*parts, dirname), "namespace")
        dirs[:] = sorted(
            d for d in dirs if name(d) and (*parts, d) not in skipped
        )
        for filename in sorted(filenames):
            node = path / filename
            if node.suffix != ".py" or not name(node.stem):
                continue
            is_init = node.stem == "__init__" and bool(parts)
            target = parts if is_init else (*parts, node.stem)
            if node.is_symlink() or not node.is_file():
                skipped.add(target)
                continue
            if is_init:
                kinds[target] = "package"
            elif kinds.get(target) != "package":
                kinds[target] = "module"
            files.append((node, target, is_init))
    return kinds, files, skipped, errors


def resolution(parts: tuple[str, ...], kinds: dict, skipped: set) -> str:
    for size in range(1, len(parts) + 1):
        segment = parts[:size]
        kind = kinds.get(segment)
        if segment in skipped:
            return "not-checked"
        if not kind or (kind == "module" and size < len(parts)):
            return "missing"
    return "found"


def scan(root: Path, excluded: set[str]) -> dict:
    kinds, files, skipped, errors = inventory(root, excluded)
    imports = []
    for path, target, is_init in files:
        relative = path.relative_to(root).as_posix()
        if not is_init and kinds.get(target) == "package":
            continue  # the regular package shadows this file
        if any(kinds.get(target[:i]) == "module" for i in range(1, len(target))):
            skipped.add(target)
            continue  # a file shadows this namespace
        package = target if is_init else target[:-1]
        try:
            if path.stat().st_size > MAX_BYTES:
                errors.append({"file": relative, "reason": "source exceeds 4 MiB limit"})
                continue
            with tokenize.open(path) as file:
                source = file.read(MAX_BYTES + 1)
            if len(source) > MAX_BYTES:
                errors.append({"file": relative, "reason": "source exceeds 4 MiB limit"})
                continue
            tree = ast.parse(source, filename=relative)
        except (OSError, UnicodeError, LookupError, SyntaxError, ValueError, RecursionError) as exc:
            detail = getattr(exc, "msg", None) or getattr(exc, "strerror", None)
            lineno = getattr(exc, "lineno", None)
            errors.append({"file": relative,
                           "reason": detail or type(exc).__name__,
                           **({"line": lineno} if lineno else {})})
            continue
        nodes = sorted(
            (n for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and n.level),
            key=lambda n: (n.lineno, n.col_offset)
        )
        for node in nodes:
            names = [a.name for a in node.names]
            entry = {
                "file": relative, "module": dotted(target), "line": node.lineno,
                "reference": "." * node.level + (node.module or ""),
                "names": names, "base": None, "status": "beyond-root", "candidates": {}
            }
            if node.level <= len(package):
                base = package[: len(package) - node.level + 1]
                if node.module:
                    base += tuple(node.module.split("."))
                entry["base"] = dotted(base)
                entry["status"] = resolution(base, kinds, skipped)
                if entry["status"] == "found" and kinds[base] != "module":
                    for symbol in names:
                        if symbol == "*":
                            continue
                        status = resolution((*base, symbol), kinds, skipped)
                        entry["candidates"][symbol] = (
                            "module-candidate" if status == "found" else
                            "not-checked" if status == "not-checked" else "symbol-or-dynamic"
                        )
            imports.append(entry)
    return {
        "schema_version": 1,
        "imports": imports,
        "errors": errors,
        "counts": {
            "relative_imports": len(imports),
            "missing": sum(x["status"] == "missing" for x in imports),
            "beyond_root": sum(x["status"] == "beyond-root" for x in imports),
            "not_checked": sum(x["status"] == "not-checked" for x in imports),
            "errors": len(errors),
        },
    }


def render(report: dict, full: bool) -> str:
    rows = []
    for x in report["imports"]:
        if full or x["status"] != "found":
            dest = f" -> {x['base']}" if x["base"] else ""
            names = ", ".join(x["names"])
            rows.append(
                f"{x['file']}:{x['line']}: {x['status']}: "
                f"from {x['reference']} import {names}{dest}"
            )
            if full and x["candidates"]:
                candidates = ", ".join(f"{n}: {s}" for n, s in x["candidates"].items())
                rows.append(f"  {candidates}")
    for error in report["errors"]:
        line = f":{error['line']}" if "line" in error else ""
        rows.append(f"{error['file']}{line}: scan-error: {error['reason']}")
    n = report["counts"]
    rows.append(
        f"{n['relative_imports']} relative import(s); {n['missing']} missing base(s), "
        f"{n['beyond_root']} beyond root, {n['not_checked']} not checked, "
        f"{n['errors']} scan error(s)."
    )
    return "\n".join(rows)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", action="version", version=VERSION)
    parser.add_argument("root", type=Path, help="directory placed on the Python import path")
    parser.add_argument("--all", action="store_true", help="show resolved imports too (text)")
    parser.add_argument("--json", action="store_true", help="emit full JSON inventory")
    parser.add_argument("--exclude", action="append", default=[], metavar="DIR",
                        help="additional directory basename to skip (repeatable)")
    args = parser.parse_args(argv)
    if not args.root.is_dir():
        parser.error("root must be a directory")
    if any(not x or Path(x).name != x or x in {".", ".."} for x in args.exclude):
        parser.error("--exclude accepts a directory basename, not a path")
    report = scan(args.root.resolve(), DEFAULT_SKIP | set(args.exclude))
    print(json.dumps(report, indent=2) if args.json else render(report, args.all))
    n = report["counts"]
    if n["errors"]:
        return 2
    return int(bool(n["missing"] or n["beyond_root"]))


if __name__ == "__main__":
    raise SystemExit(main())
