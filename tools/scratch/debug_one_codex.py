# -*- coding: utf-8 -*-
"""单账号 Codex OAuth DEBUG 运行，打印完整流程进度。"""
import os, sys, logging

# 强制开启 DEBUG 日志
for _name in ("", "core", "core.roxy_codex_oauth", "core.codex_oauth", "core.cloakbrowser_driver", "core.sms_provider"):
    _lg = logging.getLogger(_name)
    _lg.setLevel(logging.DEBUG)
    if not _lg.handlers:
        _h = logging.StreamHandler()
        _h.setLevel(logging.DEBUG)
        _h.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
        _lg.addHandler(_h)

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from config.env_loader import load_env
load_env(override=False)

from core.codex_oauth import run_codex_oauth

EMAIL = sys.argv[1] if len(sys.argv) > 1 else "sealers_jocular_2q@icloud.com"
print(f"\n##### DEBUG Codex OAuth: {EMAIL} #####\n", flush=True)
try:
    r = run_codex_oauth(EMAIL, force=True)
    print("RESULT:", str(r)[:800], flush=True)
except Exception as e:
    print("EXCEPTION:", str(e)[:600], flush=True)
