import hashlib
import io
import os
import shutil
import tempfile
import zipfile
from pathlib import PurePosixPath
from typing import Sequence


SUPPORTED_EXTENSIONS = {".pdf", ".xlsx", ".kmz"}
MAX_ARCHIVE_MEMBERS = 5000
MAX_SUBMISSION_BYTES = 500 * 1024 * 1024
CHUNK_SIZE = 1024 * 1024


def _safe_archive_parts(name: str) -> tuple[str, ...]:
    normalized = name.replace("\\", "/")
    path = PurePosixPath(normalized)
    if path.is_absolute() or not path.parts or ".." in path.parts or ":" in normalized:
        raise ValueError(f"Unsafe path in ZIP submission: {name}")
    return path.parts


def _safe_source_basename(name: str) -> str:
    basename = PurePosixPath(name.replace("\\", "/")).name
    stem = os.path.splitext(basename)[0].casefold()
    reserved_names = {"con", "prn", "aux", "nul"}
    reserved_names.update(f"com{number}" for number in range(1, 10))
    reserved_names.update(f"lpt{number}" for number in range(1, 10))
    if (
        not basename
        or ":" in basename
        or basename.endswith((".", " "))
        or any(ord(character) < 32 or character in '<>"/\\|?*' for character in basename)
        or stem in reserved_names
    ):
        raise ValueError(f"Unsupported or unsafe source filename: {name}")
    return basename


def _copy_limited(source, destination, total_bytes: int) -> int:
    while True:
        chunk = source.read(CHUNK_SIZE)
        if not chunk:
            return total_bytes
        total_bytes += len(chunk)
        if total_bytes > MAX_SUBMISSION_BYTES:
            raise ValueError("Uncompressed submission exceeds the 500 MiB limit")
        destination.write(chunk)


def materialize_submission(
    uploaded_files: Sequence[tuple[str, bytes]],
    upload_root: str,
) -> tuple[str, str]:
    if not uploaded_files:
        raise ValueError("Upload at least one DPR source file")
    if sum(len(content) for _, content in uploaded_files) > MAX_SUBMISSION_BYTES:
        raise ValueError("Compressed submission files exceed the 500 MiB limit")

    file_digests = [
        (name, hashlib.sha256(content).hexdigest())
        for name, content in uploaded_files
    ]
    fingerprint = hashlib.sha256(
        repr(sorted(file_digests)).encode("utf-8")
    ).hexdigest()
    submission_dir = os.path.join(upload_root, f"submission-{fingerprint[:20]}")
    if os.path.isdir(submission_dir):
        return submission_dir, fingerprint

    os.makedirs(upload_root, exist_ok=True)
    staging_dir = tempfile.mkdtemp(prefix=".submission-", dir=upload_root)
    seen_basenames = set()
    total_bytes = 0

    def register_source(basename: str) -> None:
        key = basename.casefold()
        if key in seen_basenames:
            raise ValueError(
                f"Duplicate source filename '{basename}' in this submission; "
                "rename files so the audit selects each source unambiguously"
            )
        seen_basenames.add(key)

    try:
        for file_index, (name, content) in enumerate(uploaded_files, start=1):
            basename = _safe_source_basename(name)
            extension = os.path.splitext(basename)[1].lower()
            if extension == ".zip":
                with zipfile.ZipFile(io.BytesIO(content), "r") as archive:
                    members = archive.infolist()
                    if len(members) > MAX_ARCHIVE_MEMBERS:
                        raise ValueError(
                            f"ZIP archive '{basename}' contains more than "
                            f"{MAX_ARCHIVE_MEMBERS} entries"
                        )
                    for member in members:
                        parts = _safe_archive_parts(member.filename)
                        for part in parts:
                            _safe_source_basename(part)
                        if member.is_dir():
                            continue
                        member_basename = parts[-1]
                        member_extension = os.path.splitext(member_basename)[1].lower()
                        if member_extension not in SUPPORTED_EXTENSIONS:
                            continue
                        register_source(member_basename)
                        if total_bytes + member.file_size > MAX_SUBMISSION_BYTES:
                            raise ValueError("Uncompressed submission exceeds the 500 MiB limit")
                        target = os.path.join(
                            staging_dir,
                            f"archive-{file_index:03d}",
                            *parts,
                        )
                        os.makedirs(os.path.dirname(target), exist_ok=True)
                        with archive.open(member, "r") as source, open(target, "wb") as output:
                            total_bytes = _copy_limited(source, output, total_bytes)
            elif extension in SUPPORTED_EXTENSIONS:
                register_source(basename)
                total_bytes += len(content)
                if total_bytes > MAX_SUBMISSION_BYTES:
                    raise ValueError("Submission exceeds the 500 MiB limit")
                target = os.path.join(staging_dir, f"file-{file_index:03d}", basename)
                os.makedirs(os.path.dirname(target), exist_ok=True)
                with open(target, "wb") as output:
                    output.write(content)

        if not seen_basenames:
            raise ValueError("The upload contains no supported PDF, XLSX, or KMZ sources")
        os.replace(staging_dir, submission_dir)
    except (OSError, RuntimeError, ValueError, zipfile.BadZipFile, NotImplementedError):
        if os.path.isdir(staging_dir):
            shutil.rmtree(staging_dir)
        raise

    return submission_dir, fingerprint
