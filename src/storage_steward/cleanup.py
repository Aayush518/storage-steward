from __future__ import annotations

import os
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

from storage_steward.utils import du_bytes, human_size

HOME = Path.home()

# macOS cache dirs that are often protected — skip failures silently
PROTECTED_CACHE_NAMES = {
    "CloudKit", "FamilyCircle", "com.apple.HomeKit", "com.apple.Music",
    "com.apple.Safari", "com.apple.containermanagerd", "com.apple.homed",
    "com.apple.ap.adprivacyd", "TeamViewer",
}


@dataclass
class CleanupAction:
    label: str
    risk: str
    path: Path | None
    size_bytes: int
    runner: str  # description of what runs


def _cache_actions(home: Path) -> list[CleanupAction]:
    caches = home / "Library" / "Caches"
    if not caches.exists():
        return []
    return [CleanupAction("Library Caches", "SAFE", caches, du_bytes(caches), "clear cache subdirs")]


def _pycache_action(home: Path) -> CleanupAction | None:
    total = 0
    for dirpath, dirnames, _ in os.walk(home, followlinks=False):
        if "__pycache__" in dirnames:
            total += du_bytes(Path(dirpath) / "__pycache__")
    if total == 0:
        return None
    return CleanupAction("__pycache__ dirs", "SAFE", None, total, "remove __pycache__")


def _dmg_action(home: Path) -> CleanupAction | None:
    installers = home / "Downloads" / "_Sorted" / "Installers"
    if not installers.exists():
        return None
    dmgs = list(installers.glob("*.dmg"))
    if not dmgs:
        return None
    total = sum(f.stat().st_size for f in dmgs if f.is_file())
    return CleanupAction("DMG installers", "SAFE", installers, total, "remove .dmg files")


def _venv_actions(home: Path) -> list[CleanupAction]:
    actions: list[CleanupAction] = []
    for dirpath, dirnames, _ in os.walk(home, followlinks=False):
        for name in list(dirnames):
            if name in {"venv", ".venv"}:
                path = Path(dirpath) / name
                size = du_bytes(path)
                if size > 1024**2:
                    actions.append(CleanupAction(f"venv: {path.relative_to(home)}", "SAFE", path, size, "remove venv"))
                dirnames.remove(name)
    actions.sort(key=lambda a: a.size_bytes, reverse=True)
    return actions


def _caution_actions(home: Path) -> list[CleanupAction]:
    actions: list[CleanupAction] = []
    targets = [
        (".colima", "Colima/Docker VM"),
        (".gemini", "Gemini CLI cache"),
        (".ollama", "Ollama models"),
        ("Library/Application Support/Code - Insiders/User/workspaceStorage", "VS Code Insiders workspace data"),
    ]
    for rel_path, label in targets:
        path = home / rel_path
        if path.exists():
            size = du_bytes(path)
            if size > 50 * 1024**2:
                actions.append(CleanupAction(label, "CAUTION", path, size, f"remove {rel_path}"))
    return actions


def plan_cleanup(home: Path, tier: str) -> list[CleanupAction]:
    actions: list[CleanupAction] = []
    if tier in ("safe", "all"):
        actions.extend(_cache_actions(home))
        pycache = _pycache_action(home)
        if pycache:
            actions.append(pycache)
        dmg = _dmg_action(home)
        if dmg:
            actions.append(dmg)
        actions.extend(_venv_actions(home))
    if tier in ("caution", "all"):
        actions.extend(_caution_actions(home))
    return actions


def execute_action(action: CleanupAction, home: Path) -> tuple[bool, str]:
    try:
        if action.label == "Library Caches" and action.path:
            cleared = failed = 0
            for child in action.path.iterdir():
                if child.name in PROTECTED_CACHE_NAMES:
                    continue
                try:
                    if child.is_dir():
                        shutil.rmtree(child)
                    else:
                        child.unlink()
                    cleared += 1
                except OSError:
                    failed += 1
            return True, f"cleared {cleared} cache entries ({failed} skipped/failed)"

        if action.label == "__pycache__ dirs":
            removed = 0
            for dirpath, dirnames, _ in os.walk(home, followlinks=False):
                if "__pycache__" in dirnames:
                    target = Path(dirpath) / "__pycache__"
                    try:
                        shutil.rmtree(target)
                        removed += 1
                        dirnames.remove("__pycache__")
                    except OSError:
                        pass
            return True, f"removed {removed} __pycache__ directories"

        if action.label == "DMG installers" and action.path:
            count = 0
            for dmg in action.path.glob("*.dmg"):
                dmg.unlink(missing_ok=True)
                count += 1
            return True, f"removed {count} .dmg file(s)"

        if action.label.startswith("venv:") and action.path:
            shutil.rmtree(action.path)
            return True, "removed venv"

        if action.risk == "CAUTION" and action.path:
            if action.path.name == ".colima":
                subprocess.run(["colima", "stop"], capture_output=True, check=False)
            shutil.rmtree(action.path)
            return True, f"removed {action.path.name}"

    except OSError as exc:
        return False, str(exc)

    return False, "unknown action"


def run_pip_and_brew() -> list[str]:
    messages: list[str] = []
    for cmd in (["python3", "-m", "pip", "cache", "purge"], ["pip3", "cache", "purge"]):
        try:
            result = subprocess.run(cmd, capture_output=True, text=True, check=False)
            if result.returncode == 0:
                messages.append(result.stdout.strip() or "pip cache purged")
                break
        except OSError:
            continue
    try:
        result = subprocess.run(["brew", "cleanup", "-s"], capture_output=True, text=True, check=False)
        if result.returncode == 0:
            tail = [line for line in result.stdout.splitlines() if "freed" in line.lower()]
            messages.append(tail[-1] if tail else "brew cleanup done")
    except OSError:
        pass
    return messages


def run_cleanup(home: Path, *, tier: str, execute: bool) -> int:
    actions = plan_cleanup(home, tier)
    if not actions:
        print("Nothing to clean up for this tier.")
        return 0

    total = sum(a.size_bytes for a in actions)
    print(f"Cleanup tier: {tier.upper()}")
    print(f"Mode: {'EXECUTE' if execute else 'DRY RUN'}")
    print(f"Estimated recoverable: {human_size(total).strip()}\n")

    for action in actions:
        print(f"  [{action.risk:7}] {action.label:40} {human_size(action.size_bytes).strip():>10}")
        if action.path:
            print(f"            {action.path}")

    if not execute:
        print("\nRe-run with: storage-steward cleanup --tier {0} --execute".format(tier))
        if tier == "safe":
            print("For Colima/Gemini/Ollama/VS Code data: storage-steward cleanup --tier caution --execute")
        return 0

    if tier in ("caution", "all"):
        print("\n⚠  CAUTION tier — removing tool caches and editor workspace data.")

    print()
    ok = fail = 0
    for action in actions:
        success, msg = execute_action(action, home)
        status = "OK" if success else "FAIL"
        print(f"  [{status}] {action.label}: {msg}")
        ok += success
        fail += not success

    if tier in ("safe", "all"):
        print("\nAdditional cache tools:")
        for msg in run_pip_and_brew():
            print(f"  • {msg}")

    print(f"\nDone. {ok} succeeded, {fail} failed.")
    return 0 if fail == 0 else 1
