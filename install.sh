#!/usr/bin/env bash
# 安装 / 卸载「电源菜单」到当前用户的应用菜单与 PATH。
set -euo pipefail

APP_ID="power-menu"
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PREFIX="${PREFIX:-$HOME/.local}"

BIN_DIR="$PREFIX/bin"
APP_DIR="$PREFIX/share/$APP_ID"
DESKTOP_DIR="$PREFIX/share/applications"
ICON_DIR="$PREFIX/share/icons/hicolor/scalable/apps"

usage() {
    cat <<'EOF'
用法:
  ./install.sh                  安装到 ~/.local
  ./install.sh --uninstall      从 ~/.local 卸载
  PREFIX=/opt ./install.sh      安装到指定前缀
EOF
}

uninstall() {
    rm -f "$BIN_DIR/$APP_ID" \
          "$DESKTOP_DIR/$APP_ID.desktop" \
          "$ICON_DIR/$APP_ID.svg"
    rm -rf "$APP_DIR"
    command -v update-desktop-database >/dev/null && update-desktop-database "$DESKTOP_DIR" 2>/dev/null || true
    echo "已卸载。"
}

if [[ "${1:-}" == "-h" || "${1:-}" == "--help" ]]; then
    usage
    exit 0
fi

if [[ "${1:-}" == "--uninstall" ]]; then
    uninstall
    exit 0
fi

mkdir -p "$BIN_DIR" "$APP_DIR" "$DESKTOP_DIR" "$ICON_DIR"

install -m 755 "$HERE/power_menu.py" "$APP_DIR/power_menu.py"
install -m 644 "$HERE/power-menu.svg" "$ICON_DIR/$APP_ID.svg"

cat > "$BIN_DIR/$APP_ID" <<EOF
#!/bin/sh
exec python3 "$APP_DIR/power_menu.py" "\$@"
EOF
chmod 755 "$BIN_DIR/$APP_ID"

cat > "$DESKTOP_DIR/$APP_ID.desktop" <<EOF
[Desktop Entry]
Type=Application
Version=1.0
Name=电源菜单
Name[en]=Power Menu
GenericName=关机与重启
Comment=一键关机或重启系统
Comment[en]=Shut down or restart the system
Exec=$BIN_DIR/$APP_ID
TryExec=$BIN_DIR/$APP_ID
Icon=$APP_ID
Terminal=false
Categories=System;
Keywords=shutdown;poweroff;reboot;restart;power;关机;重启;电源;
StartupNotify=true
EOF

if command -v update-desktop-database >/dev/null; then
    update-desktop-database "$DESKTOP_DIR" 2>/dev/null || true
fi
if command -v gtk-update-icon-cache >/dev/null; then
    gtk-update-icon-cache -f -t "$PREFIX/share/icons/hicolor" 2>/dev/null || true
fi

echo "安装完成："
echo "  启动器   $BIN_DIR/$APP_ID"
echo "  桌面入口 $DESKTOP_DIR/$APP_ID.desktop"
echo
case ":$PATH:" in
    *":$BIN_DIR:"*) echo "在终端运行： power-menu" ;;
    *) echo "提示：$BIN_DIR 不在 PATH 中，可直接运行 $BIN_DIR/$APP_ID" ;;
esac
echo "也可以从「显示应用程序」中搜索“电源菜单”打开。"
