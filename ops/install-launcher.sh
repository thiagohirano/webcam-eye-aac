#!/usr/bin/env bash
set -euo pipefail

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ICON_DIR="${HOME}/.local/share/icons/hicolor/scalable/apps"
APP_DIR="${HOME}/.local/share/applications"

mkdir -p "$ICON_DIR" "$APP_DIR"
cp "$DIR/assets/olhar-aac.svg" "$ICON_DIR/olhar-aac.svg"

cat > "$APP_DIR/olhar-aac.desktop" <<EOF
[Desktop Entry]
Version=1.0
Type=Application
Name=Olhar AAC
GenericName=Comunicador por Olhos
Comment=Comunicação ocular offline (CAA / AAC)
Exec=$DIR/run.sh
Path=$DIR
Icon=$ICON_DIR/olhar-aac.svg
Terminal=false
StartupNotify=true
StartupWMClass=Olhar
Categories=Accessibility;Utility;
Keywords=olhar;comunicacao;olhos;hospital;aac;caa;acessibilidade;
EOF

chmod +x "$APP_DIR/olhar-aac.desktop" "$DIR/run.sh"

if command -v update-desktop-database >/dev/null 2>&1; then
  update-desktop-database "$APP_DIR" 2>/dev/null || true
fi
if command -v gtk-update-icon-cache >/dev/null 2>&1; then
  gtk-update-icon-cache -f -t "${HOME}/.local/share/icons/hicolor" 2>/dev/null || true
fi

echo "Atalho instalado! Procure por 'Olhar AAC' no menu de aplicativos."
