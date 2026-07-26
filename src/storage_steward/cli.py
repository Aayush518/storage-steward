from __future__ import annotations

import argparse
import sys
from pathlib import Path

from storage_steward import __version__
from storage_steward.audit import run_audit
from storage_steward.cleanup import run_cleanup
from storage_steward.organize import DOWNLOADS, run_organize
from storage_steward.scan import DEFAULT_PATH, run_scan


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="storage-steward",
        description="Organize Downloads, audit disk usage, and reclaim space on macOS.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    org = sub.add_parser("organize", help="Sort loose Downloads files into _Sorted/<category>/")
    org.add_argument("--execute", action="store_true", help="Move files (default is dry run)")
    org.add_argument("--undo", action="store_true", help="Undo the last organize run")
    org.add_argument("--downloads", type=Path, default=DOWNLOADS)

    scan = sub.add_parser("scan", help="Find largest files and flag space hogs")
    scan.add_argument("--path", type=Path, default=DEFAULT_PATH)
    scan.add_argument("--min-size", default="100M")
    scan.add_argument("--top", type=int, default=40)
    scan.add_argument("--flagged-only", action="store_true")
    scan.add_argument("--by-folder", action="store_true")
    scan.add_argument("--by-type", action="store_true")

    audit = sub.add_parser("audit", help="Full storage audit with cleanup recommendations")
    audit.add_argument("--path", type=Path, default=Path.home())
    audit.add_argument("--json", action="store_true")

    clean = sub.add_parser("cleanup", help="Reclaim disk space by tier (safe or caution)")
    clean.add_argument("--tier", choices=["safe", "caution", "all"], default="safe")
    clean.add_argument("--execute", action="store_true")
    clean.add_argument("--path", type=Path, default=Path.home())

    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    home = args.path.expanduser().resolve() if hasattr(args, "path") else Path.home()

    if args.command == "organize":
        return run_organize(args.downloads.expanduser().resolve(), execute=args.execute, undo=args.undo)
    if args.command == "scan":
        return run_scan(
            args.path.expanduser().resolve(),
            min_size=args.min_size,
            top=args.top,
            flagged_only=args.flagged_only,
            by_folder=args.by_folder,
            by_type=args.by_type,
        )
    if args.command == "audit":
        return run_audit(home, as_json=args.json)
    if args.command == "cleanup":
        return run_cleanup(home, tier=args.tier, execute=args.execute)

    return 1


if __name__ == "__main__":
    sys.exit(main())
