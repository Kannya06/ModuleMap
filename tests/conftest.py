"""Shared fixtures: tiny projects with known dependencies."""
import io
import zipfile
from pathlib import Path

import pytest

from modules.dependency_extractor import extract_dependencies
from modules.graph_builder import build_graph


@pytest.fixture
def zip_bytes():
    def _make(files: dict[str, str | bytes]) -> bytes:
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as archive:
            for name, content in files.items():
                archive.writestr(name, content)
        return buffer.getvalue()
    return _make


@pytest.fixture
def make_graph(tmp_path: Path):
    """Write files to disk, extract dependencies and return (graph, extraction_result)."""
    def _make(files: dict[str, str | bytes]):
        paths = sorted(files)
        for rel, code in files.items():
            target = tmp_path / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(code if isinstance(code, bytes) else code.encode())
        result = extract_dependencies(tmp_path, paths)
        return build_graph(paths, result.dependencies), result
    return _make


# The example from the specification: user -> payment -> database <- app
SHOP = {
    "database.py": "",
    "app.py": "import database\n",
    "payment.py": "import database\n",
    "user.py": "import payment\n",
}
