# 抖音视频下载服务 (DouYin Download)

这是一个基于 FastAPI 开发的抖音分享链接解析器与视频下载网站。

目前生产环境部署信息：

- **线上域名**：`https://douyin.lsh.indevs.in`
- **后台服务名称**：`douyin-download.service`
- **后端监听地址**：`127.0.0.1:8001`
- **Cloudflare 隧道路由**：`douyin.lsh.indevs.in -> http://127.0.0.1:8001`

---

## 功能特性

- 支持解析抖音分享文案以及分享短链接。
- 返回视频的标题、封面图片和可播放的视频无水印直链。
- 支持页面内的视频在线预览播放（已解决跨域和防盗链限制）。
- 支持直接打开或复制视频直链，以提升移动端用户的体验。
- 支持服务端代理下载（当中转服务器不可用或直链限流时，可选用此功能进行下载）。
- 仅在点击“下载保存”视频时进行访问码（ACCESS_CODE）的验证。
- 限制单个 IP 每日最大下载保存次数为 10 次。
- 限制单个视频文件最大下载体积为 300 MB。
- 可选提供 `douyin_cookie_str.txt` 文件，在某些被风控的情况下可显著提高视频解析的可靠性。

---

## 本地开发调试

安装 `uv` 依赖管理工具并同步环境：

```bash
uv sync
```

启动本地开发服务：

```bash
uv run uvicorn main:app --host 127.0.0.1 --port 8001 --reload
```

在浏览器中打开：

```text
http://127.0.0.1:8001
```

---

## 环境变量配置

在启动服务前，您可以通过配置环境变量来控制下载权限：

```text
ACCESS_CODE=您的自定义访问码
```

如果 `ACCESS_CODE` 留空或者未配置该环境变量，则系统将自动关闭下载视频时的访问码校验机制。

---

## 接口 (API) 说明

### 1. 解析抖音分享文案或链接
- **接口地址**：`POST /api/parse`
- **请求头**：`Content-Type: application/json`
- **请求体**：
  ```json
  {"text": "需要解析的抖音分享文案或短网址"}
  ```

### 2. 检查当天剩余下载额度
- **接口地址**：`GET /api/download_check`

### 3. 通过服务端代理流下载或预览视频
- **下载接口**：`GET /api/download?download=true&url=<视频直链>`
- **预览接口**：`GET /api/download?download=false&url=<视频直链>`

---

## 线上 Systemd 服务部署

推荐的用户级 systemd 服务配置文件位于项目下的：

```text
deploy/douyin-download.service
```

在服务器上安装或更新该后台服务：

```bash
# 创建用户级 systemd 配置目录
mkdir -p ~/.config/systemd/user
# 复制配置文件
cp deploy/douyin-download.service ~/.config/systemd/user/douyin-download.service
# 重新加载守护进程并运行服务
systemctl --user daemon-reload
systemctl --user enable --now douyin-download.service
```

如果希望在 SSH 断开连接或用户注销后，服务依然能够保持后台运行，请运行以下命令开启用户常驻：

```bash
sudo loginctl enable-linger "$USER"
```

---

## Cloudflare Tunnel 穿透配置

Cloudflare 客户端隧道配置文件（Ingress）中应包含以下映射规则：

```yaml
- hostname: douyin.lsh.indevs.in
  service: http://127.0.0.1:8001
```

并在 Cloudflare 控制台的 DNS 记录中，将域名 `douyin.lsh.indevs.in` 的 CNAME 代理指向对应的 Tunnel 隧道目标。

---

## 服务器运行备注

目前 Google Cloud VM 虚拟机的环境说明：

- **项目所在目录**：`/home/li923745997/douyin-download`
- **环境依赖**：由 `uv` 统一进行包管理与环境隔离。
- **服务监听端口**：`8001`
- **外网穿透**：通过与其它下载站点共享的相同 Cloudflare Tunnel 进程暴露在外网。

---

## 安全防护控制

- 限制只有输入正确的访问码才可以触发服务器端代理下载。
- 对每个客户端 IP 实施每日下载次数额度限制。
- 设定了 300 MB 的单次下载文件最大体积上限。
- 建议在小内存的云服务器实例上，根据 systemd 限制配置保守的 CPU 与内存上限。

---

## 免责声明

本项目仅供个人学术研究和开发测试使用。请在使用本工具下载媒体内容时，遵守当地法律法规，并确保您对下载的内容拥有合法的授权或使用权利。
