# -*- coding: utf-8 -*-
"""对指定账号跑 Codex OAuth（local 模式）。

国家选择：
  - 不传 SMS_COUNTRY 时，sms_provider.acquire_number 会自动选最优国家
    （price<=0.08、有货、优先真实号、按库存降序；见 core/sms_country_selector）。
  - 传 SMS_COUNTRY=xxx 可手动覆盖（测试某特定国家）。

用法：
  # 自动选国，跑两个账号：
  EMAIL=a@icloud.com,b@icloud.com ENABLE_CODEX_AUTO=true CODEX_AUTH_URL_SOURCE=local CODEX_OAUTH_DRIVER=cloak \\
    ./.venv/Scripts/python.exe test_one_codex.py

  # 手动指定国家：
  EMAIL=a@icloud.com SMS_COUNTRY=117 ENABLE_CODEX_AUTO=true CODEX_AUTH_URL_SOURCE=local CODEX_OAUTH_DRIVER=cloak \\
    ./.venv/Scripts/python.exe test_one_codex.py
"""
import os, sys, json

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from config.env_loader import load_env
load_env(override=False)

from core.codex_oauth import run_codex_oauth

EMAILS = [
    e.strip()
    for e in (os.environ.get("EMAIL") or (sys.argv[1] if len(sys.argv) > 1 else "lotto_pith9k@icloud.com")).split(",")
    if e.strip()
]

def main():
    from config import codex as _cfg
    auto = getattr(_cfg, "SMS_AUTO_SELECT_COUNTRY", False)
    mode = (
        "自动选国(price<=0.08, 优先真实号, 库存降序)"
        if auto
        else f"写死国家={_cfg.SMS_COUNTRY}（自动选国已关）"
    )
    print(f"\n===== Codex OAuth 批量测试：{len(EMAILS)} 个账号 | {mode} =====\n", flush=True)
    results = []
    for EMAIL in EMAILS:
        print(f"\n----- [{EMAIL}] -----", flush=True)
        try:
            r = run_codex_oauth(EMAIL, force=True)
            status = (r or {}).get("status") if isinstance(r, dict) else None
            print(f"结果: {json.dumps(r, ensure_ascii=False)[:600]}", flush=True)
            results.append((EMAIL, status or "done"))
        except Exception as e:
            print("EXCEPTION:", str(e)[:600], flush=True)
            results.append((EMAIL, f"EXCEPTION: {str(e)[:120]}"))
    print("\n===== 汇总 =====", flush=True)
    for e, s in results:
        print(f"  {e} -> {s}", flush=True)

if __name__ == "__main__":
    main()
