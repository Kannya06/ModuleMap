"""Small shared helpers."""
from pathlib import PurePosixPath


def module_name(file_path: str) -> str:
    """'utils/helpers.py' -> 'utils.helpers'; 'utils/__init__.py' -> 'utils'."""
    parts = list(PurePosixPath(file_path).with_suffix("").parts)
    if parts and parts[-1] == "__init__":
        parts.pop()
    return ".".join(parts)


def format_size(num_bytes: int) -> str:
    size = float(num_bytes)
    for unit in ("B", "KB", "MB"):
        if size < 1024:
            return f"{size:.0f} {unit}" if unit == "B" else f"{size:.1f} {unit}"
        size /= 1024
    return f"{size:.1f} GB"


def render_tree(paths: list[str]) -> str:
    """Render project-relative paths as a text folder tree (directories first)."""
    tree: dict = {}
    for path in sorted(paths):
        node = tree
        for part in PurePosixPath(path).parts:
            node = node.setdefault(part, {})
    lines = ["."]

    def walk(node: dict, prefix: str) -> None:
        items = sorted(node.items(), key=lambda kv: (not kv[1], kv[0]))
        for i, (name, child) in enumerate(items):
            last = i == len(items) - 1
            lines.append(f"{prefix}{'└── ' if last else '├── '}{name}{'/' if child else ''}")
            if child:
                walk(child, prefix + ("    " if last else "│   "))

    walk(tree, "")
    return "\n".join(lines)
