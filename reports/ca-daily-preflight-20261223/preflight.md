# Daily 环境预检

- 时间：2026-12-23T02:11:45.001691+00:00
- 总体：PASS
- 失败：0；警告：2

## parsers
- PASS: html_parser - quality=ok text_chars=37
- WARN: pypdf - not installed; dependency-free PDF fallback will be used
- PASS: pdf_parser - quality=ok text_chars=24 adapter=builtin
- INFO: ocr_render - ocr=unavailable render=unavailable reasons=the configured Apple Vision OCR reader is unavailable | offline rendering requires Node.js, Playwright and Chromium

## configuration
- PASS: native_curl - C:\Windows\System32\curl.exe available
- PASS: python_tls - OpenSSL 3.5.7 9 Jun 2026
- WARN: issuer_origins - no approved official hosts configured: ABIO, BGSF, FF
- PASS: runtime_config - 3 job(s), 2 required source(s)

## model
- PASS: model_configuration - ready: model=deepseek-v4.1-flash transport=windows_curl host=dashscope.aliyuncs.com

## sources
- SKIP: network probe not requested
## baseline
- PASS: source_baseline - all listed files match

