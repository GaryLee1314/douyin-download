document.addEventListener("DOMContentLoaded", () => {
    const urlInput = document.getElementById("urlInput");
    const parseBtn = document.getElementById("parseBtn");
    const btnText = parseBtn.querySelector(".btn-text");
    const spinner = parseBtn.querySelector(".spinner");

    const resultPanel = document.getElementById("resultPanel");
    const videoPlayer = document.getElementById("videoPlayer");
    const videoTitle = document.getElementById("videoTitle");
    const downloadBtn = document.getElementById("downloadBtn");
    const copyBtn = document.getElementById("copyBtn");
    const toast = document.getElementById("toast");

    const PARSE_TIMEOUT_MS = 45000;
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

        const proxyUrl = `/api/download?download=false&url=${encodeURIComponent(rawUrl)}`;
        videoPlayer.src = proxyUrl;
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

    copyBtn.addEventListener("click", () => {
        if (!currentVideoUrl) return;
        navigator.clipboard
            .writeText(currentVideoUrl)
            .then(() => showToast("已复制视频直链"))
            .catch(() => showToast("复制失败：剪贴板不可用", "error"));
    });

    downloadBtn.addEventListener("click", async () => {
        if (!currentVideoUrl || downloadInFlight) return;

        downloadInFlight = true;
        downloadBtn.disabled = true;

        try {
            // 预检今天是否还有下载额度
            const checkResp = await fetch("/api/download_check");
            const checkData = await checkResp.json();
            if (checkData.code === 429) {
                showToast(checkData.msg, "error");
                return;
            }

            // 额度正常，继续真实的下载逻辑
            showToast("开始下载，请稍候...");
            const url = `/api/download?download=true&t=${Date.now()}&url=${encodeURIComponent(currentVideoUrl)}`;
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
