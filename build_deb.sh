#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VERSION="1.0.0"
PKG_NAME="mintboost"
BUILD_ROOT="${SCRIPT_DIR}/build/${PKG_NAME}_${VERSION}_all"
DIST_DIR="${SCRIPT_DIR}/dist"

rm -rf "${BUILD_ROOT}"
mkdir -p "${DIST_DIR}"
mkdir -p "${BUILD_ROOT}/DEBIAN"
mkdir -p "${BUILD_ROOT}/opt/mintboost"
mkdir -p "${BUILD_ROOT}/usr/bin"
mkdir -p "${BUILD_ROOT}/usr/lib/mintboost"
mkdir -p "${BUILD_ROOT}/usr/share/applications"
mkdir -p "${BUILD_ROOT}/usr/share/icons/hicolor/scalable/apps"
mkdir -p "${BUILD_ROOT}/usr/share/polkit-1/actions"

cp -r "${SCRIPT_DIR}/mintboost" "${BUILD_ROOT}/opt/mintboost/"
find "${BUILD_ROOT}/opt/mintboost" -name "__pycache__" -type d -exec rm -rf {} +

install -m 755 "${SCRIPT_DIR}/scripts/mintboost-helper" "${BUILD_ROOT}/usr/lib/mintboost/mintboost-helper"
install -m 644 "${SCRIPT_DIR}/data/icons/mintboost.svg" "${BUILD_ROOT}/usr/share/icons/hicolor/scalable/apps/mintboost.svg"
install -m 644 "${SCRIPT_DIR}/data/mintboost.desktop" "${BUILD_ROOT}/usr/share/applications/mintboost.desktop"
install -m 644 "${SCRIPT_DIR}/data/org.mintboost.helper.policy" "${BUILD_ROOT}/usr/share/polkit-1/actions/org.mintboost.helper.policy"

cat > "${BUILD_ROOT}/usr/bin/mintboost" <<'EOF'
#!/usr/bin/env bash
export PYTHONPATH="/opt/mintboost${PYTHONPATH:+:$PYTHONPATH}"
exec python3 -m mintboost "$@"
EOF
chmod 755 "${BUILD_ROOT}/usr/bin/mintboost"

cat > "${BUILD_ROOT}/DEBIAN/control" <<EOF
Package: ${PKG_NAME}
Version: ${VERSION}
Section: utils
Priority: optional
Architecture: all
Depends: python3 (>= 3.10), python3-gi, python3-gi-cairo, gir1.2-gtk-3.0, pkexec | policykit-1
Recommends: gir1.2-notify-0.7, power-profiles-daemon
Maintainer: MintBoost <mintboost@local>
Description: Otimizador completo, seguro e nativo para Linux Mint
 Aplicativo GTK 3 em Português do Brasil para limpar caches, pacotes órfãos,
 logs antigos, otimizar SSD (TRIM), energia do notebook, swappiness,
 analisar boot (systemd-analyze), gerenciar inicialização e agendar
 manutenção automática do usuário.
EOF

cat > "${BUILD_ROOT}/DEBIAN/postinst" <<'EOF'
#!/bin/sh
set -e
if command -v gtk-update-icon-cache >/dev/null 2>&1; then
  gtk-update-icon-cache -q /usr/share/icons/hicolor || true
fi
if command -v update-desktop-database >/dev/null 2>&1; then
  update-desktop-database -q /usr/share/applications || true
fi
exit 0
EOF
chmod 755 "${BUILD_ROOT}/DEBIAN/postinst"
chmod 644 "${BUILD_ROOT}/DEBIAN/control"
find "${BUILD_ROOT}" -type d -exec chmod 755 {} +
find "${BUILD_ROOT}/opt/mintboost" -type f -exec chmod 644 {} +

OUT_DEB="${DIST_DIR}/${PKG_NAME}_${VERSION}_all.deb"
dpkg-deb --build --root-owner-group "${BUILD_ROOT}" "${OUT_DEB}"
rm -rf "${SCRIPT_DIR}/build"

echo "✔ Pacote criado com sucesso: ${OUT_DEB}"
