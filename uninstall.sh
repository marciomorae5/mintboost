#!/usr/bin/env bash
set -euo pipefail

if [[ $EUID -ne 0 ]]; then
  echo "Execute com sudo: sudo ./uninstall.sh"
  exit 1
fi

rm -rf /opt/mintboost
rm -f /usr/local/bin/mintboost
rm -f /usr/lib/mintboost/mintboost-helper
rmdir /usr/lib/mintboost 2>/dev/null || true
rm -f /usr/share/applications/mintboost.desktop
rm -f /usr/share/icons/hicolor/scalable/apps/mintboost.svg
rm -f /usr/share/polkit-1/actions/org.mintboost.helper.policy

if command -v gtk-update-icon-cache >/dev/null 2>&1; then
  gtk-update-icon-cache -q /usr/share/icons/hicolor || true
fi
if command -v update-desktop-database >/dev/null 2>&1; then
  update-desktop-database -q /usr/share/applications || true
fi

echo "✔ MintBoost removido do sistema."
echo "Obs.: configurações do usuário permanecem em ~/.config/mintboost (remova manualmente se quiser)."
