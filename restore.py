import logging
import shutil
from pathlib import Path
from duplicate_detector import get_files


def latest_backup(backup_folder):

    folders = sorted(
        path for path in Path(backup_folder).glob("backup_*")
        if path.is_dir() and not path.is_symlink()
    )

    if not folders:

        raise FileNotFoundError(
            "No completed backups found."
        )

    return folders[-1]


def restore_backup(backup_folder, original_folder):

    backup = Path(backup_folder).resolve()

    original = Path(original_folder).resolve()

    if (
        backup == original
        or backup in original.parents
        or original in backup.parents
    ):

        raise ValueError(
            "Backup and original folders must be separate."
        )

    restored = 0
    skipped = 0

    for file in get_files(backup):

        target = original / file.relative_to(backup)

        if target.exists() or target.is_symlink():

            skipped += 1

            logging.info("Skipped existing file: %s", target)

            continue

        target.parent.mkdir(
            parents=True, exist_ok=True
        )

        shutil.copy2(file, target)

        restored += 1

        logging.info("Restored: %s", target)

    return restored, skipped


if __name__ == "__main__":

    from activity_logger import setup_logger

    base = Path(__file__).resolve().parent

    setup_logger(base / "logs")

    backup = latest_backup(base / "backups")

    print("Selected backup:", backup.name)

    if input("Restore missing files? (y/n): ").lower() == "y":

        restored, skipped = restore_backup(
            backup,
            base / "source_files"
        )

        print("Restored:", restored)
        print("Skipped:", skipped)