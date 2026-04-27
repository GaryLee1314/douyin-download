# DouYinDownLoad

基于 FastAPI 的抖音分享链接解析与视频下载站点。

## 当前能力

- 解析抖音分享文本中的短链，返回可播放直链、封面、标题
- 页面内视频预览（通过后端代理，避免直连跨域/防盗链问题）
- 下载接口支持重试与临时文件校验（不做持久缓存）
- 标题优先从分享文案提取，失败时回退到接口字段

## 技术栈

- Backend: FastAPI + httpx + uvicorn
- Frontend: 原生 HTML/CSS/JS（`/static`）

## 快速启动

1. 安装依赖

```bash
uv sync
```

2. 启动服务

```bash
uv run uvicorn main:app --host 127.0.0.1 --port 8001
```

3. 打开页面

- [http://127.0.0.1:8001](http://127.0.0.1:8001)

## 目录结构

```text
DouYinDownLoad/
├── main.py
├── pyproject.toml
├── static/
│   ├── index.html
│   ├── style.css
│   └── script.js
└── README.md
```

## 接口

- `POST /api/parse`
  - Body: `{"text":"抖音分享文本或短链"}`
- `GET /api/download?download=false&url=<视频URL>`
  - 预览代理流
- `GET /api/download?download=true&url=<视频URL>`
  - 下载文件流

## 说明

- `douyin_cookie_str.txt` 可选，用于提升部分场景的解析稳定性（本地私有配置，不建议入库）。
- 项目仅用于技术研究和学习，请遵守平台条款与当地法律法规。
