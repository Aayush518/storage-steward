from __future__ import annotations

import json
import shutil
from datetime import datetime, timezone
from pathlib import Path

from storage_steward.categories import category_for

DOWNLOADS = Path.home() / "Downloads"
SORTED_ROOT = "_Sorted"
LOG_DIR = Path.home() / ".local" / "share" / "storage-steward" / "organize"
SKIP_NAMES = {".localized", ".DS_Store", "desktop.ini", "Thumbs.db"}


def unique_destination(dest: Path) -> Path:
    if not dest.exists():
        return dest
    stem, suffix = dest.stem, dest.suffix
    counter = 1
    while True:
        candidate = dest.with_name(f"{stem} ({counter}){suffix}")
        if not candidate.exists():
            return candidate
        counter += 1


def iter_root_files(downloads: Path) -> list[Path]:
    files: list[Path] = []
    for entry in downloads.iterdir():
        if not entry.is_file():
            continue
        if entry.name.startswith(".") or entry.name in SKIP_NAMES:
            continue
        files.append(entry)
    return sorted(files, key=lambda p: p.name.lower())


def plan_moves(downloads: Path) -> list[dict]:
    moves: list[dict] = []
    for src in iter_root_files(downloads):
        category = category_for(src)
        dest_dir = downloads / SORTED_ROOT / category
        dest = unique_destination(dest_dir / src.name)
        moves.append({"src": str(src), "dest": str(dest), "category": category})
    return moves


def summarize(moves: list[dict]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for move in moves:
        cat = move["category"]
        counts[cat] = counts.get(cat, 0) + 1
    return dict(sorted(counts.items(), key=lambda kv: (-kv[1], kv[0])))


def write_log(moves: list[dict], downloads: Path) -> Path:
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    log_path = LOG_DIR / f"run-{stamp}.json"
    payload = {"timestamp": stamp, "downloads": str(downloads), "moves": moves}
    log_path.write_text(json.dumps(payload, indent=2))
    (LOG_DIR / "latest.json").write_text(json.dumps(payload, indent=2))
    return log_path


def execute_moves(moves: list[dict]) -> tuple[int, int]:
    moved = errors = 0
    for move in moves:
        src, dest = Path(move["src"]), Path(move["dest"])
        try:
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(src), str(dest))
            moved += 1
        except OSError:
            errors += 1
    return moved, errors


def undo_last_run() -> tuple[int, int]:
    latest = LOG_DIR / "latest.json"
    if not latest.exists():
        return 0, 1

    payload = json.loads(latest.read_text())
    restored = errors = 0
    for move in reversed(payload.get("moves", [])):
        src, dest = Path(move["dest"]), Path(move["src"])
        if not src.exists():
            continue
        try:
            dest.parent.mkdir(parents=True, exist_ok=True)
            final = unique_destination(dest) if dest.exists() else dest
            shutil.move(str(src), str(final))
            restored += 1
        except OSError:
            errors += 1
    return restored, errors


def run_organize(downloads: Path, *, execute: bool, undo: bool) -> int:
    if undo:
        restored, errors = undo_last_run()
        if restored == 0 and errors:
            print("No previous run log found.")
            return 1
        print(f"Restored {restored} file(s). Errors: {errors}.")
        return 0 if errors == 0 else 1

    if not downloads.is_dir():
        print(f"Downloads directory not found: {downloads}")
        return 1

    moves = plan_moves(downloads)
    if not moves:
        print("Nothing to organize — no loose files at the Downloads root.")
        return 0

    counts = summarize(moves)
    print(f"Downloads: {downloads}")
    print(f"Target:    {downloads / SORTED_ROOT}/<category>/")
    print(f"Mode:      {'EXECUTE' if execute else 'DRY RUN'}")
    print(f"Files:     {len(moves)} loose file(s)\n")
    print("Breakdown by category:")
    for category, count in counts.items():
        print(f"  {category:16} {count:4}")

    if not execute:
        print("\nSample moves (first 15):")
        for move in moves[:15]:
            rel_dest = Path(move["dest"]).relative_to(downloads)
            print(f"  {Path(move['src']).name}  ->  {rel_dest}")
        if len(moves) > 15:
            print(f"  ... and {len(moves) - 15} more")
        print("\nRe-run with: storage-steward organize --execute")
        return 0

    log_path = write_log(moves, downloads)
    moved, errors = execute_moves(moves)
    print(f"\nMoved {moved} file(s) into {downloads / SORTED_ROOT}/")
    print(f"Log: {log_path}")
    print("Undo with: storage-steward organize --undo")
    return 0 if errors == 0 else 1
