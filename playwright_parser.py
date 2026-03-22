import sys
import json
import asyncio
import re
from playwright.async_api import async_playwright

async def main(url):
    result = {"code": -1, "msg": "解析失败", "data": None}
    
    # 获取本地真实凭证
    try:
        with open("douyin_cookie_str.txt", "r", encoding="utf-8") as f:
            cookie_str = f.read().strip()
    except Exception:
        cookie_str = ""
        
    cookies = []
    if cookie_str:
        for pair in cookie_str.split("; "):
            if "=" in pair:
                k, v = pair.split("=", 1)
                cookies.append({"name": k, "value": v, "domain": ".douyin.com", "path": "/"})
                
    # 启动抓包驱动引擎
    video_url = None
    try:
        async with async_playwright() as p:
            # 划重点：headless=False 强行加持实体 WebGL / Canvas 以通过极高的反作弊校验
            # 加持 window-position=-32000 将真正物理视窗完全挪出屏幕外，实现既能拿到系统底层真实声显卡回调，又不弹窗打扰用户的绝杀黑魔法！
            browser = await p.chromium.launch(
                headless=False,
                args=["--window-position=-32000,-32000"]
            )
            context = await browser.new_context(
                user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
                viewport={"width": 1920, "height": 1080}
            )
            if cookies:
                await context.add_cookies(cookies)
                
            page = await context.new_page()
            # 隐藏特征
            await page.add_init_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined})")
            
            # 建立拦截监控钩子
            async def intercept_response(response):
                nonlocal video_url
                if video_url: return
                r_url = response.url
                # 排除框架自带视频元素，抓取主干分发链
                if "douyinvod.com" in r_url and "uuu_265" not in r_url and "video" in r_url:
                    video_url = r_url
            
            page.on("response", intercept_response)
            
            # 进入蜜罐，等待自动防反爬引擎验签重载并发出视频加载指令
            await page.goto(url, wait_until="domcontentloaded", timeout=30000)
            
            # 挂机拦截最长15秒（一旦钩针上钩立即切断循环）
            for i in range(30):
                if video_url:
                    break
                await page.wait_for_timeout(500)
                
            await browser.close()
            
            if video_url:
                result = {
                    "code": 0,
                    "msg": "解析成功",
                    "data": {
                        "title": "抖音分享视频",  # 没有深度抓取 DOM 可以暂时妥协返回
                        "cover": "", 
                        "url": video_url
                    }
                }
            else:
                result["msg"] = "在实机管线运行超时期内未成功嗅出抖音分发域长直连资源，可能遭遇临时封禁"
                
    except Exception as e:
        result["msg"] = f"运行时致命截获异常: {str(e)}"

    print(json.dumps(result, ensure_ascii=False))

if __name__ == "__main__":
    if len(sys.argv) > 1:
        # 正则提取 URL
        text = sys.argv[1]
        urls = re.findall(r'https?://[^\s]+', text)
        url = urls[0] if urls else text
        asyncio.run(main(url))
    else:
        print(json.dumps({"code": -1, "msg": "未传入URL链接"}))
