"""Static import extraction using the AST (uploaded code is never executed).

Limitations: dynamic imports (importlib, __import__), runtime-generated modules,
sys.path manipulation and conditional imports cannot be resolved. Imports inside
functions/try-blocks are treated as dependencies. Absolute imports that do not
match a root-level module fall back to a sibling lookup (script-style imports);
if several files could match, the first exact match wins.
"""
import ast
import sys
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

import config
from utils.helpers import module_name

STDLIB = frozenset(sys.stdlib_module_names)


@dataclass
class Dependency:
    source: str
    target: str
    dep_type: str  # 'import' | 'from' | 'relative'


@dataclass
class ExtractionResult:
    dependencies: list[Dependency] = field(default_factory=list)
    external_imports: dict[str, list[str]] = field(default_factory=dict)
    unresolved: dict[str, list[str]] = field(default_factory=dict)
    syntax_errors: dict[str, str] = field(default_factory=dict)


def _lookup(name: str, modules: dict[str, str], prefix: str) -> str | None:
    """Longest-prefix match of a dotted name; tries project root, then sibling dir."""
    parts = name.split(".") if name else []
    for pre in ([""] if not prefix else ["", prefix + "."]):
        for end in range(len(parts), 0, -1):
            hit = modules.get(pre + ".".join(parts[:end]))
            if hit:
                return hit
    return None


def _resolve_from(base: str, names: list[str], modules: dict[str, str],
                  prefix: str) -> list[str]:
    """Targets for `from base import names`: submodules win over the base module."""
    targets = []
    for n in names:
        sub = f"{base}.{n}" if base else n
        for pre in ("", prefix + "." if prefix else ""):
            if (pre + sub) in modules:
                targets.append(modules[pre + sub])
                break
    if len(targets) == len(names) and names != ["*"]:
        return targets
    base_hit = _lookup(base, modules, prefix) if base else None
    return targets + ([base_hit] if base_hit else [])


def _analyse_file(rel: str, tree: ast.AST, modules: dict[str, str],
                  local_tops: set[str], result: ExtractionResult) -> None:
    parts = PurePosixPath(rel).parent.parts
    prefix = ".".join(parts)
    found: dict[str, str] = {}
    external: set[str] = set()
    unresolved: set[str] = set()

    def note_unresolved(name: str, relative: bool) -> None:
        top = name.lstrip(".").split(".")[0]
        if relative or top in local_tops:
            unresolved.add(name)
        elif top and top not in STDLIB:
            external.add(top)

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                hit = _lookup(alias.name, modules, prefix)
                if hit:
                    found.setdefault(hit, "import")
                else:
                    note_unresolved(alias.name, False)
        elif isinstance(node, ast.ImportFrom):
            names = [a.name for a in node.names]
            if node.level:  # relative import
                if node.level - 1 > len(parts):
                    unresolved.add("." * node.level + (node.module or ""))
                    continue
                base_parts = list(parts[:len(parts) - (node.level - 1)])
                base_parts += node.module.split(".") if node.module else []
                targets = _resolve_from(".".join(base_parts), names, modules, "")
                kind = "relative"
            else:
                targets = _resolve_from(node.module or "", names, modules, prefix)
                kind = "from"
            for t in targets:
                found.setdefault(t, kind)
            if not targets:
                note_unresolved("." * node.level + (node.module or ""), bool(node.level))

    result.dependencies += [Dependency(rel, t, k) for t, k in sorted(found.items()) if t != rel]
    if external:
        result.external_imports[rel] = sorted(external)
    if unresolved:
        result.unresolved[rel] = sorted(unresolved)


def extract_dependencies(root: Path, file_paths: list[str]) -> ExtractionResult:
    """Parse every file and resolve its imports to project-relative paths."""
    modules = {module_name(p): p for p in sorted(file_paths, reverse=True)}
    modules.pop("", None)
    local_tops = {PurePosixPath(p).parts[0].removesuffix(".py") for p in file_paths}
    result = ExtractionResult()
    for rel in sorted(file_paths):
        try:
            source = (root / rel).read_bytes().decode("utf-8", errors="replace")
            tree = ast.parse(source, filename=rel)
        except (SyntaxError, ValueError, RecursionError, MemoryError, OSError) as exc:
            result.syntax_errors[rel] = f"{type(exc).__name__}: {exc}"
            continue
        _analyse_file(rel, tree, modules, local_tops, result)
    return result
