import hashlib
import logging
from pathlib import Path


def get_files(folder):

    folder = Path(folder)

    if not folder.is_dir():
        raise FileNotFoundError(folder)

    return sorted(
        path for path in folder.rglob("*")
        if path.is_file() and not path.is_symlink()
    )


def calculate_hash(path):

    hash_object = hashlib.sha256()

    with open(path, "rb") as file:

        for chunk in iter(lambda: file.read(4096), b""):

            hash_object.update(chunk)

    return hash_object.hexdigest()


def find_duplicates(folder):

    files = get_files(folder)

    seen = {}
    duplicates = []

    for path in files:

        digest = calculate_hash(path)

        if digest in seen:

            duplicates.append((seen[digest], path))

            logging.info(
                "Duplicate: %s matches %s",
                path, seen[digest]
            )

        else:

            seen[digest] = path

    logging.info(
        "Scanned %s files; found %s duplicates",
        len(files), len(duplicates)
    )

    return len(files), duplicates


if __name__ == "__main__":

    from activity_logger import setup_logger

    base = Path(__file__).resolve().parent

    setup_logger(base / "logs")

    total, duplicates = find_duplicates(
        base / "source_files"
    )

    print("Total files:", total)

    for original, duplicate in duplicates:

        print("Original:", original.name)
        print("Duplicate:", duplicate.name)

    print("Total duplicates:", len(duplicates))