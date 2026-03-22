document.addEventListener('DOMContentLoaded', () => {
    const urlInput = document.getElementById('urlInput');
    const parseBtn = document.getElementById('parseBtn');
    const btnText = parseBtn.querySelector('.btn-text');
    const spinner = parseBtn.querySelector('.spinner');
    
    const resultPanel = document.getElementById('resultPanel');
    const videoPlayer = document.getElementById('videoPlayer');
    const videoTitle = document.getElementById('videoTitle');
    const downloadBtn = document.getElementById('downloadBtn');
    const copyBtn = document.getElementById('copyBtn');
    
    const toast = document.getElementById('toast');

    let currentVideoUrl = '';

    // Toast 浮动提示管理器
    const showToast = (message, type = 'success') => {
        toast.textContent = message;
        toast.className = `toast show ${type}`;
        setTimeout(() => toast.classList.remove('show'), 3000);
    };

    // 设置执行按钮挂起状态
    const setLoading = (isLoading) => {
        if (isLoading) {
            parseBtn.disabled = true;
            btnText.classList.add('hidden');
            spinner.classList.remove('hidden');
            resultPanel.style.display = 'none';
        } else {
            parseBtn.disabled = false;
            btnText.classList.remove('hidden');
            spinner.classList.add('hidden');
        }
    };

    // 核心解析器调用网络栈
    const handleParse = async () => {
        const text = urlInput.value.trim();
        if (!text) {
            showToast('请在此处丢入抖音视频链接或分享文本', 'error');
            return;
        }

        setLoading(true);
        resultPanel.classList.add('hidden');

        try {
            const response = await fetch('/api/parse', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ text })
            });

            const res = await response.json();

            if (res.code === 0 && res.data) {
                // 成功破防
                showToast('护甲贯穿成功，已攫取到原始 CDN 媒体簇！', 'success');
                currentVideoUrl = res.data.url;
                
                // 更叠 UI
                videoTitle.textContent = res.data.title || '提取到的暗黑视界资源';
                videoPlayer.src = currentVideoUrl;
                
                // 给组件一点加载时间再淡入
                resultPanel.style.display = 'flex';
                setTimeout(() => resultPanel.classList.remove('hidden'), 50);
            } else {
                throw new Error(res.msg || '未知的高反抗协议');
            }
        } catch (error) {
            showToast(error.message, 'error');
        } finally {
            setLoading(false);
        }
    };

    // 监听交互事件
    parseBtn.addEventListener('click', handleParse);

    urlInput.addEventListener('keydown', (e) => {
        if (e.key === 'Enter' && !e.shiftKey) {
            e.preventDefault();
            handleParse();
        }
    });

    // 复制外链逻辑
    copyBtn.addEventListener('click', () => {
        if (!currentVideoUrl) return;
        navigator.clipboard.writeText(currentVideoUrl)
            .then(() => showToast('复制成功：流媒体骨干链路已写入剪贴板。'))
            .catch(() => showToast('系统剪贴板拒接访问', 'error'));
    });

    // 强制防盗链直下逻辑 (走本地代理接口或触发浏览器重定向)
    downloadBtn.addEventListener('click', () => {
        if (!currentVideoUrl) return;
        showToast('开始引流本地下载...');
        window.location.href = `/api/download?url=${encodeURIComponent(currentVideoUrl)}`;
    });
});
