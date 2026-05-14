# DouYin Download

A FastAPI-based Douyin share-link parser and video download site.

Current production deployment:

- Production domain: `https://douyin.lsh.indevs.in`
- Backend service: `douyin-download.service`
- Backend listen address: `127.0.0.1:8001`
- Cloudflare Tunnel route: `douyin.lsh.indevs.in -> http://127.0.0.1:8001`

## Features

- Parses Douyin share text and short links.
- Returns title, cover image, and playable video URL.
- Supports in-page video preview.
- Supports direct video open/copy for better mobile behavior.
- Supports server-side download proxy when direct download is not available.
- Access code is required only when downloading.
- Per-IP daily download limit: 10 downloads.
- Maximum video file size: 300 MB.
- Optional `douyin_cookie_str.txt` can improve parsing reliability in some cases.

## Local Development

Install dependencies:

```bash
uv sync
```

Run the app:

```bash
uv run uvicorn main:app --host 127.0.0.1 --port 8001 --reload
```

Open:

```text
http://127.0.0.1:8001
```

## Environment Variables

Production uses:

```text
ACCESS_CODE=hua
```

If `ACCESS_CODE` is empty, download access-code validation is disabled.

## API

Parse a Douyin share URL or share text:

```http
POST /api/parse
Content-Type: application/json

{"text":"Douyin share text or URL"}
```

Check download quota:

```http
GET /api/download_check
```

Download or preview through the backend proxy:

```http
GET /api/download?download=true&url=<video-url>
GET /api/download?download=false&url=<video-url>
```

## Production Service

The recommended user-level systemd service file is:

```text
deploy/douyin-download.service
```

Install or update it on the server:

```bash
mkdir -p ~/.config/systemd/user
cp deploy/douyin-download.service ~/.config/systemd/user/douyin-download.service
systemctl --user daemon-reload
systemctl --user enable --now douyin-download.service
```

If the service should keep running after logout:

```bash
sudo loginctl enable-linger "$USER"
```

## Cloudflare Tunnel

The tunnel ingress should include:

```yaml
- hostname: douyin.lsh.indevs.in
  service: http://127.0.0.1:8001
```

The Cloudflare DNS record should be a proxied CNAME to the tunnel target.

## Server Notes

Current Google Cloud VM setup:

- App directory: `/home/li923745997/douyin-download`
- Python dependencies managed by `uv`
- Service port: `8001`
- Exposed through the same Cloudflare Tunnel service as the other download site

## Safety Controls

- Access code required before download.
- Per-IP daily quota.
- 300 MB download size cap.
- Conservative systemd resource limits are recommended for small VM instances.

## Disclaimer

This project is for personal learning and testing. Use it only with content and platforms where you have the right to download media.
