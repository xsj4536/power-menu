#!/usr/bin/env bash
# 构建 power-menu 的 .deb 安装包，产物输出到 dist/
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$HERE"

PKG="power-menu"
VERSION="1.0.0"
ARCH="all"
MAINTAINER="${MAINTAINER:-xsj <xsj@localhost>}"

BUILD="$HERE/build"
DIST="$HERE/dist"
OUT="$DIST/${PKG}_${VERSION}_${ARCH}.deb"

rm -rf "$BUILD"
mkdir -p "$BUILD/DEBIAN" \
         "$BUILD/usr/bin" \
         "$BUILD/usr/share/applications" \
         "$BUILD/usr/share/icons/hicolor/scalable/apps" \
         "$BUILD/usr/share/man/man1" \
         "$BUILD/usr/share/doc/$PKG"

# ---------- 程序与资源 ----------
install -m 755 power_menu.py "$BUILD/usr/bin/$PKG"
install -m 644 power-menu.svg \
    "$BUILD/usr/share/icons/hicolor/scalable/apps/$PKG.svg"
install -m 644 LICENSE "$BUILD/usr/share/doc/$PKG/copyright"

cat > "$BUILD/usr/share/applications/$PKG.desktop" <<EOF
[Desktop Entry]
Type=Application
Version=1.0
Name=电源菜单
Name[en]=Power Menu
GenericName=关机与重启
Comment=一键关机或重启系统
Comment[en]=Shut down or restart the system
Exec=$PKG
Icon=$PKG
Terminal=false
Categories=System;
Keywords=shutdown;poweroff;reboot;restart;power;关机;重启;电源;
StartupNotify=true
EOF

cat > "$BUILD/usr/share/doc/$PKG/changelog" <<EOF
$PKG ($VERSION) unstable; urgency=medium

  * 首个版本。
  * 图形界面提供“关机”“重启”两个按钮，执行前二次确认。
  * 支持 systemctl、logind D-Bus、pkexec 三级执行回退。
  * 在 GNOME Wayland 下自动使用 X11 后端，使窗口居中显示。

 -- $MAINTAINER  $(date -R)
EOF
gzip -9n "$BUILD/usr/share/doc/$PKG/changelog"

# ---------- man 手册 ----------
cat > "$BUILD/usr/share/man/man1/$PKG.1" <<'EOF'
.TH POWER-MENU 1 "2026-11-23" "power-menu 1.0.0" "User Commands"
.SH NAME
power-menu \- a tiny GTK3 app to power off or restart the system
.SH SYNOPSIS
.B power-menu
[\fB\-a\fR \fIpoweroff\fR|\fIreboot\fR] [\fB\-y\fR] [\fB\-n\fR]
.SH DESCRIPTION
.B power-menu
opens a small window with two buttons: 关机 (power off) and 重启 (restart).
A confirmation dialog is shown before anything is executed.
.PP
The program tries several methods in order: \fBsystemctl\fR, the
systemd\-logind D\-Bus interface, and finally \fBpkexec\fR. On a local active
session systemd\-logind normally authorizes power\-off and reboot without a
password prompt.
.PP
On GNOME Wayland sessions, where clients may not position their windows, the
program switches to the X11 backend (via XWayland) so that the window can be
centered on the primary monitor.
.SH OPTIONS
.TP
.BR \-a ", " \-\-action " " \fIpoweroff\fR|\fIreboot\fR
Run the action directly in the terminal instead of opening the window.
.TP
.BR \-y ", " \-\-yes
Do not ask for confirmation in terminal mode.
.TP
.BR \-n ", " \-\-dry\-run
Print the commands that would be executed, then exit.
.TP
.BR \-V ", " \-\-version
Print the version and exit.
.SH EXAMPLES
.TP
power-menu
Open the graphical window.
.TP
power-menu \-a reboot \-y
Restart the system immediately.
.TP
power-menu \-a poweroff \-n
Show which commands would be used to power off.
.SH FILES
.TP
.I /usr/share/applications/power-menu.desktop
Desktop entry, also available from the application grid as 电源菜单.
.SH AUTHOR
xsj <xsj@localhost>
EOF
gzip -9n "$BUILD/usr/share/man/man1/$PKG.1"

# ---------- 统一权限 ----------
find "$BUILD" -type d -exec chmod 755 {} +
chmod 755 "$BUILD/usr/bin/$PKG"
chmod 644 "$BUILD/usr/share/applications/$PKG.desktop" \
          "$BUILD/usr/share/icons/hicolor/scalable/apps/$PKG.svg" \
          "$BUILD/usr/share/doc/$PKG/copyright" \
          "$BUILD/usr/share/doc/$PKG/changelog.gz" \
          "$BUILD/usr/share/man/man1/$PKG.1.gz"

# ---------- 维护者脚本 ----------
cat > "$BUILD/DEBIAN/postinst" <<'EOF'
#!/bin/sh
set -e
if command -v update-desktop-database >/dev/null 2>&1; then
    update-desktop-database -q /usr/share/applications || true
fi
if command -v gtk-update-icon-cache >/dev/null 2>&1; then
    gtk-update-icon-cache -q -t -f /usr/share/icons/hicolor || true
fi
exit 0
EOF
cp "$BUILD/DEBIAN/postinst" "$BUILD/DEBIAN/postrm"
chmod 755 "$BUILD/DEBIAN/postinst" "$BUILD/DEBIAN/postrm"

# ---------- 控制信息 ----------
INSTALLED_SIZE=$(du -sk --exclude=DEBIAN "$BUILD" | cut -f1)
cat > "$BUILD/DEBIAN/control" <<EOF
Package: $PKG
Version: $VERSION
Architecture: $ARCH
Maintainer: $MAINTAINER
Installed-Size: $INSTALLED_SIZE
Section: utils
Priority: optional
Depends: python3 (>= 3.8), python3-gi, gir1.2-gtk-3.0
Recommends: systemd, policykit-1
Description: 一键关机 / 重启的桌面小程序
 电源菜单是一个小巧的 GTK3 程序，窗口内提供“关机”和“重启”
 两个按钮，执行前需要二次确认。
 .
 支持 systemctl、systemd-logind D-Bus 与 pkexec 三级回退，
 在 GNOME / KDE 等主流桌面环境下无需输入密码即可关机或重启。
EOF
chmod 644 "$BUILD/DEBIAN/control"

# ---------- 打包 ----------
mkdir -p "$DIST"
dpkg-deb --root-owner-group --build "$BUILD" "$OUT" >/dev/null
( cd "$DIST" && sha256sum "$(basename "$OUT")" > "$(basename "$OUT").sha256" )

echo "构建完成：$OUT"
echo "校验文件：  $OUT.sha256"
echo
dpkg-deb --info "$OUT"
