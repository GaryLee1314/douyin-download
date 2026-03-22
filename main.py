import re
import os
import json
import traceback
import urllib.parse
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
import httpx
from playwright.async_api import async_playwright

app = FastAPI(title="抖音去水印解析器 (高可用双引擎版)")

app.mount("/static", StaticFiles(directory="static"), name="static")

class ParseRequest(BaseModel):
    text: str

def extract_url(text: str) -> str:
    url_match = re.search(r'http[s]?://(?:[a-zA-Z]|[0-9]|[$-_@.&+]|[!*\(\),]|(?:%[0-9a-fA-F][0-9a-fA-F]))+', text)
    if url_match:
        return url_match.group(0)
    return ""

@app.post("/api/parse")
async def parse_video(req: ParseRequest):
    url = extract_url(req.text)
    if not url:
        return JSONResponse({"code": 400, "msg": "未在文本中找到有效的分享链接"})
    try:
        # 舍弃原生加载，启用进程隔离架构以完美解决 asyncio 重载下的锁与并发污染
        import subprocess
        
        proc = subprocess.run(
            ["uv", "run", "python", "playwright_parser.py", url], 
            capture_output=True, 
            text=True, 
            cwd="d:/WorkFlow/AntiGravity/DouYinDownLoad"
        )
        
        # 寻找终端返回的有效 JSON 体
        for line in reversed(proc.stdout.split('\n')):
            if line.strip().startswith('{'):
                data = json.loads(line.strip())
                return JSONResponse(data)
                
        # 如若未扫到正常格式的载荷报文，返回日志留作 Debug
        return JSONResponse({
            "code": 500, 
            "msg": f"引擎异常，请检查底层子服务。StdErr: {proc.stderr[:100]} | StdOut: {proc.stdout[:100]}"
        })
                
    except Exception as e:
        traceback.print_exc()
        return JSONResponse({"code": 500, "msg": f"解析服务内部错误: {str(e)}"})


@app.get("/api/download")
async def download_video(url: str):
    """
    提供代理下载以解决跨域或防止本地前端报错
    """
    if not url:
        return JSONResponse({"code": 400, "msg": "URL 不能为空"})
        
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Referer": "https://www.douyin.com/"
    }
    
    client = httpx.AsyncClient(follow_redirects=True, headers=headers, timeout=30.0, verify=False)
    req = client.build_request("GET", url)
    resp = await client.send(req, stream=True)
    
    if resp.status_code != 200:
        await resp.aclose()
        await client.aclose()
        return JSONResponse({"code": resp.status_code, "msg": "无法访问目标视频资源，请重试或检查链接"})
        
    async def stream_generator():
        try:
            async for chunk in resp.aiter_bytes(chunk_size=1024*1024):  # 1MB 块
                yield chunk
        finally:
            await resp.aclose()
            await client.aclose()
            
    return StreamingResponse(
        stream_generator(), 
        media_type="video/mp4",
        headers={"Content-Disposition": f"attachment; filename=douyin_video.mp4"}
    )

@app.get("/")
async def root():
    return FileResponse("static/index.html")
