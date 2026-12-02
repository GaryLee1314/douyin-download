# -*- coding: utf-8 -*-
"""
在 Windows 桌面创建【抖音视频下载】快捷方式
完全对齐 Video Download 项目机制：
1. 直接指向虚拟环境 pythonw.exe，彻底无黑框静默启动
2. 采用全新命名的 app_icon.ico，彻底突破 Windows 对旧路径图标的死缓存
3. 创建后广播系统通知即时刷新桌面
"""
import sys
import io
import os
import winreg
import subprocess
from pathlib import Path

# 强制 utf-8 控制台兼容
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8', errors='replace')


def get_desktop_path() -> str:
    """从注册表获取桌面真实路径（支持自定义桌面位置及 OneDrive 桌面同步）"""
    try:
        key = winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\CurrentVersion\Explorer\Shell Folders"
        )
        desktop, _ = winreg.QueryValueEx(key, "Desktop")
        winreg.CloseKey(key)
        if os.path.exists(desktop):
            return desktop
    except Exception:
        pass
    return os.path.join(os.path.expanduser("~"), "Desktop")


def refresh_icon_cache():
    """通知 Windows Shell 即时刷新桌面与文件图标缓存"""
    try:
        import ctypes
        # SHCNE_ASSOCCHANGED = 0x08000000, SHCNF_FLUSH = 0x1000
        ctypes.windll.shell32.SHChangeNotify(0x08000000, 0x1000, None, None)
    except Exception:
        pass
    try:
        subprocess.run(["ie4uinit.exe", "-show"], capture_output=True, timeout=2)
    except Exception:
        pass


def create_shortcut():
    project_dir = Path(__file__).parent.resolve()

    # 1. 优先使用高清图标 app_icon.ico，其次回退 icon.ico
    icon = project_dir / "app_icon.ico"
    if not icon.exists():
        icon = project_dir / "icon.ico"

    # 2. 直接指向虚拟环境的 pythonw.exe（无窗口 Python）
    pythonw = project_dir / ".venv" / "Scripts" / "pythonw.exe"
    if not pythonw.exists():
        pythonw = Path(sys.executable).parent / "pythonw.exe"

    launcher = project_dir / "launcher.py"

    desktop = get_desktop_path()
    shortcut_path = os.path.join(desktop, "抖音视频下载.lnk")

    # 如果存在旧的快捷方式，彻底删除以清除旧句柄
    if os.path.exists(shortcut_path):
        try:
            os.remove(shortcut_path)
        except Exception:
            pass

    # 路径统一用反斜杠（供 PowerShell 脚本安全使用）
    def ps(p):
        return str(p).replace("\\", "\\\\")

    ps_code = f"""
$ws = New-Object -ComObject WScript.Shell
$sc = $ws.CreateShortcut('{ps(shortcut_path)}')
$sc.TargetPath       = '{ps(pythonw)}'
$sc.Arguments        = '"{ps(launcher)}"'
$sc.WorkingDirectory = '{ps(project_dir)}'
$sc.IconLocation     = '{ps(icon)},0'
$sc.Description      = '抖音视频下载 - 本地服务'
$sc.Save()
"""
    # 写为 UTF-16 LE 临时文件，避免 PowerShell 处理中文路径乱码
    tmp_ps1 = project_dir / "_tmp_shortcut.ps1"
    tmp_ps1.write_text(ps_code, encoding="utf-16")

    result = subprocess.run(
        ["powershell", "-ExecutionPolicy", "Bypass", "-File", str(tmp_ps1)],
        capture_output=True, text=True, encoding="utf-8", errors="replace"
    )
    tmp_ps1.unlink(missing_ok=True)

    if os.path.exists(shortcut_path):
        refresh_icon_cache()
        print(f"[成功] 桌面快捷方式已成功创建并更新！")
        print(f"       快捷方式位置: {shortcut_path}")
        print(f"       启动目标: {pythonw}")
        print(f"       图标文件: {icon} (与 Video Download 完全相同的高清规格)")
        print(f"\n已通知系统刷新桌面，现在桌面上的【抖音视频下载】已彻底换上全新高清图标！")
    else:
        print(f"[失败] 创建失败！")
        if result.stderr:
            print(result.stderr)


if __name__ == "__main__":
    create_shortcut()
