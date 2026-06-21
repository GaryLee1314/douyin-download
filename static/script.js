document.addEventListener("DOMContentLoaded", () => {
    const urlInput = document.getElementById("urlInput");
    const parseBtn = document.getElementById("parseBtn");
    const btnText = parseBtn.querySelector(".btn-text");
    const spinner = parseBtn.querySelector(".spinner");

    const resultPanel = document.getElementById("resultPanel");
    const videoPlayer = document.getElementById("videoPlayer");
    const videoTitle = document.getElementById("videoTitle");
    const downloadBtn = document.getElementById("downloadBtn");
    const toast = document.getElementById("toast");

    const PARSE_TIMEOUT_MS = 45000;
    const USE_DIRECT_MEDIA = false;
    const ACCESS_CODE_KEY = "douyinAccessCode";
    let currentVideoUrl = "";
    let downloadInFlight = false;

    const showToast = (message, type = "success") => {
        toast.textContent = message;
        toast.className = `toast show ${type}`;
        setTimeout(() => toast.classList.remove("show"), 3000);
    };

    const setLoading = (isLoading) => {
        if (isLoading) {
            parseBtn.disabled = true;
            btnText.classList.add("hidden");
            spinner.classList.remove("hidden");
            resultPanel.style.display = "none";
            return;
        }
        parseBtn.disabled = false;
        btnText.classList.remove("hidden");
        spinner.classList.add("hidden");
    };

    const setAccessCode = (code) => {
        const value = (code || "").trim();
        if (!value) return "";
        localStorage.setItem(ACCESS_CODE_KEY, value);
        document.cookie = `access_code=${encodeURIComponent(value)}; path=/; max-age=2592000; SameSite=Lax; Secure`;
        return value;
    };

    const getStoredAccessCode = () => {
        let code = localStorage.getItem(ACCESS_CODE_KEY) || "";
        if (code) {
            setAccessCode(code);
        }
        return code;
    };

    const requestAccessCode = () => {
        const stored = getStoredAccessCode();
        if (stored) return Promise.resolve(stored);

        return new Promise((resolve) => {
            const overlay = document.createElement("div");
            overlay.className = "modal-overlay active";
            overlay.innerHTML = `
                <div class="access-modal">
                    <h3>请输入访问码</h3>
                    <p>
                        任意金额捐赠后，请联系
                        <a href="mailto:li923745997@gmail.com">li923745997@gmail.com</a>
                        获取访问码。
                    </p>
                    <input id="accessCodeInput" type="text" autocomplete="off" placeholder="访问码" />
                    <div class="access-modal-actions">
                        <button class="secondary-btn" data-action="confirm">继续下载</button>
                        <button class="tertiary-btn" data-action="cancel">取消</button>
                    </div>
                </div>
            `;
            document.body.appendChild(overlay);

            const input = overlay.querySelector("#accessCodeInput");
            const close = (value = "") => {
                overlay.remove();
                resolve(value);
            };
            const submit = () => {
                const value = setAccessCode(input.value);
                if (!value) {
                    showToast("请输入访问码", "error");
                    input.focus();
                    return;
                }
                close(value);
            };

            overlay.addEventListener("click", (event) => {
                const action = event.target?.dataset?.action;
                if (event.target === overlay || action === "cancel") {
                    close("");
                    return;
                }
                if (action === "confirm") {
                    submit();
                }
            });
            input.addEventListener("keydown", (event) => {
                if (event.key === "Enter") {
                    event.preventDefault();
                    submit();
                }
            });
            setTimeout(() => input.focus(), 0);
        });
    };

    const clearAccessCode = () => {
        localStorage.removeItem(ACCESS_CODE_KEY);
        document.cookie = "access_code=; path=/; max-age=0; SameSite=Lax; Secure";
    };

    const accessHeaders = (code = getStoredAccessCode()) => {
        return code ? { "X-Access-Code": code } : {};
    };

    const withAccessCode = (url) => {
        getStoredAccessCode();
        return url;
    };

    const handleAccessDenied = (response) => {
        if (response.status !== 401) return false;
        clearAccessCode();
        showToast("访问码错误，请重新输入", "error");
        return true;
    };

    const setVideoPreview = (rawUrl, coverUrl = "") => {
        videoPlayer.pause();
        videoPlayer.removeAttribute("src");
        videoPlayer.preload = "metadata";
        if (coverUrl) {
            videoPlayer.poster = coverUrl;
        } else {
            videoPlayer.removeAttribute("poster");
        }

        if (!rawUrl) {
            videoPlayer.load();
            return;
        }

        videoPlayer.src = USE_DIRECT_MEDIA
            ? rawUrl
            : `/api/download?download=false&url=${encodeURIComponent(rawUrl)}`;
        videoPlayer.load();
    };

    const handleParse = async () => {
        const text = urlInput.value.trim();
        if (!text) {
            showToast("请先粘贴抖音分享文本或链接", "error");
            return;
        }

        setLoading(true);
        resultPanel.classList.add("hidden");

        const controller = new AbortController();
        const timeoutId = setTimeout(() => controller.abort(), PARSE_TIMEOUT_MS);

        try {
            const response = await fetch("/api/parse", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ text }),
                signal: controller.signal,
            });
            const res = await response.json();

            if (res.code !== 0 || !res.data?.url) {
                throw new Error(res.msg || "解析失败");
            }

            currentVideoUrl = res.data.url;
            videoTitle.textContent = res.data.title || "已提取视频资源";
            setVideoPreview(currentVideoUrl, res.data.cover || "");

            const methodText = res.data.method ? ` [${res.data.method}]` : "";
            showToast(`解析成功${methodText}`);

            resultPanel.style.display = "flex";
            setTimeout(() => resultPanel.classList.remove("hidden"), 50);
        } catch (error) {
            if (error.name === "AbortError") {
                showToast("解析超时，请重试", "error");
            } else {
                showToast(error.message || "解析失败", "error");
            }
        } finally {
            clearTimeout(timeoutId);
            setLoading(false);
        }
    };

    parseBtn.addEventListener("click", handleParse);
    urlInput.addEventListener("keydown", (event) => {
        if (event.key === "Enter" && !event.shiftKey) {
            event.preventDefault();
            handleParse();
        }
    });

    const openDirectVideo = () => {
        if (!currentVideoUrl) return;
        window.open(currentVideoUrl, "_blank", "noopener,noreferrer");
    };

    const copyVideoLink = async () => {
        if (!currentVideoUrl) return;
        try {
            await navigator.clipboard.writeText(currentVideoUrl);
            showToast("视频链接已复制");
        } catch (e) {
            showToast("复制失败，请长按链接手动复制", "error");
        }
    };

    const startProxyDownload = async () => {
        const code = await requestAccessCode();
        if (!code) return;
        const checkResp = await fetch("/api/download_check", { headers: accessHeaders(code) });
        if (handleAccessDenied(checkResp)) return;
        const checkData = await checkResp.json();
        if (checkData.code === 429) {
            showToast(checkData.msg, "error");
            return;
        }

        showToast("开始下载，请稍候...");
        const url = withAccessCode(`/api/download?download=true&t=${Date.now()}&url=${encodeURIComponent(currentVideoUrl)}`);
        const link = document.createElement("a");
        link.href = url;
        link.download = `douyin_video_${Date.now()}.mp4`;
        link.style.display = "none";
        document.body.appendChild(link);
        link.click();
        link.remove();
    };

    const showDownloadOptions = () => {
        if (!currentVideoUrl) return;
        const existing = document.getElementById("downloadOptionsOverlay");
        if (existing) {
            existing.remove();
        }

        const overlay = document.createElement("div");
        overlay.id = "downloadOptionsOverlay";
        overlay.className = "modal-overlay active";
        overlay.innerHTML = `
            <div class="download-modal">
                <h3>下载选项</h3>
                <p>手机浏览器可能只会打开视频预览。可以复制视频链接到浏览器或下载器；如直链不可用，再使用服务器下载。</p>
                <div class="download-modal-actions">
                    <button class="secondary-btn" data-action="open">打开视频</button>
                    <button class="tertiary-btn" data-action="copy">复制链接</button>
                    <button class="tertiary-btn" data-action="proxy">服务器下载</button>
                </div>
                <button class="close-modal" data-action="close">关闭</button>
            </div>
        `;
        document.body.appendChild(overlay);

        overlay.addEventListener("click", async (event) => {
            const action = event.target?.dataset?.action;
            if (event.target === overlay || action === "close") {
                overlay.remove();
                return;
            }
            if (action === "open") {
                openDirectVideo();
                return;
            }
            if (action === "copy") {
                await copyVideoLink();
                return;
            }
            if (action === "proxy") {
                try {
                    await startProxyDownload();
                } catch (e) {
                    showToast("下载前置检查失败或网络错误", "error");
                }
            }
        });
    };



    downloadBtn.addEventListener("click", async () => {
        if (!currentVideoUrl || downloadInFlight) return;

        downloadInFlight = true;
        downloadBtn.disabled = true;

        try {
            const code = await requestAccessCode();
            if (!code) return;

            // 预检今天是否还有下载额度
            const checkResp = await fetch("/api/download_check", { headers: accessHeaders(code) });
            if (handleAccessDenied(checkResp)) return;
            const checkData = await checkResp.json();
            if (checkData.code === 429) {
                showToast(checkData.msg, "error");
                return;
            }

            // 额度正常，继续真实的下载逻辑
            showToast("开始下载，请稍候...");
            const url = withAccessCode(`/api/download?download=true&t=${Date.now()}&url=${encodeURIComponent(currentVideoUrl)}`);
            const link = document.createElement("a");
            link.href = url;
            link.download = `douyin_video_${Date.now()}.mp4`;
            link.style.display = "none";
            document.body.appendChild(link);
            link.click();
            link.remove();
        } catch (e) {
            showToast("下载前置检查失败或网络错误", "error");
        } finally {
            setTimeout(() => {
                downloadInFlight = false;
                downloadBtn.disabled = false;
            }, 2000);
        }
    });
});
