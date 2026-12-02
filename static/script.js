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
    let currentVideoUrl = "";
    let currentVideoTitle = "douyin_video";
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

    const sanitizeFilename = (name) => {
        return (name || "douyin_video")
            .replace(/[\\/:*?"<>|\r\n]+/g, "_")
            .trim()
            .slice(0, 80) || "douyin_video";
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
            currentVideoTitle = sanitizeFilename(res.data.title || "douyin_video");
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

    downloadBtn.addEventListener("click", async () => {
        if (!currentVideoUrl || downloadInFlight) return;

        downloadInFlight = true;
        downloadBtn.disabled = true;

        try {
            showToast("开始下载，请稍候...");
            const apiUrl = `/api/download?download=true&t=${Date.now()}&url=${encodeURIComponent(currentVideoUrl)}`;
            const response = await fetch(apiUrl);
            if (!response.ok) {
                let errMsg = "下载失败，请重试";
                try {
                    const errJson = await response.json();
                    errMsg = errJson.msg || errMsg;
                } catch {}
                throw new Error(errMsg);
            }

            const blob = await response.blob();
            const objectUrl = URL.createObjectURL(blob);
            const link = document.createElement("a");
            link.href = objectUrl;
            link.download = `${currentVideoTitle}.mp4`;
            link.style.display = "none";
            document.body.appendChild(link);
            link.click();
            link.remove();
            URL.revokeObjectURL(objectUrl);
            showToast("下载完成");
        } catch (e) {
            showToast(e.message || "下载失败或网络错误", "error");
        } finally {
            downloadInFlight = false;
            downloadBtn.disabled = false;
        }
    });
});
