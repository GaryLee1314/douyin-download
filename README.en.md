# DouYin Download (Watermark-Free Local Extractor)

[简体中文](./README.md) | **English**

> A local watermark-free Douyin (Chinese TikTok) video extractor and desktop downloader built with FastAPI and async stream verification. Supports share-text parsing, in-page preview, and direct local MP4 downloads.

![DouYin Download Preview](./assets/preview.jpg)

---

## Key Features

- **Ready Out of the Box Locally**: No access code or daily download quota required—launch and download freely.
- **Desktop System Tray Experience**: Includes `launcher.py` system tray manager and standalone Edge/Chrome app window mode (runs on port `8002` by default to avoid conflicting with other local downloaders).
- **Multi-Strategy High-Speed Extraction**:
  - Automatically extracts short URLs from Douyin share text and resolves redirects;
  - Dynamically registers anonymous `ttwid` guest credentials without requiring user login;
  - Concurrently tries `RENDER_DATA` HTML extraction, `iesdouyin` mobile fallback, and item detail APIs to retrieve video URLs, titles, and covers.
- **Anti-Hotlink Preview & Verified Downloads**:
  - Built-in local proxy preview endpoint supporting HTTP `Range` streaming;
  - Probes `ftyp` MP4 file headers and supports resumable downloads with automatic retries (up to 2 GB per file by default) and temporary file cleanup.
- **Optional Cookies Enhancement**: You may optionally place `douyin_cookie_str.txt` in the project root for heavily rate-limited or login-gated content.

---

## Tech Stack

- **Backend**: Python `>= 3.12`, FastAPI, Uvicorn, HTTPX
- **Package & Environment Management**: `uv`
- **Desktop Tray Integration**: `pystray`, `Pillow`
- **Frontend**: Vanilla HTML / CSS / JavaScript

---

## Local Setup & Usage

### 1. Prerequisites

- **Python**: `>= 3.12` (recommended to let [`uv`](https://docs.astral.sh/uv/) manage the Python runtime and virtual environment)

### 2. Clone & Install Dependencies

```bash
git clone https://github.com/GaryLee1314/douyin-download.git
cd douyin-download

# Sync dependencies
uv sync
```

### 3. Launch Locally

#### Option 1: Desktop System Tray Mode (Recommended on Windows)

```powershell
# Launch the tray manager and standalone app window (default port: 8002)
uv run python launcher.py
```

You can also double-click **`抖音下载器.vbs`** for silent startup (no console window), or run **`创建桌面快捷方式.bat`** to create a desktop shortcut with the app icon.

#### Option 2: Batch Script

Double-click **`启动本地服务.bat`** to launch the dev server at `http://127.0.0.1:8001`.

#### Option 3: CLI Development Mode

```bash
uv run python -m uvicorn main:app --host 127.0.0.1 --port 8001 --reload
```

Open `http://127.0.0.1:8001` (or `http://127.0.0.1:8002` in tray mode).

---

## Optional Local Configuration

### Using Cookies (Optional)

**No Cookies Required by Default**: Guest `ttwid` credentials are registered automatically for most public videos. For strictly gated links, create `douyin_cookie_str.txt` in the project root with your browser cookie string (ignored by `.gitignore`, read locally only).

### Environment Variables

| Variable | Default | Description |
| :--- | :--- | :--- |
| `MAX_DOWNLOAD_BYTES` | `2147483648` | Maximum allowed file size per download in bytes (default: 2 GB) |

---

## For AI Agents (Usage & Integration)

This repository can be used directly as a local tool by **AI Agents** (such as **Claude Code, OpenAI Codex, Manus, Muse, Cursor, OpenClaw**, etc.) to parse Douyin share links and download watermark-free MP4 files locally.

### Local HTTP API Workflow

After starting the local server (e.g., `uv run python -m uvicorn main:app --host 127.0.0.1 --port 8002`):

1. **Parse a Douyin share text or URL**

   ```http
   POST http://127.0.0.1:8002/api/parse
   Content-Type: application/json

   {
     "text": "Douyin share text or short URL"
   }
   ```

   The response contains `data.url` (watermark-free stream URL), `data.title`, and `data.cover`.

2. **Download the watermark-free MP4 locally**

   ```bash
   curl -L "http://127.0.0.1:8002/api/download?download=true&url=<url_encoded_data_url>" -o output.mp4
   ```

   > Set `download=false` if you only need a streaming preview proxy.

---

## Disclaimer

This project is intended solely for personal learning, technical research, and local testing. Please comply with platform terms of service and applicable local laws, and ensure you have proper authorization for any downloaded media.
