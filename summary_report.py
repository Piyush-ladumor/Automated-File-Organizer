import csv
import logging
from datetime import datetime
from pathlib import Path


def generate_report(stats, report_folder):

    folder = Path(report_folder)

    folder.mkdir(parents=True, exist_ok=True)

    stamp = datetime.now().strftime(
        "%Y-%m-%d_%H-%M-%S_%f"
    )

    path = folder / f"summary_{stamp}.csv"

    with open(
        path,
        "w",
        newline="",
        encoding="utf-8"
    ) as file:

        writer = csv.writer(file)

        writer.writerow(["Activity", "Value"])

        writer.writerows(stats.items())

    logging.info("Report generated: %s", path)

    return path


if __name__ == "__main__":

    from activity_logger import setup_logger

    base = Path(__file__).resolve().parent

    setup_logger(base / "logs")

    sample_stats = {
        "Files scanned (sample)": 4,
        "Duplicates (sample)": 1,
        "Files backed up (sample)": 4
    }

    print(
        "Example report:",
        generate_report(sample_stats, base / "reports")
    )