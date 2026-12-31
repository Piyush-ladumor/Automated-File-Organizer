# Automated File Organizer

A Python command-line tool that automatically organizes files into folders by file type and creation date. It combines directory scanning and classification with duplicate detection, verified backups, file restoration, activity logging, and summary reports.

Developed collaboratively by two interns as an internship project.

## Features

| Feature | Description |
| --- | --- |
| Directory scanning | Recursively scans the source folder and collects file metadata. |
| File classification | Categorizes files using their extensions, including compound extensions such as `.tar.gz`. |
| Date-based organization | Organizes files into category and year-month folders. Uses the creation timestamp where supported and an available fallback timestamp otherwise. |
| Organization preview | Shows planned file moves and asks for confirmation before changing files. |
| Filename conflict handling | Automatically renames conflicting files to avoid overwriting existing files. |
| Duplicate detection | Uses SHA-256 hashes to identify files with matching contents, regardless of filename. Duplicates are reported, not deleted. |
| Backup and verification | Creates timestamped full backups and verifies copied file contents before organization. |
| File restoration | Restores missing files from a selected backup while skipping existing files. |
| Activity logging | Records operations, warnings, and errors in a log file. |
| Summary reports | Generates CSV reports with operation statistics and JSON manifests of completed organization actions. |

## Technologies Used

- **Python 3.10 or later** — application development
- **pathlib, os and stat** — file and directory management
- **shutil** — file copying, moving, backup and restoration
- **hashlib** — SHA-256 duplicate detection and backup verification
- **datetime** — date-based classification and timestamped output files
- **logging** — activity and error logging
- **csv and json** — reports and organization manifests
- **dataclasses** — structured file metadata and operation results
- **Git and GitHub** — version control and remote team collaboration

The project uses Python's standard library; no third-party packages are required.

## Project Structure

```text
Automated-File-Organizer/
├── main.py                 # Integrated command-line application
├── scanner.py              # Directory scanning and file metadata
├── classifier.py           # File type and date classification
├── organizer.py            # Organization planning and execution
├── duplicate_detector.py   # SHA-256 duplicate detection
├── backup.py               # Verified full backups
├── restore.py              # Restoration from backups
├── activity_logger.py      # Logging configuration
├── summary_report.py       # CSV report generation
├── README.md
├── .gitignore
├── source_files/           # Input files (created at runtime)
├── organized_files/        # Organized output (created at runtime)
├── backups/                # Timestamped backups (created at runtime)
├── logs/                   # Activity logs (created at runtime)
└── reports/                # CSV summaries and JSON manifests
```

Runtime folders are generated locally and are intended to be excluded from Git tracking, so personal files, backups and logs are not uploaded to the repository.

## Getting Started

### 1. Prerequisites

Install:

- [Python](https://www.python.org/downloads/) (version 3.10 or later)
- [Git](https://git-scm.com/downloads), to clone or update the repository
- [Visual Studio Code](https://code.visualstudio.com/) (optional)

Check that Python and Git are available:

```bash
python --version
git --version
```

### 2. Clone the repository

On the GitHub repository page, select **Code → HTTPS** and copy the repository URL. In a terminal, run:

```bash
git clone <repository-url>
cd Automated-File-Organizer
```

Replace `<repository-url>` with the actual copied URL. If the repository is private, sign in using an account with collaborator access.

If you have already cloned the project, update your local main branch instead:

```bash
git switch main
git pull --ff-only origin main
```

### 3. Run the application

From the project root, execute:

```bash
python main.py
```

On systems where Python 3 is invoked as `python3`, use `python3 main.py` instead. On Windows, `py main.py` may also be available.

The program automatically creates the required source, output, backup, log and report folders.

### 4. Prepare input files

Place copies of your sample files inside the generated `source_files/` folder. You may include documents, images, spreadsheets, videos, archives and nested subfolders.

Use nonessential test files first. Automatic organization moves files from the source folder to the organized folder.

## Application Menu

```text
===== AUTOMATED FILE ORGANIZER =====
1. Automatically Organize Files
2. Detect Duplicate Files
3. Create Backup
4. Restore Files
5. Generate Summary Report
6. Exit
```

| Option | Action |
| --- | --- |
| **1. Automatically Organize Files** | Preview planned moves, ask for confirmation, create and verify a backup, detect duplicates, organize eligible files, log results and generate a summary report. |
| **2. Detect Duplicate Files** | Scan source files and report matching SHA-256 hashes. |
| **3. Create Backup** | Create a verified, timestamped full backup of source files. |
| **4. Restore Files** | Select a completed backup and restore missing files after confirmation. |
| **5. Generate Summary Report** | Export the most recent operation statistics from the current application session to CSV. |
| **6. Exit** | Close the application. |

## How It Works

```mermaid
flowchart TD
    A[Start application] --> B[Scan source directory]
    B --> C[Classify files by type and date]
    C --> D[Preview planned file moves]
    D --> E{User confirms?}
    E -- No --> F[Cancel without moving files]
    E -- Yes --> G[Create and verify full backup]
    G --> H{Backup verified?}
    H -- No --> I[Stop and record error]
    H -- Yes --> J[Detect duplicates]
    J --> K[Verify planned sources and destinations]
    K --> L[Execute organization plan]
    L --> M[Write activity log and organization manifest]
    M --> N[Generate CSV summary report]
```

## Supported File Categories

| Category | Example extensions |
| --- | --- |
| Images | `.jpg`, `.png`, `.jpeg`, `.gif`, `.webp` |
| Documents | `.pdf`, `.docx`, `.txt`, `.md` |
| Spreadsheets | `.xlsx`, `.csv`, `.ods` |
| Presentations | `.pptx`, `.odp` |
| Videos | `.mp4`, `.mkv`, `.avi` |
| Audio | `.mp3`, `.wav`, `.flac` |
| Archives | `.zip`, `.rar`, `.tar.gz` |
| Code | `.py`, `.js`, `.html`, `.java` |
| Data | `.json`, `.xml`, `.db` |
| Other supported categories | Executables, Fonts and Design |
| Others | Unrecognized extensions |

## Example Output

Given the following input files:

```text
source_files/
├── notes.txt
├── notes_copy.txt
├── report.pdf
├── photo.jpg
└── data.csv
```

If all files have the same relevant date in December 2026, the organized output may look like:

```text
organized_files/
├── Documents/
│   └── 2026-12/
│       ├── notes.txt
│       ├── notes_copy.txt
│       └── report.pdf
├── Images/
│   └── 2026-12/
│       └── photo.jpg
└── Spreadsheets/
    └── 2026-12/
        └── data.csv
```

If `notes.txt` and `notes_copy.txt` have identical contents, a successful run would report one duplicate. Both files are retained.

### Sample Summary Report

The following is illustrative, not a recorded test result.

| Activity | Value |
| --- | ---: |
| Files scanned | 5 |
| Duplicates identified | 1 |
| Unique file contents | 4 |
| Files backed up | 5 |
| Files organized | 5 |
| Failed file moves | 0 |

The application saves the actual CSV report in `reports/`, along with a JSON manifest recording the completed moves.

## Team Contributions

| Intern | Responsibilities | Modules |
| --- | --- | --- |
| **Intern 1** | Directory scanning, classification, date-based organization, conflict handling and organization planning | `scanner.py`, `classifier.py`, `organizer.py` |
| **Intern 2** | Duplicate detection, verified backup, restoration, activity logging and summary reporting | `duplicate_detector.py`, `backup.py`, `restore.py`, `activity_logger.py`, `summary_report.py` |
| **Both interns** | Integration, code review, GitHub collaboration, testing and documentation | `main.py`, `README.md`, integrated repository |

The interns collaborated remotely using separate Git branches and pull requests to combine their modules into the shared application.

## Testing Checklist

Use sample files to verify the following cases.

| Test case | Expected result |
| --- | --- |
| Empty source folder | No files are moved; appropriate message is displayed. |
| Different file types | Files are placed into the correct category and date folders. |
| Files with identical contents | Duplicate files are reported. |
| Matching names with different contents | Files are not treated as duplicates based on the name alone. |
| Filename collision during organization | A unique destination filename is generated. |
| Cancel organization | No planned files are moved. |
| Backup failure | Organization stops before file moves begin. |
| Successful backup | Copied file contents match the originals. |
| Restore a missing file | The file is recovered to its original relative path. |
| Restore an existing file | The existing file is skipped, not overwritten. |
| Generate summary report | A CSV report is created in the reports folder. |

## Safety and Current Limitations

- The application operates on its own local `source_files/` directory.
- Organization skips hidden files and symbolic links by default. Backup and duplicate-scan totals may therefore differ from organization totals.
- Backups are full snapshots; unchanged files can be copied again on a later backup run.
- Backup creation must succeed before planned moves are executed.
- Restoration recovers missing files into the source folder without removing organized copies. It is not a complete undo of all organization operations.
- Summary statistics are kept in memory for the current application session; the CSV report persists after the program exits.
- Original creation timestamps are not available on every filesystem. The scanner uses an available fallback when necessary.
- The tool is designed for ordinary local files in a stable folder; avoid changing source files or destination paths during organization.
- Empty subdirectories are not guaranteed to be preserved in backups.

## Future Enhancements

- Incremental backups to reduce repeated storage usage
- A graphical user interface (GUI)
- Optional duplicate quarantine with user confirmation
- Scheduled folder organization
- Persistent activity statistics and interactive reports

## Conclusion

The Automated File Organizer demonstrates practical Python file handling, content-based duplicate detection, verified backups, modular programming and software integration. It reduces manual file organization work while providing visibility and recovery options through activity logs, reports and backup restoration.
