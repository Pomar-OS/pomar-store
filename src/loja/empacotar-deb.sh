#!/usr/bin/env bash
# Gera dist/macbook-loja_<versão>_all.deb (Ubuntu 24.04 / KDE Plasma 5). Só precisa de dpkg-deb.
set -euo pipefail
cd "$(dirname "$0")"
V=$(python3 loja.py --version | cut -d' ' -f2)
R=$(mktemp -d); chmod 755 "$R"; trap 'rm -rf "$R"' EXIT
make -s install DESTDIR="$R" PREFIX=/usr
mkdir -p "$R/DEBIAN" dist
cat > "$R/DEBIAN/control" <<CTRL
Package: macbook-loja
Version: $V
Architecture: all
Maintainer: Projeto MacBook A1286
Depends: python3, python3-pyqt5, python3-yaml, packagekit-tools, appstream, kde-cli-tools
Recommends: polkit-kde-agent-1
Section: admin
Priority: optional
Description: Loja de apps no estilo da App Store do macOS
 Vitrine, seções, categorias, busca, página do app com capturas e
 Obter/Abrir/Atualizar sobre o catálogo AppStream do Ubuntu e o PackageKit.
CTRL
dpkg-deb --root-owner-group --build "$R" "dist/macbook-loja_${V}_all.deb" >/dev/null
echo "dist/macbook-loja_${V}_all.deb"
