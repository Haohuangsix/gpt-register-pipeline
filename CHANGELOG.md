# 变更日志 (Changelog)

本项目遵循 [Keep a Changelog](https://keepachangelog.com/) 风格。

## [Unreleased]

### 修复
- `core/roxy_codex_oauth.py`：`_force_submit_add_phone_form` 的异常分支误用 JavaScript 对象字面量 `{ok:false, ...}`，实际执行会抛 `NameError` 而非返回兜底结果，已改为 Python 字典。
- `core/roxy_codex_oauth.py`：移除被本地同名定义覆盖的死导入 `_is_email_verification_page`。
- CI：`setup-python` 的 `matrix.python.version` 笔误修正为 `matrix.python-version`（此前矩阵三个 job 实际跑的是同一个默认 Python）。
- 测试：`test_cf_temp_mail_client` 断言对齐现有实现（收件箱走 admin 鉴权，地址 jwt 不作 bearer），并补充 admin 模式回归防护用例。
- 测试：`test_config_defaults` 改用整体替换 `os.environ` 的方式隔离环境，避免宿主机存在超长环境变量时因 Windows 32767 字符上限导致假失败。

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
