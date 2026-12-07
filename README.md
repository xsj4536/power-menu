# 电源菜单（Power Menu）

一个很小的 Linux 桌面小工具：点开就有 **关机** 和 **重启** 两个按钮，点一下即可完成关机或重启。

![界面截图](docs/screenshot.png)

- 原生 GTK3 界面，无第三方依赖（Ubuntu / Debian / Fedora 等自带 `python3-gi` 即可）
- 执行前有二次确认，默认焦点在“取消”，避免误触
- 三级执行回退：`systemctl` → logind D-Bus → `pkexec`，兼容不同权限配置
- 也可在终端里直接调用，便于写脚本或绑定快捷键

## 安装

**方式一：下载安装包（推荐）**

从 [Releases](https://github.com/xsj4536/power-menu/releases/latest) 下载 `power-menu_1.0.0_all.deb`，然后：

```bash
sudo apt install ./power-menu_1.0.0_all.deb
```

**方式二：从源码安装到当前用户（无需 root）**

```bash
git clone https://github.com/xsj4536/power-menu.git
cd power-menu
./install.sh
```

安装后可以从「显示应用程序」搜索 **电源菜单** 打开，或在终端运行 `power-menu`。

卸载：

```bash
./install.sh --uninstall      # 源码安装方式
sudo apt remove power-menu    # deb 安装方式
```

## 直接运行（免安装）

```bash
./power_menu.py
```

## 命令行用法

```bash
power-menu -a poweroff        # 关机（会要求输入 yes 确认）
power-menu -a reboot -y       # 重启，跳过确认
power-menu -a poweroff -n     # 只打印将执行的命令，不真正执行
```

## 打包成 .deb 分享

```bash
./build-deb.sh
```

产物（`dist/` 目录）：

| 文件 | 说明 |
| --- | --- |
| `power-menu_1.0.0_all.deb` | 安装包，约 8 KB，架构 `all` |
| `power-menu_1.0.0_all.deb.sha256` | 校验值，分享时可一并附上 |

安装：

```bash
sudo apt install ./dist/power-menu_1.0.0_all.deb   # 自动补齐依赖
```

卸载：

```bash
sudo apt remove power-menu
```

包信息：软件名 `power-menu`，依赖 `python3`、`python3-gi`、`gir1.2-gtk-3.0`，
附带桌面入口、图标、man 手册（`man power-menu`）。适用于 Debian / Ubuntu 及衍生版。

> 分发给别人时对方可能看到“未签名软件包”的提示，这是本地自行打包的正常现象；
> 可对照 `.sha256` 校验文件完整性。

## 权限说明

在本地活动会话中，systemd-logind + polkit 默认允许当前用户关机 / 重启，因此正常使用不会弹出密码框。
如果系统策略较严格，程序会自动回退到 `pkexec`，此时弹出一次认证对话框即可。

如果全部方式都失败，可在终端验证：

```bash
systemctl poweroff      # 或 reboot
```

## 窗口位置

GNOME 的 Wayland 会话不允许应用自行决定窗口位置，新窗口默认会出现在左上角。
程序检测到系统带有 XWayland 时会自动使用 X11 后端（`GDK_BACKEND=x11`），
从而让窗口在屏幕正中央打开（多显示器时居中于主显示器）。
如果你自己显式设置了 `GDK_BACKEND`，程序不会覆盖你的设置。

## 绑定快捷键（可选）

GNOME：设置 → 键盘 → 自定义快捷键 → 新增，命令填 `power-menu`。

## 文件说明

| 文件 | 说明 |
| --- | --- |
| `power_menu.py` | 主程序（图形界面 + 命令行） |
| `install.sh` | 安装 / 卸载脚本（安装到 `~/.local`，无需 root） |
| `build-deb.sh` | 生成 `.deb` 安装包 |
| `power-menu.svg` | 应用图标 |
| `LICENSE` | MIT 许可证 |
| `dist/` | 打包产物 |
