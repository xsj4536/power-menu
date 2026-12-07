#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""快捷电源菜单：一键关机 / 重启。

用法:
    ./power_menu.py                         # 打开图形界面
    ./power_menu.py -a reboot               # 命令行直接重启（需确认）
    ./power_menu.py -a poweroff -y          # 命令行直接关机（跳过确认）
    ./power_menu.py -a poweroff -n          # 只打印将执行的命令，不执行
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import threading


def _x11_socket_exists() -> bool:
    display = os.environ.get("DISPLAY", "")
    if not display.startswith(":"):
        return True  # 非本地 :N 形式，交给 GDK 自己判断
    number = display[1:].split(".")[0]
    return os.path.exists("/tmp/.X11-unix/X%s" % number)


def _prefer_x11_backend() -> None:
    """Wayland 下客户端无权决定窗口位置，GNOME 会把新窗口放到左上角。

    如果系统有 XWayland（同时存在 WAYLAND_DISPLAY 与 DISPLAY），改用 X11 后端，
    这样 Gtk.WindowPosition.CENTER 才能真正让窗口居中。
    用户显式设置 GDK_BACKEND 时不干预；纯 Wayland 环境保持默认行为。
    """
    if os.environ.get("GDK_BACKEND"):
        return
    if (
        os.environ.get("WAYLAND_DISPLAY")
        and os.environ.get("DISPLAY")
        and _x11_socket_exists()
    ):
        os.environ["GDK_BACKEND"] = "x11"


_prefer_x11_backend()

try:
    import gi

    gi.require_version("Gtk", "3.0")
    gi.require_version("Gdk", "3.0")
    from gi.repository import Gdk, GLib, Gtk
except (ImportError, ValueError) as exc:  # pragma: no cover - 环境检查
    sys.stderr.write(
        "无法加载 GTK3 图形库：%s\n"
        "请安装依赖后重试：sudo apt install python3-gi gir1.2-gtk-3.0\n" % exc
    )
    raise SystemExit(1)

APP_TITLE = "电源菜单"
APP_ICON = "power-menu"
VERSION = "1.0.0"

# 每个操作提供多级执行方式，按顺序尝试，兼容不同发行版 / 权限配置
ACTIONS = {
    "poweroff": {
        "label": "关机",
        "hint": "关闭计算机",
        "doing": "正在关机…",
        "icons": [
            "system-shutdown-symbolic",
            "system-shutdown",
            "system-shutdown-panel",
        ],
        "systemctl": ["systemctl", "poweroff"],
        "logind": "PowerOff",
        "direct": "/usr/sbin/poweroff",
    },
    "reboot": {
        "label": "重启",
        "hint": "重新启动计算机",
        "doing": "正在重启…",
        "icons": [
            "system-restart-symbolic",
            "system-restart",
            "system-restart-panel",
            "system-shutdown-panel-restart",
            "view-refresh-symbolic",
        ],
        "systemctl": ["systemctl", "reboot"],
        "logind": "Reboot",
        "direct": "/usr/sbin/reboot",
    },
}

CSS = b"""
window {
    background-color: #faf8f5;
}
.power-title {
    font-size: 18px;
    font-weight: 700;
    color: #241f31;
}
.power-subtitle {
    font-size: 11px;
    color: #77767b;
}
.power-footer {
    font-size: 11px;
    color: #9a9996;
}
.status {
    font-size: 11px;
    color: #77767b;
}
.status.error {
    color: #c01c28;
}
button.power-btn {
    border-radius: 14px;
    border: 1px solid rgba(0, 0, 0, 0.10);
    padding: 18px 12px;
    background-image: none;
    box-shadow: 0 1px 3px rgba(0, 0, 0, 0.12);
}
button.power-btn:disabled {
    opacity: 0.45;
}
button.poweroff {
    background-color: #e01b24;
    border-color: #c01c28;
    color: #ffffff;
}
button.poweroff:hover {
    background-color: #c01c28;
}
button.poweroff:active {
    background-color: #a51d2d;
}
button.reboot {
    background-color: #3584e4;
    border-color: #266ebd;
    color: #ffffff;
}
button.reboot:hover {
    background-color: #1c71d8;
}
button.reboot:active {
    background-color: #1a5fb4;
}
.btn-label {
    font-size: 15px;
    font-weight: 700;
}
.btn-hint {
    font-size: 10px;
}
"""


def build_plan(action: dict) -> list[list[str]]:
    """按优先级生成可用的关机 / 重启命令列表。"""
    plan: list[list[str]] = []

    # 1) systemd：正常途径，活动会话下由 polkit 放行
    if shutil.which("systemctl"):
        plan.append(action["systemctl"])

    # 2) 直接调用 logind D-Bus 接口
    if shutil.which("dbus-send"):
        plan.append(
            [
                "dbus-send",
                "--system",
                "--print-reply",
                "--dest=org.freedesktop.login1",
                "/org/freedesktop/login1",
                "org.freedesktop.login1.Manager.%s" % action["logind"],
                "boolean:false",
            ]
        )

    # 3) 最后兜底：pkexec 提权执行（会弹出认证框）
    if shutil.which("pkexec") and os.path.exists(action["direct"]):
        plan.append(["pkexec", action["direct"]])

    return plan


def execute_plan(plan: list[list[str]]) -> tuple[bool, str]:
    """依次尝试执行命令，成功返回 (True, "")，全部失败返回 (False, 错误信息)。"""
    errors: list[str] = []
    for cmd in plan:
        try:
            proc = subprocess.run(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                timeout=30,
            )
        except Exception as exc:  # 文件不存在、超时等
            errors.append("%s: %s" % (" ".join(cmd), exc))
            continue

        if proc.returncode == 0:
            return True, ""

        detail = (proc.stderr or proc.stdout or "").strip().replace("\n", " ")
        errors.append("%s: %s" % (" ".join(cmd), detail or ("退出码 %d" % proc.returncode)))

    return False, "\n".join(errors)


def pick_icon(names: list[str]) -> str | None:
    theme = Gtk.IconTheme.get_default()
    for name in names:
        if theme.has_icon(name):
            return name
    return None


def is_x11_backend() -> bool:
    display = Gdk.Display.get_default()
    return display is not None and "X11" in type(display).__name__


class PowerMenu(Gtk.Window):
    def __init__(self) -> None:
        super().__init__(title=APP_TITLE)
        self.set_default_size(400, 300)
        self.set_resizable(False)
        self.set_position(Gtk.WindowPosition.CENTER)
        self.set_icon_name(APP_ICON)
        self.set_default_icon_name(APP_ICON)

        self._busy = False
        self._load_css()
        self._build_ui()

        self.connect("destroy", Gtk.main_quit)
        self.connect("key-press-event", self._on_key_press)

    # ---------- 界面 ----------
    def _load_css(self) -> None:
        provider = Gtk.CssProvider()
        provider.load_from_data(CSS)
        screen = Gdk.Screen.get_default()
        if screen is not None:
            Gtk.StyleContext.add_provider_for_screen(
                screen, provider, Gtk.STYLE_PROVIDER_PRIORITY_USER
            )

    def _build_ui(self) -> None:
        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self.add(outer)

        header = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
        for side in ("start", "end"):
            getattr(header, "set_margin_%s" % side)(24)
        header.set_margin_top(22)
        header.set_margin_bottom(16)

        title = Gtk.Label(label=APP_TITLE, xalign=0)
        title.get_style_context().add_class("power-title")
        header.pack_start(title, False, False, 0)

        subtitle = Gtk.Label(label="选择要执行的操作", xalign=0)
        subtitle.get_style_context().add_class("power-subtitle")
        header.pack_start(subtitle, False, False, 0)

        outer.pack_start(header, False, False, 0)

        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=14)
        row.set_homogeneous(True)
        row.set_margin_start(24)
        row.set_margin_end(24)
        self._buttons = {}
        for key in ("poweroff", "reboot"):
            button = self._make_button(key)
            self._buttons[key] = button
            row.pack_start(button, True, True, 0)
        outer.pack_start(row, False, False, 0)

        footer = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        footer.set_margin_start(26)
        footer.set_margin_end(26)
        footer.set_margin_top(16)
        footer.set_margin_bottom(14)

        self._status = Gtk.Label(label="", xalign=0)
        self._status.get_style_context().add_class("status")
        footer.pack_start(self._status, True, True, 0)

        hint = Gtk.Label(label="按 Esc 关闭窗口", xalign=1)
        hint.get_style_context().add_class("power-footer")
        footer.pack_end(hint, False, False, 0)

        outer.pack_start(footer, False, False, 0)
        self.show_all()
        GLib.idle_add(self._center_on_screen)

    def _center_on_screen(self) -> bool:
        """X11 下再显式居中一次（按主显示器），避免窗口管理器或尺寸变化导致偏移。"""
        if not is_x11_backend():
            return False
        display = Gdk.Display.get_default()
        if display is None:
            return False

        monitor = display.get_primary_monitor() or display.get_monitor(0)
        width, height = self.get_size()
        if monitor is not None:
            area = monitor.get_geometry()
        else:
            screen = self.get_screen()
            if screen is None:
                return False
            area = Gdk.Rectangle()
            area.x, area.y = 0, 0
            area.width, area.height = screen.get_width(), screen.get_height()

        self.move(
            max(0, area.x + (area.width - width) // 2),
            max(0, area.y + (area.height - height) // 2),
        )
        return False

    def _make_button(self, key: str) -> Gtk.Button:
        action = ACTIONS[key]
        button = Gtk.Button()
        button.set_relief(Gtk.ReliefStyle.NONE)
        button.set_tooltip_text(action["hint"])

        context = button.get_style_context()
        context.add_class("power-btn")
        context.add_class(key)

        inner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        icon_name = pick_icon(action["icons"])
        if icon_name:
            image = Gtk.Image.new_from_icon_name(icon_name, Gtk.IconSize.DIALOG)
            inner.pack_start(image, False, False, 0)

        label = Gtk.Label(label=action["label"])
        label.get_style_context().add_class("btn-label")
        inner.pack_start(label, False, False, 0)

        hint = Gtk.Label(label=action["hint"])
        hint.get_style_context().add_class("btn-hint")
        inner.pack_start(hint, False, False, 0)

        button.add(inner)
        button.connect("clicked", self._on_clicked, key)
        return button

    # ---------- 交互 ----------
    def _on_key_press(self, _widget, event) -> bool:
        if event.keyval == Gdk.KEY_Escape:
            if not self._busy:
                self.close()
            return True
        return False

    def _on_clicked(self, _button, key: str) -> None:
        if self._busy:
            return
        if not self._confirm(key):
            return
        self._start(key)

    def _confirm(self, key: str) -> bool:
        action = ACTIONS[key]
        dialog = Gtk.MessageDialog(
            transient_for=self,
            modal=True,
            destroy_with_parent=True,
            message_type=Gtk.MessageType.QUESTION,
            buttons=Gtk.ButtonsType.NONE,
            text="确定要%s吗？" % action["label"],
        )
        dialog.format_secondary_text("未保存的工作可能丢失，请先保存文件。")
        dialog.add_button("取消", Gtk.ResponseType.CANCEL)
        confirm = dialog.add_button(action["label"], Gtk.ResponseType.OK)
        confirm.get_style_context().add_class(
            "destructive-action" if key == "poweroff" else "suggested-action"
        )
        # 默认焦点放在“取消”上，避免误按回车
        dialog.set_default_response(Gtk.ResponseType.CANCEL)
        cancel = dialog.get_widget_for_response(Gtk.ResponseType.CANCEL)
        if cancel is not None:
            cancel.grab_focus()

        response = dialog.run()
        dialog.destroy()
        return response == Gtk.ResponseType.OK

    def _start(self, key: str) -> None:
        self._set_busy(True)
        self._set_status(ACTIONS[key]["doing"], error=False)
        threading.Thread(target=self._worker, args=(key,), daemon=True).start()

    def _worker(self, key: str) -> None:
        ok, detail = execute_plan(build_plan(ACTIONS[key]))
        GLib.idle_add(self._finish, key, ok, detail)

    def _finish(self, key: str, ok: bool, detail: str) -> bool:
        if ok:
            self._set_status(ACTIONS[key]["doing"], error=False)
            GLib.timeout_add(2000, Gtk.main_quit)
            return False

        self._set_busy(False)
        self._set_status("操作失败", error=True)
        dialog = Gtk.MessageDialog(
            transient_for=self,
            modal=True,
            destroy_with_parent=True,
            message_type=Gtk.MessageType.ERROR,
            buttons=Gtk.ButtonsType.CLOSE,
            text="%s失败" % ACTIONS[key]["label"],
        )
        dialog.format_secondary_text(
            (detail or "未知错误")
            + "\n\n可在终端中确认权限，或直接运行：sudo systemctl %s"
            % ("poweroff" if key == "poweroff" else "reboot")
        )
        dialog.run()
        dialog.destroy()
        return False

    def _set_busy(self, busy: bool) -> None:
        self._busy = busy
        for button in self._buttons.values():
            button.set_sensitive(not busy)

    def _set_status(self, text: str, error: bool) -> None:
        context = self._status.get_style_context()
        if error:
            context.add_class("error")
        else:
            context.remove_class("error")
        self._status.set_text(text)


def run_gui() -> int:
    PowerMenu()
    Gtk.main()
    return 0


def run_cli(key: str, assume_yes: bool, dry_run: bool) -> int:
    action = ACTIONS[key]
    plan = build_plan(action)
    if not plan:
        sys.stderr.write("未找到可用的命令（systemctl / dbus-send / pkexec 均不可用）\n")
        return 1

    if dry_run:
        print("将执行%s，候选命令：" % action["label"])
        for cmd in plan:
            print("  " + " ".join(cmd))
        return 0

    if not assume_yes:
        sys.stdout.write("即将%s，继续请输入 yes： " % action["label"])
        sys.stdout.flush()
        try:
            answer = input().strip().lower()
        except EOFError:
            answer = ""
        if answer != "yes":
            print("已取消")
            return 1

    ok, detail = execute_plan(plan)
    if ok:
        print(action["doing"])
        return 0

    sys.stderr.write("%s失败：\n%s\n" % (action["label"], detail))
    return 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="power-menu",
        description="快捷电源菜单：一键关机 / 重启",
    )
    parser.add_argument(
        "-a",
        "--action",
        choices=sorted(ACTIONS),
        help="不打开图形界面，直接执行关机（poweroff）或重启（reboot）",
    )
    parser.add_argument(
        "-y", "--yes", action="store_true", help="命令行模式下跳过确认"
    )
    parser.add_argument(
        "-n", "--dry-run", action="store_true", help="只打印将要执行的命令，不真正执行"
    )
    parser.add_argument(
        "-V", "--version", action="version", version="%(prog)s " + VERSION
    )
    args = parser.parse_args(argv)

    if args.action:
        return run_cli(args.action, args.yes, args.dry_run)
    return run_gui()


if __name__ == "__main__":
    sys.exit(main())
