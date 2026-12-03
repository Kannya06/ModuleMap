"""Extract an uploaded project and describe its Python files."""
import hashlib
from dataclasses import dataclass, field
from pathlib import Path

from utils.file_utils import is_ignored, safe_extract_zip, sha256_file


@dataclass
class ProjectFile:
    path: str          # project-relative, POSIX separators
    size: int
    sha256: str


@dataclass
class ParsedProject:
    name: str
    root: Path
    files: list[ProjectFile] = field(default_factory=list)
    directories: list[str] = field(default_factory=list)
    project_hash: str = ""

    @property
    def file_paths(self) -> list[str]:
        return [f.path for f in self.files]


def _effective_root(root: Path) -> Path:
    """Unwrap a single top-level wrapper folder (common when zipping a directory)."""
    entries = [p for p in root.iterdir()]
    if len(entries) == 1 and entries[0].is_dir() and not any(root.glob("*.py")):
        return entries[0]
    return root


def scan_project(root: Path, name: str) -> ParsedProject:
    """Discover .py files under root, skipping ignored dirs and symlinks."""
    files, dirs = [], set()
    for path in sorted(root.rglob("*.py")):
        rel = path.relative_to(root)
        if path.is_symlink() or not path.is_file() or is_ignored(rel.parts[:-1]):
            continue
        files.append(ProjectFile(rel.as_posix(), path.stat().st_size, sha256_file(path)))
        dirs.update(p.as_posix() for p in rel.parents if p.as_posix() != ".")
    # Project hash is content-based, so re-uploading identical code is detectable.
    digest = hashlib.sha256("\n".join(f"{f.path}:{f.sha256}" for f in files).encode()).hexdigest()
    return ParsedProject(name, root, files, sorted(dirs), digest)


def extract_project(zip_bytes: bytes, name: str, dest_dir: Path) -> ParsedProject:
    """Safely extract a ZIP into dest_dir and scan it."""
    safe_extract_zip(zip_bytes, dest_dir)
    return scan_project(_effective_root(dest_dir), name)
