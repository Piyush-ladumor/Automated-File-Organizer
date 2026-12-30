import logging
from pathlib import Path


def setup_logger(log_folder):

    folder = Path(log_folder)

    folder.mkdir(parents=True, exist_ok=True)

    logging.basicConfig(
        filename=folder / "activity.log",
        level=logging.INFO,
        format="%(asctime)s - %(levelname)s - %(message)s",
        encoding="utf-8"
    )


if __name__ == "__main__":

    base = Path(__file__).resolve().parent

    setup_logger(base / "logs")

    logging.info("Test log entry")

    print("Check logs/activity.log")