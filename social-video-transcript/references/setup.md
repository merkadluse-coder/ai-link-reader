# 安装 social-video-transcript

1. 将 `social-video-transcript` 整个文件夹放入支持 Agent Skills 的客户端配置目录。
2. 准备 Python 3.11 或以上。从 Skill 内的 `runtime/` 目录运行以下命令。

```bash
python3 -m venv .venv
.venv/bin/python -m pip install .
```

读取一条公开作品。也可以把手机 App 分享文案作为一个完整参数传入。

```bash
.venv/bin/social-reader read --json -- 'https://www.toutiao.com/video/7703939383367680009/'
```

默认返回正文和媒体可用状态。处理器需要媒体地址时，加入 `--include-media`，从 `media.images`、`media.video_url` 或可用时的 `media.audio_url` 取得。视频站点返回的媒体地址可能随时间失效。

部分公开头条图文、抖音页、TikTok 和 Instagram 页面需要浏览器渲染。安装本机 Google Chrome 后，在同一环境安装可选依赖。

```bash
.venv/bin/python -m pip install '.[browser]'
```

基础读取不需要 FFmpeg、OCR 或 ASR 模型。逐字稿或画面文字需要可用的独立后处理组件。

## 今日头条图文

```bash
.venv/bin/social-reader read --json -- 'https://www.toutiao.com/article/7718961595733148175/'
```

阅读器先检查静态正文，页面只有外壳时自动用本机 Chrome 等待正文出现。可用 `BROWSER_FALLBACK=off` 关闭，网络较慢时可为单次命令设置 `BROWSER_TIMEOUT_SECONDS=90`。遇到登录、付费或验证提示时停止。

正文中的表格按行返回，单元格以 `|` 分隔。默认只返回配图数量。需要核对图表时，在 `--` 前加入 `--save-dir 新目录 --download-media`，按正文顺序查看实际保存的图片，逐项检查 `saved_files`。首图可能是封面，文件编号与作者标注的图号未必一致。图片中的文字不会自动写入正文。
