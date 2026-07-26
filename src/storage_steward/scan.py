from __future__ import annotations

import os
import sys
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from storage_steward.utils import human_size, parse_size, rel

DEFAULT_PATH = Path.home() / "Downloads"
DEFAULT_MIN_BYTES = 100 * 1024 * 1024
DEFAULT_TOP = 40

SKIP_DIR_NAMES = {
    ".git",
    ".Trash",
    "Library",
    "node_modules",
    ".npm",
    ".cache",
    ".venv",
    "venv",
    "__pycache__",
}


@dataclass(frozen=True)
class FileRecord:
    path: Path
    size: int
    mtime: float


def should_skip_dir(path: Path, root: Path) -> bool:
    if path.name.startswith(".") and path != root:
        return True
    return path.name in SKIP_DIR_NAMES


def scan_files(root: Path) -> list[FileRecord]:
    records: list[FileRecord] = []
    stack = [root]
    while stack:
        current = stack.pop()
        try:
            with os.scandir(current) as entries:
                for entry in entries:
                    try:
                        if entry.is_dir(follow_symlinks=False):
                            child = Path(entry.path)
                            if should_skip_dir(child, root):
                                continue
                            stack.append(child)
                        elif entry.is_file(follow_symlinks=False):
                            stat = entry.stat(follow_symlinks=False)
                            records.append(FileRecord(Path(entry.path), stat.st_size, stat.st_mtime))
                    except OSError:
                        continue
        except OSError:
            continue
    return records


def run_scan(
    root: Path,
    *,
    min_size: str,
    top: int,
    flagged_only: bool,
    by_folder: bool,
    by_type: bool,
) -> int:
    if not root.is_dir():
        print(f"Path not found: {root}", file=sys.stderr)
        return 1

    try:
        min_bytes = parse_size(min_size)
    except ValueError:
        print(f"Invalid min-size: {min_size}", file=sys.stderr)
        return 1

    print(f"Scanning: {root}")
    print(f"Flag threshold: {human_size(min_bytes).strip()}")

    all_records = scan_files(root)
    if not all_records:
        print("No files found.")
        return 0

    total_bytes = sum(r.size for r in all_records)
    all_records.sort(key=lambda r: r.size, reverse=True)
    flagged = [r for r in all_records if r.size >= min_bytes]
    display = flagged if flagged_only else all_records[:top]

    print(f"Files scanned: {len(all_records):,}")
    print(f"Total size:    {human_size(total_bytes).strip()}")
    print(f"Flagged:       {len(flagged):,} file(s), {human_size(sum(r.size for r in flagged)).strip()}")

    _print_table(display, root, min_bytes, "Largest files")
    if by_folder:
        _print_folder_summary(all_records, root, top)
    if by_type:
        _print_extension_summary(flagged or all_records, min_bytes, min(top, 15))
    if flagged and not flagged_only:
        print(f"\nTip: use --flagged-only to see all {len(flagged)} flagged file(s).")
    return 0


def _print_table(records: list[FileRecord], root: Path, min_bytes: int, title: str) -> None:
    if not records:
        print(f"\n{title}: none found.")
        return
    flagged_total = sum(r.size for r in records if r.size >= min_bytes)
    flagged_count = sum(1 for r in records if r.size >= min_bytes)
    print(f"\n{title} ({len(records)} shown)")
    print("-" * 100)
    print(f"{'SIZE':>10}  {'FLAG':<5}  {'MODIFIED':<12}  PATH")
    print("-" * 100)
    for record in records:
        flag = " !!!" if record.size >= min_bytes else ""
        print(
            f"{human_size(record.size)}  {flag:<5}  "
            f"{datetime.fromtimestamp(record.mtime):%Y-%m-%d}  "
            f"{rel(record.path, root)}"
        )
    print("-" * 100)
    print(
        f"Flagged (>= {human_size(min_bytes).strip()}): "
        f"{flagged_count} file(s), {human_size(flagged_total).strip()} total"
    )


def _print_folder_summary(records: list[FileRecord], root: Path, top: int) -> None:
    folder_sizes: dict[str, int] = defaultdict(int)
    for record in records:
        try:
            rel_path = record.path.relative_to(root)
            folder = str(rel_path.parent) if rel_path.parent != Path(".") else "."
        except ValueError:
            folder = str(record.path.parent)
        folder_sizes[folder] += record.size
    ranked = sorted(folder_sizes.items(), key=lambda kv: kv[1], reverse=True)[:top]
    if not ranked:
        return
    print(f"\nLargest folders by total file size (top {top})")
    print("-" * 70)
    for folder, total in ranked:
        print(f"{human_size(total)}  {folder}")
    print("-" * 70)


def _print_extension_summary(records: list[FileRecord], min_bytes: int, top: int) -> None:
    ext_sizes: dict[str, int] = defaultdict(int)
    ext_counts: dict[str, int] = defaultdict(int)
    for record in records:
        if record.size < min_bytes:
            continue
        ext = record.path.suffix.lower() or "(no ext)"
        ext_sizes[ext] += record.size
        ext_counts[ext] += 1
    ranked = sorted(ext_sizes.items(), key=lambda kv: kv[1], reverse=True)[:top]
    if not ranked:
        return
    print(f"\nFlagged storage by file type (top {top})")
    print("-" * 60)
    for ext, total in ranked:
        print(f"{human_size(total)}  {ext_counts[ext]:>6}  {ext}")
    print("-" * 60)
