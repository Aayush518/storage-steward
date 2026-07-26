from __future__ import annotations

import subprocess
from dataclasses import dataclass
from pathlib import Path


def parse_size(value: str) -> int:
    raw = value.strip().upper()
    multipliers = {"K": 1024, "M": 1024**2, "G": 1024**3, "T": 1024**4}
    if raw[-1] in multipliers:
        return int(float(raw[:-1]) * multipliers[raw[-1]])
    if raw.endswith("KB"):
        return int(float(raw[:-2]) * 1024)
    if raw.endswith("MB"):
        return int(float(raw[:-2]) * 1024**2)
    if raw.endswith("GB"):
        return int(float(raw[:-2]) * 1024**3)
    return int(float(raw))


def human_size(num_bytes: int, width: int = 8) -> str:
    units = ["B", "KB", "MB", "GB", "TB"]
    size = float(num_bytes)
    for unit in units:
        if size < 1024 or unit == units[-1]:
            if unit == "B":
                return f"{int(size):>{width}} {unit}"
            return f"{size:>{width}.1f} {unit}"
        size /= 1024
    return f"{num_bytes} B"


def rel(path: Path, root: Path) -> str:
    try:
        return str(path.relative_to(root))
    except ValueError:
        return str(path)


def du_bytes(path: Path) -> int:
    try:
        result = subprocess.run(
            ["du", "-sk", str(path)],
            capture_output=True,
            text=True,
            check=False,
        )
        if result.returncode != 0:
            return 0
        return int(result.stdout.split()[0]) * 1024
    except (OSError, ValueError, IndexError):
        return 0


def disk_info() -> dict[str, str]:
    try:
        result = subprocess.run(["df", "-h", "/"], capture_output=True, text=True, check=True)
        lines = result.stdout.strip().splitlines()
        if len(lines) >= 2:
            headers = lines[0].split()
            values = lines[1].split()
            return dict(zip(headers, values))
    except (OSError, subprocess.CalledProcessError):
        pass
    return {}


@dataclass
class DirSize:
    path: Path
    bytes: int

    @property
    def human(self) -> str:
        return human_size(self.bytes).strip()


SKIP_SCAN = {".Trash"}


def du_human_lines(root: Path, limit: int = 20) -> list[DirSize]:
    sizes: list[DirSize] = []
    if not root.is_dir():
        return sizes
    try:
        for entry in sorted(root.iterdir(), key=lambda p: p.name.lower()):
            if entry.name in SKIP_SCAN:
                continue
            if entry.is_dir() or entry.is_file():
                size = du_bytes(entry)
                if size > 0:
                    sizes.append(DirSize(entry, size))
    except OSError:
        return sizes
    sizes.sort(key=lambda d: d.bytes, reverse=True)
    return sizes[:limit]
