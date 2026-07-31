# tools/ 目录说明

本目录收纳开发期与运维期的辅助脚本，与核心流水线（`main.py` / `pipeline.py` / `icloud_hme_generator.py` 等）分离，避免污染仓库根目录。

所有脚本都依赖项目根目录在 `sys.path`，运行时应从仓库根目录执行，例如：

```bash
# 让脚本能 import config / core
PYTHONPATH=. python tools/scratch/diag_sms.py
```

## tools/scratch/ — 调试 / 探查脚本（历史遗留，按需使用）

一次性排查用，非流水线组成部分。

- `debug_one_codex.py` — 单账号 Codex OAuth DEBUG 运行，打印完整流程进度
- `diag_page.py` — 诊断 Codex authorize 页面，dump 真实 input/button 属性以定位选择器
- `diag_sms.py` — 诊断 GrizzlySMS 余额 / 各 service·country 可用号（不打印 key 明文）
- `discover_cliproxyapi*.py` — 探测 VPS 上 cli-proxy-api 容器（多轮迭代排查）
- `investigate_vps*.py` — 探测 VPS 状态（多轮迭代排查）
- `probe_models.py` / `probe_prices.py` / `probe_raw.py` — 只读探查 hero-sms 模型 / 价格 / 库存 / 原始响应
- `show_selection.py` — 只读展示当前自动选国结果（验证筛选机制，不取号）

## tools/verify/ — 验证脚本

- `verify_agent_identity.py` — 端到端验证 AgentIdentity 解密与断言构造
- `verify_integration.py` — 验证自动选国是否生效（只查价格，不取号、不花钱）
- `verify_vps_accounts.py` / `verify_vps_detail.py` / `verify_vps_import.py` / `verify_vps_struct.py` — 验证 VPS 账号 / 详情 / 导入 / 结构

## tools/ （根）— 正式工具

- `analyze_har_protocol.py` — 分析 HAR 协议指纹
- `test_chatgpt_curl_cffi.py` / `test_codex_oauth.py` — 协议层测试

## tests/manual/ — 手动测试脚本

- `test_one_codex.py` — 对指定账号跑 Codex OAuth（local 模式）
- `test_vps_accounts.py` — 测试 VPS 账号

> 注意：`tests/manual/` 下的脚本不会被 CI 的 `pytest` 收集（已在 `pyproject.toml` 中配置 `--ignore=tests/manual`）。
