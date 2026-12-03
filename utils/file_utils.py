"""Safe ZIP extraction and hashing helpers. Uploaded code is never executed."""
import hashlib
import io
import stat
import zipfile
from pathlib import Path, PurePosixPath

import config


class ZipValidationError(Exception):
    """The uploaded archive is invalid, unsafe or too large."""


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def is_ignored(parts: tuple[str, ...] | list[str]) -> bool:
    """True if any directory component is in the ignore list."""
    return any(p in config.IGNORED_DIRS or p.endswith(".egg-info") for p in parts)


def safe_extract_zip(zip_bytes: bytes, dest: Path) -> int:
    """Extract only .py files from a ZIP into dest; returns the number extracted.

    Guards: size limits, entry-count limit, path traversal, absolute paths,
    symlinks, and zip bombs (actual bytes written are counted, not header sizes).
    """
    if len(zip_bytes) > config.MAX_UPLOAD_BYTES:
        raise ZipValidationError("The uploaded file exceeds the size limit.")
    try:
        archive = zipfile.ZipFile(io.BytesIO(zip_bytes))
    except zipfile.BadZipFile as exc:
        raise ZipValidationError("The file is not a valid ZIP archive.") from exc

    with archive:
        members = archive.infolist()
        if len(members) > config.MAX_ZIP_ENTRIES:
            raise ZipValidationError("The archive contains too many entries.")
        try:
            if archive.testzip() is not None:
                raise ZipValidationError("The ZIP archive is corrupted.")
        except (zipfile.BadZipFile, RuntimeError, NotImplementedError) as exc:
            raise ZipValidationError("The ZIP archive is corrupted or encrypted.") from exc

        dest = dest.resolve()
        total_written = extracted = 0
        for info in members:
            if info.is_dir() or stat.S_ISLNK(info.external_attr >> 16):
                continue
            rel = PurePosixPath(info.filename.replace("\\", "/"))
            if rel.is_absolute() or ".." in rel.parts or ":" in rel.parts[0]:
                raise ZipValidationError("The archive contains an unsafe file path.")
            if rel.suffix != ".py" or is_ignored(rel.parts[:-1]):
                continue
            if info.file_size > config.MAX_PY_FILE_BYTES:
                continue
            target = (dest / Path(*rel.parts)).resolve()
            if not target.is_relative_to(dest):
                raise ZipValidationError("The archive contains an unsafe file path.")
            target.parent.mkdir(parents=True, exist_ok=True)
            with archive.open(info) as src, target.open("wb") as out:
                while chunk := src.read(65536):
                    total_written += len(chunk)
                    if total_written > config.MAX_EXTRACTED_BYTES:
                        raise ZipValidationError("The extracted project is too large.")
                    out.write(chunk)
            extracted += 1
    return extracted
