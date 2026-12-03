import hashlib
import stat
import zipfile

import pytest

import config
from modules.project_parser import extract_project
from utils.file_utils import ZipValidationError, safe_extract_zip


def test_extracts_python_files_and_ignores_junk(tmp_path, zip_bytes):
    data = zip_bytes({
        "proj/app.py": "import os\n", "proj/pkg/mod.py": "x = 1\n",
        "proj/.venv/lib/site.py": "", "proj/__pycache__/app.py": "",
        "proj/.git/hooks.py": "", "proj/readme.txt": "hi",
    })
    project = extract_project(data, "proj", tmp_path)
    assert project.file_paths == ["app.py", "pkg/mod.py"]  # wrapper folder unwrapped
    assert project.directories == ["pkg"]


def test_file_hashes_are_sha256_of_content(tmp_path, zip_bytes):
    project = extract_project(zip_bytes({"a.py": "print(1)\n"}), "p", tmp_path)
    assert project.files[0].sha256 == hashlib.sha256(b"print(1)\n").hexdigest()
    assert project.files[0].size == 9


def test_project_hash_depends_on_content(tmp_path, zip_bytes):
    a = extract_project(zip_bytes({"a.py": "1"}), "p", tmp_path / "a")
    same = extract_project(zip_bytes({"a.py": "1"}), "p", tmp_path / "b")
    other = extract_project(zip_bytes({"a.py": "2"}), "p", tmp_path / "c")
    assert a.project_hash == same.project_hash != other.project_hash


def test_invalid_zip_is_rejected(tmp_path):
    with pytest.raises(ZipValidationError):
        safe_extract_zip(b"this is not a zip", tmp_path)


def test_path_traversal_is_rejected(tmp_path, zip_bytes):
    target = tmp_path / "out"
    with pytest.raises(ZipValidationError):
        safe_extract_zip(zip_bytes({"../evil.py": "x"}), target)
    assert not (tmp_path / "evil.py").exists()


def test_absolute_path_is_rejected(tmp_path, zip_bytes):
    with pytest.raises(ZipValidationError):
        safe_extract_zip(zip_bytes({"/tmp/evil.py": "x"}), tmp_path)


def test_symlink_entries_are_ignored(tmp_path, zip_bytes):
    import io
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        link = zipfile.ZipInfo("link.py")
        link.external_attr = (stat.S_IFLNK | 0o777) << 16
        archive.writestr(link, "/etc/passwd")
        archive.writestr("real.py", "x = 1")
    safe_extract_zip(buffer.getvalue(), tmp_path)
    assert [p.name for p in tmp_path.iterdir()] == ["real.py"]


def test_upload_size_limit(tmp_path, zip_bytes, monkeypatch):
    monkeypatch.setattr(config, "MAX_UPLOAD_BYTES", 10)
    with pytest.raises(ZipValidationError):
        safe_extract_zip(zip_bytes({"a.py": "x = 1"}), tmp_path)


def test_extracted_size_limit_counts_real_bytes(tmp_path, zip_bytes, monkeypatch):
    monkeypatch.setattr(config, "MAX_EXTRACTED_BYTES", 50)
    with pytest.raises(ZipValidationError):
        safe_extract_zip(zip_bytes({"big.py": "x = 1\n" * 100}), tmp_path)


def test_archive_without_python_files_gives_empty_project(tmp_path, zip_bytes):
    project = extract_project(zip_bytes({"notes.txt": "hello", "data/x.csv": "1,2"}), "p", tmp_path)
    assert project.files == []
