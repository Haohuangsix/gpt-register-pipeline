# 变更日志 (Changelog)

本项目遵循 [Keep a Changelog](https://keepachangelog.com/) 风格。

## [Unreleased]

### 工程化
- 新增 GitHub Actions CI（`push` / `PR` 自动跑 `ruff` + `pytest`，覆盖 Python 3.10–3.12）。
- 新增 `CONTRIBUTING.md`、`CHANGELOG.md`、Issue / PR 模板。
- 新增 `pyproject.toml`（ruff / pytest 配置）。

### 仓库整理
- 将 18 个开发期调试 / 探查 / 验证脚本分类移入 `tools/scratch`、`tools/verify`、`tests/manual`，根目录仅保留核心功能脚本。
- 删除冗余的 `do_vps_import.py`（硬编码绝对路径且与 `import_codex_to_cpa.py` 重叠）与遗留调试脚本 `diag_sms2.py`。
- 新增 `tools/README.md` 说明各辅助脚本用途与运行方式。

## [0.1.0] - 2026-07-23

### 初始发布
- iCloud 隐藏邮件地址（Hide My Email）别名自动生成。
- 多驱动注册：protocol / roxy / cloak / browser_use / skyvern。
- 多邮箱来源：Outlook / Cloudflare 域名邮箱 / Cloudflare Worker 临时邮箱 / 通用 API 邮箱 / GPTMail / MailNest。
- Codex OAuth 授权与多种接码平台（GrizzlySMS / 本地 H 取号服务 / hero-sms 自动选国）。
- Codex 凭证落盘并导入 VPS CPA（`/root/codex/`）。
- 本地 WebUI（批量注册、补跑 Codex、账号 / 邮箱池 / 凭证管理、配置热加载）。
- 中英文 README。
