"""Integrated Automated File Organizer.

Run this file from the root of the shared project after correcting the three
relative imports in classifier.py and organizer.py (see integration guide).
Only the project's local source_files folder is organized.
"""

import logging
from datetime import datetime
from pathlib import Path

# Intern 1: scanning, classification, and organization
from organizer import organize_directory, execute_plan

# Intern 2: duplicate detection, backup, restoration, logs, and reports
from duplicate_detector import get_files, calculate_hash, find_duplicates
from backup import create_backup
from restore import restore_backup
from activity_logger import setup_logger
from summary_report import generate_report


BASE = Path(__file__).resolve().parent
SOURCE = BASE / "source_files"
DESTINATION = BASE / "organized_files"
BACKUP = BASE / "backups"
LOGS = BASE / "logs"
REPORTS = BASE / "reports"


def new_statistics():
    """Store the results of the latest operation of each type."""
    return {
        "Files scanned for duplicates (last scan)": 0,
        "Duplicate files (last scan)": 0,
        "Unique file contents (last scan)": 0,
        "Files backed up (last backup)": 0,
        "Files eligible for organization (last plan)": 0,
        "Files organized (last successful plan execution)": 0,
        "Planned files skipped (last successful plan execution)": 0,
        "Failed file moves (last successful plan execution)": 0,
        "Files restored (last restore)": 0,
        "Files skipped during restoration (last restore)": 0,
        "Failed operations (this session)": 0,
    }


def detect_duplicates(stats):
    """Run Intern 2's duplicate detector and record the result."""
    total, duplicates = find_duplicates(SOURCE)

    stats["Files scanned for duplicates (last scan)"] = total
    stats["Duplicate files (last scan)"] = len(duplicates)
    stats["Unique file contents (last scan)"] = total - len(duplicates)

    print("\nFiles scanned:", total)
    for original, duplicate in duplicates:
        print(f"Duplicate: {duplicate.relative_to(SOURCE)}")
        print(f"Matches:   {original.relative_to(SOURCE)}")
    print("Total duplicates:", len(duplicates))
    print("Duplicates are reported, not deleted.")

    return total, duplicates


def make_backup(stats):
    """Create a verified full backup before files can be moved."""
    if not get_files(SOURCE):
        print("The source folder has no files to back up.")
        return None

    path, count = create_backup(SOURCE, BACKUP)
    path = Path(path)
    stats["Files backed up (last backup)"] = count

    print("\nBackup completed:", count, "files")
    print("Backup location:", path)
    return path


def auto_organize(stats):
    """Preview, back up, verify and execute Intern 1's organization plan."""
    # A dry run scans and classifies files without moving anything.
    preview = organize_directory(
        SOURCE,
        DESTINATION,
        recursive=True,
        include_hidden=False,
        follow_symlinks=False,
        date_format="year-month-flat",
        layout="type-date",
        date_source="created",
        mode="move",
        on_conflict="rename",
        dry_run=True,
        save_manifest=False,
        remove_empty_dirs=False,
    )

    scan = preview.scan_result
    if scan is None:
        raise RuntimeError("The organizer did not return a scan result.")

    stats["Files eligible for organization (last plan)"] = len(scan.files)

    if scan.errors:
        for path, message in scan.errors:
            logging.error("Scanning error: %s: %s", path, message)
        raise RuntimeError("Scanning failed. No files have been moved.")

    if not preview.planned_count:
        print("No files are eligible for organization.")
        return

    print("\nFiles eligible for organization:", len(scan.files))
    print("Planned moves:", preview.planned_count)

    for action in preview.actions:
        if action.status == "planned":
            print(f"  {action.source.relative_to(SOURCE)} -> "
                  f"{action.destination.relative_to(DESTINATION)}")

    if input("\nCreate backup and organize these files? (y/n): ").strip().lower() != "y":
        print("Organization cancelled. No files have been moved.")
        logging.info("Organization cancelled by user")
        return

    # Intern 2 always creates a verified backup first.
    backup_path = make_backup(stats)
    if backup_path is None:
        raise RuntimeError("No backup created; organization cancelled.")

    detect_duplicates(stats)

    # Confirm every planned source still matches its backup and that no
    # new destination conflict has appeared since the preview.
    for action in preview.actions:
        if action.status != "planned":
            continue

        original = action.source
        copied = backup_path / original.relative_to(SOURCE)

        if (
            not original.is_file()
            or original.is_symlink()
            or not copied.is_file()
            or calculate_hash(original) != calculate_hash(copied)
        ):
            raise RuntimeError(f"Backup missing or file changed: {original}")

        target = action.destination
        if (
            target.exists()
            or target.is_symlink()
            or not target.resolve().is_relative_to(DESTINATION.resolve())
        ):
            raise RuntimeError(f"Destination changed since preview: {target}")

    # Save a separate organization manifest for each completed run.
    stamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S_%f")
    manifest = REPORTS / f"organization_{stamp}.json"

    # Intern 1 executes the exact plan that was previewed.
    result = execute_plan(
        preview.actions,
        DESTINATION,
        dry_run=False,
        save_manifest=True,
        manifest_path=manifest,
        remove_empty_dirs=False,
    )

    stats["Files organized (last successful plan execution)"] = result.completed_count
    stats["Planned files skipped (last successful plan execution)"] = result.skipped_count
    stats["Failed file moves (last successful plan execution)"] = result.error_count

    for key in list(stats):
        if key.startswith("Organized category: "):
            del stats[key]
    for category, count in result.by_category.items():
        stats[f"Organized category: {category}"] = count

    for action in result.actions:
        if action.status == "completed":
            logging.info("Organized: %s -> %s", action.source, action.destination)
        elif action.status == "skipped":
            logging.warning("Organization skipped: %s: %s", action.source, action.reason)
        elif action.status == "error":
            logging.error("Organization failed: %s: %s", action.source, action.reason)

    print("\nFiles organized:", result.completed_count)
    print("Files skipped:", result.skipped_count)
    print("Failed moves:", result.error_count)
    if result.manifest_path:
        print("Organization manifest:", result.manifest_path)

    report = generate_report(stats, REPORTS)
    print("Summary report:", report)

    if result.error_count:
        logging.warning("Organization finished with %s failed moves", result.error_count)
    else:
        logging.info("Organization completed successfully")


def restore_files(stats):
    """Restore missing files from a backup selected by the user."""
    available = sorted(
        (
            path for path in BACKUP.glob("backup_*")
            if path.is_dir() and not path.is_symlink()
        ),
        reverse=True,
    )

    if not available:
        print("No completed backups found.")
        return

    print("\nAvailable backups:")
    for index, path in enumerate(available, 1):
        print(f"{index}. {path.name}")

    selected = input("Select backup number (or press Enter to cancel): ").strip()
    if not selected:
        print("Restoration cancelled.")
        return
    if not selected.isdigit() or not 1 <= int(selected) <= len(available):
        print("Invalid backup number.")
        return

    path = available[int(selected) - 1]
    print("Selected backup:", path.name)
    if input("Restore missing files? (y/n): ").strip().lower() != "y":
        print("Restoration cancelled.")
        return

    restored, skipped = restore_backup(path, SOURCE)

    stats["Files restored (last restore)"] = restored
    stats["Files skipped during restoration (last restore)"] = skipped

    print("Files restored:", restored)
    print("Existing files skipped:", skipped)
    print("Organized copies have not been deleted.")


def main():
    for folder in (SOURCE, DESTINATION, BACKUP, LOGS, REPORTS):
        folder.mkdir(exist_ok=True)
        # This example uses separate, ordinary project directories.
        if folder.is_symlink() or folder.resolve() != folder:
            raise RuntimeError(f"Use a normal local project folder: {folder}")

    setup_logger(LOGS)
    logging.info("Integrated Automated File Organizer started")
    stats = new_statistics()

    print("Source folder:", SOURCE)
    print("Organized folder:", DESTINATION)

    while True:
        print("\n===== AUTOMATED FILE ORGANIZER =====")
        print("1. Automatically Organize Files")
        print("2. Detect Duplicate Files")
        print("3. Create Backup")
        print("4. Restore Files")
        print("5. Generate Summary Report")
        print("6. Exit")

        choice = input("Enter your choice: ").strip()

        try:
            if choice == "1":
                auto_organize(stats)
            elif choice == "2":
                detect_duplicates(stats)
            elif choice == "3":
                make_backup(stats)
            elif choice == "4":
                restore_files(stats)
            elif choice == "5":
                report = generate_report(stats, REPORTS)
                print("Summary report:", report)
            elif choice == "6":
                logging.info("Application closed")
                print("Thank you!")
                break
            else:
                print("Invalid choice. Try again.")
        except Exception as error:
            stats["Failed operations (this session)"] += 1
            logging.exception("Operation failed")
            print("Error:", error)
            print("Check logs/activity.log for details.")

    return 0


if __name__ == "__main__":
    main()
