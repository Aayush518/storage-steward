#!/usr/bin/env bash
set -euo pipefail

# Install storage-steward CLI globally (editable) and link convenience aliases in ~/bin

PROJECT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
BIN_DIR="${HOME}/bin"

echo "Installing storage-steward from ${PROJECT_DIR}..."
pip3 install -e "${PROJECT_DIR}[dev]"

mkdir -p "${BIN_DIR}"

for name in storage-steward organize-downloads large-files storage-audit; do
  target="${BIN_DIR}/${name}"
  cat > "${target}" <<EOF
#!/usr/bin/env bash
# Wrapper installed by storage-steward (see Projects/storage-steward/scripts/install.sh)
case "\$(basename "\$0")" in
  organize-downloads)
    exec storage-steward organize "\$@" ;;
  large-files)
    exec storage-steward scan "\$@" ;;
  storage-audit)
    exec storage-steward audit "\$@" ;;
  *)
    exec storage-steward "\$@" ;;
esac
EOF
  chmod +x "${target}"
  echo "  linked ${target}"
done

echo ""
echo "Done. Try:"
echo "  storage-steward audit"
echo "  organize-downloads --execute"
echo "  large-files --path ~ --flagged-only"
