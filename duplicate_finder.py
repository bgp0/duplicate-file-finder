#!/usr/bin/env python3
"""duplicate-file-finder — find duplicate files by size, then SHA-256 hash.

Stdlib only, Python 3.10+. This tool NEVER deletes anything: the
``--delete-dry-run`` flag only lists the files that *would* be removed
(every copy after the first in each duplicate group).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from collections import defaultdict
from dataclasses import asdict, dataclass
from pathlib import Path

CHUNK_SIZE = 65_536  # 64 KiB


@dataclass
class DuplicateGroup:
    """A set of files with identical content."""

    sha256: str
    size_bytes: int
    files: list[str]

    @property
    def wasted_bytes(self) -> int:
        """Bytes recoverable by keeping one copy and removing the rest."""
        return self.size_bytes * (len(self.files) - 1)


def hash_file(path: Path) -> str | None:
    """Return the SHA-256 hex digest of *path*, or None if unreadable."""
    digest = hashlib.sha256()
    try:
        with path.open("rb") as handle:
            while chunk := handle.read(CHUNK_SIZE):
                digest.update(chunk)
    except OSError:
        return None
    return digest.hexdigest()


def iter_files(root: Path, min_size: int = 0):
    """Yield regular files under *root* (recursively), size >= *min_size*.

    Symlinks (to files or directories) are ignored, and entries that
    cannot be stat'ed are skipped silently.
    """
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        # Do not descend into symlinked directories.
        dirnames[:] = [
            d for d in dirnames if not (Path(dirpath) / d).is_symlink()
        ]
        for name in filenames:
            path = Path(dirpath) / name
            if path.is_symlink() or not path.is_file():
                continue
            try:
                size = path.stat().st_size
            except OSError:
                continue
            if size >= min_size:
                yield path, size


def find_duplicates(root: Path, min_size: int = 0) -> list[DuplicateGroup]:
    """Return duplicate groups under *root*, largest wasted space first.

    Strategy: group candidates by file size first (cheap), then hash only
    files that share a size with at least one other file.
    """
    by_size: dict[int, list[Path]] = defaultdict(list)
    for path, size in iter_files(root, min_size=min_size):
        by_size[size].append(path)

    groups: list[DuplicateGroup] = []
    for size, paths in by_size.items():
        if len(paths) < 2:
            continue  # unique size => cannot have a duplicate
        by_hash: dict[str, list[Path]] = defaultdict(list)
        for path in paths:
            digest = hash_file(path)
            if digest is not None:  # unreadable files are skipped
                by_hash[digest].append(path)
        for digest, dupes in by_hash.items():
            if len(dupes) >= 2:
                groups.append(
                    DuplicateGroup(
                        sha256=digest,
                        size_bytes=size,
                        files=sorted(str(p) for p in dupes),
                    )
                )
    groups.sort(key=lambda g: g.wasted_bytes, reverse=True)
    return groups


def human_size(num_bytes: int) -> str:
    """Format a byte count as e.g. ``1.5 KiB``."""
    value = float(num_bytes)
    for unit in ("B", "KiB", "MiB", "GiB", "TiB"):
        if value < 1024 or unit == "TiB":
            return f"{value:.0f} {unit}" if unit == "B" else f"{value:.1f} {unit}"
        value /= 1024
    return f"{value:.1f} TiB"  # pragma: no cover


def format_text(groups: list[DuplicateGroup], root: Path) -> str:
    lines = [f"Scanned: {root}"]
    if not groups:
        lines.append("No duplicate files found.")
        return "\n".join(lines)
    total_wasted = sum(g.wasted_bytes for g in groups)
    total_files = sum(len(g.files) for g in groups)
    lines.append(
        f"Found {len(groups)} duplicate group(s), {total_files} file(s), "
        f"{human_size(total_wasted)} wasted."
    )
    for i, group in enumerate(groups, start=1):
        lines.append("")
        lines.append(
            f"Group {i}: {len(group.files)} copies, "
            f"{human_size(group.size_bytes)} each, "
            f"{human_size(group.wasted_bytes)} wasted"
        )
        lines.append(f"  SHA-256: {group.sha256}")
        for path in group.files:
            lines.append(f"  - {path}")
    return "\n".join(lines)


def format_json(groups: list[DuplicateGroup], root: Path) -> str:
    payload = {
        "root": str(root),
        "duplicate_groups": len(groups),
        "total_wasted_bytes": sum(g.wasted_bytes for g in groups),
        "groups": [
            {**asdict(g), "wasted_bytes": g.wasted_bytes} for g in groups
        ],
    }
    return json.dumps(payload, indent=2)


def format_dry_run(groups: list[DuplicateGroup]) -> str:
    """List files that WOULD be removed (all but the first copy). Never deletes."""
    extras = [path for g in groups for path in g.files[1:]]
    lines = ["Dry run — the following files WOULD be removed (nothing deleted):"]
    if not extras:
        lines.append("  (none)")
    for path in extras:
        lines.append(f"  - {path}")
    return "\n".join(lines)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="duplicate_finder.py",
        description=(
            "Find duplicate files in a directory by grouping on file size, "
            "then confirming with a SHA-256 hash. Never deletes anything."
        ),
    )
    parser.add_argument(
        "directory",
        nargs="?",
        default=".",
        help="directory to scan recursively (default: current directory)",
    )
    parser.add_argument(
        "--min-size",
        type=int,
        default=0,
        metavar="BYTES",
        help="ignore files smaller than BYTES (default: 0)",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="print results as JSON instead of text",
    )
    parser.add_argument(
        "--delete-dry-run",
        action="store_true",
        help="list files that WOULD be removed (extra copies); deletes nothing",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    root = Path(args.directory)
    if not root.is_dir():
        print(f"error: not a directory: {root}", file=sys.stderr)
        return 2
    if args.min_size < 0:
        print("error: --min-size must be >= 0", file=sys.stderr)
        return 2

    groups = find_duplicates(root, min_size=args.min_size)

    if args.json:
        print(format_json(groups, root))
    else:
        print(format_text(groups, root))
    if args.delete_dry_run:
        print()
        print(format_dry_run(groups))

    # Exit 0 = scan succeeded (duplicates or not); 2 = usage error above.
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
