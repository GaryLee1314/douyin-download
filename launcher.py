# -*- coding: utf-8 -*-
"""
抖音视频下载 - 本地启动器与系统托盘管理程序
核心功能：
1. 专属独立端口（默认 8002，避开 Video Download 等项目的 8001 端口）
2. 严格服务指纹校验（检查 HTML 是否为抖音下载界面，杜绝串台至其他下载器）
3. 自动以 Edge/Chrome 独立应用模式唤起（--app 参数，无地址栏、无标签页，体验如同原生桌面软件）
4. 系统托盘常驻，支持随时唤起与退出后台服务
"""

import os
import sys
import time
import socket
import shutil
import subprocess
import threading
import webbrowser
import urllib.request
from pathlib import Path

# 切换工作目录至项目根目录，确保相对路径准确
PROJECT_DIR = Path(__file__).parent.resolve()
os.chdir(PROJECT_DIR)

import pystray
from PIL import Image

# ─────────────────── 基础配置 ───────────────────
SERVER_HOST = "127.0.0.1"
DEFAULT_PORT = 8002  # 专属独立端口，绝不与 Video Download 的 8001 冲突
APP_TITLE = "抖音视频下载"

# ─────────────────── 全局状态 ───────────────────
_active_port: int = DEFAULT_PORT
_server_process: subprocess.Popen | None = None
_tray_icon: pystray.Icon | None = None


def _is_port_open(port: int) -> bool:
    """检查指定端口是否有 TCP 监听"""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.3)
        return s.connect_ex((SERVER_HOST, port)) == 0


def _is_douyin_service(port: int) -> bool:
    """严格服务指纹校验：确认指定端口上运行的是否为本项目真实的【抖音视频下载】服务"""
    try:
        url = f"http://{SERVER_HOST}:{port}/"
        req = urllib.request.Request(url, headers={"User-Agent": "DouyinHealthProbe"})
        with urllib.request.urlopen(req, timeout=1.2) as resp:
            if resp.status == 200:
                html = resp.read(4096).decode("utf-8", errors="ignore")
                # 检查页面是否包含本项目的特征标记
                return ("BM douyin Download" in html) or ("抖音视频下载" in html)
    except Exception:
        pass
    return False


def _find_available_douyin_port() -> int:
    """确定最终使用的端口：若已有本服务在运行则复用，否则寻找可用空闲端口"""
    global _active_port

    # 优先检查默认端口 8002
    if _is_port_open(DEFAULT_PORT):
        if _is_douyin_service(DEFAULT_PORT):
            # 8002 已经是抖音下载服务，直接复用
            _active_port = DEFAULT_PORT
            return _active_port
        # 8002 被其他无关服务占用，寻找后续可用端口
        for port in range(8003, 8020):
            if not _is_port_open(port):
                _active_port = port
                return _active_port
            if _is_douyin_service(port):
                _active_port = port
                return _active_port

    _active_port = DEFAULT_PORT
    return _active_port


def _start_server() -> None:
    """在后台静默启动本项目的 uvicorn 服务（完全无命令行黑框）"""
    global _server_process, _active_port

    port = _find_available_douyin_port()

    # 如果当前端口上已运行着本项目的抖音服务，无需重复启动子进程
    if _is_douyin_service(port):
        return

    # 优先使用当前虚拟环境中的 Python 执行
    venv_python = PROJECT_DIR / ".venv" / "Scripts" / "python.exe"
    if venv_python.exists():
        cmd = [
            str(venv_python),
            "-m", "uvicorn",
            "main:app",
            "--host", SERVER_HOST,
            "--port", str(port),
        ]
    else:
        cmd = [
            "uv", "run", "python", "-m", "uvicorn",
            "main:app",
            "--host", SERVER_HOST,
            "--port", str(port),
        ]

    # Windows 专属：CREATE_NO_WINDOW 隐藏控制台黑框
    CREATE_NO_WINDOW = 0x08000000

    log_path = PROJECT_DIR / "local-uvicorn.log"
    log_file = open(log_path, "a", encoding="utf-8", errors="replace")

    _server_process = subprocess.Popen(
        cmd,
        cwd=str(PROJECT_DIR),
        creationflags=CREATE_NO_WINDOW,
        stdout=log_file,
        stderr=subprocess.STDOUT,
    )


def _find_app_browser() -> Path | None:
    """寻找本地安装的 Microsoft Edge 或 Google Chrome 路径"""
    # 优先 Microsoft Edge
    edge_candidates = [
        Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) / "Microsoft" / "Edge" / "Application" / "msedge.exe",
        Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Microsoft" / "Edge" / "Application" / "msedge.exe",
        Path(os.environ.get("LocalAppData", "")) / "Microsoft" / "Edge" / "Application" / "msedge.exe",
    ]
    for path in edge_candidates:
        if path.exists():
            return path

    which_edge = shutil.which("msedge")
    if which_edge:
        return Path(which_edge)

    # 备选 Google Chrome
    chrome_candidates = [
        Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Google" / "Chrome" / "Application" / "chrome.exe",
        Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) / "Google" / "Chrome" / "Application" / "chrome.exe",
        Path(os.environ.get("LocalAppData", "")) / "Google" / "Chrome" / "Application" / "chrome.exe",
    ]
    for path in chrome_candidates:
        if path.exists():
            return path

    which_chrome = shutil.which("chrome")
    if which_chrome:
        return Path(which_chrome)

    return None


def open_client_window() -> None:
    """以独立应用窗口（App Mode）唤起抖音下载界面，体验如同原生桌面软件，绝非浏览器标签页"""
    global _active_port
    server_url = f"http://{SERVER_HOST}:{_active_port}"

    browser_exe = _find_app_browser()
    if browser_exe:
        try:
            # --app 参数会以极简原生独立窗口模式运行（无地址栏、无标签栏、无导航栏）
            subprocess.Popen([str(browser_exe), f"--app={server_url}"])
            return
        except Exception:
            pass

    # 若无支持的浏览器，安全回退至系统默认浏览器
    webbrowser.open(server_url)


def _wait_and_open_client() -> None:
    """等待后台服务准备就绪并完成指纹确认后，自动唤起独立应用窗口"""
    global _active_port
    server_url = f"http://{SERVER_HOST}:{_active_port}"

    for _ in range(40):
        if _is_douyin_service(_active_port):
            open_client_window()
            return
        time.sleep(0.4)

    # 若超时，依然尝试打开当前端口
    open_client_window()


def _load_tray_icon_image() -> Image.Image:
    """加载托盘图标图像，优先使用全新的高清 app_icon.ico"""
    ico_path = PROJECT_DIR / "app_icon.ico"
    fallback_ico = PROJECT_DIR / "icon.ico"
    cat_png = PROJECT_DIR / "static" / "Cat.png"

    for path in (ico_path, fallback_ico, cat_png):
        if path.exists():
            try:
                return Image.open(path)
            except Exception:
                pass

    return Image.new("RGBA", (64, 64), (18, 20, 26, 255))


# ─────────────────── 托盘菜单交互事件 ───────────────────

def _on_open_client(icon: pystray.Icon, item: pystray.MenuItem) -> None:
    """菜单点击：打开独立应用主界面"""
    open_client_window()


def _on_open_browser(icon: pystray.Icon, item: pystray.MenuItem) -> None:
    """菜单点击：在普通浏览器中打开"""
    webbrowser.open(f"http://{SERVER_HOST}:{_active_port}")


def _on_open_folder(icon: pystray.Icon, item: pystray.MenuItem) -> None:
    """菜单点击：打开项目根目录"""
    os.startfile(str(PROJECT_DIR))


def _on_quit(icon: pystray.Icon, item: pystray.MenuItem) -> None:
    """退出托盘常驻，并终止后台服务进程"""
    global _server_process
    icon.stop()

    if _server_process and _server_process.poll() is None:
        _server_process.terminate()
        try:
            _server_process.wait(timeout=3)
        except subprocess.TimeoutExpired:
            _server_process.kill()

    os._exit(0)


# ─────────────────── 主程序入口 ───────────────────

def main() -> None:
    global _tray_icon

    # 1. 启动本项目的后台服务（专属端口 + 指纹验证）
    _start_server()

    # 2. 异步检测服务健康并唤起独立原生应用窗口
    threading.Thread(target=_wait_and_open_client, daemon=True).start()

    # 3. 初始化并运行系统托盘（在主线程中运行事件循环）
    icon_image = _load_tray_icon_image()
    menu = pystray.Menu(
        pystray.MenuItem("🚀 打开抖音下载", _on_open_client, default=True),
        pystray.MenuItem("🌐 浏览器打开", _on_open_browser),
        pystray.MenuItem("📁 打开项目目录", _on_open_folder),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem("❌ 退出程序", _on_quit),
    )

    _tray_icon = pystray.Icon(
        name="DouYinDownLoader",
        icon=icon_image,
        title=f"{APP_TITLE} (端口 {_active_port})\n双击打开主界面",
        menu=menu,
    )

    _tray_icon.run()


if __name__ == "__main__":
    main()
