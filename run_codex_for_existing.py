# -*- coding: utf-8 -*-
"""对已有账号单独跑 Codex OAuth（local 模式），产出 CLIProxyAPI 兼容的 codex-{email}.json。

用法：
  ENABLE_CODEX_AUTO=true CODEX_AUTH_URL_SOURCE=local CODEX_OAUTH_DRIVER=cloak \
    ./.venv/Scripts/python.exe run_codex_for_existing.py
"""
import os, sys, json, time, glob

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from config.env_loader import load_env
load_env(override=False)

from core.codex_oauth import run_codex_oauth

# 测试两个已有免费 iCloud 账号
TARGETS = [
    "lotto_pith9k@icloud.com",
    "trisomy.86.ice@icloud.com",
]

def main():
    results = []
    for email in TARGETS:
        print(f"\n===== [Codex OAuth] {email} =====", flush=True)
        try:
            r = run_codex_oauth(email, force=True)
        except Exception as e:
            r = {"status": "exception", "message": str(e)[:400]}
        print(json.dumps(r, ensure_ascii=False)[:800], flush=True)
        results.append({"email": email, "result": r})
        time.sleep(3)

    # 汇总产出的文件
    out_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "codex_accounts")
    files = sorted(glob.glob(os.path.join(out_dir, "codex-*.json")))
    print("\n===== SUMMARY =====", flush=True)
    for email, r in [(x["email"], x["result"]) for x in results]:
        print(f"{email} -> status={r.get('status')} ok={r.get('ok')} file={r.get('file_path')}", flush=True)
    print(f"\ncodex_accounts/ 下文件数: {len(files)}", flush=True)
    for f in files:
        print("  ", os.path.basename(f), flush=True)

    with open(os.path.join(out_dir, "_codex_test_summary.json"), "w", encoding="utf-8") as fh:
        json.dump(results, fh, ensure_ascii=False, indent=2)

if __name__ == "__main__":
    main()
