"""File classification by file type (extension) and creation date."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
import json
from pathlib import Path
from typing import Mapping, Sequence

from .scanner import ScannedFile

# Checked before single suffixes so multi-part archives stay intact.
COMPOUND_EXTENSIONS: tuple[str, ...] = (
    ".tar.gz",
    ".tar.bz2",
    ".tar.xz",
    ".tar.zst",
    ".tar.lz",
    ".tar.lzma",
)

DEFAULT_CATEGORIES: dict[str, tuple[str, ...]] = {
    "Images": (
        ".jpg", ".jpeg", ".png", ".gif", ".bmp", ".tiff", ".tif", ".webp",
        ".svg", ".ico", ".heic", ".heif", ".raw", ".cr2", ".nef", ".arw",
        ".psd", ".ai",
    ),
    "Documents": (
        ".pdf", ".doc", ".docx", ".txt", ".rtf", ".odt", ".md", ".markdown",
        ".tex", ".epub", ".mobi", ".pages", ".xps",
    ),
    "Spreadsheets": (
        ".xls", ".xlsx", ".xlsm", ".ods", ".numbers", ".csv", ".tsv",
    ),
    "Presentations": (
        ".ppt", ".pptx", ".odp", ".key",
    ),
    "Videos": (
        ".mp4", ".mkv", ".avi", ".mov", ".wmv", ".flv", ".webm", ".m4v",
        ".mpg", ".mpeg", ".3gp",
    ),
    "Audio": (
        ".mp3", ".wav", ".flac", ".aac", ".ogg", ".wma", ".m4a", ".opus",
        ".aiff", ".mid", ".midi",
    ),
    "Archives": (
        ".zip", ".rar", ".7z", ".tar", ".gz", ".bz2", ".xz", ".zst",
        ".tar.gz", ".tar.bz2", ".tar.xz", ".tar.zst", ".tar.lz", ".tar.lzma",
        ".tgz", ".iso", ".dmg",
    ),
    "Code": (
        ".py", ".pyw", ".js", ".jsx", ".ts", ".tsx", ".html", ".htm", ".css",
        ".scss", ".sass", ".less", ".java", ".c", ".cpp", ".cc", ".cxx", ".h",
        ".hpp", ".cs", ".go", ".rs", ".rb", ".php", ".swift", ".kt", ".kts",
        ".r", ".m", ".sql", ".sh", ".bash", ".ps1", ".bat", ".cmd", ".ipynb",
    ),
    "Data": (
        ".json", ".jsonl", ".xml", ".yaml", ".yml", ".toml", ".ini", ".cfg",
        ".conf", ".parquet", ".feather", ".sqlite", ".sqlite3", ".db", ".avro",
    ),
    "Executables": (
        ".exe", ".msi", ".apk", ".app", ".deb", ".rpm", ".pkg", ".jar", ".whl",
    ),
    "Fonts": (
        ".ttf", ".otf", ".woff", ".woff2", ".eot",
    ),
    "Design": (
        ".fig", ".sketch", ".xd", ".blend", ".obj", ".fbx", ".stl", ".dwg", ".dxf",
    ),
}

DATE_FORMAT_PRESETS: dict[str, str] = {
    "year-month": "%Y/%m",
    "year-month-name": "%Y/%m-%B",
    "year-month-flat": "%Y-%m",
    "year-only": "%Y",
    "full-date": "%Y/%m/%d",
}

LAYOUTS: tuple[str, ...] = (
    "type-date",
    "date-type",
    "type-only",
    "date-only",
)


@dataclass(frozen=True)
class ClassifiedFile:
    """A scanned file paired with its computed category, date folder, and target path."""

    scanned: ScannedFile
    category: str
    effective_extension: str
    date_folder: str
    target_dir: Path
    target_path: Path


def get_effective_extension(filename: str) -> str:
    """Return the lowercased extension of ``filename``, recognizing compound extensions."""
    lower = filename.lower()
    for compound in COMPOUND_EXTENSIONS:
        if lower.endswith(compound) and len(lower) > len(compound):
            return compound
    return Path(filename).suffix.lower()


def _normalize_extension(ext: str) -> str:
    cleaned = ext.strip().lower()
    if not cleaned:
        return ""
    if not cleaned.startswith("."):
        cleaned = "." + cleaned
    return cleaned


def load_category_config(
    config_path: str | Path,
    *,
    merge_with_defaults: bool = True,
) -> dict[str, tuple[str, ...]]:
    """Load category-to-extensions mappings from a JSON file.

    Expected JSON format::

        {
            "Images": [".jpg", ".png"],
            "Invoices": [".pdf"]
        }

    When ``merge_with_defaults`` is True, custom entries override matching
    extensions from the built-in defaults (so moving ``.pdf`` to ``Invoices``
    won't leave a duplicate entry in ``Documents``).
    """
    path = Path(config_path).expanduser()
    with path.open("r", encoding="utf-8") as fh:
        raw = json.load(fh)

    if not isinstance(raw, dict):
        raise ValueError("Category config JSON must be an object mapping names to extension lists.")

    custom: dict[str, list[str]] = {}
    claimed_extensions: set[str] = set()

    for category, ext_list in raw.items():
        if not isinstance(category, str) or not category.strip():
            raise ValueError(f"Invalid category name: {category!r}")
        if not isinstance(ext_list, list):
            raise ValueError(f"Extensions for category {category!r} must be a JSON array.")

        normalized_list: list[str] = []
        for ext in ext_list:
            if not isinstance(ext, str):
                raise ValueError(f"Invalid extension {ext!r} in category {category!r}.")
            norm = _normalize_extension(ext)
            if norm:
                normalized_list.append(norm)
                claimed_extensions.add(norm)
        custom[category.strip()] = normalized_list

    if not merge_with_defaults:
        return {cat: tuple(dict.fromkeys(exts)) for cat, exts in custom.items()}

    merged: dict[str, list[str]] = {}
    for category, exts in DEFAULT_CATEGORIES.items():
        kept = [e for e in exts if e.lower() not in claimed_extensions]
        merged[category] = kept

    for category, exts in custom.items():
        existing = merged.get(category, [])
        merged[category] = list(dict.fromkeys(existing + exts))

    return {cat: tuple(exts) for cat, exts in merged.items() if exts}


def build_extension_lookup(
    categories: Mapping[str, Sequence[str]],
) -> dict[str, str]:
    """Build a fast lowercased ``extension -> category`` lookup dictionary."""
    lookup: dict[str, str] = {}
    for category, extensions in categories.items():
        for ext in extensions:
            norm = _normalize_extension(ext)
            if norm and norm not in lookup:
                lookup[norm] = category
    return lookup


def format_date_folder(timestamp: datetime, date_format: str = "year-month") -> str:
    """Format a datetime into a relative folder string using a preset or strftime pattern."""
    pattern = DATE_FORMAT_PRESETS.get(date_format, date_format)
    return timestamp.strftime(pattern)


def _compute_target_dir(
    dest_root: Path,
    category: str,
    date_folder: str,
    layout: str,
) -> Path:
    date_parts = [part for part in date_folder.replace("\\", "/").split("/") if part and part != "."]

    if layout == "type-date":
        return dest_root.joinpath(category, *date_parts)
    if layout == "date-type":
        return dest_root.joinpath(*date_parts, category)
    if layout == "type-only":
        return dest_root / category
    if layout == "date-only":
        return dest_root.joinpath(*date_parts)
    raise ValueError(f"Unsupported layout {layout!r}. Expected one of: {', '.join(LAYOUTS)}")


def classify_file(
    scanned_file: ScannedFile,
    dest_root: str | Path,
    *,
    categories: Mapping[str, Sequence[str]] | None = None,
    extension_lookup: Mapping[str, str] | None = None,
    date_format: str = "year-month",
    layout: str = "type-date",
    default_category: str = "Others",
    date_source: str = "created",
) -> ClassifiedFile:
    """Classify a single :class:`ScannedFile` into a category and date-based folder."""
    if date_source not in ("created", "modified"):
        raise ValueError("date_source must be 'created' or 'modified'")

    lookup = (
        extension_lookup
        if extension_lookup is not None
        else build_extension_lookup(categories if categories is not None else DEFAULT_CATEGORIES)
    )

    eff_ext = get_effective_extension(scanned_file.name)
    category = lookup.get(eff_ext) or lookup.get(scanned_file.extension) or default_category

    timestamp = scanned_file.created_at if date_source == "created" else scanned_file.modified_at
    date_folder = format_date_folder(timestamp, date_format)

    dest_path = Path(dest_root).expanduser().resolve()
    target_dir = _compute_target_dir(dest_path, category, date_folder, layout)
    target_path = target_dir / scanned_file.name

    return ClassifiedFile(
        scanned=scanned_file,
        category=category,
        effective_extension=eff_ext,
        date_folder=date_folder,
        target_dir=target_dir,
        target_path=target_path,
    )


def classify_files(
    scanned_files: Sequence[ScannedFile],
    dest_root: str | Path,
    *,
    categories: Mapping[str, Sequence[str]] | None = None,
    date_format: str = "year-month",
    layout: str = "type-date",
    default_category: str = "Others",
    date_source: str = "created",
) -> list[ClassifiedFile]:
    """Classify a sequence of :class:`ScannedFile` objects efficiently."""
    lookup = build_extension_lookup(categories if categories is not None else DEFAULT_CATEGORIES)
    return [
        classify_file(
            item,
            dest_root,
            extension_lookup=lookup,
            date_format=date_format,
            layout=layout,
            default_category=default_category,
            date_source=date_source,
        )
        for item in scanned_files
    ]
