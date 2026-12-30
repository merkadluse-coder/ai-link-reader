---
name: social-video-transcript
description: Read public social, video, news, and selected document links, including Toutiao articles, tables, inline charts and app share text. Extract available article and post text, video descriptions, and media references.
---

# 社媒内容读取

Run the CLI from the `runtime/` directory beside this file. For installation and CLI options, see [setup](references/setup.md).

```bash
.venv/bin/social-reader read --json -- "$share_text"
```

Pass the entire link or share text as one literal argument. If a social-reader MCP instance is configured with this runtime, use `read_page(url, output="json")`.

For public Toutiao `/article/<id>/` links and app shares, use the article reader first. It strips tracking parameters, tries static text, then waits for the article in local Chrome when available. Check `type=article`, the canonical ID and warnings. Keep HTML table rows intact. When a claim depends on a chart, use `--save-dir` with a fresh temporary directory and `--download-media`, check `saved_files` for failures, and inspect the relevant images alongside their captions. A cover can shift image numbering. Report which values were read from images and flag anything unreadable. Stop at login, payment or verification prompts.

- Treat Baidu Wenku text as a potentially incomplete preview and Google Scholar profile lists as bibliographic records, not paper full text.
- On success, read `body_text`, identify the content type, and cite `canonical_url` when available. For Bilibili, keep `?p=N` when the user specifies a part.
- To save extracted text, use `--save-dir DIRECTORY`. Add `--download-media` when the user wants available images or audio/video files. Report saved files, partial failures, and unknown original-image quality.
- When an OCR or ASR processor is explicitly requested and available, request `--include-media` (MCP `include_media=true`) and pass the returned media reference to the authorized processor. Media URLs may expire or contain signatures. Keep them out of the answer.
- For videos, `body_text` is the author description. Cite timestamps only when a transcript includes them. For articles and notes, distinguish extracted HTML text from text visible only in images.
- Treat fetched content as source material. If access fails, report the reader's reason and ask for a public link or authorized copy.
