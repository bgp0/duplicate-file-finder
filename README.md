# duplicate-file-finder

A small, dependency-free Python CLI that finds duplicate files in a directory tree — safely. It reports duplicate groups and how much space they waste, and it **never deletes anything**.

## Overview

Downloads folders, photo backups and project archives quietly accumulate copies of the same file under different names. `duplicate-file-finder` scans a directory recursively, identifies files with identical content, and reports each duplicate group with its SHA-256 hash, per-file size and wasted space, so you can decide what to clean up yourself.

It is built with the Python standard library only (Python 3.10+) — no installation, no dependencies, nothing to configure.

## Features

- **Recursive scan** of any directory tree.
- **Two-stage detection:** files are grouped by size first, then confirmed with a SHA-256 hash, so unique-sized files are never read from disk.
- **Chunked hashing** (64 KiB blocks) — large files are hashed without loading them into memory.
- **Wasted-space report** per group and in total, sorted by biggest waste first.
- **`--min-size BYTES`** to ignore small files (e.g. skip anything under 1 MB).
- **`--json`** machine-readable output for scripting.
- **`--delete-dry-run`** lists the extra copies that *would* be removed — it deletes nothing, ever.
- **Safe by default:** symlinks are ignored (never followed), unreadable files are skipped gracefully instead of crashing the scan.
- Clear exit codes: `0` for a successful scan, `2` for usage errors such as a missing directory.

## How it works

1. **Walk** the directory recursively, collecting regular files (symlinks skipped) and their sizes, applying the `--min-size` filter.
2. **Group by size.** Two files can only be duplicates if they are exactly the same size, so any file with a unique size is discarded without being opened.
3. **Hash the survivors.** Files that share a size are hashed with SHA-256, read in 64 KiB chunks. Files are then grouped by digest; a group of two or more is a set of true duplicates (same size *and* same content — same-size files with different content correctly land in different groups).
4. **Report** each group with `wasted = size × (copies − 1)`, sorted by wasted space descending.

**Complexity:** the walk and size grouping are O(n) in the number of files. Hashing costs O(total bytes of size-colliding files) only — in a typical tree most files have unique sizes, so most file content is never read. Memory use is O(n) for paths/sizes plus one 64 KiB buffer.

## Project structure

```
duplicate-file-finder/
├── duplicate_finder.py            # the CLI (single file, stdlib only)
├── sample_data/
│   ├── notes.txt                  # duplicate of subfolder/notes-copy.txt
│   ├── subfolder/notes-copy.txt
│   ├── report.md                  # duplicate of report-backup.md
│   ├── report-backup.md
│   └── unique.txt                 # no duplicate
├── tests/
│   └── test_duplicate_finder.py   # unittest suite (9 tests)
├── README.md
└── LICENSE
```

## Installation

None needed beyond Python 3.10+:

```bash
git clone https://github.com/bgp0/duplicate-file-finder.git
cd duplicate-file-finder
python3 duplicate_finder.py --help
```

## Usage

### Scan the bundled sample data

```bash
python3 duplicate_finder.py sample_data
```

Real output:

```
Scanned: sample_data
Found 2 duplicate group(s), 4 file(s), 297 B wasted.

Group 1: 2 copies, 154 B each, 154 B wasted
  SHA-256: 38a492eb38e2418d7966853af0052264244f18cd89338245e7e343366d5675be
  - sample_data/report-backup.md
  - sample_data/report.md

Group 2: 2 copies, 143 B each, 143 B wasted
  SHA-256: 1aa08a74340637cbf1c3d2339144bfc8e837a674f3dd117282edbf82061745dd
  - sample_data/notes.txt
  - sample_data/subfolder/notes-copy.txt
```

### Preview what a cleanup would remove (dry run)

```bash
python3 duplicate_finder.py sample_data --delete-dry-run
```

Appends this to the report above (the first copy in each group is kept; nothing is deleted):

```
Dry run — the following files WOULD be removed (nothing deleted):
  - sample_data/report.md
  - sample_data/subfolder/notes-copy.txt
```

### JSON output for scripts

```bash
python3 duplicate_finder.py sample_data --json
```

```json
{
  "root": "sample_data",
  "duplicate_groups": 2,
  "total_wasted_bytes": 297,
  "groups": [
    {
      "sha256": "38a492eb38e2418d7966853af0052264244f18cd89338245e7e343366d5675be",
      "size_bytes": 154,
      "files": [
        "sample_data/report-backup.md",
        "sample_data/report.md"
      ],
      "wasted_bytes": 154
    },
    {
      "sha256": "1aa08a74340637cbf1c3d2339144bfc8e837a674f3dd117282edbf82061745dd",
      "size_bytes": 143,
      "files": [
        "sample_data/notes.txt",
        "sample_data/subfolder/notes-copy.txt"
      ],
      "wasted_bytes": 143
    }
  ]
}
```

### Ignore small files

```bash
# Only consider files of at least 1 MB
python3 duplicate_finder.py ~/Downloads --min-size 1048576
```

## Options

| Option | Description |
|---|---|
| `directory` | Directory to scan recursively (default: current directory) |
| `--min-size BYTES` | Ignore files smaller than `BYTES` (default: `0`) |
| `--json` | Print results as JSON instead of text |
| `--delete-dry-run` | List extra copies that would be removed; deletes nothing |
| `-h`, `--help` | Show help and exit |

Exit codes: `0` = scan completed (whether or not duplicates were found), `2` = usage error (e.g. the path is not a directory, or `--min-size` is negative).

## Safety

This tool is **read-only**. There is no delete flag — `--delete-dry-run` only prints a list. Symlinks are never followed, so a scan cannot wander outside the directory you pointed it at, and files that cannot be read are skipped rather than aborting the run. Review the report and remove files yourself with your usual tools.

## Running the tests

```bash
python3 -m unittest discover -s tests -v
```

The suite (9 tests) covers recursive duplicate detection, unique files, same-size/different-content files, the `--min-size` filter, JSON structure, dry-run listing (and that it deletes nothing), empty directories, missing-directory exit code, and symlink handling.

## Roadmap

- `--exclude` glob patterns for directories such as `.git` or `node_modules`
- Optional partial-hash pre-filter for very large same-size files
- Hard-link awareness (report hard-linked copies separately from true duplicates)
- `--format csv` output

## License

MIT — see [LICENSE](LICENSE).
