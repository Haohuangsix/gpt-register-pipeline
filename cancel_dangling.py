# -*- coding: utf-8 -*-
"""等过 2 分钟锁定期后，取消 diag 误占的 5 个激活（未收短信，应免费）。"""
import os, time, json
import requests

env_path = os.path.join(os.path.dirname(__file__), ".env")
kv = {}
for line in open(env_path, encoding="utf-8"):
    line = line.strip()
    if not line or line.startswith("#") or "=" not in line:
        continue
    k, v = line.split("=", 1)
    kv[k.strip()] = v.strip().strip('"').strip("'")
KEY = kv.get("SMS_API_KEY", "")
BASE = kv.get("SMS_API_BASE", "https://hero-sms.com/stubs/handler_api.php")
IDS = ["635319266", "635319572", "635319999", "635320289", "635320586"]

print("等待 130s 过 hero-sms 2 分钟取消锁...")
time.sleep(130)
for aid in IDS:
    try:
        r = requests.get(BASE, params={"api_key": KEY, "action": "setStatus", "status": "8", "id": aid}, timeout=30)
        print(f"  id={aid} -> {r.text.strip()[:80]}")
    except Exception as e:
        print(f"  id={aid} -> ERR {e}")
    time.sleep(1)
print("取消完成")
