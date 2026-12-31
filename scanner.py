"""Directory scanning utilities for the Automated File Organizer."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
import os
from pathlib import Path
import stat
from typing import Collection, Iterable


@dataclass(frozen=True)
class ScannedFile:
    """Metadata collected for a single discovered file."""

    path: Path
    name: str
    extension: str
    size_bytes: int
    created_at: datetime
    modified_at: datetime
    is_hidden: bool


@dataclass
class ScanResult:
    """Outcome of scanning a source directory."""

    root: Path
    files: list[ScannedFile] = field(default_factory=list)
    skipped_hidden: int = 0
    skipped_excluded: int = 0
    skipped_symlinks: int = 0
    skipped_age: int = 0
    skipped_extension: int = 0
    errors: list[tuple[Path, str]] = field(default_factory=list)

    @property
    def total_size_bytes(self) -> int:
        return sum(f.size_bytes for f in self.files)


def is_hidden_path(path: Path, entry_stat: os.stat_result | None = None) -> bool:
    """Return True if a file or directory is hidden on Windows or POSIX."""
    if path.name.startswith(".") and path.name not in (".", ".."):
        return True

    if os.name == "nt":
        try:
            st = entry_stat if entry_stat is not None else os.lstat(path)
            attrs = getattr(st, "st_file_attributes", 0)
            if attrs & stat.FILE_ATTRIBUTE_HIDDEN:
                return True
        except OSError:
            return False

    return False


def get_file_creation_time(entry_stat: os.stat_result) -> datetime:
    """Extract the best available creation timestamp from an os.stat_result.

    Uses ``st_birthtime`` when provided by the OS/Python version, falls back
    to ``st_ctime`` on Windows (which records creation time), and uses
    ``st_mtime`` on POSIX systems lacking birthtime.
    """
    birthtime = getattr(entry_stat, "st_birthtime", None)
    if birthtime is not None:
        return datetime.fromtimestamp(birthtime)
    if os.name == "nt":
        return datetime.fromtimestamp(entry_stat.st_ctime)
    return datetime.fromtimestamp(entry_stat.st_mtime)


def _normalize_path(path: Path) -> str:
    """Return a canonical path string suitable for equality/prefix checks."""
    return os.path.normcase(os.path.abspath(str(path.resolve(strict=False))))


def _is_within_any(candidate: Path, excluded_prefixes: Iterable[str]) -> bool:
    norm = _normalize_path(candidate)
    for prefix in excluded_prefixes:
        if norm == prefix or norm.startswith(prefix + os.sep):
            return True
    return False


def scan_directory(
    source: str | Path,
    *,
    recursive: bool = False,
    include_hidden: bool = False,
    follow_symlinks: bool = False,
    exclude_dirs: Collection[str | Path] | None = None,
    exclude_files: Collection[str] | None = None,
    extensions: Collection[str] | None = None,
    min_age_days: float | None = None,
    now: datetime | None = None,
) -> ScanResult:
    """Scan ``source`` and collect metadata for eligible regular files.

    Args:
        source: Directory path to scan.
        recursive: If True, descend into subdirectories.
        include_hidden: If True, include hidden files and hidden directories.
        follow_symlinks: If True, follow symbolic links (with loop protection).
        exclude_dirs: Directory paths (or names) to skip during traversal.
        exclude_files: Exact filenames (case-insensitive on Windows) to skip.
        extensions: Optional whitelist of extensions (e.g. ``{".pdf", ".jpg"}``).
        min_age_days: If set, only include files at least this many days old
            (based on creation time).
        now: Reference timestamp for ``min_age_days`` (defaults to current time).

    Returns:
        A :class:`ScanResult` containing discovered files and skip/error stats.
    """
    source_path = Path(source).expanduser().resolve()
    if not source_path.exists():
        raise FileNotFoundError(f"Source directory does not exist: {source_path}")
    if not source_path.is_dir():
        raise NotADirectoryError(f"Source path is not a directory: {source_path}")
    if min_age_days is not None and min_age_days < 0:
        raise ValueError("min_age_days must be non-negative")

    result = ScanResult(root=source_path)

    excluded_prefixes: list[str] = []
    excluded_dir_names: set[str] = set()
    if exclude_dirs:
        for item in exclude_dirs:
            item_path = Path(item)
            if item_path.is_absolute() or os.sep in str(item) or "/" in str(item):
                excluded_prefixes.append(_normalize_path(item_path))
            else:
                excluded_dir_names.add(os.path.normcase(str(item)))

    excluded_filenames = {os.path.normcase(name) for name in (exclude_files or ())}

    normalized_extensions: set[str] | None = None
    if extensions is not None:
        normalized_extensions = set()
        for ext in extensions:
            cleaned = ext.strip().lower()
            if not cleaned:
                continue
            if not cleaned.startswith("."):
                cleaned = "." + cleaned
            normalized_extensions.add(cleaned)

    reference_time = now if now is not None else datetime.now()
    cutoff_time = (
        reference_time - timedelta(days=min_age_days)
        if min_age_days is not None
        else None
    )

    visited_dirs: set[tuple[int, int]] = set()
    stack: list[Path] = [source_path]

    while stack:
        current_dir = stack.pop()
        try:
            dir_stat = os.stat(current_dir)
            dir_key = (dir_stat.st_dev, dir_stat.st_ino)
            if dir_key in visited_dirs:
                continue
            visited_dirs.add(dir_key)
        except OSError as exc:
            result.errors.append((current_dir, str(exc)))
            continue

        try:
            entries = list(os.scandir(current_dir))
        except OSError as exc:
            result.errors.append((current_dir, str(exc)))
            continue

        # Sort entries for deterministic traversal order.
        entries.sort(key=lambda e: e.name.lower())

        subdirs_to_visit: list[Path] = []
        for entry in entries:
            entry_path = Path(entry.path)
            try:
                is_link = entry.is_symlink()
                if is_link and not follow_symlinks:
                    result.skipped_symlinks += 1
                    continue

                entry_stat = entry.stat(follow_symlinks=follow_symlinks)
                is_dir = stat.S_ISDIR(entry_stat.st_mode)
                is_file = stat.S_ISREG(entry_stat.st_mode)
                hidden = is_hidden_path(entry_path, entry_stat)

                if is_dir:
                    if not recursive:
                        continue
                    if not include_hidden and hidden:
                        result.skipped_hidden += 1
                        continue
                    if os.path.normcase(entry.name) in excluded_dir_names:
                        result.skipped_excluded += 1
                        continue
                    if excluded_prefixes and _is_within_any(entry_path, excluded_prefixes):
                        result.skipped_excluded += 1
                        continue
                    subdirs_to_visit.append(entry_path)
                    continue

                if not is_file:
                    continue

                if not include_hidden and hidden:
                    result.skipped_hidden += 1
                    continue

                if os.path.normcase(entry.name) in excluded_filenames:
                    result.skipped_excluded += 1
                    continue

                ext = entry_path.suffix.lower()
                if normalized_extensions is not None and ext not in normalized_extensions:
                    result.skipped_extension += 1
                    continue

                created_at = get_file_creation_time(entry_stat)
                modified_at = datetime.fromtimestamp(entry_stat.st_mtime)

                if cutoff_time is not None and created_at > cutoff_time:
                    result.skipped_age += 1
                    continue

                result.files.append(
                    ScannedFile(
                        path=entry_path,
                        name=entry.name,
                        extension=ext,
                        size_bytes=entry_stat.st_size,
                        created_at=created_at,
                        modified_at=modified_at,
                        is_hidden=hidden,
                    )
                )
            except OSError as exc:
                result.errors.append((entry_path, str(exc)))

        # Push in reverse order so the stack pops alphabetically.
        stack.extend(reversed(subdirs_to_visit))

    result.files.sort(key=lambda f: str(f.path).lower())
    return result
