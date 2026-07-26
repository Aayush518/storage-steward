from __future__ import annotations

import json
import os
import sys
from pathlib import Path

from storage_steward.utils import DirSize, disk_info, du_bytes, du_human_lines, human_size, rel

HOME = Path.home()
VENV_NAMES = {"venv", ".venv", "env", "virtualenv", ".virtualenv"}
SKIP_SCAN = {".Trash"}
DOT_DIR_NAMES = [
    ".colima", ".gemini", ".ollama", ".npm", ".rustup", ".cache",
    ".docker", ".vscode", ".vscode-insiders", ".cursor", ".antigravity", ".local",
]


def find_named_dirs(root: Path, names: set[str]) -> list[DirSize]:
    found: list[DirSize] = []
    for dirpath, dirnames, _ in os.walk(root, followlinks=False):
        dirnames[:] = [d for d in dirnames if d not in SKIP_SCAN]
        base = Path(dirpath)
        for name in list(dirnames):
            if name in names:
                path = base / name
                size = du_bytes(path)
                if size > 0:
                    found.append(DirSize(path, size))
                dirnames.remove(name)
    found.sort(key=lambda d: d.bytes, reverse=True)
    return found


def find_large_files(root: Path, min_bytes: int, limit: int = 25) -> list[DirSize]:
    files: list[DirSize] = []
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        dirnames[:] = [d for d in dirnames if d not in SKIP_SCAN]
        for name in filenames:
            path = Path(dirpath) / name
            try:
                size = path.stat().st_size
            except OSError:
                continue
            if size >= min_bytes:
                files.append(DirSize(path, size))
    files.sort(key=lambda d: d.bytes, reverse=True)
    return files[:limit]


def build_cleanup_hints(root: Path, audit: dict) -> list[dict]:
    hints: list[dict] = []

    def add(category: str, path: str, size: str, risk: str, action: str) -> None:
        hints.append({"category": category, "path": path, "size": size, "risk": risk, "action": action})

    caches = root / "Library" / "Caches"
    if caches.exists():
        add("Caches", str(caches), human_size(du_bytes(caches)).strip(), "SAFE",
            "storage-steward cleanup --tier safe --execute")

    for item in audit.get("venvs", []):
        add("Python venv", item["path"], item["size"], "SAFE*",
            "Delete and recreate with pip install -r requirements.txt")

    pycache_total = audit.get("pycache_total_bytes", 0)
    if pycache_total:
        add("Python cache", "**/__pycache__", human_size(pycache_total).strip(), "SAFE",
            "storage-steward cleanup --tier safe --execute")

    dmg = root / "Downloads" / "_Sorted" / "Installers"
    if dmg.exists() and du_bytes(dmg) > 0:
        add("Installers", str(dmg), human_size(du_bytes(dmg)).strip(), "SAFE",
            "Delete .dmg files after apps are installed")

    for name, label, action in [
        (".colima", "Docker VM", "Remove only if you no longer use Colima/Docker"),
        (".gemini", "AI cache", "Gemini CLI cache"),
        (".ollama", "AI models", "Run: ollama rm <model>"),
    ]:
        path = root / name
        if path.exists() and du_bytes(path) > 200 * 1024**2:
            add(label, str(path), human_size(du_bytes(path)).strip(), "CAUTION", action)

    vscode_ws = root / "Library/Application Support/Code - Insiders/User/workspaceStorage"
    if vscode_ws.exists() and du_bytes(vscode_ws) > 500 * 1024**2:
        add("Editor data", str(vscode_ws), human_size(du_bytes(vscode_ws)).strip(), "CAUTION",
            "Close VS Code Insiders, then prune stale workspace folders")

    return hints


def collect_audit(root: Path) -> dict:
    venvs = find_named_dirs(root, VENV_NAMES)
    node_modules = find_named_dirs(root, {"node_modules"})
    pycache_dirs = find_named_dirs(root, {"__pycache__"})
    pycache_total = sum(d.bytes for d in pycache_dirs)
    large_files = find_large_files(root, 100 * 1024**2)

    dot_dirs = sorted(
        [DirSize(root / name, du_bytes(root / name)) for name in DOT_DIR_NAMES if (root / name).exists()],
        key=lambda d: d.bytes,
        reverse=True,
    )

    audit = {
        "home_total_bytes": du_bytes(root),
        "disk": disk_info(),
        "top_level": [{"path": rel(d.path, root), "size": d.human, "bytes": d.bytes}
                      for d in du_human_lines(root, limit=25)],
        "library": [{"path": rel(d.path, root), "size": d.human, "bytes": d.bytes}
                    for d in du_human_lines(root / "Library", limit=15) if (root / "Library").exists()],
        "app_support": [{"path": rel(d.path, root), "size": d.human, "bytes": d.bytes}
                        for d in du_human_lines(root / "Library/Application Support", limit=15)
                        if (root / "Library/Application Support").exists()],
        "caches": [{"path": rel(d.path, root), "size": d.human, "bytes": d.bytes}
                   for d in du_human_lines(root / "Library/Caches", limit=15)
                   if (root / "Library/Caches").exists()],
        "dot_dirs": [{"path": rel(d.path, root), "size": d.human, "bytes": d.bytes} for d in dot_dirs],
        "venvs": [{"path": rel(d.path, root), "size": d.human, "bytes": d.bytes}
                  for d in venvs if d.bytes > 1024**2],
        "node_modules": [{"path": rel(d.path, root), "size": d.human, "bytes": d.bytes}
                         for d in node_modules if d.bytes > 10 * 1024**2],
        "pycache_total_bytes": pycache_total,
        "large_files": [{"path": rel(d.path, root), "size": d.human, "bytes": d.bytes} for d in large_files],
    }
    audit["cleanup_hints"] = build_cleanup_hints(root, audit)
    return audit


def _section(title: str) -> None:
    print(f"\n{'=' * 72}\n{title}\n{'=' * 72}")


def _rows(rows: list[DirSize], root: Path) -> None:
    if not rows:
        print("  (none found)")
        return
    for row in rows:
        print(f"  {human_size(row.bytes):>10}  {rel(row.path, root)}")


def run_audit(root: Path, *, as_json: bool) -> int:
    if not root.is_dir():
        print(f"Path not found: {root}", file=sys.stderr)
        return 1

    audit = collect_audit(root)
    if as_json:
        print(json.dumps(audit, indent=2))
        return 0

    disk = audit["disk"]
    print("STORAGE AUDIT")
    print(f"Home: {root}")
    if disk:
        print(f"Disk: {disk.get('Used', '?')} used / {disk.get('Size', '?')} total — "
              f"{disk.get('Avail', '?')} free ({disk.get('Capacity', '?')} full)")
    print(f"Home folder total: {human_size(audit['home_total_bytes']).strip()}")

    _section("TOP-LEVEL FOLDERS")
    for item in audit["top_level"]:
        print(f"  {item['size']:>10}  {item['path']}")

    for title, key in [
        ("LIBRARY", "library"),
        ("APPLICATION SUPPORT", "app_support"),
        ("CACHES (usually safe to clear)", "caches"),
        ("HIDDEN TOOL / AI / DEV DIRS", "dot_dirs"),
    ]:
        _section(title)
        for item in audit[key]:
            print(f"  {item['size']:>10}  {item['path']}")

    _section("PYTHON VENVS")
    for item in audit["venvs"]:
        print(f"  {item['size']:>10}  {item['path']}")

    _section("LARGEST FILES (>= 100 MB)")
    for item in audit["large_files"]:
        print(f"  {item['size']:>10}  {item['path']}")

    _section("CLEANUP RECOMMENDATIONS")
    for hint in audit["cleanup_hints"]:
        print(f"\n  [{hint['risk']}] {hint['category']} — {hint['size']}")
        print(f"    Path:   {hint['path']}")
        print(f"    Action: {hint['action']}")

    return 0
