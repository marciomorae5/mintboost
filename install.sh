#!/usr/bin/env bash
set -euo pipefail

if [[ $EUID -ne 0 ]]; then
  echo "Execute com sudo: sudo ./install.sh"
  exit 1
fi

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
APP_DIR="/opt/mintboost"

echo "Instalando MintBoost em ${APP_DIR}..."
rm -rf "${APP_DIR}"
mkdir -p "${APP_DIR}" /usr/lib/mintboost /usr/share/applications /usr/share/icons/hicolor/scalable/apps /usr/share/polkit-1/actions

cp -r "${SCRIPT_DIR}/mintboost" "${APP_DIR}/"
install -m 755 "${SCRIPT_DIR}/scripts/mintboost-helper" /usr/lib/mintboost/mintboost-helper
install -m 644 "${SCRIPT_DIR}/data/icons/mintboost.svg" /usr/share/icons/hicolor/scalable/apps/mintboost.svg
install -m 644 "${SCRIPT_DIR}/data/mintboost.desktop" /usr/share/applications/mintboost.desktop
install -m 644 "${SCRIPT_DIR}/data/org.mintboost.helper.policy" /usr/share/polkit-1/actions/org.mintboost.helper.policy

cat > /usr/local/bin/mintboost <<'EOF'
#!/usr/bin/env bash
export PYTHONPATH="/opt/mintboost${PYTHONPATH:+:$PYTHONPATH}"
exec python3 -m mintboost "$@"
EOF
chmod 755 /usr/local/bin/mintboost

if command -v gtk-update-icon-cache >/dev/null 2>&1; then
  gtk-update-icon-cache -q /usr/share/icons/hicolor || true
fi
if command -v update-desktop-database >/dev/null 2>&1; then
  update-desktop-database -q /usr/share/applications || true
fi

echo "✔ MintBoost instalado! Procure por 'MintBoost' no menu do Linux Mint ou rode: mintboost"
