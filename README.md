# 抖音视频无水印下载工具 (DouYin Download)

**简体中文** | [English](./README.en.md)

> 基于 FastAPI 与异步流式校验构建的抖音无水印视频本地解析与桌面下载工具，支持分享口令提取、页面在线预览与无水印高清直下。

![抖音视频下载工具界面预览](./assets/preview.jpg)

---

## 核心特性

- **本地开箱即用**：免访问码、无每日次数限制，打开即用。
- **桌面级托盘体验**：内置 `launcher.py` 系统托盘管理程序与 Edge/Chrome 独立应用窗口模式（默认专属端口 `8002`，避免与其他本地下载工具端口冲突）。
- **多策略高速解析**：
  - 自动从抖音分享文案中提取短链并完成重定向追踪；
  - 动态注册匿名 `ttwid` 游客凭证，无需登录即可解析大多数公开视频与图文；
  - 并发尝试网页 `RENDER_DATA` 解析、`iesdouyin` 页面嗅探与详情接口兜底，自动补全视频标题与封面。
- **防盗链在线预览与断点续传下载**：
  - 内置本地代理预览通道（支持 `Range` 分片加载）；
  - 下载前自动探测 `ftyp` MP4 文件头，支持断点续传重试（单文件默认上限 `2 GB`），并在完成后自动清理临时文件。
- **可选 Cookies 增强**：如遇极少数严格风控视频，可在项目根目录放入 `douyin_cookie_str.txt` 提升成功率。

---

## 技术栈

- **后端框架**：Python `>= 3.12`、FastAPI、Uvicorn、HTTPX
- **包与环境管理**：`uv`
- **桌面托盘集成**：`pystray`、`Pillow`
- **前端界面**：原生 HTML / CSS / JavaScript

---

## 本地运行指南

### 1. 环境准备

- **Python**：`>= 3.12`（推荐使用 [`uv`](https://docs.astral.sh/uv/) 自动配置 Python 与虚拟环境）

### 2. 克隆仓库并安装依赖

```bash
git clone https://github.com/GaryLee1314/douyin-download.git
cd douyin-download

# 同步依赖
uv sync
```

### 3. 启动本地应用

#### 方式一：桌面托盘模式启动（Windows 推荐）

```powershell
# 启动系统托盘常驻服务并自动打开独立应用窗口（默认端口 8002）
uv run python launcher.py
```

也可以直接双击根目录的 **`抖音下载器.vbs`** 静默启动（无控制台黑框），或运行 **`创建桌面快捷方式.bat`** 在桌面生成【抖音视频下载】应用图标。

#### 方式二：批处理脚本启动

双击根目录的 **`启动本地服务.bat`**，在本地 `127.0.0.1:8001` 启动开发服务器并在浏览器打开。

#### 方式三：命令行启动

```bash
uv run python -m uvicorn main:app --host 127.0.0.1 --port 8001 --reload
```

启动后访问 `http://127.0.0.1:8001`（托盘模式为 `http://127.0.0.1:8002`）。

---

## 本地可选配置

### 使用 Cookies（可选）

**默认无需 Cookies**，程序会自动动态注册游客 `ttwid` 解析大部分公开视频。若遇到极少数需要登录态或严格风控的视频，可在项目根目录创建 `douyin_cookie_str.txt` 并填入浏览器中的 Cookie 字符串（该文件已被 `.gitignore` 忽略，仅在本地读取）。

### 环境变量

| 变量名 | 默认值 | 说明 |
| :--- | :--- | :--- |
| `MAX_DOWNLOAD_BYTES` | `2147483648` | 单次允许下载的最大文件体积（字节，默认 2 GB） |

---

## 给 AI Agent 的使用声明与接入指南

本项目可作为本地工具链直接供各类 **AI Agent**（如 **Claude Code、OpenAI Codex、Manus、Muse、Cursor、OpenClaw** 等）调用，实现抖音无水印视频的自动化解析与本地保存。

### 本地 HTTP API 调用流程

启动本地服务（例如 `uv run python -m uvicorn main:app --host 127.0.0.1 --port 8002`）后，按以下两步调用即可：

1. **解析抖音分享文案或链接**

   ```http
   POST http://127.0.0.1:8002/api/parse
   Content-Type: application/json

   {
     "text": "粘贴包含抖音链接的分享文案或短网址"
   }
   ```

   返回 JSON 中的 `data.url` 为无水印播放直链，`data.title` 为视频标题，`data.cover` 为封面图地址。

2. **下载无水印 MP4 到本地**

   ```bash
   curl -L "http://127.0.0.1:8002/api/download?download=true&url=<URL编码后的data.url>" -o output.mp4
   ```

   > 若仅需在线分片预览流，可将参数改为 `download=false`。

---

## 免责声明

本项目仅供个人技术学习、研究与本地开发测试使用。请在使用过程中严格遵守相关平台服务条款及当地法律法规，确保对所下载内容拥有合法使用权限，切勿用于侵权或未授权商业分发。
