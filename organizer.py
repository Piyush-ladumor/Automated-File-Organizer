"""Automatic file organization, conflict handling, manifest logging, and undo."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime
import json
import os
from pathlib import Path
import shutil
from typing import Collection, Mapping, Sequence

from .classifier import ClassifiedFile, classify_files, get_effective_extension
from .scanner import ScanResult, scan_directory

DEFAULT_MANIFEST_NAME = ".organizer_manifest.json"
CONFLICT_POLICIES: tuple[str, ...] = ("rename", "skip", "overwrite")
OPERATION_MODES: tuple[str, ...] = ("move", "copy")


@dataclass
class OrganizationAction:
    """Represents a single planned or executed file organization action."""

    source: Path
    destination: Path
    category: str
    date_folder: str
    operation: str  # "move" | "copy" | "skip"
    status: str = "planned"  # "planned" | "completed" | "skipped" | "error"
    reason: str = ""
    size_bytes: int = 0


@dataclass
class OrganizationResult:
    """Summary and detailed actions produced by an organize or undo run."""

    dest_root: Path
    actions: list[OrganizationAction] = field(default_factory=list)
    dry_run: bool = False
    manifest_path: Path | None = None
    scan_result: ScanResult | None = None
    removed_empty_dirs: list[Path] = field(default_factory=list)

    @property
    def completed_count(self) -> int:
        return sum(1 for a in self.actions if a.status == "completed")

    @property
    def planned_count(self) -> int:
        return sum(1 for a in self.actions if a.status == "planned")

    @property
    def skipped_count(self) -> int:
        return sum(1 for a in self.actions if a.status == "skipped")

    @property
    def error_count(self) -> int:
        return sum(1 for a in self.actions if a.status == "error")

    @property
    def total_bytes(self) -> int:
        return sum(a.size_bytes for a in self.actions if a.status in ("completed", "planned"))

    @property
    def by_category(self) -> dict[str, int]:
        counts = Counter(
            a.category for a in self.actions if a.status in ("completed", "planned")
        )
        return dict(counts.most_common())

    @property
    def by_date(self) -> dict[str, int]:
        counts = Counter(
            a.date_folder for a in self.actions if a.status in ("completed", "planned")
        )
        return dict(sorted(counts.items()))


def _norm_key(path: Path) -> str:
    return os.path.normcase(os.path.abspath(str(path.resolve(strict=False))))


def _split_stem_and_ext(filename: str) -> tuple[str, str]:
    ext = get_effective_extension(filename)
    if ext and filename.lower().endswith(ext):
        return filename[: -len(ext)], filename[-len(ext) :]
    return filename, ""


def _unique_destination(dest: Path, reserved: set[str]) -> Path:
    stem, ext = _split_stem_and_ext(dest.name)
    counter = 1
    while True:
        candidate = dest.with_name(f"{stem} ({counter}){ext}")
        key = _norm_key(candidate)
        if key not in reserved and not candidate.exists():
            return candidate
        counter += 1


def build_plan(
    classified_files: Sequence[ClassifiedFile],
    *,
    mode: str = "move",
    on_conflict: str = "rename",
) -> list[OrganizationAction]:
    """Build a collision-safe plan of actions from classified files."""
    if mode not in OPERATION_MODES:
        raise ValueError(f"Unsupported mode {mode!r}. Expected one of: {', '.join(OPERATION_MODES)}")
    if on_conflict not in CONFLICT_POLICIES:
        raise ValueError(
            f"Unsupported conflict policy {on_conflict!r}. Expected one of: {', '.join(CONFLICT_POLICIES)}"
        )

    actions: list[OrganizationAction] = []
    reserved: set[str] = set()

    for item in classified_files:
        src = item.scanned.path
        target = item.target_path
        src_key = _norm_key(src)
        target_key = _norm_key(target)

        if src_key == target_key:
            reserved.add(target_key)
            actions.append(
                OrganizationAction(
                    source=src,
                    destination=target,
                    category=item.category,
                    date_folder=item.date_folder,
                    operation="skip",
                    status="skipped",
                    reason="Already in target location",
                    size_bytes=item.scanned.size_bytes,
                )
            )
            continue

        conflict = target_key in reserved or target.exists()
        if conflict:
            if on_conflict == "skip":
                actions.append(
                    OrganizationAction(
                        source=src,
                        destination=target,
                        category=item.category,
                        date_folder=item.date_folder,
                        operation="skip",
                        status="skipped",
                        reason="Destination already exists",
                        size_bytes=item.scanned.size_bytes,
                    )
                )
                continue
            if on_conflict == "rename":
                target = _unique_destination(target, reserved)
                target_key = _norm_key(target)
                reason = "Renamed to avoid collision"
            else:
                reason = "Overwrite existing destination"
        else:
            reason = ""

        reserved.add(target_key)
        actions.append(
            OrganizationAction(
                source=src,
                destination=target,
                category=item.category,
                date_folder=item.date_folder,
                operation=mode,
                status="planned",
                reason=reason,
                size_bytes=item.scanned.size_bytes,
            )
        )

    return actions


def _write_manifest(
    manifest_path: Path,
    dest_root: Path,
    actions: Sequence[OrganizationAction],
) -> None:
    entries = [
        {
            "source": str(a.source),
            "destination": str(a.destination),
            "category": a.category,
            "date_folder": a.date_folder,
            "operation": a.operation,
            "size_bytes": a.size_bytes,
        }
        for a in actions
        if a.status == "completed" and a.operation in ("move", "copy")
    ]
    payload = {
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "dest_root": str(dest_root),
        "actions": entries,
    }
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    with manifest_path.open("w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=2)


def _prune_empty_dirs(root: Path, *, exclude: Collection[Path] = ()) -> list[Path]:
    """Remove empty subdirectories beneath ``root`` (never removing ``root`` itself)."""
    excluded_keys = {_norm_key(p) for p in exclude}
    removed: list[Path] = []
    if not root.exists():
        return removed

    for dirpath, dirnames, filenames in os.walk(root, topdown=False):
        current = Path(dirpath)
        if _norm_key(current) == _norm_key(root):
            continue
        if _norm_key(current) in excluded_keys:
            continue
        try:
            if not any(current.iterdir()):
                current.rmdir()
                removed.append(current)
        except OSError:
            continue
    return removed


def execute_plan(
    actions: Sequence[OrganizationAction],
    dest_root: str | Path,
    *,
    dry_run: bool = False,
    save_manifest: bool = True,
    manifest_path: str | Path | None = None,
    remove_empty_dirs: bool = False,
    cleanup_root: str | Path | None = None,
) -> OrganizationResult:
    """Execute a planned list of :class:`OrganizationAction` items."""
    dest_path = Path(dest_root).expanduser().resolve()
    result = OrganizationResult(dest_root=dest_path, actions=list(actions), dry_run=dry_run)

    if dry_run:
        return result

    for action in result.actions:
        if action.status != "planned" or action.operation == "skip":
            continue
        try:
            action.destination.parent.mkdir(parents=True, exist_ok=True)
            if action.operation == "move":
                shutil.move(str(action.source), str(action.destination))
            elif action.operation == "copy":
                shutil.copy2(str(action.source), str(action.destination))
            else:
                raise ValueError(f"Unknown operation: {action.operation!r}")
            action.status = "completed"
        except OSError as exc:
            action.status = "error"
            action.reason = str(exc)

    if remove_empty_dirs and cleanup_root is not None:
        result.removed_empty_dirs = _prune_empty_dirs(
            Path(cleanup_root).expanduser().resolve(),
            exclude=(dest_path,) if _norm_key(Path(cleanup_root)) != _norm_key(dest_path) else (),
        )

    if save_manifest and result.completed_count > 0:
        resolved_manifest = (
            Path(manifest_path).expanduser().resolve()
            if manifest_path is not None
            else dest_path / DEFAULT_MANIFEST_NAME
        )
        _write_manifest(resolved_manifest, dest_path, result.actions)
        result.manifest_path = resolved_manifest

    return result


def organize_directory(
    source: str | Path,
    dest: str | Path | None = None,
    *,
    recursive: bool = False,
    include_hidden: bool = False,
    follow_symlinks: bool = False,
    exclude_dirs: Collection[str | Path] | None = None,
    exclude_files: Collection[str] | None = None,
    extensions: Collection[str] | None = None,
    min_age_days: float | None = None,
    categories: Mapping[str, Sequence[str]] | None = None,
    date_format: str = "year-month",
    layout: str = "type-date",
    default_category: str = "Others",
    date_source: str = "created",
    mode: str = "move",
    on_conflict: str = "rename",
    dry_run: bool = False,
    save_manifest: bool = True,
    manifest_path: str | Path | None = None,
    remove_empty_dirs: bool = False,
) -> OrganizationResult:
    """Scan, classify, and organize files from ``source`` into ``dest`` (default: in-place)."""
    source_path = Path(source).expanduser().resolve()
    dest_path = Path(dest).expanduser().resolve() if dest is not None else source_path

    # Avoid recursing into a separate destination directory nested inside source.
    effective_exclude_dirs = list(exclude_dirs or ())
    if _norm_key(dest_path) != _norm_key(source_path):
        effective_exclude_dirs.append(dest_path)

    effective_exclude_files = set(exclude_files or ())
    effective_exclude_files.add(DEFAULT_MANIFEST_NAME)
    if manifest_path is not None:
        effective_exclude_files.add(Path(manifest_path).name)

    scan_result = scan_directory(
        source_path,
        recursive=recursive,
        include_hidden=include_hidden,
        follow_symlinks=follow_symlinks,
        exclude_dirs=effective_exclude_dirs,
        exclude_files=effective_exclude_files,
        extensions=extensions,
        min_age_days=min_age_days,
    )

    classified = classify_files(
        scan_result.files,
        dest_path,
        categories=categories,
        date_format=date_format,
        layout=layout,
        default_category=default_category,
        date_source=date_source,
    )

    plan = build_plan(classified, mode=mode, on_conflict=on_conflict)

    result = execute_plan(
        plan,
        dest_path,
        dry_run=dry_run,
        save_manifest=save_manifest,
        manifest_path=manifest_path,
        remove_empty_dirs=remove_empty_dirs,
        cleanup_root=source_path if mode == "move" else None,
    )
    result.scan_result = scan_result
    return result


def undo_organization(
    target: str | Path,
    *,
    dry_run: bool = False,
) -> OrganizationResult:
    """Reverse the last organization run recorded in a manifest JSON file.

    ``target`` may be either the manifest file itself or the destination folder
    containing ``.organizer_manifest.json``.
    """
    target_path = Path(target).expanduser().resolve()
    manifest_file = (
        target_path / DEFAULT_MANIFEST_NAME if target_path.is_dir() else target_path
    )
    if not manifest_file.exists():
        raise FileNotFoundError(f"Manifest file not found: {manifest_file}")

    with manifest_file.open("r", encoding="utf-8") as fh:
        payload = json.load(fh)

    dest_root = Path(payload.get("dest_root", manifest_file.parent)).resolve()
    entries = payload.get("actions", [])

    result = OrganizationResult(dest_root=dest_root, dry_run=dry_run, manifest_path=manifest_file)
    reserved: set[str] = set()

    for entry in reversed(entries):
        original_src = Path(entry["source"])
        moved_dest = Path(entry["destination"])
        operation = entry.get("operation", "move")
        size_bytes = int(entry.get("size_bytes", 0))
        category = entry.get("category", "")
        date_folder = entry.get("date_folder", "")

        if not moved_dest.exists():
            result.actions.append(
                OrganizationAction(
                    source=moved_dest,
                    destination=original_src,
                    category=category,
                    date_folder=date_folder,
                    operation="skip",
                    status="skipped",
                    reason="File no longer exists at organized location",
                    size_bytes=size_bytes,
                )
            )
            continue

        if operation == "copy":
            action = OrganizationAction(
                source=moved_dest,
                destination=moved_dest,
                category=category,
                date_folder=date_folder,
                operation="delete_copy",
                status="planned",
                reason="Remove copy created during organization",
                size_bytes=size_bytes,
            )
            if not dry_run:
                try:
                    moved_dest.unlink()
                    action.status = "completed"
                except OSError as exc:
                    action.status = "error"
                    action.reason = str(exc)
            result.actions.append(action)
            continue

        restore_target = original_src
        reason = ""
        if _norm_key(restore_target) in reserved or restore_target.exists():
            restore_target = _unique_destination(restore_target, reserved)
            reason = "Renamed on restore to avoid collision"
        reserved.add(_norm_key(restore_target))

        action = OrganizationAction(
            source=moved_dest,
            destination=restore_target,
            category=category,
            date_folder=date_folder,
            operation="restore",
            status="planned",
            reason=reason,
            size_bytes=size_bytes,
        )
        if not dry_run:
            try:
                restore_target.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(moved_dest), str(restore_target))
                action.status = "completed"
            except OSError as exc:
                action.status = "error"
                action.reason = str(exc)
        result.actions.append(action)

    if not dry_run:
        result.removed_empty_dirs = _prune_empty_dirs(dest_root, exclude=(manifest_file,))
        if result.error_count == 0:
            try:
                manifest_file.unlink()
            except OSError:
                pass

    return result
