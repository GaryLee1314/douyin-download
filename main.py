import asyncio
import hmac
import html
import os
import re
import tempfile
import time
import urllib.parse
import uuid
from pathlib import Path
from datetime import datetime
from collections import defaultdict
import threading
import traceback

import httpx
from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from starlette.background import BackgroundTask

UA_PC = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)
UA_MOBILE = (
    "Mozilla/5.0 (iPhone; CPU iPhone OS 16_0 like Mac OS X) "
    "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/16.0 Mobile/15E148 Safari/604.1"
)
REFERER = "https://www.douyin.com/"
PREVIEW_BOOTSTRAP_RANGE = "bytes=0-262143"
STREAM_CHUNK_SIZE = 64 * 1024
TMP_DIR = Path(tempfile.gettempdir()) / "douyin_download_tmp"

URL_PATTERN = re.compile(
    r"http[s]?://(?:[a-zA-Z0-9]|[$-_@.&+]|[!*\(\),]|(?:%[0-9a-fA-F][0-9a-fA-F]))+"
)
TRAILING_PUNCT = '.,;!?)"]}\'，。！？；）】》'

PLAY_URL_PATTERNS = [
    re.compile(r'"play_addr"\s*:\s*\{.*?"url_list"\s*:\s*\["([^"]+)"\]', re.S),
    re.compile(r'"play_addr_h264"\s*:\s*\{.*?"url_list"\s*:\s*\["([^"]+)"\]', re.S),
]
COVER_URL_PATTERNS = [
    re.compile(r'"origin_cover"\s*:\s*\{.*?"url_list"\s*:\s*\["([^"]+)"\]', re.S),
    re.compile(r'"dynamic_cover"\s*:\s*\{.*?"url_list"\s*:\s*\["([^"]+)"\]', re.S),
    re.compile(r'"cover"\s*:\s*\{.*?"url_list"\s*:\s*\["([^"]+)"\]', re.S),
]
POSTER_IMG_PATTERNS = [
    re.compile(r'<img[^>]+class="poster"[^>]+src="([^"]+)"', re.S),
    re.compile(r'<img[^>]+src="([^"]+)"[^>]+class="poster"', re.S),
]
TITLE_PATTERNS = [
    re.compile(r'<meta[^>]+property="og:title"[^>]+content="([^"]+)"', re.I),
    re.compile(r'<meta[^>]+name="twitter:title"[^>]+content="([^"]+)"', re.I),
    re.compile(r'"desc"\s*:\s*"([^"]+)"'),
    re.compile(r"<title>([^<]+)</title>", re.I),
]
FALLBACK_TITLE_RE = re.compile(r"_\d{10,}\s*$")
FALLBACK_TITLE_PREFIX = "抖音作品_"

app = FastAPI(title="抖音视频下载")
app.mount("/static", StaticFiles(directory="static"), name="static")

# 下载频次限制机制
DAILY_LIMIT = 10
MAX_DOWNLOAD_BYTES = 300 * 1024 * 1024
ACCESS_CODE = os.getenv("ACCESS_CODE", "").strip()
download_records: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
records_lock = threading.Lock()


def require_access(request: Request) -> JSONResponse | None:
    if not ACCESS_CODE:
        return None
    provided = (
        request.headers.get("x-access-code")
        or request.cookies.get("access_code")
        or request.query_params.get("access_code")
        or request.query_params.get("key")
        or ""
    )
    if hmac.compare_digest(provided, ACCESS_CODE):
        return None
    return JSONResponse({"code": 401, "msg": "Access code required"}, status_code=401)

def check_download_limit(ip: str) -> tuple[bool, int]:
    today = datetime.now().strftime("%Y-%m-%d")
    with records_lock:
        if len(download_records) > 2:
            to_del = [d for d in download_records if d != today]
            for d in to_del:
                del download_records[d]
        count = download_records[today][ip]
        if count >= DAILY_LIMIT:
            return False, count
        download_records[today][ip] += 1
        return True, count + 1

def check_only_limit(ip: str) -> bool:
    today = datetime.now().strftime("%Y-%m-%d")
    with records_lock:
        return download_records[today][ip] < DAILY_LIMIT


class ParseRequest(BaseModel):
    text: str


@app.on_event("startup")
async def on_startup():
    TMP_DIR.mkdir(parents=True, exist_ok=True)
    limits = httpx.Limits(max_connections=120, max_keepalive_connections=24)
    app.state.client_follow = httpx.AsyncClient(
        follow_redirects=True,
        timeout=httpx.Timeout(16.0, connect=6.0),
        limits=limits,
        verify=False,
        trust_env=False,
    )
    app.state.client_no_redirect = httpx.AsyncClient(
        follow_redirects=False,
        timeout=httpx.Timeout(10.0, connect=5.0),
        limits=limits,
        verify=False,
        trust_env=False,
    )
    app.state.client_stream = httpx.AsyncClient(
        follow_redirects=True,
        timeout=httpx.Timeout(connect=8.0, read=None, write=30.0, pool=30.0),
        limits=limits,
        verify=False,
        trust_env=False,
    )


@app.on_event("shutdown")
async def on_shutdown():
    await app.state.client_follow.aclose()
    await app.state.client_no_redirect.aclose()
    await app.state.client_stream.aclose()


def extract_url(text: str) -> str:
    m = URL_PATTERN.search(text or "")
    if not m:
        return ""
    url = m.group(0)
    while url and url[-1] in TRAILING_PUNCT:
        url = url[:-1]
    return url


def normalize_url(url: str | None) -> str | None:
    if not isinstance(url, str):
        return url
    return html.unescape(url).replace("\\u002F", "/").replace("\\/", "/").replace("playwm", "play")


# ttwid Cookie 缓存与锁
_cached_ttwid = ""
_ttwid_lock = asyncio.Lock()


async def get_or_register_ttwid() -> str:
    """
    注册并获取字节跳动的 ttwid Cookie，作为游客访问的凭证
    """
    global _cached_ttwid
    async with _ttwid_lock:
        if _cached_ttwid:
            return _cached_ttwid

        url = "https://ttwid.bytedance.com/ttwid/union/register/"
        payload = {
            "region": "cn",
            "aid": 1768,
            "needFid": False,
            "service": "www.douyin.com",
            "migrate_info": {"ticket": "", "source": "node"}
        }
        headers = {
            "Content-Type": "application/json",
            "User-Agent": UA_PC,
        }
        try:
            resp = await app.state.client_follow.post(url, json=payload, headers=headers)
            ttwid = resp.cookies.get("ttwid")
            if not ttwid:
                set_cookies = resp.headers.get_list("set-cookie")
                for sc in set_cookies:
                    if "ttwid=" in sc:
                        ttwid = sc.split("ttwid=")[1].split(";")[0].strip()
            if ttwid:
                _cached_ttwid = ttwid
            return _cached_ttwid or ""
        except Exception:
            traceback.print_exc()
            return ""


def find_video_url_in_json(data: dict | list) -> list[str]:
    """
    递归在 JSON 数据中查找所有符合抖音视频播放地址特征的链接
    """
    urls = []
    if isinstance(data, dict):
        for k, v in data.items():
            if isinstance(v, (dict, list)):
                urls.extend(find_video_url_in_json(v))
            elif isinstance(v, str):
                if "aweme.snssdk.com/aweme/v1/play" in v or "douyin.com/aweme/v1/play" in v:
                    urls.append(v)
    elif isinstance(data, list):
        for item in data:
            urls.extend(find_video_url_in_json(item))
    return urls


def find_cover_url_in_json(data: dict | list) -> list[str]:
    """
    递归在 JSON 数据中查找符合图片资源特征的链接作为封面
    """
    urls = []
    if isinstance(data, dict):
        for k, v in data.items():
            if isinstance(v, (dict, list)):
                urls.extend(find_cover_url_in_json(v))
            elif isinstance(v, str):
                if "byteimg.com" in v and ("/tos-cn-i-" in v or "/obj/" in v):
                    urls.append(v)
    elif isinstance(data, list):
        for item in data:
            urls.extend(find_cover_url_in_json(item))
    return urls


def find_desc_in_json(data: dict | list) -> str | None:
    """
    递归在 JSON 数据中查找视频的标题或描述
    """
    if isinstance(data, dict):
        if "aweme_detail" in data and isinstance(data["aweme_detail"], dict):
            desc = data["aweme_detail"].get("desc")
            if desc:
                return desc
        for k, v in data.items():
            if k == "desc" and isinstance(v, str) and v.strip():
                return v
            if isinstance(v, (dict, list)):
                res = find_desc_in_json(v)
                if res:
                    return res
    elif isinstance(data, list):
        for item in data:
            res = find_desc_in_json(item)
            if res:
                return res
    return None


def extract_data_from_html(html_text: str) -> dict | None:
    """
    从长链 HTML 页面中提取 RENDER_DATA，并进行 URL 解码和 JSON 解析
    """
    import urllib.parse
    import json
    match = re.search(r'<script id="RENDER_DATA" type="application/json">([^<]+)</script>', html_text)
    if not match:
        return None
    try:
        decoded_str = urllib.parse.unquote(match.group(1))
        return json.loads(decoded_str)
    except Exception:
        return None


def load_cookie_str() -> str:
    try:
        return Path("douyin_cookie_str.txt").read_text(encoding="utf-8").strip()
    except Exception:
        return ""


def parse_cookie_header(cookie_str: str) -> dict[str, str]:
    if not cookie_str:
        return {}
    cookies: dict[str, str] = {}
    for pair in re.split(r";\s*", cookie_str):
        if "=" in pair:
            k, v = pair.split("=", 1)
            cookies[k.strip()] = v.strip()
    return cookies


def extract_aweme_id(text: str | None) -> str | None:
    if not text:
        return None
    # 增加对 /note/ 图文类型的支持
    for pattern in (r"/share/video/(\d+)", r"/video/(\d+)", r"/note/(\d+)", r'"aweme_id"\s*:\s*"(\d+)"'):
        m = re.search(pattern, text)
        if m:
            return m.group(1)

    parsed = urllib.parse.urlparse(text)
    qs = urllib.parse.parse_qs(parsed.query)
    for key in ("modal_id", "aweme_id", "item_id", "group_id"):
        v = qs.get(key)
        if v and v[0]:
            return v[0]
    return None


def extract_play_url_from_html(html_text: str) -> str | None:
    for pattern in PLAY_URL_PATTERNS:
        m = pattern.search(html_text or "")
        if m:
            return normalize_url(m.group(1))
    return None


def extract_cover_url_from_html(html_text: str) -> str | None:
    html_text = html_text or ""
    for pattern in COVER_URL_PATTERNS:
        m = pattern.search(html_text)
        if m:
            return normalize_url(m.group(1))
    for pattern in POSTER_IMG_PATTERNS:
        m = pattern.search(html_text)
        if m:
            return normalize_url(m.group(1))
    return None


def sanitize_title(title: str | None, aweme_id: str | None = None) -> str:
    fallback = f"{FALLBACK_TITLE_PREFIX}{aweme_id or 'unknown'}"
    if not title:
        return fallback

    normalized = html.unescape(title).replace("\\n", " ").replace("\n", " ").strip()
    normalized = re.sub(r"\s+", " ", normalized).strip()
    normalized = normalized.replace(" - 抖音", "").replace("-抖音", "").strip()
    if normalized in {"抖音", "抖音-记录美好生活", ""}:
        return fallback
    return normalized[:80]


def extract_title_from_html(html_text: str, aweme_id: str | None = None) -> str | None:
    html_text = html_text or ""
    for pattern in TITLE_PATTERNS:
        m = pattern.search(html_text)
        if not m:
            continue
        candidate = sanitize_title(m.group(1), aweme_id)
        if candidate and not candidate.startswith(FALLBACK_TITLE_PREFIX):
            return candidate
    return None


def extract_title_from_share_text_v2(text: str | None, aweme_id: str | None = None) -> str | None:
    text = (text or "").strip()
    if not text:
        return None

    bracket_match = re.search(r"[【\[]([^】\]]{2,120})[】\]]", text)
    if bracket_match:
        title = sanitize_title(bracket_match.group(1), aweme_id)
        if title and not FALLBACK_TITLE_RE.search(title):
            return title

    prefix = text.split("http", 1)[0].replace("\n", " ").replace("\r", " ").strip()
    for marker in (
        "\u770b\u770b",
        "\u6296\u97f3\uff0c\u770b\u770b",
        "\u6296\u97f3,\u770b\u770b",
        "\u6296\u97f3 \u770b\u770b",
    ):
        idx = prefix.find(marker)
        if idx < 0:
            continue
        candidate = prefix[idx + len(marker) :].strip(" :：，,。.!！？;；\"'[]【】()（）\t\r\n")
        if not candidate:
            continue
        title = sanitize_title(candidate, aweme_id)
        if title and not FALLBACK_TITLE_RE.search(title):
            return title
    return None


def is_fallback_title(title: str | None) -> bool:
    if not isinstance(title, str):
        return False
    return bool(FALLBACK_TITLE_RE.search(title))


def _first_http_url(value: dict | None) -> str | None:
    if not isinstance(value, dict):
        return None
    for u in value.get("url_list") or []:
        if isinstance(u, str) and u.startswith("http"):
            return normalize_url(u)
    return None


def extract_video_url_from_detail_payload(data: dict) -> str | None:
    items = data.get("item_list") or []
    if not items and data.get("aweme_detail"):
        items = [data["aweme_detail"]]
    if not items:
        return None

    video = items[0].get("video") or {}
    for key in ("play_addr", "play_addr_h264", "play_addr_265"):
        found = _first_http_url(video.get(key))
        if found:
            return found

    bit_rates = video.get("bit_rate") or []
    if isinstance(bit_rates, list):
        for item in bit_rates:
            found = _first_http_url((item or {}).get("play_addr"))
            if found:
                return found
    return None


def extract_cover_url_from_detail_payload(data: dict) -> str | None:
    items = data.get("item_list") or []
    if not items and data.get("aweme_detail"):
        items = [data["aweme_detail"]]
    if not items:
        return None

    video = items[0].get("video") or {}
    for key in ("origin_cover", "dynamic_cover", "cover", "animated_cover"):
        found = _first_http_url(video.get(key))
        if found:
            return found
    return None


def extract_title_from_detail_payload(data: dict, aweme_id: str | None = None) -> str | None:
    items = data.get("item_list") or []
    if not items and data.get("aweme_detail"):
        items = [data["aweme_detail"]]
    if not items:
        return None

    item = items[0] or {}
    desc = item.get("desc")
    if isinstance(desc, str) and desc.strip():
        return sanitize_title(desc, aweme_id)

    share_info = item.get("share_info") or {}
    share_title = share_info.get("share_title")
    if isinstance(share_title, str) and share_title.strip():
        return sanitize_title(share_title, aweme_id)
    return None


def build_parse_success(
    aweme_id: str | None,
    video_url: str,
    method: str,
    cover_url: str | None = None,
    title: str | None = None,
) -> dict:
    return {
        "code": 0,
        "msg": "解析成功",
        "data": {
            "title": sanitize_title(title, aweme_id),
            "url": video_url,
            "cover": cover_url or "",
            "method": method,
        },
    }


async def first_success(coros: list) -> dict | str | None:
    tasks = [asyncio.create_task(coro) for coro in coros]
    try:
        for finished in asyncio.as_completed(tasks):
            try:
                result = await finished
            except Exception:
                result = None
            if result is not None:
                return result
        return None
    finally:
        for t in tasks:
            if not t.done():
                t.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)


async def quick_parse_from_input_url(input_url: str, cookies: dict[str, str] | None = None) -> dict | None:
    try:
        resp = await app.state.client_follow.get(
            input_url,
            headers={"User-Agent": UA_MOBILE, "Referer": REFERER},
            cookies=cookies,
            timeout=9.0,
        )
    except Exception:
        return None

    if resp.status_code != 200 or not resp.text:
        return None
    play_url = extract_play_url_from_html(resp.text)
    if not play_url:
        return None
    aweme_id = extract_aweme_id(str(resp.url)) or extract_aweme_id(resp.text)
    cover_url = extract_cover_url_from_html(resp.text)
    title = extract_title_from_html(resp.text, aweme_id)
    return build_parse_success(aweme_id, play_url, "share-fast", cover_url, title=title)


async def get_aweme_id_from_short_redirect(input_url: str, cookies: dict[str, str] | None = None) -> str | None:
    # 动态注册获取 ttwid，避免因为没有 Cookie 被重定向回首页
    auto_ttwid = await get_or_register_ttwid()
    req_cookies = {}
    if auto_ttwid:
        req_cookies["ttwid"] = auto_ttwid
    if cookies:
        req_cookies.update(cookies)

    headers = {
        "User-Agent": UA_PC,
        "Referer": REFERER,
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
        "Accept-Language": "zh-CN,zh;q=0.9",
    }
    try:
        resp = await app.state.client_no_redirect.get(
            input_url,
            headers=headers,
            cookies=req_cookies,
            timeout=6.0,
        )
    except Exception:
        return None

    location = resp.headers.get("location", "")
    for candidate in (input_url, str(resp.url), location):
        aweme_id = extract_aweme_id(candidate)
        if aweme_id:
            return aweme_id
    return None


async def query_item_detail_payload(aweme_id: str, cookies: dict[str, str] | None = None) -> dict | None:
    api_candidates = [
        f"https://www.iesdouyin.com/web/api/v2/aweme/iteminfo/?item_ids={aweme_id}",
        f"https://www.douyin.com/aweme/v1/web/aweme/detail/?aweme_id={aweme_id}",
    ]
    for api_url in api_candidates:
        try:
            resp = await app.state.client_follow.get(
                api_url,
                headers={"User-Agent": UA_PC, "Referer": REFERER},
                cookies=cookies,
                timeout=6.0,
            )
            if resp.status_code != 200 or not resp.content:
                continue
            payload = resp.json()
            if isinstance(payload, dict):
                return payload
        except Exception:
            continue
    return None


async def parse_with_aweme_id(aweme_id: str, cookies: dict[str, str] | None = None) -> dict | None:
    # 获取动态注册的 ttwid
    auto_ttwid = await get_or_register_ttwid()
    req_cookies = {}
    if auto_ttwid:
        req_cookies["ttwid"] = auto_ttwid
    if cookies:
        req_cookies.update(cookies)

    headers = {
        "User-Agent": UA_PC,
        "Referer": REFERER,
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
        "Accept-Language": "zh-CN,zh;q=0.9",
    }

    # 优先方案：爬取长链接视频详情网页获取其 RENDER_DATA (免签名)
    video_url = f"https://www.douyin.com/video/{aweme_id}"
    try:
        resp = await app.state.client_follow.get(
            video_url,
            headers=headers,
            cookies=req_cookies,
            timeout=10.0,
        )
        if resp.status_code == 200 and resp.text:
            data_dict = extract_data_from_html(resp.text)
            if data_dict:
                video_urls = find_video_url_in_json(data_dict)
                cover_urls = find_cover_url_in_json(data_dict)
                title = find_desc_in_json(data_dict)
                if video_urls:
                    play_url = normalize_url(video_urls[0])
                    cover_url = cover_urls[0] if cover_urls else ""
                    return build_parse_success(
                        aweme_id,
                        play_url,
                        "html-render",
                        cover_url=cover_url,
                        title=title
                    )
    except Exception:
        traceback.print_exc()
        pass

    # 次选备用：旧版 iesdouyin 网页端获取
    share_url = f"https://www.iesdouyin.com/share/video/{aweme_id}/"
    try:
        resp = await app.state.client_follow.get(
            share_url,
            headers={"User-Agent": UA_MOBILE, "Referer": REFERER},
            cookies=req_cookies,
            timeout=8.0,
        )
        if resp.status_code == 200 and resp.text:
            play_url = extract_play_url_from_html(resp.text)
            if play_url:
                cover_url = extract_cover_url_from_html(resp.text)
                title = extract_title_from_html(resp.text, aweme_id)
                return build_parse_success(aweme_id, play_url, "share-aweme", cover_url, title=title)
    except Exception:
        traceback.print_exc()
        pass

    # 保底：调用 API 详情接口
    payload = await query_item_detail_payload(aweme_id, req_cookies)
    if isinstance(payload, dict):
        video_url = extract_video_url_from_detail_payload(payload)
        if video_url:
            cover_url = extract_cover_url_from_detail_payload(payload)
            title = extract_title_from_detail_payload(payload, aweme_id)
            return build_parse_success(aweme_id, video_url, "direct-api", cover_url, title=title)
    return None


async def enrich_title_from_request_or_detail(
    data_block: dict,
    request_text: str,
    input_url: str,
    cookie_map: dict[str, str],
) -> None:
    current_title = data_block.get("title")
    if not is_fallback_title(current_title):
        return

    aweme_id = None
    if isinstance(current_title, str) and "_" in current_title:
        tail = current_title.rsplit("_", 1)[-1].strip()
        if tail.isdigit():
            aweme_id = tail
    if not aweme_id:
        aweme_id = extract_aweme_id(input_url)

    share_title = extract_title_from_share_text_v2(request_text, aweme_id)
    if share_title and not is_fallback_title(share_title):
        data_block["title"] = share_title
        return

    if not aweme_id:
        return

    payload = await query_item_detail_payload(aweme_id, cookie_map or None)
    if payload is None and cookie_map:
        payload = await query_item_detail_payload(aweme_id, None)
    if not isinstance(payload, dict):
        return

    detail_title = extract_title_from_detail_payload(payload, aweme_id)
    if detail_title and not is_fallback_title(detail_title):
        data_block["title"] = detail_title


async def parse_by_aweme_strategy(input_url: str, cookie_map: dict[str, str]) -> dict | None:
    aweme_id = extract_aweme_id(input_url)
    if not aweme_id:
        id_tasks = [get_aweme_id_from_short_redirect(input_url, None)]
        if cookie_map:
            id_tasks.append(get_aweme_id_from_short_redirect(input_url, cookie_map))
        id_result = await first_success(id_tasks)
        aweme_id = id_result if isinstance(id_result, str) else None
    if not aweme_id:
        return None

    parse_tasks = [parse_with_aweme_id(aweme_id, None)]
    if cookie_map:
        parse_tasks.append(parse_with_aweme_id(aweme_id, cookie_map))
    result = await first_success(parse_tasks)
    return result if isinstance(result, dict) else None


def _build_upstream_headers(range_header: str | None = None) -> dict[str, str]:
    headers = {"User-Agent": UA_PC, "Referer": REFERER}
    if range_header:
        headers["Range"] = range_header
    return headers


def _copy_passthrough_headers(resp: httpx.Response) -> dict[str, str]:
    out = {}
    for src, dst in (
        ("content-length", "Content-Length"),
        ("content-range", "Content-Range"),
        ("accept-ranges", "Accept-Ranges"),
        ("etag", "ETag"),
        ("last-modified", "Last-Modified"),
        ("cache-control", "Cache-Control"),
    ):
        v = resp.headers.get(src)
        if v:
            out[dst] = v
    return out


def _is_video_content_type(content_type: str) -> bool:
    value = (content_type or "").lower()
    return "video/" in value or "application/octet-stream" in value


def _is_valid_mp4_head(chunk: bytes) -> bool:
    return bool(chunk and len(chunk) >= 12 and chunk[4:8] == b"ftyp")


def _parse_total_size(status_code: int, headers: httpx.Headers) -> int | None:
    if status_code == 206:
        cr = headers.get("content-range", "")
        if "/" in cr:
            tail = cr.split("/")[-1].strip()
            if tail.isdigit():
                return int(tail)
    cl = headers.get("content-length")
    if cl and cl.isdigit():
        return int(cl)
    return None


async def _open_upstream_stream(
    upstream_url: str,
    cookies: dict[str, str],
    range_header: str | None,
    max_attempts: int,
) -> httpx.Response | None:
    retry_ranges = [range_header] * max_attempts if range_header else [None, "bytes=0-"]
    for idx, retry_range in enumerate(retry_ranges[:max_attempts], start=1):
        resp = None
        try:
            req = app.state.client_stream.build_request(
                "GET",
                upstream_url,
                headers=_build_upstream_headers(retry_range),
                cookies=cookies,
            )
            resp = await app.state.client_stream.send(req, stream=True)
            if resp.status_code in (200, 206):
                return resp
            await resp.aclose()
        except Exception:
            if resp is not None:
                try:
                    await resp.aclose()
                except Exception:
                    pass
        if idx < max_attempts:
            await asyncio.sleep(0.35)
    return None


async def _probe_mp4_head(upstream_url: str, cookies: dict[str, str], max_attempts: int = 3) -> bool:
    for _ in range(max_attempts):
        resp = await _open_upstream_stream(upstream_url, cookies, "bytes=0-65535", max_attempts=2)
        if resp is None:
            continue
        content_type = resp.headers.get("content-type", "")
        if not _is_video_content_type(content_type):
            await resp.aclose()
            continue
        first_chunk = b""
        try:
            async for chunk in resp.aiter_bytes(chunk_size=STREAM_CHUNK_SIZE):
                if chunk:
                    first_chunk = chunk
                    break
        except Exception:
            await resp.aclose()
            continue
        finally:
            await resp.aclose()
        # 只要首帧检测为 MP4 头部，或者 Content-Type 明确是 video/mp4 格式即可通过验证
        if _is_valid_mp4_head(first_chunk) or "video/mp4" in content_type.lower():
            return True
    return False


def _safe_unlink(path_str: str):
    try:
        Path(path_str).unlink(missing_ok=True)
    except Exception:
        pass


async def _download_to_temp_verified(
    upstream_url: str,
    cookies: dict[str, str],
    max_attempts: int = 10,
) -> Path:
    # 确保临时工作文件夹一定存在，防止由于系统垃圾清理机制删除目录导致写入报错
    TMP_DIR.mkdir(parents=True, exist_ok=True)
    tmp_path = TMP_DIR / f"douyin_{uuid.uuid4().hex}.mp4.part"
    final_path = TMP_DIR / f"douyin_{uuid.uuid4().hex}.mp4"
    expected_total: int | None = None
    current_url = upstream_url

    for _ in range(max_attempts):
        start_size = tmp_path.stat().st_size if tmp_path.exists() else 0
        range_header = f"bytes={start_size}-" if start_size > 0 else None

        if start_size == 0:
            ok = await _probe_mp4_head(current_url, cookies, max_attempts=2)
            if not ok:
                await asyncio.sleep(0.35)
                continue

        resp = await _open_upstream_stream(current_url, cookies, range_header, max_attempts=2)
        if resp is None:
            await asyncio.sleep(0.35)
            continue
        if not _is_video_content_type(resp.headers.get("content-type", "")):
            await resp.aclose()
            await asyncio.sleep(0.35)
            continue

        current_url = str(resp.url or current_url)
        total = _parse_total_size(resp.status_code, resp.headers)
        if total is not None:
            expected_total = total
            if expected_total > MAX_DOWNLOAD_BYTES:
                await resp.aclose()
                _safe_unlink(str(tmp_path))
                raise RuntimeError("视频文件超过 300MB 上限，已停止下载")

        mode = "ab" if start_size > 0 and resp.status_code == 206 else "wb"
        try:
            with tmp_path.open(mode) as f:
                async for chunk in resp.aiter_bytes(chunk_size=STREAM_CHUNK_SIZE):
                    if chunk:
                        f.write(chunk)
                        if f.tell() > MAX_DOWNLOAD_BYTES:
                            raise RuntimeError("视频文件超过 300MB 上限，已停止下载")
        except RuntimeError:
            await resp.aclose()
            _safe_unlink(str(tmp_path))
            raise
        except Exception:
            await resp.aclose()
            await asyncio.sleep(0.35)
            continue
        finally:
            await resp.aclose()

        actual_size = tmp_path.stat().st_size if tmp_path.exists() else 0
        if actual_size > 0 and (expected_total is None or actual_size >= expected_total):
            tmp_path.replace(final_path)
            return final_path
        await asyncio.sleep(0.3)

    _safe_unlink(str(tmp_path))
    raise RuntimeError("下载失败：上游视频流不稳定，请重试")


@app.post("/api/parse")
async def parse_video(req: ParseRequest, request: Request):
    input_url = extract_url(req.text)
    if not input_url:
        return JSONResponse({"code": 400, "msg": "未在文本中找到有效分享链接"}, status_code=400)

    cookie_map = parse_cookie_header(load_cookie_str())
    quick_tasks = [quick_parse_from_input_url(input_url, None)]
    if cookie_map:
        quick_tasks.append(quick_parse_from_input_url(input_url, cookie_map))

    data = await first_success(
        [
            first_success(quick_tasks),
            parse_by_aweme_strategy(input_url, cookie_map),
        ]
    )

    if isinstance(data, dict) and data.get("code") == 0:
        data_block = data.get("data") or {}
        await enrich_title_from_request_or_detail(data_block, req.text, input_url, cookie_map)
        return JSONResponse(data)
    return JSONResponse({"code": -1, "msg": "解析失败，请稍后重试或更新 Cookie"}, status_code=502)


@app.get("/api/download_check")
async def download_check(request: Request):
    denied = require_access(request)
    if denied:
        return denied

    client_ip = request.client.host if request.client else "unknown"
    fw = request.headers.get("x-forwarded-for")
    if fw:
        client_ip = fw.split(",")[0].strip()
        
    if not check_only_limit(client_ip):
         return JSONResponse({"code": 429, "msg": f"今日下载保存次数已达 {DAILY_LIMIT} 次上限，请明天再来~"}, status_code=429)
    return JSONResponse({"code": 0, "msg": "ok"})


@app.get("/api/download")
async def download_video(request: Request, url: str, download: bool = True):
    denied = require_access(request)
    if denied:
        return denied

    if not url:
        return JSONResponse({"code": 400, "msg": "URL 不能为空"}, status_code=400)
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme not in {"http", "https"}:
        return JSONResponse({"code": 400, "msg": "URL 格式不正确，仅支持 http/https"}, status_code=400)

    cookies = parse_cookie_header(load_cookie_str())

    if download:
        client_ip = request.client.host if request.client else "unknown"
        fw = request.headers.get("x-forwarded-for")
        if fw:
            client_ip = fw.split(",")[0].strip()

        allowed, _ = check_download_limit(client_ip)
        if not allowed:
            return JSONResponse({"code": 429, "msg": f"今日下载保存次数已达 {DAILY_LIMIT} 次上限，请明天再来~"}, status_code=429)

        try:
            temp_file = await _download_to_temp_verified(url, cookies, max_attempts=10)
        except Exception as e:
            return JSONResponse({"code": 502, "msg": str(e)}, status_code=502)
        return FileResponse(
            path=str(temp_file),
            media_type="video/mp4",
            filename=f"douyin_video_{int(time.time())}.mp4",
            background=BackgroundTask(_safe_unlink, str(temp_file)),
        )

    upstream_range = request.headers.get("range") or PREVIEW_BOOTSTRAP_RANGE
    resp = await _open_upstream_stream(url, cookies, upstream_range, max_attempts=3)
    if resp is None:
        return JSONResponse({"code": 502, "msg": "目标视频源暂时不可用，请重试"}, status_code=502)
    if not _is_video_content_type(resp.headers.get("content-type", "")):
        await resp.aclose()
        return JSONResponse({"code": 502, "msg": "目标视频源暂时不可用，请重试"}, status_code=502)

    response_headers = _copy_passthrough_headers(resp)

    async def stream_preview():
        try:
            async for chunk in resp.aiter_bytes(chunk_size=STREAM_CHUNK_SIZE):
                yield chunk
        finally:
            await resp.aclose()

    return StreamingResponse(
        stream_preview(),
        media_type=resp.headers.get("content-type", "video/mp4"),
        status_code=resp.status_code,
        headers=response_headers,
    )


@app.get("/")
async def root():
    return FileResponse("static/index.html")


@app.get("/favicon.ico")
async def get_favicon():
    return FileResponse("static/favicon.png")


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=8001)
