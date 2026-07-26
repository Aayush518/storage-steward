# Storage Steward

A macOS command-line tool to **organize Downloads**, **audit disk usage**, and **reclaim storage** — safely and with undo support.

## Features

- **organize** — Sort loose Downloads files into `_Sorted/<category>/` (dry-run by default, undo supported)
- **scan** — Find the largest files and flag space hogs above a size threshold
- **audit** — Full home-directory storage report (caches, venvs, dot dirs, cleanup hints)
- **cleanup** — Tiered cleanup: `safe` (caches, pycache, venvs, DMGs) and `caution` (Colima, Gemini, Ollama, VS Code workspace data)

## Install

```bash
git clone https://github.com/Aayush518/storage-steward.git
cd storage-steward
pip install -e .
```

## Usage

```bash
# Organize Downloads (preview first)
storage-steward organize
storage-steward organize --execute
storage-steward organize --undo

# Find large files
storage-steward scan --path ~/Downloads --by-folder --by-type
storage-steward scan --path ~ --flagged-only --min-size 100M

# Full storage audit
storage-steward audit
storage-steward audit --json

# Reclaim space
storage-steward cleanup --tier safe              # dry run
storage-steward cleanup --tier safe --execute    # caches, pycache, venvs, DMGs
storage-steward cleanup --tier caution --execute  # Colima, AI caches, VS Code data
```

## Safety

| Tier | What it removes | Risk |
|---|---|---|
| **safe** | `~/Library/Caches/*`, `__pycache__`, `.dmg` installers, Python `venv`s, pip/brew caches | Low — all recreatable |
| **caution** | `.colima`, `.gemini`, `.ollama`, VS Code Insiders `workspaceStorage` | Medium — close apps first |

**organize** always defaults to dry-run. **cleanup** requires `--execute`. Protected macOS cache dirs are skipped automatically.

## Project structure

```
src/storage_steward/
  cli.py        # Command entry point
  organize.py   # Downloads organizer
  scan.py       # Large file scanner
  audit.py      # Storage audit
  cleanup.py    # Tiered cleanup
  categories.py # File type → folder mapping
  utils.py      # Shared helpers
```

## Development

```bash
pip install -e ".[dev]"
pytest
python -m storage_steward audit
```

## License

MIT — see [LICENSE](LICENSE).
