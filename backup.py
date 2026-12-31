import logging
import shutil
from datetime import datetime
from pathlib import Path
from duplicate_detector import get_files, calculate_hash


def create_backup(source_folder, backup_folder):

    source = Path(source_folder).resolve()

    backup_root = Path(backup_folder).resolve()

    if source == backup_root or source in backup_root.parents:

        raise ValueError(
            "Backup folder must be outside source folder."
        )

    files = get_files(source)

    backup_root.mkdir(parents=True, exist_ok=True)

    stamp = datetime.now().strftime(
        "%Y-%m-%d_%H-%M-%S_%f"
    )

    temporary = backup_root / f".incomplete_{stamp}"

    destination = backup_root / f"backup_{stamp}"

    temporary.mkdir()

    for file in files:

        target = temporary / file.relative_to(source)

        target.parent.mkdir(
            parents=True, exist_ok=True
        )

        shutil.copy2(file, target)

        if calculate_hash(file) != calculate_hash(target):

            raise IOError(
                f"Backup verification failed: {file}"
            )

        logging.info("Backed up: %s", file)

    temporary.rename(destination)

    logging.info("Backup completed: %s", destination)

    return destination, len(files)


if __name__ == "__main__":

    from activity_logger import setup_logger

    base = Path(__file__).resolve().parent

    setup_logger(base / "logs")

    path, count = create_backup(
        base / "source_files",
        base / "backups"
    )

    print("Backup location:", path)
    print("Files backed up:", count)